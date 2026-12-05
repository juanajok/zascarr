# ruff: noqa: E501
"""Devolver un grupo de vínculos erróneos a «Por revisar» desde Duplicados (BL-VINC2): vista previa, confirmación y resultado.

Es la interfaz de `services/desvinculacion_lote.py`: **no tiene reglas propias**. Enseña lo que calcula el servicio y envía SOLO el
token que ese servicio firmó. Sin JavaScript propio (ADR 0005): la confirmación es un formulario `POST` que funciona sin JS; con htmx
sustituye `#vinculos-dudosos` en su sitio. Los fallos recuperables se pintan DENTRO de la página con `200`.

Solo se llega aquí desde un grupo del informe de vínculos dudosos: ni el importador, ni el rescan, ni el arranque la ejecutan.
Qué NO hace: no mueve, renombra ni borra ningún archivo, no asigna ni crea series, no borra números.
"""
from __future__ import annotations

from types import SimpleNamespace
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.services import vinculos_dudosos
from zascarr.services.desvinculacion_lote import DesvinculacionDeLote
from zascarr.services.tokens_revision import (
    MAX_TOKEN_LOTE,
    TTL_SEGUNDOS,
    verificar_token_lote,
)
from zascarr.services.vinculacion import (
    ConflictoDeBloqueoError,
    ResultadoInciertoError,
    TokenCaducadoError,
    TokenInvalidoError,
)
from zascarr.web.routes import crear_templates

templates = crear_templates()
logger = structlog.get_logger()

router = APIRouter(prefix="/ui/auditoria/vinculos-dudosos/lote", tags=["ui"])

#: (título, mensaje, ¿se puede repetir con el mismo token?) de cada fallo que puede devolver el servicio.
FALLOS: dict[str, tuple[str, str, bool]] = {
    "token_invalido": ("Esta página no es válida", "No se ha cambiado nada: ábrela de nuevo desde Duplicados.", False),
    "token_caducado": ("Esta página ha caducado", f"Han pasado más de {TTL_SEGUNDOS // 60} minutos. No se ha cambiado nada: ábrela de nuevo para ver el estado actual.", False),
    "resultado_incierto": ("No sabemos si se han devuelto", "Se perdió la respuesta al guardar. Pulsa «Comprobar el resultado»: si ya estaba hecho, lo verás; si no, se hará ahora.", True),
    "conflicto_de_bloqueo": ("Ahora no se ha podido", "ZascArr estaba haciendo otra cosa con estos archivos. No se ha cambiado nada: vuelve a intentarlo.", True),
    "error_inesperado": ("No se ha podido completar", "No se ha cambiado nada. Vuelve a intentarlo; si se repite, mira «Estado».", False),
    "sin_grupo": ("Este grupo ya no está", "El informe ha cambiado. No se ha cambiado nada: busca de nuevo los vínculos dudosos.", False),
}

#: Por qué un archivo del grupo no se toca.
NO_ELEGIBLES: dict[str, str] = {
    "no_vinculado": "ya no está vinculado a ningún número",
    "otra_serie_ahora": "ahora está vinculado a otra serie",
    "en_curso": "ZascArr está trabajando con él",
    "el_matcher_lo_enlazaria": "ZascArr todavía lo vincularía ahí",
    "archivo_inexistente": "ya no está registrado",
}


def _sin_cache(resp: HTMLResponse) -> HTMLResponse:
    resp.headers["Cache-Control"] = "no-store"
    return resp


def _plantilla(request: Request) -> str:
    """Página completa para quien navega sin JS y solo el panel para htmx."""
    return "desvinculacion_lote.html" if "hx-request" not in request.headers else "_desvinculacion_lote_panel.html"


def _contexto(**datos) -> dict:
    return {"fase": "previa", "p": None, "r": None, "fallo": None, "token": None, "carpeta": "", "carpeta_nombre": "",
            "textos_no_elegibles": NO_ELEGIBLES, **datos}


def _fallo(codigo: str) -> dict:
    titulo, mensaje, repetible = FALLOS[codigo]
    return {"codigo": codigo, "titulo": titulo, "mensaje": mensaje, "repetible": repetible}


@router.post("/revisar", response_class=HTMLResponse)
async def revisar(request: Request, serie: UUID = Form(...), carpeta: str = Form(..., min_length=1, max_length=1000),
                  db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """Qué pasaría si se devolviera este grupo, SIN hacerlo (solo lectura). Con el token dentro del formulario de confirmar."""
    nombre = carpeta.rstrip("/").rsplit("/", 1)[-1]
    vigente = await vinculos_dudosos.informe_vigente(db)
    lote = None if vigente is None else next(
        (lt for lt in vigente[0].lotes if lt.serie_id == str(serie) and lt.carpeta == carpeta), None)
    if lote is None:
        return _sin_cache(templates.TemplateResponse(request, _plantilla(request), _contexto(
            fase="fallo", fallo=_fallo("sin_grupo"), carpeta=carpeta, carpeta_nombre=nombre)))
    try:
        ids = [UUID(m.archivo_id) for m in lote.archivos]
        p = await DesvinculacionDeLote(db, secret=get_settings().secret_key).previsualizar(serie, ids)
    except ValueError:                      # sin clave del servidor para firmar
        return _sin_cache(templates.TemplateResponse(request, _plantilla(request), _contexto(
            fase="fallo", fallo=_fallo("error_inesperado"), carpeta=carpeta, carpeta_nombre=nombre), status_code=503))
    return _sin_cache(templates.TemplateResponse(request, _plantilla(request), _contexto(
        p=p, token=p.token, carpeta=carpeta, carpeta_nombre=nombre)))


@router.post("/confirmar", response_class=HTMLResponse)
async def confirmar(request: Request, token: str = Form(..., min_length=1, max_length=MAX_TOKEN_LOTE),
                    db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """Confirma con SU token. Es la única acción de esta pantalla que escribe. El token se envía tal cual al servicio."""
    secreto = get_settings().secret_key
    firmado = verificar_token_lote(token, secreto, ignorar_caducidad=True) if secreto else None
    if firmado is None:
        return _sin_cache(templates.TemplateResponse(request, _plantilla(request), _contexto(
            fase="fallo", fallo=_fallo("token_invalido"))))
    try:
        r = await DesvinculacionDeLote(db, secret=secreto).confirmar(token)
    except TokenInvalidoError:
        codigo = "token_invalido"
    except TokenCaducadoError:
        codigo = "token_caducado"
    except ConflictoDeBloqueoError:
        codigo = "conflicto_de_bloqueo"
    except ResultadoInciertoError:
        codigo = "resultado_incierto"
    except Exception as e:
        logger.error("desvinculacion_lote.error_inesperado", tipo=type(e).__name__)      # sin rutas ni nombres
        codigo = "error_inesperado"
    else:
        return _sin_cache(templates.TemplateResponse(request, _plantilla(request), _contexto(
            fase="resultado", r=r, p=SimpleNamespace(serie_id=firmado.serie_id))))
    return _sin_cache(templates.TemplateResponse(request, _plantilla(request), _contexto(
        fase="fallo", fallo=_fallo(codigo), token=token)))
