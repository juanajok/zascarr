"""BL-BIB5: «Guardar esta búsqueda», la lista de la Biblioteca y la pantalla de gestión."""
from __future__ import annotations

import contextlib
from dataclasses import dataclass
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.database import get_db
from zascarr.models import LibrarySavedView
from zascarr.services import busquedas_guardadas as servicio
from zascarr.web.library import apertura_de_busqueda, consulta_guardable, resumen_de_busqueda
from zascarr.web.routes import crear_templates

logger = structlog.get_logger()
templates = crear_templates()
router = APIRouter(prefix="/ui/biblioteca/busquedas", tags=["ui"])

BASE = "/ui/biblioteca/busquedas"
NO_GUARDABLE = "Esta búsqueda no se puede guardar. Vuelve a filtrar y prueba otra vez."
FALLO_AL_GUARDAR = "No se pudo guardar la búsqueda. Vuelve a intentarlo."
#: Valores cerrados de `?guardado=`; cualquier otro se ignora.
EXITOS = {
    "creada": "Búsqueda guardada.",
    "renombrada": "Nombre cambiado.",
    "borrada": "Búsqueda borrada.",
}


@dataclass(frozen=True)
class Vista:
    """Lo que se pinta de una búsqueda guardada: nunca la cadena de la BD sin revalidar."""
    id: str
    nombre: str
    url: str
    recortada: bool
    resumen: list[str]


def _vista(fila: LibrarySavedView) -> Vista:
    url, recortada = apertura_de_busqueda(fila.query)
    return Vista(str(fila.id), fila.name, url, recortada, resumen_de_busqueda(fila.query))


def _es_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


def _pintar(request: Request, plantilla: str, contexto: dict) -> HTMLResponse:
    respuesta = templates.TemplateResponse(request, plantilla, contexto)
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


def _redirigir(guardado: str) -> RedirectResponse:
    return RedirectResponse(f"{BASE}?guardado={guardado}", status_code=303,
                            headers={"Cache-Control": "no-store"})


async def _deshacer(db: AsyncSession, exc: SQLAlchemyError) -> None:
    # Solo la clase del error: nombre y consulta pueden revelar gustos (CLAUDE.md §5.4).
    logger.warning("busquedas_guardadas.fallo_bd", error=type(exc).__name__)
    with contextlib.suppress(Exception):
        await db.rollback()


async def _pagina(request: Request, db: AsyncSession, **extra) -> HTMLResponse:
    busquedas = [_vista(f) for f in await servicio.listar(db)]
    return _pintar(request, "busquedas_guardadas.html", {"busquedas": busquedas, **extra})


def _fila(request: Request, plantilla: str, busqueda_id: UUID, **extra) -> HTMLResponse:
    return _pintar(request, plantilla, {"busqueda_id": str(busqueda_id), **extra})


async def _inexistente(request: Request, db: AsyncSession, busqueda_id: UUID) -> Response:
    if _es_htmx(request):
        return _fila(request, "_busqueda_aviso.html", busqueda_id,
                     tipo="warn", mensaje=servicio.NO_EXISTE)
    return await _pagina(request, db, error=servicio.NO_EXISTE)


@router.get("", response_class=HTMLResponse)
async def gestion(request: Request, guardado: str = "",
                  db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    return await _pagina(request, db, exito=EXITOS.get(guardado, ""))


@router.get("/lista", response_class=HTMLResponse)
async def lista(request: Request, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    try:
        busquedas, fallo = [_vista(f) for f in await servicio.listar(db)], False
    except SQLAlchemyError as exc:
        await _deshacer(db, exc)
        busquedas, fallo = [], True
    return _pintar(request, "_busquedas_lista.html", {"busquedas": busquedas, "fallo": fallo})


@router.post("", response_class=HTMLResponse)
async def guardar(request: Request, nombre: str = Form(""), consulta: str = Form(""),
                  db: AsyncSession = Depends(get_db)) -> Response:
    contexto = {"nombre": nombre, "forma_guardable": consulta_guardable(consulta) or ""}
    resultado = None
    if not contexto["forma_guardable"]:
        contexto["error_guardar"] = NO_GUARDABLE
    else:
        try:
            resultado = await servicio.crear(db, nombre=nombre,
                                             consulta=contexto["forma_guardable"])
            if resultado.ok:
                await db.commit()
        except SQLAlchemyError as exc:
            await _deshacer(db, exc)
            resultado = None
            contexto["error_guardar"] = FALLO_AL_GUARDAR
            contexto["fallo_bd"] = True
        if resultado is not None and not resultado.ok:
            contexto["error_guardar"] = resultado.error
            contexto["tope"] = resultado.tope
    if resultado is None or not resultado.ok:
        if _es_htmx(request):
            return _pintar(request, "_guardar_busqueda.html", contexto)
        if contexto.get("fallo_bd"):
            return _pintar(request, "busquedas_guardadas.html",
                           {"busquedas": None, "formulario": contexto})
        return await _pagina(request, db, formulario=contexto)
    if not _es_htmx(request):
        return _redirigir("creada")
    nombre_guardado = resultado.busqueda.name
    try:
        busquedas, fallo = [_vista(f) for f in await servicio.listar(db)], False
    except SQLAlchemyError as exc:
        await _deshacer(db, exc)
        busquedas, fallo = [], True
    return _pintar(request, "_busqueda_guardada.html",
                   {"nombre": nombre_guardado, "busquedas": busquedas, "fallo": fallo})


@router.post("/{busqueda_id}/nombre", response_class=HTMLResponse)
async def cambiar_nombre(request: Request, busqueda_id: UUID, nombre: str = Form(""),
                         db: AsyncSession = Depends(get_db)) -> Response:
    try:
        resultado = await servicio.renombrar(db, busqueda_id, nombre=nombre)
        if resultado.inexistente:
            return await _inexistente(request, db, busqueda_id)
        if resultado.ok:
            vista = _vista(resultado.busqueda)
            await db.commit()
    except SQLAlchemyError as exc:
        await _deshacer(db, exc)
        if _es_htmx(request):
            return _fila(request, "_busqueda_aviso.html", busqueda_id,
                         tipo="warn", mensaje=FALLO_AL_GUARDAR)
        return _pintar(request, "busquedas_guardadas.html",
                       {"busquedas": None, "error": FALLO_AL_GUARDAR})
    if resultado.ok:
        if _es_htmx(request):
            return _fila(request, "_busqueda_fila.html", busqueda_id,
                         b=vista, exito_fila="Nombre cambiado.")
        return _redirigir("renombrada")
    error = {"id": str(busqueda_id), "mensaje": resultado.error, "nombre": nombre}
    if _es_htmx(request):
        return _fila(request, "_busqueda_fila.html", busqueda_id,
                     b=_vista(resultado.busqueda), error_fila=error)
    return await _pagina(request, db, error_fila=error)


@router.get("/{busqueda_id}/borrar/confirmar", response_class=HTMLResponse)
async def confirmar_borrado(request: Request, busqueda_id: UUID,
                            db: AsyncSession = Depends(get_db)) -> Response:
    fila = await servicio.obtener(db, busqueda_id)
    if fila is None:
        return await _inexistente(request, db, busqueda_id)
    plantilla = "_busqueda_borrar.html" if _es_htmx(request) else "busqueda_borrar.html"
    return _fila(request, plantilla, busqueda_id, nombre=fila.name)


@router.get("/{busqueda_id}/borrar/cancelar", response_class=HTMLResponse)
async def cancelar_borrado(request: Request, busqueda_id: UUID,
                           db: AsyncSession = Depends(get_db)) -> Response:
    fila = await servicio.obtener(db, busqueda_id)
    if fila is None:
        return await _inexistente(request, db, busqueda_id)
    if not _es_htmx(request):
        return await _pagina(request, db)
    return _fila(request, "_busqueda_fila.html", busqueda_id, b=_vista(fila), foco_borrar=True)


@router.post("/{busqueda_id}/borrar", response_class=HTMLResponse)
async def borrar(request: Request, busqueda_id: UUID,
                 db: AsyncSession = Depends(get_db)) -> Response:
    nombre = await servicio.borrar(db, busqueda_id)
    if nombre is None:
        return await _inexistente(request, db, busqueda_id)
    await db.commit()
    if not _es_htmx(request):
        return _redirigir("borrada")
    return _fila(request, "_busqueda_aviso.html", busqueda_id,
                 tipo="ok", mensaje=f"Búsqueda «{nombre}» borrada.")
