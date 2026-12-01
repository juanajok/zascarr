"""M6: verificación final de la migración (solo lectura)."""

from __future__ import annotations

import hashlib
import os
import stat
import sys
from dataclasses import dataclass

try:  # importado como paquete (pruebas, `python -m`)
    from .systemctl_ops4 import ejecutar_systemctl
except ImportError:  # instalado como script suelto
    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    from systemctl_ops4 import ejecutar_systemctl

UNIDAD_FIJA = "zascarr-actualizar.service"
UNIDAD_SOCKET = "zascarr-actualizar.socket"
MAX_FICHERO = 1024 * 1024


@dataclass(frozen=True)
class Informe:
    ok: bool
    motivo: str


def _llamar(ejecutar, argumentos: list[str]) -> tuple[int, str]:
    try:
        resultado = ejecutar(argumentos)
    except Exception:  # noqa: BLE001 — un doble roto también es duda
        return -1, ""
    if (
        type(resultado) is not tuple
        or len(resultado) != 2
        or type(resultado[0]) is not int
        or type(resultado[1]) is not str
    ):
        return -1, ""
    return resultado


def _sha256(ruta: str) -> str:
    if not os.path.isabs(ruta) or ".." in ruta.split(os.sep):
        raise ValueError("ruta inválida")
    fd = os.open(ruta, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FICHERO:
            raise ValueError("fichero inválido")
        digest = hashlib.sha256()
        total = 0
        while True:
            trozo = os.read(fd, 65536)
            if not trozo:
                break
            total += len(trozo)
            if total > MAX_FICHERO:
                raise ValueError("fichero demasiado grande")
            digest.update(trozo)
        return digest.hexdigest()
    finally:
        os.close(fd)


def verificar(
    *,
    ejecutar=ejecutar_systemctl,
    unidad_fija: str = UNIDAD_FIJA,
    socket: str = UNIDAD_SOCKET,
    hashes: dict[str, str] | None = None,
) -> Informe:
    """Comprueba unidad, socket, trabajos y hashes; solo lectura."""
    codigo, _ = _llamar(ejecutar, ["is-active", "--quiet", unidad_fija])
    if codigo == 0:
        return Informe(False, "unidad_activa")
    if codigo not in (3, 4):
        return Informe(False, "estado_unidad")
    _, salida = _llamar(ejecutar, ["is-enabled", unidad_fija])
    if salida.strip() != "masked":
        return Informe(False, "no_enmascarada")
    codigo, _ = _llamar(ejecutar, ["is-active", "--quiet", socket])
    if codigo == 0:
        return Informe(False, "socket_activo")
    if codigo not in (3, 4):
        return Informe(False, "estado_socket")
    codigo, salida = _llamar(ejecutar, ["list-jobs", "--no-legend", "--no-pager"])
    if codigo != 0:
        return Informe(False, "trabajos")
    if any("zascarr-actualizar" in linea for linea in salida.splitlines()):
        return Informe(False, "trabajo_ops4")
    for ruta, esperado in (hashes or {}).items():
        try:
            calculado = _sha256(ruta)
        except (OSError, ValueError):
            return Informe(False, "hash")
        if calculado != esperado:
            return Informe(False, "hash")
    return Informe(True, "ok")
