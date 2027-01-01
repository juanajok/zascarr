"""Las pantallas de «Lo quiero» (BL-QUIERO1) que comparten Descubrir y Deseados.

Solo traduce: qué se puede pedir y qué se guarda lo decide `services/quiero.py`.
"""
from __future__ import annotations

from urllib.parse import quote
from uuid import UUID

import structlog
from fastapi import Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.models import ComicTradition, Series
from zascarr.services import quiero
from zascarr.services.legal import is_acknowledged, resolver_destino_legal
from zascarr.services.orchestrator import hay_fuente_de_busqueda
from zascarr.web.library import _TRADICION_LABEL
from zascarr.web.routes import crear_templates

logger = structlog.get_logger()

templates = crear_templates()

SERIE_AUSENTE = "La serie ya no está en tu biblioteca."


def error(request: Request, texto: str) -> HTMLResponse:
    return templates.TemplateResponse(request, "_alta_error.html", {"texto": texto})


async def serie_de(db: AsyncSession, series_id: UUID) -> Series | None:
    return await db.get(Series, series_id)


async def pregunta(
    request: Request, db: AsyncSession, datos: quiero.Pregunta, *, titulo: str, anio: int | None,
    tradicion: str, accion: str, campos: list[tuple[str, str]], buscar: bool,
    mensaje_error: str | None = None, elegida: str | None = None, numero: str = "",
) -> HTMLResponse:
    """«¿Qué quieres?» (R2 y R6), con los avisos que se den."""
    settings = get_settings()
    ofrece_todos = quiero.Alcance.TODOS in datos.opciones
    legal = None
    if not await is_acknowledged(db):
        destino = resolver_destino_legal(request)
        legal = "/ui/legal" + (f"?volver={quote(destino, safe='')}" if destino else "")
    opciones = [o.value for o in datos.opciones]
    return templates.TemplateResponse(request, "_quiero_pregunta.html", {
        "titulo": titulo, "anio": anio,
        "tradicion": _TRADICION_LABEL[ComicTradition(tradicion)],
        "p": datos, "opciones": opciones,
        "elegida": elegida if elegida in opciones else opciones[0],
        "numero": numero, "accion": accion, "campos": campos, "buscar": buscar,
        "mensaje_error": mensaje_error, "enlace_legal": legal,
        "sin_total": not datos.obra_unica and not datos.total, "sin_total_texto": quiero.SIN_TOTAL,
        "sin_fuente": quiero.SIN_FUENTE if not hay_fuente_de_busqueda(settings) else None,
        "sin_cupo": (quiero.SIN_CUPO
                     if ofrece_todos and not settings.politica_busquedas_por_hora else None),
        "veto": datos.veto if ofrece_todos else None,
    })


async def pedir_y_responder(
    request: Request, db: AsyncSession, serie: Series, alcance: quiero.Alcance, numero: int | None,
    *, buscar: bool, total: int | None = None, deshacer: dict | None = None,
) -> HTMLResponse:
    """Guarda lo pedido, lo confirma, lanza la búsqueda (si toca) y dice lo que pasa."""
    series_id = serie.id
    pedido = await quiero.pedir(db, serie, alcance, numero, total=total)
    return await responder(request, db, pedido, series_id, buscar=buscar, deshacer=deshacer)


async def responder(
    request: Request, db: AsyncSession, pedido: quiero.Pedido, series_id: UUID, *, buscar: bool,
    deshacer: dict | None = None,
) -> HTMLResponse:
    ids = await quiero.a_buscar_ahora(db, pedido) if buscar else []
    # Primero confirmados: un reinicio aquí no pierde nada y la búsqueda usa otra sesión.
    await db.commit()
    quiero.lanzar(series_id, ids)
    elegir = pedido.alcance in (quiero.Alcance.ENCONTRADOS, quiero.Alcance.AHORA_Y_SALGAN)
    return templates.TemplateResponse(request, "_quiero_hecho.html", {
        "series_id": series_id, "elegir": elegir, "buscar": buscar, "deshacer": deshacer,
        "mensajes": [] if elegir else quiero.mensajes(pedido, buscar=buscar, ahora=len(ids)),
        # BL-QUIERO3: la lista de números debe recordar que, al confirmar, se sigue la serie.
        "seguir": pedido.alcance == quiero.Alcance.AHORA_Y_SALGAN,
    })


async def numeros(request: Request, db: AsyncSession, serie: Series, *,
                  buscar: bool, seguir: bool = False) -> HTMLResponse:
    series_id = serie.id
    hallados = await quiero.buscar_numeros(db, serie)
    return templates.TemplateResponse(request, "_quiero_numeros.html", {
        "series_id": series_id, "r": hallados, "buscar": buscar,
        "maximo": quiero.MAX_ENCONTRADOS, "seguir": seguir,
    })


def error_en_la_lista(request: Request, series_id: UUID, texto: str) -> HTMLResponse:
    """El aviso va a su hueco: las casillas ya marcadas se quedan como estaban."""
    respuesta = templates.TemplateResponse(request, "_quiero_aviso.html", {"texto": texto})
    respuesta.headers["HX-Retarget"] = f"#quiero-aviso-{series_id}"
    respuesta.headers["HX-Reswap"] = "innerHTML"
    return respuesta
