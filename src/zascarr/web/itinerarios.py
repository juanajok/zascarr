"""BL-ITIN1: la pantalla «Itinerarios». Router fino: la regla está en el servicio."""
from __future__ import annotations

from copy import copy

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.database import async_session_factory, get_db
from zascarr.services import ia_ajustes, ia_coste, itinerarios, listas_lectura, redescubrir
from zascarr.services.legal import require_legal_acknowledgment
from zascarr.services.seguridad import hay_contrasena
from zascarr.web.routes import crear_templates

router = APIRouter(prefix="/ui/itinerarios", tags=["ui"])
templates = crear_templates()


def _pintar(request: Request, *, interes: str = "", error: str | None = None,
            resultado: itinerarios.Resultado | None = None) -> Response:
    settings = get_settings()
    if not ia_ajustes.ia_configurada(settings):
        return RedirectResponse("/ui/biblioteca", status_code=303)
    direccion = ia_ajustes.direccion_de(settings.ia_base_url)
    respuesta = templates.TemplateResponse(request, "itinerarios.html", {
        "permiso": redescubrir.permiso_vigente(settings, itinerarios.CLAVE_PERMISO),
        "proveedor": direccion.host if direccion else "",
        "ia_http": bool(direccion and direccion.esquema == "http"),
        "marca": ia_ajustes.marca_aviso(settings, direccion),
        "hay_contrasena": hay_contrasena(settings),
        "maximo": itinerarios.MAXIMO_INTERES,
        "interes": interes,
        "error": error,
        "resultado": resultado,
    })
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.get("", response_class=HTMLResponse)
async def pantalla(request: Request) -> Response:
    return _pintar(request)


@router.post("/activar", response_class=HTMLResponse,
             dependencies=[Depends(require_legal_acknowledgment)])
async def activar(request: Request, marca: str = Form(default=""),
                  contrasena_actual: str = Form(default=""),
                  db: AsyncSession = Depends(get_db)) -> Response:
    error = await redescubrir.activar(
        db, contrasena=contrasena_actual, marca=marca, settings=get_settings(),
        clave=itinerarios.CLAVE_PERMISO)
    if error:
        return _pintar(request, error=error)
    await db.commit()
    return RedirectResponse("/ui/itinerarios", status_code=303)


@router.post("/desactivar", response_class=HTMLResponse)
async def desactivar(db: AsyncSession = Depends(get_db)) -> Response:
    await redescubrir.desactivar(db, itinerarios.CLAVE_PERMISO)
    await db.commit()
    return RedirectResponse("/ui/itinerarios", status_code=303)


@router.post("/proponer", response_class=HTMLResponse,
             dependencies=[Depends(require_legal_acknowledgment)])
async def proponer(request: Request, interes: str = Form(default=""),
                   db: AsyncSession = Depends(get_db)) -> Response:
    vigentes = get_settings()
    resultado = await itinerarios.proponer(
        db, interes, settings=copy(vigentes), vigentes=vigentes,
        libro=ia_coste.LibroGastoPostgres(async_session_factory))
    return _pintar(request, interes=interes[:itinerarios.MAXIMO_INTERES],
                   error=resultado.error, resultado=resultado if resultado.pasos else None)


@router.post("/guardar", response_class=HTMLResponse)
async def guardar(request: Request, nombre: str = Form(default=""),
                  paso: list[str] = Form(default=[]),
                  db: AsyncSession = Depends(get_db)) -> Response:
    try:
        lista = await itinerarios.guardar_lista(db, nombre, paso)
    except listas_lectura.ListaInvalidaError as e:
        return _pintar(request, error=str(e))
    if lista is None:
        return _pintar(request, error="No queda ningún número que guardar.")
    await db.commit()
    return RedirectResponse(f"/ui/listas/{lista}", status_code=303)
