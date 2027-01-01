# ruff: noqa: E501, F811
"""BL-INT7b-4 en el asistente: un número recuperado se enseña, se corrige y nunca se marca solo (Postgres real)."""
from __future__ import annotations

import html
import os
import re
from types import SimpleNamespace
from urllib.parse import urlencode

import pytest

from tests.test_vinculacion_previa_pg import (  # noqa: F401
    CLAVE,
    SECRETO,
    archivos,
    cliente,
    entorno,
    por_nombre,
    previsualizar,
    serie_de_prueba,
    url_bd,
)
from zascarr.models import File, IssueFormat
from zascarr.services.tokens_revision import verificar_token_vinculacion
from zascarr.services.vinculacion_previa import numero_acreditado_de_un_archivo
from zascarr.web import asistente_vinculacion, pendientes

pytestmark = [pytest.mark.asyncio,
              pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere PostgreSQL real")]
RUTA = "/ui/pendientes/carpetas/asistente/vinculacion"
REC, CLARO = "Flash #04 de 6.cbz", "Flash 05.cbz"
AVISO = "Leído del nombre: compruébalo"


@pytest.fixture(autouse=True)
def secreto(monkeypatch):
    monkeypatch.setattr(asistente_vinculacion, "get_settings", lambda: SimpleNamespace(secret_key=SECRETO))


async def revisar(serie, *campos: tuple[str, str]) -> str:
    base = [("clave", CLAVE), ("series_id", str(serie)), ("cursor_actual", "inicio")]
    async with cliente() as c:
        r = await c.post(RUTA + "/revisar", content=urlencode(base + list(campos)),
                         headers={"Content-Type": "application/x-www-form-urlencoded", "HX-Request": "true"})
    assert r.status_code == 200, r.text
    return r.text


def oculto(texto: str, campo: str) -> str:
    return html.unescape(re.search(rf'name="{re.escape(campo)}" value="([^"]*)"', texto).group(1))


def firmados(texto: str) -> dict[str, str]:
    m = re.search(r'name="token" value="([^"]+)"', texto)
    return {a.id: a.numero for a in verificar_token_vinculacion(html.unescape(m.group(1)), SECRETO).archivos} if m else {}


async def test_numero_recuperado_se_muestra_y_se_puede_corregir(entorno):
    serie = await serie_de_prueba(entorno)
    fid = str((await archivos(entorno, REC))[REC])
    a = por_nombre(await previsualizar(serie))[REC]
    assert (a["numero"], a["numero_origen"], a["marcable"], a["marcado"]) == ("4", "recuperado", True, False)
    editor = await revisar(serie, ("vista", "editor"))
    assert AVISO in editor and oculto(editor, f"numero_origen:{fid}") == "recuperado"
    assert re.search(rf'<input id="n-{fid}" type="text"[^>]*value="4"', editor)


async def test_numero_recuperado_no_se_preselecciona(entorno):
    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, REC, CLARO)
    async with cliente() as c:
        r = await c.get(RUTA, params={"clave": CLAVE, "series_id": str(serie), "preparar": 1})
    assert firmados(r.text) == {str(ids[CLARO]): "5"}


async def test_numero_recuperado_no_abre_crear_y_vincular(entorno):
    anio = "Autor Inventado - Flash - Edición Original - 03 - Quendel - 2021.cbz"
    ids = await archivos(entorno, REC, CLARO, anio)
    async with entorno.banco.fabrica() as s:
        assert await numero_acreditado_de_un_archivo(s, ids[REC]) is False
        assert await numero_acreditado_de_un_archivo(s, ids[anio]) is False
        assert await numero_acreditado_de_un_archivo(s, ids[CLARO]) is True


@pytest.mark.parametrize("escrito,esperado", [("7", "7"), ("", None)], ids=["otro", "vacio"])
async def test_correccion_manual_prevalece_sobre_el_recuperado(entorno, escrito, esperado):
    serie = await serie_de_prueba(entorno)
    fid = str((await archivos(entorno, REC))[REC])
    a = por_nombre(await previsualizar(serie, numeros={fid: escrito}))[REC]
    assert (a["numero"] or None, a["numero_origen"]) == (esperado, "persona")
    editor = await revisar(serie, ("vista", "editor"), (f"numero:{fid}", escrito), (f"numero_base:{fid}", "4"),
                           (f"numero_origen:{fid}", "recuperado"))
    assert oculto(editor, f"numero_origen:{fid}") == "persona" and AVISO not in editor


async def test_marcar_todos_incluye_recuperados_y_respeta_conflictos_y_duplicados(entorno):
    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, REC, CLARO, "Flash #06 de 6.cbz", "Flash 06.cbz")
    editor = await revisar(serie, ("accion", "marcar_todos"))
    marcados = set(re.findall(r'name="marcar" value="([^"]+)" checked', editor))
    assert marcados == {str(ids[REC]), str(ids[CLARO])}
    assert AVISO in editor


async def test_volver_del_resumen_conserva_la_procedencia(entorno):
    serie = await serie_de_prueba(entorno)
    fid = str((await archivos(entorno, REC))[REC])
    campos = [("marcar", fid), (f"numero:{fid}", "4"), (f"numero_base:{fid}", "4"), (f"numero_origen:{fid}", "recuperado")]
    resumen = await revisar(serie, ("vista", "resumen"), *campos)
    assert firmados(resumen) == {fid: "4"} and AVISO in resumen
    # El aviso se ve sin desplegar nada; sin números recuperados, la lista sigue plegada.
    assert re.search(r"<details open><summary>Ver los archivos que se vincularán", resumen)
    corregido = await revisar(serie, ("vista", "resumen"), ("marcar", fid), (f"numero:{fid}", "7"), *campos[2:])
    assert firmados(corregido) == {fid: "7"} and AVISO not in corregido
    assert "<details><summary>Ver los archivos que se vincularán" in corregido
    assert oculto(resumen, f"numero_origen:{fid}") == "recuperado"
    vuelta = [(k, oculto(resumen, k)) for k in (f"numero:{fid}", f"numero_base:{fid}", f"numero_origen:{fid}")]
    editor = await revisar(serie, ("vista", "editor"), ("marcar", fid), *vuelta)
    assert oculto(editor, f"numero_origen:{fid}") == "recuperado" and AVISO in editor


async def test_recopilatorio_recuperado_conserva_su_formato(entorno):
    serie, nombre = await serie_de_prueba(entorno), "Flash - Integral 1 de 2.cbz"
    await archivos(entorno, nombre)
    a = por_nombre(await previsualizar(serie))[nombre]
    assert a["numero"] == "1" and a["formato"] != IssueFormat.SINGLE_ISSUE.value


async def test_tarjeta_y_asistente_proponen_el_mismo_numero(entorno):
    serie = await serie_de_prueba(entorno)
    anio = "Autor Inventado - Flash - Edición Original - 03 - Quendel - 2021.cbz"
    ids = await archivos(entorno, REC, CLARO, anio)
    asistente = por_nombre(await previsualizar(serie))
    async with entorno.banco.fabrica() as s:
        for nombre, fid in ids.items():
            f = await s.get(File, fid)
            f.metadata_ = {**f.metadata_, "candidates": [{"series_id": str(serie), "title": "Flash", "score": 0.9}]}
            assert pendientes._suggestion(f)["issue_number"] == asistente[nombre]["numero"], nombre


async def test_numero_recuperado_encuentra_el_numero_ya_existente(entorno):
    """Regresión del contrato: «04» no puede proponer crear otro número si la serie ya tiene el 4."""
    from tests.test_asistente_vinculacion_pg import sembrar_issue
    serie = await serie_de_prueba(entorno)
    await sembrar_issue(entorno.banco, serie, "4")
    await archivos(entorno, REC)
    a = por_nombre(await previsualizar(serie))[REC]
    assert a["numero_origen"] == "recuperado" and a["issue_existente"] is True
