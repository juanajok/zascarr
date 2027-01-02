"""BL-FORO1: al foro se le pide la serie; el número se filtra después (sin red ni BD)."""
from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from zascarr.config import get_settings
from zascarr.core.identidad_descarga import ObjetivoDeDeseo
from zascarr.models import Wishlist, WishlistStatus
from zascarr.services.forum_scraper import ForumFloodControl
from zascarr.services.orchestrator import MOTIVO_ELIGE_TU, Orchestrator
from zascarr.services.prowlarr import SearchResult


@pytest.fixture(autouse=True)
def _fuentes_encendidas(monkeypatch):
    settings = get_settings().model_copy(update={
        "prowlarr_enabled": True, "prowlarr_url": "http://prowlarr:9696",
        "prowlarr_api_key": "clave", "transmission_enabled": True, "amule_enabled": True,
        "forum_enabled": True, "forum_url": "http://foro.example/forum",
        "forum_username": "lector", "blog_feed_enabled": False,
    })
    monkeypatch.setattr("zascarr.services.orchestrator.get_settings", lambda: settings)


class _Marca:
    def scalar_one(self):
        return datetime.now(UTC)


class Sesion:
    """Solo la marca del intento toca la BD: el resto de lecturas van sustituidas."""

    def __init__(self):
        self.flush = AsyncMock()
        self.commit = AsyncMock()

    async def execute(self, _statement):
        return _Marca()


def _ed2k(nombre: str) -> SearchResult:
    return SearchResult(title=nombre, indexer="forum:crg",
                        download_url=f"ed2k://|file|{nombre}|1|ABC|/",
                        size_bytes=1, seeders=0, category="comics")


def _torrent(nombre: str) -> SearchResult:
    return SearchResult(title=nombre, indexer="test",
                        download_url="magnet:?xt=urn:btih:abc",
                        size_bytes=1, seeders=9, category="comics")


DEL_FORO = [_ed2k("Absolute Batman 16.cbr"), _ed2k("Absolute Batman 17.cbr"),
            _ed2k("Absolute Batman 18.cbr"), _ed2k("Batman 17.cbr")]


def _deseo(numero: int | None = 17, **kw) -> Wishlist:
    return Wishlist(id=uuid4(), status=WishlistStatus.WANTED, numero=numero, **kw)


def _orquestador(*, numero: int | None = 17, foro=DEL_FORO, prowlarr=(),
                 alias_consulta=(), alias=()) -> Orchestrator:
    """El foro simulado hace como el real: con el número en la consulta no encuentra nada."""
    orq = Orchestrator(db=Sesion())

    async def _objetivo(item):
        pedido = item.numero if item.numero is not None else numero
        return ObjetivoDeDeseo(titulo="Absolute Batman", numero=pedido,
                               alias=frozenset(alias), alias_consulta=tuple(alias_consulta))

    async def _consulta(item):
        if item.search_query:
            return item.search_query
        pedido = item.numero if item.numero is not None else numero
        return "Absolute Batman" if pedido is None else f"Absolute Batman {pedido}"

    async def _foro(query, **_kw):
        return list(foro) if query == "Absolute Batman" else []

    orq._objetivo_de = _objetivo
    orq._build_query = _consulta
    orq._forum_fallback = AsyncMock(side_effect=_foro)
    orq._prowlarr = AsyncMock()
    orq._prowlarr.search.return_value = list(prowlarr)
    return orq


def _al_foro(orq) -> list[str]:
    return [llamada.args[0] for llamada in orq._forum_fallback.await_args_list]


# ── R1 ─────────────────────────────────────────────────────────────────────

async def test_un_numero_se_pide_al_foro_solo_por_la_serie():
    orq = _orquestador()
    await orq._search_and_rank(_deseo())
    assert _al_foro(orq) == ["Absolute Batman"]


async def test_un_deseo_de_saga_tambien():
    orq = _orquestador()
    candidatos = await orq._search_and_rank(_deseo(numero=None, issue_id=uuid4()))
    assert _al_foro(orq) == ["Absolute Batman"]
    assert [c.title for c in candidatos] == ["Absolute Batman 17.cbr"]


async def test_la_busqueda_escrita_a_mano_no_cambia():
    orq = _orquestador()
    await orq._search_and_rank(_deseo(search_query="Absolute Batman 17 crg"))
    assert _al_foro(orq) == ["Absolute Batman 17 crg"]


async def test_sin_numero_de_grapa_no_cambia():
    orq = _orquestador(numero=None)
    orq._build_query = AsyncMock(return_value="Absolute Batman Annual")
    await orq._search_and_rank(_deseo(numero=None))
    assert _al_foro(orq) == ["Absolute Batman Annual"]


async def test_prowlarr_sigue_recibiendo_el_numero():
    orq = _orquestador()
    await orq._search_and_rank(_deseo())
    assert orq._prowlarr.search.await_args.args[0] == "Absolute Batman 17"


async def test_buscar_ahora_usa_la_misma_consulta():
    orq = _orquestador()
    candidatos = await orq.preview_candidates(_deseo())
    assert _al_foro(orq) == ["Absolute Batman"]
    assert [c.title for c in candidatos] == ["Absolute Batman 17.cbr"]


# ── R2 ─────────────────────────────────────────────────────────────────────

async def test_de_la_serie_solo_queda_el_numero_pedido():
    orq = _orquestador()
    candidatos = await orq._search_and_rank(_deseo(numero=16))
    assert [c.title for c in candidatos] == ["Absolute Batman 16.cbr"]


# ── R3 ─────────────────────────────────────────────────────────────────────

async def test_dos_deseos_de_una_serie_buscan_una_vez():
    orq = _orquestador()
    primero = await orq._search_and_rank(_deseo(numero=16))
    segundo = await orq._search_and_rank(_deseo(numero=17))
    assert _al_foro(orq) == ["Absolute Batman"]
    assert [c.title for c in primero + segundo] == [
        "Absolute Batman 16.cbr", "Absolute Batman 17.cbr"]


async def test_un_resultado_vacio_tambien_se_comparte():
    orq = _orquestador(foro=[])
    await orq._search_and_rank(_deseo(numero=16))
    await orq._search_and_rank(_deseo(numero=17))
    assert orq._forum_fallback.await_count == 1


async def test_una_espera_del_foro_no_se_comparte():
    orq = _orquestador()
    orq._forum_fallback = AsyncMock(side_effect=[
        ForumFloodControl("foro.example:80", 30.0), list(DEL_FORO)])
    assert await orq._search_and_rank(_deseo()) is None
    candidatos = await orq._search_and_rank(_deseo())
    assert [c.title for c in candidatos] == ["Absolute Batman 17.cbr"]
    assert orq._forum_fallback.await_count == 2


# ── R4 ─────────────────────────────────────────────────────────────────────

async def test_lo_encontrado_por_serie_se_envia_si_es_seguro():
    orq = _orquestador()
    orq._send = AsyncMock(return_value="ref")
    item = _deseo()

    assert await orq._process_item(item) is True

    assert orq._send.await_args.args[1].title == "Absolute Batman 17.cbr"
    assert item.status is WishlistStatus.DOWNLOADING
    assert item.last_error is None
    assert [c["title"] for c in item.candidates] == ["Absolute Batman 17.cbr"]


async def test_lo_dudoso_sigue_sin_enviarse():
    orq = _orquestador(foro=[_ed2k("Absolute Batman Especial 17.cbz")])
    orq._send = AsyncMock(return_value="ref")
    item = _deseo()

    assert await orq._process_item(item) is False
    orq._send.assert_not_awaited()
    assert item.status is WishlistStatus.WANTED
    assert item.last_error == MOTIVO_ELIGE_TU


async def test_lo_de_prowlarr_se_sigue_enviando():
    torrent = _torrent("Absolute Batman 17.cbz")
    orq = _orquestador(prowlarr=[torrent], foro=())  # BL-FORO4: si lo tiene el foro, va antes
    orq._send = AsyncMock(return_value="ref")
    item = _deseo()
    assert await orq._process_item(item) is True
    assert orq._send.await_args.args[1] is torrent
    assert item.status is WishlistStatus.DOWNLOADING


# ── BL-ALIAS1: los alias activos también se preguntan ───────────────────────

async def test_alias_activo_se_pregunta_a_prowlarr_y_al_foro():
    orq = _orquestador(alias_consulta=("patrulla x",), alias=("patrulla x",))

    await orq._search_and_rank(_deseo())

    assert [c.args[0] for c in orq._prowlarr.search.await_args_list] == [
        "Absolute Batman 17", "patrulla x"]
    assert _al_foro(orq) == ["Absolute Batman", "patrulla x"]


async def test_la_respuesta_de_un_alias_se_comparte_entre_deseos():
    orq = _orquestador(alias_consulta=("patrulla x",), alias=("patrulla x",))

    await orq._search_and_rank(_deseo(numero=16))
    await orq._search_and_rank(_deseo(numero=17))

    assert _al_foro(orq) == ["Absolute Batman", "patrulla x"]
    assert [c.args[0] for c in orq._prowlarr.search.await_args_list].count(
        "patrulla x") == 1


async def test_un_anual_no_expande_alias():
    orq = _orquestador(numero=None, alias_consulta=("patrulla x",),
                       alias=("patrulla x",))
    orq._build_query = AsyncMock(return_value="Absolute Batman Annual")

    await orq._search_and_rank(_deseo(numero=None))

    assert _al_foro(orq) == ["Absolute Batman Annual"]
    assert [c.args[0] for c in orq._prowlarr.search.await_args_list] == [
        "Absolute Batman Annual"]


# ── BL-CAND1: el hallazgo del foro se conserva ───────────────────────────────

async def test_el_hallazgo_del_foro_queda_guardado_en_el_deseo():
    orq = _orquestador(prowlarr=())
    deseo = _deseo(17)

    candidatos = await orq._search_and_rank(deseo)

    assert [c.title for c in candidatos] == ["Absolute Batman 17.cbr"]
    assert [c["title"] for c in deseo.candidates] == ["Absolute Batman 17.cbr"]
