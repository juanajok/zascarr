"""BL-REDESC1: la pantalla «Redescubrir». Router fino: la regla está en el servicio."""
from __future__ import annotations

from copy import copy

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.database import async_session_factory, get_db
from zascarr.services import ia_ajustes, ia_coste, redescubrir
from zascarr.services.legal import require_legal_acknowledgment
from zascarr.services.seguridad import hay_contrasena
from zascarr.web.routes import crear_templates

router = APIRouter(prefix="/ui/redescubrir", tags=["ui"])
templates = crear_templates()


def _pintar(request: Request, *, error: str | None = None,
            propuestas: tuple[redescubrir.Propuesta, ...] = ()) -> Response:
    settings = get_settings()
    if not ia_ajustes.ia_configurada(settings):
        return RedirectResponse("/ui/biblioteca", status_code=303)
    direccion = ia_ajustes.direccion_de(settings.ia_base_url)
    respuesta = templates.TemplateResponse(request, "redescubrir.html", {
        "permiso": redescubrir.permiso_vigente(settings),
        "proveedor": direccion.host if direccion else "",
        "ia_http": bool(direccion and direccion.esquema == "http"),
        "marca": ia_ajustes.marca_aviso(settings, direccion),
        "hay_contrasena": hay_contrasena(settings),
        "error": error,
        "propuestas": propuestas,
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
        db, contrasena=contrasena_actual, marca=marca, settings=get_settings())
    if error:
        return _pintar(request, error=error)
    await db.commit()
    return RedirectResponse("/ui/redescubrir", status_code=303)


@router.post("/desactivar", response_class=HTMLResponse)
async def desactivar(db: AsyncSession = Depends(get_db)) -> Response:
    await redescubrir.desactivar(db)
    await db.commit()
    return RedirectResponse("/ui/redescubrir", status_code=303)


@router.post("/proponer", response_class=HTMLResponse,
             dependencies=[Depends(require_legal_acknowledgment)])
async def proponer(request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    vigentes = get_settings()
    # Copia: un guardado en Ajustes a mitad no cambia esta petición.
    resultado = await redescubrir.proponer(
        db, settings=copy(vigentes), vigentes=vigentes,
        libro=ia_coste.LibroGastoPostgres(async_session_factory))
    return _pintar(request, error=resultado.error, propuestas=resultado.propuestas)
