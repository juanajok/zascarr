"""Ejecutor único de las herramientas (especificación BL-IA10 §2)."""
from __future__ import annotations

import asyncio
import time
from collections.abc import Callable, Mapping
from contextlib import AbstractAsyncContextManager
from types import MappingProxyType
from typing import Any

import structlog
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.tools import biblioteca, pendientes, sistema
from zascarr.tools.contrato import (
    ArgumentosNoValidosError,
    Avisos,
    Cuota,
    Estado,
    NoEncontradoError,
    ToolContext,
    ToolResult,
    ToolSpec,
)

logger = structlog.get_logger()

REGISTRO: Mapping[str, ToolSpec] = MappingProxyType({
    spec.name: spec
    for spec in (*biblioteca.HERRAMIENTAS, *pendientes.HERRAMIENTAS, *sistema.HERRAMIENTAS)
})

Sesiones = Callable[[], AbstractAsyncContextManager[AsyncSession]]


async def ejecutar(nombre: str, argumentos: dict[str, Any], contexto: ToolContext, *,
                   sesiones: Sesiones, cuota: Cuota) -> ToolResult:
    """Nombre → ámbitos → cuota → entrada → sesión de solo lectura → proyección → evento."""
    inicio = time.monotonic()
    spec = REGISTRO.get(nombre)
    avisos = Avisos()
    estado: Estado = "ok"
    datos: dict | None = None
    error: str | None = None
    if spec is None:
        estado = "not_found"
    elif not spec.scopes <= contexto.scopes:
        estado = "forbidden"
    elif not cuota.permitir(contexto.principal_id):
        estado = "rate_limited"
    else:
        try:
            entrada = spec.input_model.model_validate(argumentos)
        except ValidationError:
            estado = "invalid_arguments"
        else:
            estado, datos, error = await _leer(spec, entrada, contexto, sesiones, avisos)

    evento = {"herramienta": spec.name if spec else "desconocida", "status": estado,
              "ms": int((time.monotonic() - inicio) * 1000),
              "request_id": str(contexto.request_id)}
    if error:
        # Solo el tipo: el texto de una excepción puede llevar rutas o credenciales.
        logger.warning("mcp.herramienta", error=error, **evento)
    else:
        logger.info("mcp.herramienta", **evento)
    return ToolResult(request_id=contexto.request_id, status=estado, data=datos,
                      truncated=avisos.truncated if estado == "ok" else False,
                      warnings=avisos.warnings if estado == "ok" else [])


async def _leer(spec: ToolSpec, entrada: Any, contexto: ToolContext, sesiones: Sesiones,
                avisos: Avisos) -> tuple[Estado, dict | None, str | None]:
    plazo = min(spec.timeout_s, contexto.deadline - time.monotonic())
    if plazo <= 0:
        return "timeout", None, None
    try:
        async with asyncio.timeout(plazo), sesiones() as db:
            try:
                await db.execute(text("SET TRANSACTION READ ONLY"))
                crudo = await spec.handler(db, entrada, avisos)
                datos = spec.output_model.model_validate(crudo).model_dump(mode="json")
            finally:
                await db.rollback()
    except ArgumentosNoValidosError:
        return "invalid_arguments", None, None
    except NoEncontradoError:
        return "not_found", None, None
    except TimeoutError:        # antes que OSError, del que es subclase
        return "timeout", None, None
    except (OperationalError, InterfaceError, OSError) as exc:
        return "unavailable", None, type(exc).__name__
    except Exception as exc:  # noqa: BLE001 — nada de trazas ni ORM hacia fuera
        return "internal_error", None, type(exc).__name__
    return "ok", datos, None
