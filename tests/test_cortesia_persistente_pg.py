# ruff: noqa: E501
"""BL-CAD2: el bloqueo de una fuente se guarda en Postgres y sobrevive a un proceso nuevo."""
from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests._pg import bd_efimera_sync, migrar_a_head, url_asyncpg
from zascarr.utils.cortesia import (
    _reiniciar_limitador_compartido,
    cortesia_de_proceso,
)

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [pytest.mark.asyncio, pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL")]

HOST = "https://foro.example:443"


@pytest.fixture
def url_bd():
    with bd_efimera_sync(URL) as url:
        migrar_a_head(url)
        yield url


@pytest.fixture
async def fabrica(url_bd):
    motor = create_async_engine(url_asyncpg(url_bd), poolclass=NullPool)
    yield async_sessionmaker(motor, expire_on_commit=False)
    await motor.dispose()


async def test_bloqueo_sobrevive_a_un_proceso_nuevo(fabrica):
    from zascarr.services.cortesia_persistente import cargar_bloqueos, guardar_bloqueo

    hasta = datetime.now(UTC) + timedelta(hours=1)
    await guardar_bloqueo("foro", HOST, hasta, "flood", fabrica=fabrica)

    _reiniciar_limitador_compartido()
    assert await cargar_bloqueos(fabrica=fabrica) == 1
    vigente = cortesia_de_proceso().bloqueo_vigente("foro", HOST)
    assert vigente is not None
    assert vigente[1] == "flood"
    assert abs((vigente[0] - hasta).total_seconds()) < 2


async def test_bloqueo_no_se_acorta(fabrica):
    from zascarr.services.cortesia_persistente import cargar_bloqueos, guardar_bloqueo

    ahora = datetime.now(UTC)
    await guardar_bloqueo("foro", HOST, ahora + timedelta(hours=2), "429", fabrica=fabrica)
    await guardar_bloqueo("foro", HOST, ahora + timedelta(minutes=10), "flood", fabrica=fabrica)

    _reiniciar_limitador_compartido()
    assert await cargar_bloqueos(fabrica=fabrica) == 1
    vigente = cortesia_de_proceso().bloqueo_vigente("foro", HOST)
    assert vigente is not None
    assert vigente[1] == "429"
    assert vigente[0] > ahora + timedelta(hours=1)


async def test_un_bloqueo_vencido_no_se_carga(fabrica):
    from zascarr.services.cortesia_persistente import cargar_bloqueos, guardar_bloqueo

    await guardar_bloqueo(
        "foro", HOST, datetime.now(UTC) - timedelta(minutes=1), "flood", fabrica=fabrica)
    _reiniciar_limitador_compartido()
    assert await cargar_bloqueos(fabrica=fabrica) == 0
    assert cortesia_de_proceso().bloqueo_vigente("foro", HOST) is None


async def test_la_fila_solo_tiene_fuente_host_fecha_y_motivo(fabrica):
    async with fabrica() as sesion:
        filas = (await sesion.execute(text(
            "select column_name from information_schema.columns "
            "where table_name = 'bloqueos_cortesia'"))).scalars().all()
    assert set(filas) == {
        "fuente", "host", "bloqueada_hasta", "motivo", "actualizada_at"}
