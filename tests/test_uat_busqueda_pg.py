# ruff: noqa: F811
"""U49: buscar series por palabras sueltas y por año."""
from __future__ import annotations

import os

import pytest

from tests._uat import numero, serie
from tests.test_vinculacion_previa_pg import cliente, entorno, url_bd  # noqa: F401

from zascarr.services.colecciones import pagina_series_sin_coleccion
from zascarr.services.review import ReviewService
from zascarr.services.series import SeriesService
from zascarr.services.wishlist import WishlistService

pytestmark = [
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL"),
    pytest.mark.asyncio,
]


async def _sembrar(entorno):
    async with entorno.banco.fabrica() as s:
        for t, a in (("Capitana Nébula", 2016), ("Capitana Nébula", 2021),
                     ("El farero y la cuchara", 1999), ("Blade Runner 2019", 2019)):
            await numero(s, await serie(s, t, a), "1")
        await s.commit()


async def _buscar(entorno, texto):
    async with entorno.banco.fabrica() as s:
        filas, total, _ = await SeriesService(s).list_series_paginado(page_size=50, search=texto)
    assert total == len(filas)
    return sorted((x.title, x.start_year) for x in filas)


async def test_u49_c01_todas_las_palabras_en_cualquier_orden(entorno):
    await _sembrar(entorno)
    assert len(await _buscar(entorno, "nebula CAPITANA")) == 2
    assert await _buscar(entorno, "farero cuchara") == [("El farero y la cuchara", 1999)]
    assert await _buscar(entorno, "farero nebula") == []
    assert len(await _buscar(entorno, "apitan")) == 2   # los parciales siguen valiendo


async def test_u49_c02_el_anio_de_inicio_cuenta(entorno):
    await _sembrar(entorno)
    assert await _buscar(entorno, "capitana 2021") == [("Capitana Nébula", 2021)]
    assert await _buscar(entorno, "Capitana Nébula (2016)") == [("Capitana Nébula", 2016)]
    assert await _buscar(entorno, "blade 2019") == [("Blade Runner 2019", 2019)]


async def test_u49_c03_solo_signos_no_es_toda_la_biblioteca(entorno):
    await _sembrar(entorno)
    assert await _buscar(entorno, "%") == [] and await _buscar(entorno, "_") == []
    assert len(await _buscar(entorno, "   ")) == 4


async def test_u49_c04_la_misma_regla_en_las_demas_pantallas(entorno):
    await _sembrar(entorno)
    async with entorno.banco.fabrica() as s:
        assert len(await WishlistService(s).search_series("nebula capitana")) == 2
        assert len(await ReviewService(s).search_series("nebula 2021")) == 1
        assert (await pagina_series_sin_coleccion(s, q="nebula capitana")).total == 2
        assert await WishlistService(s).search_series("%") == []


async def _con_articulos(entorno):
    async with entorno.banco.fabrica() as s:
        for t, a in (("The Sandman", 1989), ("ESPADA DEL INMORTAL, LA", 1997), ("Fury", 2001)):
            await numero(s, await serie(s, t, a), "1")
        await s.commit()


@pytest.mark.parametrize("texto", ["sandman the", "The Sandman", "Sandman, The", "sandman the 1989", "1989 THE sandman"])
async def test_u60_c01_el_articulo_vale_en_cualquier_sitio(entorno, texto):
    await _con_articulos(entorno)
    assert await _buscar(entorno, texto) == [("The Sandman", 1989)]


@pytest.mark.parametrize("texto", ["ESPADA DEL INMORTAL, LA 1997", "inmortal la espada"])
async def test_u60_c01_el_articulo_pospuesto_con_anio(entorno, texto):
    await _con_articulos(entorno)
    assert await _buscar(entorno, texto) == [("ESPADA DEL INMORTAL, LA", 1997)]


async def test_u60_c02_solo_articulos_como_hasta_ahora(entorno):
    await _con_articulos(entorno)
    assert await _buscar(entorno, "the") == [("The Sandman", 1989)]
    assert await _buscar(entorno, "la the") == []


async def test_u60_c03_lo_demas_sigue_siendo_obligatorio(entorno):
    await _con_articulos(entorno)
    assert await _buscar(entorno, "sandman the 1997") == []
    assert await _buscar(entorno, "sandman the fury") == []


async def test_u49_c05_sin_resultados_ofrece_descubrir(entorno):
    await _sembrar(entorno)
    async with cliente() as c:
        html = (await c.get("/ui/biblioteca?q=Ada+Solís")).text
        otra = (await c.get("/ui/biblioteca?genre=nada")).text
    assert "Sin resultados" in html and "Limpiar filtros" in html
    assert 'href="/ui/descubrir?q=Ada%20Sol%C3%ADs"' in html
    assert "/ui/descubrir?q=" not in otra
