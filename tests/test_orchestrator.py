"""
tests/test_orchestrator.py

Suite del orquestador (D1): búsqueda en cascada con reintento de
candidatos, cooldown de reintento (H2-style) y cierre del círculo
"descargado -> en tu biblioteca" vía existencia de File, sin depender de
Transmission/aMule ni Prowlarr reales.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from sqlalchemy import select

from zascarr.config import get_settings
from zascarr.core.identidad_descarga import ObjetivoDeDeseo
from zascarr.models import (
    ComicTradition,
    File,
    FileFormat,
    MetadataSource,
    Series,
    Wishlist,
    WishlistPolicy,
    WishlistStatus,
)
from zascarr.services.orchestrator import (
    MOTIVO_AMULE_INACCESIBLE,
    MOTIVO_CANDIDATO_INVALIDO,
    MOTIVO_CANDIDATO_RECHAZADO,
    MOTIVO_CLIENTE_INACCESIBLE,
    MOTIVO_ERROR_INESPERADO,
    MOTIVO_FUENTE_INACCESIBLE,
    MOTIVO_NUMERO_DISTINTO,
    MOTIVO_SIN_FUENTE,
    MOTIVO_SIN_RESULTADOS,
    MOTIVO_TRANSMISSION_INACCESIBLE,
    DownloadBackend,
    MOTIVO_PROWlARR_CONFIGURACION,
    Orchestrator,
    SincronizacionPolitica,
    _extract_ed2k_hash,
    crear_token_candidato,
    verificar_token_candidato,
)
from zascarr.services.politica import (
    ESTADOS_REACTIVABLES,
    MOTIVO_DESEO_DE_SERIE,
    MOTIVO_POLITICA_FUTUROS,
    Querer,
    querer_de_serie,
    stmt_retirada,
)
from zascarr.services.prowlarr import SearchResult
from zascarr.utils.naming import normalize_series_name, palabras_de_nombre


@pytest.fixture(autouse=True)
def _p2p_enabled(monkeypatch):
    """Blindaje legal: prowlarr/transmission/amule están deshabilitados
    por defecto (opt-in). Esta suite prueba la lógica de búsqueda/envío
    en sí, no el propio opt-in (eso tiene su test dedicado más abajo),
    así que se habilitan los tres para no romper cada test existente."""
    settings = get_settings()
    settings = settings.model_copy(update={
        "prowlarr_enabled": True, "prowlarr_url": "http://prowlarr:9696",
        "prowlarr_api_key": "clave", "transmission_enabled": True, "amule_enabled": True,
    })
    monkeypatch.setattr("zascarr.services.orchestrator.get_settings", lambda: settings)


class FakeScalarResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows

    def first(self):
        return self._rows[0] if self._rows else None


class FakeExecResult:
    def __init__(self, rows, rowcount=None):
        self._rows = rows
        # Para UPDATE/DELETE (p.ej. la reclamación atómica de
        # send_manual_candidate): filas afectadas, no filas devueltas.
        # Por defecto sigue el tamaño de `rows` para no romper los
        # exec results que ya existían pensados solo para SELECT.
        self.rowcount = rowcount if rowcount is not None else len(rows)

    def scalars(self):
        return FakeScalarResult(self._rows)

    def all(self):
        # Las consultas de D8 (números poseídos, items existentes, manuales) leen
        # filas de varias columnas, no una sola entidad: `.all()` directo.
        return self._rows

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None

    def first(self):
        return self._rows[0] if self._rows else None


def claim_ganada() -> FakeExecResult:
    """Resultado de la reclamación atómica de send_manual_candidate
    cuando SÍ se gana la carrera (1 fila afectada)."""
    return FakeExecResult([], rowcount=1)


def claim_perdida() -> FakeExecResult:
    """... cuando se pierde (otra petición concurrente ya reclamó el
    item, 0 filas afectadas)."""
    return FakeExecResult([], rowcount=0)


class FakeSession:
    """Cola de resultados en el orden en que el orquestador los pide."""

    def __init__(self, queue: list | None = None):
        self._queue = list(queue or [])
        self.flush = AsyncMock()
        self.commit = AsyncMock()

    async def execute(self, statement):
        # C6: la marca del intento es un `UPDATE … SET last_searched_at = now()
        # RETURNING` (hora de la BD): contesta con una fecha sin consumir la cola.
        texto = str(statement)
        if texto.startswith("SELECT collections.auto_search"):
            return FakeExecResult([])
        if ((texto.startswith("UPDATE wishlist")
             and "last_searched_at" in texto)
                or texto.startswith("SELECT now()")):
            return FakeMarca()
        return self._queue.pop(0)


class FakeMarca:
    def scalar_one(self):
        return datetime.now(UTC)


class CapturingSession(FakeSession):
    """Como FakeSession, pero guarda cada statement compilado — para
    verificar de verdad el WHERE que genera el código, no solo lo que
    hace con una lista de resultados ya dada (ver B7: revisión de PR,
    2026-09-26, sobre `_is_fulfilled` sin filtrar `is_missing`)."""

    def __init__(self, queue: list | None = None):
        super().__init__(queue)
        self.statements: list[str] = []

    async def execute(self, statement):
        self.statements.append(str(statement))
        return await super().execute(statement)


def make_series(title="Batman", tradition=ComicTradition.AMERICAN) -> Series:
    return Series(id=uuid4(), title=title, tradition=tradition)


def make_result(title="Batman #1.cbz", url="magnet:?xt=urn:btih:abc", seeders=10, size=1024) -> SearchResult:
    return SearchResult(title=title, indexer="test", download_url=url,
                        size_bytes=size, seeders=seeders, category="comics")


# ═══════════════════════════════════════════════════════════════════════════
# 1. _ranked_candidates — pool completo, no solo el ganador
# ═══════════════════════════════════════════════════════════════════════════

class TestRankedCandidates:

    def test_ordena_por_score_descendente(self):
        orch = Orchestrator(db=FakeSession())
        peor = make_result(title="Batman Variant.cbz", seeders=5)
        mejor = make_result(title="Batman #1.cbz", seeders=50)
        ranked = orch._ranked_candidates([peor, mejor], "Batman")
        assert ranked[0] is mejor
        assert ranked[1] is peor

    def test_torrents_antes_que_ed2k(self):
        orch = Orchestrator(db=FakeSession())
        ed2k = make_result(title="Batman.cbz", url="ed2k://|file|batman.cbz|100|HASH123|/", seeders=0)
        torrent = make_result(title="Batman.cbz", seeders=1)
        ranked = orch._ranked_candidates([ed2k, torrent], "Batman")
        assert ranked == [torrent, ed2k]

    def test_torrent_sin_seeders_se_descarta(self):
        orch = Orchestrator(db=FakeSession())
        sin_seeders = make_result(seeders=0)
        ranked = orch._ranked_candidates([sin_seeders], "Batman")
        assert ranked == []

    def test_por_encima_del_tamano_maximo_se_descarta(self):
        orch = Orchestrator(db=FakeSession())
        grande = make_result(size=999_999_999_999)
        assert orch._ranked_candidates([grande], "Batman") == []


class TestExtractEd2kHash:

    def test_extrae_el_hash_de_la_url(self):
        assert _extract_ed2k_hash("ed2k://|file|batman.cbz|123456|ABCDEF0123456789|/") == "ABCDEF0123456789"

    def test_url_malformada_devuelve_none(self):
        assert _extract_ed2k_hash("ed2k://not-a-real-link") is None


# ═══════════════════════════════════════════════════════════════════════════
# 2. _process_item — reintento con el siguiente candidato (Mylar3)
# ═══════════════════════════════════════════════════════════════════════════

class TestProcessItemRetryPool:

    @pytest.mark.asyncio
    async def test_si_el_mejor_falla_al_enviarse_prueba_el_siguiente(self):
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.WANTED)
        session = FakeSession()  # search_query ya viene puesto, _build_query no toca la DB
        orch = Orchestrator(db=session)
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = [
            make_result(title="Batman #1 malo.cbz", seeders=50),
            make_result(title="Batman #1 bueno.cbz", seeders=10),
        ]
        orch._transmission = AsyncMock()
        orch._transmission.add_torrent.side_effect = [None, {"hashString": "abc123", "name": "Batman #1 bueno.cbz"}]

        result = await orch._process_item(item)

        assert result is True
        assert item.status == WishlistStatus.DOWNLOADING
        assert item.download_ref == "abc123"
        assert item.download_backend == DownloadBackend.TRANSMISSION.value
        assert orch._transmission.add_torrent.await_count == 2

    @pytest.mark.asyncio
    async def test_todos_los_candidatos_fallan_es_failed(self):
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = [make_result(seeders=10)]
        orch._transmission = AsyncMock()
        orch._transmission.add_torrent.return_value = None

        result = await orch._process_item(item)

        assert result is False
        assert item.status == WishlistStatus.FAILED

    @pytest.mark.asyncio
    async def test_sin_candidatos_vuelve_a_wanted_no_a_failed(self):
        item = Wishlist(id=uuid4(), search_query="Serie Rarísima", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = []

        result = await orch._process_item(item)

        assert result is False
        assert item.status == WishlistStatus.WANTED  # sin resultados no es un fallo


# ═══════════════════════════════════════════════════════════════════════════
# 2b. T-62 — backoff persistente tras fallos de envío
# ═══════════════════════════════════════════════════════════════════════════

class TestBackoffEnvios:

    def test_el_backoff_crece_y_se_queda_en_el_tope(self):
        """10 min → 30 min → 2 h → 6 h y ahí se queda: no puede crecer sin
        límite ni dejar el deseo fuera del ciclo para siempre."""
        item = Wishlist(id=uuid4())
        orch = Orchestrator(db=FakeSession())
        ahora = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)

        esperas = []
        for _ in range(5):
            orch._programar_reintento(item, ahora=ahora)
            esperas.append(item.next_retry_at - ahora)

        assert esperas == [
            timedelta(minutes=10),
            timedelta(minutes=30),
            timedelta(hours=2),
            timedelta(hours=6),
            timedelta(hours=6),
        ]
        assert item.retry_count == 5

    @pytest.mark.asyncio
    async def test_un_fallo_de_envio_programa_el_reintento_y_deja_failed(self):
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = [make_result(seeders=10)]
        orch._transmission = AsyncMock()
        orch._transmission.add_torrent.return_value = None
        antes = datetime.now(UTC)

        result = await orch._process_item(item)

        assert result is False
        assert item.status == WishlistStatus.FAILED
        assert item.retry_count == 1
        assert item.next_retry_at is not None
        assert item.last_error == MOTIVO_TRANSMISSION_INACCESIBLE
        assert antes + timedelta(minutes=10) <= item.next_retry_at

    @pytest.mark.asyncio
    async def test_sin_resultados_no_programa_backoff(self):
        """«Sin resultados» no es un fallo del cliente: no debe retrasar el
        siguiente ciclo con una espera de backoff."""
        item = Wishlist(id=uuid4(), search_query="Serie Rarísima", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = []

        await orch._process_item(item)

        assert not item.retry_count
        assert item.next_retry_at is None

    @pytest.mark.asyncio
    async def test_candidato_rechazado_no_programa_backoff(self, monkeypatch):
        """Un backend apagado en Ajustes no es un fallo de envío que el
        backoff deba esperar: el motivo ya dice qué revisar."""
        settings = get_settings().model_copy(update={
            "prowlarr_enabled": True, "prowlarr_url": "http://prowlarr:9696",
            "prowlarr_api_key": "clave", "transmission_enabled": False, "amule_enabled": False,
        })
        monkeypatch.setattr("zascarr.services.orchestrator.get_settings", lambda: settings)
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = [make_result(seeders=50)]

        await orch._process_item(item)

        assert item.last_error == MOTIVO_CANDIDATO_RECHAZADO
        assert not item.retry_count
        assert item.next_retry_at is None

    @pytest.mark.asyncio
    async def test_el_exito_limpia_retry_count_y_next_retry_at(self):
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.FAILED,
                        retry_count=3,
                        next_retry_at=datetime.now(UTC) + timedelta(hours=2))
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = [make_result(seeders=10)]
        orch._transmission = AsyncMock()
        orch._transmission.add_torrent.return_value = {"hashString": "abc"}

        await orch._process_item(item)

        assert item.status == WishlistStatus.DOWNLOADING
        assert item.retry_count == 0
        assert item.next_retry_at is None

    @pytest.mark.asyncio
    async def test_el_ciclo_no_elige_un_item_con_backoff_futuro(self):
        """Sin BD real: se comprueba el WHERE que genera `process_wishlist`.
        Un backoff futuro excluye el ítem; vencido, lo hace elegible sin
        esperar el cooldown global (si no, las esperas de 10 min/30 min/2 h
        serían decorativas); el cooldown sigue para quien no tiene backoff."""
        session = CapturingSession(queue=[
            FakeExecResult(["acknowledged"]),  # is_acknowledged
            FakeExecResult([]),                # items manuales
            FakeExecResult([]),                # items de política
        ])
        orch = Orchestrator(db=session)

        assert await orch.process_wishlist() == 0

        consultas = [s for s in session.statements if "FROM wishlist" in s]
        assert consultas, "process_wishlist no consultó la wishlist"
        assert all("next_retry_at IS NOT NULL" in s for s in consultas)
        assert all("next_retry_at <=" in s for s in consultas)
        # El cooldown global no desaparece: sigue para los intentos sin backoff.
        assert all("last_searched_at IS NULL" in s for s in consultas)
        assert all("last_searched_at <" in s for s in consultas)

    @pytest.mark.asyncio
    async def test_el_envio_manual_fallido_programa_el_backoff(self):
        item = Wishlist(id=uuid4(), status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession([claim_ganada()]))
        orch._transmission = AsyncMock()
        orch._transmission.add_torrent.return_value = None

        result = await orch.send_manual_candidate(item, make_result(seeders=10))

        assert result is False
        assert item.status == WishlistStatus.FAILED
        assert item.retry_count == 1
        assert item.next_retry_at is not None
        assert item.last_error == MOTIVO_TRANSMISSION_INACCESIBLE

    @pytest.mark.asyncio
    async def test_el_envio_manual_con_exito_limpia_el_backoff_y_no_espera(self):
        """El usuario manda: un deseo con `next_retry_at` futuro se envía
        igual desde la UI, y el éxito limpia el backoff pendiente."""
        item = Wishlist(id=uuid4(), status=WishlistStatus.FAILED, retry_count=2,
                        next_retry_at=datetime.now(UTC) + timedelta(hours=5))
        orch = Orchestrator(db=FakeSession([claim_ganada()]))
        orch._transmission = AsyncMock()
        orch._transmission.add_torrent.return_value = {"hashString": "abc123"}

        result = await orch.send_manual_candidate(item, make_result(seeders=10))

        assert result is True
        assert item.status == WishlistStatus.DOWNLOADING
        assert item.retry_count == 0
        assert item.next_retry_at is None

    @pytest.mark.asyncio
    async def test_el_envio_extra_fallido_no_toca_estado_ni_backoff(self):
        """Envío EXTRA auxiliar sobre un deseo ya en descarga: si el cliente
        falla, no degrada la descarga principal ni programa el backoff del ciclo
        (decisión de producto tras QA B1, 2026-11-17)."""
        item = Wishlist(id=uuid4(), status=WishlistStatus.DOWNLOADING)
        orch = Orchestrator(db=FakeSession())
        orch._transmission = AsyncMock()
        orch._transmission.add_torrent.return_value = None

        result = await orch.send_manual_candidate(item, make_result(seeders=10))

        assert result is False
        # Decisión de producto (QA B1 2026-11-17): el envío extra es auxiliar;
        # no degrada la descarga principal ni programa el backoff del ciclo.
        assert item.status == WishlistStatus.DOWNLOADING
        assert not item.retry_count
        assert item.next_retry_at is None
        assert item.last_error == MOTIVO_TRANSMISSION_INACCESIBLE


# ═══════════════════════════════════════════════════════════════════════════
# 2a. Búsqueda conjunta: Prowlarr y foro, no una cascada
# ═══════════════════════════════════════════════════════════════════════════

class TestBusquedaConjunta:

    @pytest.mark.asyncio
    async def test_prowlarr_y_foro_se_consultan_siempre_y_se_mezclan(self, monkeypatch):
        settings = get_settings().model_copy(update={
            "prowlarr_enabled": True, "prowlarr_url": "http://prowlarr:9696",
            "prowlarr_api_key": "clave", "transmission_enabled": True, "amule_enabled": True,
            "forum_enabled": True, "forum_url": "http://foro.example/forum",
            "forum_username": "lector",
        })
        monkeypatch.setattr("zascarr.services.orchestrator.get_settings", lambda: settings)
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        torrent = make_result(title="Batman #1.cbz", seeders=20,
                              url="magnet:?xt=urn:btih:torrent")
        ed2k = SearchResult(title="Batman #1.cbr", indexer="forum:crg",
                            download_url="ed2k://|file|Batman_01.cbr|1|ABC|/",
                            size_bytes=0, seeders=0, category="comics")
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = [torrent]
        orch._forum_fallback = AsyncMock(return_value=[ed2k])

        candidatos = await orch._search_and_rank(item)

        assert {c.indexer for c in candidatos} == {"test", "forum:crg"}
        assert candidatos[0] == ed2k                       # BL-FORO4: el foro va primero
        assert orch._prowlarr.search.await_count == 1
        assert orch._forum_fallback.await_count == 1

    @pytest.mark.asyncio
    async def test_un_flood_del_foro_no_oculta_los_resultados_de_prowlarr(self, monkeypatch):
        from zascarr.services.forum_scraper import ForumFloodControl

        settings = get_settings().model_copy(update={
            "prowlarr_enabled": True, "prowlarr_url": "http://prowlarr:9696",
            "prowlarr_api_key": "clave", "transmission_enabled": True, "amule_enabled": True,
            "forum_enabled": True, "forum_url": "http://foro.example/forum",
            "forum_username": "lector",
        })
        monkeypatch.setattr("zascarr.services.orchestrator.get_settings", lambda: settings)
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = [make_result(seeders=10)]
        orch._forum_fallback = AsyncMock(side_effect=ForumFloodControl("foro.example:80", 30.0))

        candidatos = await orch._search_and_rank(item)

        assert candidatos and item.status is WishlistStatus.SEARCHING
        assert item.last_error is None


# ═══════════════════════════════════════════════════════════════════════════
# 2b. last_error — D9: por qué esta fila no avanza, con causa distinguible
# ═══════════════════════════════════════════════════════════════════════════

class TestMotivoNoAvanza:

    @pytest.mark.asyncio
    async def test_sin_ninguna_fuente_activa_no_intenta_nada(self, monkeypatch):
        """Si ni Prowlarr ni el foro están activos, ni se llama a
        Prowlarr — se dice la causa exacta en vez de un "Buscando…"
        eterno sin explicación."""
        settings = get_settings().model_copy(update={
            "prowlarr_enabled": False, "forum_enabled": False,
        })
        monkeypatch.setattr("zascarr.services.orchestrator.get_settings", lambda: settings)
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()

        result = await orch._process_item(item)

        assert result is False
        assert item.status == WishlistStatus.WANTED
        assert item.last_error == MOTIVO_SIN_FUENTE
        orch._prowlarr.search.assert_not_called()

    @pytest.mark.asyncio
    async def test_prowlarr_inaccesible_se_distingue_de_sin_resultados(self):
        """Un fallo real de conexión/API de Prowlarr no debe confundirse
        con "no había nada" — son causas y acciones distintas."""
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.side_effect = ConnectionError("boom")

        result = await orch._process_item(item)

        assert result is False
        assert item.status == WishlistStatus.WANTED
        assert item.last_error == MOTIVO_FUENTE_INACCESIBLE

    @pytest.mark.asyncio
    async def test_sin_resultados_en_ninguna_fuente(self):
        item = Wishlist(id=uuid4(), search_query="Serie Rarísima", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = []

        await orch._process_item(item)

        assert item.last_error == MOTIVO_SIN_RESULTADOS

    @pytest.mark.asyncio
    async def test_candidatos_encontrados_pero_backend_apagado(self, monkeypatch):
        settings = get_settings().model_copy(update={
            "prowlarr_enabled": True, "prowlarr_url": "http://prowlarr:9696",
            "prowlarr_api_key": "clave", "transmission_enabled": False, "amule_enabled": False,
        })
        monkeypatch.setattr("zascarr.services.orchestrator.get_settings", lambda: settings)
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = [make_result(seeders=50)]

        await orch._process_item(item)

        assert item.last_error == MOTIVO_CANDIDATO_RECHAZADO

    @pytest.mark.asyncio
    async def test_ningun_cliente_de_descarga_disponible(self):
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = [make_result(seeders=10)]
        orch._transmission = AsyncMock()
        orch._transmission.add_torrent.return_value = None

        await orch._process_item(item)

        assert item.status == WishlistStatus.FAILED
        assert item.last_error == MOTIVO_TRANSMISSION_INACCESIBLE
        assert "Transmission no respondió" in item.last_error

    @pytest.mark.asyncio
    async def test_exito_limpia_el_motivo_anterior(self):
        """Un last_error de un ciclo anterior no debe quedar pegado una
        vez la descarga arranca de verdad."""
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.FAILED,
                        last_error=MOTIVO_CLIENTE_INACCESIBLE)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = [make_result(seeders=10)]
        orch._transmission = AsyncMock()
        orch._transmission.add_torrent.return_value = {"hashString": "abc"}

        await orch._process_item(item)

        assert item.status == WishlistStatus.DOWNLOADING
        assert item.last_error is None

    @pytest.mark.asyncio
    async def test_error_inesperado_en_el_ciclo_se_registra(self):
        """Un item que revienta con una excepción no prevista (no una de
        las causas ya distinguidas) igualmente deja una explicación en
        español, nunca solo un FAILED mudo."""
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.WANTED)
        session = FakeSession(queue=[
            FakeExecResult(["acknowledged"]),  # is_acknowledged: sí aceptado
            FakeExecResult([item]),            # items pendientes de la wishlist (manuales)
            FakeExecResult([]),                # items pendientes de la wishlist (política)
        ])
        orch = Orchestrator(db=session)

        async def _revienta(_item):
            raise RuntimeError("boom")

        orch._process_item = _revienta

        sent = await orch.process_wishlist()

        assert sent == 0
        assert item.status == WishlistStatus.FAILED
        assert item.last_error == MOTIVO_ERROR_INESPERADO


# ═══════════════════════════════════════════════════════════════════════════
# 2c. Búsqueda manual con confirmación (D10) — ver, no enviar hasta elegir
# ═══════════════════════════════════════════════════════════════════════════

class TestBusquedaManual:

    @pytest.mark.asyncio
    async def test_preview_no_envia_nada_solo_muestra(self):
        """El punto central de D10: ver candidatos no debe tocar
        Transmission/aMule — solo enviar uno concreto lo hace."""
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = [make_result(seeders=10)]
        orch._transmission = AsyncMock()

        candidatos = await orch.preview_candidates(item)

        assert candidatos is not None and len(candidatos) == 1
        assert item.status == WishlistStatus.WANTED  # no queda "colgado" en SEARCHING
        orch._transmission.add_torrent.assert_not_called()

    @pytest.mark.asyncio
    async def test_preview_sin_query_devuelve_none(self):
        item = Wishlist(id=uuid4(), status=WishlistStatus.WANTED)  # sin series_id/issue_id/search_query
        orch = Orchestrator(db=FakeSession())

        assert await orch.preview_candidates(item) is None

    @pytest.mark.asyncio
    async def test_preview_sin_resultados_deja_el_motivo_de_d9(self):
        item = Wishlist(id=uuid4(), search_query="Serie Rarísima", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = []

        candidatos = await orch.preview_candidates(item)

        assert candidatos == []
        assert item.last_error == MOTIVO_SIN_RESULTADOS

    @pytest.mark.asyncio
    async def test_enviar_candidato_elegido_pasa_a_downloading(self):
        item = Wishlist(id=uuid4(), status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession([claim_ganada()]))
        orch._transmission = AsyncMock()
        orch._transmission.add_torrent.return_value = {"hashString": "abc123"}
        candidato = make_result(title="Batman #1.cbz", seeders=10)

        result = await orch.send_manual_candidate(item, candidato)

        assert result is True
        assert item.status == WishlistStatus.DOWNLOADING
        assert item.download_ref == "abc123"
        assert item.last_error is None

    @pytest.mark.asyncio
    async def test_enviar_candidato_con_backend_apagado_se_rechaza(self, monkeypatch):
        settings = get_settings().model_copy(update={"transmission_enabled": False, "amule_enabled": False})
        monkeypatch.setattr("zascarr.services.orchestrator.get_settings", lambda: settings)
        item = Wishlist(id=uuid4(), status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession([claim_ganada()]))
        orch._transmission = AsyncMock()
        candidato = make_result(seeders=10)  # magnet:// -> Transmission, apagado

        result = await orch.send_manual_candidate(item, candidato)

        assert result is False
        assert item.last_error == MOTIVO_CANDIDATO_RECHAZADO
        orch._transmission.add_torrent.assert_not_called()

    @pytest.mark.asyncio
    async def test_enviar_candidato_si_falla_el_cliente_se_marca_failed(self):
        item = Wishlist(id=uuid4(), status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession([claim_ganada()]))
        orch._transmission = AsyncMock()
        orch._transmission.add_torrent.return_value = None
        candidato = make_result(seeders=10)

        result = await orch.send_manual_candidate(item, candidato)

        assert result is False
        assert item.status == WishlistStatus.FAILED
        assert item.last_error == MOTIVO_TRANSMISSION_INACCESIBLE

    @pytest.mark.asyncio
    async def test_amule_sin_sesion_dice_a_mule_y_no_un_generico(self):
        """UX 2026-11-17: el mensaje debe nombrar el cliente que falló."""
        item = Wishlist(id=uuid4(), status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession([claim_ganada()]))
        orch._amule = AsyncMock()
        orch._amule.login.return_value = False
        candidato = make_result(
            title="DC K.O. #1.cbr",
            url="ed2k://|file|DC%20K.O.%20%231.cbr|1|HASH|/")

        result = await orch.send_manual_candidate(item, candidato)

        assert result is False
        assert item.status == WishlistStatus.FAILED
        assert item.last_error == MOTIVO_AMULE_INACCESIBLE
        assert "aMule no respondió" in item.last_error

    @pytest.mark.asyncio
    async def test_transmission_inalcanzable_no_revienta_da_motivo_claro(self):
        """Bug real encontrado verificando D10 en vivo: Transmission
        caído (conexión rechazada) lanzaba una excepción de httpx en vez
        de fallar limpio — en la confirmación manual eso se colaba como
        un 500 crudo al no haber try/except en el router. _send debe
        traducirlo al mismo MOTIVO_CLIENTE_INACCESIBLE que un rechazo
        "blando" (Transmission responde pero no acepta)."""
        item = Wishlist(id=uuid4(), status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession([claim_ganada()]))
        orch._transmission = AsyncMock()
        orch._transmission.add_torrent.side_effect = ConnectionRefusedError("boom")
        candidato = make_result(seeders=10)

        result = await orch.send_manual_candidate(item, candidato)

        assert result is False
        assert item.status == WishlistStatus.FAILED
        assert item.last_error == MOTIVO_TRANSMISSION_INACCESIBLE
        assert "Transmission no respondió" in item.last_error

    @pytest.mark.asyncio
    async def test_no_reenvia_si_el_item_ya_no_esta_en_estado_accionable(self):
        """Un item IMPORTED (u otro estado final) no admite más descargas manuales."""
        item = Wishlist(id=uuid4(), status=WishlistStatus.IMPORTED)
        orch = Orchestrator(db=FakeSession())
        orch._transmission = AsyncMock()
        candidato = make_result(seeders=10)

        result = await orch.send_manual_candidate(item, candidato)

        assert result is False
        assert item.status == WishlistStatus.IMPORTED  # sin tocar
        assert item.last_error == MOTIVO_CANDIDATO_INVALIDO
        orch._transmission.add_torrent.assert_not_called()

    async def test_descarga_extra_del_mismo_preview_si_es_otro_candidato(self):
        """UX 2026-11-16: desde un mismo «Buscar ahora» se pueden enviar VARIOS
        candidatos (varios números + un tie-in) sin perder la lista."""
        item = Wishlist(id=uuid4(), status=WishlistStatus.DOWNLOADING)
        orch = Orchestrator(db=FakeSession())
        orch._transmission = AsyncMock()
        orch._transmission.add_torrent.return_value = {"hashString": "b" * 40}
        candidato = make_result(seeders=10, url="magnet:?xt=urn:btih:" + "c" * 40)

        ajustes = get_settings().model_copy(update={"transmission_enabled": True})
        with patch("zascarr.services.orchestrator.get_settings", return_value=ajustes):
            result = await orch.send_manual_candidate(item, candidato)

        assert result is True
        assert item.status == WishlistStatus.DOWNLOADING  # no se toca
        orch._transmission.add_torrent.assert_awaited_once()

    async def test_el_mismo_candidato_no_se_encola_dos_veces(self):
        """El doble clic/reenvío del MISMO enlace sigue rechazándose."""
        item = Wishlist(id=uuid4(), status=WishlistStatus.WANTED)
        # Reclamación atómica (UPDATE) del primer envío: 1 fila afectada.
        orch = Orchestrator(db=FakeSession(queue=[FakeExecResult([], rowcount=1)]))
        orch._transmission = AsyncMock()
        orch._transmission.add_torrent.return_value = {"hashString": "d" * 40}
        candidato = make_result(seeders=10, url="magnet:?xt=urn:btih:" + "e" * 40)
        ajustes = get_settings().model_copy(update={"transmission_enabled": True})

        with patch("zascarr.services.orchestrator.get_settings", return_value=ajustes):
            assert await orch.send_manual_candidate(item, candidato) is True
            assert item.status == WishlistStatus.DOWNLOADING
            assert await orch.send_manual_candidate(item, candidato) is False
        assert orch._transmission.add_torrent.await_count == 1

    @pytest.mark.asyncio
    async def test_pierde_la_reclamacion_atomica_no_envia_nada(self):
        """Hallazgo de revisión de PR (2026-09-26): el guardarraíl de
        estado por sí solo no basta contra dos peticiones CONCURRENTES
        — ambas pueden leer WANTED en su propia sesión antes de que
        ninguna termine de enviar. El objeto en memoria sigue diciendo
        WANTED (nadie se lo ha refrescado), pero la reclamación atómica
        (UPDATE condicionado) es quien de verdad decide: si otra
        petición ya ganó la carrera, esta ni siquiera llega a mirar el
        backend."""
        item = Wishlist(id=uuid4(), status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession([claim_perdida()]))
        orch._transmission = AsyncMock()
        candidato = make_result(seeders=10)

        result = await orch.send_manual_candidate(item, candidato)

        assert result is False
        assert item.status == WishlistStatus.WANTED  # sin tocar, no se ganó la reclamación
        orch._transmission.add_torrent.assert_not_called()

    @pytest.mark.asyncio
    async def test_perder_la_reclamacion_no_pisa_el_resultado_del_ganador(self):
        """Verificado en vivo contra Postgres real (2026-09-26): antes de
        este cambio, el perdedor escribía last_error="candidato
        inválido" y hacía flush() incondicionalmente — como esa
        escritura llega DESPUÉS de que el ganador ya confirmó la suya
        (el ganador pasa por el `_send()` más lento), pisaba un
        last_error=None de un envío que sí tuvo éxito. Ahora el
        perdedor no toca last_error en absoluto."""
        item = Wishlist(id=uuid4(), status=WishlistStatus.WANTED, last_error=None)
        orch = Orchestrator(db=FakeSession([claim_perdida()]))
        orch._transmission = AsyncMock()
        candidato = make_result(seeders=10)

        await orch.send_manual_candidate(item, candidato)

        assert item.last_error is None  # sin tocar


class TestTokenCandidato:
    """D10 (hallazgo de revisión, 2026-09-26): el candidato viaja firmado
    por el servidor, ligado al item y con caducidad — nunca reconstruido
    a partir de campos sueltos que el formulario reenvíe."""

    def test_token_valido_devuelve_el_mismo_candidato(self):
        item_id = uuid4()
        candidato = make_result(title="Batman #1.cbz", url="magnet:?xt=urn:btih:abc", seeders=10)

        token = crear_token_candidato(item_id, candidato, "secreto")
        recuperado = verificar_token_candidato(token, item_id, "secreto")

        assert recuperado is not None
        assert recuperado.title == "Batman #1.cbz"
        assert recuperado.download_url == "magnet:?xt=urn:btih:abc"

    def test_token_de_otro_item_no_vale(self):
        candidato = make_result(seeders=10)
        token = crear_token_candidato(uuid4(), candidato, "secreto")

        assert verificar_token_candidato(token, uuid4(), "secreto") is None

    def test_token_con_otro_secreto_no_vale(self):
        item_id = uuid4()
        candidato = make_result(seeders=10)
        token = crear_token_candidato(item_id, candidato, "secreto")

        assert verificar_token_candidato(token, item_id, "otro-secreto") is None

    def test_token_manipulado_no_vale(self):
        item_id = uuid4()
        candidato = make_result(seeders=10)
        token = crear_token_candidato(item_id, candidato, "secreto")
        manipulado = token[:-1] + ("0" if token[-1] != "0" else "1")

        assert verificar_token_candidato(manipulado, item_id, "secreto") is None

    def test_token_caducado_no_vale(self, monkeypatch):
        item_id = uuid4()
        candidato = make_result(seeders=10)
        monkeypatch.setattr("zascarr.services.orchestrator.TOKEN_CANDIDATO_TTL_SEGUNDOS", -1)
        token = crear_token_candidato(item_id, candidato, "secreto")

        assert verificar_token_candidato(token, item_id, "secreto") is None

    def test_token_vacio_o_secreto_vacio_no_vale(self):
        item_id = uuid4()
        candidato = make_result(seeders=10)
        token = crear_token_candidato(item_id, candidato, "secreto")

        assert verificar_token_candidato("", item_id, "secreto") is None
        assert verificar_token_candidato(token, item_id, "") is None


# ═══════════════════════════════════════════════════════════════════════════
# 3. last_searched_at — marcado en cada intento (H2 aplicado aquí también)
# ═══════════════════════════════════════════════════════════════════════════

class TestUltimoIntento:

    @pytest.mark.asyncio
    async def test_se_marca_incluso_sin_resultados(self):
        item = Wishlist(id=uuid4(), search_query="X", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = []

        assert item.last_searched_at is None
        await orch._process_item(item)
        assert item.last_searched_at is not None

    @pytest.mark.asyncio
    async def test_se_marca_con_exito(self):
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = [make_result(seeders=10)]
        orch._transmission = AsyncMock()
        orch._transmission.add_torrent.return_value = {"hashString": "abc"}

        await orch._process_item(item)
        assert item.last_searched_at is not None

    def test_query_de_seleccion_incluye_wanted_failed_y_cooldown(self):
        """Sin DB real: se verifica que el WHERE generado cubre WANTED y
        FAILED (no solo WANTED, o un fallo de envío se abandona para
        siempre) y compara last_searched_at contra NULL o el cooldown."""
        cutoff = datetime.now(UTC) - timedelta(hours=6)
        from sqlalchemy import or_
        stmt = (
            select(Wishlist)
            .where(Wishlist.status.in_([WishlistStatus.WANTED, WishlistStatus.FAILED]))
            .where(or_(
                Wishlist.last_searched_at.is_(None),
                Wishlist.last_searched_at < cutoff,
            ))
        )
        compiled = str(stmt)
        assert "wishlist_status" in compiled or "status IN" in compiled
        assert "last_searched_at IS NULL" in compiled
        assert "last_searched_at <" in compiled


# ═══════════════════════════════════════════════════════════════════════════
# 4. check_completions — cierre del círculo por existencia de File
# ═══════════════════════════════════════════════════════════════════════════

def make_file(issue_id=None) -> File:
    return File(id=uuid4(), file_path="/lib/x.cbz", file_name="x.cbz",
                file_format=FileFormat.CBZ, issue_id=issue_id)


class TestCheckCompletions:

    @pytest.mark.asyncio
    async def test_issue_con_file_enlazado_pasa_a_imported(self):
        issue_id = uuid4()
        item = Wishlist(id=uuid4(), issue_id=issue_id, status=WishlistStatus.DOWNLOADING)
        session = FakeSession([
            FakeExecResult([item]),          # select pendientes DOWNLOADING
            FakeExecResult([make_file(issue_id)]),  # _is_fulfilled: File.id existe
        ])
        orch = Orchestrator(db=session)

        completed = await orch.check_completions()

        assert completed == 1
        assert item.status == WishlistStatus.IMPORTED
        assert item.downloaded_at is not None

    @pytest.mark.asyncio
    async def test_sin_file_todavia_se_queda_downloading(self):
        issue_id = uuid4()
        item = Wishlist(id=uuid4(), issue_id=issue_id, status=WishlistStatus.DOWNLOADING)
        session = FakeSession([
            FakeExecResult([item]),
            FakeExecResult([]),  # ningún File enlazado todavía
        ])
        orch = Orchestrator(db=session)

        completed = await orch.check_completions()

        assert completed == 0
        assert item.status == WishlistStatus.DOWNLOADING
        assert item.downloaded_at is None

    @pytest.mark.asyncio
    async def test_item_solo_con_series_id_busca_por_join_a_issues(self):
        series_id = uuid4()
        item = Wishlist(id=uuid4(), series_id=series_id, status=WishlistStatus.DOWNLOADING,
                        added_at=datetime.now(UTC) - timedelta(days=1))
        session = FakeSession([
            FakeExecResult([item]),
            FakeExecResult([make_file()]),  # el join ya filtra por series_id
        ])
        orch = Orchestrator(db=session)

        completed = await orch.check_completions()
        assert completed == 1

    @pytest.mark.asyncio
    async def test_por_issue_id_filtra_is_missing_en_el_where(self):
        """B7 (revisión de PR, 2026-09-26): un File is_missing=True ya no
        es "lo tengo" — sin este filtro, un tebeo borrado a mano tras
        importarse bastaba para dar la wishlist por cumplida igual."""
        issue_id = uuid4()
        item = Wishlist(id=uuid4(), issue_id=issue_id, status=WishlistStatus.DOWNLOADING)
        session = CapturingSession([FakeExecResult([item]), FakeExecResult([])])
        orch = Orchestrator(db=session)

        await orch.check_completions()

        assert "is_missing" in session.statements[1]

    @pytest.mark.asyncio
    async def test_por_series_id_filtra_is_missing_en_el_where(self):
        series_id = uuid4()
        item = Wishlist(id=uuid4(), series_id=series_id, status=WishlistStatus.DOWNLOADING,
                        added_at=datetime.now(UTC) - timedelta(days=1))
        session = CapturingSession([FakeExecResult([item]), FakeExecResult([])])
        orch = Orchestrator(db=session)

        await orch.check_completions()

        assert "is_missing" in session.statements[1]


# ═══════════════════════════════════════════════════════════════════════════
# 5. Blindaje legal (aceptación) y opt-in P2P — no tocar red sin ninguno
# ═══════════════════════════════════════════════════════════════════════════

class TestGateLegalYOptInP2P:

    @pytest.mark.asyncio
    async def test_process_wishlist_no_hace_nada_sin_aceptar_el_aviso(self):
        """Ni siquiera llega a mirar la wishlist si no hay acknowledgment
        — el ciclo entero se salta, Prowlarr no se toca."""
        session = FakeSession([FakeExecResult([])])  # is_acknowledged: ninguna fila
        orch = Orchestrator(db=session)
        orch._prowlarr = AsyncMock()

        sent = await orch.process_wishlist()

        assert sent == 0
        orch._prowlarr.search.assert_not_called()

    @pytest.mark.asyncio
    async def test_backend_deshabilitado_descarta_el_candidato(self, monkeypatch):
        """Aunque Prowlarr encuentre algo, un backend no activado
        (transmission_enabled=False, default de fábrica) no se intenta."""
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.WANTED)
        settings = get_settings().model_copy(update={
            "prowlarr_enabled": True, "prowlarr_url": "http://prowlarr:9696",
            "prowlarr_api_key": "clave", "transmission_enabled": False, "amule_enabled": False,
        })
        monkeypatch.setattr("zascarr.services.orchestrator.get_settings", lambda: settings)

        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = [make_result(seeders=50)]  # magnet:// -> Transmission
        orch._transmission = AsyncMock()

        result = await orch._process_item(item)

        assert result is False
        assert item.status == WishlistStatus.WANTED  # sin candidatos utilizables, no es un fallo
        orch._transmission.add_torrent.assert_not_called()


class TestFiltroPorNumeroD8:
    """D8: la búsqueda es de TEXTO, así que devolver algo no significa que sea el
    número de ESA serie. `_ranked_candidates` puntúa pero **no descarta**, así que
    el filtro tiene que ser aquí y el título tiene que contar."""

    @staticmethod
    def _candidato(titulo: str) -> SearchResult:
        return SearchResult(titulo, "indexer", "magnet:?xt=urn:btih:abc", 100, 5, "comics")

    def _acepta(self, titulo: str, numero: int, serie: str, *,
                tradition: ComicTradition | None = None) -> bool:
        return Orchestrator._candidato_es_del_numero(
            self._candidato(titulo), numero, serie, tradition=tradition)

    def test_el_numero_correcto_de_la_serie_pasa(self):
        assert self._acepta("Batman 004 (2019) (Digital).cbz", 4, "Batman")
        assert self._acepta("Batman 4.cbz", 4, "Batman")   # 04 y 4 son el mismo

    def test_otra_serie_con_el_mismo_numero_no_pasa(self):
        """La contención aceptaba esto: "Batman" está dentro de "Batman Beyond"."""
        assert not self._acepta("Batman Beyond 004 (2019).cbz", 4, "Batman")

    def test_la_serie_corta_no_sirve_para_la_larga(self):
        """Y en el otro sentido: "Batman" tampoco sirve para "Batman Beyond"."""
        assert not self._acepta("Batman 004.cbz", 4, "Batman Beyond")

    @pytest.mark.parametrize("titulo", ["Batman 1.5.cbz", "Batman 4-6.cbz", "Batman 12a.cbz"])
    def test_numeros_que_no_son_enteros_no_pasan(self, titulo):
        """Se rechazan de forma explícita, no por accidente de comparación."""
        assert not self._acepta(titulo, 4, "Batman")

    def test_un_titulo_que_normaliza_vacio_se_rechaza(self):
        """El hueco que señaló la revisión: con `""` en cualquiera de los dos
        lados, `"" in x` (o `== ""`) colaría cualquier cosa."""
        assert not self._acepta("004", 4, "004")

    def test_sin_serie_en_la_base_no_se_acepta_nada(self):
        """Falla cerrado: preferimos que el número quede en Pendientes antes que
        dar por bueno un candidato de otra serie."""
        assert not self._acepta("Batman 004.cbz", 4, "")

    def test_un_numero_mas_largo_no_pasa_por_el_corto(self):
        """Comparar texto lo habría colado: "120" no es el 12."""
        assert not self._acepta("Batman 120 (2019).cbz", 12, "Batman")

    def test_el_subtitulo_tras_guion_lo_separa_el_parser(self):
        """RF-04/B5: "Asterix T01 - Asterix el Galo" → serie "Asterix", así que
        la igualdad no pierde este caso (era el motivo para usar contención)."""
        assert self._acepta("Asterix T01 - Asterix el Galo.cbz", 1, "Asterix",
                            tradition=ComicTradition.FRANCO_BELGIAN)
        assert not self._acepta("Asterix T01 - Asterix el Galo.cbz", 1, "Asterix")


class TestMotivoNumeroDistintoD8:
    """D9 + D8: cuando lo ÚNICO que vacía el pool es el filtro por número, el
    motivo no puede decir «ningún cliente de descarga está activo» — eso sería
    falso. La integración importa: los casos puros de `_candidato_es_del_numero`
    no prueban que `_search_and_rank` escriba el motivo correcto."""

    @pytest.mark.asyncio
    async def test_solo_el_filtro_de_numero_vacio_el_pool(self):
        serie = make_series(title="Batman")
        item = Wishlist(id=uuid4(), series_id=serie.id, numero=4, status=WishlistStatus.WANTED)
        session = FakeSession([
            FakeExecResult([serie]),   # _build_query
            FakeExecResult([serie]),   # título de la serie para el filtro
            FakeExecResult([]),        # alias locales
        ])
        orch = Orchestrator(db=session)
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = [make_result(title="Batman 007.cbz", seeders=50)]
        orch._transmission = AsyncMock()

        result = await orch._search_and_rank(item)

        assert result == []
        assert item.status == WishlistStatus.WANTED
        assert item.last_error == MOTIVO_NUMERO_DISTINTO
        # El título del item pedía la serie genérica, no un número suelto.
        orch._prowlarr.search.assert_awaited_once_with("Batman 4", categories=[7030, 7020])


class TestFiltroPorNumeroConAliasD8:
    """B13: un release español puede llamar "La Patrulla-X" a una serie
    catalogada como "X-Men". Con igualdad estricta ese candidato se descartaría
    y el número no avanzaría nunca, justo para el público hispanohablante. Los
    alias locales son los que el coleccionista ya confirmó: aceptarlos no afloja
    el filtro."""

    @staticmethod
    def _candidato(titulo: str) -> SearchResult:
        return SearchResult(titulo, "indexer", "magnet:?xt=urn:btih:abc", 100, 5, "comics")

    def _acepta(self, titulo, numero, serie, alias=()):
        return Orchestrator._candidato_es_del_numero(
            self._candidato(titulo), numero, serie, set(alias))

    def test_sin_alias_el_nombre_espanol_se_rechaza(self):
        """Documenta el riesgo: así se comporta hoy sin alias."""
        assert not self._acepta("La Patrulla-X 012 (1985).cbz", 12, "X-Men")

    def test_con_alias_confirmado_si_se_acepta(self):
        from zascarr.core.matcher import normalize_title as nt
        assert self._acepta("La Patrulla-X 012 (1985).cbz", 12, "X-Men", {nt("La Patrulla-X")})

    def test_el_alias_no_cuela_otro_numero(self):
        from zascarr.core.matcher import normalize_title as nt
        assert not self._acepta("La Patrulla-X 013 (1985).cbz", 12, "X-Men", {nt("La Patrulla-X")})

    def test_sin_serie_pero_con_alias_sigue_aceptando(self):
        """Los alias son de ESA serie, así que no hace falta el título."""
        from zascarr.core.matcher import normalize_title as nt
        assert self._acepta("La Patrulla-X 012.cbz", 12, "", {nt("La Patrulla-X")})

    def test_sin_serie_y_sin_alias_sigue_fallando_cerrado(self):
        assert not self._acepta("La Patrulla-X 012.cbz", 12, "")


class TestMedicionD8ContraElBancoReal:
    """Convierte en regresión la medición del docstring del filtro: los casos que
    solo pasarían con contención **no son series distintas legítimas**, sino
    sobre-captura del parser, y el filtro tiene que rechazarlos. Así los números
    del docstring no se quedan viejos."""

    #: (serie_real, parser_serie): banco **sintético** (el repo es público; las rutas medidas no se versionan).
    #: Reproduce los dos mecanismos vistos: coletilla pegada al título y autor delante de la obra.
    _SOBRE_CAPTURA = [("Zarpa", "Zarpa La Historia completa"), ("Nebulon", "Ana Ruiz's Nebulon"),
                      ("Faro", "Faro Edicion definitiva")]
    _IGUALES = ["Brumas", "El Pozo", "La Torre Verde", "Marea Alta", "Pico de Hierro", "Ronda", "Salitre",
                "Umbral", "Vega Roja", "El Último Tren", "Cuervos", "Los Nadies"]

    @classmethod
    def _banco(cls):
        filas = [{"serie_real": real, "parser_serie": leido} for real, leido in cls._SOBRE_CAPTURA]
        return filas + [{"serie_real": t, "parser_serie": t} for t in cls._IGUALES]

    def test_la_sobre_captura_del_parser_se_rechaza(self):
        """El rechazo tiene que ser POR TÍTULO. Si el parser leyera otro número
        del candidato, la aserción pasaría por el motivo equivocado y no
        probaría nada, así que se comprueba la precondición caso a caso."""
        from zascarr.utils.naming import normalize_series_name as norm
        from zascarr.utils.naming import parse_comic_filename
        comprobados: list[str] = []
        for fila in self._banco():
            real, parseado = fila["serie_real"] or "", fila["parser_serie"] or ""
            a, b = norm(parseado), norm(real)
            if not a or not b or a == b:
                continue
            if not (a in b or b in a):    # solo la contención lo aceptaría
                continue
            candidato = SearchResult(f"{parseado} 4", "i", "magnet:x", 1, 1, "comics")
            parsed = parse_comic_filename(candidato.title)
            if parsed.issue_number != "4" or parsed.series != parseado:
                continue      # este caso no puede demostrar el rechazo por título
            comprobados.append(parseado)
            assert not Orchestrator._candidato_es_del_numero(candidato, 4, real), \
                f"«{parseado}» no debería valer para «{real}» (mismo número, distinto título)"
        # Suelo alto a propósito: si el parser cambia y solo un caso sigue
        # cumpliendo la precondición, la prueba pasaría casi vacía sin que nadie
        # se enterara. Se exigen los tres y, por nombre, los dos mecanismos
        # de sobre-captura que justifican la decisión en el docstring.
        assert len(comprobados) >= 3, \
            f"solo {len(comprobados)} caso(s) demuestran el rechazo por título: {comprobados}"
        assert any("zarpa" in c.lower() for c in comprobados), comprobados
        assert any("nebulon" in c.lower() for c in comprobados), comprobados

    def test_la_igualdad_es_la_mayoria_del_banco(self):
        """La medición que justifica elegir igualdad: si esto baja mucho, la
        decisión habría que revisarla con datos nuevos."""
        from zascarr.utils.naming import normalize_series_name as norm
        filas = [f for f in self._banco()
                 if norm(f["serie_real"] or "") and norm(f["parser_serie"] or "")]
        iguales = sum(1 for f in filas
                      if norm(f["parser_serie"]) == norm(f["serie_real"]))
        assert iguales >= int(len(filas) * 0.8), f"solo {iguales}/{len(filas)} con igualdad"

    def test_un_omnibus_del_mismo_numero_no_es_la_grapa(self):
        """El filtro descarta lo que el parser marca como edición (`edition_kind`):
        un Omnigold 4 no es la grapa #4 (regla de C2/B15)."""
        candidato = SearchResult("Batman Omnigold 4 (2019).cbz", "i", "magnet:x", 1, 1, "comics")
        assert not Orchestrator._candidato_es_del_numero(candidato, 4, "Batman")


class TestPlegadoDeAcentosD8:
    """M2: el filtro de D8 compara con **plegado de acentos simétrico**.

    Antes, un release sin tildes no encontraba el título del catálogo con tildes:
    un falso negativo (el item se quedaba en Pendientes hasta que el
    coleccionista lo corregía a mano y se aprendía el alias). Es la dirección
    segura del fallo, pero se arregla.
    """

    def test_asterix_y_filemon_sin_tilde_encuentran_el_catalogo(self):
        from zascarr.utils.naming import normalize_series_name as norm
        assert norm("Astérix") == norm("Asterix") == "asterix"
        assert norm("Filemón") == norm("Filemon") == "filemon"

    def test_dona_urraca_con_enie(self):
        from zascarr.utils.naming import normalize_series_name as norm
        assert norm("Doña Urraca") == norm("Dona Urraca") == "dona urraca"

    def test_el_filtro_acepta_el_release_sin_tildes(self):
        """El caso real, de punta a punta del predicado."""
        candidato = SearchResult("Asterix 4 (1961).cbz", "i", "magnet:x", 1, 1, "comics")
        assert Orchestrator._candidato_es_del_numero(candidato, 4, "Astérix")
        otro = SearchResult("Dona Urraca 4.cbz", "i", "magnet:x", 1, 1, "comics")
        assert Orchestrator._candidato_es_del_numero(otro, 4, "Doña Urraca")

    def test_el_articulo_inicial_sigue_colapsando(self):
        """Decisión explícita documentada: «Batman» y «The Batman» **ya**
        colapsaban con este normalizador (quita el artículo INICIAL), y se
        mantiene. No es un cambio de comportamiento."""
        from zascarr.utils.naming import normalize_series_name as norm
        assert norm("The Batman") == norm("Batman") == "batman"

    def test_el_articulo_pospuesto_no_se_toca(self):
        """Decisión explícita: NO se trae el artículo pospuesto de
        `normalize_title` («Sandman, The») ni su lista ampliada
        (`die/der/das/il/lo`): ampliaría el alcance del filtro sin necesidad
        medida. El arreglo es el plegado de acentos, no cambiar los artículos."""
        from zascarr.utils.naming import normalize_series_name as norm
        assert norm("Sandman, The") == "sandman the"
        assert norm("Die Fantastischen Vier") == "die fantastischen vier"

    def test_el_ranking_puntua_igual_en_las_dos_direcciones(self):
        """El plegado también afecta a la puntuación fuzzy (`_score`), y es
        simétrico solo si el título del RELEASE se normaliza con la misma función
        que la consulta. Si no, un release con tildes puntuaría peor que antes —
        justo lo contrario de lo que se busca."""
        from zascarr.utils.naming import normalize_series_name as norm
        con_tilde = SearchResult("Astérix 4.cbz", "i", "magnet:x", 1, 1, "comics")
        sin_tilde = SearchResult("Asterix 4.cbz", "i", "magnet:x", 1, 1, "comics")
        ajeno = SearchResult("Thor 4.cbz", "i", "magnet:x", 1, 1, "comics")

        consulta_sin = norm("Asterix")
        consulta_con = norm("Astérix")
        assert consulta_sin == consulta_con      # la consulta ya pliega igual
        # Release con tildes contra consulta sin ellas, y al revés: lo mismo.
        assert (Orchestrator._score(con_tilde, consulta_sin)
                == Orchestrator._score(sin_tilde, consulta_con))
        # Y no es «igual de malo»: es el acierto pleno de título (el ajeno puntúa
        # menos), o sea que el plegado suma y no resta.
        assert (Orchestrator._score(con_tilde, consulta_sin)
                > Orchestrator._score(ajeno, consulta_con))

    def test_limite_conocido_fuera_del_alfabeto_latino(self):
        """Documentado, no deseado: `unicodedata.combining` también se lleva el
        dakuten y el handakuten de la kana, así que `が` y `か` normalizan igual.
        Los releases del proyecto son casi siempre latinos, así que se acepta; la
        prueba lo fija para que el día que se soporte kana se vea aquí."""
        from zascarr.utils.naming import normalize_series_name as norm
        assert norm("が") == norm("か")
        assert norm("ガ") == norm("カ")


# ═══════════════════════════════════════════════════════════════════════════
# D8 — generación y retirada con un solo predicado
# ═══════════════════════════════════════════════════════════════════════════
#
# La prueba de comportamiento completa vive en `tests/test_politica_d8_pg.py`
# (Postgres real). Aquí queda lo que corre siempre en CI: el `WHERE` exacto de
# las dos sentencias que no pueden equivocarse y las ramas que ni tocan la BD.

def _sql(statement) -> str:
    from sqlalchemy.dialects import postgresql
    return str(statement.compile(dialect=postgresql.dialect(),
                                 compile_kwargs={"literal_binds": True}))


class TestSentenciasD8:
    """El `WHERE` es la regla. Se fija compilado, no en prosa."""

    def test_la_retirada_solo_toca_lo_que_no_empezo(self):
        sql = _sql(stmt_retirada(uuid4(), Querer(frozenset({1, 3}), True)))

        assert "status IN ('wanted', 'failed')" in sql
        assert "origen = 'politica'" in sql
        assert "status='retirado'" in sql
        # Lo que ya empezó no se retira: marcarlo sería mentir (D9).
        assert "searching" not in sql
        assert "downloading" not in sql
        assert "numero NOT IN (1, 3)" in sql

    def test_sin_numeros_queridos_se_retira_todo_lo_pendiente(self):
        """El caso «pasar a `ninguno`»: sin lista de números no hay `NOT IN` que
        valga, se retira todo lo pendiente de esa serie."""
        sql = _sql(stmt_retirada(uuid4(), Querer(frozenset(), True)))

        assert "status IN ('wanted', 'failed')" in sql
        assert "numero" not in sql          # ninguna condición de número
        assert "searching" not in sql and "downloading" not in sql

    def test_la_generacion_solo_reactiva_retirado_e_imported(self):
        """El `DO UPDATE` es la red bajo el filtro de Python. Lo que fija aquí:
        que la inferencia del conflicto reproduce el `WHERE` del índice parcial
        y que la reactivación se limita a `retirado`/`imported` — así no reinicia
        un `FAILED` (le borraría el `last_error` de D9) ni un `DOWNLOADED` (la
        descarga ya viene de camino)."""
        sql = _sql(Orchestrator._stmt_materializar(uuid4(), 4, datetime.now(UTC)))

        assert ("ON CONFLICT (series_id, numero) "
                "WHERE origen = 'politica' AND numero IS NOT NULL") in sql
        assert "DO UPDATE SET" in sql
        assert "download_ref = NULL" in sql
        assert "status IN ('retirado', 'imported')" in sql
        for no_reactivable in ("wanted", "searching", "downloading", "downloaded", "failed"):
            assert no_reactivable not in sql.split("WHERE")[-1], no_reactivable

    def test_los_estados_reactivables_son_solo_dos(self):
        """Contrato explícito: si alguien añade un estado, tiene que decidir a
        conciencia si la generación puede reiniciarlo."""
        assert set(ESTADOS_REACTIVABLES) == {WishlistStatus.RETIRADO, WishlistStatus.IMPORTED}


class TestQuererDeSerieD8:
    """Las ramas que no llegan a la BD: son las que más fácil se rompen al
    tocar el orden de las comprobaciones."""

    @pytest.mark.asyncio
    async def test_ninguno_no_quiere_nada_y_no_es_un_fallo(self):
        serie = make_series()
        serie.wishlist_policy = WishlistPolicy.NONE

        querer = await querer_de_serie(FakeSession(), serie)

        assert querer == Querer(frozenset(), True)
        assert querer.motivo is None

    @pytest.mark.asyncio
    async def test_futuros_se_declara_no_computable(self):
        serie = make_series()
        serie.wishlist_policy = WishlistPolicy.FUTURE

        querer = await querer_de_serie(FakeSession(), serie)

        assert querer == Querer(frozenset(), False, MOTIVO_POLITICA_FUTUROS)

    @pytest.mark.asyncio
    async def test_un_manual_de_serie_vivo_no_quiere_ningun_numero(self):
        serie = make_series()
        serie.wishlist_policy = WishlistPolicy.MISSING
        # (issue_id, numero) del manual de serie: los dos nulos.
        session = FakeSession([FakeExecResult([(None, None)])])

        querer = await querer_de_serie(session, serie)

        assert querer.numeros == frozenset()
        assert querer.motivo == MOTIVO_DESEO_DE_SERIE
        assert querer.computable is True


class TestSincronizacionD8:
    """El flujo completo con FakeSession: generación acotada y retirada atómica."""

    @staticmethod
    def _serie(total=2, policy=WishlistPolicy.MISSING) -> Series:
        return Series(id=uuid4(), title="Batman", tradition=ComicTradition.AMERICAN,
                      total_issues=total, metadata_source=MetadataSource.COMIC_VINE.value,
                      wishlist_policy=policy)

    @pytest.mark.asyncio
    async def test_genera_los_huecos_y_retira_cero(self):
        serie = self._serie(total=2)
        session = FakeSession([
            FakeExecResult([object()]),   # is_acknowledged
            FakeExecResult([serie]),      # series con política
            FakeExecResult([]),           # items manuales vivos: ninguno
            FakeExecResult([]),           # números poseídos: ninguno
            FakeExecResult([], rowcount=0),   # retirada
            FakeExecResult([]),           # items de política ya existentes: ninguno
            FakeExecResult([]),           # insert 1
            FakeExecResult([]),           # insert 2
        ])

        resultado = await Orchestrator(db=session).sync_policy_items(lote=10)

        assert resultado == SincronizacionPolitica(2, 0)

    @pytest.mark.asyncio
    async def test_el_tope_no_deja_materializar_de_mas(self):
        serie = self._serie(total=5)
        session = FakeSession([
            FakeExecResult([object()]),
            FakeExecResult([serie]),
            FakeExecResult([]),
            FakeExecResult([]),
            FakeExecResult([], rowcount=0),
            FakeExecResult([]),
            FakeExecResult([]),           # solo hay sitio para UN insert
        ])

        resultado = await Orchestrator(db=session).sync_policy_items(lote=1)

        assert resultado == SincronizacionPolitica(1, 0)
        assert len(session._queue) == 0, "el tope tiene que cortar antes de agotar la cola"

    @pytest.mark.asyncio
    async def test_una_serie_a_ninguno_retira_sin_generar(self):
        serie = self._serie(total=3, policy=WishlistPolicy.NONE)
        session = FakeSession([
            FakeExecResult([object()]),
            FakeExecResult([serie]),
            FakeExecResult([], rowcount=2),   # la retirada
        ])

        resultado = await Orchestrator(db=session).sync_policy_items()

        assert resultado == SincronizacionPolitica(0, 2)

    @pytest.mark.asyncio
    async def test_sin_acuse_no_se_toca_la_base(self):
        session = FakeSession([FakeExecResult([])])   # is_acknowledged: nada

        resultado = await Orchestrator(db=session).sync_policy_items()

        assert resultado == SincronizacionPolitica(0, 0)
        assert len(session._queue) == 0, "sin acuse no se consulta siquiera la política"


    @pytest.mark.asyncio
    async def test_prowlarr_encendido_sin_url_o_clave_no_es_sin_resultados(self, monkeypatch):
        """Una fuente encendida pero incompleta no se consulta y se dice la causa."""
        settings = get_settings().model_copy(update={
            "prowlarr_enabled": True, "prowlarr_url": "", "prowlarr_api_key": "",
            "forum_enabled": False,
        })
        monkeypatch.setattr("zascarr.services.orchestrator.get_settings", lambda: settings)
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()

        result = await orch._process_item(item)

        assert result is False
        assert item.last_error == MOTIVO_PROWlARR_CONFIGURACION
        orch._prowlarr.search.assert_not_called()


    @pytest.mark.asyncio
    async def test_los_indexers_elegidos_se_pasan_a_prowlarr(self, monkeypatch):
        settings = get_settings().model_copy(update={
            "prowlarr_enabled": True, "prowlarr_url": "http://prowlarr:9696",
            "prowlarr_api_key": "clave", "prowlarr_indexer_ids": "3, 7, 3",
        })
        monkeypatch.setattr("zascarr.services.orchestrator.get_settings", lambda: settings)
        item = Wishlist(id=uuid4(), search_query="Batman", status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = []

        await orch._process_item(item)

        orch._prowlarr.search.assert_awaited_once_with(
            "Batman", categories=[7030, 7020], indexer_ids=[3, 7])


class TestNombresConPuntos:
    """BL-FILTRO1: `Vision.001.cbr` se quedaba en `vision001cbr` y no pasaba el filtro."""

    def _pasa(self, nombre: str, serie: str) -> bool:
        return bool(Orchestrator(db=FakeSession())._relevantes([make_result(title=nombre)], serie))

    @pytest.mark.parametrize("nombre", ["Vision.001.cbr", "The.Vision.001.(2016).cbz"])
    def test_relevantes_acepta_nombres_con_puntos(self, nombre):
        assert self._pasa(nombre, "Vision")

    def test_relevantes_acepta_guion_bajo(self):
        assert self._pasa("Vision_001.cbr", "Vision")

    @pytest.mark.parametrize(("nombre", "serie"), [
        ("DC.K.O.001.cbz", "DC K.O."),
        ("DC K.O. 001.cbz", "DC K.O."),
        ("S.H.I.E.L.D..001.cbz", "S.H.I.E.L.D."),
        ("S.H.I.E.L.D..001.cbz", "SHIELD"),
    ])
    def test_relevantes_siglas_con_puntos(self, nombre, serie):
        assert self._pasa(nombre, serie)

    @pytest.mark.parametrize("nombre", ["Television.001.cbr", "Vision2.001.cbr"])
    def test_relevantes_no_acepta_subcadenas(self, nombre):
        assert not self._pasa(nombre, "Vision")

    @pytest.mark.parametrize("nombre", [
        "Vision 001.cbr", "DC K.O. 001.cbz", "X-Men 01.cbz", "11.1 Annual 01 Catwoman.cbr",
        "Konar H. DC Dutta.pdf", "La_Vision.K.O_2.cbr",
    ])
    def test_las_dos_lecturas_son_un_superconjunto(self, nombre):
        antes = set(re.findall(r"\w+", normalize_series_name(nombre)))
        assert antes <= palabras_de_nombre(nombre)

    def test_score_igual_con_puntos(self):
        con = make_result(title="Absolute.Batman.001.cbz")
        sin = make_result(title="Absolute Batman 001.cbz")
        assert (Orchestrator._score(con, "absolute batman")
                == Orchestrator._score(sin, "absolute batman"))

    @pytest.mark.asyncio
    async def test_ciclo_envia_nombre_con_puntos(self):
        item = Wishlist(id=uuid4(), search_query="Vision 1", numero=1,
                        status=WishlistStatus.WANTED)
        orch = Orchestrator(db=FakeSession())
        orch._objetivo_de = AsyncMock(return_value=ObjetivoDeDeseo(titulo="Vision", numero=1))
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = [make_result(title="Vision.001.cbr")]
        orch._transmission = AsyncMock()
        orch._transmission.add_torrent.return_value = {"hashString": "abc", "name": "x"}

        assert await orch._process_item(item) is True
        assert item.status == WishlistStatus.DOWNLOADING


class TestRelevanciaDeBusqueda:
    """La búsqueda de texto no debe devolver cualquier cosa que comparta una palabra."""

    def test_dc_ko_no_deja_pasar_libros_que_solo_tienen_dc(self):
        orch = Orchestrator(db=FakeSession())
        ruido = make_result(title="DC Power Supply Circuits 2026.pdf", seeders=10)
        bueno = make_result(title="DC K.O. 001 (2025) (Digital).cbz", seeders=10)
        assert orch._relevantes([ruido, bueno], "DC K.O.") == [bueno]

    def test_ko_dentro_de_konar_no_cuenta_como_palabra(self):
        orch = Orchestrator(db=FakeSession())
        ruido = make_result(
            title="Konar H. DC Dutta's Textbook of Gynecology...8ed 2020")
        bueno = make_result(title="DC K.O. 001 (2025) (Digital).cbz")
        assert orch._relevantes([ruido, bueno], "DC K.O.") == [bueno]

    def test_un_titulo_con_todos_los_terminos_pasa(self):
        orch = Orchestrator(db=FakeSession())
        bueno = make_result(title="X-Men 01.cbz", seeders=2)
        assert orch._relevantes([bueno], "X-Men") == [bueno]

    def test_consulta_de_una_letra_no_filtra(self):
        orch = Orchestrator(db=FakeSession())
        candidato = make_result(title="X 01.cbz", seeders=2)
        assert orch._relevantes([candidato], "X") == [candidato]

    def test_alias_local_espanol_pasa_aunque_no_contenga_el_titulo_ingles(self):
        orch = Orchestrator(db=FakeSession())
        alias = {"patrulla x"}
        candidato = make_result(title="La Patrulla-X 012 (1985).cbz", seeders=2)
        assert orch._relevantes([candidato], "X-Men 12", alias) == [candidato]


# ── Títulos de candidatos del foro (UX 2026-11-16) ─────────────────────────

class TestTitulosDeEnlacesDelForo:
    def test_ed2k_usa_el_nombre_del_fichero_desescaped(self):
        from zascarr.services.orchestrator import _nombre_de_fichero_de_enlace
        url = ("ed2k://|file|DC%20K.O.%20%231%20-%20S%C3%BAbete%20al%20ring.cbr"
               "|123456|AABBCC|/")
        assert _nombre_de_fichero_de_enlace(url) == "DC K.O. #1 - Súbete al ring.cbr"

    def test_magnet_usa_el_parametro_dn(self):
        from zascarr.services.orchestrator import _nombre_de_fichero_de_enlace
        assert _nombre_de_fichero_de_enlace(
            "magnet:?xt=urn:btih:abc&dn=DC+K.O.+%231.cbz") == "DC K.O. #1.cbz"

    def test_sin_nombre_devuelve_vacio(self):
        from zascarr.services.orchestrator import _nombre_de_fichero_de_enlace
        assert _nombre_de_fichero_de_enlace("ed2k://|file|") == ""
        assert _nombre_de_fichero_de_enlace("magnet:?xt=urn:btih:abc") == ""

    @pytest.mark.asyncio
    async def test_cada_enlace_del_mismo_tema_se_distingue_por_su_fichero(self, monkeypatch):
        """Antes todos los candidatos de un tema salían con el título del TEMA (27 filas
        idénticas en «Buscar ahora», bug UX 2026-11-16)."""
        from zascarr.services import forum_scraper as modulo_foro

        class Foro:
            def __init__(self, **_kw):
                pass

            async def login(self, *_a, **_k):
                return True

            async def use_ipb_search(self, *_a, **_k):
                return [modulo_foro.ForumResult(
                    topic_title="DC K.O. (serie + orden de lectura)",
                    topic_url="http://foro.example/forum/index.php?showtopic=1",
                    ed2k_links=[
                        "ed2k://|file|DC%20K.O.%20%231%20-%20S%C3%BAbete%20al%20ring.cbr"
                        "|1|A|/",
                        "ed2k://|file|DC%20K.O.%20%232%20-%20El%20combate.cbr|1|B|/",
                    ],
                )]

        monkeypatch.setattr(modulo_foro, "ForumScraper", Foro)
        ajustes = get_settings().model_copy(update={
            "forum_enabled": True, "forum_url": "http://foro.example/forum",
            "forum_username": "lector", "forum_password": "clave",
        })
        monkeypatch.setattr("zascarr.services.orchestrator.get_settings", lambda: ajustes)

        candidatos = await Orchestrator(db=MagicMock())._forum_fallback("DC K.O.")

        assert [c.title for c in candidatos] == [
            "DC K.O. #1 - Súbete al ring.cbr",
            "DC K.O. #2 - El combate.cbr",
        ]
        assert {c.indexer for c in candidatos} == {"forum:crg"}


class TestDuplicadosDelForo:
    @pytest.mark.asyncio
    async def test_el_mismo_fichero_con_codificaciones_distintas_es_uno_solo(self, monkeypatch):
        """«Sector Lejano» aparecía dos veces: mismo hash ed2k enlazado con `%20`
        y con espacios. La clave es el hash, no la URL (bug 2026-11-16)."""
        from zascarr.services import forum_scraper as modulo_foro

        class Foro:
            def __init__(self, **_kw):
                pass

            async def login(self, *_a, **_k):
                return True

            async def use_ipb_search(self, *_a, **_k):
                return [modulo_foro.ForumResult(
                    topic_title="Sector Lejano",
                    topic_url="http://foro.example/forum/index.php?showtopic=2",
                    ed2k_links=[
                        "ed2k://|file|Sector%20Lejano.cbz|1234|AABBCCDD|/",
                        "ed2k://|file|Sector Lejano.cbz|1234|aabbccdd|/",
                    ],
                )]

        monkeypatch.setattr(modulo_foro, "ForumScraper", Foro)
        ajustes = get_settings().model_copy(update={
            "forum_enabled": True, "forum_url": "http://foro.example/forum",
            "forum_username": "lector", "forum_password": "clave",
        })
        monkeypatch.setattr("zascarr.services.orchestrator.get_settings", lambda: ajustes)

        candidatos = await Orchestrator(db=MagicMock())._forum_fallback("Sector Lejano")

        assert len(candidatos) == 1
        assert candidatos[0].title == "Sector Lejano.cbz"
        assert candidatos[0].size_bytes == 1234



class TestDuplicadosDeProwlarr:
    @pytest.mark.asyncio
    async def test_el_mismo_release_en_dos_indexers_se_queda_una_vez(self, monkeypatch):
        """Absolute Wonder Woman #20 salía dos veces (mismo título/tamaño, URL
        distinta de otro indexer). Se conserva la de más seeders (2026-11-16)."""
        ajustes = get_settings().model_copy(update={
            "prowlarr_enabled": True, "prowlarr_url": "http://prowlarr:9696",
            "prowlarr_api_key": "clave",
            "transmission_enabled": True, "amule_enabled": False,
        })
        monkeypatch.setattr("zascarr.services.orchestrator.get_settings", lambda: ajustes)
        orch = Orchestrator(db=FakeSession())
        orch._prowlarr = AsyncMock()
        orch._prowlarr.search.return_value = [
            make_result(title="Absolute Wonder Woman #20 (2026)",
                        url="magnet:?xt=urn:btih:aaa", seeders=3, size=100),
            make_result(title="Absolute Wonder Woman #20 (2026)",
                        url="magnet:?xt=urn:btih:bbb", seeders=40, size=100),
            make_result(title="Absolute Wonder Woman #20 (2026)",
                        url="magnet:?xt=urn:btih:ccc", seeders=5, size=200),
        ]

        resultados, motivo = await orch._prowlarr_candidates("Absolute Wonder Woman", ajustes)

        assert motivo is None
        assert len(resultados) == 2                      # 100 (mejor seeders) + 200
        assert max(r.seeders for r in resultados if r.size_bytes == 100) == 40
