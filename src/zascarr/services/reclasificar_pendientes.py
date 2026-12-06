"""BL-IA01c: reclasificar los pendientes con el emparejador actual.

Esqueleto para las pruebas en rojo: el contrato está en `docs/design/especificacion-BL-IA01c.md`.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from zascarr.services.importer import decidir_por_nombre, parsear_nombre  # noqa: F401 — los usa la implementación

CLAVES_RECLASIFICADAS: tuple[str, ...] = ()


@dataclass
class Resumen:
    revisados: int = 0
    por_resultado: dict[str, int] = field(default_factory=dict)
    omitidos: dict[str, int] = field(default_factory=dict)
    errores: int = 0
    restaurados: int = 0
    solo_lectura: bool = False


async def reclasificar(fabrica, *, version: str, simular: bool = False, lote: int = 50,
                       _al_empezar_archivo: Callable[[str], Awaitable[None]] | None = None
                       ) -> Resumen:
    raise NotImplementedError


async def deshacer(fabrica, *, lote: int = 50) -> Resumen:
    raise NotImplementedError
