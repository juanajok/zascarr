# ruff: noqa: E501
"""«Recuperar números» de una serie que era tomo único (BL-ASIG1 §3): vista previa, confirmación y resultado.

Es la interfaz de `services/recuperar_numeros.py`: no tiene reglas propias. Enseña lo que calcula el servicio y envía SOLO el token
que ese servicio firmó. Sin JavaScript propio (ADR 0005): la confirmación es un formulario que funciona sin él.
"""
from __future__ import annotations

from pathlib import PurePosixPath
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.models import Series
from zascarr.services.borrado_serie import SerieNoEncontradaError
from zascarr.services.recuperar_numeros import (
    RecuperacionDeNumeros,
    TokenNoValidoError,
    lanzar_retirada,
)
from zascarr.utils.ruta_visible import ruta_visible
from zascarr.web.auditoria import _tamano
from zascarr.web.routes import crear_templates

templates = crear_templates()
templates.env.filters["tamano"] = _tamano
templates.env.filters["nombre_de_ruta"] = lambda ruta: PurePosixPath(ruta).name
templates.env.filters["carpeta_visible"] = lambda ruta: str(PurePosixPath(ruta_visible(ruta)).parent)
logger = structlog.get_logger()

router = APIRouter(prefix="/ui/series/{series_id}", tags=["ui"])

#: Lo que se dice cuando no se ha escrito (o no se sabe si se ha escrito) nada.
AVISOS: dict[str, tuple[str, str]] = {
    "token": ("warn", "Esta página ha caducado o no es válida. No se ha cambiado nada: ábrela de nuevo."),
    "cambio": ("warn", "Algo ha cambiado desde que abriste esta página. No se ha cambiado nada: revísalo otra vez."),
    "nada": ("info", "No hay nada que recuperar en esta serie."),
    "desconocido": ("warn", "No se pudo comprobar si se guardó. Vuelve a abrir esta página para ver cómo está."),
}


def _secreto() -> str:
    secreto = get_settings().secret_key
    if not secreto:
        raise HTTPException(status_code=503, detail="El servidor no tiene clave para firmar; reinícialo y vuelve a intentarlo.")
    return secreto


def _pagina(request: Request, series_id: UUID, **contexto) -> HTMLResponse:
    plantilla = "_recuperar_numeros_panel.html" if "hx-request" in request.headers else "recuperar_numeros.html"
    datos = {"series_id": series_id, "p": None, "recuperados": 0, "aviso": None, **contexto}
    respuesta = templates.TemplateResponse(request, plantilla, datos)
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.get("/recuperar-numeros", response_class=HTMLResponse)
async def vista_previa(series_id: UUID, request: Request, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    try:
        p = await RecuperacionDeNumeros(db, secret=_secreto()).previsualizar(series_id)
    except SerieNoEncontradaError:
        raise HTTPException(status_code=404, detail="Serie no encontrada") from None
    return _pagina(request, series_id, titulo=p.titulo, p=p)


@router.post("/recuperar-numeros", response_class=HTMLResponse)
async def confirmar(series_id: UUID, request: Request, token: str = Form(..., min_length=1, max_length=2048),
                    db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    secreto = _secreto()
    serie = (await db.execute(select(Series).where(Series.id == series_id))).scalar_one_or_none()
    if serie is None:
        raise HTTPException(status_code=404, detail="Serie no encontrada")
    titulo = serie.title                          # antes de confirmar: un `rollback` caduca el objeto
    try:
        r = await RecuperacionDeNumeros(db, secret=secreto).confirmar(series_id, token)
    except TokenNoValidoError:
        return _pagina(request, series_id, titulo=titulo, aviso=AVISOS["token"])
    except Exception as exc:  # noqa: BLE001 — el `commit` pudo aplicarse: no se afirma ni una cosa ni la otra
        logger.warning("recuperar_numeros.fallo", series_id=str(series_id), error=type(exc).__name__)
        return _pagina(request, series_id, titulo=titulo, aviso=AVISOS["desconocido"])
    if r.resultado != "recuperado":
        return _pagina(request, series_id, titulo=titulo, aviso=AVISOS[r.resultado])
    lanzar_retirada(series_id, r.operaciones)
    return _pagina(request, series_id, titulo=titulo, recuperados=r.recuperados)
