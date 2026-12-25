# ruff: noqa: E501, F401, F811
"""BL-UX10 — «Por revisar» guiado: cada tarjeta propone una acción y lo fiable va primero.

Contrato: `docs/design/especificacion-BL-UX10.md`. Sobre Postgres real; se salta sin `TEST_DATABASE_URL`.
"""
from __future__ import annotations

import html
import os
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from tests.test_vinculacion_previa_pg import (  # noqa: F401  (fixtures y ayudas compartidas)
    archivos,
    cliente,
    entorno,
    serie_de_prueba,
    url_bd,
)
from zascarr.models import File, FileFormat, Issue, IssueFormat

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)"),
]

BASE = datetime(2026, 10, 1, 12, 0, 0, tzinfo=UTC)


# ── ayudas ────────────────────────────────────────────────────────────────────────────────────
async def pendiente(entorno, nombre: str, *, serie: UUID | None = None, score: float = 0.95,
                    minuto: int = 0, carpeta: str = "Comics/Flash (1987)") -> UUID:
    ids = await archivos(entorno, nombre, carpeta=carpeta, en_disco=False)
    async with entorno.banco.fabrica() as s:
        f = await s.get(File, ids[nombre])
        f.imported_at = BASE + timedelta(minutes=minuto)
        if serie is not None:
            f.metadata_ = {**f.metadata_, "candidates": [
                {"series_id": str(serie), "title": "Flash", "start_year": 1987, "score": score}]}
        await s.commit()
    return ids[nombre]


async def publicacion(entorno, serie: UUID, numero: str, formato=IssueFormat.SINGLE_ISSUE,
                      *, ocupada: bool = False, volumen: int = 1) -> UUID:
    iid = uuid4()
    async with entorno.banco.fabrica() as s:
        s.add(Issue(id=iid, series_id=serie, issue_number=numero, format=formato, volume=volumen))
        if ocupada:
            await s.flush()
            s.add(File(id=uuid4(), file_path=f"/otra/{iid}.cbz", file_name=f"{iid}.cbz",
                       file_format=FileFormat.CBZ, issue_id=iid))
        await s.commit()
    return iid


async def pagina(consulta: str = "") -> str:
    async with cliente() as c:
        r = await c.get("/ui/pendientes" + consulta)
    assert r.status_code == 200
    return r.text


def tarjeta(texto: str, fid: UUID) -> str:
    m = re.search(rf'<div class="pending-card" id="card-{fid}">(.*?)</li>', texto, re.S)
    assert m, "falta la tarjeta"
    return m.group(1)


def partes(card: str) -> tuple[str, str, str]:
    """(lo propuesto, «Otras opciones», pie)."""
    assert '<details class="otras-opciones"' in card
    propuesto, resto = card.split('<details class="otras-opciones"', 1)
    otras, pie = resto.split('<div class="pending-pie">', 1)
    return propuesto, otras, pie


def acciones(trozo: str) -> list[str]:
    """Textos visibles de botones y enlaces-botón, sin la parte solo para lector de pantalla."""
    sin_sr = re.sub(r'<span class="sr">.*?</span>', "", trozo, flags=re.S)
    return [" ".join(re.sub(r"<[^>]+>", "", t).split())
            for _, t in re.findall(r"<(button|a)\b[^>]*\bbtn\b[^>]*>(.*?)</\1>", sin_sr, re.S)]


def orden_de_la_pagina(texto: str) -> list[str]:
    return re.findall(r'<div class="pending-card" id="card-([0-9a-f-]+)">', texto)


# ── R1. Una sola acción propuesta ─────────────────────────────────────────────────────────────
async def test_fiable_y_publicacion_libre_propone_vincular(entorno):
    serie = await serie_de_prueba(entorno)
    await publicacion(entorno, serie, "1")
    fid = await pendiente(entorno, "Flash 1.cbz", serie=serie, score=0.70)
    propuesto, _, _ = partes(tarjeta(await pagina(), fid))
    assert acciones(propuesto) == ["Vincular con esta serie"]
    assert "No se mueve ni se renombra." in propuesto
    assert f'hx-post="/ui/pendientes/{fid}/vincular"' in propuesto
    assert "¿Es esta serie?" in propuesto and 'name="issue_number"' in propuesto


@pytest.mark.parametrize("caso", ["no_existe", "ocupada", "otro_formato", "ambigua", "unsorted"])
async def test_fiable_sin_vinculo_posible_propone_organizar(entorno, caso):
    serie = await serie_de_prueba(entorno)
    carpeta = "_Unsorted" if caso == "unsorted" else "Comics/Flash (1987)"
    if caso == "ocupada":
        await publicacion(entorno, serie, "1", ocupada=True)
    elif caso == "otro_formato":
        await publicacion(entorno, serie, "1", IssueFormat.OMNIBUS)
    elif caso == "ambigua":
        await publicacion(entorno, serie, "1")
        await publicacion(entorno, serie, "1", IssueFormat.TRADE_PAPERBACK, volumen=2)
    elif caso == "unsorted":
        await publicacion(entorno, serie, "1")
    fid = await pendiente(entorno, "Flash 1.cbz", serie=serie, carpeta=carpeta)
    propuesto, _, _ = partes(tarjeta(await pagina(), fid))
    assert acciones(propuesto) == ["Ver antes de organizar"]
    assert "Mueve y renombra; antes verás la carpeta y el nombre final." in propuesto


@pytest.mark.parametrize("score", [None, 0.69])
async def test_sin_sugerencia_o_floja_propone_buscar(entorno, score):
    serie = await serie_de_prueba(entorno)
    await publicacion(entorno, serie, "1")
    fid = await pendiente(entorno, "Flash 1.cbz", serie=None if score is None else serie, score=score or 0)
    propuesto, otras, _ = partes(tarjeta(await pagina(), fid))
    assert acciones(propuesto) == ["Buscar edición en las fuentes"]
    assert "No se crea ni se vincula nada hasta que lo confirmes." in propuesto
    assert "¿Es esta serie?" not in propuesto
    assert ("¿Es esta serie?" in otras) is (score is not None)


async def test_la_accion_de_tarjeta_no_es_principal(entorno):
    serie = await serie_de_prueba(entorno)
    await publicacion(entorno, serie, "1")
    uno = await pendiente(entorno, "Flash 1.cbz", serie=serie)
    dos = await pendiente(entorno, "Flash 2.cbz", serie=serie)
    tres = await pendiente(entorno, "Cosa.cbz")
    texto = await pagina()
    for fid in (uno, dos, tres):
        assert "primary" not in tarjeta(texto, fid)


# ── R2. «Otras opciones» ──────────────────────────────────────────────────────────────────────
async def test_otras_opciones_trae_lo_no_propuesto(entorno):
    serie = await serie_de_prueba(entorno)
    await publicacion(entorno, serie, "1")
    fid = await pendiente(entorno, "Flash 1.cbz", serie=serie)
    card = tarjeta(await pagina(), fid)
    _, otras, _ = partes(card)
    assert not re.match(r"[^>]*\bopen\b", otras)                      # cerrado
    for texto in ("Ver antes de organizar", "Guardar como especial", "Es un tomo único",
                  "Elegir otra serie", "Buscar edición en las fuentes"):
        assert texto in otras, texto
    assert "Vincular en su sitio" not in card                          # sin duplicar lo propuesto
    assert card.count("Buscar edición en las fuentes") == 1
    assert "elegir-otra-serie" in otras and '<details class="elegir-otra-serie"' not in card
    # El botón secundario envía el mismo formulario (con su número) aunque esté fuera de él.
    assert f'form="asignar-{fid}"' in otras and f'id="asignar-{fid}"' in card


async def test_un_error_devuelve_la_fila_con_otras_opciones_abiertas(entorno):
    serie = await serie_de_prueba(entorno)
    await publicacion(entorno, serie, "1")
    fid = await pendiente(entorno, "Flash 1.cbz", serie=serie)
    async with cliente() as c:
        dentro = await c.post(f"/ui/pendientes/{fid}/one-shot", data={"titulo": " "},
                              headers={"HX-Request": "true"})
        # El error de la acción PROPUESTA no abre nada.
        propuesta = await c.post(f"/ui/pendientes/{fid}/vincular",
                                 data={"series_id": str(serie), "issue_number": "99"},
                                 headers={"HX-Request": "true"})
    assert dentro.status_code == 400
    assert '<details class="otras-opciones" open>' in dentro.text
    assert propuesta.status_code == 409
    assert '<details class="otras-opciones">' in propuesta.text


async def test_ignorar_queda_a_la_vista(entorno):
    fid = await pendiente(entorno, "Cosa.cbz")
    _, otras, pie = partes(tarjeta(await pagina(), fid))
    assert f'id="ignorar-{fid}"' in pie and "btn-ignorar" in pie
    assert "btn-ignorar" not in otras.split("</details>\n    <div")[0]


# ── R3. Primero lo que tiene sugerencia ───────────────────────────────────────────────────────
async def test_primero_las_fiables_sin_saltos_entre_paginas(entorno):
    serie = await serie_de_prueba(entorno)
    fiables, resto = [], []
    for i in range(60):          # intercaladas en el tiempo: 30 fiables, 30 no (la mitad, flojas)
        fiable = i % 2 == 0
        fid = await pendiente(entorno, f"Flash {i:03d}.cbz", minuto=i,
                              serie=serie if fiable or i % 4 == 1 else None,
                              score=0.9 if fiable else 0.5)
        (fiables if fiable else resto).append(str(fid))
    esperado = fiables[::-1] + resto[::-1]
    primera = await pagina("?tamano=25")
    vistos = orden_de_la_pagina(primera)
    texto = primera
    while (m := re.search(r'class="pend-siguiente" href="([^"]+)"', texto)):
        async with cliente() as c:
            texto = (await c.get(html.unescape(m.group(1)))).text
        vistos += orden_de_la_pagina(texto)
    assert vistos == esperado
    # Hacia atrás desde la última página.
    anterior = re.search(r'class="pend-anterior" href="([^"]+)"', texto)
    async with cliente() as c:
        atras = (await c.get(html.unescape(anterior.group(1)))).text
    assert orden_de_la_pagina(atras) == esperado[25:50]
    assert "Mostrando 26–50 de 60" in atras
    # Una dirección guardada con el formato antiguo (`fecha|id`) lleva al principio, sin error.
    antigua = urlencode({"despues": f"{BASE.isoformat()}|{resto[0]}", "tamano": 25})
    assert orden_de_la_pagina(await pagina("?" + antigua)) == esperado[:25]


async def test_el_filtro_solo_con_sugerencia_conserva_el_orden(entorno):
    serie = await serie_de_prueba(entorno)
    floja = await pendiente(entorno, "Flash 1.cbz", serie=serie, score=0.4, minuto=5)
    buena = await pendiente(entorno, "Flash 2.cbz", serie=serie, score=0.8, minuto=1)
    await pendiente(entorno, "Cosa.cbz", minuto=9)
    assert orden_de_la_pagina(await pagina("?solo_sugerencia=1")) == [str(buena), str(floja)]


async def test_la_publicacion_se_comprueba_igual_que_al_vincular(entorno):
    """La propuesta «Vincular» se cumple: pulsarla vincula."""
    serie = await serie_de_prueba(entorno)
    iid = await publicacion(entorno, serie, "1")
    fid = await pendiente(entorno, "Flash 1.cbz", serie=serie)
    async with cliente() as c:
        r = await c.post(f"/ui/pendientes/{fid}/vincular",
                         data={"series_id": str(serie), "issue_number": "1"},
                         headers={"HX-Request": "true"})
    assert r.status_code == 200
    async with entorno.banco.fabrica() as s:
        assert (await s.execute(select(File.issue_id).where(File.id == fid))).scalar_one() == iid
