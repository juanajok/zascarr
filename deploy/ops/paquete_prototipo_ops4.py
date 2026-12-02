"""Lee y verifica un paquete local sin instalar ni ejecutar sus artefactos."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from collections.abc import Mapping
from dataclasses import dataclass

from deploy.ops.identidad_ops4 import ARTEFACTOS

MAX_MANIFEST = 64 * 1024
MAX_ARTIFACT = 1024 * 1024
MAX_PACKAGE = 16 * MAX_ARTIFACT


def generation_identity(verified: tuple[tuple[str, int, bytes], ...]) -> str:
    """Identifica los artefactos acreditados, independientemente del manifiesto."""
    entries = [(key, mode, hashlib.sha256(data).hexdigest())
               for key, mode, data in sorted(verified)]
    canonical = json.dumps(entries, ensure_ascii=True, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(b"ops4-generation-v1\0" + canonical).hexdigest()


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Claves duplicadas en el manifiesto")
    return result


def verify_package(
    manifest: bytes,
    approved_digest: str,
    catalog: Mapping[str, int],
    files: Mapping[str, bytes],
) -> tuple[tuple[str, int, bytes], ...]:
    """Devuelve únicamente los bytes acreditados, en orden de catálogo."""
    if len(manifest) > MAX_MANIFEST or hashlib.sha256(manifest).hexdigest() != approved_digest:
        raise ValueError("Manifiesto no aprobado")
    try:
        data = json.loads(manifest.decode("utf-8"), object_pairs_hook=_unique_object)
    except RecursionError as exc:
        raise ValueError("Manifiesto demasiado anidado") from exc
    if (
        not isinstance(data, dict)
        or set(data) != {"version", "sha", "source", "artifacts"}
        or type(data["version"]) is not int
        or data["version"] != 1
        or not isinstance(data["sha"], str)
        or not re.fullmatch(r"[0-9a-f]{40}", data["sha"])
        or not isinstance(data["source"], str)
        or not re.fullmatch(r"[0-9a-f]{64}", data["source"])
        or not isinstance(data["artifacts"], list)
    ):
        raise ValueError("Esquema de manifiesto inválido")
    if not catalog or set(files) != set(catalog) or len(data["artifacts"]) != len(catalog):
        raise ValueError("Inventario incompleto o inesperado")
    verified: dict[str, tuple[str, int, bytes]] = {}
    total = 0
    for entry in data["artifacts"]:
        if not isinstance(entry, dict) or set(entry) != {"id", "size", "mode", "sha256"}:
            raise ValueError("Entrada de artefacto inválida")
        key = entry["id"]
        if not isinstance(key, str) or key not in catalog or key in verified:
            raise ValueError("Artefacto inesperado o repetido")
        payload = files[key]
        if (
            type(payload) is not bytes
            or type(entry["size"]) is not int
            or len(payload) != entry["size"]
            or len(payload) > MAX_ARTIFACT
            or type(entry["mode"]) is not int
            or entry["mode"] != catalog[key]
        ):
            raise ValueError("Metadatos de artefacto inválidos")
        total += len(payload)
        if total > MAX_PACKAGE or hashlib.sha256(payload).hexdigest() != entry["sha256"]:
            raise ValueError("Tamaño o huella de artefacto inválidos")
        verified[key] = (key, entry["mode"], payload)
    return tuple(verified[key] for key in sorted(catalog))


def _read_entry(
    directory_fd: int, name: str, owner: int, limit: int, *, mode: int | None = None,
) -> bytes:
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode) or info.st_uid != owner
            or info.st_mode & 0o022 or info.st_nlink != 1 or info.st_size > limit
            or (mode is not None and stat.S_IMODE(info.st_mode) != mode)
        ):
            raise ValueError("Archivo de paquete no acreditado")
        payload = stream.read(limit + 1)
        if len(payload) > limit:
            raise ValueError("Archivo de paquete demasiado grande")
        return payload


def open_package_directory(path: str) -> int:
    """Abre una ruta absoluta bajo directorios controlados por root; el llamador cierra."""
    components = path.split("/")[1:]
    if not path.startswith("/") or any(part in {"", ".", ".."} for part in components):
        raise ValueError("Ruta de paquete inválida")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    try:
        _check_directory(fd, 0)
        for part in components:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
            _check_directory(fd, 0)
        return fd
    except BaseException:
        os.close(fd)
        raise


def _check_directory(fd: int, owner: int) -> None:
    info = os.fstat(fd)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != owner or info.st_mode & 0o022:
        raise ValueError("Directorio de paquete no acreditado")


def verify_installed_artifact(
    directory_fd: int, name: str, expected: bytes, mode: int, *, owner: int = 0,
) -> bool:
    """Compara bytes y modo en un destino fijado por un catálogo de confianza.

    Cualquier deriva (contenido, modo o longitud) o un destino ausente es
    `False`; solo una ruta o un directorio no acreditados elevan.
    """
    if name in {"", ".", ".."} or "/" in name or len(expected) > MAX_ARTIFACT:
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
        return _read_entry(directory_fd, name, owner, len(expected), mode=mode) == expected
    except (OSError, ValueError):
        return False


@dataclass(frozen=True)
class DestinoAcreditado:
    """Identificador estable, ruta absoluta y modo fijados por el código."""

    identificador: str
    ruta: str
    modo: int


_IDENTIFICADORES = {
    "/etc/systemd/system/zascarr-actualizar.service": "unidad-actualizar",
    "/etc/systemd/system/zascarr-actualizar.socket": "socket-actualizar",
    "/etc/systemd/system/zascarr-actualizar@.service": "unidad-instancia",
    "/etc/systemd/system/zascarr-actualizar-trabajo@.service": "unidad-trabajo",
    "/usr/local/lib/zascarr/zascarr-actualizar-aux": "auxiliar",
    "/usr/local/lib/zascarr/zascarr-actualizar-entrada": "entrada",
    "/usr/local/lib/zascarr/zascarr-estado-actualizar-ops4": "estado",
    "/usr/local/lib/zascarr/zascarr-reconciliar-reserva-ops4": "reconciliador",
    "/usr/local/lib/zascarr/zascarr-reabrir-admision-ops4": "reabrir",
    "/usr/local/lib/zascarr/protocolo_actualizar_v4_ops4.py": "protocolo",
    "/usr/local/lib/zascarr/verificador_autorizacion_ops4.py": "verificador",
    "/usr/local/lib/zascarr/registro_repeticiones_ops4.py": "repeticiones",
    "/usr/local/lib/zascarr/admision_ops4.py": "admision",
    "/usr/local/lib/zascarr/escritor_estado_actualizar_ops4.py": "escritor-estado",
}

CATALOGO: tuple[DestinoAcreditado, ...] = tuple(
    DestinoAcreditado(
        _IDENTIFICADORES[artefacto.destino], artefacto.destino, artefacto.modo,
    )
    for artefacto in ARTEFACTOS
)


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


def read_package(
    directory_fd: int, approved_digest: str, catalog: Mapping[str, int], *, owner: int = 0,
) -> tuple[tuple[str, int, bytes], ...]:
    """Lee desde un directorio ya anclado por el llamador y verifica lo leído."""
    _check_directory(directory_fd, owner)
    if any(not re.fullmatch(r"[a-z][a-z0-9_-]*", key) for key in catalog):
        raise ValueError("Identificador de catálogo inválido")
    if set(os.listdir(directory_fd)) != {*catalog, "manifest.json"}:
        raise ValueError("Inventario incompleto o inesperado")
    manifest = _read_entry(directory_fd, "manifest.json", owner, MAX_MANIFEST)
    if hashlib.sha256(manifest).hexdigest() != approved_digest:
        raise ValueError("Manifiesto no aprobado")
    files: dict[str, bytes] = {}
    remaining = MAX_PACKAGE
    for key in catalog:
        files[key] = _read_entry(directory_fd, key, owner, min(MAX_ARTIFACT, remaining))
        remaining -= len(files[key])
    return verify_package(manifest, approved_digest, catalog, files)
