"""BL-UX23 con Postgres real: qué series cuenta el aviso de sinopsis del Inicio."""
from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from tests._pg import bd_efimera_sync, migrar_a_head
from tests.test_revision_carpetas_pg import Banco
from zascarr.models import ComicTradition, Series
from zascarr.services import cobertura

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")

APAGADAS = SimpleNamespace(comicvine_enabled=False, comicvine_api_key="", anilist_enabled=False,
                           fandom_dc_enabled=False, fandom_marvel_enabled=False)


@pytest.fixture(scope="module")
def url_bd():
    with bd_efimera_sync(URL) as url:
        migrar_a_head(url)
        yield url


@pytest.fixture
async def banco(url_bd):
    b = Banco(url_bd)
    await b.limpiar()
    yield b
    await b.cerrar()


def _serie(titulo: str, tradicion=ComicTradition.AMERICAN, **campos) -> Series:
    return Series(id=uuid4(), title=titulo, tradition=tradicion, **campos)


@pytest.mark.asyncio
async def test_ux23_cuenta_como_estado(banco):
    async with banco.fabrica() as s:
        s.add_all([_serie("Con", description="Sinopsis"), _serie("Blanco", description="   "),
                   _serie("Vacía", description=""), _serie("Nula")])
        await s.commit()
    async with banco.fabrica() as s:
        paso, estado = await cobertura.aviso_metadatos(s, APAGADAS), await cobertura.calcular(s)
    assert (paso.total, paso.con_sinopsis) == (4, 1)
    assert (estado.series_total, estado.series_sinopsis) == (4, 1)
    assert paso.consultables == 3


@pytest.mark.asyncio
async def test_ux23_solo_cuenta_lo_que_se_consultaria(banco):
    ahora = datetime.now(UTC)
    async with banco.fabrica() as s:
        s.add_all([
            _serie("Libre"),
            _serie("Británica", ComicTradition.BRITISH),
            _serie("Hace tiempo", enrichment_attempted_at=ahora - timedelta(days=31)),
            _serie("Hace poco", enrichment_attempted_at=ahora - timedelta(days=2)),
            _serie("Identificada", comic_vine_id=7),
            _serie("Manual", metadata_source="manual"),
            _serie("Manga", ComicTradition.MANGA),
            _serie("Tebeo", ComicTradition.TEBEO),
            _serie("BD", ComicTradition.FRANCO_BELGIAN),
        ])
        await s.commit()
    async with banco.fabrica() as s:
        paso = await cobertura.aviso_metadatos(s, APAGADAS)
        con_cv = await cobertura.aviso_metadatos(s, SimpleNamespace(
            **{**vars(APAGADAS), "comicvine_enabled": True, "comicvine_api_key": "x"}))
    assert (paso.fuente, paso.total, paso.consultables) == ("Comic Vine", 9, 3)
    assert (con_cv.fuente, con_cv.consultables) == ("AniList", 1)
