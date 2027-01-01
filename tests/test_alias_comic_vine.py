"""BL-ALIAS1: alias de Comic Vine, propuestas y paso del enricher."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest

from zascarr.services import comic_vine as modulo_cv
from zascarr.services.comic_vine import ComicVineClient, _parse_cv_volume
from zascarr.services.enricher import EnrichmentReport, EnrichmentService


def test_parsea_los_alias_separados_por_saltos_de_linea():
    volumen = _parse_cv_volume({
        "id": 2133,
        "name": "The X-Men",
        "aliases": "The All-New All-Different X-Men\r\nThe Uncanny X-Men",
    })

    assert volumen.aliases == [
        "The All-New All-Different X-Men", "The Uncanny X-Men"]


@pytest.mark.parametrize("aliases", [None, "", "  ", "\r\n"])
def test_sin_alias_la_lista_queda_vacia(aliases):
    assert _parse_cv_volume({"id": 1, "name": "X", "aliases": aliases}).aliases == []


@pytest.mark.asyncio
async def test_get_volume_pide_los_alias(monkeypatch):
    cliente = ComicVineClient()
    cliente._api_key = "prueba"
    monkeypatch.setattr(modulo_cv, "pedir_con_cortesia", AsyncMock(return_value=httpx.Response(
        200, json={"error": "OK", "results": {
            "id": 2133, "name": "The X-Men", "aliases": "A\r\nB"}})))
    async with cliente:
        volumen = await cliente.get_volume(2133)

    assert volumen.aliases == ["A", "B"]
    datos = modulo_cv.pedir_con_cortesia.await_args.kwargs["datos"]
    assert "aliases" in datos["field_list"]


def _serie_cv(**kw):
    base = dict(id=uuid4(), title="The X-Men", comic_vine_id=2133, metadata_={})
    return SimpleNamespace(**{**base, **kw})


def _bd(*series):
    resultado = SimpleNamespace(
        scalars=lambda: SimpleNamespace(all=lambda: list(series)))
    return SimpleNamespace(execute=AsyncMock(return_value=resultado), flush=AsyncMock())


@pytest.mark.asyncio
async def test_el_enricher_importa_alias_y_anota_el_ttl(monkeypatch):
    serie = _serie_cv()
    volumen = SimpleNamespace(aliases=["The Uncanny X-Men"])
    cliente = SimpleNamespace(get_volume=AsyncMock(return_value=volumen))
    importar = AsyncMock(return_value=[])
    monkeypatch.setattr("zascarr.services.enricher.importar_propuestas", importar)

    await EnrichmentService(db=_bd(serie))._importar_alias_cv(
        cliente, 20, EnrichmentReport())

    cliente.get_volume.assert_awaited_once_with(2133)
    assert importar.await_args.args[1] is serie
    assert importar.await_args.args[2] == ["The Uncanny X-Men"]
    assert serie.metadata_["alias_cv"]["volumen"] == "2133"
    assert serie.metadata_["alias_cv"]["ultimo_intento"]


@pytest.mark.asyncio
async def test_sin_cliente_el_paso_de_alias_no_toca_la_bd():
    bd = _bd(_serie_cv())
    await EnrichmentService(db=bd)._importar_alias_cv(None, 20, EnrichmentReport())
    bd.execute.assert_not_awaited()
