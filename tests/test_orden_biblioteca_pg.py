# ruff: noqa: E501
"""BL-INF11 (#628): criterios de orden de la biblioteca con Postgres real."""
from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from tests._pg import bd_efimera_sync, migrar_a_head
from tests.test_revision_carpetas_pg import Banco
from zascarr.models import (
    ComicTradition,
    Creator,
    CreatorRole,
    EditionKind,
    Issue,
    IssueCreator,
    Series,
)
from zascarr.services.series import SeriesService
from zascarr.services.wishlist import WishlistService

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")


@pytest.fixture(scope="module")
def url_bd():
    with bd_efimera_sync(URL) as url:
        migrar_a_head(url)
        yield url


@pytest.fixture
async def entorno(url_bd):
    banco = Banco(url_bd)
    await banco.limpiar()
    yield banco
    await banco.cerrar()


async def _sembrar(entorno):
    async with entorno.fabrica() as s:
        s.add_all([
            Series(id=uuid4(), title="Alfa", sort_title="alfa", start_year=2000,
                   tradition=ComicTradition.AMERICAN, created_at=datetime(2020, 1, 1, tzinfo=UTC)),
            Series(id=uuid4(), title="Beta", sort_title="beta", start_year=None,
                   tradition=ComicTradition.AMERICAN, created_at=datetime(2021, 1, 1, tzinfo=UTC)),
            Series(id=uuid4(), title="Gamma", sort_title="gamma", start_year=1990,
                   tradition=ComicTradition.AMERICAN, created_at=datetime(2022, 1, 1, tzinfo=UTC)),
        ])
        await s.commit()


async def _titulos(entorno, orden):
    async with entorno.fabrica() as s:
        items, total, _ = await SeriesService(s).list_series_paginado(
            page_size=10, orden=orden)
    assert total == 3
    return [i.title for i in items]


@pytest.mark.asyncio
@pytest.mark.parametrize("orden,esperado", [
    ("titulo", ["Alfa", "Beta", "Gamma"]),
    ("titulo_desc", ["Gamma", "Beta", "Alfa"]),
    ("anio_desc", ["Alfa", "Gamma", "Beta"]),
    ("anio_asc", ["Gamma", "Alfa", "Beta"]),
    ("reciente", ["Gamma", "Beta", "Alfa"]),
    ("desconocido", ["Alfa", "Beta", "Gamma"]),
    ("", ["Alfa", "Beta", "Gamma"]),
])
async def test_cada_criterio_y_null_al_final(entorno, orden, esperado):
    await _sembrar(entorno)
    assert await _titulos(entorno, orden) == esperado


@pytest.mark.asyncio
async def test_filtro_por_autor_solo_devuelve_series_con_su_credito(entorno):
    async with entorno.fabrica() as s:
        autor = Creator(id=uuid4(), name="Alan Moore")
        con = Series(id=uuid4(), title="Con autor", tradition=ComicTradition.AMERICAN)
        sin = Series(id=uuid4(), title="Sin autor", tradition=ComicTradition.AMERICAN)
        s.add_all([autor, con, sin])
        await s.flush()
        issue = Issue(id=uuid4(), series_id=con.id, issue_number="1", volume=1)
        s.add(issue)
        await s.flush()
        s.add(IssueCreator(issue_id=issue.id, creator_id=autor.id, role=CreatorRole.WRITER))
        await s.commit()
    async with entorno.fabrica() as s:
        items, total = await SeriesService(s).list_series(author_id=autor.id)
        assert total == 1 and [i.title for i in items] == ["Con autor"]


@pytest.mark.asyncio
async def test_filtros_idioma_y_edicion_pg(entorno):
    async with entorno.fabrica() as s:
        s.add_all([
            Series(id=uuid4(), title="Español", tradition=ComicTradition.AMERICAN,
                   language="es", edition_kind=EditionKind.OFICIAL),
            Series(id=uuid4(), title="Inglés", tradition=ComicTradition.AMERICAN,
                   language="en", edition_kind=EditionKind.OTRO),
        ])
        await s.commit()
    async with entorno.fabrica() as s:
        items, total = await SeriesService(s).list_series(
            language="es", edition_kind=EditionKind.OFICIAL.value)
        assert total == 1 and [i.title for i in items] == ["Español"]


@pytest.mark.asyncio
async def test_idioma_incluye_desconocidos_antes_de_contar_y_paginar(entorno):
    async with entorno.fabrica() as s:
        s.add_all([
            Series(id=uuid4(), title="A", tradition=ComicTradition.AMERICAN, language=" ES "),
            Series(id=uuid4(), title="B", tradition=ComicTradition.AMERICAN, language=None),
            Series(id=uuid4(), title="C", tradition=ComicTradition.AMERICAN, language=" "),
            Series(id=uuid4(), title="D", tradition=ComicTradition.AMERICAN, language="en"),
        ])
        await s.commit()
    async with entorno.fabrica() as s:
        items, total, pagina = await SeriesService(s).list_series_paginado(
            language="es", page=2, page_size=2)
    assert total == 3 and pagina == 2
    assert [serie.title for serie in items] == ["C"]


@pytest.mark.asyncio
async def test_idioma_deseados_filtra_antes_del_limite(entorno):
    async with entorno.fabrica() as s:
        s.add_all([
            Series(id=uuid4(), title="Serie A", tradition=ComicTradition.AMERICAN, language="en"),
            Series(id=uuid4(), title="Serie B", tradition=ComicTradition.AMERICAN, language=None),
            Series(id=uuid4(), title="Serie C", tradition=ComicTradition.AMERICAN, language="es"),
        ])
        await s.commit()
    async with entorno.fabrica() as s:
        items = await WishlistService(s).search_series("Serie", limit=2, idioma="es")
    assert [serie.title for serie in items] == ["Serie B", "Serie C"]


@pytest.mark.asyncio
async def test_filtro_solo_favoritas_pg(entorno):
    async with entorno.fabrica() as s:
        s.add_all([
            Series(id=uuid4(), title="Favorita", tradition=ComicTradition.AMERICAN,
                   favorite=True),
            Series(id=uuid4(), title="Normal", tradition=ComicTradition.AMERICAN,
                   favorite=False),
        ])
        await s.commit()
    async with entorno.fabrica() as s:
        items, total = await SeriesService(s).list_series(solo_favoritas=True)
        assert total == 1 and [i.title for i in items] == ["Favorita"]


@pytest.mark.asyncio
async def test_desempate_determinista_pg(entorno):
    ids = [uuid4(), uuid4(), uuid4()]
    async with entorno.fabrica() as s:
        for i, sid in enumerate(ids):
            s.add(Series(id=sid, title=f"Misma {i}", sort_title="misma", start_year=2000,
                         tradition=ComicTradition.AMERICAN))
        await s.commit()
    async with entorno.fabrica() as s:
        items, _, _ = await SeriesService(s).list_series_paginado(page_size=10, orden="titulo")
        assert [i.id for i in items] == sorted(ids)
    async with entorno.fabrica() as s:
        items, _, _ = await SeriesService(s).list_series_paginado(page_size=10, orden="titulo_desc")
        assert [i.id for i in items] == sorted(ids, reverse=True)


@pytest.mark.asyncio
async def test_filtro_por_rango_de_anios_pg(entorno):
    await _sembrar(entorno)
    async with entorno.fabrica() as s:
        items, total = await SeriesService(s).list_series(
            year_from=1995, year_to=2005)
        assert total == 1 and [i.title for i in items] == ["Alfa"]
        ninguno, total_ninguno = await SeriesService(s).list_series(
            year_from=1800, year_to=1850)
        assert total_ninguno == 0 and ninguno == []
