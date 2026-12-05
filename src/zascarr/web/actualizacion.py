"""Ruta de UI para la actualización manual OPS4, deshabilitada por defecto.

El botón solo aparece si `OPS4_ACTUALIZACION_HABILITADA` es verdadero. La ruta
relee la clave dedicada, reautentica con la contraseña actual, emite el testigo
v4 y lo envía por el socket dedicado. No registra la contraseña, el testigo ni
la firma; `INCIERTA` no se presenta como éxito ni invita a reintentar.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from zascarr.config import get_settings
from zascarr.services.clave_autorizacion import leer_clave_autorizacion
from zascarr.services.estado_actualizacion import (
    EstadoActualizacion,
    leer_ultimo_intento,
)
from zascarr.services.solicitud_actualizacion_v4 import (
    ResultadoSolicitudV4,
    solicitar_actualizacion_v4,
)
from zascarr.web.progreso_actualizacion import vista_actualizacion
from zascarr.web.routes import crear_templates

router = APIRouter(tags=["ui"])
templates = crear_templates()

_MENSAJES = {
    ResultadoSolicitudV4.NO_HABILITADA: "La actualización no está habilitada.",
    ResultadoSolicitudV4.CONFIRMACION_REQUERIDA: "Confirma que entiendes la operación.",
    ResultadoSolicitudV4.CONTRASENA_INVALIDA: "La contraseña no tiene un formato válido.",
    ResultadoSolicitudV4.AUTENTICACION_NO_ACTIVADA:
        "Activa la contraseña de la app antes de actualizar.",
    ResultadoSolicitudV4.CONTRASENA_INCORRECTA: "La contraseña actual no es correcta.",
    ResultadoSolicitudV4.OCUPADA: "Hay otra comprobación en curso; espera un momento.",
    ResultadoSolicitudV4.BLOQUEADA: "Demasiados intentos; espera antes de volver a probar.",
    ResultadoSolicitudV4.NO_DISPONIBLE: "El servicio de actualización no está disponible.",
    ResultadoSolicitudV4.ACEPTADA: "Solicitud aceptada. La actualización se está preparando.",
    ResultadoSolicitudV4.RECHAZADA: "La solicitud fue rechazada. No se ha actualizado nada.",
    ResultadoSolicitudV4.INCIERTA: (
        "No se pudo confirmar el resultado. No vuelvas a intentarlo: "
        "revisa el equipo donde corre ZascArr antes de actuar."
    ),
    ResultadoSolicitudV4.RESPUESTA_INVALIDA: (
        "No se pudo confirmar el resultado. La actualización podría haber empezado. "
        "No vuelvas a intentarlo: revisa el equipo donde corre ZascArr antes de actuar."
    ),
}


_OTRA_TAREA = (
    "El equipo está haciendo otra tarea de mantenimiento, como una copia de seguridad. "
    "Prueba de nuevo cuando termine."
)


def _mensaje_operacion_en_curso(ruta: object) -> str:
    """Texto cerrado para `operacion_en_curso` según el último intento (H-3, OC-2).

    Síncrono: se ejecuta fuera del bucle. Nunca pinta id, rutas ni códigos.
    """
    if not isinstance(ruta, str) or not ruta:
        return _OTRA_TAREA
    try:
        intento = leer_ultimo_intento(Path(ruta))
    except Exception:  # noqa: BLE001 — sin lectura fiable, el caso general
        return _OTRA_TAREA
    if intento is None:
        return _OTRA_TAREA
    desde = datetime.fromtimestamp(intento.inicio_epoch).strftime("%d/%m/%Y %H:%M")
    if intento.estado in (EstadoActualizacion.ACEPTADA, EstadoActualizacion.EN_CURSO):
        return (
            f"Ya hay una actualización en marcha desde el {desde}; no vuelvas a pulsar. "
            "Si el equipo se apagó mientras tanto, no terminará sola: "
            "revisa el equipo donde corre ZascArr."
        )
    if intento.estado is EstadoActualizacion.INCIERTA and intento.sin_noticias:
        return (
            f"Hay una actualización anterior sin cerrar desde el {desde}. "
            "No vuelvas a intentarlo: revisa el equipo donde corre ZascArr antes de actuar."
        )
    return _OTRA_TAREA


def _respuesta(
    request: Request | None, mensaje: str, tipo: str, status_code: int,
    estado_texto: str | None = None,
) -> HTMLResponse:
    if request is None:
        return HTMLResponse(f"<p>{mensaje}</p>", status_code=status_code)
    return templates.TemplateResponse(
        request, "actualizacion_resultado.html",
        {"mensaje": mensaje, "tipo": tipo, "estado_texto": estado_texto},
        status_code=status_code,
    )


@router.post("/ui/actualizar", response_class=HTMLResponse)
async def actualizar(
    request: Request,
    contrasena: str = Form(default=""),
    entiendo: str | None = Form(default=None),
) -> HTMLResponse:
    """Puerta deshabilitada por defecto; no hay botón activo en producción."""
    settings = get_settings()
    if not settings.ops4_actualizacion_habilitada:
        raise HTTPException(status_code=404, detail="No disponible")
    if entiendo != "si":
        return _respuesta(request, "Confirma que entiendes la operación.", "warn", 400)
    try:
        clave = await asyncio.to_thread(
            leer_clave_autorizacion,
            settings.ops4_autorizacion_key_file,
            uid_esperado=0,
            modo_esperado=0o440,
        )
    except ValueError:
        return _respuesta(
            request, "La clave de actualización no está disponible.", "warn", 503,
        )
    resultado = await solicitar_actualizacion_v4(
        settings, clave=clave, contrasena=contrasena, entiendo=True,
        habilitada=True,
    )
    if resultado.resultado is ResultadoSolicitudV4.OPERACION_EN_CURSO:
        mensaje = await asyncio.to_thread(
            _mensaje_operacion_en_curso, getattr(settings, "ops4_estado_file", None),
        )
        return _respuesta(request, mensaje, "warn", 200)
    if resultado.resultado is ResultadoSolicitudV4.ACEPTADA:
        # PR-8: de vuelta a Estado, donde el panel enseña el progreso leído del estado durable.
        return RedirectResponse("/estado#actualizacion", status_code=303)
    mensaje = _MENSAJES.get(
        resultado.resultado, "No se pudo completar la solicitud.",
    )
    return _respuesta(request, mensaje, "warn", 200)


@router.get("/ui/actualizar/progreso", response_class=HTMLResponse)
async def progreso(request: Request) -> HTMLResponse:
    """Fragmento del panel de progreso (PR-4): solo lectura, sin `id`, rutas ni códigos."""
    settings = get_settings()
    if not settings.ops4_actualizacion_habilitada:
        raise HTTPException(status_code=404, detail="No disponible")
    vista = await asyncio.to_thread(
        vista_actualizacion, getattr(settings, "ops4_estado_file", None),
    )
    respuesta = templates.TemplateResponse(
        request, "_actualizacion_progreso.html", {"vista": vista, "desde_sondeo": True},
    )
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta
