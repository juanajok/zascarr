"""Pantalla de lectura de un tebeo CBZ (BL-LEC1, #824)."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.core.volumen import VOLUMEN
from zascarr.database import get_db
from zascarr.models import File, Issue, ReadingProgress, ReadingStatus, Series
from zascarr.services.lector import (
    CACHE,
    LectorError,
    Siguiente,
    es_rar_real,
    guardar_progreso,
    guardar_sentido,
    lista_id_de,
    pagina,
    sentido_de_lectura,
    siguiente_de_la_lista,
    siguiente_de_la_saga,
    siguiente_numero,
    total_paginas,
)
from zascarr.services.lectura import marcar
from zascarr.services.legal import is_acknowledged, require_legal_acknowledgment
from zascarr.services.wishlist import WishlistService
from zascarr.utils.cover import cached_image_response
from zascarr.web.routes import crear_templates

templates = crear_templates()
router = APIRouter(prefix="/ui/leer", tags=["ui"])


def _error(request: Request, texto: str, status: int = 404) -> HTMLResponse:
    respuesta = templates.TemplateResponse(
        request, "lector_error.html", {"texto": texto}, status_code=status)
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


def titulo_pestana(serie: Series | None, numero: Issue | None) -> str:
    """Título de la pestaña del lector: «Leer — {serie}[ vol. V][ #N]» (BL-LECUX13).

    El volumen se añade solo si la serie lo tiene y su título no lo menciona ya
    («Batman Vol 2» no pasa a «Batman Vol 2 vol. 2»). La plantilla lo escapa.
    """
    if serie is None:
        return "Leer — ZascArr"
    partes = [f"Leer — {serie.title}"]
    volumen = getattr(serie, "volume", None)
    if volumen is not None and not VOLUMEN.search(serie.title or ""):
        partes.append(f"vol. {volumen}")
    if numero is not None and getattr(numero, "issue_number", None):
        partes.append(f"#{numero.issue_number}")
    return " ".join(partes)


async def _siguiente_con_contexto(db: AsyncSession, file_id: UUID, lista: str, saga: str,
                                  en: str) -> Siguiente | None:
    """Siguiente de la lista (BL-LEC9) o de la saga (BL-SAGA1) si el contexto vale; si no, `None`.

    Lo que no vale (no es un id, no existe o no contiene el número) no se distingue:
    quien llama responde como sin el parámetro. Con los dos contextos, manda la lista.
    """
    lista_id = lista_id_de(lista)
    if lista_id is not None:
        siguiente = await siguiente_de_la_lista(db, file_id, lista_id)
        if siguiente is not None:
            return siguiente
    saga_id, en_id = lista_id_de(saga), lista_id_de(en)
    if saga_id is None or en_id is None:
        return None
    return await siguiente_de_la_saga(db, file_id, saga_id, en_id)


def _consulta_de_contexto(siguiente: Siguiente | None) -> str:
    """El contexto validado como consulta de la URL; nunca el texto recibido."""
    if siguiente is None:
        return ""
    if siguiente.lista is not None:
        return f"?lista={siguiente.lista.id}"
    return f"?saga={siguiente.saga.id}&en={siguiente.en}"


def espera_maxima_s() -> int:
    """BL-LEC8 (R1, D1): lo más que puede tardar el servidor + 30 s.

    Listado, `unar` y `bsdtar` en serie, cada uno con su tope de `lector_extraccion_timeout_s`.
    """
    return round(3 * get_settings().lector_extraccion_timeout_s + 30)


@router.get("/{file_id}", response_class=HTMLResponse)
async def leer(request: Request, file_id: UUID, lista: str = Query(""),
               saga: str = Query(""), en: str = Query(""), desde: str = Query(""),
               db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    f = await db.get(File, file_id)
    if f is None or f.issue_id is None:
        return _error(request, "Ese archivo no está disponible para leer.")
    numero = await db.get(Issue, f.issue_id)
    if numero is None:
        return _error(request, "Ese archivo no está vinculado a un número.")
    if es_rar_real(f):
        estado = await CACHE.preparar(f, reintentar=True)
        if estado.estado != "listo":
            failed = estado.estado == "error"
            serie_espera = await db.get(Series, numero.series_id)
            respuesta = templates.TemplateResponse(request, "lector.html", {
                "archivo": f, "numero": numero, "serie": serie_espera,
                "titulo_pestana": titulo_pestana(serie_espera, numero),
                "total": 0, "pagina_actual": 1, "sentido": "ltr",
                "origen_sentido": "tradicion", "preparando": True,
                "espera_s": espera_maxima_s(),
                "error_inicial": estado.motivo or "No se ha podido preparar el tebeo."
                if failed else "",
            }, status_code=404 if failed else 200)
            respuesta.headers["Cache-Control"] = "no-store"
            return respuesta
    try:
        total = await total_paginas(db, file_id)
    except LectorError as exc:
        return _error(request, str(exc))
    progreso = (await db.execute(
        select(ReadingProgress).where(ReadingProgress.issue_id == numero.id)
    )).scalar_one_or_none()
    actual = progreso.current_page if progreso is not None else 1
    # UATP-03 D-4: reanudar en la última si la guardada supera el total; <1, en la primera.
    actual = max(1, min(actual, max(1, total)))
    serie = await db.get(Series, numero.series_id)
    sentido, origen_sentido = await sentido_de_lectura(db, file_id)
    siguiente = (await _siguiente_con_contexto(db, file_id, lista, saga, en)
                 or await siguiente_numero(db, file_id))
    legal_aceptado = await is_acknowledged(db)
    if (siguiente.saga is not None and siguiente.en != str(numero.id)
            and total and actual >= total):
        # BL-SAGA1 (R-1): se vuelve a un tomo ya terminado para leer otro número; su final no sirve.
        actual = 1
    if desde == "inicio":
        actual = 1      # U47: «Volver a leer»; la página guardada no se toca hasta pasar página
    leido = progreso is not None and progreso.status is ReadingStatus.COMPLETED
    respuesta = templates.TemplateResponse(request, "lector.html", {
        "archivo": f, "numero": numero, "serie": serie, "total": total,
        "titulo_pestana": titulo_pestana(serie, numero),
        "pagina_actual": actual, "sentido": sentido,
        "origen_sentido": origen_sentido, "siguiente": siguiente,
        "legal_aceptado": legal_aceptado, "leido": leido,
    })
    respuesta.headers["Cache-Control"] = "no-store"
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    return respuesta


def _es_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request", "").lower() == "true"


@router.post("/{file_id}/leido", response_class=HTMLResponse)
async def marcar_leido_lector(
    request: Request, file_id: UUID,
    operacion: str = Form("marcar"),
    lista: str = Form(""),
    saga: str = Form(""),
    en: str = Form(""),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Marca o desmarca el número desde la tarjeta de fin (LECUX2).

    La escritura pasa por `services.lectura.marcar`; repetir no duplica el
    estado y deshacer conserva nota y puntuación.
    """
    f = await db.get(File, file_id)
    if f is None or f.issue_id is None:
        return HTMLResponse("Ese archivo no está disponible para leer.", status_code=404)
    numero = await db.get(Issue, f.issue_id)
    if numero is None:
        return HTMLResponse("Ese archivo no está vinculado a un número.", status_code=404)
    if operacion not in ("marcar", "deshacer"):
        return HTMLResponse("Operación no válida.", status_code=400)
    estado = ReadingStatus.COMPLETED if operacion == "marcar" else ReadingStatus.READING
    await marcar(db, numero.id, estado, series_id=numero.series_id)
    con_contexto = await _siguiente_con_contexto(db, file_id, lista, saga, en)
    if not _es_htmx(request):
        return RedirectResponse(f"/ui/leer/{f.id}{_consulta_de_contexto(con_contexto)}",
                                status_code=303)
    siguiente = con_contexto or await siguiente_numero(db, file_id)
    legal_aceptado = await is_acknowledged(db)
    return templates.TemplateResponse(request, "_lector_fin.html", {
        "archivo": f, "numero": numero, "serie": await db.get(Series, numero.series_id),
        "siguiente": siguiente, "legal_aceptado": legal_aceptado,
        "leido": operacion == "marcar",
    }, headers={"Cache-Control": "no-store"})


@router.post("/{file_id}/deseo", response_class=HTMLResponse,
             dependencies=[Depends(require_legal_acknowledgment)])
async def anadir_a_deseos(file_id: UUID, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    f = await db.get(File, file_id)
    if f is None or f.issue_id is None:
        return HTMLResponse("No se ha podido añadir el número.", status_code=404)
    issue = await db.get(Issue, f.issue_id)
    if issue is None:
        return HTMLResponse("No se ha podido añadir el número.", status_code=404)
    await WishlistService(db).add(series_id=issue.series_id)
    await db.commit()
    return HTMLResponse('<p class="aviso">Añadido a Deseados.</p>',
                        headers={"Cache-Control": "no-store"})


@router.get("/{file_id}/estado", response_class=JSONResponse)
async def estado(file_id: UUID, db: AsyncSession = Depends(get_db)) -> JSONResponse:
    f = await db.get(File, file_id)
    if f is None or f.issue_id is None or f.is_missing is True:
        return JSONResponse({"estado": "error", "motivo": "Ese archivo no está disponible."},
                            headers={"Cache-Control": "no-store"})
    if not es_rar_real(f):
        return JSONResponse({"estado": "listo", "motivo": ""},
                            headers={"Cache-Control": "no-store"})
    actual = await CACHE.preparar(f)
    return JSONResponse({"estado": actual.estado, "motivo": actual.motivo},
                        headers={"Cache-Control": "no-store"})


@router.get("/{file_id}/pagina/{n}", response_class=Response)
async def pagina_imagen(request: Request, file_id: UUID, n: str,
                        db: AsyncSession = Depends(get_db)) -> Response:
    try:
        numero = int(n)
    except (TypeError, ValueError):
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    try:
        recurso = await pagina(db, file_id, numero)
    except LectorError:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    respuesta = cached_image_response(
        request, recurso.datos, recurso.content_type, recurso.etag)
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    return respuesta


@router.post("/{file_id}/sentido", response_class=Response)
async def cambiar_sentido(file_id: UUID, sentido: str = Form(...),
                          db: AsyncSession = Depends(get_db)) -> Response:
    try:
        await guardar_sentido(db, file_id, sentido)
    except LectorError:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.post("/{file_id}/progreso", response_class=Response)
async def guardar(file_id: UUID, pagina: int = Form(...),
                  db: AsyncSession = Depends(get_db)) -> Response:
    try:
        await guardar_progreso(db, file_id, pagina)
    except LectorError:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
