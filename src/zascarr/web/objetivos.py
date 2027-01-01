"""BL-OBJ1: apuntar y quitar de «Quiero leer» desde las fichas y desde el Inicio."""
from __future__ import annotations

from typing import Literal
from urllib.parse import urlencode
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.database import get_db
from zascarr.services import objetivos
from zascarr.web.retorno import volver_segura

router = APIRouter(prefix="/ui", tags=["ui"])

#: Aviso de la ficha según `?guardado=`: tipo y texto.
AVISOS = {
    "quiero": ("ok", "Apuntada en «Quiero leer». La tienes en el Inicio."),
    "no-quiero": ("ok", "Quitada de «Quiero leer»."),
    "cinco": ("warn", "Ya tienes cinco. Quita una de «Quiero leer» en el Inicio para añadir esta."),
}


async def _cambiar(db: AsyncSession, tipo: str, objeto_id: UUID, accion: str, origen: str,
                   volver: str = "") -> RedirectResponse:
    if accion == "quitar":
        await objetivos.quitar(db, tipo, objeto_id)
        aviso = "no-quiero"
    else:
        resultado = await objetivos.apuntar(db, tipo, objeto_id)
        if resultado == objetivos.NO_EXISTE:
            raise HTTPException(status_code=404, detail="Ya no está en tu biblioteca.")
        aviso = "quiero" if resultado == objetivos.APUNTADA else "cinco"
    await db.commit()
    if origen == "inicio":
        destino = "/ui/?quitada=1"
    else:
        consulta = {"guardado": aviso, **({"volver": volver} if volver else {})}
        base = "series" if tipo == objetivos.SERIE else "arcos"
        destino = f"/ui/{base}/{objeto_id}?{urlencode(consulta)}"
    return RedirectResponse(destino, status_code=303, headers={"Cache-Control": "no-store"})


@router.post("/series/{series_id}/quiero-leer")
async def quiero_leer_serie(series_id: UUID, accion: Literal["apuntar", "quitar"] = Form(...),
                            origen: str = Form(default=""), volver: str = Form(default=""),
                            db: AsyncSession = Depends(get_db)) -> RedirectResponse:
    return await _cambiar(db, objetivos.SERIE, series_id, accion, origen,
                          volver_segura(volver, series_id) or "")


@router.post("/arcos/{arco_id}/quiero-leer")
async def quiero_leer_saga(arco_id: UUID, accion: Literal["apuntar", "quitar"] = Form(...),
                           origen: str = Form(default=""),
                           db: AsyncSession = Depends(get_db)) -> RedirectResponse:
    return await _cambiar(db, objetivos.SAGA, arco_id, accion, origen)
