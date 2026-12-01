"""Utilidades de archivos compartidas por los bloques de migración OPS4."""

from __future__ import annotations

import hashlib
import os
import stat

MAX_FICHERO = 1024 * 1024


def leer_fichero(ruta: str, *, max_bytes: int = MAX_FICHERO) -> bytes:
    """Bytes de un fichero regular, sin enlaces y con tope de tamaño."""
    if not os.path.isabs(ruta) or ".." in ruta.split(os.sep):
        raise ValueError("ruta inválida")
    fd = os.open(ruta, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > max_bytes:
            raise ValueError("fichero inválido")
        trozos: list[bytes] = []
        total = 0
        while True:
            trozo = os.read(fd, 65536)
            if not trozo:
                break
            total += len(trozo)
            if total > max_bytes:
                raise ValueError("fichero demasiado grande")
            trozos.append(trozo)
        return b"".join(trozos)
    finally:
        os.close(fd)


def sha256_bytes(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def sha256_fichero(ruta: str, *, max_bytes: int = MAX_FICHERO) -> str:
    """SHA-256 de un fichero regular, sin enlaces y con tope de tamaño."""
    return sha256_bytes(leer_fichero(ruta, max_bytes=max_bytes))
