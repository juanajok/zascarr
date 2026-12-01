"""Plan de sustitución de la migración OPS4: qué se reemplaza y qué no.

No escribe, no para unidades y no ejecuta systemd. Excluye el shim de la
unidad fija (M4 lo verifica por hash) y produce la identidad que el ejecutor
compara antes y después.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

try:  # importado como paquete (pruebas, `python -m`)
    from .identidad_ops4 import ARTEFACTOS, UNIDADES, calcular
except ImportError:  # instalado como script suelto
    import os
    import sys

    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    from identidad_ops4 import ARTEFACTOS, UNIDADES, calcular

SHIM_DESTINO = f"{UNIDADES}/zascarr-actualizar.service"


@dataclass(frozen=True)
class Sustitucion:
    origen: str
    destino: str
    modo: int
    sha256: str


@dataclass(frozen=True)
class Plan:
    identidad: str
    shim: str
    sustituciones: tuple[Sustitucion, ...]


def _digest(hashes: dict[str, str]) -> str:
    datos = json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(datos).hexdigest()


def planificar(repo: object) -> Plan:
    """Calcula la identidad y el conjunto exacto de sustituciones."""
    hashes = calcular(repo)
    shim = hashes.get(SHIM_DESTINO)
    if shim is None:
        raise ValueError("falta el shim de la unidad fija")
    sustituciones = tuple(
        Sustitucion(a.origen, a.destino, a.modo, hashes[a.destino])
        for a in ARTEFACTOS
        if a.destino != SHIM_DESTINO
    )
    if not sustituciones:
        raise ValueError("plan sin sustituciones")
    return Plan(_digest(hashes), shim, sustituciones)
