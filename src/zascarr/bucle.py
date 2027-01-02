"""Bucle de eventos de ZascArr: el de uvloop, con un límite para las conexiones paradas (#1703).

Se activa con `--loop zascarr.bucle:crear` en el `CMD` del `Dockerfile`.
"""
from __future__ import annotations

import os
import socket

import structlog
import uvloop

logger = structlog.get_logger(__name__)

#: Lo que aguanta una conexión con datos por entregar sin que el otro lado reciba nada. Un minuto
#: más que `SIN_AVANCE` (`web/descarga_serie.py`), para que la app libere el hueco y lo anote antes.
LIMITE_MS = 360_000


def _limitar(escucha: int) -> None:
    """Pone el límite en un socket de escucha; las conexiones que acepte lo heredan."""
    try:
        with socket.socket(fileno=os.dup(escucha)) as s:
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_USER_TIMEOUT, LIMITE_MS)
            ms = s.getsockopt(socket.IPPROTO_TCP, socket.TCP_USER_TIMEOUT)
    except OSError as exc:
        logger.warning("red.limite_conexion_parada_no_disponible", error=type(exc).__name__)
        return
    logger.info("red.limite_conexion_parada", segundos=ms // 1000)


class Bucle(uvloop.Loop):
    async def create_server(self, *args, **kwargs):
        servidor = await super().create_server(*args, **kwargs)
        for escucha in servidor.sockets:
            _limitar(escucha.fileno())
        return servidor


def crear() -> Bucle:
    return Bucle()
