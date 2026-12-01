"""Cerrojo de operaciones OPS4: `flock` exclusivo y no bloqueante."""
from __future__ import annotations

import fcntl
import os
import stat


def tomar(ruta: str) -> int | None:
    """Devuelve el descriptor o `None` si está ocupado; eleva si no se acredita."""
    fd = os.open(
        ruta, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600
    )
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError("el cerrojo no es un fichero regular")
        os.fchmod(fd, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            return None
    except BaseException:
        os.close(fd)
        raise
    return fd


def liberar(fd: int) -> None:
    os.close(fd)
