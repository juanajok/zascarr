"""BL-AUT1 (#1739): la página de un autor o personaje, desde la que se une a otro o se separa."""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.database import get_db
from zascarr.services import uniones
from zascarr.services.series import SeriesService
from zascarr.web.routes import crear_templates

templates = crear_templates()


@dataclass(frozen=True)
class Seccion:
    tipo: uniones.Tipo
    base: str       # prefijo de sus rutas
    filtro: str     # parámetro de la Biblioteca
    uno: str        # «autor» | «personaje»
    buscar: str     # método de `SeriesService`
    ayuda: str


AUTORES = Seccion(
    uniones.AUTOR, "/ui/autores", "author_id", "autor", "search_creators",
    "Si la misma persona está con dos nombres, únelos para ver juntas sus series.")
PERSONAJES = Seccion(
    uniones.PERSONAJE, "/ui/personajes", "character_id", "personaje", "search_characters",
    "Si está con dos nombres, únelos para ver juntas sus series.")


def _aviso(seccion: Seccion, guardado: str) -> tuple[str, str] | None:
    """Aviso de la página según `?guardado=`: tipo y texto."""
    return {
        uniones.UNIDO: ("ok", "Unidos. Todas sus series están ahora aquí."),
        "separado": ("ok", "Separados. Cada uno vuelve a tener sus series."),
        uniones.EL_MISMO: ("warn", f"No se ha unido: es el mismo {seccion.uno}."),
        uniones.ENCADENADO: (
            "warn", "No se ha unido: el que dejaría de usarse ya tiene otros nombres, o uno de los "
                    f"dos ya está unido a otro {seccion.uno}. Sepáralos antes."),
    }.get(guardado)


def _crear_router(s: Seccion) -> APIRouter:
    router = APIRouter(prefix=s.base, tags=["ui"])

    async def _ficha(db: AsyncSession, quien: UUID) -> uniones.Ficha:
        ficha = await uniones.ficha(db, s.tipo, quien)
        if ficha is None:
            raise HTTPException(status_code=404, detail=f"{s.uno.capitalize()} no encontrado")
        return ficha

    def _a(quien: UUID, aviso: str = "") -> RedirectResponse:
        return RedirectResponse(f"{s.base}/{quien}" + (f"?guardado={aviso}" if aviso else ""),
                                status_code=303, headers={"Cache-Control": "no-store"})

    @router.get("/{quien}", response_class=HTMLResponse)
    async def ver(request: Request, quien: UUID, q: str = Query(default="", max_length=100),
                  guardado: str = Query(default="", max_length=20),
                  db: AsyncSession = Depends(get_db)) -> Response:
        ficha = await _ficha(db, quien)
        if ficha.quien.unido_a_id:
            return _a(ficha.quien.unido_a_id)
        q = q.strip()
        candidatos = (await getattr(SeriesService(db), s.buscar)(q) if q
                      else await uniones.parecidos(db, s.tipo, ficha.quien))
        return templates.TemplateResponse(request, "union_ficha.html", {
            "s": s, "ficha": ficha, "q": q, "aviso": _aviso(s, guardado),
            "candidatos": [c for c in candidatos if c.id != quien]})

    @router.get("/{quien}/unir", response_class=HTMLResponse)
    async def confirmar(request: Request, quien: UUID, con: UUID = Query(),
                        db: AsyncSession = Depends(get_db)) -> Response:
        """Enseña a los dos antes de unir. No cambia nada."""
        fichas = [await _ficha(db, quien), await _ficha(db, con)]
        if quien == con:
            return _a(quien, uniones.EL_MISMO)
        return templates.TemplateResponse(request, "union_confirmar.html", {
            "s": s, "fichas": fichas, "quien": quien, "con": con,
            # Viene marcado el que más series tiene; a igualdad, aquel desde el que se llega.
            "marcado": max(fichas, key=lambda f: f.total).quien.id})

    @router.post("/{quien}/unir")
    async def unir(quien: UUID, con: UUID = Form(...), queda: UUID = Form(...),
                   db: AsyncSession = Depends(get_db)) -> Response:
        if queda not in (quien, con):
            raise HTTPException(status_code=422, detail="Elige uno de los dos nombres")
        resultado = await uniones.unir(db, s.tipo, con if queda == quien else quien, queda)
        if resultado == uniones.NO_EXISTE:
            raise HTTPException(status_code=404, detail=f"{s.uno.capitalize()} no encontrado")
        await db.commit()
        return _a(queda if resultado == uniones.UNIDO else quien, resultado)

    @router.post("/{quien}/separar")
    async def separar(quien: UUID, db: AsyncSession = Depends(get_db)) -> Response:
        elegido = await uniones.separar(db, s.tipo, quien)
        if elegido is None:
            raise HTTPException(status_code=404, detail=f"Ese {s.uno} no está unido a otro")
        await db.commit()
        return _a(elegido, "separado")

    return router


autores_router = _crear_router(AUTORES)
personajes_router = _crear_router(PERSONAJES)
