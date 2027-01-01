# ruff: noqa: E501
"""Contexto de cada petición para que sus logs se puedan correlacionar, y su resultado.

Añade `request_id`, `method` y `path` al contexto de structlog mientras dura la petición y, al acabar,
registra `http.peticion` con estado y duración (qué nivel lleva cada una: `nivel_de_peticion`). El ID se
devuelve en `X-Request-ID`. En los logs, `path` es la plantilla de la ruta, no la URL (`poner_plantilla`).

Middleware ASGI **puro**, como el de cabeceras: no bufferiza el cuerpo (streaming de CBZ e imágenes).
"""
from __future__ import annotations

import re
import time
from uuid import uuid4

import structlog

from zascarr.utils import observabilidad as obs

logger = structlog.get_logger()

_CABECERA = b"x-request-id"
#: Lo que se acepta del cliente: se devuelve en una cabecera y se escribe en los registros.
_VALIDO = re.compile(rb"[A-Za-z0-9._-]{1,64}")


def _request_id(scope) -> str:
    recibido = next((v for k, v in scope.get("headers") or [] if k.lower() == _CABECERA), b"")
    return recibido.decode("ascii") if _VALIDO.fullmatch(recibido) else uuid4().hex[:12]


class ContextoPeticionMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            return await self.app(scope, receive, send)
        request_id = scope[obs.CLAVE_REQUEST_ID] = _request_id(scope)
        metodo = scope["method"]
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id, method=metodo, path=scope["path"])
        ficha = obs.peticion_actual.set(scope)
        inicio = time.perf_counter()
        respuesta: dict[str, int] = {}

        def transcurrido() -> int:
            return int((time.perf_counter() - inicio) * 1000)

        async def enviar(mensaje):
            if mensaje.get("type") == "http.response.start":
                # Hasta las cabeceras: una descarga por una red lenta no es una app lenta.
                respuesta.update(status=mensaje["status"], ms=transcurrido())
                mensaje = {**mensaje, "headers": [*(mensaje.get("headers") or []),
                                                  (_CABECERA, request_id.encode("ascii"))]}
            await send(mensaje)

        try:
            await self.app(scope, receive, enviar)
        except Exception as exc:
            respuesta = {"status": 500, "ms": transcurrido()}
            logger.exception("http.error_no_controlado", duracion_ms=respuesta["ms"])
            obs.marcar_registrada(exc)
            raise
        finally:
            if respuesta:  # sin respuesta: el cliente se fue antes
                estado, ms = respuesta["status"], respuesta["ms"]
                obs.anotar_peticion(estado, ms)
                lenta = {"lenta": True} if ms >= obs.UMBRAL_LENTA_MS else {}
                logger.log(obs.nivel_de_peticion(metodo, estado, ms), "http.peticion",
                           status=estado, duracion_ms=ms, **lenta)
            obs.peticion_actual.reset(ficha)
            structlog.contextvars.clear_contextvars()
