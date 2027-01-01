"""BL-UX28: la búsqueda por identificador abre el cliente (antes nunca salía a la red)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from zascarr.services import comic_vine as modulo_cv
from zascarr.services import discovery
from zascarr.services.comic_vine import ComicVineClient, CVVolume
from zascarr.services.discovery import FUENTE_FALLO_TRANSITORIO, DiscoveryService
from zascarr.services.gcd import GCDSerie

CASOS = [
    ("cv:12345", "ComicVineClient", "get_volume",
     CVVolume(cv_id=12345, name="Superman", start_year=1987, raw={})),
    ("gcd:77", "GCDClient", "get_series_por_id",
     GCDSerie(gcd_id=77, name="Superman", year_began=1987)),
    ("tb:superman_1987", "TebeosferaClient", "get_collection",
     SimpleNamespace(slug="superman_1987", titulo="Superman", anio=1987, url_ficha=None)),
]


class ClienteEstricto:
    """Como los reales: fuera de `async with` no puede consultar."""

    def __init__(self, metodo: str, respuesta: object):
        self.abierto = False
        self.cierres = 0
        self.llamadas: list[object] = []
        self._respuesta = respuesta
        setattr(self, metodo, self._consultar)

    async def __aenter__(self):
        self.abierto = True
        return self

    async def __aexit__(self, *_):
        self.abierto = False
        self.cierres += 1

    async def _consultar(self, ident):
        if not self.abierto:
            raise RuntimeError("Cliente sin abrir: úsalo con `async with`.")
        self.llamadas.append(ident)
        if isinstance(self._respuesta, Exception):
            raise self._respuesta
        return self._respuesta


def _servicio(monkeypatch, clase: str, cliente: ClienteEstricto) -> DiscoveryService:
    ajustes = SimpleNamespace(comicvine_enabled=True, comicvine_api_key="k", anilist_enabled=False,
                              tebeosfera_enabled=True, gcd_enabled=True)
    monkeypatch.setattr(discovery, "get_settings", lambda: ajustes)
    monkeypatch.setattr(discovery, clase, lambda: cliente)
    sesion = SimpleNamespace(execute=AsyncMock(
        return_value=SimpleNamespace(scalar_one_or_none=lambda: None)))
    return DiscoveryService(sesion)


@pytest.mark.asyncio
@pytest.mark.parametrize(("texto", "clase", "metodo", "ficha"), CASOS)
async def test_cada_fuente_se_consulta_con_el_cliente_abierto_y_se_cierra(
        monkeypatch, texto, clase, metodo, ficha):
    cliente = ClienteEstricto(metodo, ficha)
    r = await _servicio(monkeypatch, clase, cliente).resolver_identificador(texto)
    assert r.camino == "identificador"
    assert r.resultado.title == "Superman" and r.resultado.start_year == 1987
    assert len(cliente.llamadas) == 1 and cliente.cierres == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(("texto", "clase", "metodo", "_ficha"), CASOS)
async def test_si_la_consulta_falla_el_cliente_se_cierra(monkeypatch, texto, clase, metodo, _ficha):
    cliente = ClienteEstricto(metodo, RuntimeError("caída"))
    r = await _servicio(monkeypatch, clase, cliente).resolver_identificador(texto)
    assert r.camino == "error" and r.estado.estado == FUENTE_FALLO_TRANSITORIO
    assert len(cliente.llamadas) == 1 and cliente.cierres == 1


@pytest.mark.asyncio
async def test_gcd_distingue_no_existe_de_no_responde(monkeypatch):
    cliente = ClienteEstricto("get_series_por_id", None)
    r = await _servicio(monkeypatch, "GCDClient", cliente).resolver_identificador("gcd:77")
    assert r.camino == "sin_resultado"
    assert r.motivo == "Ese identificador no existe en la fuente."


@pytest.mark.asyncio
async def test_tebeosfera_sin_ficha_no_afirma_que_no_exista(monkeypatch):
    cliente = ClienteEstricto("get_collection", None)
    r = await _servicio(monkeypatch, "TebeosferaClient", cliente).resolver_identificador("tb:nada")
    assert cliente.llamadas == ["nada"] and r.camino == "sin_resultado"
    assert r.motivo == ("Tebeosfera no ha dado esa ficha: puede que no exista "
                        "o que no haya respondido.")


@pytest.mark.asyncio
async def test_el_volumen_de_comic_vine_pide_lo_que_se_pinta(monkeypatch):
    cliente = ComicVineClient()
    cliente._api_key = "clave"
    llamada = AsyncMock(return_value=httpx.Response(200, json={"error": "OK", "results": {
        "id": 1, "name": "Superman", "description": "<p>Una serie.</p>"}}))
    monkeypatch.setattr(modulo_cv, "pedir_con_cortesia", llamada)
    async with cliente:
        volumen = await cliente.get_volume(1)
    campos = set(llamada.await_args.kwargs["datos"]["field_list"].split(","))
    assert {"description", "deck", "image", "site_detail_url"} <= campos
    assert llamada.await_count == 1 and volumen.raw["description"] == "<p>Una serie.</p>"
