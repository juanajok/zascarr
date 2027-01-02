"""BL-AUT1 (#1739): la página de un autor, desde la que se une a otro o se separa."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.database import get_db
from zascarr.services import autores
from zascarr.services.series import SeriesService
from zascarr.web.routes import crear_templates

router = APIRouter(prefix="/ui/autores", tags=["ui"])
templates = crear_templates()

#: Aviso de la página según `?guardado=`: tipo y texto.
AVISOS = {
    autores.UNIDO: ("ok", "Unidos. Todas sus series están ahora aquí."),
    "separado": ("ok", "Separados. Cada uno vuelve a tener sus series."),
    autores.EL_MISMO: ("warn", "No se ha unido: es el mismo autor."),
    autores.ENCADENADO: (
        "warn", "No se ha unido: el que dejaría de usarse ya tiene otros nombres, o uno de los dos "
                "ya está unido a otro autor. Sepáralos antes."),
}


async def _ficha(db: AsyncSession, autor_id: UUID) -> autores.FichaAutor:
    ficha = await autores.ficha(db, autor_id)
    if ficha is None:
        raise HTTPException(status_code=404, detail="Autor no encontrado")
    return ficha


def _a(autor_id: UUID, aviso: str = "") -> RedirectResponse:
    return RedirectResponse(f"/ui/autores/{autor_id}" + (f"?guardado={aviso}" if aviso else ""),
                            status_code=303, headers={"Cache-Control": "no-store"})


@router.get("/{autor_id}", response_class=HTMLResponse)
async def ver_autor(request: Request, autor_id: UUID, q: str = Query(default="", max_length=100),
                    guardado: str = Query(default="", max_length=20),
                    db: AsyncSession = Depends(get_db)) -> Response:
    ficha = await _ficha(db, autor_id)
    if ficha.autor.unido_a_id:
        return _a(ficha.autor.unido_a_id)
    q = q.strip()
    candidatos = (await SeriesService(db).search_creators(q) if q
                  else await autores.parecidos(db, ficha.autor))
    return templates.TemplateResponse(request, "autor.html", {
        "ficha": ficha, "q": q, "aviso": AVISOS.get(guardado),
        "candidatos": [c for c in candidatos if c.id != autor_id]})


@router.get("/{autor_id}/unir", response_class=HTMLResponse)
async def confirmar_union(request: Request, autor_id: UUID, con: UUID = Query(),
                          db: AsyncSession = Depends(get_db)) -> Response:
    """Enseña a los dos antes de unir. No cambia nada."""
    fichas = [await _ficha(db, autor_id), await _ficha(db, con)]
    if autor_id == con:
        return _a(autor_id, autores.EL_MISMO)
    return templates.TemplateResponse(request, "autor_unir.html", {
        "fichas": fichas, "autor_id": autor_id, "con": con,
        # Viene marcado el que más series tiene; a igualdad, aquel desde el que se llega.
        "marcado": max(fichas, key=lambda f: f.total).autor.id})


@router.post("/{autor_id}/unir")
async def unir(autor_id: UUID, con: UUID = Form(...), queda: UUID = Form(...),
               db: AsyncSession = Depends(get_db)) -> Response:
    if queda not in (autor_id, con):
        raise HTTPException(status_code=422, detail="Elige uno de los dos nombres")
    resultado = await autores.unir(db, con if queda == autor_id else autor_id, queda)
    if resultado == autores.NO_EXISTE:
        raise HTTPException(status_code=404, detail="Autor no encontrado")
    await db.commit()
    return _a(queda if resultado == autores.UNIDO else autor_id, resultado)


@router.post("/{autor_id}/separar")
async def separar(autor_id: UUID, db: AsyncSession = Depends(get_db)) -> Response:
    elegido = await autores.separar(db, autor_id)
    if elegido is None:
        raise HTTPException(status_code=404, detail="Ese autor no está unido a otro")
    await db.commit()
    return _a(elegido, "separado")
