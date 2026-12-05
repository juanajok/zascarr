"""BL-BIB5: restricciones de `library_saved_views` en Postgres real."""
from __future__ import annotations

import asyncio
import os
import secrets

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from tests._pg import alembic, bd_efimera_sync, url_asyncpg
from zascarr.services import busquedas_guardadas as servicio

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL")


async def _probar(url):
    motor = create_async_engine(url_asyncpg(url))
    try:
        async with AsyncSession(motor, expire_on_commit=False) as db:
            # Al azar a propósito: un texto repetido se comprime y no probaría el tope del índice.
            larga = "q=" + secrets.token_urlsafe(4000)[:4094]
            assert (await servicio.crear(db, nombre="Ñandú", consulta=larga)).ok
            await db.commit()
            assert [f.name for f in await servicio.listar(db)] == ["Ñandú"]
        sql = text("INSERT INTO library_saved_views (id, name, query) "
                   "VALUES (gen_random_uuid(), :n, :q)")
        for nombre, consulta in (("ÑANDÚ", "q=1"), ("Otra", larga), ("  ", "q=2"), ("V", "")):
            with pytest.raises(IntegrityError):
                async with motor.begin() as c:
                    await c.execute(sql, {"n": nombre, "q": consulta})
    finally:
        await motor.dispose()


def test_indices_unicos_de_nombre_y_consulta():
    """CA-6, CA-7."""
    with bd_efimera_sync(URL) as url:
        alembic(url, "upgrade", "head")
        asyncio.run(_probar(url))
