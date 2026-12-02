"""Ejecutor acotado de systemctl para los bloques de migración OPS4."""

from __future__ import annotations

import subprocess

PATH_FIJO = "/usr/sbin:/usr/bin:/sbin:/bin"
TIEMPO_SYSTEMCTL_S = 30
TIEMPO_DAEMON_RELOAD_S = 90


def ejecutar_systemctl(
    argumentos: list[str], *, tiempo: int = TIEMPO_SYSTEMCTL_S
) -> tuple[int, str]:
    """Ejecuta systemctl con PATH fijo, sin shell y con plazo acotado."""
    try:
        proceso = subprocess.run(
            ["systemctl", *argumentos],
            env={"PATH": PATH_FIJO, "LC_ALL": "C", "LANG": "C", "SYSTEMD_COLORS": "0"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=tiempo,
            check=False,
            close_fds=True,
            text=True,
            encoding="utf-8",
            errors="strict",
        )
    except (OSError, subprocess.SubprocessError, UnicodeError, ValueError):
        return -1, ""
    return proceso.returncode, proceso.stdout or ""
