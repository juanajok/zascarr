"""Utilidades de archivos compartidas por los bloques de migración OPS4."""

from __future__ import annotations

import hashlib
import os
import stat

MAX_FICHERO = 1024 * 1024


def sha256_fichero(ruta: str, *, max_bytes: int = MAX_FICHERO) -> str:
    """SHA-256 de un fichero regular, sin enlaces y con tope de tamaño."""
    if not os.path.isabs(ruta) or ".." in ruta.split(os.sep):
        raise ValueError("ruta inválida")
    fd = os.open(ruta, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > max_bytes:
            raise ValueError("fichero inválido")
        digest = hashlib.sha256()
        total = 0
        while True:
            trozo = os.read(fd, 65536)
            if not trozo:
                break
            total += len(trozo)
            if total > max_bytes:
                raise ValueError("fichero demasiado grande")
            digest.update(trozo)
        return digest.hexdigest()
    finally:
        os.close(fd)
