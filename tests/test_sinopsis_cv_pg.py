"""BL-SINOP4: qué series elige el relleno de sinopsis (la consulta, en Postgres real)."""
from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from tests._pg import bd_efimera_sync, migrar_a_head
from tests.test_revision_carpetas_pg import Banco
from zascarr.models import ComicTradition, Series
from zascarr.services.enricher import EnrichmentReport, EnrichmentService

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
    await b.limpiar()
    yield b
    await b.cerrar()


class Cliente:
    def __init__(self):
        self.pedidos: list[int] = []

    async def get_volume(self, cv_id):
        self.pedidos.append(cv_id)
        return SimpleNamespace(cv_id=cv_id, description=f"Sinopsis {cv_id}")


def _serie(cv_id, **kw):
    base = dict(title=f"Serie {cv_id}", comic_vine_id=cv_id, metadata_source="comic_vine",
                tradition=ComicTradition.AMERICAN)
    return Series(**{**base, **kw})


def _intento(dias):
    fecha = (datetime.now(UTC) - timedelta(days=dias)).isoformat()
    return {"relleno": {"comic_vine": {"id": None, "campos": [], "ultimo_intento": fecha}}}


async def _ciclo(banco, cliente):
    async with banco.fabrica() as s:
        await EnrichmentService(db=s)._rellenar_sinopsis_cv(cliente, 20, EnrichmentReport())
        await s.commit()


async def test_solo_elige_series_de_comic_vine_sin_sinopsis_y_sin_intento_reciente(banco):
    async with banco.fabrica() as s:
        s.add_all([
            _serie(1), _serie(2, description="  "), _serie(3, metadata_=_intento(31)),
            _serie(4, tradition=ComicTradition.MANGA),
            _serie(11, description="mía"), _serie(12, metadata_source="manual"),
            _serie(13, locked_fields=["description"]), _serie(14, metadata_=_intento(29)),
            _serie(15, metadata_source="gcd"), _serie(None, title="sin id"),
        ])
        await s.commit()
    cliente = Cliente()
    await _ciclo(banco, cliente)
    assert sorted(cliente.pedidos) == [1, 2, 3, 4]
    async with banco.fabrica() as s:
        filas = {f.comic_vine_id: f.description
                 for f in (await s.execute(select(Series))).scalars()}
    assert filas[1] == "Sinopsis 1" and filas[2] == "Sinopsis 2"
    assert filas[11] == "mía" and filas[12] is None and filas[13] is None


async def test_cinco_por_ciclo_y_el_siguiente_avanza(banco):
    async with banco.fabrica() as s:
        s.add_all([_serie(n) for n in range(1, 8)])
        await s.commit()
    cliente = Cliente()
    await _ciclo(banco, cliente)
    assert len(cliente.pedidos) == 5
    await _ciclo(banco, cliente)
    assert sorted(cliente.pedidos) == list(range(1, 8))
    await _ciclo(banco, cliente)
    assert len(cliente.pedidos) == 7
