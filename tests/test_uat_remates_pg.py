# ruff: noqa: F811
"""U56, U57 y U59: las pantallas tal como salen con datos en Postgres."""
from __future__ import annotations

import os
import re
from uuid import uuid4

import pytest
from sqlalchemy import text

from tests._uat import numero, serie
from tests.test_vinculacion_previa_pg import cliente, entorno, url_bd  # noqa: F401
from zascarr.models import ReadingStatus, StoryArc, Wishlist, WishlistStatus
from zascarr.services.arcos import agregar_numero
from zascarr.services.legal import acknowledge

pytestmark = [
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL"),
    pytest.mark.asyncio,
]


async def _deseo(entorno, *, legal: bool):
    async with entorno.banco.fabrica() as s:
        await s.execute(text("TRUNCATE legal_acknowledgments"))
        wid = uuid4()
        s.add(Wishlist(id=wid, series_id=await serie(s, "Faro", 1999), search_query="Faro",
                       status=WishlistStatus.WANTED))
        if legal:
            await acknowledge(s)
        await s.commit()
    return wid


async def test_u56_c01_sin_aviso_legal_dice_que_esta_en_pausa(entorno):
    wid = await _deseo(entorno, legal=False)
    async with cliente() as c:
        html = (await c.get("/ui/wishlist")).text
        fila = (await c.post(f"/ui/wishlist/{wid}/idioma", data={"idioma": "es"})).text
    assert "Búsquedas en pausa hasta que aceptes el aviso legal" in html
    assert "Próximo intento" not in html
    assert f"{wid}" in fila and "Próximo intento" not in fila


async def test_u56_c02_con_aviso_legal_dice_cuando_y_sin_jerga(entorno):
    await _deseo(entorno, legal=True)
    async with cliente() as c:
        html = (await c.get("/ui/wishlist")).text
    assert "Próximo intento: ahora" in html and "Búsquedas en pausa" not in html
    assert "Cupo de política" not in html
    assert "Búsquedas automáticas para completar series: 2 por hora (0 usadas en la última hora)" in html


async def _saga(entorno, *, con_numero: bool):
    aid = uuid4()
    async with entorno.banco.fabrica() as s:
        s.add(StoryArc(id=aid, title="Eclipse"))
        sid = await serie(s, "Faro", 1999)
        for n in "12":
            await numero(s, sid, n)
        if con_numero:
            assert (await agregar_numero(s, aid, serie="Faro", numero="1")).ok
        await s.commit()
    return aid


def _formulario(html: str) -> tuple[int, bool]:
    m = re.search(r'<details class="lista-editar" id="anadir-numero"( open)?>', html)
    assert m, "falta el desplegable"
    return m.start(), bool(m.group(1))


async def test_u57_c01_el_orden_va_antes_que_el_formulario_plegado(entorno):
    aid = await _saga(entorno, con_numero=True)
    async with cliente() as c:
        html = (await c.get(f"/ui/arcos/{aid}")).text
    donde, abierto = _formulario(html)
    assert html.index('<ol class="arco-orden">') < donde and not abierto


async def test_u57_c02_con_error_sale_abierto_y_conserva_lo_escrito(entorno):
    aid = await _saga(entorno, con_numero=True)
    async with cliente() as c:
        html = (await c.post(f"/ui/arcos/{aid}/numeros", data={"serie": "Patrulla", "numero": "7"})).text
    assert _formulario(html)[1]
    assert 'value="Patrulla"' in html and 'value="7"' in html


async def test_u57_c03_una_saga_vacia_sale_con_el_formulario_abierto(entorno):
    aid = await _saga(entorno, con_numero=False)
    async with cliente() as c:
        assert _formulario((await c.get(f"/ui/arcos/{aid}")).text)[1]


async def test_u57_c04_tras_anadir_sigue_abierto(entorno):
    aid = await _saga(entorno, con_numero=True)
    async with cliente() as c:
        r = await c.post(f"/ui/arcos/{aid}/numeros", data={"serie": "Faro", "numero": "2"})
        assert r.status_code == 303
        assert _formulario((await c.get(r.headers["location"])).text)[1]


async def _serie_leida(entorno, *estados):
    async with entorno.banco.fabrica() as s:
        sid = await serie(s, "Faro", 1999)
        for n, e in enumerate(estados, 1):
            await numero(s, sid, str(n), estado=e, pagina=3 if e else 0)
        await s.commit()
    async with cliente() as c:
        return (await c.get(f"/ui/series/{sid}")).text


@pytest.mark.parametrize("estado", [ReadingStatus.COMPLETED, ReadingStatus.READING])
async def test_u59_c01_con_lectura_se_explican_las_marcas(entorno, estado):
    html = await _serie_leida(entorno, estado, None)
    assert "Marcas: ✓ sin leer · i leyendo · sin marca, leído." in html


async def test_u59_c02_sin_lectura_no_hay_leyenda(entorno):
    assert "Marcas:" not in await _serie_leida(entorno, None, None)


async def test_u59_c03_las_marcas_no_cambian(entorno):
    html = await _serie_leida(entorno, ReadingStatus.COMPLETED, ReadingStatus.READING, None)
    assert html.count('<span class="sr"> leído</span>') == 1
    assert html.count('<span class="sr"> leyendo</span>') == 1
