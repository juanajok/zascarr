# ruff: noqa: E501, F811
"""BL-ASIS1: elegir el formato al revisar una carpeta. Contrato: `docs/design/especificacion-BL-ASIS1.md`.
Postgres real y ficheros reales; se saltan sin `TEST_DATABASE_URL`."""
from __future__ import annotations

import html
import os
import re
from urllib.parse import urlencode

import pytest
from sqlalchemy import text

from tests.test_asistente_vinculacion_pg import (  # noqa: F401  (fixtures y ayudas compartidas)
    RUTA,
    Pagina,
    _secreto_en_el_asistente,
    abrir_editor,
    enviar,
    sembrar_issue,
)
from tests.test_vinculacion_pg import confirmar, ent, token_de  # noqa: F401
from tests.test_vinculacion_previa_pg import (  # noqa: F401
    CLAVE,
    SECRETO,
    archivos,
    cliente,
    entorno,
    previsualizar,
    serie_de_prueba,
    url_bd,
)
from zascarr.models import IssueFormat
from zascarr.services.tokens_revision import verificar_token_vinculacion
from zascarr.services.vinculacion_previa import LIMITE_ARCHIVOS, VistaPreviaDeVinculacion

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)"),
]

SIN_MARCA = "Flash 01 (1987).cbz"
CON_MARCA = "Flash Integral 02 (1987).cbz"
TOMO = "trade_paperback"


def formatos(r) -> dict[str, str]:
    assert r.status_code == 200, r.text
    return {a["nombre"]: a["formato"] for a in r.json()["archivos"]}


def elegido(p: Pagina) -> str:
    sel = re.search(r'<select[^>]*name="formato"[^>]*>(.*?)</select>', p.t, re.S)
    assert sel, "la revisión no tiene selector de formato"
    m = re.search(r'<option value="([^"]*)"[^>]*\bselected\b', sel.group(1))
    return m.group(1) if m else ""


async def con_formato(p: Pagina, formato: str, **kw) -> Pagina:
    """Cambia el selector y se queda en el editor, como «Actualizar propuesta» con vista=editor."""
    r = await enviar([*p.formulario(**kw), ("formato", formato), ("vista", "editor")])
    assert r.status_code == 200, r.text
    return Pagina(r.text, p.clave)


async def a_resumen(p: Pagina) -> Pagina:
    """Pasa del editor al resumen como «Actualizar propuesta», con el formato del selector."""
    r = await enviar([*p.formulario(), ("formato", elegido(p)), ("vista", "resumen")])
    assert r.status_code == 200, r.text
    return Pagina(r.text, p.clave)


async def a_editor(p: Pagina) -> Pagina:
    """Pasa del resumen al editor como «Cambiar selección», conservando el formato oculto."""
    campos = [*p.formulario(), ("vista", "editor")]
    formato = p.oculto("formato")
    if formato:
        campos.append(("formato", formato))
    r = await enviar(campos)
    assert r.status_code == 200, r.text
    return Pagina(r.text, p.clave)


async def numeros_de(ent, serie) -> dict[str, str]:
    async with ent.banco.fabrica() as s:
        filas = (await s.execute(text("SELECT issue_number, format::text FROM issues WHERE series_id = :s"), {"s": serie})).all()
    return {n: f for n, f in filas}


async def test_sin_formato_elegido_manda_el_nombre(ent):
    serie = await serie_de_prueba(ent)
    await archivos(ent, SIN_MARCA, CON_MARCA)
    assert formatos(await previsualizar(serie)) == {SIN_MARCA: "single_issue", CON_MARCA: "omnibus"}


async def test_el_formato_elegido_vale_para_todos_los_archivos(ent):
    serie = await serie_de_prueba(ent)
    await archivos(ent, SIN_MARCA, CON_MARCA)
    assert formatos(await previsualizar(serie, formato=TOMO)) == {SIN_MARCA: TOMO, CON_MARCA: TOMO}


async def test_formato_vacio_es_segun_el_nombre(ent):
    serie = await serie_de_prueba(ent)
    await archivos(ent, SIN_MARCA, CON_MARCA)
    assert formatos(await previsualizar(serie, formato="")) == {SIN_MARCA: "single_issue", CON_MARCA: "omnibus"}


async def test_vincular_crea_los_numeros_con_el_formato_elegido(ent):
    serie = await serie_de_prueba(ent)
    ids = await archivos(ent, SIN_MARCA, CON_MARCA)
    r = await confirmar(await token_de(serie, ids.values(), formato=TOMO))
    assert r.status_code == 200, r.text
    assert await numeros_de(ent, serie) == {"1": TOMO, "2": TOMO}


async def test_formato_elegido_reutiliza_el_tomo_sin_archivos(ent):
    serie = await serie_de_prueba(ent)
    ids = await archivos(ent, SIN_MARCA)
    existente = await sembrar_issue(ent.banco, serie, "1", formato=IssueFormat.TRADE_PAPERBACK)
    assert (await previsualizar(serie)).json()["archivos"][0]["estado"] == "colision_de_edicion"
    fila = (await previsualizar(serie, marcados=list(ids.values()), formato=TOMO)).json()["archivos"][0]
    assert fila["issue_existente"] and len(fila["candidatas"]) == 1      # con una sola, también se confirma cuál es
    async with ent.banco.fabrica() as s:
        await VistaPreviaDeVinculacion(s, secret=SECRETO).elegir_publicacion(
            token=fila["token_eleccion"], candidate_id=fila["candidatas"][0]["candidate_id"])
        await s.commit()
    r = await confirmar(await token_de(serie, ids.values(), formato=TOMO))
    assert r.status_code == 200, r.text
    async with ent.banco.fabrica() as s:
        vinculado = (await s.execute(text("SELECT issue_id FROM files WHERE id = :i"), {"i": ids[SIN_MARCA]})).scalar_one()
    assert vinculado == existente and await numeros_de(ent, serie) == {"1": TOMO}


async def test_formato_elegido_distinto_del_existente_bloquea_y_no_lo_cambia(ent):
    serie = await serie_de_prueba(ent)
    ids = await archivos(ent, SIN_MARCA)
    await sembrar_issue(ent.banco, serie, "1")
    r = await previsualizar(serie, marcados=list(ids.values()), formato=TOMO)
    assert r.json()["archivos"][0]["estado"] == "colision_de_edicion" and r.json()["token"] is None
    assert await numeros_de(ent, serie) == {"1": "single_issue"}


async def test_el_token_firma_el_formato_elegido(ent):
    serie = await serie_de_prueba(ent)
    ids = await archivos(ent, SIN_MARCA)
    sin = await token_de(serie, ids.values())
    con = await token_de(serie, ids.values(), formato=TOMO)
    assert [a.formato for a in verificar_token_vinculacion(sin, SECRETO).archivos] == ["single_issue"]
    assert [a.formato for a in verificar_token_vinculacion(con, SECRETO).archivos] == [TOMO]


async def test_formato_no_valido_en_la_api(ent):
    serie = await serie_de_prueba(ent)
    await archivos(ent, SIN_MARCA)
    r = await previsualizar(serie, formato="tomazo")
    assert r.status_code == 422 and r.json()["detail"]["codigo"] == "formato_no_valido", r.text


async def test_formato_no_valido_en_la_web_no_deja_token(ent):
    serie = await serie_de_prueba(ent)
    await archivos(ent, SIN_MARCA)
    p = await con_formato(await abrir_editor(serie), "tomazo", marcar=(SIN_MARCA,))
    assert "Ese formato no es válido: elige uno de la lista." in p.visible
    assert p.token is None and elegido(p) == "" and p.fila(SIN_MARCA).marcado


async def test_la_revision_muestra_el_selector_y_el_formato_de_cada_archivo(ent):
    serie = await serie_de_prueba(ent)
    await archivos(ent, SIN_MARCA, CON_MARCA)
    p = await abrir_editor(serie)
    assert elegido(p) == ""
    for texto in ("Formato de los números", "Según el nombre de cada archivo",
                  "Solo cambia cómo se anotan los números que se creen. No toca los archivos."):
        assert texto in p.visible
    p = await con_formato(p, "", marcar=(SIN_MARCA, CON_MARCA))
    resumen = await a_resumen(p)
    assert f"{SIN_MARCA} — número 1 · grapa" in resumen.visible and f"{CON_MARCA} — número 2 · ómnibus" in resumen.visible
    p = await a_editor(resumen)
    p = await con_formato(p, TOMO)
    resumen = await a_resumen(p)
    assert f"{SIN_MARCA} — número 1 · tomo en rústica" in resumen.visible and f"{CON_MARCA} — número 2 · tomo en rústica" in resumen.visible
    assert [a.formato for a in verificar_token_vinculacion(resumen.token, SECRETO).archivos] == [TOMO, TOMO]


async def test_el_formato_acompana_al_cambio_de_pagina(ent):
    serie = await serie_de_prueba(ent)
    await archivos(ent, *(f"Flash {i:03d} (1987).cbz" for i in range(1, LIMITE_ARCHIVOS + 3)))
    p = await con_formato(await abrir_editor(serie), TOMO)
    p = await con_formato(p, TOMO, ir_a=p.siguiente())
    assert len(p.filas) == 2 and elegido(p) == TOMO
    p = await con_formato(p, TOMO, marcar=(p.filas[0].nombre,))
    resumen = await a_resumen(p)
    assert [a.formato for a in verificar_token_vinculacion(resumen.token, SECRETO).archivos] == [TOMO]


async def test_borrador_conserva_el_formato(ent):
    serie = await serie_de_prueba(ent)
    await archivos(ent, SIN_MARCA)
    p = await con_formato(await abrir_editor(serie), TOMO)
    campos = [*p.formulario(), ("formato", TOMO), ("salir", "0")]
    async with cliente() as c:
        r = await c.post(f"{RUTA}/guardar", content=urlencode(campos),
                         headers={"Content-Type": "application/x-www-form-urlencoded", "HX-Request": "true"})
        assert r.status_code == 200, r.text
        guardado = Pagina(r.text)
        assert "Borrador guardado" in guardado.visible
        assert guardado.oculto("formato") == TOMO
        r = await c.get(f"{RUTA}/reabrir", params={"clave": CLAVE, "series_id": str(serie)})
    assert elegido(Pagina(r.text)) == TOMO
    assert elegido(await abrir_editor(serie)) == ""          # abrir sin reanudar empieza en «Según el nombre»


async def test_seguir_revisando_conserva_el_formato(ent):
    serie = await serie_de_prueba(ent)
    await archivos(ent, SIN_MARCA, CON_MARCA)
    p = await con_formato(await abrir_editor(serie), TOMO, marcar=(SIN_MARCA,))
    resumen = await a_resumen(p)
    campos = [("token", resumen.token), ("formato", TOMO)]
    assert re.search(r'class="vinculacion-confirmar".*?name="formato" value="trade_paperback"', resumen.t, re.S)
    async with cliente() as c:
        r = await c.post(f"{RUTA}/confirmar", content=urlencode(campos),
                         headers={"Content-Type": "application/x-www-form-urlencoded", "HX-Request": "true"})
        enlaces = [html.unescape(u) for u in re.findall(r'(?:href|hx-get)="([^"]*asistente/vinculacion\?[^"]*)"', r.text)]
        assert enlaces and all(f"formato={TOMO}" in u for u in enlaces), r.text
        seguir = await c.get(enlaces[0])
    pagina = Pagina(seguir.text)
    assert pagina.oculto("formato") == TOMO
    assert elegido(await a_editor(pagina)) == TOMO
