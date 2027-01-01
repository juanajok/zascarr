# ruff: noqa: E501, F401, F811
"""BL-ALTA1 (R6): la revisión de vinculación con alcance «un archivo». Contrato: `docs/design/especificacion-BL-ALTA1.md`.
Postgres real y ficheros reales; se saltan sin `TEST_DATABASE_URL`."""
from __future__ import annotations

import os
import re

import httpx
import pytest
from sqlalchemy import text

from tests.test_asistente_vinculacion_pg import (  # noqa: F401  (fixtures y ayudas compartidas)
    RUTA,
    Pagina,
    _secreto_en_el_asistente,
    abrir_editor,
    enviar,
)
from tests.test_vinculacion_previa_pg import (  # noqa: F401
    CLAVE,
    SECRETO,
    archivos,
    cliente,
    entorno,
    huella_disco,
    serie_de_prueba,
    url_bd,
)

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)"),
]

CORROBORA = "El título coincide con la serie sugerida y el año o el volumen lo corroboran."
NO_TIENE_EL_TITULO = "no tiene el título de su serie sugerida"


class PaginaDeArchivo(Pagina):
    """La página del asistente con alcance «un archivo»: reenvía también el `archivo` oculto, como el navegador."""

    def formulario(self, **kw) -> list[tuple[str, str]]:
        return [*super().formulario(**kw), ("archivo", self.oculto("archivo"))]

    async def reenviar(self, **kw) -> PaginaDeArchivo:
        r = await enviar(self.formulario(**kw))
        assert r.status_code == 200, r.text
        return PaginaDeArchivo(r.text, self.clave)


async def abrir_archivo(serie, archivo_id, clave: str = CLAVE) -> PaginaDeArchivo:
    async with cliente() as c:
        r = await c.get(RUTA, params={"clave": clave, "series_id": str(serie), "archivo": str(archivo_id)})
    assert r.status_code == 200, r.text
    return PaginaDeArchivo(r.text, clave)


async def test_la_revision_de_un_archivo_solo_trae_ese_archivo_sin_marcar(entorno):
    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, "Flash 01 (1987).cbz", "Flash 02 (1987).cbz", "Flash 03 (1987).cbz")
    p = await abrir_archivo(serie, ids["Flash 02 (1987).cbz"])
    assert [f.nombre for f in p.filas] == ["Flash 02 (1987).cbz"]
    assert not p.filas[0].marcado and p.oculto("archivo") == str(ids["Flash 02 (1987).cbz"])


async def test_las_senales_de_carpeta_se_calculan_con_ese_archivo(entorno):
    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, "Flash 01 (1987).cbz", "Otro 02 (1987).cbz")
    solo_flash = await abrir_archivo(serie, ids["Flash 01 (1987).cbz"])
    assert CORROBORA in solo_flash.visible and NO_TIENE_EL_TITULO not in solo_flash.visible
    solo_otro = await abrir_archivo(serie, ids["Otro 02 (1987).cbz"])
    assert NO_TIENE_EL_TITULO in solo_otro.visible and CORROBORA not in solo_otro.visible
    entera = await abrir_editor(serie)
    assert NO_TIENE_EL_TITULO in entera.visible and CORROBORA not in entera.visible and len(entera.filas) == 2


async def test_la_revision_de_un_archivo_ofrece_el_selector_de_formato(entorno):
    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, "Flash 01 (1987).cbz", "Flash 02 (1987).cbz")
    p = await abrir_archivo(serie, ids["Flash 02 (1987).cbz"])
    assert [f.nombre for f in p.filas] == ["Flash 02 (1987).cbz"]
    assert 'id="vinc-formato"' in p.t and "Formato de los números" in p.visible


async def test_vincular_un_archivo_no_mueve_ni_renombra(entorno):
    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, "Flash 01 (1987).cbz", "Flash 02 (1987).cbz", "Flash 03 (1987).cbz")
    antes = huella_disco(entorno.lib)
    p = await abrir_archivo(serie, ids["Flash 02 (1987).cbz"])
    p = await p.reenviar(marcar=["Flash 02 (1987).cbz"])
    assert p.token, p.visible
    assert "Guardar borrador" not in p.visible and "Guardar y salir" not in p.visible
    assert p.oculto("archivo") == str(ids["Flash 02 (1987).cbz"])
    respuesta = await enviar(p.formulario() + [("vista", "editor")])
    editor = PaginaDeArchivo(respuesta.text, p.clave)
    assert [f.nombre for f in editor.filas] == ["Flash 02 (1987).cbz"]
    assert editor.filas[0].marcado
    assert "Guardar borrador" not in editor.visible and "Guardar y salir" not in editor.visible
    p = await editor.reenviar()
    assert p.token, p.visible
    async with cliente() as c:
        r = await c.post(f"{RUTA}/confirmar", data={"token": p.token}, headers={"HX-Request": "true"})
    assert r.status_code == 200, r.text
    async with entorno.banco.fabrica() as s:
        vinculados = {n: i for n, i in (await s.execute(text("SELECT file_name, issue_id FROM files"))).all()}
        rutas = {n: ruta for n, ruta in (await s.execute(text("SELECT file_name, file_path FROM files"))).all()}
    assert vinculados["Flash 02 (1987).cbz"] is not None
    assert vinculados["Flash 01 (1987).cbz"] is None and vinculados["Flash 03 (1987).cbz"] is None
    assert huella_disco(entorno.lib) == antes
    assert all(ruta.endswith(f"/{n}") for n, ruta in rutas.items())


async def test_el_resultado_de_un_archivo_no_vuelve_a_las_carpetas(entorno):
    serie = await serie_de_prueba(entorno)
    ids = await archivos(entorno, "Flash 01 (1987).cbz", "Flash 02 (1987).cbz")
    p = await abrir_archivo(serie, ids["Flash 02 (1987).cbz"])
    p = await p.reenviar(marcar=["Flash 02 (1987).cbz"])
    async with cliente() as c:
        r = await c.post(f"{RUTA}/confirmar", data={"token": p.token}, headers={"HX-Request": "true"})
        guardado = re.search(r'href="([^"]*/resultado\?ref=[^"]+)"', r.text)
        assert guardado, r.text
        g = await c.get(guardado.group(1).replace("&amp;", "&"))
    assert g.status_code == 200, g.text
    for pagina in (r.text, g.text):
        visto = Pagina(pagina).visible
        assert "Volver a las carpetas" not in visto and "Seguir revisando esta carpeta" not in visto
        assert "Volver a «Por revisar»" in visto
