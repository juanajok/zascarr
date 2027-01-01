"""BL-UX24 con Postgres real: el aviso de Deseados sigue a la versión aceptada de LEGAL.md."""
from __future__ import annotations

import os
from datetime import UTC, datetime

import pytest
from httpx import ASGITransport, AsyncClient

from tests._pg import bd_efimera_sync, migrar_a_head
from tests.test_revision_carpetas_pg import Banco
from zascarr.database import get_db
from zascarr.main import app
from zascarr.models import LegalAcknowledgment
from zascarr.services.legal import current_legal_version

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")


@pytest.fixture(scope="module")
def url_bd():
    with bd_efimera_sync(URL) as url:
        migrar_a_head(url)
        yield url


@pytest.fixture
async def banco(url_bd):
    b = Banco(url_bd)
    yield b
    await b.cerrar()


async def _aceptar(banco, version: str) -> None:
    async with banco.fabrica() as s:
        s.add(LegalAcknowledgment(accepted_at=datetime.now(UTC), legal_version=version))
        await s.commit()


async def _deseados(banco) -> str:
    async def sesion():
        async with banco.fabrica() as s:
            yield s
    app.dependency_overrides[get_db] = sesion
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as c:
            r = await c.get("/ui/wishlist")
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert r.status_code == 200
    return r.text


@pytest.mark.asyncio
async def test_ux24_si_cambia_la_version_vuelve_el_aviso(banco):
    await _aceptar(banco, "version-antigua")
    antes = await _deseados(banco)
    assert "Aviso legal pendiente" in antes and "Uso responsable." in antes
    assert "tener derecho a lo que pidas aquí" not in antes

    await _aceptar(banco, current_legal_version())
    despues = await _deseados(banco)
    assert "tener derecho a lo que pidas aquí" in despues
    assert "Aviso legal pendiente" not in despues and "Uso responsable." not in despues
