"""M4: impide la unidad fija heredada y el socket antes de sustituir.

Solo ejecuta `systemctl` con `argv` fijo, sin shell y con un plazo; no escribe
estado, no toca la admisión y no arranca la migración. Un fallo o una salida
inesperada devuelve `ERROR`: nunca se interpreta como neutralización correcta.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass

PATH_FIJO = "/usr/sbin:/usr/bin:/sbin:/bin"
TIEMPO_SYSTEMCTL_S = 5
UNIDAD_FIJA = "zascarr-actualizar.service"
UNIDAD_SOCKET = "zascarr-actualizar.socket"


@dataclass(frozen=True)
class Informe:
    """Resultado cerrado de la neutralización; el motivo no es texto del host."""

    ok: bool
    motivo: str


def ejecutar_systemctl(argumentos: list[str]) -> tuple[int, str]:
    """Ejecuta systemctl con PATH fijo, sin shell y con plazo acotado."""
    try:
        proceso = subprocess.run(
            ["systemctl", *argumentos],
            env={"PATH": PATH_FIJO, "LC_ALL": "C", "LANG": "C", "SYSTEMD_COLORS": "0"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=TIEMPO_SYSTEMCTL_S,
            check=False,
            close_fds=True,
            text=True,
            encoding="utf-8",
            errors="strict",
        )
    except (OSError, subprocess.SubprocessError, UnicodeError, ValueError):
        return -1, ""
    return proceso.returncode, proceso.stdout or ""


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
    """Detiene y enmascara la unidad fija, para el socket y verifica el estado.

    Los códigos `3` (inactiva) y `4` (no encontrada) se aceptan como inactivos.
    Un `5` al detener (no cargada) no impide continuar con la máscara.
    """
    codigo, _ = _llamar(ejecutar, ["stop", socket])
    if codigo not in (0, 5):
        return Informe(False, "socket_stop")
    codigo, _ = _llamar(ejecutar, ["stop", unidad])
    if codigo not in (0, 5):
        return Informe(False, "unidad_stop")
    codigo, _ = _llamar(ejecutar, ["mask", unidad])
    if codigo != 0:
        return Informe(False, "mask")
    codigo, _ = _llamar(ejecutar, ["daemon-reload"])
    if codigo != 0:
        return Informe(False, "reload")
    codigo, _ = _llamar(ejecutar, ["is-active", "--quiet", unidad])
    if codigo == 0:
        return Informe(False, "unidad_activa")
    if codigo not in (3, 4):
        return Informe(False, "estado_unidad")
    codigo, salida = _llamar(ejecutar, ["is-enabled", unidad])
    if salida.strip() != "masked":
        return Informe(False, "no_enmascarada")
    codigo, _ = _llamar(ejecutar, ["is-active", "--quiet", socket])
    if codigo == 0:
        return Informe(False, "socket_activo")
    if codigo not in (3, 4):
        return Informe(False, "estado_socket")
    return Informe(True, "ok")
