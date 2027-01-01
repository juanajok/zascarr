# ruff: noqa: E501
"""
Estado del sistema (E1) — semáforos en vez de JSON crudo.

Bug real (reportado): vivía como fichero estático fuera de base.html, sin
navegación de vuelta y con un look and feel distinto al resto de la app.
Ahora es una vista Jinja2 más, con el mismo topnav y las mismas clases de
web.css — el propio fetch() a /api/health en el navegador sigue siendo el
mismo (sin build tooling, sin JS nuevo del lado del servidor).

#231 (BL-R2): encima de los semáforos va el aviso de la última comprobación de la biblioteca, leído de la
base (lo que anotó el último ciclo), sin mirar el disco. Si la base no contesta, la página sigue sirviéndose
—es justo donde se mira cuando algo falla— y el aviso dice que no se ha podido leer.
"""
from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass

import structlog
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.services import cobertura, disponibilidad
from zascarr.services.aviso_version import aviso_version
from zascarr.services.cortesia_estado import filas_cortesia, snapshot_publico
from zascarr.web.copias import contexto_bloque as contexto_copias
from zascarr.web.descubrir_texto import enumerar
from zascarr.web.disponibilidad import registrar_filtros
from zascarr.web.progreso_actualizacion import texto_actualizacion, vista_actualizacion
from zascarr.web.routes import crear_templates

logger = structlog.get_logger()
templates = crear_templates()
registrar_filtros(templates)

router = APIRouter(tags=["ui"])

# Textos y vista de la actualización: `web/progreso_actualizacion.py` (los comparte el fragmento de progreso).
_texto_actualizacion = texto_actualizacion


@dataclass(frozen=True)
class DatosQueFaltan:
    """Qué pasa con los datos que faltan: texto normal, nunca un aviso (BL-UX32)."""

    texto: str
    accion: str = ""
    enlace: str = ""


def datos_que_faltan(cob: cobertura.Cobertura | None, ajustes) -> DatosQueFaltan | None:
    """Pura. Quién los está completando o, si no lo hace nadie, el paso que falta; `None` si no falta nada."""
    if cob is None or not cob.baja:
        return None
    fuentes = cobertura.fuentes_de_sinopsis(ajustes)
    if fuentes:
        return DatosQueFaltan(f"ZascArr va completando estos datos con {enumerar(fuentes)}, "
                              "unas pocas series en cada ciclo.")
    if ajustes.comicvine_enabled:
        return DatosQueFaltan("Comic Vine está encendida, pero le falta la clave gratuita.",
                              "Añadir la clave", "/ui/ajustes#ajustes-comic-vine")
    if ajustes.metron_enabled:
        return DatosQueFaltan("Metron está encendido, pero le falta el token.",
                              "Añadir el token", "/ui/ajustes#ajustes-metron")
    otras = (ajustes.gcd_enabled, ajustes.tebeosfera_enabled, ajustes.reading_orders_enabled,
             ajustes.continuity_guide_enabled, ajustes.comic_book_herald_enabled)
    texto = ("Las fuentes que tienes encendidas no traen sinopsis. Puedes leer la información de tus "
             "archivos o encender otra fuente." if any(otras) else
             "Ninguna fuente de datos está encendida. Puedes leer la información de tus archivos o "
             "encender una fuente.")
    return DatosQueFaltan(texto, "Elegir fuentes", "/ui/ajustes#ajustes-metadatos")


@router.get("/ui/version/estado")
async def estado_version() -> JSONResponse:
    """Solo el estado conocido; el navegador usa textos locales, nunca HTML remoto."""
    response = JSONResponse({"estado": aviso_version.estado()})
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/estado", response_class=HTMLResponse)
async def estado(request: Request, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    contexto: dict = {"disponibilidad_error": False, "d": None, "no_disponibles": 0,
                      "cobertura": None, "cobertura_error": False,
                      "actualizacion_habilitada": getattr(
                          get_settings(), "ops4_actualizacion_habilitada", False)}
    # §6.3: el mismo snapshot que el endpoint, pintado en servidor (sin JS nuevo).
    contexto["cortesia"] = filas_cortesia(snapshot_publico(get_settings()), get_settings())
    contexto["aviso_version"] = aviso_version.estado()
    if contexto["actualizacion_habilitada"]:
        ruta = getattr(get_settings(), "ops4_estado_file", None)
        contexto["actualizacion"] = await asyncio.to_thread(vista_actualizacion, ruta)
    try:
        contexto["d"] = await disponibilidad.ultima_comprobacion(db)
        contexto["no_disponibles"] = await disponibilidad.contar_no_disponibles(db)
    except Exception as exc:  # noqa: BLE001 — la página de Estado no puede caerse por esto
        # Solo la clase del error: nunca rutas, consultas ni datos del coleccionista (CLAUDE.md §5.4).
        logger.warning("estado.disponibilidad_no_leida", error=type(exc).__name__)
        contexto["disponibilidad_error"] = True
        contexto["d"] = None
        # si la sesión ya no responde, se sirve la página igualmente
        with contextlib.suppress(Exception):
            await db.rollback()
    try:
        contexto["cobertura"] = await cobertura.calcular(db)
        contexto["datos_faltan"] = datos_que_faltan(contexto["cobertura"], get_settings())
    except Exception as exc:  # noqa: BLE001 — Estado no puede caerse por una cifra
        logger.warning("estado.cobertura_no_leida", error=type(exc).__name__)
        contexto["cobertura_error"] = True
        with contextlib.suppress(Exception):
            await db.rollback()
    # BL-OPS1: bloque «Copias de seguridad» (solo ficheros del host; nunca tumba la página).
    try:
        revision = None
        if get_settings().auth_mode != "none":
            from zascarr.services.restauracion import revision_actual
            revision = await revision_actual(db)
        contexto.update(await contexto_copias(revision_actual=revision))
    except Exception as exc:  # noqa: BLE001
        logger.warning("estado.copias_no_leidas", error=type(exc).__name__)
        contexto.update(copias_error=True)
    return templates.TemplateResponse(request, "estado.html", contexto)
