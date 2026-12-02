"""M6: verificación final de la migración (solo lectura)."""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass

try:  # importado como paquete (pruebas, `python -m`)
    from .ficheros_ops4 import sha256_fichero
    from .systemctl_ops4 import ejecutar_systemctl
except ImportError:  # instalado como script suelto
    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    from ficheros_ops4 import sha256_fichero
    from systemctl_ops4 import ejecutar_systemctl

UNIDAD_FIJA = "zascarr-actualizar.service"
UNIDAD_SOCKET = "zascarr-actualizar.socket"
_TRABAJO = re.compile(r"\d+\s+\S+\s+\S+\s+\S+")
_PIES = frozenset({"", "No jobs running.", "No jobs queued."})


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


def verificar_estado(
    *,
    ejecutar=ejecutar_systemctl,
    unidad_fija: str = UNIDAD_FIJA,
    socket: str = UNIDAD_SOCKET,
    estado_unidad: str = "static",
) -> Informe:
    """Comprueba unidad, socket y trabajos; no lee archivos."""
    codigo, _ = _llamar(ejecutar, ["is-active", "--quiet", unidad_fija])
    if codigo == 0:
        return Informe(False, "unidad_activa")
    if codigo not in (3, 4):
        return Informe(False, "estado_unidad")
    _, salida = _llamar(ejecutar, ["is-enabled", unidad_fija])
    if salida.strip() != estado_unidad:
        return Informe(False, "estado_unidad")
    codigo, salida = _llamar(ejecutar, ["list-jobs", "--no-legend", "--no-pager"])
    if codigo != 0:
        return Informe(False, "trabajos")
    for linea in (linea.strip() for linea in salida.splitlines()):
        if linea in _PIES:
            continue
        if _TRABAJO.fullmatch(linea) is None:
            return Informe(False, "trabajos")
        if "zascarr-actualizar" in linea:
            return Informe(False, "trabajo_ops4")
    codigo, salida = _llamar(
        ejecutar, ["list-units", "--all", "--no-legend", "--no-pager",
                   "zascarr-actualizar*"]
    )
    if codigo != 0:
        return Informe(False, "unidades")
    for linea in salida.splitlines():
        partes = linea.split()
        if (
            len(partes) >= 3
            and partes[0].startswith("zascarr-actualizar")
            and partes[0] != socket
            and partes[2] == "active"
        ):
            return Informe(False, "unidad_ops4_activa")
    return Informe(True, "ok")


def verificar(
    *,
    ejecutar=ejecutar_systemctl,
    unidad_fija: str = UNIDAD_FIJA,
    socket: str = UNIDAD_SOCKET,
    estado_unidad: str = "static",
    hashes: dict[str, str] | None = None,
) -> Informe:
    """Comprueba estado y hashes; solo lectura."""
    estado = verificar_estado(
        ejecutar=ejecutar, unidad_fija=unidad_fija, socket=socket,
        estado_unidad=estado_unidad,
    )
    if not estado.ok:
        return estado
    codigo, _ = _llamar(ejecutar, ["is-active", "--quiet", socket])
    if codigo == 0:
        return Informe(False, "socket_activo")
    if codigo not in (3, 4):
        return Informe(False, "estado_socket")
    if not hashes:
        return Informe(False, "sin_hashes")
    for ruta, esperado in hashes.items():
        try:
            calculado = sha256_fichero(ruta)
        except (OSError, ValueError):
            return Informe(False, "hash")
        if calculado != esperado:
            return Informe(False, "hash")
    return Informe(True, "ok")
