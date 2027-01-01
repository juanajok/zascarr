# ruff: noqa: E501
"""BL-INT4: la decisión del piloto de interpretación, con las mismas señales que usa el importador.

Solo envuelve `importer.decidir_por_nombre` (R1): no reimplementa su mapeo de argumentos ni toca
el matcher de producción. Cada consulta va en un `SAVEPOINT` (R15a) para que un error SQL no inutilice la
transacción de solo lectura. Especificación: `docs/design/especificacion-BL-INT4.md`.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import structlog
from sqlalchemy.exc import DBAPIError

from zascarr.core.interpretaciones import (
    FalloDeEvaluacion,
    Interpretacion,
    clasificar_coincidencia,
)
from zascarr.core.matcher import MatchResult
from zascarr.services.importer import decidir_por_nombre
from zascarr.utils.naming import ParsedComicName

log = structlog.get_logger()


class MedicionIncompleta(Exception):  # noqa: N818 - el nombre es el del dominio (R15c)
    """Error irrecuperable: conexión perdida o `ROLLBACK` del `SAVEPOINT` fallido."""


@dataclass(frozen=True)
class ResultadoArchivo:
    decision: MatchResult | FalloDeEvaluacion
    #: Código de R1c; `None` si la lectura es la del parseo (no hay comparación).
    coincidencia: str | None = None


def es_lectura_propia(i: Interpretacion, parsed: ParsedComicName) -> bool:
    return (i.titulo, i.numero) != (parsed.series, parsed.issue_number)


def _parsed_de(i: Interpretacion, parsed: ParsedComicName) -> ParsedComicName:
    """La lectura propia sustituye solo título y número; el resto de señales y el año son los del parseo (D4)."""
    if not es_lectura_propia(i, parsed):
        return parsed
    return dataclasses.replace(parsed, series=i.titulo, issue_number=i.numero or "")


async def decidir_interpretacion(matcher: Any, ruta: Path, i: Interpretacion,
                                 parsed: ParsedComicName) -> MatchResult:
    """`decide()` con los argumentos que el importador sacaría del nombre; el año de la carpeta no cuenta (R1)."""
    tr = SimpleNamespace(path=ruta, strong_candidate=False, comic_info=None)
    return await decidir_por_nombre(matcher, tr, _parsed_de(i, parsed))


async def _aislada(db: Any, coro_fn) -> Any:
    """Ejecuta dentro de un `SAVEPOINT`. Recuperable: devuelve `FalloDeEvaluacion`; irrecuperable: `MedicionIncompleta`."""
    sp = await db.begin_nested()
    try:
        resultado = await coro_fn()
        await sp.commit()
        return resultado
    except Exception as e:  # noqa: BLE001 - se clasifica abajo
        if isinstance(e, DBAPIError) and e.connection_invalidated:
            raise MedicionIncompleta from e
        try:
            await sp.rollback()
        except Exception as e2:  # noqa: BLE001
            raise MedicionIncompleta from e2
        log.warning("interpretar_error_de_evaluacion", tipo=type(e).__name__)
        return FalloDeEvaluacion(type(e).__name__)


async def decidir_archivo(db: Any, matcher: Any, ruta: Path, i: Interpretacion,
                          parsed: ParsedComicName) -> ResultadoArchivo:
    """La decisión del piloto para un archivo y, si su lectura es propia, la comparación diagnóstica (R1b–R1c)."""
    decision = await _aislada(db, lambda: decidir_interpretacion(matcher, ruta, i, parsed))
    if not es_lectura_propia(i, parsed):
        return ResultadoArchivo(decision)
    if isinstance(decision, FalloDeEvaluacion):
        return ResultadoArchivo(decision, "comparacion_no_posible")
    tr = SimpleNamespace(path=ruta, strong_candidate=False, comic_info=None)
    diagnostico = await _aislada(db, lambda: decidir_por_nombre(matcher, tr, parsed))
    if isinstance(diagnostico, FalloDeEvaluacion):
        return ResultadoArchivo(decision, "comparacion_no_posible")
    return ResultadoArchivo(decision, clasificar_coincidencia(
        decision, diagnostico, i.numero or "", parsed.issue_number))
