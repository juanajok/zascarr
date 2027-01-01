# ruff: noqa: E501
"""BL-PROW1: un indexador lento, roto o en pausa no deja sin resultados a los demás."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
import structlog

from zascarr.services import prowlarr as modulo
from zascarr.services.orchestrator import MOTIVO_FUENTE_INACCESIBLE, Orchestrator
from zascarr.services.prowlarr import IndexerProwlarr, ProwlarrClient


@pytest.fixture(autouse=True)
def _ajustes(monkeypatch):
    cfg = SimpleNamespace(prowlarr_url="http://prowlarr:9696", prowlarr_api_key="clave")
    monkeypatch.setattr(modulo, "get_settings", lambda: cfg)


def cliente(responder) -> ProwlarrClient:
    return ProwlarrClient(transporte=httpx.MockTransport(responder))


def fila(titulo: str, **campos) -> dict:
    return {"title": titulo, "indexer": "x", "guid": f"magnet:?xt=urn:btih:{titulo}", "seeders": 1,
            "size": 1, "protocol": "torrent", "categories": [{"name": "Books/Comics"}], **campos}


def ids_de(peticion: httpx.Request) -> list[int]:
    return [int(i) for i in peticion.url.params.get_list("indexerIds")]


@pytest.mark.asyncio
async def test_un_grupo_que_falla_no_pierde_los_demas():
    grupos = []

    def responder(peticion):
        grupos.append(ids_de(peticion))
        if 3 in grupos[-1]:
            raise httpx.ReadTimeout("lento")
        return httpx.Response(200, json=[fila(f"T{grupos[-1][0]}", seeders=grupos[-1][0])])

    with structlog.testing.capture_logs() as registros:
        resultados = await cliente(responder).search("Batman", indexer_ids=list(range(1, 11)))
    assert sorted(grupos) == [[1, 2, 3, 4], [5, 6, 7, 8], [9, 10]]
    assert [r.title for r in resultados] == ["T9", "T5"]
    [aviso] = [r for r in registros if r["event"] == "prowlarr.indexadores_sin_respuesta"]
    assert aviso["grupos"] == 1 and aviso["de"] == 3 and aviso["errores"] == ["ReadTimeout"]


@pytest.mark.asyncio
async def test_si_fallan_todos_los_grupos_es_un_fallo():
    def responder(_peticion):
        raise httpx.ReadTimeout("lento")

    with pytest.raises(httpx.ReadTimeout):
        await cliente(responder).search("Batman", indexer_ids=list(range(1, 11)))


@pytest.mark.asyncio
@pytest.mark.parametrize("campos", [
    {"categories": []}, {"categories": None}, {"categories": [{"id": 1}]},
    {"seeders": None}, {"size": None}])
async def test_un_resultado_incompleto_no_tumba_la_busqueda(campos):
    resultados = await cliente(lambda _p: httpx.Response(
        200, json=[fila("Roto", **campos), fila("Sano", seeders=5)])).search("Batman")
    assert [r.title for r in resultados] == ["Sano", "Roto"]


@pytest.mark.asyncio
async def test_lo_que_no_es_torrent_se_descarta():
    sin_decirlo = fila("No lo dice")
    del sin_decirlo["protocol"]
    resultados = await cliente(lambda _p: httpx.Response(
        200, json=[fila("De grupos", protocol="usenet"), sin_decirlo])).search("Batman")
    assert [r.title for r in resultados] == ["No lo dice"]


@pytest.mark.asyncio
async def test_el_registro_dice_el_tipo_sin_la_direccion(monkeypatch):
    ajustes = SimpleNamespace(prowlarr_enabled=True, prowlarr_url="http://p", prowlarr_api_key="c",
                              prowlarr_indexer_ids="")
    orq = Orchestrator(db=MagicMock())
    orq._prowlarr = AsyncMock()
    orq._prowlarr.search.side_effect = httpx.ReadTimeout("http://p/?apikey=c")
    with structlog.testing.capture_logs() as registros:
        assert await orq._prowlarr_candidates("x", ajustes) == ([], MOTIVO_FUENTE_INACCESIBLE)
    [fallo] = registros
    assert fallo["event"] == "orchestrator.prowlarr_search_failed"
    assert fallo["error"] == "ReadTimeout"
    assert "apikey" not in repr(registros) and "exc_info" not in fallo


def _lista(estado):
    def responder(peticion):
        if peticion.url.path == "/api/v1/indexerstatus":
            return estado
        return httpx.Response(200, json=[{"id": n, "name": f"I{n}", "enable": True} for n in (1, 2, 3)])
    return responder


@pytest.mark.asyncio
async def test_los_indexadores_en_pausa_se_marcan():
    ahora = datetime.now(UTC)
    estado = httpx.Response(200, json=[
        {"indexerId": 1, "disabledTill": (ahora + timedelta(hours=3)).isoformat()},
        {"indexerId": 2, "disabledTill": (ahora - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")},
        {"indexerId": 3, "disabledTill": None}])
    indexers = await cliente(_lista(estado)).list_indexers()
    assert {i.id: i.en_pausa for i in indexers} == {1: True, 2: False, 3: False}


@pytest.mark.asyncio
@pytest.mark.parametrize("estado", [
    httpx.Response(404), httpx.Response(200, text="no es json"), httpx.Response(200, json={"a": 1}),
    httpx.Response(200, json=[None, {"indexerId": "x"}, {"indexerId": 1, "disabledTill": "ayer"}])])
async def test_sin_estado_la_lista_sale_igual(estado):
    indexers = await cliente(_lista(estado)).list_indexers()
    assert len(indexers) == 3 and not any(i.en_pausa for i in indexers)


def test_ajustes_ensena_la_pausa():
    from zascarr.web.ajustes import templates

    def pinta(en_pausa: bool) -> str:
        return templates.get_template("_ajustes_prowlarr_indexers.html").render(
            indexers=[IndexerProwlarr(1, "Uno", True, [], en_pausa=en_pausa)], seleccionados=[1], error=None)
    assert "En pausa en Prowlarr" in pinta(True) and "ha fallado varias veces" in pinta(True)
    assert "En pausa" not in pinta(False) and "ha fallado" not in pinta(False)
