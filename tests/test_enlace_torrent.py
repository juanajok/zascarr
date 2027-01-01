# ruff: noqa: E501
"""BL-ENVIO1: el enlace de Prowlarr lo abre ZascArr, porque Transmission puede no llegar a él."""
from __future__ import annotations

import base64
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
import structlog

from zascarr.services import enlace_torrent as modulo
from zascarr.services.transmission import TransmissionClient

pytestmark = pytest.mark.asyncio

CLAVE = "clave-secreta"
ENLACE = f"http://host.docker.internal:9696/1/download?apikey={CLAVE}&link=abc"
TORRENT = b"d8:announce3:url4:infod6:lengthi1e4:name1:aee"
MAGNET = "magnet:?xt=urn:btih:" + "a" * 40


@pytest.fixture(autouse=True)
def ajustes(monkeypatch):
    cfg = SimpleNamespace(prowlarr_url="http://host.docker.internal:9696/", prowlarr_api_key=CLAVE)
    monkeypatch.setattr(modulo, "get_settings", lambda: cfg)


def red(respuesta):
    pedidas: list[str] = []

    def responder(peticion: httpx.Request) -> httpx.Response:
        pedidas.append(str(peticion.url))
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta

    return httpx.MockTransport(responder), pedidas


def cliente_con(respuesta, rpc=None):
    c = TransmissionClient()
    c._transporte_enlaces, pedidas = red(respuesta)
    c.elegir_carpeta = AsyncMock(return_value=("/descargas", True))
    c._rpc = AsyncMock(return_value=rpc or {
        "result": "success", "arguments": {"torrent-added": {"hashString": "abc", "name": "a"}}})
    return c, pedidas


async def test_un_torrent_de_prowlarr_llega_como_contenido():
    c, pedidas = cliente_con(httpx.Response(200, content=TORRENT))
    assert (await c.add_torrent(ENLACE))["hashString"] == "abc"
    envio = c._rpc.await_args.args[1]
    assert base64.b64decode(envio["metainfo"]) == TORRENT
    assert "filename" not in envio and envio["download-dir"] == "/descargas"
    assert pedidas == [ENLACE]


async def test_prowlarr_redirige_a_un_magnet():
    c, _ = cliente_con(httpx.Response(301, headers={"Location": MAGNET}))
    await c.add_torrent(ENLACE)
    assert c._rpc.await_args.args[1]["filename"] == MAGNET


async def test_prowlarr_redirige_a_otra_web_y_no_se_visita():
    c, pedidas = cliente_con(httpx.Response(302, headers={"Location": "https://otra.example/a.torrent"}))
    await c.add_torrent(ENLACE)
    assert c._rpc.await_args.args[1]["filename"] == "https://otra.example/a.torrent"
    assert pedidas == [ENLACE]


@pytest.mark.parametrize("destino", ["file:///etc/passwd", "", "ftp://otra.example/a"])
async def test_una_redireccion_a_otro_esquema_no_sirve(destino):
    transporte, _ = red(httpx.Response(302, headers={"Location": destino}))
    with pytest.raises(modulo.EnlaceNoSirveError):
        await modulo.abrir_enlace(ENLACE, transporte=transporte)


@pytest.mark.parametrize("url", [
    MAGNET, "https://blog.example/a.torrent", "http://host.docker.internal:9091/x",
    "https://host.docker.internal:9696/x", "http://host.docker.internal:9696@otra.example/x"])
async def test_solo_se_abre_el_origen_de_prowlarr(url):
    c, pedidas = cliente_con(httpx.Response(200, content=TORRENT))
    await c.add_torrent(url)
    assert pedidas == [] and c._rpc.await_args.args[1]["filename"] == url


@pytest.mark.parametrize("contenido", [b"<html>entra</html>", b"", b"d3:fooi1ee"])
async def test_lo_que_no_es_un_torrent_no_se_envia(contenido):
    c, _ = cliente_con(httpx.Response(200, content=contenido))
    with pytest.raises(modulo.EnlaceNoSirveError):
        await c.add_torrent(ENLACE)
    c._rpc.assert_not_awaited()


async def test_un_torrent_enorme_se_corta(monkeypatch):
    monkeypatch.setattr(modulo, "MAX_BYTES", 20)
    c, _ = cliente_con(httpx.Response(200, content=TORRENT))
    with pytest.raises(modulo.EnlaceNoSirveError):
        await c.add_torrent(ENLACE)


async def test_sin_conexion_no_se_culpa_al_enlace():
    c, _ = cliente_con(httpx.ConnectError("x"))
    with pytest.raises(modulo.FuenteSinRespuestaError):
        await c.add_torrent(ENLACE)


@pytest.mark.parametrize("resultado", [
    "Couldn't fetch torrent: No Response (0)", "gotMetadataFromURL: http error 0: No Response",
    "invalid or corrupt torrent file", "unrecognized info"])
async def test_transmission_no_puede_abrir_el_enlace(resultado):
    c, _ = cliente_con(None, rpc={"result": resultado, "arguments": {}})
    with pytest.raises(modulo.EnlaceNoSirveError):
        await c.add_torrent("https://blog.example/a.torrent")


async def test_ni_la_clave_ni_el_enlace_salen_en_el_registro():
    for respuesta in (httpx.Response(410), httpx.ConnectError(ENLACE), httpx.Response(200, content=b"x")):
        c, _ = cliente_con(respuesta)
        with (structlog.testing.capture_logs() as registros,
              pytest.raises(modulo.EnvioFallidoError) as error):
            await c.add_torrent(ENLACE)
        assert registros
        visible = f"{registros}{error.value}"
        assert CLAVE not in visible and "download?" not in visible
