"""Contrato común de las herramientas (especificación BL-IA10 §2)."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict

Estado = Literal["ok", "invalid_arguments", "not_found", "forbidden", "rate_limited",
                 "unavailable", "timeout", "internal_error"]


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Salida(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ArgumentosNoValidosError(Exception):
    """Un argumento que solo la herramienta puede juzgar (p. ej. un cursor)."""


class NoEncontradoError(Exception):
    pass


@dataclass
class Avisos:
    """Lo que la herramienta anota además de sus datos."""
    truncated: bool = False
    warnings: list[str] = field(default_factory=list)

    def campo_omitido(self) -> None:
        if "campo_omitido" not in self.warnings:
            self.warnings.append("campo_omitido")


class ToolSpec(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    name: str
    #: Lo que ve el programa que consulta (BL-IA11), en castellano.
    title: str
    description: str
    version: int = 1
    input_model: type[Entrada]
    output_model: type[Salida]
    scopes: frozenset[str]
    max_results: int = 20
    timeout_s: float = 5.0
    handler: Callable[[Any, Any, Avisos], Awaitable[dict]]


class ToolContext(BaseModel):
    """Lo construye el servidor, nunca el cliente. `deadline` es de `time.monotonic()`."""
    model_config = ConfigDict(frozen=True)

    principal_id: str
    channel: Literal["mcp", "ui"]
    scopes: frozenset[str]
    request_id: UUID
    deadline: float


class ToolResult(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    request_id: UUID
    status: Estado
    data: dict | None = None
    truncated: bool = False
    warnings: list[str] = []


class Cuota(Protocol):
    def permitir(self, principal_id: str) -> bool: ...
