# ruff: noqa: F811
"""U54: pedir un número desde su ficha."""
from __future__ import annotations

import os

import pytest

from tests._uat import numero, serie
from tests.test_vinculacion_previa_pg import cliente, entorno, url_bd  # noqa: F401

from sqlalchemy import select, text

from zascarr.models import Wishlist, WishlistStatus
from zascarr.services.legal import acknowledge

pytestmark = [
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL"),
    pytest.mark.asyncio,
]


async def _caso(entorno, *, archivo=False, legal=True):
    async with entorno.banco.fabrica() as s:
        await s.execute(text("TRUNCATE legal_acknowledgments"))
        sid = await serie(s, "Faro", 1999)
        ruta = entorno.lib / "1.cbz"
        ruta.write_bytes(b"x")
        iid = await numero(s, sid, "1", archivo=archivo, ruta=str(ruta))
        if legal:
            await acknowledge(s)
        await s.commit()
    return f"/ui/series/{sid}/numero/{iid}", iid


async def _deseos(entorno):
    async with entorno.banco.fabrica() as s:
        return (await s.execute(select(Wishlist))).scalars().all()


async def test_u54_c01_sin_archivo_se_puede_pedir(entorno):
    url, iid = await _caso(entorno)
    async with cliente() as c:
        html = (await c.get(url)).text
        assert f'action="{url}/pedir"' in html and "Añadir a Deseados" in html
        r = await c.post(f"{url}/pedir")
        assert r.status_code == 303
        assert "Añadido a Deseados" in (await c.get(r.headers["location"])).text
    deseos = await _deseos(entorno)
    assert [(d.issue_id, d.status) for d in deseos] == [(iid, WishlistStatus.WANTED)]


async def test_u54_c01_exige_el_aviso_legal(entorno):
    url, _ = await _caso(entorno, legal=False)
    async with cliente() as c:
        r = await c.post(f"{url}/pedir", headers={"Accept": "text/html"})
    assert r.status_code == 303 and r.headers["location"].startswith("/ui/legal")
    assert await _deseos(entorno) == []


async def test_u54_c02_si_ya_esta_pedido_lo_dice_y_no_se_duplica(entorno):
    url, _ = await _caso(entorno)
    async with cliente() as c:
        await c.post(f"{url}/pedir")
        await c.post(f"{url}/pedir")
        html = (await c.get(url)).text
    assert len(await _deseos(entorno)) == 1
    assert "Ya está en Deseados" in html and f'action="{url}/pedir"' not in html


async def test_u54_c02_un_deseo_de_la_serie_por_numero_tambien_cuenta(entorno):
    from zascarr.models import Issue, WishlistOrigin

    url, iid = await _caso(entorno)
    async with entorno.banco.fabrica() as s:
        sid = (await s.get(Issue, iid)).series_id
        s.add(Wishlist(series_id=sid, numero=1, origen=WishlistOrigin.POLITICA))
        await s.commit()
    async with cliente() as c:
        assert "Ya está en Deseados" in (await c.get(url)).text


async def test_u54_c03_en_la_biblioteca_no_aparece(entorno):
    url, _ = await _caso(entorno, archivo=True)
    async with cliente() as c:
        html = (await c.get(url)).text
        assert "/pedir" not in html and "Ya está en Deseados" not in html
        await c.post(f"{url}/pedir")
    assert await _deseos(entorno) == []
