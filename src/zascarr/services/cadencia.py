"""BL-CAD1: cuándo le toca a un deseo y cuándo se vuelve a intentar.

La antigüedad del deseo decide el intervalo: 6 h los dos primeros días, diario
hasta las dos semanas y semanal después. Es la misma regla que aplica el SQL de
`Orchestrator._elegibles` y la que se enseña en Deseados.
"""
from __future__ import annotations

from datetime import datetime, timedelta

DIAS_CADENCIA_INICIAL = 2
DIAS_CADENCIA_DIARIA_HASTA = 14
CADENCIA_DIARIA = timedelta(days=1)
CADENCIA_SEMANAL = timedelta(days=7)


def intervalo_de_cadencia(added_at: datetime | None, ahora: datetime, *,
                          cooldown_horas: int = 6) -> timedelta:
    if added_at is None:
        return timedelta(hours=cooldown_horas)
    edad = ahora - added_at
    if edad < timedelta(days=DIAS_CADENCIA_INICIAL):
        return timedelta(hours=cooldown_horas)
    if edad < timedelta(days=DIAS_CADENCIA_DIARIA_HASTA):
        return CADENCIA_DIARIA
    return CADENCIA_SEMANAL


def proximo_intento(item, ahora: datetime, *, cooldown_horas: int = 6) -> datetime | None:
    """Momento en que el ciclo volverá a mirar un deseo accionable, o None.

    Si hay un backoff de envío manda ése (misma regla que `_elegibles`); si no,
    la última búsqueda más la cadencia de su antigüedad. Un deseo nunca buscado
    está listo ya.
    """
    from zascarr.models import WishlistStatus

    estado = getattr(item, "status", None)
    if estado not in (WishlistStatus.WANTED, WishlistStatus.FAILED):
        return None
    reintento = getattr(item, "next_retry_at", None)
    if reintento is not None:
        return max(ahora, reintento)
    ultima = getattr(item, "last_searched_at", None)
    if ultima is None:
        return ahora
    agregado = getattr(item, "added_at", None)
    return ultima + intervalo_de_cadencia(agregado, ahora, cooldown_horas=cooldown_horas)


def texto_de_proximo(fecha: datetime | None, ahora: datetime) -> str | None:
    """Texto llano para la fila; la fecha exacta se dice una vez, no en cada fila."""
    if fecha is None:
        return None
    if fecha <= ahora:
        return "ahora"
    local = fecha.astimezone()
    if local.date() == ahora.astimezone().date():
        return f"hoy a las {local.strftime('%H:%M')}"
    if local.date() == (ahora.astimezone().date() - timedelta(days=1)):
        return f"ayer a las {local.strftime('%H:%M')}"
    return f"{local.day} de {_MESES[local.month - 1]} a las {local.strftime('%H:%M')}"


_MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
    "septiembre", "octubre", "noviembre", "diciembre",
)
