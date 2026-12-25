"""Pantalla y descarga de una serie entera (BL-LEC13)."""
from __future__ import annotations

import asyncio
from collections.abc import Generator
from urllib.parse import quote
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.types import Message, Receive, Scope, Send

from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.services.descarga_dispositivo import explicar_aviso_de_http
from zascarr.services.descarga_serie import (
    HUECO,
    ArchivoCambiadoError,
    comprobar_parte,
    generar_zip,
    planificar,
)
from zascarr.web.errores import pagina_error
from zascarr.web.routes import crear_templates

router = APIRouter(prefix="/ui/series", tags=["ui"])
templates = crear_templates()
logger = structlog.get_logger(__name__)

#: Segundos sin que el navegador reciba nada antes de cortar: una descarga en pausa no puede
#: impedir las demás para siempre.
SIN_AVANCE = 300.0

NO_ESTA = ("No se puede descargar. La serie ya no está o ha cambiado: vuelve a abrirla desde "
           "la Biblioteca.")
OTRA_VERSION = ("La serie ha cambiado desde que abriste esta pantalla. Vuelve a abrirla para "
                "descargarla.")
OTRO_ARCHIVO = ("Un archivo de esta serie ha cambiado o ya no está en el disco. Usa «Actualizar "
                "la biblioteca» y vuelve a intentarlo.")
OCUPADA = "Ya se está descargando otra serie. Espera a que termine y vuelve a intentarlo."


def _error(request: Request, estado: int, mensaje: str) -> Response:
    return pagina_error(request, estado, titulo="No se puede descargar ahora", mensaje=mensaje,
                        headers={"Cache-Control": "no-store"})


def _tamano(n: int) -> str:
    """Como en la ficha del número (1 MB = 1.048.576 bytes), con GB para lo grande."""
    mb = n / 1024**2
    texto = f"{mb / 1024:.1f} GB" if mb >= 1000 else f"{mb:.0f} MB" if mb >= 10 else f"{mb:.1f} MB"
    return "menos de 0,1 MB" if texto == "0.0 MB" else texto.replace(".", ",")


class DescargaParadaError(Exception):
    """El navegador ha dejado de recibir. No es `OSError`: Starlette la tomaría por un corte."""


class RespuestaZip(StreamingResponse):
    """Toma el hueco al empezar a enviar y lo suelta siempre: al acabar, fallar o cortarse."""

    def __init__(self, tramos: Generator[bytes], ocupada: Response, *, serie: str,
                 **kwargs) -> None:
        super().__init__(tramos, **kwargs)
        self._tramos, self._ocupada, self._serie = tramos, ocupada, serie

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not HUECO.tomar():
            await self._ocupada(scope, receive, send)
            return

        async def enviar(mensaje: Message) -> None:
            try:
                async with asyncio.timeout(SIN_AVANCE):
                    await send(mensaje)
            except TimeoutError:
                logger.warning("descarga_serie.interrumpida", serie=self._serie,
                               motivo="sin_avance")
                raise DescargaParadaError("la descarga de la serie no avanza") from None

        try:
            await super().__call__(scope, receive, enviar)
        finally:
            HUECO.soltar()
            self._tramos.close()


@router.get("/{series_id}/descargar", response_class=HTMLResponse)
async def pantalla(request: Request, series_id: UUID,
                   db: AsyncSession = Depends(get_db)) -> Response:
    plan = await planificar(db, series_id)
    if plan is None:
        return _error(request, 404, NO_ESTA)
    return templates.TemplateResponse(request, "descargar_serie.html", {
        "series_id": series_id, "plan": plan, "tamano": _tamano,
        "explicar_http": explicar_aviso_de_http(request.url.hostname, get_settings().base_url),
    }, headers={"Cache-Control": "no-store"})


@router.get("/{series_id}/descargar/{parte}", response_class=Response)
async def descargar_parte(
    request: Request, series_id: UUID, parte: int, v: str = "",
    # Como en BL-LEC11: la conexión se devuelve ANTES de enviar.
    db: AsyncSession = Depends(get_db, scope="function"),
) -> Response:
    plan = await planificar(db, series_id)
    if plan is None or not 1 <= parte <= len(plan.partes):
        return _error(request, 404, NO_ESTA)
    elegida = plan.partes[parte - 1]
    if v != elegida.version:
        return _error(request, 409, OTRA_VERSION)
    if HUECO.ocupado:  # se ahorra leer el disco; quien decide es `RespuestaZip`
        return _error(request, 429, OCUPADA)
    try:
        estados = await comprobar_parte(elegida)
    except ArchivoCambiadoError:
        return _error(request, 409, OTRO_ARCHIVO)
    # `octet-stream` está excluido de gzip en `main.py`: se conserva `Content-Length`, y sin él
    # el navegador no distinguiría una descarga cortada de una completa.
    return RespuestaZip(
        generar_zip(series_id, elegida, estados), _error(request, 429, OCUPADA),
        serie=str(series_id), media_type="application/octet-stream",
        headers={"Content-Disposition":
                 f"attachment; filename*=utf-8''{quote(plan.nombre_zip(parte), safe='')}",
                 "Content-Length": str(elegida.tamano_zip), "Accept-Ranges": "none",
                 "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
