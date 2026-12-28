"""Resumen cacheado de la última comprobación de salud (UXA-08d, #1219).

El menú (punto de aviso sobre «Estado» o «Más») no puede sondear servicios cada 30 s: lee lo
que la comprobación que ya existe (`GET /api/health`, que llama el HEALTHCHECK de Docker cada
30 s y la pantalla Estado) dejó en la última pasada. Solo se guarda el veredicto global
(`healthy` / `degraded` / `unhealthy`), los códigos de cada comprobación (`ok`, `warning`…;
BL-IA10, D1) y cuándo se obtuvo: ningún detalle, ruta ni mensaje.

Un resumen viejo no se cree: pasado `EDAD_MAXIMA_S` el punto no se enciende (no se inventa un
problema ni se mantiene uno que quizá ya no existe). Vive en el proceso (un solo worker, ADR-0011);
tras un reinicio no hay resumen hasta la primera comprobación.
"""
from __future__ import annotations

import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

#: el HEALTHCHECK corre cada 30 s: cuatro pasadas perdidas ya no es «lo último que sabemos».
EDAD_MAXIMA_S = 120.0

#: lo que `GET /api/health` devuelve en `status`; el resto (p. ej. «unreachable» del navegador) no
#: llega nunca aquí.
ESTADOS_QUE_AVISAN = frozenset({"degraded", "unhealthy"})


@dataclass(frozen=True)
class ResumenSalud:
    estado: str
    momento: float  # `time.monotonic()` de la comprobación
    comprobaciones: Mapping[str, str] = field(default_factory=dict)

    def edad(self, ahora: float | None = None) -> float:
        return (time.monotonic() if ahora is None else ahora) - self.momento


_ultimo: ResumenSalud | None = None


def registro_ausente(ruta: str) -> bool:
    """¿Falta el fichero de estado que escribe el host? (la copia o la restauración nunca corrió)

    Lo usan la comprobación de salud (para no avisar de lo que nunca se configuró) y el Inicio
    (para ofrecer configurarlo): una sola definición de «sin registro»."""
    return not Path(ruta).exists()


def registrar(estado: str, ahora: float | None = None,
              comprobaciones: Mapping[str, str] | None = None) -> None:
    """Guarda el veredicto y los códigos de la comprobación que acaba de terminar."""
    global _ultimo
    _ultimo = ResumenSalud(estado, time.monotonic() if ahora is None else ahora,
                           dict(comprobaciones or {}))


def ultimo_resumen(ahora: float | None = None,
                   max_edad: float = EDAD_MAXIMA_S) -> ResumenSalud | None:
    """La última comprobación si aún es reciente; si no, `None`."""
    if _ultimo is None or not 0 <= _ultimo.edad(ahora) <= max_edad:
        return None
    return _ultimo


def olvidar() -> None:
    """Vacía el resumen (pruebas; un reinicio ya lo hace por sí solo)."""
    global _ultimo
    _ultimo = None


def requiere_atencion(ahora: float | None = None, max_edad: float = EDAD_MAXIMA_S) -> bool:
    """¿La última comprobación, reciente, dijo «Atención» o «Error»? Sin resumen o viejo: no."""
    ultimo = ultimo_resumen(ahora, max_edad)
    return ultimo is not None and ultimo.estado in ESTADOS_QUE_AVISAN
