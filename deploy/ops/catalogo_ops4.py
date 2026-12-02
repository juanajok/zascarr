"""Catálogo exacto de destinos OPS4 y verificación de la generación instalada.

Solo lectura: abre destinos fijados por código, compara bytes, modos y nombres
y calcula la identidad de generación. No escribe ni ejecuta systemd.
"""

from __future__ import annotations

import hashlib
import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass

try:  # importado como paquete (pruebas, `python -m`)
    from .identidad_ops4 import ARTEFACTOS, IDENTIFICADORES, generacion_desde_entradas
except ImportError:  # instalado como script suelto
    import sys

    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    from identidad_ops4 import (
        ARTEFACTOS,
        IDENTIFICADORES,
        generacion_desde_entradas,
    )


@dataclass(frozen=True)
class DestinoAcreditado:
    """Identificador estable, ruta absoluta y modo fijados por el código."""

    identificador: str
    ruta: str
    modo: int


CATALOGO: tuple[DestinoAcreditado, ...] = tuple(
    DestinoAcreditado(
        IDENTIFICADORES[artefacto.destino], artefacto.destino, artefacto.modo,
    )
    for artefacto in ARTEFACTOS
)


def generation_identity(verified: tuple[tuple[str, int, bytes], ...]) -> str:
    """Identidad de generación sobre ids, modos y hashes acreditados."""
    return generacion_desde_entradas(
        (clave, modo, hashlib.sha256(datos).hexdigest())
        for clave, modo, datos in verified
    )


def _check_directory(fd: int, owner: int) -> None:
    info = os.fstat(fd)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != owner or info.st_mode & 0o022:
        raise ValueError("Directorio de artefactos no acreditado")


def verify_installed_artifact(
    directory_fd: int, name: str, expected: bytes, mode: int, *, owner: int = 0,
) -> bool:
    """Compara bytes y modo; cualquier deriva o ausencia es `False`."""
    if name in {"", ".", ".."} or "/" in name or len(expected) > 1024 * 1024:
        raise ValueError("Destino de artefacto inválido")
    _check_directory(directory_fd, owner)
    try:
        info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    except OSError:
        return False
    if (
        not stat.S_ISREG(info.st_mode) or info.st_uid != owner
        or stat.S_IMODE(info.st_mode) != mode or info.st_nlink != 1
        or info.st_size != len(expected)
    ):
        return False
    try:
        fd = os.open(
            name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd,
        )
        try:
            if os.fstat(fd).st_nlink != 1:
                return False
            return os.read(fd, len(expected) + 1) == expected
        finally:
            os.close(fd)
    except OSError:
        return False


def verify_installed_catalogue(
    verified: tuple[tuple[str, int, bytes], ...],
    destinations: Mapping[str, tuple[int, str]],
    *,
    catalogo: tuple[DestinoAcreditado, ...] = CATALOGO,
    owner: int = 0,
) -> str | None:
    """Exige el catálogo exacto de código: ids, modos y nombres de destino."""
    por_id = {destino.identificador: destino for destino in catalogo}
    ids = {clave for clave, _, _ in verified}
    if (
        len(por_id) != len(catalogo) or not ids or len(ids) != len(verified)
        or ids != set(por_id) or set(destinations) != ids
    ):
        raise ValueError("Catálogo de destinos incompleto o inesperado")
    vistos: set[tuple[int, int, str]] = set()
    for clave, modo, payload in verified:
        destino = por_id[clave]
        if modo != destino.modo:
            raise ValueError("Modo de artefacto distinto del catálogo")
        directory_fd, nombre = destinations[clave]
        if nombre != os.path.basename(destino.ruta):
            raise ValueError("Nombre de destino distinto del catálogo")
        info = os.fstat(directory_fd)
        ubicacion = (info.st_dev, info.st_ino, nombre)
        if ubicacion in vistos:
            raise ValueError("Destino de artefacto repetido")
        vistos.add(ubicacion)
        if not verify_installed_artifact(
            directory_fd, nombre, payload, modo, owner=owner,
        ):
            return None
    return generation_identity(verified)


def verify_installed_generation(
    verified: tuple[tuple[str, int, bytes], ...],
    destinations: Mapping[str, tuple[int, str]],
    *,
    owner: int = 0,
) -> str | None:
    """Acredita todos los destinos del catálogo; no comprueba systemd."""
    keys = {key for key, _, _ in verified}
    if not keys or len(keys) != len(verified) or keys != set(destinations):
        raise ValueError("Catálogo de destinos incompleto o inesperado")
    seen: set[tuple[int, int, str]] = set()
    for key, mode, payload in verified:
        directory_fd, name = destinations[key]
        directory = os.fstat(directory_fd)
        location = (directory.st_dev, directory.st_ino, name)
        if location in seen:
            raise ValueError("Destino de artefacto repetido")
        seen.add(location)
        if not verify_installed_artifact(directory_fd, name, payload, mode, owner=owner):
            return None
    return generation_identity(verified)


def identidad_instalada(
    destinations: Mapping[str, tuple[int, str]], *, owner: int = 0,
) -> str:
    """Identidad de la generación instalada, leída por catálogo (sin escribir)."""
    verified: list[tuple[str, int, bytes]] = []
    for destino in CATALOGO:
        directory_fd, nombre = destinations[destino.identificador]
        info = os.stat(nombre, dir_fd=directory_fd, follow_symlinks=False)
        if (
            not stat.S_ISREG(info.st_mode) or info.st_uid != owner
            or stat.S_IMODE(info.st_mode) != destino.modo or info.st_nlink != 1
        ):
            raise ValueError("Artefacto instalado no acreditado")
        fd = os.open(
            nombre, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
            dir_fd=directory_fd,
        )
        try:
            datos = os.read(fd, 1024 * 1024 + 1)
            if len(datos) > 1024 * 1024:
                raise ValueError("Artefacto instalado demasiado grande")
        finally:
            os.close(fd)
        verified.append((destino.identificador, destino.modo, datos))
    return generation_identity(tuple(verified))
