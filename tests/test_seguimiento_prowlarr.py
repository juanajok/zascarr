"""BL-RSS1: Prowlarr RSS por indexador, rotación, ventana y release."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest
from structlog.testing import capture_logs

from zascarr.models import ComicTradition, SeguimientoVisto, Series
from zascarr.services.prowlarr import ProwlarrClient, SearchResult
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
    def __init__(self, feeds=None, error=False, en_pausa=(), indexers=()):
        self.feeds = feeds or {}
        self.error = error
        self.en_pausa = set(en_pausa)
        self.indexers = list(indexers)
        self.llamadas: list[tuple[int, int]] = []

    async def ids_en_pausa(self):
        return self.en_pausa

    async def list_indexers(self):
        return self.indexers

    async def recent(self, indexer_id, limit=100):
        self.llamadas.append((indexer_id, limit))
        if isinstance(self.error, Exception):
            raise self.error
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


# ── BL-RSS2: los indexadores que Prowlarr tiene en pausa no gastan turno ──

AHORA = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)


async def _pasada(prowlarr, *, ids="1,2,3", cursores=(), max_indexers=2, series=None):
    db, informe = _Db(queue=[_Res(cursores), _Res([])]), InformeSeguimiento()
    with (patch("zascarr.services.seguimiento.get_settings", lambda: _ajustes(ids)),
          capture_logs() as eventos):
        hallazgos = await _procesar_prowlarr(
            db, prowlarr, series or [_serie()], {}, AHORA, informe,
            max_indexers=max_indexers, limite_deseos=10, ventana_dias=2)
    return hallazgos, informe, db, eventos


@pytest.mark.asyncio
async def test_un_indexador_en_pausa_cede_su_turno():
    prowlarr = _Prowlarr(en_pausa={1, 2})
    _, informe, db, eventos = await _pasada(prowlarr, ids="1,2,3,4")

    assert [i for i, _ in prowlarr.llamadas] == [3, 4]
    assert informe.errores == []
    assert {o.clave for o in db.added} == {"indexer:3", "indexer:4"}
    aviso = [e for e in eventos if e["event"] == "seguimiento.prowlarr_rss_en_pausa"]
    assert [(e["log_level"], e["en_pausa"], e["de"]) for e in aviso] == [("info", 2, 4)]


@pytest.mark.asyncio
async def test_la_pausa_no_mueve_el_cursor_y_al_volver_va_el_primero():
    visto = datetime(2026, 11, 1, tzinfo=UTC)
    pausado = _cursor(1, visto=visto, procesado=visto)
    otros = [_cursor(i, visto=datetime(2026, 11, 10 + i, tzinfo=UTC)) for i in (2, 3)]

    await _pasada(_Prowlarr(en_pausa={1}), cursores=[pausado, *otros], max_indexers=1)
    assert (pausado.visto_en, pausado.procesado_en) == (visto, visto)

    de_vuelta = _Prowlarr()
    await _pasada(de_vuelta, cursores=[pausado, *otros], max_indexers=1)
    assert [i for i, _ in de_vuelta.llamadas] == [1]


@pytest.mark.asyncio
async def test_al_volver_de_la_pausa_recupera_lo_publicado_mientras_tanto():
    visto = datetime(2026, 11, 1, tzinfo=UTC)
    feed = {1: [_resultado("Batman 12", datetime(2026, 11, 5, tzinfo=UTC))]}
    hallazgos, *_ = await _pasada(
        _Prowlarr(feeds=feed), ids="1", cursores=[_cursor(1, visto=visto, procesado=visto)])
    assert len(hallazgos) == 1


@pytest.mark.asyncio
async def test_con_todos_en_pausa_no_se_pregunta_ni_es_un_error():
    prowlarr = _Prowlarr(en_pausa={1, 2, 3})
    hallazgos, informe, db, _ = await _pasada(prowlarr)
    assert (hallazgos, prowlarr.llamadas, informe.errores, db.added) == ([], [], [], [])


@pytest.mark.asyncio
async def test_sin_seleccion_tambien_se_saltan_los_que_estan_en_pausa():
    indexers = [SimpleNamespace(id=1, supports_rss=True, en_pausa=True),
                SimpleNamespace(id=2, supports_rss=True, en_pausa=False),
                SimpleNamespace(id=3, supports_rss=False, en_pausa=False)]
    prowlarr = _Prowlarr(indexers=indexers, en_pausa={1})
    await _pasada(prowlarr, ids="")
    assert [i for i, _ in prowlarr.llamadas] == [2]


@pytest.mark.asyncio
async def test_el_aviso_de_fallo_lleva_el_codigo_y_nunca_la_url():
    peticion = httpx.Request("GET", "http://prowlarr/1/api?apikey=SECRETO")
    error = httpx.HTTPStatusError("fallo http://prowlarr/1/api?apikey=SECRETO", request=peticion,
                                  response=httpx.Response(429, request=peticion))
    *_, eventos = await _pasada(_Prowlarr(error=error), ids="1")
    aviso = next(e for e in eventos if e["event"] == "seguimiento.prowlarr_rss_fallido")
    assert (aviso["error"], aviso["codigo"]) == ("HTTPStatusError", 429)
    assert "SECRETO" not in repr(eventos)


@pytest.mark.asyncio
async def test_un_fallo_sin_respuesta_no_inventa_codigo():
    *_, eventos = await _pasada(_Prowlarr(error=httpx.ReadTimeout("lento")), ids="1")
    aviso = next(e for e in eventos if e["event"] == "seguimiento.prowlarr_rss_fallido")
    assert (aviso["error"], aviso["codigo"]) == ("ReadTimeout", None)


@pytest.mark.asyncio
@pytest.mark.parametrize("respuesta", [httpx.Response(500), httpx.Response(200, text="no es json")])
async def test_si_no_se_sabe_quien_esta_en_pausa_se_pregunta_como_antes(respuesta):
    """El estado es una ayuda: con el cliente real, su fallo no deja al seguimiento sin buscar."""
    pedidas: list[str] = []

    def responder(peticion: httpx.Request) -> httpx.Response:
        pedidas.append(peticion.url.path)
        if peticion.url.path.endswith("/indexerstatus"):
            return respuesta
        return httpx.Response(200, text="<rss><channel></channel></rss>")

    ajustes = SimpleNamespace(prowlarr_url="http://prowlarr", prowlarr_api_key="x")
    with patch("zascarr.services.prowlarr.get_settings", lambda: ajustes):
        cliente = ProwlarrClient(transporte=httpx.MockTransport(responder))
    _, informe, _, _ = await _pasada(cliente, ids="1,2")
    assert pedidas == ["/api/v1/indexerstatus", "/1/api", "/2/api"]
    assert informe.errores == []


@pytest.mark.asyncio
async def test_con_el_cliente_real_solo_se_salta_la_pausa_vigente():
    pedidas: list[str] = []
    vigente = (datetime.now(UTC) + timedelta(hours=6)).isoformat()
    vencida = (datetime.now(UTC) - timedelta(hours=6)).isoformat()

    def responder(peticion: httpx.Request) -> httpx.Response:
        pedidas.append(peticion.url.path)
        if peticion.url.path.endswith("/indexerstatus"):
            return httpx.Response(200, json=[{"indexerId": 1, "disabledTill": vigente},
                                             {"indexerId": 2, "disabledTill": vencida}])
        return httpx.Response(200, text="<rss><channel></channel></rss>")

    ajustes = SimpleNamespace(prowlarr_url="http://prowlarr", prowlarr_api_key="x")
    with patch("zascarr.services.prowlarr.get_settings", lambda: ajustes):
        cliente = ProwlarrClient(transporte=httpx.MockTransport(responder))
    await _pasada(cliente, ids="1,2")
    assert pedidas == ["/api/v1/indexerstatus", "/2/api"]
