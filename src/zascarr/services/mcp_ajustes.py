"""Reglas de la tarjeta «Consultar desde otra aplicación» (especificación BL-IA11 §6).

Encender, declarar un proxy y crear una clave piden la contraseña actual; apagar y revocar, no.
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.services import mcp_credenciales
from zascarr.services.reautenticacion import Reauth, comprobar_contrasena_actual
from zascarr.services.runtime_settings import RuntimeSettingsService
from zascarr.services.seguridad import (
    MENSAJE_ACTUAL_INCORRECTA,
    MENSAJE_COLA_LLENA,
    MENSAJE_FALTA_ACTUAL,
    hay_contrasena,
    mensaje_bloqueada,
)

MENSAJE_SIN_CONTRASENA = "Primero ponle una contraseña a ZascArr (Seguridad)."
MENSAJE_NOMBRE = "Escribe un nombre para la clave, de 60 caracteres como máximo."
MENSAJE_MAXIMO = (f"Ya tienes {mcp_credenciales.MAX_ACTIVAS} claves. Revoca alguna que no uses "
                  "para crear otra.")
MAX_NOMBRE = 60


async def _rechazo_por_contrasena(contrasena: str) -> str | None:
    settings = get_settings()
    if not hay_contrasena(settings):
        return MENSAJE_SIN_CONTRASENA
    if not contrasena:
        return MENSAJE_FALTA_ACTUAL
    reauth = await comprobar_contrasena_actual(contrasena, settings)
    if reauth.resultado is Reauth.OK:
        return None
    if reauth.resultado is Reauth.BLOQUEADA:
        return mensaje_bloqueada(reauth.hasta_epoch or 0.0)
    if reauth.resultado is Reauth.OCUPADA:
        return MENSAJE_COLA_LLENA
    return MENSAJE_ACTUAL_INCORRECTA


async def guardar(db: AsyncSession, *, enabled: bool, proxy: bool, contrasena: str) -> str | None:
    """Guarda los dos interruptores. Devuelve el error, o `None`; con error no guarda nada."""
    s = get_settings()
    if (enabled and not s.mcp_enabled) or (proxy and not s.mcp_proxy_en_mi_red):
        error = await _rechazo_por_contrasena(contrasena)
        if error:
            return error
    await RuntimeSettingsService(db).save({"mcp_enabled": enabled, "mcp_proxy_en_mi_red": proxy})
    return None


async def crear_clave(db: AsyncSession, *, label: str, incluir_pendientes: bool,
                      contrasena: str) -> tuple[str | None, str | None]:
    """(clave, error). La clave solo existe en esta respuesta."""
    nombre = " ".join(label.split())
    if not nombre or len(nombre) > MAX_NOMBRE:
        return None, MENSAJE_NOMBRE
    error = await _rechazo_por_contrasena(contrasena)
    if error:
        return None, error
    clave = await mcp_credenciales.crear(db, label=nombre, incluir_pendientes=incluir_pendientes)
    return (clave, None) if clave else (None, MENSAJE_MAXIMO)
