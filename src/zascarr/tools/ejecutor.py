"""Ejecutor único de las herramientas (especificación BL-IA10 §2)."""
from __future__ import annotations

from zascarr.tools.contrato import ToolSpec

REGISTRO: dict[str, ToolSpec] = {}


async def ejecutar(nombre, argumentos, contexto, *, sesiones, cuota):
    raise NotImplementedError
