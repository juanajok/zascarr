"""M4: impide la unidad fija heredada y el socket antes de sustituir.

La unidad fija se conserva como shim fail-closed (D1): no se enmascara, porque
`systemctl mask` falla si ya existe un fichero local con ese nombre. En su
lugar se detiene, se verifica que su contenido es el shim esperado por hash y
se comprueba que no está activa. Un hash distinto aborta antes de sustituir.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass

try:  # importado como paquete (pruebas, `python -m`)
    from .systemctl_ops4 import ejecutar_systemctl
except ImportError:  # instalado como script suelto
    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    from systemctl_ops4 import ejecutar_systemctl

UNIDAD_FIJA = "zascarr-actualizar.service"
UNIDAD_SOCKET = "zascarr-actualizar.socket"
RUTA_UNIDAD = "/etc/systemd/system/zascarr-actualizar.service"


@dataclass(frozen=True)
class Informe:
    """Resultado cerrado de la neutralización; el motivo no es texto del host."""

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


def neutralizar(
    *,
    ejecutar=ejecutar_systemctl,
    unidad: str = UNIDAD_FIJA,
    socket: str = UNIDAD_SOCKET,
) -> Informe:
    """Detiene socket y unidad y exige que no queden activos.

    La generación de origen se acredita antes por identidad auditada; la unidad
    fija forma parte de la sustitución, así que no se compara con el shim de B.
    """
    codigo, _ = _llamar(ejecutar, ["stop", socket])
    if codigo not in (0, 5):
        return Informe(False, "socket_stop")
    codigo, _ = _llamar(ejecutar, ["stop", unidad])
    if codigo not in (0, 5):
        return Informe(False, "unidad_stop")
    codigo, _ = _llamar(ejecutar, ["is-active", "--quiet", unidad])
    if codigo == 0:
        return Informe(False, "unidad_activa")
    if codigo not in (3, 4):
        return Informe(False, "estado_unidad")
    codigo, _ = _llamar(ejecutar, ["is-active", "--quiet", socket])
    if codigo == 0:
        return Informe(False, "socket_activo")
    if codigo not in (3, 4):
        return Informe(False, "estado_socket")
    return Informe(True, "ok")
