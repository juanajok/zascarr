# ruff: noqa: F811
"""U47: un número leído ofrece «Volver a leer»."""
from __future__ import annotations

import os

import pytest

from tests._uat import numero, serie
from tests.test_vinculacion_previa_pg import cliente, entorno, url_bd  # noqa: F401

from zascarr.models import Issue, ReadingProgress, ReadingStatus

pytestmark = [
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL"),
    pytest.mark.asyncio,
]


def _cbz(ruta):
    import io
    import zipfile

    from PIL import Image

    with zipfile.ZipFile(ruta, "w") as z:
        for i in range(1, 9):
            b = io.BytesIO()
            Image.new("RGB", (20, 30)).save(b, "JPEG")
            z.writestr(f"{i:02d}.jpg", b.getvalue())
    return str(ruta)


async def _ficha(entorno, estado, pagina):
    async with entorno.banco.fabrica() as s:
        sid = await serie(s, "Faro")
        iid = await numero(s, sid, "1", estado=estado, pagina=pagina,
                           ruta=_cbz(entorno.lib / "1.cbz"))
        await s.commit()
    async with cliente() as c:
        return iid, (await c.get(f"/ui/series/{sid}/numero/{iid}")).text


def _boton(html):
    return " ".join(html.split('class="btn primary sm"')[1].split("</a>")[0].split())


async def test_u47_c01_leido_ofrece_volver_a_leer_desde_el_principio(entorno):
    _, html = await _ficha(entorno, ReadingStatus.COMPLETED, 8)
    assert "Volver a leer" in _boton(html) and "?desde=inicio" in _boton(html)
    destino = _boton(html).split('href="')[1].split('"')[0]
    async with cliente() as c:
        assert 'data-pagina="1"' in (await c.get(destino)).text
        assert 'data-pagina="8"' in (await c.get(destino.split("?")[0])).text


async def test_u47_c02_abrirlo_no_cambia_la_lectura(entorno):
    from sqlalchemy import select

    iid, html = await _ficha(entorno, ReadingStatus.COMPLETED, 8)
    async with cliente() as c:
        await c.get(_boton(html).split('href="')[1].split('"')[0])
    async with entorno.banco.fabrica() as s:
        p = (await s.execute(select(ReadingProgress).where(
            ReadingProgress.issue_id == iid))).scalar_one()
        assert await s.get(Issue, iid) is not None
    assert p.status is ReadingStatus.COMPLETED and p.current_page == 8


async def test_u47_c03_leyendo_sigue_diciendo_continuar(entorno):
    _, html = await _ficha(entorno, ReadingStatus.READING, 5)
    assert "Continuar (pág. 5)" in _boton(html) and "desde=inicio" not in _boton(html)


async def test_u47_c04_la_explicacion_nombra_el_mismo_boton(entorno):
    _, html = await _ficha(entorno, ReadingStatus.COMPLETED, 8)
    assert "«Leer» abrirá" not in html and "«Continuar» abrirá" not in html
