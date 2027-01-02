"""#1703: la conexión de una descarga que nadie recibe se cierra sola."""
from __future__ import annotations

import os
import socket
import time

import pytest

from tests.test_descarga_dispositivo import _apunta_a, _en_disco, _servidor
from zascarr.config import get_settings
from zascarr.services import auth as auth_mod


@pytest.fixture(autouse=True)
def _auth_none(monkeypatch):
    ajustes = get_settings().model_copy(update={"auth_mode": "none"})
    monkeypatch.setattr(auth_mod, "get_settings", lambda: ajustes)


@pytest.fixture
def limite(monkeypatch):
    def _fijar(ms: int) -> None:
        monkeypatch.setattr("zascarr.bucle.LIMITE_MS", ms)
    return _fijar


def _pedir(puerto: int, file_id) -> socket.socket:
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 65536)
    s.settimeout(10)
    s.connect(("127.0.0.1", puerto))
    s.sendall(f"GET /ui/archivos/{file_id}/descargar HTTP/1.1\r\n"
              "Host: localhost\r\nConnection: close\r\n\r\n".encode())
    return s


def _abierto(ruta: str) -> bool:
    return any(_apunta_a(n, ruta) for n in os.listdir("/proc/self/fd"))


def test_descarga_parada_se_corta_y_cierra_su_archivo(tmp_path, limite):
    limite(1000)
    f = _en_disco(tmp_path)
    total = 64 * 1024 * 1024
    os.truncate(f.file_path, total)
    with _servidor(f, loop="zascarr.bucle:crear") as puerto, _pedir(puerto, f.id) as cliente:
        assert cliente.recv(100).startswith(b"HTTP/1.1 200")
        assert _abierto(f.file_path)
        fin = time.monotonic() + 15       # sin que el cliente haga nada
        while _abierto(f.file_path) and time.monotonic() < fin:
            time.sleep(0.05)
        assert not _abierto(f.file_path)
        with pytest.raises(ConnectionError):
            while cliente.recv(1 << 20):
                pass


def test_descarga_lenta_que_avanza_termina(tmp_path, limite):
    limite(1000)
    f = _en_disco(tmp_path)
    total = 8 * 1024 * 1024
    os.truncate(f.file_path, total)
    recibido, inicio = b"", time.monotonic()
    with _servidor(f, loop="zascarr.bucle:crear") as puerto, _pedir(puerto, f.id) as cliente:
        while trozo := cliente.recv(128 * 1024):
            recibido += trozo
            time.sleep(0.03)
    assert time.monotonic() - inicio > 2  # más que el límite en total, pero avanzando
    assert len(recibido.split(b"\r\n\r\n", 1)[1]) == total


def test_si_el_sistema_rechaza_el_limite_zascarr_arranca_y_avisa(tmp_path, limite, monkeypatch):
    avisos: list[str] = []

    class _Registro:
        def warning(self, evento, **_datos):
            avisos.append(evento)

    monkeypatch.setattr("zascarr.bucle.logger", _Registro())
    limite(-1)                            # Linux lo rechaza
    f = _en_disco(tmp_path)
    with _servidor(f, loop="zascarr.bucle:crear") as puerto, _pedir(puerto, f.id) as cliente:
        assert cliente.recv(100).startswith(b"HTTP/1.1 200")
    assert avisos == ["red.limite_conexion_parada_no_disponible"]


def test_el_limite_es_mayor_que_el_de_la_descarga_de_una_serie():
    """La app libera el hueco y anota el motivo antes de que se cierre la conexión."""
    from zascarr.bucle import LIMITE_MS
    from zascarr.web.descarga_serie import SIN_AVANCE
    assert LIMITE_MS == 360_000 > SIN_AVANCE * 1000
