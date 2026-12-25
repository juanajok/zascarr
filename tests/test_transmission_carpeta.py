"""BL-CICLO2: Transmission recibe la carpeta con su nombre en la Pi, no en el contenedor."""
from __future__ import annotations

import asyncio
from html import unescape
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
import structlog
from fastapi.testclient import TestClient

from zascarr.config import get_settings
from zascarr.main import app
from zascarr.services import paquetes_publicacion
from zascarr.services.compartidos import carpeta_para_transmission, carpeta_transmission_local
from zascarr.services.importer import Importer
from zascarr.services.orchestrator import DownloadBackend, Orchestrator
from zascarr.services.paquetes import _raices_descargas
from zascarr.services.transmission import TransmissionClient

CONTENEDOR = "/media/downloads/comics"
PI = "/media/Descargas/torrents/completos"
MAGNET = "magnet:?xt=urn:btih:abc"


@pytest.fixture
def ajustes(monkeypatch):
    s = get_settings()
    for campo, valor in {
        "transmission_download_dir": CONTENEDOR, "downloads_path": Path("/media/downloads"),
        "host_downloads_dir": PI, "amule_incoming_dir": "/media/incoming",
        "host_amule_incoming_dir": "", "transmission_enabled": True,
    }.items():
        monkeypatch.setattr(s, campo, valor)
    return s


class TransmissionFalso:
    """Contesta como 4.1.0-beta.2: `free-space` de una carpeta que no existe da -1."""

    def __init__(self, *existen: str, free_space=None):
        self.existen = set(existen)
        self.free_space = free_space
        self.anadidos: list[dict] = []
        self.preguntas: list[str] = []

    async def rpc(self, metodo, argumentos=None, **_):
        return self.contestar(metodo, argumentos or {})

    def contestar(self, metodo, argumentos):
        if metodo == "free-space":
            self.preguntas.append(argumentos["path"])
            if isinstance(self.free_space, Exception):
                raise self.free_space
            if self.free_space is not None:
                return self.free_space
            libre = 1000 if argumentos["path"] in self.existen else -1
            return {"result": "success", "arguments": {"size-bytes": libre}}
        if metodo == "session-get":
            return {"result": "success", "arguments": {"download-dir": PI}}
        self.anadidos.append(argumentos)
        return {"result": "success", "arguments": {"torrent-added": {"hashString": "abc"}}}


async def _enviar(falso: TransmissionFalso) -> dict:
    cliente = TransmissionClient()
    cliente._rpc = falso.rpc
    assert await cliente.add_torrent(MAGNET) == {"hashString": "abc"}
    assert len(falso.anadidos) == 1
    return falso.anadidos[0]


# ── R1: a qué carpeta se envía ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_la_ruta_del_contenedor_se_envia_como_la_ve_la_pi(ajustes):
    """Caso real: *Absolute Wonder Woman* 19 se quedó en la carpeta temporal."""
    envio = await _enviar(TransmissionFalso(PI, f"{PI}/comics"))
    assert envio["download-dir"] == f"{PI}/comics"


@pytest.mark.asyncio
async def test_un_prefijo_parecido_no_se_traduce(ajustes, monkeypatch):
    monkeypatch.setattr(ajustes, "transmission_download_dir", "/media/downloads2/comics")
    envio = await _enviar(TransmissionFalso("/media/downloads2/comics", PI))
    assert envio["download-dir"] == "/media/downloads2/comics"


@pytest.mark.asyncio
async def test_una_ruta_de_la_pi_se_envia_como_esta(ajustes, monkeypatch):
    monkeypatch.setattr(ajustes, "transmission_download_dir", "/srv/torrents")
    envio = await _enviar(TransmissionFalso("/srv/torrents", PI))
    assert envio["download-dir"] == "/srv/torrents"


@pytest.mark.asyncio
async def test_sin_carpeta_del_host_no_se_traduce(ajustes, monkeypatch):
    monkeypatch.setattr(ajustes, "host_downloads_dir", "")
    envio = await _enviar(TransmissionFalso(CONTENEDOR))
    assert envio["download-dir"] == CONTENEDOR


@pytest.mark.asyncio
async def test_si_la_traducida_no_existe_se_usa_la_configurada(ajustes):
    """Transmission en otro contenedor que monta la carpeta con el mismo nombre."""
    falso = TransmissionFalso("/media/downloads", CONTENEDOR)
    envio = await _enviar(falso)
    assert falso.preguntas[0] == f"{PI}/comics"
    assert envio["download-dir"] == CONTENEDOR


@pytest.mark.asyncio
async def test_una_subcarpeta_que_falta_vale_si_existe_la_de_descargas(ajustes):
    envio = await _enviar(TransmissionFalso(PI))
    assert envio["download-dir"] == f"{PI}/comics"


@pytest.mark.asyncio
async def test_si_no_existe_ninguna_se_envia_sin_carpeta(ajustes):
    falso = TransmissionFalso()
    with structlog.testing.capture_logs() as registros:
        envio = await _enviar(falso)
    assert falso.preguntas, "hay que preguntar antes de decidir"
    assert "download-dir" not in envio
    assert any(r["event"] == "transmission.download_dir_invalido" for r in registros)


@pytest.mark.asyncio
async def test_el_registro_no_lleva_rutas(ajustes):
    cliente = TransmissionClient()
    cliente._rpc = AsyncMock(side_effect=[
        {"result": "success", "arguments": {"size-bytes": 1}},
        {"result": "invalid download dir", "arguments": {}},
        {"result": "success", "arguments": {"torrent-added": {"name": "x"}}},
    ])
    with structlog.testing.capture_logs() as registros:
        await cliente.add_torrent(MAGNET)
        await _enviar(TransmissionFalso())
    avisos = [r for r in registros if r["event"] == "transmission.download_dir_invalido"]
    assert len(avisos) == 2
    assert "/media" not in str(registros)


@pytest.mark.asyncio
@pytest.mark.parametrize("respuesta", [
    {"result": "method name not recognized", "arguments": {}},
    {"result": "success", "arguments": {"size-bytes": "mucho"}},
    {"result": "success", "arguments": "x"},
    httpx.ConnectError("caído"),
], ids=["metodo_desconocido", "tamano_raro", "argumentos_raros", "fallo_de_red"])
async def test_sin_respuesta_de_free_space_se_envia_igual(ajustes, respuesta):
    falso = TransmissionFalso(free_space=respuesta)
    envio = await _enviar(falso)
    assert falso.preguntas
    assert envio["download-dir"] == f"{PI}/comics"


@pytest.mark.asyncio
async def test_ciclo_buscar_ahora_y_mejoras_usan_la_misma_carpeta(ajustes):
    """El ciclo y «Buscar ahora» envían con `_send`; las mejoras, con su propia entrada."""
    falso = TransmissionFalso(PI, f"{PI}/comics")
    orquestador = Orchestrator(db=MagicMock())
    orquestador._transmission._rpc = falso.rpc
    candidato = SimpleNamespace(download_url=MAGNET, title="Batman 012")
    assert await orquestador._send(DownloadBackend.TRANSMISSION, candidato) == "abc"
    assert (await orquestador.enviar_candidato_de_mejora(candidato))[0]
    assert [a["download-dir"] for a in falso.anadidos] == [f"{PI}/comics"] * 2


@pytest.mark.parametrize("carpeta", [
    "/media/downloads/completos", "/media/downloads/completos/comics"])
def test_traducir_dos_veces_no_cambia_nada(ajustes, monkeypatch, carpeta):
    """B2 de SecOps: cada guardado en Ajustes añadía otro «completos»."""
    monkeypatch.setattr(ajustes, "host_downloads_dir", "/media/downloads/completos")
    assert carpeta_para_transmission(carpeta, ajustes) == carpeta
    una = carpeta_para_transmission(CONTENEDOR, ajustes)
    assert una == "/media/downloads/completos/comics"
    assert carpeta_para_transmission(una, ajustes) == una


def test_la_carpeta_de_la_pi_puede_contener_la_del_contenedor(ajustes, monkeypatch):
    monkeypatch.setattr(ajustes, "host_downloads_dir", "/media")
    assert carpeta_para_transmission(CONTENEDOR, ajustes) == "/media/comics"
    assert carpeta_transmission_local(ajustes) == CONTENEDOR
    monkeypatch.setattr(ajustes, "transmission_download_dir", "/media/comics")
    assert carpeta_transmission_local(ajustes) == CONTENEDOR


@pytest.mark.asyncio
async def test_un_transmission_lento_no_alarga_el_envio(ajustes, monkeypatch):
    """B1 de SecOps: cada pregunta tenía su plazo, pero la suma no."""
    monkeypatch.setattr("zascarr.services.transmission.PLAZO_PREGUNTAS_S", 0.2, raising=False)
    falso = TransmissionFalso()

    async def lento(metodo, argumentos=None, **_):
        if metodo == "free-space":
            await asyncio.sleep(0.15)
        return falso.contestar(metodo, argumentos or {})

    cliente = TransmissionClient()
    cliente._rpc = lento
    await cliente.add_torrent(MAGNET)
    assert len(falso.preguntas) < 4
    assert falso.anadidos[0]["download-dir"] == f"{PI}/comics"


# ── R2: Ajustes dice la verdad ───────────────────────────────────────────

def test_ajustes_ensena_la_ruta_de_la_pi(ajustes):
    r = TestClient(app).get("/ui/ajustes")
    assert f'value="{PI}/comics"' in r.text
    assert f'value="{CONTENEDOR}"' not in r.text


def test_ver_ajustes_no_cambia_lo_guardado(ajustes):
    TestClient(app).get("/ui/ajustes")
    assert ajustes.transmission_download_dir == CONTENEDOR


def test_la_ayuda_del_campo_dice_que_pasa_si_no_existe(ajustes):
    texto = " ".join(TestClient(app).get("/ui/ajustes").text.split())
    assert "si no existe, Transmission usará la suya" in texto
    assert "el envío falla" not in texto


def _probar(monkeypatch, falso: TransmissionFalso, carpeta: str) -> str:
    import json

    real = httpx.AsyncClient

    def responder(peticion: httpx.Request) -> httpx.Response:
        cuerpo = json.loads(peticion.content)
        return httpx.Response(200, json=falso.contestar(
            cuerpo["method"], cuerpo.get("arguments") or {}))

    monkeypatch.setattr("httpx.AsyncClient", lambda **kw: real(
        **{**kw, "transport": httpx.MockTransport(responder)}))
    r = TestClient(app).post("/ui/ajustes/probar/transmission", data={
        "transmission_url": "http://transmission-test:9091", "transmission_download_dir": carpeta})
    assert r.status_code == 200
    return " ".join(unescape(r.text).split())


NO_EXISTE = ("Conexión correcta, pero Transmission no encuentra la carpeta «/srv/nada». Pon una "
             f"que exista en la Pi, por ejemplo la suya: «{PI}».")
NO_SE_VE = ("Conexión correcta, pero ZascArr no ve la carpeta «/srv/torrents»: lo que se descargue "
            f"ahí no llegará a la biblioteca. Usa una que esté dentro de «{PI}».")


@pytest.mark.parametrize(("existen", "carpeta", "texto"), [
    ((PI, f"{PI}/comics"), f"{PI}/comics", "Conexión correcta."),
    ((PI, f"{PI}/comics"), CONTENEDOR, "Conexión correcta."),
    ((PI,), "/srv/nada", NO_EXISTE),
    ((PI, "/srv/torrents"), "/srv/torrents", NO_SE_VE),
], ids=["existe_y_se_ve", "ruta_del_contenedor", "no_existe", "no_se_ve"])
def test_probar_conexion_dice_que_pasa_con_la_carpeta(
        ajustes, monkeypatch, existen, carpeta, texto):
    html = _probar(monkeypatch, TransmissionFalso(*existen), carpeta)
    assert texto in html
    if texto == "Conexión correcta.":
        assert "pero" not in html


def test_probar_conexion_sin_poder_comprobar_da_el_aviso_de_siempre(ajustes, monkeypatch):
    falso = TransmissionFalso(free_space={"result": "method name not recognized", "arguments": {}})
    html = _probar(monkeypatch, falso, "/srv/torrents")
    assert falso.preguntas
    assert f"no es la que usa Transmission («{PI}»)" in html


def test_sin_carpeta_del_host_no_se_afirma_que_no_se_ve(ajustes, monkeypatch):
    monkeypatch.setattr(ajustes, "host_downloads_dir", "")
    html = _probar(monkeypatch, TransmissionFalso("/srv/torrents"), "/srv/torrents")
    assert "Conexión correcta." in html and "pero" not in html


# ── R3: dentro de ZascArr, la ruta del contenedor ────────────────────────

@pytest.fixture
def con_ruta_de_la_pi(ajustes, monkeypatch, tmp_path):
    descargas, amule = tmp_path / "downloads", tmp_path / "incoming"
    (descargas / "comics").mkdir(parents=True)
    amule.mkdir()
    monkeypatch.setattr(ajustes, "downloads_path", descargas)
    monkeypatch.setattr(ajustes, "amule_incoming_dir", str(amule))
    monkeypatch.setattr(ajustes, "transmission_download_dir", f"{PI}/comics")
    return descargas


def test_publicar_un_paquete_no_se_va_a_la_carpeta_de_amule(
        con_ruta_de_la_pi, ajustes, monkeypatch):
    assert paquetes_publicacion._descargas() == con_ruta_de_la_pi / "comics"
    # Una ruta que ZascArr no sabe traducir: la carpeta de descargas, tampoco la de aMule.
    monkeypatch.setattr(ajustes, "transmission_download_dir", "/srv/torrents")
    assert paquetes_publicacion._descargas() == con_ruta_de_la_pi


def test_el_importador_mira_la_ruta_del_contenedor(con_ruta_de_la_pi):
    assert Importer(MagicMock())._scan_dirs[0] == con_ruta_de_la_pi / "comics"
    assert _raices_descargas()[0] == con_ruta_de_la_pi / "comics"


def test_la_ruta_local_no_pasa_por_la_biblioteca(ajustes, monkeypatch):
    """B3 de SecOps: con las descargas dentro de la biblioteca daba una ruta de la biblioteca."""
    monkeypatch.setattr(ajustes, "host_library_dir", "/media/data")
    monkeypatch.setattr(ajustes, "host_downloads_dir", "/media/data/downloads")
    monkeypatch.setattr(ajustes, "transmission_download_dir", "/media/data/downloads/comics")
    assert carpeta_transmission_local(ajustes) == CONTENEDOR
