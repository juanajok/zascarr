"""Plan de sustitución de la migración OPS4: qué se reemplaza y qué no.

No escribe, no para unidades y no ejecuta systemd. Excluye el shim de la
unidad fija (M4 lo verifica por hash) y produce la identidad que el ejecutor
compara antes y después.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass

try:  # importado como paquete (pruebas, `python -m`)
    from .ficheros_ops4 import leer_fichero, sha256_bytes
    from .identidad_ops4 import ARTEFACTOS, UNIDADES, calcular, generacion
    from .render_ops4 import renderizar
except ImportError:  # instalado como script suelto
    import os
    import sys

    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    from ficheros_ops4 import leer_fichero, sha256_bytes
    from identidad_ops4 import ARTEFACTOS, UNIDADES, calcular, generacion
    from render_ops4 import renderizar

SHIM_DESTINO = f"{UNIDADES}/zascarr-actualizar.service"


@dataclass(frozen=True)
class Sustitucion:
    origen: str
    destino: str
    modo: int
    sha256: str
    contenido: bytes = b""


@dataclass(frozen=True)
class Plan:
    identidad: str
    shim: str
    sustituciones: tuple[Sustitucion, ...]
    identidad_generacion: str = ""
    contenido_shim: bytes = b""


def _digest(hashes: dict[str, str]) -> str:
    datos = json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(datos).hexdigest()


def planificar(repo: object, *, render: dict[str, str] | None = None) -> Plan:
    """Calcula la identidad y el conjunto exacto de sustituciones renderizadas."""
    hashes = calcular(repo, render=render)
    shim = hashes.get(SHIM_DESTINO)
    if shim is None:
        raise ValueError("falta el shim de la unidad fija")
    artefacto_shim = next(
        artefacto for artefacto in ARTEFACTOS if artefacto.destino == SHIM_DESTINO
    )
    shim_datos = leer_fichero(os.path.join(os.fspath(repo), artefacto_shim.origen))
    if render is not None and artefacto_shim.origen.endswith((".service", ".socket")):
        shim_datos = renderizar(shim_datos, render)
    if sha256_bytes(shim_datos) != shim:
        raise ValueError("el shim cambió durante el plan")
    sustituciones = []
    for artefacto in ARTEFACTOS:
        if artefacto.destino == SHIM_DESTINO:
            continue
        datos = leer_fichero(os.path.join(os.fspath(repo), artefacto.origen))
        if render is not None and artefacto.origen.endswith((".service", ".socket")):
            datos = renderizar(datos, render)
        if sha256_bytes(datos) != hashes[artefacto.destino]:
            raise ValueError("el artefacto cambió durante el plan")
        sustituciones.append(
            Sustitucion(
                artefacto.origen, artefacto.destino, artefacto.modo,
                hashes[artefacto.destino], datos,
            )
        )
    if not sustituciones:
        raise ValueError("plan sin sustituciones")
    return Plan(
        _digest(hashes), shim, tuple(sustituciones), generacion(hashes), shim_datos,
    )
