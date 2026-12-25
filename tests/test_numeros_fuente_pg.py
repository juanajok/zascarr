"""BL-NUM1: a qué series se les pide la lista de números (la consulta, en Postgres real)."""
from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from tests._pg import bd_efimera_sync, migrar_a_head
from tests.test_revision_carpetas_pg import Banco
from zascarr.models import ComicTradition, Series, SeriesKind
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
    def __init__(self, respuesta=("1", "2")):
        self.pedidos: list[int] = []
        self.respuesta = respuesta

    async def get_volume_issue_numbers(self, cv_id):
        self.pedidos.append(cv_id)
        return list(self.respuesta) if self.respuesta else None


def _serie(cv_id, **kw):
    base = dict(title=f"Serie {cv_id}", comic_vine_id=cv_id, metadata_source="comic_vine",
                tradition=ComicTradition.AMERICAN, total_issues=5)
    return Series(**{**base, **kw})


def _lista(volumen, dias):
    fecha = (datetime.now(UTC) - timedelta(days=dias)).isoformat()
    return {"numeros_fuente": {"volumen": volumen, "numeros": [1], "otros": [],
                               "fecha": fecha, "ultimo_intento": fecha}}


async def _sembrar(banco, *series):
    async with banco.fabrica() as s:
        s.add_all(series)
        await s.commit()


async def _ciclo(banco, cliente):
    async with banco.fabrica() as s:
        await EnrichmentService(db=s)._actualizar_numeros_cv(cliente, 20, EnrichmentReport())
        await s.commit()


async def test_elige_solo_las_que_tocan_y_en_orden(banco):
    await _sembrar(
        banco, _serie(3, metadata_=_lista(3, 8)), _serie(4, metadata_=_lista(4, 30)), _serie(1),
        _serie(11, metadata_=_lista(11, 6)), _serie(12, metadata_source="gcd"),
        _serie(13, total_issues=None), _serie(14, total_issues=0),
        _serie(15, kind=SeriesKind.ONE_SHOT),
        _serie(16, metadata_={"coleccion": {"no_completar": True}}),
        _serie(None, title="sin id"))
    cliente = Cliente()
    await _ciclo(banco, cliente)
    assert cliente.pedidos == [1, 4, 3]          # la nunca consultada y luego la más antigua
    async with banco.fabrica() as s:
        totales = {f.comic_vine_id: f.total_issues
                   for f in (await s.execute(select(Series))).scalars()}
    assert totales[1] == totales[3] == totales[4] == 2 and totales[11] == 5


async def test_otro_comic_vine_id_vuelve_a_consultarse(banco):
    await _sembrar(banco, _serie(21, metadata_=_lista(99, 1)), _serie(22, metadata_=_lista(22, 1)))
    cliente = Cliente()
    await _ciclo(banco, cliente)
    assert cliente.pedidos == [21]


async def test_no_consulta_un_total_protegido(banco):
    await _sembrar(banco, _serie(31, locked_fields=["total_issues"]),
                   _serie(32, locked_fields=["title"]))
    cliente = Cliente()
    await _ciclo(banco, cliente)
    assert cliente.pedidos == [32]


async def test_cinco_por_ciclo_y_un_intento_vacio_no_atasca(banco):
    await _sembrar(banco, *[_serie(n) for n in range(1, 8)])
    cliente = Cliente(respuesta=None)
    await _ciclo(banco, cliente)
    assert len(cliente.pedidos) == 5
    await _ciclo(banco, cliente)
    await _ciclo(banco, cliente)
    assert sorted(cliente.pedidos) == list(range(1, 8))
