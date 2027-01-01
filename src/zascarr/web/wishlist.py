"""
Router de la lista de deseos (D1) — /ui/wishlist.

Buscar una serie ya existente en la biblioteca y marcarla como deseada;
el ciclo de fondo (`_orchestrator_loop`, ver main.py) se encarga de
buscarla, descargarla e importarla solo. Esta pantalla solo refleja el
estado (`Wishlist.status`) — la lógica de negocio vive en WishlistService,
no aquí, mismo patrón que pendientes.py/ReviewService (B2).
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import quote, urlencode
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.models import Issue, Series, Wishlist, WishlistOrigin, WishlistStatus
from zascarr.services import quiero
from zascarr.services.apartados import agrupar
from zascarr.services.cadencia import proximo_intento, texto_de_proximo
from zascarr.services.candidatos import desserializar_candidato
from zascarr.services.causa_deseo import causa_de_motivo, cliente_de_descarga, motivo_visible
from zascarr.services.cola_busqueda import cupo_de_busqueda
from zascarr.services.estado_deseo import aspecto_de_deseo, dias_sin_terminar
from zascarr.services.idiomas import (
    OPCIONES_IDIOMA,
    etiqueta_idioma,
    idioma_declarado,
)
from zascarr.services.legal import is_acknowledged, require_legal_acknowledgment
from zascarr.services.orchestrator import (
    Orchestrator,
    crear_token_candidato,
    prowlarr_configurado,
    ultima_pasada,
    verificar_token_candidato,
)
from zascarr.services.primeros_pasos import hace_cuanto
from zascarr.services.transmission import TransmissionClient
from zascarr.services.wishlist import WishlistService
from zascarr.web import quiero as web_quiero
from zascarr.web.retorno import url_de_ficha_desde_deseos
from zascarr.web.routes import crear_templates

templates = crear_templates()

router = APIRouter(prefix="/ui/wishlist", tags=["ui"])

_MAX_CONSULTA = 200

_ESTADO_LABEL = {
    # «Buscando…» solo mientras se busca de verdad: un deseo que espera al ciclo (o al aviso legal,
    # que pausa las búsquedas) decía «Buscando…» bajo «búsquedas en pausa» (caso real, 2026-10-20).
    WishlistStatus.WANTED: "Por buscar",
    WishlistStatus.SEARCHING: "Buscando…",
    WishlistStatus.DOWNLOADING: "Descargando…",
    WishlistStatus.DOWNLOADED: "Descargado",  # terminó; espera al importador
    WishlistStatus.IMPORTED: "En tu biblioteca",
    WishlistStatus.FAILED: "Sin resultados",
    # D8: lo retiró la política (dejó de querer ese número), no falló nada. Se
    # etiqueta explícitamente en vez de dejar el valor crudo del enum.
    WishlistStatus.RETIRADO: "Retirado",
}

# Carga anticipada de las relaciones que _row() necesita, para no disparar
# lazy-load asíncrono (MissingGreenlet) al leer item.series/item.issue.series
# fuera de una llamada await explícita — mismo cuidado que enricher.py
# documenta para issue.credits.
_EAGER = (selectinload(Wishlist.series), selectinload(Wishlist.issue).selectinload(Issue.series))


#: BL-UX24: causas que piden algo a la persona; su explicación sale abierta. El resto, plegada.
_CAUSAS_QUE_PIDEN_ALGO = frozenset({"sin_configurar", "fallo", "elegir"})


def _row(item: Wishlist) -> dict:
    series = item.series or (item.issue.series if item.issue else None)
    referencia = ((getattr(series, "reference_name", None) or series.title)
                  if series else "?")
    numero = (item.issue.number_key or item.issue.issue_number) if item.issue else None
    if not numero and item.numero is not None:
        numero = item.numero
    if numero is not None and numero != "":
        referencia = f"{referencia} #{numero}"
    causa = causa_de_motivo(item.last_error)
    buscable = item.status in (WishlistStatus.WANTED, WishlistStatus.FAILED)
    secret = get_settings().secret_key
    candidatos_guardados = []
    if buscable:
        for indice, dato in enumerate(getattr(item, "candidates", None) or []):
            candidato = desserializar_candidato(dato)
            if candidato is None:
                continue
            candidatos_guardados.append({
                "c": candidato, "indice": indice,
                "formato": _formato_de(candidato.title),
                "idioma": etiqueta_idioma(idioma_declarado(candidato.title)),
                "token": crear_token_candidato(item.id, candidato, secret),
                "cliente": cliente_de_descarga(candidato.download_url),
            })
    return {
        "item": item,
        "referencia": referencia,
        "enlace_ficha": (url_de_ficha_desde_deseos(series.id)
                         if series is not None else None),
        "estado": _ESTADO_LABEL.get(item.status, item.status.value),
        "aspecto": aspecto_de_deseo(item.status),      # aspecto de `ui.chip`, no una clase CSS
        "puede_reintentar": item.status == WishlistStatus.FAILED,
        # D10: "Buscar ahora" solo tiene sentido en un estado accionable —
        # una vez descargando/en biblioteca, esto no es la herramienta
        # para tocarlo (no hay override manual de una descarga en curso).
        "puede_buscar_ahora": buscable,
        # Descargas manuales que no enlazan (p. ej. _Unsorted → especial): se
        # pueden dar por conseguidas a mano para no dejar el deseo colgado.
        "puede_marcar_conseguido": item.status == WishlistStatus.DOWNLOADING,
        # BL-QUIERO2 (R5): una descarga que no avanza se puede volver a buscar; no se cancela.
        "puede_volver_a_buscar": item.status == WishlistStatus.DOWNLOADING,
        # D9: motivo concreto de por qué esta fila no avanza (o avanzó
        # y ya no aplica) — escrito por el orquestador, nunca inventado
        # aquí. "Sin resultados" en el badge de estado ya no es lo único
        # que ve el coleccionista cuando algo se estanca.
        "motivo": motivo_visible(item.last_error),
        # UXA-13a (#1130): la causa clasificada y qué hacer; `None` si el motivo no se reconoce.
        "causa": causa,
        # BL-UX24: por buscar y con causa, una sola etiqueta con el detalle en un desplegable.
        "causa_plegable": buscable and causa is not None,
        "causa_abierta": causa is not None and causa.tipo in _CAUSAS_QUE_PIDEN_ALGO,
        # BL-CAND1: los candidatos de la última búsqueda, para enviar sin volver a buscar.
        "candidatos_guardados": candidatos_guardados,
        # BL-CAD1: cuándo le toca al ciclo. La fila no lo inventa: usa la misma
        # regla que `_elegibles`.
        "proximo_intento_texto": texto_de_proximo(
            proximo_intento(item, datetime.now(UTC),
                            cooldown_horas=get_settings().orchestrator_retry_cooldown_hours),
            datetime.now(UTC)),
        # BL-IDIOMA1: idioma de descarga elegido para este deseo y para el selector.
        "puede_cambiar_idioma": buscable,
        "idioma_actual": getattr(item, "language", None) or "",
        "idiomas": OPCIONES_IDIOMA,
        "idioma_texto": etiqueta_idioma(getattr(item, "language", None)),
    }


async def _get_row(db: AsyncSession, item_id) -> dict:
    item = (await db.execute(
        select(Wishlist).options(*_EAGER).where(Wishlist.id == item_id)
    )).scalar_one()
    return _row(item)


@router.get("", response_class=HTMLResponse)
async def index(
    request: Request, q: str = "", idioma: str = "", db: AsyncSession = Depends(get_db)
) -> HTMLResponse:
    # UATP-01b (#1199): la consulta viaja en la URL para recuperarla al volver (p. ej. tras
    # el aviso legal). Más de 200 caracteres se ignora, igual que el retorno legal.
    consulta = q.strip() if len(q) <= _MAX_CONSULTA else ""
    items = list((await db.execute(
        select(Wishlist)
        # D8: los items que la política retiró no son deseos activos, pero
        # tampoco se borran (dejan constancia). Se ocultan de la lista para que
        # pasar una serie larga a «ninguno» no llene la pantalla de filas
        # retiradas; siguen en la BD y en la API (`?status=retirado`).
        .where(Wishlist.status != WishlistStatus.RETIRADO)
        .options(*_EAGER)
        .order_by(Wishlist.priority.asc(), Wishlist.added_at.asc())
    )).scalars().all())
    rows = [_row(item) for item in items]
    # D9: el aviso legal pendiente es un estado GLOBAL del sistema (no de
    # una fila concreta) — se muestra como banner aparte, no se escribe
    # en Wishlist.last_error de cada item (ver services/orchestrator.py).
    aviso_legal_pendiente = not await is_acknowledged(db)
    if aviso_legal_pendiente:
        for row in rows:
            row["proximo_intento_texto"] = None  # U56: sin aviso legal no se busca nada
    settings = get_settings()
    prowlarr_incompleto = bool(
        getattr(settings, "prowlarr_enabled", False) and not prowlarr_configurado(settings))
    en_descarga = sum(
        1 for r in rows
        if r["item"].status in (WishlistStatus.DOWNLOADING, WishlistStatus.DOWNLOADED))
    idioma = idioma.strip().lower()[:10]
    series_list = (await WishlistService(db).search_series(consulta, idioma=idioma)
                   if consulta and idioma else
                   await WishlistService(db).search_series(consulta) if consulta else None)
    ahora = datetime.now(UTC)
    cooldown = settings.orchestrator_retry_cooldown_hours
    ultima_busqueda = max(
        (i.last_searched_at for i in items if i.last_searched_at), default=None)
    en_memoria = ultima_pasada()
    if en_memoria is not None and (ultima_busqueda is None or en_memoria > ultima_busqueda):
        ultima_busqueda = en_memoria
    proximos = [proximo_intento(i, ahora, cooldown_horas=cooldown) for i in items]
    proximos = [p for p in proximos if p is not None]
    proximo = min(proximos) if proximos else None
    cupo = settings.politica_busquedas_por_hora
    usadas = sum(
        1 for i in items
        if i.origen == WishlistOrigin.POLICY and i.last_searched_at
        and i.last_searched_at > ahora - timedelta(hours=1))
    resumen_ciclo = {
        "ultima": (f"{hace_cuanto(ultima_busqueda, ahora)}, "
                   f"{ultima_busqueda.astimezone().strftime('%H:%M')}"
                   if ultima_busqueda else "sin dato"),
        "proximo": texto_de_proximo(proximo, ahora) or "no hay deseos en espera",
        "cupo": ("desactivadas" if not cupo
                 else f"{cupo} por hora ({usadas} "
                      f"{'usada' if usadas == 1 else 'usadas'} en la última hora)"),
    }
    return templates.TemplateResponse(
        request, "wishlist.html", {
            "consulta": consulta,
            "idioma": idioma,
            "volver_legal": quote(
                "/ui/wishlist?" + urlencode(
                    {"q": consulta, **({"idioma": idioma} if idioma else {})})
                if consulta else "/ui/wishlist",
                safe=""),
            "series_list": series_list,
            "rows": rows,
            "max_lote": MAX_LOTE,
            "explica_tope": sum(r["puede_buscar_ahora"] for r in rows) > MAX_LOTE,
            "total": len(rows),
            "en_descarga": en_descarga,
            "aviso_legal_pendiente": aviso_legal_pendiente,
            "prowlarr_incompleto": prowlarr_incompleto,
            "resumen_ciclo": resumen_ciclo,
        }
    )


@router.get("/buscar-serie", response_class=HTMLResponse)
async def buscar_serie(
    request: Request, q: str = "", idioma: str = "", db: AsyncSession = Depends(get_db)
) -> HTMLResponse:
    idioma = idioma.strip().lower()[:10]
    series_list = (await WishlistService(db).search_series(q, idioma=idioma) if idioma
                   else await WishlistService(db).search_series(q))
    respuesta = templates.TemplateResponse(
        request, "_resultados_series_wishlist.html", {"series_list": series_list, "idioma": idioma}
    )
    # Reemplaza (no apila) la URL de la página con la consulta: recargar, un enlace y el
    # retorno del aviso legal la conservan sin llenar el historial de una entrada por tecla.
    consulta = q.strip()
    respuesta.headers["HX-Replace-Url"] = (
        "/ui/wishlist?" + urlencode({"q": consulta, **({"idioma": idioma} if idioma else {})})
        if consulta and len(q) <= _MAX_CONSULTA else "/ui/wishlist")
    return respuesta


@router.post(
    "/anadir", response_class=HTMLResponse, dependencies=[Depends(require_legal_acknowledgment)]
)
async def anadir(
    request: Request, series_id: UUID = Form(...), db: AsyncSession = Depends(get_db)
) -> HTMLResponse:
    try:
        item = await WishlistService(db).add(series_id=series_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    row = await _get_row(db, item.id)
    return templates.TemplateResponse(request, "_fila_wishlist.html", {"row": row})


# ── BL-QUIERO1: la misma pregunta que «Lo quiero» (R6) y elegir números (R5) ──────────────────

@router.get("/pedir", response_class=HTMLResponse)
async def pregunta_de_pedir(
    request: Request, series_id: UUID, db: AsyncSession = Depends(get_db)
) -> HTMLResponse:
    serie = await web_quiero.serie_de(db, series_id)
    if serie is None:
        return web_quiero.error(request, web_quiero.SERIE_AUSENTE)
    return await _pregunta(request, db, serie)


async def _pregunta(request: Request, db: AsyncSession, serie: Series, **extra) -> HTMLResponse:
    return await web_quiero.pregunta(
        request, db, await quiero.pregunta_para_serie(db, serie), titulo=serie.title,
        anio=serie.start_year, tradicion=serie.tradition, accion="/ui/wishlist/pedir",
        campos=[("series_id", str(serie.id))], buscar=False, **extra)


@router.post("/pedir", response_class=HTMLResponse,
             dependencies=[Depends(require_legal_acknowledgment)])
async def pedir(
    request: Request, series_id: UUID = Form(...), alcance: quiero.Alcance = Form(...),
    numero: str = Form(default="", max_length=20), db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Guarda lo elegido y NO busca: se buscará en los próximos turnos."""
    serie = await web_quiero.serie_de(db, series_id)
    if serie is None:
        return web_quiero.error(request, web_quiero.SERIE_AUSENTE)
    try:
        elegido = quiero.validar(await quiero.pregunta_para_serie(db, serie), alcance, numero)
    except quiero.PeticionNoValidaError as exc:
        return await _pregunta(request, db, serie, mensaje_error=str(exc), elegida=alcance.value,
                               numero=numero)
    return await web_quiero.pedir_y_responder(request, db, serie, alcance, elegido, buscar=False)


@router.post("/numeros-encontrados", response_class=HTMLResponse,
             dependencies=[Depends(require_legal_acknowledgment)])
async def numeros_encontrados(
    request: Request, series_id: UUID = Form(...), buscar: bool = Form(default=False),
    seguir: bool = Form(default=False), db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    serie = await web_quiero.serie_de(db, series_id)
    if serie is None:
        return web_quiero.error(request, web_quiero.SERIE_AUSENTE)
    return await web_quiero.numeros(request, db, serie, buscar=buscar, seguir=seguir)


@router.post("/pedir-numeros", response_class=HTMLResponse,
             dependencies=[Depends(require_legal_acknowledgment)])
async def pedir_numeros(
    request: Request, series_id: UUID = Form(...), numeros: list[str] = Form(default=[]),
    buscar: bool = Form(default=False), seguir: bool = Form(default=False),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    serie = await web_quiero.serie_de(db, series_id)
    if serie is None:
        return web_quiero.error(request, web_quiero.SERIE_AUSENTE)
    try:
        marcados = [quiero.validar_numero(n) for n in numeros]
        pedido = await quiero.pedir_numeros(db, serie, marcados, seguir=seguir)
    except quiero.PeticionNoValidaError as exc:
        return web_quiero.error_en_la_lista(request, series_id, str(exc))
    return await web_quiero.responder(request, db, pedido, series_id, buscar=buscar)


@router.get("/progreso", response_class=HTMLResponse)
async def progreso(request: Request, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """Cola/progreso de los deseos en descarga (hueco del benchmark 2026-11-16).

    Una sola consulta a Transmission por refresco (no una por fila); aMule no
    expone progreso por su web, así que se indica como tal. Solo incluye deseos
    en DOWNLOADING/DOWNLOADED: el resto de la pantalla no se duplica.
    """
    items = list((await db.execute(
        select(Wishlist)
        .where(Wishlist.status.in_([WishlistStatus.DOWNLOADING,
                                    WishlistStatus.DOWNLOADED]))
        .options(*_EAGER)
        .order_by(Wishlist.added_at.asc())
    )).scalars().all())
    if not items:
        return HTMLResponse("")

    settings = get_settings()
    torrents: dict[str, dict] = {}
    hay_transmission = any(
        (i.download_backend or "") == "transmission" and i.download_ref for i in items)
    if hay_transmission and getattr(settings, "transmission_enabled", False):
        try:
            torrents = {
                str(t.get("hashString", "")).lower(): t
                for t in await TransmissionClient().list_torrents()
                if t.get("hashString")
            }
        except Exception:
            # Sin acceso al cliente se sigue mostrando el deseo como «en cola».
            torrents = {}

    filas = []
    for item in items:
        row = _row(item)
        backend = (item.download_backend or "").lower()
        pct: int | None = None
        dias: int | None = None
        detalle = "Descargando…"
        if backend == "transmission" and item.download_ref:
            torrent = torrents.get(str(item.download_ref).lower())
            if torrent is not None:
                pct = round(float(torrent.get("percentDone") or 0) * 100)
                detalle = "Completado, pendiente de importar" if pct >= 100 else "Transmission"
                if pct < 100:
                    dias = dias_sin_terminar(item.last_searched_at, datetime.now(UTC))
            else:
                detalle = "Transmission (no está en la lista del cliente)"
        elif backend == "amule":
            detalle = "aMule (sin progreso por aquí)"
        filas.append({
            "item_id": item.id,
            "referencia": row["referencia"],
            "backend": backend,
            "pct": pct,
            "detalle": detalle,
            "dias": dias,
        })
    return templates.TemplateResponse(
        request, "_progreso_wishlist.html", {"filas": filas})


@router.post("/{item_id}/marcar-conseguido", response_class=HTMLResponse)
async def marcar_conseguido(item_id: UUID, request: Request,
                            db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """Cierra un deseo que ya está en la biblioteca aunque el importador no lo
    haya ligado (p. ej. quedó en _Unsorted y luego se guardó como especial)."""
    try:
        await WishlistService(db).marcar_conseguido(item_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    row = await _get_row(db, item_id)
    return templates.TemplateResponse(request, "_fila_wishlist.html", {"row": row})


@router.post("/{item_id}/quitar", response_class=HTMLResponse)
async def quitar(item_id: UUID, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    try:
        await WishlistService(db).remove(item_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return HTMLResponse("")


@router.post(
    "/{item_id}/reintentar",
    response_class=HTMLResponse,
    dependencies=[Depends(require_legal_acknowledgment)],
)
async def reintentar(
    item_id: UUID, request: Request, db: AsyncSession = Depends(get_db)
) -> HTMLResponse:
    try:
        await WishlistService(db).retry(item_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    row = await _get_row(db, item_id)
    return templates.TemplateResponse(request, "_fila_wishlist.html", {"row": row})


# ── D10: búsqueda manual con confirmación explícita ──────────────────────────
# "Buscar ahora" muestra los candidatos reales (fuente/tamaño/formato) SIN
# tocar Transmission/aMule; solo al confirmar UNO concreto se envía.
#
# Hallazgo de revisión (2026-09-26): la primera versión reenviaba los
# campos del candidato en claro (título, download_url...) en campos
# ocultos, y el servidor los recogía sin comprobar que vinieran de verdad
# de una búsqueda hecha para este item — un formulario manipulado podía
# colar cualquier URL. Ahora el formulario solo reenvía un token firmado
# por el servidor (crear_token_candidato/verificar_token_candidato,
# services/orchestrator.py) que liga el candidato al item_id y caduca a
# los 10 minutos; los datos nunca vuelven a viajar sueltos.

def _formato_de(titulo: str) -> str:
    t = titulo.lower()
    if ".cbz" in t:
        return "CBZ"
    if ".cbr" in t:
        return "CBR"
    return "?"


@router.post("/{item_id}/idioma", response_class=HTMLResponse)
async def cambiar_idioma(
    item_id: UUID, request: Request, idioma: str = Form(default=""),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """BL-IDIOMA1: elige el idioma de descarga de un deseo; no busca ni envía nada."""
    try:
        await WishlistService(db).set_language(item_id, idioma or None)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    row = await _get_row(db, item_id)
    if row["proximo_intento_texto"] and not await is_acknowledged(db):
        row["proximo_intento_texto"] = None      # U56: esta ruta no exige el aviso legal
    return templates.TemplateResponse(request, "_fila_wishlist.html", {"row": row})


@router.post("/{item_id}/buscar-ahora", response_class=HTMLResponse)
async def buscar_ahora(
    item_id: UUID, request: Request, db: AsyncSession = Depends(get_db)
) -> HTMLResponse:
    async with cupo_de_busqueda():
        # BL-COLA1: la puerta legal consulta BD; va DESPUÉS del turno para no abrir
        # 18 conexiones mientras las búsquedas esperan.
        await require_legal_acknowledgment(request, db)
        item = await db.get(Wishlist, item_id)
        if not item:
            raise HTTPException(status_code=404, detail="Item no encontrado")
        orquestador = Orchestrator(db)
        resultado = await orquestador.preview_candidates(item)
        return templates.TemplateResponse(
            request, "_candidatos_wishlist.html",
            _panel_de_candidatos(item_id, item, resultado,
                                 orquestador.apartados.get(item.id, [])))


def _panel_de_candidatos(item_id: UUID, item: Wishlist, resultado: list | None,
                         apartados: list) -> dict:
    """Contexto de la lista de «Buscar ahora», igual para una fila y para la tanda.

    No usa `_row()`: `item` viene de `db.get` SIN las relaciones precargadas y acceder a
    `item.series` en async lanza MissingGreenlet (500 real 2026-11-17).
    """
    secret = get_settings().secret_key

    def fila(candidato, indice: int, apartado=None) -> dict:
        return {"c": candidato, "indice": indice, "formato": _formato_de(candidato.title),
                "idioma": etiqueta_idioma(idioma_declarado(candidato.title)),
                "token": crear_token_candidato(item_id, candidato, secret),
                "cliente": cliente_de_descarga(candidato.download_url), "apartado": apartado}

    filas = [fila(c, i) for i, c in enumerate(resultado or [])]
    grupos, indice = [], len(filas)
    for grupo in agrupar(apartados):
        suyas = [fila(c, indice + i, grupo.motivo) for i, c in enumerate(grupo.visibles)]
        indice += len(suyas)
        grupos.append({"titulo": grupo.titulo, "total": grupo.total, "resto": grupo.resto,
                       "filas": suyas})
    # BL-QUIERO2: aunque la búsqueda no termine (el foro pidió esperar), lo apartado se enseña.
    no_se_pudo_buscar = resultado is None and not grupos
    sin_candidatos = not resultado and not no_se_pudo_buscar
    return {
        "item_id": item_id,
        # Para la etiqueta basta la consulta guardada.
        "item_titulo": (item.search_query or "").strip(),
        "candidatos": filas,
        "grupos": grupos,
        "total_apartados": sum(g["total"] for g in grupos),
        "no_se_pudo_buscar": no_se_pudo_buscar,
        "sin_candidatos": sin_candidatos,
        "motivo": motivo_visible(item.last_error) if sin_candidatos else None,
    }


#: Tope de deseos por tanda: cada búsqueda puede tardar hasta ~2 min (foro/cortesía).
MAX_LOTE = 8


def _resultado_lote(request: Request, mensaje: str, parciales: list[str]):
    """Aviso de la tanda + parciales de candidatos en OOB (sin tocar el estado del deseo)."""
    return templates.TemplateResponse(request, "_resultado_lote.html", {
        "mensaje": mensaje,
        "parciales": "".join(parciales),
    })


@router.post("/buscar-lote", response_class=HTMLResponse)
async def buscar_lote(
    request: Request,
    item_id: list[UUID] = Form(default=[]),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Busca varios deseos en secuencia y devuelve cada panel de candidatos en OOB.

    No usa `_row()`: los items vienen de `db.get` sin relaciones precargadas y tocar
    `item.series`/`item.issue` lanzaría MissingGreenlet (regresión 2026-11-17). El panel se
    renderiza con `templates.env.get_template(...).render(...)` para poder incrustarlo en la
    respuesta OOB conservando el mismo parcial que «Buscar ahora». No cambia el estado del
    deseo ni envía nada a los clientes de descarga.
    """
    async with cupo_de_busqueda():
        await require_legal_acknowledgment(request, db)
        ids = list(dict.fromkeys(item_id))
        if not ids:
            return _resultado_lote(request, "No has seleccionado ningún deseo.", [])
        if len(ids) > MAX_LOTE:
            return _resultado_lote(
                request,
                f"Has seleccionado {len(ids)} deseos; el máximo por tanda es {MAX_LOTE}. "
                "Marca menos y vuelve a intentarlo.", [])
        orquestador = Orchestrator(db)
        parciales: list[str] = []
        buscados = 0
        saltados = 0
        plantilla = templates.env.get_template("_candidatos_wishlist.html")
        for ident in ids:
            item = await db.get(Wishlist, ident)
            if item is None:
                saltados += 1
                continue
            resultado = await orquestador.preview_candidates(item)
            parcial = plantilla.render(**_panel_de_candidatos(
                ident, item, resultado, orquestador.apartados.get(item.id, [])))
            # El root del parcial ya tiene el id vivo: se le añade el swap OOB para que htmx
            # sustituya ESE panel y no todo el contenedor del lote.
            parcial = parcial.replace(
                f'<div class="candidatos-wishlist" id="candidatos-{ident}">',
                f'<div class="candidatos-wishlist" id="candidatos-{ident}" '
                f'hx-swap-oob="outerHTML:#candidatos-{ident}">', 1)
            parciales.append(parcial)
            buscados += 1
        mensaje = (f"Se buscaron {buscados} deseo{'s' if buscados != 1 else ''}; "
                   "cada resultado está en su fila.")
        if saltados:
            mensaje += f" {saltados} ya no estaban en la lista."
        return _resultado_lote(request, mensaje, parciales)


@router.post("/{item_id}/cancelar-busqueda", response_class=HTMLResponse)
async def cancelar_busqueda(item_id: UUID) -> HTMLResponse:
    """D10: cancelar no deja nada a medias — no se tocó Transmission/aMule
    al listar candidatos, así que "cancelar" es solo cerrar el panel."""
    return HTMLResponse("")


# UXA-13b (#1254): el botón «Dejar de esperar» aborta la petición htmx, pero el handler
# del servidor sigue (uvicorn 0.54.0 no cancela la tarea al desconectar el cliente). El aviso
# dice qué sigue en curso, que no se ha enviado nada al cliente de descargas y que los
# candidatos del preview no se guardan. No hay cancelación cooperativa en el servidor.
@router.get("/aviso-cancelado", response_class=HTMLResponse)
async def aviso_cancelado(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "_aviso_cancelado.html", {"alcance": "busqueda"})


@router.get("/aviso-cancelado-lote", response_class=HTMLResponse)
async def aviso_cancelado_lote(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "_aviso_cancelado.html", {"alcance": "lote"})


@router.post("/{item_id}/enviar-candidato", response_class=HTMLResponse,
             dependencies=[Depends(require_legal_acknowledgment)])
async def enviar_candidato(
    item_id: UUID, request: Request, db: AsyncSession = Depends(get_db),
    token: str = Form(...), indice: int = Form(0),
) -> HTMLResponse:
    item = await db.get(Wishlist, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Item no encontrado")
    candidato = verificar_token_candidato(token, item_id, get_settings().secret_key)
    if candidato is None:
        # Token inválido, de otro item, manipulado o caducado — nunca se
        # reconstruye el candidato a partir de datos sueltos del formulario.
        raise HTTPException(
            status_code=400, detail="Candidato no válido o caducado — vuelve a buscar"
        )
    exito = await Orchestrator(db).send_manual_candidate(item, candidato)
    # Se actualiza SOLO el estado de la fila (OOB) y el candidato pulsado: el resto de
    # candidatos del preview sigue visible para enviar varios sin repetir la búsqueda.
    row = await _get_row(db, item_id)
    return templates.TemplateResponse(request, "_candidato_enviado.html", {
        "row": row,
        "item_id": item_id,
        "indice": indice,
        "titulo": candidato.title,
        "token": token,
        "exito": exito,
    })
