"""Inventario 0A del «contenido parcial» (BL-PARC0A): núcleo puro. ESQUELETO (rojo de SDD+TDD)."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import PurePosixPath
from types import ModuleType
from typing import Any

BANDERAS = ("N_sufijo", "en_tramo_candidato", "en_grupo_plano_y_sufijo",
            "en_grupo_letras_consecutivas", "en_grupo_hash_distinto", "vinculado")


@dataclass(frozen=True)
class Registro:
    id: str
    file_path: str
    file_name: str
    sha256: str | None = None
    vinculado: bool = False
    ignorado: bool = False
    ausente: bool = False

    @property
    def carpeta(self) -> str:
        return str(PurePosixPath(self.file_path).parent)


@dataclass(frozen=True)
class Parametros:
    min_tramo: int = 6
    homogeneidad: float = 0.80
    min_colectiva: int = 3
    semilla: int | str | None = None
    muestra: int = 10

    def validar(self) -> None:
        raise NotImplementedError


@dataclass
class Resultado:
    informe: dict[str, Any]
    marco: dict[str, Any] | None
    completo: bool


def huella_parser(modulo: ModuleType | None = None) -> str:
    raise NotImplementedError


def huella_normalizador(modulo: ModuleType | None = None) -> str:
    raise NotImplementedError


def huella_poblacion(registros: Iterable[Registro]) -> str:
    raise NotImplementedError


def sha_version(build_sha: str | None) -> str:
    raise NotImplementedError


def clave_seudonima(texto: str) -> str:
    raise NotImplementedError


def inventariar(registros: Iterable[Registro], parametros: Parametros | None = None, *,
                conocidos: Iterable[str] | None = None, con_marco: bool = False,
                build_sha: str | None = None, parser: Callable[[str], Any] | None = None,
                ahora: datetime | None = None) -> Resultado:
    raise NotImplementedError
