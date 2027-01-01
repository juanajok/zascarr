# ruff: noqa: E501
"""BL-IA03, pieza E: la migración 0054 crea y retira `ia_gasto` (I27, especificación §7.1)."""
from __future__ import annotations

import asyncio
import os

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests._pg import alembic, bd_efimera_sync, url_asyncpg

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL")


async def _tabla(url):
    motor = create_async_engine(url_asyncpg(url))
    try:
        async with motor.connect() as c:
            columnas = {r[0]: (r[1], r[2], r[3]) for r in await c.execute(text(
                "SELECT column_name, data_type, is_nullable, numeric_scale FROM information_schema.columns "
                "WHERE table_name = 'ia_gasto'"))}
            reglas = {r[0] for r in await c.execute(text(
                "SELECT conname FROM pg_constraint WHERE conrelid = 'ia_gasto'::regclass AND contype = 'c'"))} \
                if columnas else set()
            return columnas, reglas
    finally:
        await motor.dispose()


def test_migracion_0054_sube_y_baja():
    """I27."""
    with bd_efimera_sync(URL) as url:
        alembic(url, "upgrade", "head")
        columnas, reglas = asyncio.run(_tabla(url))
        assert columnas == {
            "mes": ("date", "NO", None),
            "reservado_eur": ("numeric", "NO", 4),
            "peticiones": ("integer", "NO", 0),
            "detenida": ("boolean", "NO", None),
        }
        assert reglas == {"ck_ia_gasto_reservado", "ck_ia_gasto_peticiones"}
        alembic(url, "downgrade", "0053")
        assert asyncio.run(_tabla(url)) == ({}, set())
        alembic(url, "upgrade", "head")
