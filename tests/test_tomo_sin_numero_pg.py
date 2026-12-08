# ruff: noqa: E501, F401, F811
"""BL-UX2: terminar un tomo sin número desde «Buscar edición en las fuentes».
Contrato: `docs/design/especificacion-BL-UX2.md`. Postgres real y ficheros reales; se saltan sin `TEST_DATABASE_URL`."""
from __future__ import annotations

import os
import re
from types import SimpleNamespace
from uuid import UUID

import pytest
from sqlalchemy import select

from tests.test_asistente_carpetas_pg import RUTA, visible
from tests.test_vinculacion_previa_pg import (  # noqa: F401  (fixtures y ayudas compartidas)
    CLAVE,
    SECRETO,
    archivos,
    cliente,
    entorno,
    huella_disco,
    instantanea,
    serie_de_prueba,
    url_bd,
)
from zascarr.models import File, Issue, IssueFormat, Series, SeriesKind
from zascarr.web import asistente_carpetas, desvinculacion

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)"),
]

PREGUNTA = "El nombre de este archivo no trae número. ¿Qué es?"
OBRA = "Es la obra entera (un solo tomo)"
SUELTO = "Es un especial o un tomo suelto de la serie"
YA_TIENE = "Esta serie ya tiene su tomo vinculado."
SIN_MOVER = "El archivo se vincula sin moverlo ni renombrarlo."
QUEDA_UNICO = "La serie queda como tomo único (completa)."
HECHO = "Vinculado. No se ha movido ni renombrado nada."
POR_CONFIRMAR = "falta confirmar su número"
TOMO = "Flash - La obra completa.cbz"


@pytest.fixture(autouse=True)
def _secreto(monkeypatch):
    ajustes = lambda: SimpleNamespace(secret_key=SECRETO)  # noqa: E731
    monkeypatch.setattr(asistente_carpetas, "get_settings", ajustes)
    monkeypatch.setattr(desvinculacion, "get_settings", ajustes)


async def pantalla(serie: UUID, archivo: UUID) -> str:
    """La pantalla que sigue a «Usar esta serie», con alcance «un archivo»."""
    async with cliente() as c:
        r = await c.get(f"{RUTA}/alta/resultado", params={"clave": CLAVE, "series_id": str(serie), "archivo": str(archivo)})
    assert r.status_code == 200, r.text
    return r.text


async def vincular(serie: UUID, archivo: UUID, que: str, titulo: str = "Flash", formato: str = "trade_paperback"):
    async with cliente() as c:
        return await c.post(f"{RUTA}/sin-numero", headers={"HX-Request": "true"}, data={
            "clave": CLAVE, "archivo": str(archivo), "series_id": str(serie), "que": que, "titulo": titulo, "formato": formato})


async def publicaciones(entorno, serie: UUID) -> list[Issue]:
    async with entorno.banco.fabrica() as s:
        return list((await s.execute(select(Issue).where(Issue.series_id == serie))).scalars())


async def fila(entorno, modelo, id_):
    async with entorno.banco.fabrica() as s:
        return await s.get(modelo, id_)


async def preparar(entorno, nombre: str = TOMO, **serie) -> tuple[UUID, UUID]:
    sid = await serie_de_prueba(entorno, **serie)
    return sid, (await archivos(entorno, nombre))[nombre]


# ── R1 y R2. Qué se ofrece ──────────────────────────────────────────────────────────────────────

async def test_usar_una_serie_sin_numero_ofrece_lo_mismo(entorno):
    sid, fid = await preparar(entorno)
    antes = await instantanea(entorno.banco)
    t = visible(await pantalla(sid, fid))
    assert PREGUNTA in t and OBRA in t and SUELTO in t and POR_CONFIRMAR not in t
    assert await instantanea(entorno.banco) == antes                       # enseñar no escribe


async def test_las_dos_opciones_llegan_plegadas(entorno):
    sid, fid = await preparar(entorno)
    html = await pantalla(sid, fid)
    plegadas = re.findall(r'<details class="sin-numero-opcion"[^>]*>', html)
    assert len(plegadas) == 2 and not any(" open" in d for d in plegadas)
    t = visible(html)
    assert t.count(SIN_MOVER) == 2 and t.count(QUEDA_UNICO) == 1
    formatos = [re.findall(r'<option value="([a-z_]+)"', bloque) for bloque in re.findall(r"<select name=\"formato\".*?</select>", html, re.S)]
    assert formatos == [["graphic_novel", "trade_paperback", "hardcover", "album", "manga_tankobon"],
                        ["graphic_novel", "trade_paperback", "hardcover", "omnibus"]]


@pytest.mark.parametrize("nombre", ["Flash 01 (1987).cbz", "Flash 01-12 (1987).cbz", "Flash #123456789012345678901 (1987).cbz"])
async def test_con_numero_paquete_o_numero_no_valido_no_se_ofrece(entorno, nombre):
    sid, fid = await preparar(entorno, nombre)
    t = visible(await pantalla(sid, fid))
    assert PREGUNTA not in t and OBRA not in t
    assert (await vincular(sid, fid, "obra")).status_code == 409
    assert (await fila(entorno, File, fid)).issue_id is None


async def test_las_opciones_dependen_de_la_serie(entorno):
    # Con otra publicación ya no puede ser «la obra entera»; una serie de tomo único no admite sueltos.
    sid, fid = await preparar(entorno)
    async with entorno.banco.fabrica() as s:
        s.add(Issue(series_id=sid, issue_number="1", format=IssueFormat.SINGLE_ISSUE))
        await s.commit()
    t = visible(await pantalla(sid, fid))
    assert OBRA not in t and SUELTO in t
    assert (await vincular(sid, fid, "obra")).status_code == 409

    unica = await serie_de_prueba(entorno, "Flash único", 1990, kind=SeriesKind.ONE_SHOT)
    t = visible(await pantalla(unica, fid))
    assert OBRA in t and SUELTO not in t
    async with entorno.banco.fabrica() as s:
        i = Issue(series_id=unica, format=IssueFormat.GRAPHIC_NOVEL, title="Flash")
        s.add(i)
        await s.flush()
        otro = await s.get(File, (await archivos(entorno, "Flash - copia.cbz"))["Flash - copia.cbz"])
        otro.issue_id = i.id
        await s.commit()
    t = visible(await pantalla(unica, fid))
    assert YA_TIENE in t and OBRA not in t and SUELTO not in t


# ── R3. Al confirmar ────────────────────────────────────────────────────────────────────────────

async def test_la_obra_entera_vincula_sin_mover_y_marca_tomo_unico(entorno):
    sid, fid = await preparar(entorno)
    antes = huella_disco(entorno.lib)
    r = await vincular(sid, fid, "obra", titulo="La obra completa")
    assert r.status_code == 200, r.text
    assert HECHO in visible(r.text)
    (issue,) = await publicaciones(entorno, sid)
    assert issue.issue_number is None and issue.title == "La obra completa" and issue.format == IssueFormat.TRADE_PAPERBACK
    f = await fila(entorno, File, fid)
    assert f.issue_id == issue.id and f.metadata_["vinculo"]["serie_id"] == str(sid)
    assert (await fila(entorno, Series, sid)).kind == SeriesKind.ONE_SHOT
    assert huella_disco(entorno.lib) == antes and f.file_name == TOMO


async def test_el_especial_vincula_sin_mover_y_no_cambia_la_serie(entorno):
    sid, fid = await preparar(entorno)
    antes = huella_disco(entorno.lib)
    r = await vincular(sid, fid, "suelto", titulo="Especial", formato="omnibus")
    assert r.status_code == 200, r.text
    (issue,) = await publicaciones(entorno, sid)
    assert issue.issue_number is None and issue.format == IssueFormat.OMNIBUS
    assert (await fila(entorno, File, fid)).issue_id == issue.id
    assert (await fila(entorno, Series, sid)).kind == SeriesKind.REGULAR
    assert huella_disco(entorno.lib) == antes


async def test_si_algo_cambio_no_se_escribe_nada(entorno):
    sid, fid = await preparar(entorno)
    (entorno.lib / "Comics/Flash (1987)" / TOMO).unlink()                   # ya no está en disco
    antes = await instantanea(entorno.banco)
    r = await vincular(sid, fid, "obra")
    assert r.status_code == 409 and "No se ha vinculado nada" in visible(r.text)
    for malo in ({"titulo": "  "}, {"formato": "single_issue"}, {"que": "otra"}):
        assert (await vincular(sid, fid, **{"que": "obra", **malo})).status_code in (400, 409, 422)
    assert await instantanea(entorno.banco) == antes


async def test_el_resultado_ofrece_desvincular(entorno):
    sid, fid = await preparar(entorno)
    r = await vincular(sid, fid, "obra")
    t = visible(r.text)
    assert "Desvincular" in t and "Deshacer" not in t and "Volver a «Por revisar»" in t
    assert f'href="/ui/series/{sid}/archivos/{fid}/deshacer"' in r.text and f'href="/ui/series/{sid}"' in r.text


async def test_desvincular_y_repetir_no_duplica_la_publicacion(entorno):
    sid, fid = await preparar(entorno)
    assert (await vincular(sid, fid, "obra", titulo="Primer título")).status_code == 200
    (issue,) = await publicaciones(entorno, sid)
    async with cliente() as c:
        previa = await c.get(f"/ui/series/{sid}/archivos/{fid}/deshacer")
        token = re.search(r'name="token" value="([^"]+)"', previa.text)
        assert token, previa.text
        r = await c.post(f"/ui/series/{sid}/archivos/{fid}/deshacer", data={"token": token.group(1)})
    assert r.status_code in (200, 303), r.text
    assert (await fila(entorno, File, fid)).issue_id is None
    # Se repite cambiando el título y el formato: la misma publicación, con lo elegido ahora.
    assert (await vincular(sid, fid, "obra", titulo="Título corregido", formato="hardcover")).status_code == 200
    (otra,) = await publicaciones(entorno, sid)
    assert otra.id == issue.id and otra.title == "Título corregido" and otra.format == IssueFormat.HARDCOVER


# ── R4 ──────────────────────────────────────────────────────────────────────────────────────────

async def test_elegir_otra_serie_avisa_de_que_el_especial_se_mueve(entorno):
    _sid, fid = await preparar(entorno)
    async with cliente() as c:
        r = await c.get(f"/ui/pendientes/{fid}/buscar-serie", params={"q": "Flash"})
    t = visible(r.text)
    assert "Mueve el archivo a la carpeta «Especiales» de la serie y crea la publicación sin número." in t
    assert "No mueve ni renombra el archivo" not in t
