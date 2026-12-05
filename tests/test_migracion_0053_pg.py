"""BL-BIB5: la migración 0053 crea y retira `library_saved_views`."""
from __future__ import annotations

import asyncio
import os

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests._pg import alembic, bd_efimera_sync, url_asyncpg

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL")


async def _objetos(url):
    motor = create_async_engine(url_asyncpg(url))
    try:
        async with motor.connect() as c:
            indices = {r[0] for r in await c.execute(text(
                "SELECT indexname FROM pg_indexes WHERE tablename = 'library_saved_views'"))}
            reglas = {r[0] for r in await c.execute(text(
                "SELECT conname FROM pg_constraint WHERE conname LIKE 'ck_library_saved%'"))}
            return indices, reglas
    finally:
        await motor.dispose()


def test_migracion_0053_sube_y_baja():
    """CA-18."""
    with bd_efimera_sync(URL) as url:
        alembic(url, "upgrade", "head")
        indices, reglas = asyncio.run(_objetos(url))
        assert {"uq_library_saved_views_name_lower", "uq_library_saved_views_query"} <= indices
        assert reglas == {"ck_library_saved_views_name", "ck_library_saved_views_query"}
        alembic(url, "downgrade", "0052")
        assert asyncio.run(_objetos(url)) == (set(), set())
        alembic(url, "upgrade", "head")
