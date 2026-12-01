"""M5: sustitución atómica de un archivo, con verificación por hash.

Escribe un temporal en el mismo directorio, sincroniza, renombra, sincroniza el
directorio y verifica bytes y modo. No recarga systemd, no toca la admisión ni
declara éxito sin la verificación.
"""
from __future__ import annotations

import contextlib
import hashlib
import os
import secrets
import stat
from enum import StrEnum


class Resultado(StrEnum):
    """Resultado cerrado de la sustitución."""

    OK = "ok"
    INCIERTO = "incierto"
    INVALIDO = "invalido"


def _leer_todo(fd: int) -> bytes:
    trozos: list[bytes] = []
    while True:
        trozo = os.read(fd, 65536)
        if not trozo:
            break
        trozos.append(trozo)
    return b"".join(trozos)


def _escribir_todo(fd: int, datos: bytes) -> None:
    visto = 0
    while visto < len(datos):
        escrito = os.write(fd, datos[visto:])
        if escrito <= 0:
            raise OSError("escritura incompleta")
        visto += escrito


def _limpiar(dir_fd: int, nombre: str) -> None:
    with contextlib.suppress(OSError):
        os.unlink(nombre, dir_fd=dir_fd)


def sustituir_fichero(
    directorio: object,
    nombre: str,
    contenido: bytes,
    *,
    modo: int = 0o644,
    uid: int = 0,
    gid: int = 0,
    fsync=os.fsync,
    replace=os.replace,
) -> Resultado:
    """Sustituye `nombre` en `directorio` de forma atómica y verificable."""
    if (
        type(nombre) is not str
        or not nombre
        or nombre in {".", ".."}
        or "/" in nombre
        or "\0" in nombre
    ):
        raise ValueError("nombre de archivo inválido")
    if type(contenido) is not bytes:
        raise ValueError("el contenido debe ser bytes")
    dir_fd = os.open(
        os.fspath(directorio),
        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
    )
    try:
        destino = os.stat(nombre, dir_fd=dir_fd, follow_symlinks=False)
    except FileNotFoundError:
        pass
    else:
        if stat.S_ISLNK(destino.st_mode):
            os.close(dir_fd)
            return Resultado.INVALIDO
    temporal = f".{nombre}.{secrets.token_hex(8)}"
    fd = -1
    try:
        try:
            fd = os.open(
                temporal,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                0o600,
                dir_fd=dir_fd,
            )
            _escribir_todo(fd, contenido)
            os.fchmod(fd, modo)
            if (uid, gid) != (os.geteuid(), os.getegid()):
                os.fchown(fd, uid, gid)
            fsync(fd)
        except Exception:
            if fd >= 0:
                with contextlib.suppress(OSError):
                    os.close(fd)
            _limpiar(dir_fd, temporal)
            return Resultado.INVALIDO
        with contextlib.suppress(OSError):
            os.close(fd)
        try:
            replace(temporal, nombre, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
        except Exception:
            _limpiar(dir_fd, temporal)
            return Resultado.INVALIDO
        try:
            fsync(dir_fd)
        except Exception:
            return Resultado.INCIERTO
        try:
            comprobado = os.open(
                nombre,
                os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=dir_fd,
            )
        except OSError:
            return Resultado.INCIERTO
        try:
            info = os.fstat(comprobado)
            datos = _leer_todo(comprobado)
            modo_real = stat.S_IMODE(info.st_mode)
            uid_real, gid_real = info.st_uid, info.st_gid
        except OSError:
            return Resultado.INCIERTO
        finally:
            with contextlib.suppress(OSError):
                os.close(comprobado)
        if (
            modo_real != modo
            or uid_real != uid
            or gid_real != gid
            or hashlib.sha256(datos).digest() != hashlib.sha256(contenido).digest()
        ):
            return Resultado.INCIERTO
        return Resultado.OK
    finally:
        with contextlib.suppress(OSError):
            os.close(dir_fd)
