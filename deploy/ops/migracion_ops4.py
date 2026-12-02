"""D5: registro durable de la migración OPS4.

Esquema cerrado, escritura atómica y verificada (M5), lectura estricta. Es
independiente de `actualizar-status.json` (B1); solo lo escribe el ejecutor de
migración bajo los cerrojos de operaciones y admisión.
"""
from __future__ import annotations

import json
import os
import re
import stat

try:  # importado como paquete (pruebas, `python -m`)
    from .sustitucion_ops4 import Resultado, sustituir_fichero
except ImportError:  # instalado como script suelto
    import sys

    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    from sustitucion_ops4 import Resultado, sustituir_fichero

NOMBRE = "migracion.json"
MAX_REGISTRO = 4096
ESTADOS = frozenset({
    "preparada", "cerrando", "neutralizando", "sustituyendo",
    "verificando", "migrada", "fallida", "incierta",
})
_CLAVES = frozenset({
    "version", "id", "fase", "epoch", "sha_origen", "identidad", "motivo",
})
_ID = re.compile(r"[0-9a-f]{32}\Z")
_SHA40 = re.compile(r"[0-9a-f]{40}\Z")
_SHA64 = re.compile(r"[0-9a-f]{64}\Z")


def _sin_duplicados(pares: list[tuple[str, object]]) -> dict:
    obj: dict = {}
    for clave, valor in pares:
        if clave in obj:
            raise ValueError("clave duplicada")
        obj[clave] = valor
    return obj


def _validar(datos: object) -> dict:
    if type(datos) is not dict or set(datos) != _CLAVES:
        raise ValueError("esquema del registro inválido")
    if type(datos["version"]) is not int or datos["version"] != 1:
        raise ValueError("versión del registro inválida")
    if not isinstance(datos["id"], str) or _ID.fullmatch(datos["id"]) is None:
        raise ValueError("id del registro inválido")
    if not isinstance(datos["fase"], str) or datos["fase"] not in ESTADOS:
        raise ValueError("fase del registro inválida")
    if type(datos["epoch"]) is not int or not 0 <= datos["epoch"] < 2**63:
        raise ValueError("epoch del registro inválido")
    if not isinstance(datos["sha_origen"], str) or _SHA40.fullmatch(datos["sha_origen"]) is None:
        raise ValueError("sha de origen inválido")
    if not isinstance(datos["identidad"], str) or _SHA64.fullmatch(datos["identidad"]) is None:
        raise ValueError("identidad inválida")
    if (
        not isinstance(datos["motivo"], str)
        or not 1 <= len(datos["motivo"]) <= 64
        or not datos["motivo"].isascii()
    ):
        raise ValueError("motivo del registro inválido")
    return datos


def escribir(
    directorio: object,
    registro: dict,
    *,
    uid: int = 0,
    gid: int = 0,
    fsync=os.fsync,
    replace=os.replace,
) -> Resultado:
    """Publica el registro con la escritura atómica y verificada de M5."""
    _validar(registro)
    datos = json.dumps(
        registro, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return sustituir_fichero(
        directorio, NOMBRE, datos,
        modo=0o600, uid=uid, gid=gid, fsync=fsync, replace=replace,
    )


def leer(
    directorio: object,
    uid: int = 0,
    gid: int = 0,
    modo: int = 0o600,
) -> dict | None:
    """Devuelve el registro validado o `None`; una anomalía eleva."""
    dir_fd = os.open(
        os.fspath(directorio),
        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
    )
    try:
        try:
            fd = os.open(
                NOMBRE,
                os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                dir_fd=dir_fd,
            )
        except FileNotFoundError:
            return None
        try:
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != uid
                or info.st_gid != gid
                or stat.S_IMODE(info.st_mode) != modo
                or info.st_size > MAX_REGISTRO
            ):
                raise ValueError("metadatos del registro inválidos")
            trozos: list[bytes] = []
            total = 0
            while total <= MAX_REGISTRO:
                trozo = os.read(fd, MAX_REGISTRO + 1 - total)
                if not trozo:
                    break
                trozos.append(trozo)
                total += len(trozo)
            if total > MAX_REGISTRO:
                raise ValueError("registro demasiado grande")
            despues = os.fstat(fd)
            if (
                (despues.st_size, despues.st_mtime_ns, despues.st_ctime_ns)
                != (info.st_size, info.st_mtime_ns, info.st_ctime_ns)
            ):
                raise ValueError("el registro cambió durante la lectura")
            texto = b"".join(trozos).decode("utf-8")
            datos = json.loads(
                texto,
                object_pairs_hook=_sin_duplicados,
                parse_constant=lambda _v: (_ for _ in ()).throw(ValueError()),
            )
            return _validar(datos)
        finally:
            os.close(fd)
    finally:
        os.close(dir_fd)
