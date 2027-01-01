"""BL-IDIOMA1: la migración 0057 añade el idioma de descarga al deseo."""
from __future__ import annotations

import asyncio
import os

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests._pg import alembic, bd_efimera_sync, url_asyncpg

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL")


async def _columna(url):
    motor = create_async_engine(url_asyncpg(url))
    try:
        async with motor.connect() as c:
            return (await c.execute(text(
                "SELECT data_type, is_nullable FROM information_schema.columns "
                "WHERE table_name='wishlist' AND column_name='language'"))).first()
    finally:
        await motor.dispose()


def test_migracion_0057_sube_y_baja():
    with bd_efimera_sync(URL) as url:
        alembic(url, "upgrade", "head")
        assert asyncio.run(_columna(url)) == ("character varying", "YES")
        alembic(url, "downgrade", "0056")
        assert asyncio.run(_columna(url)) is None
        alembic(url, "upgrade", "head")
