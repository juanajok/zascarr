"""`/mcp` (especificación BL-IA11). El acceso está en `acceso` y el protocolo, en `protocolo`."""
from __future__ import annotations

import json
import time
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Request
from starlette.responses import Response

from zascarr.database import async_session_factory
from zascarr.mcp import acceso, protocolo
from zascarr.services.mcp_credenciales import Conexion
from zascarr.tools.contrato import ToolContext, ToolResult
from zascarr.tools.ejecutor import ejecutar

MAX_CUERPO = 128 * 1024
MAX_RESPUESTA = 256 * 1024
PLAZO_S = 10.0

router = APIRouter()


@router.api_route("/mcp", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
                  include_in_schema=False)
async def mcp(request: Request) -> Response:
    conexion = getattr(request.state, "mcp", None)
    if not isinstance(conexion, Conexion):      # solo `AuthMiddleware` la pone: falla cerrado
        return acceso.rechazo(404, "No encontrado.")
    if request.method != "POST":
        return acceso.rechazo(405, "Solo se admite POST.", Allow="POST")
    tipo = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if tipo != "application/json":
        return acceso.rechazo(415, "El contenido debe ser application/json.")
    cuerpo = await request.body()
    if len(cuerpo) > MAX_CUERPO:
        return acceso.rechazo(413, "La petición es demasiado grande.")
    with acceso.hueco(conexion.id) as libre:
        if not libre:
            return acceso.rechazo(429, "Ya hay otras consultas en curso.", **{"Retry-After": "1"})
        r = await protocolo.atender(cuerpo, request.headers, conexion.scopes,
                                    lambda nombre, args: _llamar(conexion, nombre, args))
    sin_cache = {"Cache-Control": "no-store"}
    if r.cuerpo is None:
        return Response(status_code=r.status, headers=sin_cache)
    return Response(json.dumps(r.cuerpo, ensure_ascii=False).encode("utf-8"), status_code=r.status,
                    media_type="application/json", headers=sin_cache)


async def _llamar(conexion: Conexion, nombre: str, argumentos: dict[str, Any]) -> ToolResult:
    contexto = ToolContext(principal_id=conexion.id, channel="mcp", scopes=conexion.scopes,
                           request_id=uuid4(), deadline=time.monotonic() + PLAZO_S)
    r = await ejecutar(nombre, argumentos, contexto, sesiones=async_session_factory,
                       cuota=acceso.CuotaPorMinuto())
    if len(r.model_dump_json().encode("utf-8")) > MAX_RESPUESTA:
        return ToolResult(request_id=r.request_id, status="internal_error")
    return r
