"""BL-RSS1: Prowlarr RSS por indexador, rotación, ventana y release."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest

from zascarr.models import ComicTradition, SeguimientoVisto, Series
from zascarr.services.prowlarr import SearchResult
from zascarr.services.seguimiento import (
    InformeSeguimiento,
    _huella_release,
    _procesar_prowlarr,
)


class _Res:
    def __init__(self, rows):
        self._rows = list(rows)

    def all(self):
        return self._rows

    def scalars(self):
        return self

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None


class _Db:
    def __init__(self, queue=None):
        self.queue = list(queue or [])
        self.added = []

    async def execute(self, _statement):
        return self.queue.pop(0)

    def add(self, obj):
        self.added.append(obj)


class _Prowlarr:
    def __init__(self, feeds=None, error=False):
        self.feeds = feeds or {}
        self.error = error
        self.llamadas: list[tuple[int, int]] = []

    async def recent(self, indexer_id, limit=100):
        self.llamadas.append((indexer_id, limit))
        if self.error:
            raise RuntimeError("429")
        return self.feeds.get(indexer_id, [])


def _serie(titulo: str = "Batman", since: datetime | None = None) -> Series:
    return Series(id=uuid4(), title=titulo, tradition=ComicTradition.AMERICAN,
                  follow_new_issues=True,
                  follow_new_issues_since=since or datetime(2026, 1, 1, tzinfo=UTC))


def _resultado(titulo: str, fecha: datetime | None, size: int = 1024) -> SearchResult:
    return SearchResult(titulo, "indexer", "magnet:?xt=urn:btih:x", size, 1, "comics",
                        fecha.isoformat() if fecha else None)


def _ajustes(ids: str = "1,2,3"):
    return SimpleNamespace(prowlarr_indexer_ids=ids)


def _cursor(indexer_id: int, *, visto: datetime, procesado: datetime | None = None):
    return SeguimientoVisto(fuente="prowlarr-rss", clave=f"indexer:{indexer_id}",
                            visto_en=visto, procesado_en=procesado)


@pytest.mark.asyncio
async def test_rotacion_consulta_los_mas_antiguos_y_no_repite_en_la_misma_pasada():
    ahora = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)
    vistos = [
        _cursor(1, visto=datetime(2026, 11, 1, tzinfo=UTC)),
        _cursor(2, visto=datetime(2026, 11, 10, tzinfo=UTC)),
    ]
    db = _Db(queue=[_Res(vistos)])
    prowlarr = _Prowlarr()

    with patch("zascarr.services.seguimiento.get_settings", lambda: _ajustes()):
        hallazgos = await _procesar_prowlarr(
            db, prowlarr, [_serie()], {}, ahora, InformeSeguimiento(),
            max_indexers=2, limite_deseos=10, ventana_dias=2)

    assert hallazgos == []
    assert [i for i, _ in prowlarr.llamadas] == [3, 1]
    assert [o.clave for o in db.added if isinstance(o, SeguimientoVisto)] == ["indexer:3"]


@pytest.mark.asyncio
async def test_respeta_la_ventana_y_conserva_el_candidato():
    ahora = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)
    serie = _serie(since=datetime(2026, 1, 1, tzinfo=UTC))
    cursor = _cursor(1, visto=ahora - timedelta(days=1),
                     procesado=ahora - timedelta(days=1))
    prowlarr = _Prowlarr({1: [
        _resultado("Batman 001.cbz", ahora - timedelta(days=4)),   # fuera de la ventana
        _resultado("Batman 002.cbz", ahora - timedelta(days=1)),   # dentro
        _resultado("Batman 003.cbz", None),                         # sin fecha
    ]})
    db = _Db(queue=[_Res([cursor]), _Res([])])

    with patch("zascarr.services.seguimiento.get_settings", lambda: _ajustes("1")):
        hallazgos = await _procesar_prowlarr(
            db, prowlarr, [serie], {}, ahora, InformeSeguimiento(),
            max_indexers=1, limite_deseos=10, ventana_dias=2)

    assert [(h.numero, h.candidate.title) for h in hallazgos] == [(2, "Batman 002.cbz")]
    assert cursor.procesado_en == ahora


@pytest.mark.asyncio
async def test_sin_fecha_o_antes_de_la_serie_no_es_novedad():
    ahora = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)
    serie = _serie(since=ahora - timedelta(hours=6))
    prowlarr = _Prowlarr({1: [
        _resultado("Batman 001.cbz", ahora - timedelta(days=1)),
        _resultado("Batman 002.cbz", ahora - timedelta(hours=1)),
    ]})
    db = _Db(queue=[_Res([]), _Res([])])

    with patch("zascarr.services.seguimiento.get_settings", lambda: _ajustes("1")):
        hallazgos = await _procesar_prowlarr(
            db, prowlarr, [serie], {}, ahora, InformeSeguimiento(),
            max_indexers=1, limite_deseos=10, ventana_dias=2)

    assert [(h.numero, h.candidate.title) for h in hallazgos] == [(2, "Batman 002.cbz")]


@pytest.mark.asyncio
async def test_el_cupo_no_avanza_la_ventana_valida():
    ahora = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)
    serie = _serie()
    anterior = ahora - timedelta(days=1)
    cursor = _cursor(1, visto=anterior, procesado=anterior)
    prowlarr = _Prowlarr({1: [
        _resultado("Batman 001.cbz", ahora - timedelta(minutes=3)),
        _resultado("Batman 002.cbz", ahora - timedelta(minutes=2)),
    ]})
    db = _Db(queue=[_Res([cursor]), _Res([])])

    with patch("zascarr.services.seguimiento.get_settings", lambda: _ajustes("1")):
        hallazgos = await _procesar_prowlarr(
            db, prowlarr, [serie], {}, ahora, InformeSeguimiento(),
            max_indexers=1, limite_deseos=1, ventana_dias=2)

    assert len(hallazgos) == 1
    assert cursor.procesado_en == anterior
    assert cursor.visto_en == ahora


@pytest.mark.asyncio
async def test_un_release_ya_visto_no_se_repite():
    ahora = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)
    serie = _serie()
    prowlarr = _Prowlarr({1: [_resultado("Batman 012.cbz", ahora)]})
    clave = f"release:{_huella_release('indexer', 'Batman 012.cbz', 1024)}"
    visto = SeguimientoVisto(fuente="prowlarr", clave=clave, visto_en=ahora)
    db = _Db(queue=[_Res([]), _Res([visto])])

    with patch("zascarr.services.seguimiento.get_settings", lambda: _ajustes("1")):
        hallazgos = await _procesar_prowlarr(
            db, prowlarr, [serie], {}, ahora, InformeSeguimiento(),
            max_indexers=1, limite_deseos=10, ventana_dias=2)

    assert hallazgos == []


@pytest.mark.asyncio
async def test_un_429_no_actualiza_la_ventana_valida():
    ahora = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)
    db = _Db(queue=[_Res([])])

    with patch("zascarr.services.seguimiento.get_settings", lambda: _ajustes("1")):
        informe = InformeSeguimiento()
        hallazgos = await _procesar_prowlarr(
            db, _Prowlarr(error=True), [_serie()], {}, ahora, informe,
            max_indexers=1, limite_deseos=10, ventana_dias=2)

    assert hallazgos == []
    assert informe.errores == ["prowlarr-rss:RuntimeError"]
    cursor = next(o for o in db.added if isinstance(o, SeguimientoVisto))
    assert cursor.clave == "indexer:1" and cursor.procesado_en is None
