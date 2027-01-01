# ruff: noqa: E501
"""Señales de funcionamiento (BL-OBS1): peticiones, trabajos periódicos y latido.

Un solo proceso y memoria constante: contadores y cubetas fijas, sin servicio externo ni endpoint nuevo.
El resumen sale como un evento más (`zascarr.latido`) y pasa por el saneo #369. Nada sale de la máquina.
Contrato: `docs/design/especificacion-BL-OBS1-registros.md`.
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
from bisect import bisect_left
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

import structlog

logger = structlog.get_logger()

#: Clave del `scope` ASGI con el código de la petición (la lee la página de error).
CLAVE_REQUEST_ID = "zascarr.request_id"
#: A partir de aquí una petición correcta también se escribe.
UMBRAL_LENTA_MS = 2000
INTERVALO_LATIDO_S = 15 * 60
_MUESTREO_BUCLE_S = 5
#: Una tarea que falla en cada vuelta repite la traza como mucho con esta frecuencia.
_TRAZA_CADA_S = 3600
#: Límite superior (ms) de cada cubeta de latencia.
_CUBETAS_MS = (5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10_000, 30_000)
_ZONAS = frozenset({"ui", "api", "opds"})
_ATRIBUTO_REGISTRADA = "_zascarr_registrada"


# ── Ruta de la petición ───────────────────────────────────────

class TextoDelCodigo(str):
    """Texto escrito en el código, no un dato: el saneador lo respeta (y no gasta tiempo en él).

    Solo para la plantilla de la ruta (`/ui/series/{series_id}`) y la versión; envolver aquí un texto de fuera se
    saltaría #369."""

    __slots__ = ()


peticion_actual: ContextVar[dict[str, Any] | None] = ContextVar("zascarr_peticion", default=None)


def plantilla_de_ruta(scope: dict[str, Any]) -> TextoDelCodigo:
    """Ruta declarada que atiende la petición; nunca la URL, que puede llevar nombres de la biblioteca."""
    # En un router incluido con prefijo, `route.path` no lo lleva: la ruta entera está en el contexto de FastAPI.
    # No es API pública; si desapareciera, queda la plantilla sin prefijo (incompleta, pero nunca un dato).
    contexto = scope.get("fastapi")
    efectiva = contexto.get("effective_route_context") if isinstance(contexto, dict) else None
    for origen in (efectiva, scope.get("route")):
        plantilla = getattr(origen, "path", None)
        if isinstance(plantilla, str) and plantilla:
            return TextoDelCodigo(plantilla)
    # Estáticos, 404 o cortada antes de enrutar (contraseña, base caída): solo la zona, de una lista cerrada.
    zona = str(scope.get("path", "")).split("/", 2)[1:2]
    if zona == ["static"]:
        return TextoDelCodigo("/static")
    return TextoDelCodigo(f"/{zona[0]}/(sin ruta)" if zona and zona[0] in _ZONAS else "(sin ruta)")


def poner_plantilla(_logger: Any, _metodo: str, evento: dict[str, Any]) -> dict[str, Any]:
    """Procesador de structlog, ANTES del saneador: cambia la URL del contexto por su plantilla.

    Un `path=` propio del evento (una ruta del disco) no coincide con la URL y sigue hacia el saneador."""
    scope = peticion_actual.get()
    if scope is not None and evento.get("path") == scope.get("path"):
        evento["path"] = plantilla_de_ruta(scope)
    return evento


def marcar_registrada(exc: BaseException) -> None:
    """Uvicorn vuelve a registrar la excepción que se relanza; con la marca no sale dos veces."""
    try:
        setattr(exc, _ATRIBUTO_REGISTRADA, True)
    except AttributeError:  # excepción con __slots__: saldrá dos veces, que es mejor que ninguna
        return


def ya_registrada(exc: BaseException | None) -> bool:
    return bool(getattr(exc, _ATRIBUTO_REGISTRADA, False))


# ── Contadores ────────────────────────────────────────────────

@dataclass
class _Peticiones:
    total: int = 0
    errores_4xx: int = 0
    errores_5xx: int = 0
    max_ms: int = 0
    cubetas: list[int] = field(default_factory=lambda: [0] * (len(_CUBETAS_MS) + 1))

    def percentil(self, p: float) -> int | None:
        """Cota superior de la cubeta donde cae el percentil (sin pasar del máximo visto)."""
        if not self.total:
            return None
        objetivo, acumulado = p * self.total, 0
        for cota, n in zip(_CUBETAS_MS, self.cubetas, strict=False):
            acumulado += n
            if acumulado >= objetivo:
                return min(cota, self.max_ms)
        return self.max_ms


@dataclass
class _Tarea:
    ok: int = 0
    fallos: int = 0
    fallos_seguidos: int = 0
    fin: float | None = None
    inicio: float | None = None
    ultima_traza: float | None = None


_arranque = time.monotonic()
_peticiones = _Peticiones()
_tareas: dict[str, _Tarea] = {}
_perdidos_vistos = 0
_retraso_bucle_ms = 0


def reiniciar() -> None:
    """Pone a cero los contadores (pruebas)."""
    global _peticiones, _perdidos_vistos, _retraso_bucle_ms
    _peticiones = _Peticiones()
    _tareas.clear()
    _perdidos_vistos = _eventos_perdidos()
    _retraso_bucle_ms = 0


def anotar_peticion(status: int, duracion_ms: int) -> None:
    _peticiones.total += 1
    _peticiones.errores_4xx += 400 <= status < 500
    _peticiones.errores_5xx += status >= 500
    _peticiones.max_ms = max(_peticiones.max_ms, duracion_ms)
    _peticiones.cubetas[bisect_left(_CUBETAS_MS, duracion_ms)] += 1


def nivel_de_peticion(metodo: str, status: int, duracion_ms: int) -> int:
    """Todo lo que importa se escribe; la lectura correcta y rápida solo se cuenta."""
    if status == 503:  # respuesta controlada: la base no responde
        return logging.WARNING
    if status >= 500:
        return logging.ERROR
    if status >= 400 or metodo not in {"GET", "HEAD"} or duracion_ms >= UMBRAL_LENTA_MS:
        return logging.INFO
    return logging.DEBUG


# ── Trabajos periódicos ───────────────────────────────────────

@dataclass
class Ciclo:
    fallido: bool = False


@contextmanager
def ciclo(tarea: str, *, al_fallar: str) -> Iterator[Ciclo]:
    """Una vuelta de un trabajo periódico: la identifica, la cuenta y contiene su fallo.

    Todo lo que se registre dentro lleva `tarea` y `ciclo_id`. Una excepción se registra como `al_fallar` y NO sale:
    un fallo puntual no debe parar el bucle. La cancelación sí sale (es `BaseException`).
    """
    estado = _tareas.setdefault(tarea, _Tarea())
    resultado = Ciclo()
    inicio = estado.inicio = time.monotonic()
    with structlog.contextvars.bound_contextvars(tarea=tarea, ciclo_id=uuid4().hex[:12]):
        try:
            yield resultado
        except Exception as exc:  # noqa: BLE001 — se registra y el bucle sigue
            resultado.fallido = True
            estado.fallos += 1
            estado.fallos_seguidos += 1
            ahora = time.monotonic()
            con_traza = (estado.fallos_seguidos == 1 or estado.ultima_traza is None
                         or ahora - estado.ultima_traza >= _TRAZA_CADA_S)
            if con_traza:
                estado.ultima_traza = ahora
            logger.error(al_fallar, error=type(exc).__name__, fallos_seguidos=estado.fallos_seguidos,
                         duracion_ms=int((ahora - inicio) * 1000), **({"exc_info": exc} if con_traza else {}))
        else:
            estado.ok += 1
            if estado.fallos_seguidos:
                logger.info("tarea.recuperada", fallos=estado.fallos_seguidos)
            estado.fallos_seguidos = 0
        finally:
            estado.inicio, estado.fin = None, time.monotonic()


# ── Latido ────────────────────────────────────────────────────

def _eventos_perdidos() -> int:
    from zascarr.utils import registro_archivo
    return registro_archivo.eventos_perdidos()


def _memoria_mb() -> int | None:
    try:
        paginas = int(Path("/proc/self/statm").read_text(encoding="ascii").split()[1])
        return paginas * os.sysconf("SC_PAGE_SIZE") // (1024 * 1024)
    except (OSError, ValueError, IndexError):  # no es Linux
        return None


def _resumen_tareas(ahora: float) -> dict[str, dict[str, Any]]:
    salida = {}
    for nombre, t in sorted(_tareas.items()):
        datos: dict[str, Any] = {"ok": t.ok, "fallos": t.fallos, "fallos_seguidos": t.fallos_seguidos}
        if t.fin is not None:
            datos["hace_s"] = int(ahora - t.fin)
        if t.inicio is not None:  # en marcha: un valor que no deja de crecer es una tarea colgada
            datos["en_curso_s"] = int(ahora - t.inicio)
        salida[nombre] = datos
    return salida


def emitir_latido() -> None:
    """Resume lo ocurrido desde el latido anterior y empieza a contar de nuevo."""
    global _peticiones, _perdidos_vistos, _retraso_bucle_ms
    p, _peticiones = _peticiones, _Peticiones()
    total_perdidos = _eventos_perdidos()
    perdidos, _perdidos_vistos = max(0, total_perdidos - _perdidos_vistos), total_perdidos
    retraso, _retraso_bucle_ms = _retraso_bucle_ms, 0
    ahora = time.monotonic()
    hay_problema = perdidos or any(t.fallos_seguidos for t in _tareas.values())
    logger.log(
        logging.WARNING if hay_problema else logging.INFO, "zascarr.latido",
        activo_s=int(ahora - _arranque), peticiones=p.total, errores_4xx=p.errores_4xx, errores_5xx=p.errores_5xx,
        p50_ms=p.percentil(.50), p95_ms=p.percentil(.95), memoria_mb=_memoria_mb(), retraso_bucle_ms=retraso,
        eventos_perdidos=perdidos, tareas=_resumen_tareas(ahora))


async def bucle_latido() -> None:
    """Late aunque la base esté caída: su ausencia significa que el proceso está parado o bloqueado."""
    global _retraso_bucle_ms
    siguiente = time.monotonic() + INTERVALO_LATIDO_S
    while True:
        antes = time.monotonic()
        await asyncio.sleep(_MUESTREO_BUCLE_S)
        ahora = time.monotonic()
        # Lo que tarda de más en despertar es lo que algo bloqueante retuvo el bucle (CLAUDE.md §4).
        _retraso_bucle_ms = max(_retraso_bucle_ms, int((ahora - antes - _MUESTREO_BUCLE_S) * 1000))
        if ahora >= siguiente:
            siguiente = ahora + INTERVALO_LATIDO_S
            emitir_latido()
