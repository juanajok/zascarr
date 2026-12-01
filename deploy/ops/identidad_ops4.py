"""D2: identidad de los artefactos instalados de OPS4."""

from __future__ import annotations

import os
from dataclasses import dataclass

try:  # importado como paquete (pruebas, `python -m`)
    from .ficheros_ops4 import leer_fichero, sha256_bytes
    from .render_ops4 import renderizar
except ImportError:  # instalado como script suelto
    import sys

    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    from ficheros_ops4 import leer_fichero, sha256_bytes
    from render_ops4 import renderizar

UNIDADES = "/etc/systemd/system"
LIB = "/usr/local/lib/zascarr"


@dataclass(frozen=True)
class Artefacto:
    origen: str
    destino: str
    modo: int


ARTEFACTOS: tuple[Artefacto, ...] = (
    Artefacto("deploy/systemd/zascarr-actualizar.service",
              f"{UNIDADES}/zascarr-actualizar.service", 0o644),
    Artefacto("deploy/systemd/zascarr-actualizar.socket",
              f"{UNIDADES}/zascarr-actualizar.socket", 0o644),
    Artefacto("deploy/systemd/zascarr-actualizar@.service",
              f"{UNIDADES}/zascarr-actualizar@.service", 0o644),
    Artefacto("deploy/systemd/zascarr-actualizar-trabajo@.service",
              f"{UNIDADES}/zascarr-actualizar-trabajo@.service", 0o644),
    Artefacto("deploy/ops/zascarr_actualizar_aux.py",
              f"{LIB}/zascarr-actualizar-aux", 0o755),
    Artefacto("deploy/ops/zascarr_actualizar_entrada.py",
              f"{LIB}/zascarr-actualizar-entrada", 0o755),
    Artefacto("deploy/ops/estado_actualizar_ops4.py",
              f"{LIB}/zascarr-estado-actualizar-ops4", 0o755),
    Artefacto("deploy/ops/reconciliador_reserva_ops4.py",
              f"{LIB}/zascarr-reconciliar-reserva-ops4", 0o755),
    Artefacto("deploy/ops/reabrir_admision_ops4.py",
              f"{LIB}/zascarr-reabrir-admision-ops4", 0o755),
    Artefacto("deploy/ops/protocolo_actualizar_v4_ops4.py",
              f"{LIB}/protocolo_actualizar_v4_ops4.py", 0o644),
    Artefacto("deploy/ops/verificador_autorizacion_ops4.py",
              f"{LIB}/verificador_autorizacion_ops4.py", 0o644),
    Artefacto("deploy/ops/registro_repeticiones_ops4.py",
              f"{LIB}/registro_repeticiones_ops4.py", 0o644),
    Artefacto("deploy/ops/admision_ops4.py", f"{LIB}/admision_ops4.py", 0o644),
    Artefacto("deploy/ops/escritor_estado_actualizar_ops4.py",
              f"{LIB}/escritor_estado_actualizar_ops4.py", 0o644),
)


def calcular(raiz: object, *, render: dict[str, str] | None = None) -> dict[str, str]:
    """SHA-256 de cada artefacto; las unidades se renderizan si hay valores."""
    base = os.fspath(raiz)
    if not os.path.isabs(base) or ".." in base.split(os.sep):
        raise ValueError("raíz inválida")
    resultado: dict[str, str] = {}
    for artefacto in ARTEFACTOS:
        datos = leer_fichero(os.path.join(base, artefacto.origen))
        if render is not None and artefacto.origen.endswith((".service", ".socket")):
            datos = renderizar(datos, render)
        resultado[artefacto.destino] = sha256_bytes(datos)
    return resultado


def comparar(esperado: dict[str, str], calculado: dict[str, str]) -> tuple[str, ...]:
    """Destinos que faltan, sobran o cambian, ordenados."""
    destinos = set(esperado) | set(calculado)
    return tuple(
        sorted(
            destino
            for destino in destinos
            if esperado.get(destino) != calculado.get(destino)
        )
    )
