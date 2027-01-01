"""Apuntar y quitar de «Quiero leer» (BL-OBJ1) y de «Quiero completar» (BL-META1)."""
from __future__ import annotations

from typing import Literal
from urllib.parse import urlencode
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.database import get_db
from zascarr.services import completar, objetivos
from zascarr.web.retorno import volver_segura

router = APIRouter(prefix="/ui", tags=["ui"])

#: Aviso de la ficha según `?guardado=`: tipo y texto.
AVISOS = {
    "quiero": ("ok", "Apuntada en «Quiero leer». La tienes en el Inicio."),
    "no-quiero": ("ok", "Quitada de «Quiero leer»."),
    "cinco": ("warn", "Ya tienes cinco. Quita una de «Quiero leer» en el Inicio para añadir esta."),
    "completar": ("ok", "Apuntada en «Quiero completar». La tienes en el Inicio."),
    "no-completarla": ("ok", "Quitada de «Quiero completar»."),
    "cinco-completar": (
        "warn", "Ya tienes cinco. Quita una de «Quiero completar» en el Inicio para añadir esta."),
    "nada-que-completar": (
        "warn", "No se ha apuntado: no le falta nada, no se puede calcular lo que falta o la "
                "marcaste como «No la voy a completar»."),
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
    return _volver(tipo, objeto_id, aviso, "/ui/?quitada=1" if origen == "inicio" else "", volver)


def _volver(tipo: str, objeto_id: UUID, aviso: str, inicio: str, volver: str) -> RedirectResponse:
    destino = inicio
    if not destino:
        consulta = {"guardado": aviso, **({"volver": volver} if volver else {})}
        base = "series" if tipo == objetivos.SERIE else "arcos"
        destino = f"/ui/{base}/{objeto_id}?{urlencode(consulta)}"
    return RedirectResponse(destino, status_code=303, headers={"Cache-Control": "no-store"})


async def _cambiar_meta(db: AsyncSession, tipo: str, objeto_id: UUID, accion: str, origen: str,
                        volver: str = "") -> RedirectResponse:
    if accion == "quitar":
        await completar.quitar(db, tipo, objeto_id)
        aviso = "no-completarla"
    else:
        resultado = await completar.apuntar(db, tipo, objeto_id)
        if resultado == objetivos.NO_EXISTE:
            raise HTTPException(status_code=404, detail="Ya no está en tu biblioteca.")
        aviso = {objetivos.APUNTADA: "completar", objetivos.LLENO: "cinco-completar",
                 completar.NO_PROCEDE: "nada-que-completar"}[resultado]
    await db.commit()
    return _volver(tipo, objeto_id, aviso, "/ui/?quitada=2" if origen == "inicio" else "", volver)


@router.post("/series/{series_id}/quiero-completar")
async def quiero_completar_serie(
    series_id: UUID, accion: Literal["apuntar", "quitar"] = Form(...),
    origen: str = Form(default=""), volver: str = Form(default=""),
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    return await _cambiar_meta(db, objetivos.SERIE, series_id, accion, origen,
                               volver_segura(volver, series_id) or "")


@router.post("/arcos/{arco_id}/quiero-completar")
async def quiero_completar_saga(
    arco_id: UUID, accion: Literal["apuntar", "quitar"] = Form(...),
    origen: str = Form(default=""), db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    return await _cambiar_meta(db, objetivos.SAGA, arco_id, accion, origen)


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
