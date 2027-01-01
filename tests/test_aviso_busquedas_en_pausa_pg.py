"""BL-AVISO1 con Postgres real: el aviso legal cambió y las búsquedas están paradas."""
from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests._pg import bd_efimera_sync, migrar_a_head, url_asyncpg
from zascarr.config import get_settings
from zascarr.models import LegalAcknowledgment
from zascarr.services.inicio import cargar_inicio
from zascarr.services.legal import current_legal_version
from zascarr.web.ajustes import templates

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [pytest.mark.asyncio, pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL")]
ANTERIOR, VIGENTE = "version-vieja", current_legal_version()


@pytest.fixture(scope="module")
def url_bd():
    with bd_efimera_sync(URL) as url:
        migrar_a_head(url)
        yield url


@pytest.fixture
async def fabrica(url_bd):
    motor = create_async_engine(url_asyncpg(url_bd), poolclass=NullPool)
    async with motor.begin() as c:
        await c.execute(text("TRUNCATE legal_acknowledgments"))
    yield async_sessionmaker(motor, expire_on_commit=False)
    await motor.dispose()


async def _vista(fabrica, monkeypatch, versiones, *, fuente=True):
    monkeypatch.setattr(get_settings(), "prowlarr_enabled", fuente)
    monkeypatch.setattr(get_settings(), "forum_enabled", False)
    monkeypatch.setattr(get_settings(), "blog_feed_enabled", False)
    async with fabrica() as s:
        s.add_all(LegalAcknowledgment(id=uuid4(), legal_version=v) for v in versiones)
        await s.commit()
        return await cargar_inicio(s)


def _html(vista) -> str:
    plantilla = templates.get_template("_aviso_busquedas_en_pausa.html")
    return plantilla.render(v=vista)


async def test_inicio_avisa_si_la_aceptacion_ha_caducado(fabrica, monkeypatch):
    vista = await _vista(fabrica, monkeypatch, [ANTERIOR])
    assert vista.busquedas_en_pausa is True
    html = _html(vista)
    assert "Las búsquedas están en pausa" in html and 'href="/ui/legal"' in html


@pytest.mark.parametrize("versiones,fuente", [
    ([], True), ([ANTERIOR], False), ([ANTERIOR, VIGENTE], True), ([VIGENTE], True)])
async def test_cuando_no_hay_aviso(fabrica, monkeypatch, versiones, fuente):
    vista = await _vista(fabrica, monkeypatch, versiones, fuente=fuente)
    assert vista.busquedas_en_pausa is False
    assert "pausa" not in _html(vista)


async def test_mirar_inicio_no_acepta_nada(fabrica, monkeypatch):
    await _vista(fabrica, monkeypatch, [ANTERIOR])
    async with fabrica() as s:
        filas = (await s.execute(select(func.count()).select_from(LegalAcknowledgment))).scalar_one()
    assert filas == 1
