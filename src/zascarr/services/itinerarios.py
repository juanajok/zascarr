"""BL-ITIN1: itinerarios de lectura con ayuda del proveedor de IA.

Contrato: `docs/design/especificacion-BL-ITIN1.md`.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

CLAVE_PERMISO = "ia_itinerario_permiso"
MAXIMO_INTERES = 120
MAXIMO_PASOS = 12
MAXIMO_SERIES = 300
MAXIMO_SAGAS = 60
MAXIMO_LISTA = 500


@dataclass(frozen=True)
class Obra:
    """Una serie o saga de la biblioteca que puede ser un paso."""
    tipo: str  # "serie" | "saga"
    id: UUID
    titulo: str
    editorial: str | None = None
    anio: int | None = None


@dataclass(frozen=True)
class Paso:
    tipo: str
    id: UUID
    titulo: str
    motivo: str
    faltan: tuple[str, ...] = ()


@dataclass(frozen=True)
class Resultado:
    titulo: str = ""
    pasos: tuple[Paso, ...] = ()
    error: str | None = None


def construir_mensaje(interes: str, obras: list[Obra], *, modelo: str,
                      valores: frozenset[str]) -> tuple[bytes, dict[str, Obra]]:
    raise NotImplementedError


def leer_respuesta(texto: str, refs: dict[str, Obra],
                   valores: frozenset[str]) -> Resultado | None:
    raise NotImplementedError


async def obras(db: AsyncSession) -> list[Obra]:
    raise NotImplementedError


async def lagunas(db: AsyncSession, saga_id: UUID) -> tuple[str, ...]:
    raise NotImplementedError


async def proponer(db: AsyncSession, interes: str, *, settings: Any, libro: Any,
                   vigentes: Any = None, llamar: Any = None) -> Resultado:
    raise NotImplementedError


async def guardar_lista(db: AsyncSession, nombre: str, pasos: list[str]) -> UUID | None:
    raise NotImplementedError
