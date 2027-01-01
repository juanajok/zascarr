"""Vista de la última actualización OPS4 en Estado: pasos, tiempo y textos cerrados (#443).

Especificación: docs/design/especificacion-ops4-progreso.md. La única fuente es el fichero de estado
durable que escribe el equipo (`leer_ultimo_intento`); la app se reinicia a mitad de la
actualización, así que aquí no se guarda nada en memoria. Nunca se pinta `id`, unidad, rutas ni
códigos; los SHA, solo recortados y en el detalle técnico.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import structlog

from zascarr.services.estado_actualizacion import (
    EstadoActualizacion,
    IntentoActualizacion,
    leer_ultimo_intento,
)
from zascarr.services.ops_host import EXITO_RECIENTE_S

logger = structlog.get_logger()

#: Pasos visibles, en el orden de `update.sh` (PR-2). Sin porcentaje: no se conoce la duración.
PASOS: tuple[str, ...] = (
    "Preparando",
    "Copia de seguridad",
    "Descargando la versión",
    "Preparando la versión nueva",
    "Actualizando la base de datos",
    "Reiniciando ZascArr",
    "Listo",
)
_FASE_A_PASO = {
    "aceptada": 0, "reservada": 0, "preparacion": 0, "copia": 1, "git": 2,
    "build": 3, "migracion": 4, "arranque": 5, "fin": 6,
}
SIN_COMPROBAR = "No se puede comprobar el estado de la última actualización."
SIN_INTENTOS = "Todavía no hay ninguna actualización desde la interfaz."
AVISO_BUILD = "Es el paso más largo: en una Pi puede tardar varios minutos."

_FASES_LLANAS = {
    "aceptada": "aceptada, esperando al equipo",
    "reservada": "reservada, preparando la actualización",
    "preparacion": "preparando la actualización",
    "copia": "haciendo una copia de seguridad",
    "git": "actualizando el código",
    "build": "reconstruyendo la imagen",
    "migracion": "migrando la base de datos",
    "arranque": "arrancando el servicio",
    "fin": "terminada",
}


@dataclass(frozen=True)
class Paso:
    texto: str
    estado: str  # "hecho" | "actual" | "pendiente"


@dataclass(frozen=True)
class VistaActualizacion:
    """Lo que Estado enseña de la última actualización; solo textos ya cerrados."""

    activa: bool = False
    fase: str | None = None
    pasos: tuple[Paso, ...] = ()
    empezo: str | None = None
    lleva: str | None = None
    aviso_build: bool = False
    texto: str | None = None
    clase: str = "warn"
    detalle: str | None = None
    terminada_bien: bool = False


def _fecha(epoch: int) -> str:
    return datetime.fromtimestamp(epoch).strftime("%d/%m/%Y")


def _hora(epoch: int) -> str:
    return datetime.fromtimestamp(epoch).strftime("%H:%M")


def _lleva(segundos: int) -> str:
    if segundos < 60:
        return "lleva menos de un minuto"
    return f"lleva {segundos // 60} min"


def texto_actualizacion(intento: IntentoActualizacion,
                        ahora_epoch: int | None = None) -> tuple[str, str]:
    """Traduce un intento a texto cerrado y clase de aviso (vacía: texto normal).

    Nunca pinta id, rutas, SHA ni comandos. Un éxito de hace más de un día deja de ir en verde y de
    decir «la versión más reciente», que ya no se sabe (BL-UX32); un fallo o una duda no caducan."""
    ahora = int(time.time()) if ahora_epoch is None else ahora_epoch
    if (intento.estado is EstadoActualizacion.HECHA
            and intento.codigo == "success:exited:0"):
        cuando = f"el {_fecha(intento.actualizado_epoch)} a las {_hora(intento.actualizado_epoch)}"
        antigua = ahora - intento.actualizado_epoch > EXITO_RECIENTE_S
        if intento.head0 and intento.sha_actual and intento.head0 == intento.sha_actual:
            if antigua:
                return f"Última revisión desde esta página: {cuando}. No había nada nuevo.", ""
            return (f"Ya tenías la versión más reciente. Se ha revisado y reiniciado ZascArr "
                    f"{cuando}."), "ok"
        if antigua:
            return f"Última actualización desde esta página: {cuando}.", ""
        return f"ZascArr se ha actualizado a la versión más reciente {cuando}.", "ok"
    if intento.estado is EstadoActualizacion.HECHA:
        return (
            "No se puede confirmar qué quedó instalado. No vuelvas a intentarlo: "
            "revisa el equipo donde corre ZascArr antes de actuar."
        ), "warn"
    if intento.estado is EstadoActualizacion.FALLIDA:
        if intento.codigo == "exit-code:exited:75":
            return (
                "No se ha actualizado: el equipo estaba ocupado con otra tarea, como una copia de "
                "seguridad. No se ha tocado nada; puedes volver a intentarlo cuando termine."
            ), "warn"
        causa = (
            "se cerró manualmente una reserva sin poder confirmar si hubo efectos"
            if intento.codigo == "reconciliada"
            else "no se pudo confirmar que llegara a ejecutarse"
        )
        return (
            f"La última actualización figura como fallida: {causa}. "
            "Revisa el equipo donde corre ZascArr antes de actuar."
        ), "warn"
    if intento.estado is EstadoActualizacion.INCIERTA:
        if intento.sin_noticias:
            return (
                f"No hay noticias de la última actualización desde el "
                f"{_fecha(intento.actualizado_epoch)} {_hora(intento.actualizado_epoch)}. "
                "No vuelvas a intentarlo: revisa el estado del sistema antes de actuar."
            ), "warn"
        return (
            "No se puede confirmar qué quedó instalado. No vuelvas a intentarlo: "
            "revisa el equipo donde corre ZascArr antes de actuar."
        ), "warn"
    fase = _FASES_LLANAS.get(intento.fase, "en curso")
    return (
        f"Última noticia de la actualización, {_fecha(intento.actualizado_epoch)} "
        f"{_hora(intento.actualizado_epoch)}: {fase}. "
        "No confirma que el trabajo siga vivo; si tarda, revisa el equipo donde corre ZascArr."
    ), "warn"


def _detalle(intento: IntentoActualizacion) -> str | None:
    if intento.estado is not EstadoActualizacion.HECHA:
        return None
    if not (intento.head0 and intento.sha_actual):
        return None
    return f"Versión anterior: {intento.head0[:7]}. Versión instalada: {intento.sha_actual[:7]}."


def vista_actualizacion(ruta: object, ahora_epoch: int | None = None) -> VistaActualizacion:
    """Vista del último intento. Síncrona (lee disco): se llama con `asyncio.to_thread`."""
    if not isinstance(ruta, str) or not ruta:
        return VistaActualizacion(texto=SIN_COMPROBAR)
    ahora = int(time.time()) if ahora_epoch is None else ahora_epoch
    try:
        if not Path(ruta).exists():
            return VistaActualizacion(texto=SIN_INTENTOS)
        intento = leer_ultimo_intento(Path(ruta), ahora_epoch=ahora)
    except Exception as exc:  # noqa: BLE001 — Estado no se cae por esto
        logger.warning("estado.actualizacion_no_leida", error=type(exc).__name__)
        intento = None
    if intento is None:
        return VistaActualizacion(texto=SIN_COMPROBAR)
    if intento.estado in (EstadoActualizacion.ACEPTADA, EstadoActualizacion.EN_CURSO):
        actual = _FASE_A_PASO.get(intento.fase, 0)
        pasos = tuple(
            Paso(texto, "hecho" if i < actual else "actual" if i == actual else "pendiente")
            for i, texto in enumerate(PASOS)
        )
        return VistaActualizacion(
            activa=True, fase=intento.fase, pasos=pasos,
            empezo=_hora(intento.inicio_epoch),
            lleva=_lleva(max(0, ahora - intento.inicio_epoch)),
            aviso_build=intento.fase == "build",
        )
    texto, clase = texto_actualizacion(intento, ahora)
    return VistaActualizacion(
        texto=texto, clase=clase, detalle=_detalle(intento), terminada_bien=clase == "ok",
    )
