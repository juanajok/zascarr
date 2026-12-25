# ruff: noqa: E501
"""BL-INT4 (fase test:, tanda 4) sobre Postgres real: instantánea estable, `SAVEPOINT` y orden de inserción.

Se salta sin `TEST_DATABASE_URL` (base cuyo nombre lleva «test», CLAUDE.md §8). Especificación:
`docs/design/especificacion-BL-INT4.md` (C20b, C34, C35). Nombres SINTÉTICOS.
"""
from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from tests._pg import url_asyncpg
from zascarr.cli import interpretar as cli
from zascarr.models import ComicTradition, Issue, IssueFormat, Series

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [pytest.mark.asyncio, pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")]

TITULO = "Int4 Serie Ficticia"


@pytest.fixture
async def fabrica():
    engine = create_async_engine(url_asyncpg(URL))
    f = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    await _limpiar(f)
    yield f
    await _limpiar(f)
    await engine.dispose()


async def _limpiar(f):
    async with f() as s:
        await s.execute(text("DELETE FROM issues WHERE series_id IN (SELECT id FROM series WHERE title LIKE 'Int4 %')"))
        await s.execute(text("DELETE FROM series WHERE title LIKE 'Int4 %'"))
        await s.commit()


async def _alta(f, n: int, titulo: str = TITULO, volumen: int = 1):
    async with f() as s:
        sid = UUID(f"{n:08x}-0000-0000-0000-000000000000")
        s.add(Series(id=sid, title=titulo, volume=volumen, tradition=ComicTradition.AMERICAN))
        await s.flush()
        s.add(Issue(series_id=sid, issue_number="5", format=IssueFormat.SINGLE_ISSUE))
        await s.commit()
    return sid


async def test_instantanea_estable_ante_cambios_concurrentes_pg(fabrica):  # C34
    await _alta(fabrica, 1)
    async with fabrica() as db:
        await db.execute(text(cli.SENTENCIA_INSTANTANEA))
        assert (await db.execute(text("SHOW transaction_isolation"))).scalar() == "repeatable read"
        assert (await db.execute(text("SHOW transaction_read_only"))).scalar() == "on"
        antes = (await db.execute(text("SELECT count(*) FROM series WHERE title LIKE 'Int4 %'"))).scalar()
        await _alta(fabrica, 2, "Int4 Serie Nueva")  # otra conexión confirma una serie a mitad de la medición
        despues = (await db.execute(text("SELECT count(*) FROM series WHERE title LIKE 'Int4 %'"))).scalar()
        assert (antes, despues) == (1, 1)
        with pytest.raises(DBAPIError):
            await db.execute(text("INSERT INTO series (id, title, volume, tradition) VALUES (gen_random_uuid(), 'Int4 X', 1, 'american')"))
        await db.rollback()


async def test_savepoint_tras_error_sql_no_inutiliza_la_transaccion_pg(fabrica):  # C35
    async with fabrica() as db:
        await db.execute(text(cli.SENTENCIA_INSTANTANEA))
        sp = await db.begin_nested()
        with pytest.raises(DBAPIError):
            await db.execute(text("SELECT 1/0"))
        await sp.rollback()
        assert (await db.execute(text("SELECT 1"))).scalar() == 1  # sin SAVEPOINT esto fallaría: transacción abortada
        assert (await db.execute(text("SHOW transaction_isolation"))).scalar() == "repeatable read"
        await db.rollback()


async def _veredicto(fabrica):
    from zascarr.core.matcher import SeriesMatcher
    from zascarr.services.importer import decidir_por_nombre, parsear_nombre

    ruta = Path("/b/Int4 Serie Ficticia/Int4 Serie Ficticia #5.cbz")
    parsed, _ = parsear_nombre(ruta, None)
    async with fabrica() as db:
        await db.execute(text(cli.SENTENCIA_INSTANTANEA))
        r = await decidir_por_nombre(SeriesMatcher(db), SimpleNamespace(path=ruta, strong_candidate=False, comic_info=None), parsed)
        await db.rollback()
    return (r.status, r.series_id, r.issue_id is not None, sorted(str(c.series_id) for c in r.candidates))


async def test_orden_de_insercion_de_series_no_cambia_el_veredicto_pg(fabrica):  # C20b (caracteriza H1)
    for n in (1, 2, 3):
        await _alta(fabrica, n, TITULO, volumen=n)
    uno = await _veredicto(fabrica)
    await _limpiar(fabrica)
    for n in (3, 2, 1):
        await _alta(fabrica, n, TITULO, volumen=n)
    assert await _veredicto(fabrica) == uno
