# ruff: noqa: E501, F811
"""BL-UX8: añadir y vincular un tomo SIN número en tres pasos. Contrato: `docs/design/especificacion-BL-UX8.md`.
Postgres real, fuentes SIMULADAS, biblioteca real en un directorio temporal. Se saltan sin `TEST_DATABASE_URL`."""
from __future__ import annotations

import os
import re
from types import SimpleNamespace

import pytest

from tests.test_asistente_carpetas_pg import tokens_de, visible
from tests.test_descubrimiento_grupo_pg import SECRETO, res, url_bd  # noqa: F401
from tests.test_ux3_pg import _cuenta, _vincular, buscar, elegir, entorno, preparar  # noqa: F401
from tests.test_vinculacion_previa_pg import archivos, cliente, huella_disco
from zascarr.models import MetadataSource
from zascarr.services.tomo_sin_numero import SinNumeroError
from zascarr.web import desvinculacion as web_desv
from zascarr.web import discovery

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [pytest.mark.asyncio, pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")]

TOMO = "Flash - La obra completa.cbz"
OBRA = "Vincular como obra entera"
SUELTO = "Vincular como tomo suelto de la serie"
SOLO = "«Solo crear la serie» no vincula ningún archivo."


async def _vista(entorno, nombre: str = TOMO) -> tuple[str, str]:
    """El archivo elegido y el HTML de la vista previa."""
    ids = await archivos(entorno, nombre)
    entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "9", "Flash", 1987)]
    id_ = str(ids[nombre])
    cand = tokens_de((await buscar(id_)).text)[0]
    return id_, (await elegir(id_, cand, tradition="american")).text


def _token(t: str) -> str:
    return re.search(r'name="token" value="([^"]+)"', t).group(1)


async def _valor(entorno, sql: str):
    from sqlalchemy import text
    async with entorno.banco.fabrica() as s:
        return (await s.execute(text(sql))).one()


class TestR1:

    async def test_sin_numero_la_vista_previa_ofrece_las_dos_vinculaciones(self, entorno):
        _, html = await _vista(entorno)
        t = visible(html)
        assert "El nombre de este archivo no trae número" in t and OBRA in t and SUELTO in t
        assert f"se vinculará «{TOMO}»" in t and "El archivo se queda en su sitio y conserva su nombre." in t
        assert "Crear serie vacía" not in t

    async def test_con_numero_paquete_o_serie_existente_no_se_ofrecen(self, entorno):
        ids = await archivos(entorno, TOMO)
        entorno.fuentes.resultados = [res(MetadataSource.COMIC_VINE, "9", "Flash", 1987)]
        tomo = str(ids[TOMO])
        cand_tomo = tokens_de((await buscar(tomo)).text)[0]                      # antes de que la serie exista
        id_, _, cand = await preparar(entorno)
        numerado = (await elegir(id_, cand, tradition="american")).text
        assert OBRA not in visible(numerado)
        _, html = await _vista(entorno, "Flash 01-12 (1987).cbz")
        assert OBRA not in visible(html)
        await _vincular(_token(numerado))                                         # ahora la serie ya existe
        assert OBRA not in visible((await elegir(tomo, cand_tomo, tradition="american")).text)


class TestR2:

    async def test_nada_llega_preseleccionado_y_solo_hay_un_principal(self, entorno):
        _, html = await _vista(entorno)
        form = html.split('hx-post="/ui/descubrir/crear-y-vincular')[1].split("</form>")[0]
        assert 'type="radio"' not in form and "checked" not in form
        assert html.count('class="primary"') == 1 and 'value="obra" class="primary"' in form and 'value="suelto"' in form

    async def test_no_se_dice_que_no_vincula_junto_a_los_botones(self, entorno):
        _, html = await _vista(entorno)
        t = visible(html)
        assert "Crear la serie no vincula ningún archivo" not in t and "serie vacía" not in t and SOLO in t

    async def test_solo_crear_la_serie_sigue_sin_vincular(self, entorno):
        id_, html = await _vista(entorno)
        assert "Solo crear la serie" in visible(html)
        async with cliente() as c:
            r = await c.post("/ui/descubrir/crear", data={"token": _token(html)}, headers={"HX-Request": "true"})
        assert r.status_code == 200 and await _cuenta(entorno.banco, "files", f"id = '{id_}' AND issue_id IS NOT NULL") == 0


class TestR3:

    async def test_por_defecto_titulo_de_la_serie_y_novela_grafica(self, entorno):
        _, html = await _vista(entorno)
        assert "Se guardará como novela gráfica" in visible(html)
        await _vincular(_token(html), que="obra", titulo="Flash", formato="graphic_novel")
        assert tuple(await _valor(entorno, "SELECT title, format::text, issue_number FROM issues")) == ("Flash", "graphic_novel", None)

    async def test_titulo_y_formato_cambiados_se_guardan(self, entorno):
        _, html = await _vista(entorno)
        assert 'name="titulo"' in html and 'value="hardcover"' in html and 'value="omnibus"' not in html
        await _vincular(_token(html), que="obra", titulo="Integral", formato="hardcover")
        assert tuple(await _valor(entorno, "SELECT title, format::text FROM issues")) == ("Integral", "hardcover")

    async def test_un_formato_que_no_vale_no_escribe_el_vinculo(self, entorno):
        id_, html = await _vista(entorno)
        r = await _vincular(_token(html), que="obra", titulo="Flash", formato="single_issue")
        assert "el archivo no se ha vinculado" in visible(r.text)
        assert await _cuenta(entorno.banco, "issues") == 0
        assert await _cuenta(entorno.banco, "files", f"id = '{id_}' AND issue_id IS NOT NULL") == 0


class TestR4:

    async def test_la_obra_entera_crea_vincula_sin_mover_y_marca_tomo_unico(self, entorno):
        id_, html = await _vista(entorno)
        antes = huella_disco(entorno.lib)
        r = await _vincular(_token(html), que="obra", titulo="Flash", formato="graphic_novel")
        t = visible(r.text)
        assert f"Se creó la serie «Flash» y se vinculó «{TOMO}» como obra entera" in t
        assert "No se ha movido ni renombrado nada" in t and "Desvincular" in t
        assert huella_disco(entorno.lib) == antes
        assert (await _valor(entorno, "SELECT kind::text FROM series"))[0] == "one_shot"
        assert await _cuenta(entorno.banco, "files", f"id = '{id_}' AND issue_id IS NOT NULL") == 1

    async def test_el_tomo_suelto_no_marca_la_serie(self, entorno):
        _, html = await _vista(entorno)
        r = await _vincular(_token(html), que="suelto", titulo="Flash", formato="trade_paperback")
        assert "como tomo suelto" in visible(r.text)
        assert (await _valor(entorno, "SELECT kind::text FROM series"))[0] == "regular"

    async def test_si_la_vinculacion_falla_queda_la_serie_con_salidas(self, entorno, monkeypatch):
        id_, html = await _vista(entorno)

        async def falla(*a, **k):
            raise SinNumeroError("Simulado. No se ha vinculado nada.")
        monkeypatch.setattr(discovery, "vincular_sin_numero", falla)
        t = visible((await _vincular(_token(html), que="obra", titulo="Flash", formato="graphic_novel")).text)
        assert "Se creó la serie «Flash», pero el archivo no se ha vinculado: Simulado." in t
        assert "Es la obra entera (un solo tomo)" in t and "Deshacer la creación de la serie" in t
        assert await _cuenta(entorno.banco, "series") == 1
        assert await _cuenta(entorno.banco, "files", f"id = '{id_}' AND issue_id IS NOT NULL") == 0

    async def test_repetir_no_duplica(self, entorno):
        _, html = await _vista(entorno)
        datos = {"que": "obra", "titulo": "Flash", "formato": "graphic_novel"}
        await _vincular(_token(html), **datos)
        assert "Ya estaba vinculado" in visible((await _vincular(_token(html), **datos)).text)
        assert await _cuenta(entorno.banco, "series") == 1 and await _cuenta(entorno.banco, "issues") == 1

    async def test_el_archivo_sale_del_comprobante(self, entorno):
        ids = await archivos(entorno, "Flash - Otro.cbz")
        id_, html = await _vista(entorno)
        await _vincular(_token(html), que="obra", titulo="Flash", formato="graphic_novel", archivo=str(ids["Flash - Otro.cbz"]))
        assert await _cuenta(entorno.banco, "files", f"id = '{id_}' AND issue_id IS NOT NULL") == 1
        assert await _cuenta(entorno.banco, "files", "issue_id IS NOT NULL") == 1

    async def test_el_resultado_permite_desvincular(self, entorno, monkeypatch):
        monkeypatch.setattr(web_desv, "get_settings", lambda: SimpleNamespace(secret_key=SECRETO))
        id_, html = await _vista(entorno)
        r = await _vincular(_token(html), que="obra", titulo="Flash", formato="graphic_novel")
        url = re.search(r'href="(/ui/series/[^"]+/archivos/[^"]+/deshacer)"', r.text).group(1)
        async with cliente() as c:
            assert (await c.get(url)).status_code == 200
