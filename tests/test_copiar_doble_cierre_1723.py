"""#1723: `copiar_en_raiz` cerraba dos veces los mismos descriptores.

Corre en un hilo: entre los dos cierres, otro hilo puede recibir ese número para un socket, y el
segundo cierre le cortaba lo suyo (en la CI, una conexión a Postgres)."""
from __future__ import annotations

import errno
import hashlib
import os
import socket
from pathlib import Path

import pytest

from zascarr.utils import fs

CONTENIDO = b"paginas" * 1000
SHA = hashlib.sha256(CONTENIDO).hexdigest()


@pytest.fixture
def carpetas(tmp_path):
    raiz = tmp_path / "biblioteca"
    raiz.mkdir()
    origen = tmp_path / "descargas" / "Zorvak 1.cbz"
    origen.parent.mkdir()
    origen.write_bytes(CONTENIDO)
    return origen, raiz


@pytest.fixture
def cierres_de_mas(monkeypatch):
    """Los cierres de un descriptor que ya estaba cerrado, aunque el código tape el error."""
    vistos: list[int] = []
    real = os.close

    def _close(fd):
        try:
            real(fd)
        except OSError as exc:
            if exc.errno == errno.EBADF:
                vistos.append(fd)
            raise

    monkeypatch.setattr(fs.os, "close", _close)
    return vistos


def _abiertos() -> set[str]:
    """A qué apunta cada descriptor abierto de este proceso."""
    enlaces = set()
    for fd in os.listdir("/proc/self/fd"):
        try:
            enlaces.add(f"{fd} {os.readlink(f'/proc/self/fd/{fd}')}")
        except OSError:      # el que usa `listdir` para leer la carpeta
            continue
    return enlaces


def test_no_cierra_lo_que_otro_hilo_abre_durante_la_copia(carpetas, monkeypatch):
    origen, raiz = carpetas
    ajenos: list[socket.socket] = []
    real = os.fchmod

    def _fchmod(fd, modo):        # justo después de copiar: el hueco entre los dos cierres
        ajenos.extend(socket.socketpair())
        real(fd, modo)

    monkeypatch.setattr(fs.os, "fchmod", _fchmod)
    copia = fs.copiar_en_raiz(origen, raiz / ".t.part", raiz, sha256=SHA, size=len(CONTENIDO))
    monkeypatch.undo()
    try:
        assert len(ajenos) == 2
        ajenos[0].sendall(b"sigo viva")
        assert ajenos[1].recv(20) == b"sigo viva"
    finally:
        os.close(copia.fd)
        for s in ajenos:
            try:
                s.close()
            except OSError:
                continue


@pytest.mark.parametrize(("sha", "tamano", "falla"), [
    (SHA, len(CONTENIDO), None),
    (SHA, len(CONTENIDO) + 1, "el tamaño no coincide"),
    ("0" * 64, len(CONTENIDO), "el sha256 no coincide"),
], ids=["copia buena", "tamaño", "sha256"])
def test_cada_descriptor_se_cierra_una_sola_vez_y_no_queda_ninguno(
        carpetas, cierres_de_mas, sha, tamano, falla):
    origen, raiz = carpetas
    antes = _abiertos()
    if falla is None:
        copia = fs.copiar_en_raiz(origen, raiz / ".t.part", raiz, sha256=sha, size=tamano)
        assert Path(copia.path).read_bytes() == CONTENIDO
        os.close(copia.fd)
    else:
        with pytest.raises(OSError, match=falla):
            fs.copiar_en_raiz(origen, raiz / ".t.part", raiz, sha256=sha, size=tamano)
        assert list(raiz.iterdir()) == []
    assert cierres_de_mas == []
    assert _abiertos() == antes


def test_un_origen_que_es_un_symlink_tampoco_deja_ni_repite_cierres(carpetas, cierres_de_mas):
    origen, raiz = carpetas
    enlace = origen.with_name("enlace.cbz")
    enlace.symlink_to(origen)
    antes = _abiertos()
    with pytest.raises(OSError):
        fs.copiar_en_raiz(enlace, raiz / ".t.part", raiz)
    assert cierres_de_mas == [] and list(raiz.iterdir()) == []
    assert _abiertos() == antes
