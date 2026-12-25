"""BL-SINOP4: sinopsis por `comic_vine_id` para series de Comic Vine que no la tienen."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from zascarr.services import comic_vine as modulo_cv
from zascarr.services.comic_vine import ComicVineClient
from zascarr.services.enricher import EnrichmentReport, EnrichmentService
from zascarr.utils.cortesia import CortesiaEnEspera
from zascarr.utils.peticiones import CuerpoDemasiadoGrande, ErrorDePeticion


def _serie(**kw):
    base = dict(id="s1", title="Lobo", description=None, comic_vine_id=77220, start_year=None,
                cover_url=None, total_issues=None, metadata_source="comic_vine",
                metadata_={"alta": 1}, locked_fields=[], enrichment_attempted_at=None)
    return SimpleNamespace(**{**base, **kw})


def _bd(*series):
    resultado = SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: list(series)),
                                all=lambda: [])
    return SimpleNamespace(execute=AsyncMock(return_value=resultado), flush=AsyncMock())


def _volumen(descripcion):
    return SimpleNamespace(cv_id=77220, name="OTRO", start_year=2014, count_of_issues=13,
                           description=descripcion)


@pytest.mark.asyncio
async def test_escribe_solo_la_sinopsis_sin_html_y_anota_el_intento():
    serie, informe = _serie(), EnrichmentReport()
    ficha = _volumen("<p>El <b>último</b> czarniano.</p>")
    cliente = SimpleNamespace(get_volume=AsyncMock(return_value=ficha))
    await EnrichmentService(db=_bd(serie))._rellenar_sinopsis_cv(cliente, 20, informe)
    cliente.get_volume.assert_awaited_once_with(77220)
    assert serie.description == "El último czarniano."
    assert (serie.title, serie.start_year, serie.total_issues, serie.cover_url) == (
        "Lobo", None, None, None)
    assert serie.metadata_source == "comic_vine" and serie.metadata_["alta"] == 1
    entrada = serie.metadata_["relleno"]["comic_vine"]
    assert entrada["campos"] == ["description"] and entrada["ultimo_intento"]
    assert entrada["url_ficha"] == "https://comicvine.gamespot.com/volume/4050-77220/"
    assert informe.series_rellenadas == ["s1"]


@pytest.mark.asyncio
@pytest.mark.parametrize("respuesta", [None, _volumen(None), _volumen("<p> </p>")])
async def test_sin_sinopsis_en_la_fuente_anota_el_intento(respuesta):
    serie, informe = _serie(), EnrichmentReport()
    cliente = SimpleNamespace(get_volume=AsyncMock(return_value=respuesta))
    await EnrichmentService(db=_bd(serie))._rellenar_sinopsis_cv(cliente, 20, informe)
    assert serie.description is None and informe.series_rellenadas == []
    entrada = serie.metadata_["relleno"]["comic_vine"]
    assert entrada["campos"] == [] and entrada["ultimo_intento"]


@pytest.mark.asyncio
@pytest.mark.parametrize("fallo", [
    ErrorDePeticion("x"), httpx.ConnectError("x"), RuntimeError("x"),
    CortesiaEnEspera.__new__(CortesiaEnEspera)])
async def test_un_fallo_corta_el_ciclo_sin_anotar(fallo):
    primera, segunda = _serie(), _serie(id="s2")
    cliente = SimpleNamespace(get_volume=AsyncMock(side_effect=fallo))
    await EnrichmentService(db=_bd(primera, segunda))._rellenar_sinopsis_cv(
        cliente, 20, EnrichmentReport())
    assert cliente.get_volume.await_count == 1
    assert primera.metadata_ == segunda.metadata_ == {"alta": 1}


@pytest.mark.asyncio
async def test_una_ficha_demasiado_grande_no_bloquea_las_demas():
    enorme, normal = _serie(), _serie(id="s2")
    cliente = SimpleNamespace(get_volume=AsyncMock(side_effect=[
        CuerpoDemasiadoGrande.__new__(CuerpoDemasiadoGrande), _volumen("Sinopsis")]))
    await EnrichmentService(db=_bd(enorme, normal))._rellenar_sinopsis_cv(
        cliente, 20, EnrichmentReport())
    assert enorme.metadata_["relleno"]["comic_vine"]["campos"] == []
    assert normal.description == "Sinopsis"


@pytest.mark.asyncio
async def test_sin_cliente_no_toca_la_bd():
    bd = _bd(_serie())
    await EnrichmentService(db=bd)._rellenar_sinopsis_cv(None, 20, EnrichmentReport())
    bd.execute.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(("clave", "llega"), [("", False), ("  ", False), ("k", True)])
async def test_sin_clave_el_ciclo_no_lo_llama(monkeypatch, clave, llega):
    cliente = AsyncMock()
    servicio = EnrichmentService(db=_bd(), cv_client=cliente)
    monkeypatch.setattr("zascarr.services.enricher.get_settings", lambda: SimpleNamespace(
        comicvine_enabled=True, comicvine_api_key=clave, anilist_enabled=False,
        tebeosfera_enabled=False))
    paso = AsyncMock()
    monkeypatch.setattr(servicio, "_rellenar_sinopsis_cv", paso)
    monkeypatch.setattr(servicio, "_cliente_gcd", AsyncMock(return_value=None))
    monkeypatch.setattr(servicio, "_cliente_metron", AsyncMock(return_value=None))
    monkeypatch.setattr(servicio, "_cliente_open_library", AsyncMock(return_value=None))
    await servicio.enrich_pending(limit=20)
    assert paso.await_args.args[0] is (cliente if llega else None)


@pytest.mark.asyncio
@pytest.mark.parametrize(("cuerpo", "lanza"), [
    ({"error": "Invalid API Key", "status_code": 100, "results": []}, True),
    ({"error": "Rate limit exceeded", "status_code": 107, "results": []}, True),
    ({"error": "Object Not Found", "status_code": 101, "results": []}, False),
])
async def test_un_error_de_la_api_no_es_no_existe(monkeypatch, cuerpo, lanza):
    cliente = ComicVineClient()
    cliente._api_key = "clave"
    monkeypatch.setattr(modulo_cv, "pedir_con_cortesia",
                        AsyncMock(return_value=httpx.Response(200, json=cuerpo)))
    async with cliente:
        if lanza:
            with pytest.raises(ErrorDePeticion):
                await cliente.get_volume(1)
        else:
            assert await cliente.get_volume(1) is None


@pytest.mark.asyncio
@pytest.mark.parametrize(("extra", "esperada"), [
    ({"description": "<p>Larga</p>", "deck": "Corta"}, "<p>Larga</p>"),
    ({"description": None, "deck": "Corta"}, "Corta"), ({}, None)])
async def test_la_descripcion_del_volumen_cae_al_resumen_corto(monkeypatch, extra, esperada):
    cliente = ComicVineClient()
    cliente._api_key = "clave"
    monkeypatch.setattr(modulo_cv, "pedir_con_cortesia", AsyncMock(return_value=httpx.Response(
        200, json={"error": "OK", "results": {"id": 1, "name": "Lobo", **extra}})))
    async with cliente:
        assert (await cliente.get_volume(1)).description == esperada
