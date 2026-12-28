"""BL-REDESC1: redescubrir la biblioteca con ayuda del proveedor de IA.

Contrato: `docs/design/especificacion-BL-REDESC1.md`.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

MAXIMO_CANDIDATOS = 30
MAXIMO_PROPUESTAS = 4
MAXIMO_RECIENTES = 8


@dataclass(frozen=True)
class Candidato:
    """Una serie que ya tienes, con lo que se sabe de su lectura."""
    series_id: UUID
    titulo: str
    editorial: str | None
    anio: int | None
    tradicion: str | None
    numeros: int
    leidos: int
    leyendo: int
    ultima: datetime | None
    favorita: bool


@dataclass(frozen=True)
class Propuesta:
    series_id: UUID
    titulo: str
    motivo: str


@dataclass(frozen=True)
class Resultado:
    propuestas: tuple[Propuesta, ...] = ()
    error: str | None = None


def situacion(c: Candidato, ahora: datetime) -> str | None:
    raise NotImplementedError


def elegir(candidatos: list[Candidato], ahora: datetime) -> list[Candidato]:
    raise NotImplementedError


def construir_mensaje(elegidos: list[Candidato], recientes: list[str], *, modelo: str,
                      valores: frozenset[str], ahora: datetime) -> tuple[bytes, dict[str, Candidato]]:
    raise NotImplementedError


def leer_respuesta(texto: str, refs: dict[str, Candidato],
                   valores: frozenset[str]) -> list[Propuesta] | None:
    raise NotImplementedError


def permiso_vigente(settings: Any) -> bool:
    raise NotImplementedError


async def activar(db: AsyncSession, *, contrasena: str, marca: str, settings: Any) -> str | None:
    raise NotImplementedError


async def desactivar(db: AsyncSession) -> None:
    raise NotImplementedError


async def candidatos(db: AsyncSession) -> list[Candidato]:
    raise NotImplementedError


async def leidos_ultimamente(db: AsyncSession) -> list[str]:
    raise NotImplementedError


async def proponer(db: AsyncSession, *, settings: Any, libro: Any, vigentes: Any = None,
                   llamar: Any = None, ahora: datetime | None = None) -> Resultado:
    raise NotImplementedError
