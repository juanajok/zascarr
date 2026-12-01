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
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid():
            raise OSError("el cerrojo no es regular o no es del usuario")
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


def revalidar(fd: int, ruta: str) -> None:
    """Eleva si el descriptor ya no es el inodo de `ruta`."""
    info = os.fstat(fd)
    actual = os.stat(ruta, follow_symlinks=False)
    if (
        not stat.S_ISREG(actual.st_mode)
        or (info.st_dev, info.st_ino) != (actual.st_dev, actual.st_ino)
    ):
        raise OSError("el cerrojo cambió de inodo")


def liberar(fd: int) -> None:
    os.close(fd)
