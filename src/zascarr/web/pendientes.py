"""
Router de la bandeja de pendientes (B2) — /ui/pendientes.

Archivos que el importer no supo clasificar (viven en _Unsorted/, ver
ReviewService). Cada acción es un endpoint HTMX que devuelve el
fragmento HTML que reemplaza la tarjeta o los resultados de búsqueda;
la lógica de negocio vive en ReviewService, no aquí.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.core.matcher import normalize_title
from zascarr.core.numero_para_revisar import numero_para_revisar
from zascarr.database import get_db
from zascarr.models import EDITION_KIND_A_FORMAT, File, IssueFormat, Series
from zascarr.services import registro_biblioteca, series_que_faltan
from zascarr.services.asignacion import (
    EstadoResultado,
    PreviaAsignacion,
    Resultado,
    previsualizar_asignacion,
    servicio_por_defecto,
)
from zascarr.services.borradores_revision import BorradoresRevision
from zascarr.services.especiales import EspecialesService, EspecialSinNumeroError
from zascarr.services.obras_autoconclusivas import (
    ObraAutoconclusivaError,
    crear_obra_autoconclusiva,
)
from zascarr.services.portada_numero import puede_tener_previa, ruta_previa_de_archivo
from zascarr.services.review import (
    MOTIVO_COLISION_EDICION,
    ClavePendiente,
    ReviewService,
    sugerencia_fiable,
)
from zascarr.services.revision_carpetas import (
    LIMITE_MAXIMO,
    RespuestaCarpetas,
    RevisionCarpetas,
    Suelto,
    clave_de_grupo,
)
from zascarr.services.runtime_settings import RuntimeSettingsService
from zascarr.services.sugerencia_carpeta import SugerenciaCarpeta, sugerencias_por_carpeta
from zascarr.services.vinculacion_en_sitio import vinculables, vincular_en_sitio
from zascarr.utils.cover import cached_image_response
from zascarr.utils.naming import parse_comic_filename
from zascarr.web.contexto_carpetas import ORIGEN_FALTAN, RUTA_FALTAN, ContextoCarpetas
from zascarr.web.library import _TRADICION_LABEL
from zascarr.web.routes import crear_templates


def _miles(n: int) -> str:
    """Formato de la vista: punto para los miles (1.322), no coma."""
    return f"{n:,}".replace(",", ".")


templates = crear_templates()
templates.env.filters["miles"] = _miles
#: BL-UX1: «Es un tomo único» ofrece todas las tradiciones, con las etiquetas de la Biblioteca.
templates.env.globals["tradiciones"] = [(t.value, n) for t, n in _TRADICION_LABEL.items()]
logger = structlog.get_logger()

router = APIRouter(prefix="/ui/pendientes", tags=["ui"])


def _detected_label(filename: str) -> str:
    parsed = parse_comic_filename(filename)
    if not parsed.series:
        return "Sin detectar"
    numero = numero_para_revisar(filename, parsed).numero
    return f"{parsed.series} #{numero}" if numero else parsed.series


def _suggestion(file: File, por_carpeta: SugerenciaCarpeta | None = None) -> dict | None:
    """B12: mejor candidato guardado por el matcher (naming.py SÍ extrajo
    título+número pero no hubo serie que igualara con confianza) — se
    ofrece como sugerencia de un clic, nunca como autoasignación. El
    número de issue se prefilla del propio nombre de archivo cuando el
    parser lo detectó; si no, el coleccionista lo escribe a mano igual
    que en una búsqueda manual."""
    numero = numero_para_revisar(file.file_name, parse_comic_filename(file.file_name)).numero or ""
    if por_carpeta is not None:
        # BL-PARSE3 R3: la carpeta manda sobre el candidato del matcher, con su motivo.
        return {
            "series_id": str(por_carpeta.series_id),
            "title": por_carpeta.title,
            "start_year": por_carpeta.start_year,
            "score_pct": None,
            "por_carpeta": por_carpeta.hermanos,
            "issue_number": numero,
        }
    candidatos = (file.metadata_ or {}).get("candidates") or []
    if not candidatos:
        return None
    mejor = candidatos[0]
    return {
        "series_id": mejor["series_id"],
        "title": mejor["title"],
        "start_year": mejor.get("start_year"),
        "score_pct": round(mejor["score"] * 100),
        "issue_number": numero,
    }


_SIN_COMPROBAR = object()


def _uuid_o_none(valor: object) -> UUID | None:
    try:
        return UUID(str(valor))
    except ValueError:
        return None


async def _candidatas_vigentes(db: AsyncSession, archivos: list[File]) -> dict[UUID, dict | None]:
    """La sugerencia guardada de cada archivo, comprobada contra las series que existen AHORA.

    `metadata.candidates` se guarda al importar y no se actualiza: si la serie se borró y se volvió
    a crear (otro id), la tarjeta ofrecía un id que ya no existe y el botón fallaba (#1151). La
    candidata que sigue existiendo se deja tal cual; si no, sirve la ÚNICA serie actual con el mismo
    título normalizado (y el mismo año, si la candidata lo traía). Sin una clara, ninguna.
    Solo lectura: una consulta por página y otra si hay ids obsoletos."""
    guardadas = {f.id: s for f in archivos if (s := _suggestion(f)) is not None}
    ids = {u for s in guardadas.values() if (u := _uuid_o_none(s["series_id"])) is not None}
    if not guardadas:
        return {}
    existentes = set((await db.execute(
        select(Series.id).where(Series.id.in_(ids)))).scalars().all()) if ids else set()
    obsoletas = {k: s for k, s in guardadas.items()
                 if _uuid_o_none(s["series_id"]) not in existentes}
    if not obsoletas:
        return guardadas
    actuales = (await db.execute(
        select(Series.id, Series.title, Series.title_norm, Series.start_year)
        .where(Series.title_norm.in_({normalize_title(s["title"]) for s in obsoletas.values()}))
    )).all()
    vigentes: dict[UUID, dict | None] = dict(guardadas)
    for clave, s in obsoletas.items():
        iguales = [a for a in actuales if a.title_norm == normalize_title(s["title"])
                   and (s["start_year"] is None or a.start_year == s["start_year"])]
        vigentes[clave] = ({**s, "series_id": str(iguales[0].id), "title": iguales[0].title,
                            "start_year": iguales[0].start_year} if len(iguales) == 1 else None)
    return vigentes


def _puede_vincular(f: File) -> bool:
    """Vincular solo donde puede funcionar: en la biblioteca, sin _Unsorted y sin pack."""
    try:
        return ("_Unsorted" not in Path(f.file_path).parts
                and not parse_comic_filename(f.file_name).is_pack)
    except (OSError, ValueError):
        return False


async def _cards(db: AsyncSession, archivos: list[File]) -> list[dict]:
    """Las tarjetas de una página, con la sugerencia por la carpeta (una consulta, BL-PARSE3) y,
    en las fiables, si la publicación se puede vincular (otra, BL-UX10)."""
    por_carpeta = await sugerencias_por_carpeta(db, archivos)
    vigentes = await _candidatas_vigentes(db, archivos)
    cards = [_card(f, por_carpeta.get(f.id), vigentes.get(f.id)) for f in archivos]
    pedidos = {}
    for c in cards:
        s = c["suggestion"]
        if c["propuesta"] == "organizar" and c["puede_vincular"] and s["issue_number"]:
            edicion = parse_comic_filename(c["file"].file_name).edition_kind
            pedidos[c["file"].id] = (
                UUID(str(s["series_id"])), str(s["issue_number"]),
                EDITION_KIND_A_FORMAT.get(edicion, IssueFormat.SINGLE_ISSUE))
    listos = await vinculables(db, pedidos)
    for c in cards:
        if c["file"].id in listos:
            c["propuesta"] = "vincular"
    return cards


async def _card_sola(db: AsyncSession, f: File, accion: str) -> dict:
    """La tarjeta que se repinta sola (tras un error) conserva su sugerencia por la carpeta, y
    abre «Otras opciones» si la `accion` que falló no era la propuesta (BL-UX10 R2)."""
    card = (await _cards(db, [f]))[0]
    return {**card, "abrir": card["propuesta"] != accion}


def _card(f: File, por_carpeta: SugerenciaCarpeta | None = None,
          vigente: dict | None | object = _SIN_COMPROBAR) -> dict:
    """`vigente` es la sugerencia guardada ya comprobada (`_candidatas_vigentes`); la carpeta manda
    sobre ella. Sin sugerencia que enseñar, la tarjeta no propone organizar."""
    sugerencia = (_suggestion(f, por_carpeta)
                  if por_carpeta is not None or vigente is _SIN_COMPROBAR else vigente)
    fiable = por_carpeta is not None or (sugerencia is not None and sugerencia_fiable(f))
    return {
        # BL-UX10 R1: la única acción que la tarjeta pone delante.
        "propuesta": "organizar" if fiable else "buscar",
        "file": f,
        "detected": _detected_label(f.file_name),
        # BL-INT7b-4: el número no sale de la lectura de siempre; la tarjeta pide comprobarlo.
        "numero_recuperado": numero_para_revisar(
            f.file_name, parse_comic_filename(f.file_name)).recuperado,
        "formato": ((f.file_format.value.upper()
                     if getattr(f, "file_format", None) is not None else
                     Path(f.file_name).suffix.lstrip(".").upper()) or "?"),
        "suggestion": sugerencia,
        "puede_vincular": _puede_vincular(f),
        # BL-ALTA1: la carpeta (grupo) del archivo, para «Buscar edición en las fuentes».
        "clave_carpeta": clave_de_grupo(f.file_path),
        # U12 + BL-PORT8: el predicado no hace E/S; un RAR cuenta si el lector está encendido.
        "con_portada": puede_tener_previa(
            f.file_path, (f.metadata_ or {}).get("formato_contenido"),
            lector_rar=get_settings().lector_rar_enabled),
        # B15: motivo de por qué este archivo sigue en revisión (p.ej. un
        # número compartido entre ediciones rechazado en una asignación).
        "motivo": (f.metadata_ or {}).get("review_motivo"),
    }


async def contar_carpetas(db: AsyncSession) -> int:
    """Cuántas carpetas ÚTILES tienen pendientes, con la MISMA definición que la pantalla de
    carpetas (`RevisionCarpetas`). Los grupos sin contexto son sueltos y no cuentan como
    carpeta. `limite=1` evita materializar la página."""
    return (await RevisionCarpetas(db).carpetas(limite=1)).totales.carpetas_utiles


#: Tamaños de página que la vista ofrece. El valor por defecto sigue siendo 50 de U12.
TAMANOS_DE_PAGINA = (25, 50)


def _enlace(parametro: str, clave: ClavePendiente, *, solo_sugerencia: bool = False,
            tamano: int = 50) -> str:
    parametros = {parametro: clave.a_texto()}
    if solo_sugerencia:
        parametros["solo_sugerencia"] = "1"
    if tamano != 50:
        parametros["tamano"] = str(tamano)
    return f"/ui/pendientes?{urlencode(parametros)}"


def _url_inicio(*, solo_sugerencia: bool, tamano: int,
                despues: str = "", antes: str = "") -> str:
    parametros = {}
    if despues:
        parametros["despues"] = despues
    elif antes:
        parametros["antes"] = antes
    if solo_sugerencia:
        parametros["solo_sugerencia"] = "1"
    if tamano != 50:
        parametros["tamano"] = str(tamano)
    return "/ui/pendientes" + (f"?{urlencode(parametros)}" if parametros else "")


def _enlace_sueltos(parametro: str, clave: ClavePendiente) -> str:
    return f"/ui/pendientes/sueltos?{urlencode({parametro: clave.a_texto()})}"


def _card_suelto(s: Suelto) -> dict:
    """La tarjeta de U13b: el parser del nombre se comparte con la tarjeta existente."""
    return {"s": s, "detectado": _detected_label(s.nombre)}


def _rango(desde: int, hasta: int, total: int) -> dict:
    """«Mostrando X–Y de N»: una sola construcción para la página y para el refresco."""
    return {"desde": desde, "hasta": hasta, "total": total}


def _clave_de_cola(texto: str) -> ClavePendiente | None:
    """El cursor de «Por revisar» lleva grupo; sin él (dirección antigua o de sueltos) no vale."""
    clave = ClavePendiente.desde_texto(texto)
    return clave if clave and clave.grupo is not None else None


@router.get("", response_class=HTMLResponse)
async def index(
    request: Request,
    despues: str = Query(default=""),
    antes: str = Query(default=""),
    solo_sugerencia: bool = Query(default=False),
    tamano: int = Query(default=50),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """La cola de pendientes, por cursor (U12). `despues` / `antes` son claves
    `imported_at|id`; una que no vale, o las dos a la vez, dan la primera página: una URL
    manipulada o vieja nunca es un error."""
    k_despues, k_antes = _clave_de_cola(despues), _clave_de_cola(antes)
    if k_despues and k_antes:
        k_despues = k_antes = None
    limite = tamano if tamano in TAMANOS_DE_PAGINA else 50
    pagina = await ReviewService(db).pagina_de_pendientes(
        despues=k_despues, antes=k_antes, limite=limite,
        solo_sugerencia=solo_sugerencia)
    # U26: el filtro vacío explica cuántos hay en total. Es una sola consulta y solo aparece
    # en ese caso; no se paga en la lista normal.
    total_todos = None
    if not pagina.archivos and solo_sugerencia:
        total_todos = await ReviewService(db).count_pending()
    # U48: una cola vacía no significa «todo clasificado» si aún no se ha registrado nada.
    sin_registrar = (not pagina.archivos and not solo_sugerencia
                     and not await ReviewService(db).hay_archivos())
    contexto: dict = {
        "cards": await _cards(db, pagina.archivos),
        "rango": _rango(pagina.desde, pagina.hasta, pagina.total),
        "solo_sugerencia": solo_sugerencia,
        "total_todos": total_todos, "sin_registrar": sin_registrar,
        "tamano": limite,
        "url_solo": _url_inicio(solo_sugerencia=True, tamano=limite),
        "url_todos": _url_inicio(solo_sugerencia=False, tamano=limite),
        "url_tamano": {
            n: _url_inicio(
                solo_sugerencia=solo_sugerencia, tamano=n,
                despues=(k_despues.a_texto() if k_despues else ""),
                antes=(k_antes.a_texto() if k_antes else ""))
            for n in TAMANOS_DE_PAGINA},
        "siguiente": None, "anterior": None, "inicio": None, "primero": None, "ultimo": None}
    if pagina.archivos:
        primero = ClavePendiente.de(pagina.archivos[0])
        ultimo = ClavePendiente.de(pagina.archivos[-1])
        contexto.update(
            primero=primero.a_texto(), ultimo=ultimo.a_texto(),
            siguiente=(_enlace("despues", ultimo, solo_sugerencia=solo_sugerencia, tamano=limite)
                       if pagina.hay_siguiente else None),
            anterior=(_enlace("antes", primero, solo_sugerencia=solo_sugerencia, tamano=limite)
                      if pagina.hay_anterior else None),
            inicio=(_url_inicio(solo_sugerencia=solo_sugerencia, tamano=limite)
                    if pagina.hay_anterior else None))
    resp = templates.TemplateResponse(request, "pendientes.html", contexto)
    resp.headers["Cache-Control"] = "no-store"      # la cola cambia con cada tarjeta resuelta
    return resp


@router.get("/carpetas/recuento", response_class=HTMLResponse)
async def recuento_de_carpetas(
    request: Request, db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """La acción principal de la bandeja, que la lista pide DESPUÉS de pintarse.

    Contar carpetas agrupa todos los pendientes en memoria (medido: ~100 ms con 1.322, frente a
    ~13 ms de toda la lista), así que no bloquea la carga de la bandeja. Con cero carpetas, el
    principal pasa a ser la cola de sueltos: para eso solo hace falta el total de pendientes
    (una consulta barata), no materializar los grupos. Si falla, responde 204 y la lista se
    queda con sus dos enlaces neutros: el recuento es una mejora, no puede romper la bandeja."""
    try:
        n = await contar_carpetas(db)
    except Exception as exc:  # noqa: BLE001 — no debe afectar a la bandeja
        logger.warning("pendientes.recuento_de_carpetas_fallo", error=type(exc).__name__)
        return HTMLResponse(status_code=204)
    contexto = {"carpetas": n, "sueltos": None}
    if not n:
        try:
            total = await ReviewService(db).count_pending()
        except Exception as exc:  # noqa: BLE001
            logger.warning("pendientes.recuento_de_sueltos_fallo", error=type(exc).__name__)
            return HTMLResponse(status_code=204)
        if not total:
            return HTMLResponse(status_code=204)
        contexto = {"carpetas": 0, "sueltos": total}
    resp = templates.TemplateResponse(request, "_pendientes_carpetas_enlace.html", contexto)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@router.get("/rango", response_class=HTMLResponse)
async def rango(
    request: Request,
    primero: str = Query(default=""),
    ultimo: str = Query(default=""),
    solo_sugerencia: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """«Mostrando X–Y de N» recalculado sobre el conjunto ACTUAL, para refrescar tras
    resolver una tarjeta sin recargar. `primero` y `ultimo` son las claves de los extremos
    de la página que se ve. Solo lectura."""
    k1, k2 = _clave_de_cola(primero), _clave_de_cola(ultimo)
    if k1 is None or k2 is None:
        return HTMLResponse(status_code=204)        # htmx no intercambia un 204
    servicio = ReviewService(db)
    total = await servicio.count_pending(solo_sugerencia=solo_sugerencia)
    delante = await servicio.contar_antes_de(k1, solo_sugerencia=solo_sugerencia)
    quedan = await servicio.contar_entre(k1, k2, solo_sugerencia=solo_sugerencia)
    # Una página vaciada no tiene rango: ni «desde» ni «hasta» (no «0–50»).
    r = _rango(delante + 1, delante + quedan, total) if quedan else _rango(0, 0, total)
    resp = templates.TemplateResponse(request, "_pendientes_rango.html", {"rango": r})
    resp.headers["Cache-Control"] = "no-store"
    return resp


#: Grupos por página en la vista HTML (el JSON admite hasta `LIMITE_MAXIMO`): una página corta se
#: pinta rápido en la Pi y se revisa con calma.
GRUPOS_POR_PAGINA = 50
_MARCADOR_ADOPCION = "_library_adoption_done"

#: Estados del selector de la vista (BL-FILT1, #397); "todas" y "" son «sin restricción».
_ESTADOS_DE_CARPETA = ("", "todas", "sin_serie", "serie_sugerida", "mixto")

AVISO_ESTADO_INVALIDO = "El estado de la carpeta no es válido; se muestran todos los estados."
AVISO_NOMBRE_CONTROLES = "La búsqueda tenía caracteres no válidos; se han quitado."
AVISO_NOMBRE_LARGO = (
    "La búsqueda era demasiado larga; se han usado los primeros 200 caracteres."
)
AVISO_NOMBRE_SIN_PALABRAS = (
    "El texto no contiene palabras que buscar; no se aplica el filtro de nombre."
)


def _filtros_de_url(nombre: str, estado: str, por_confirmar: str, en_conflicto: str) -> dict:
    """Normaliza los parámetros del filtro; NUNCA lanza ni devuelve 422 (spec §3.2).

    Se conservan los valores válidos y se explican los descartados. Las marcas solo se
    activan con `1` (el control no emite otro valor y no es editable por la persona, así
    que no lleva aviso). Un nombre que normaliza a vacío no restringe pero deja el filtro
    activo para el recuento y el estado vacío."""
    avisos: list[str] = []
    bruto = nombre or ""
    if any(ord(c) < 32 or ord(c) == 127 for c in bruto):
        bruto = "".join(c for c in bruto if ord(c) >= 32 and ord(c) != 127)
        avisos.append(AVISO_NOMBRE_CONTROLES)
    texto = bruto.strip()
    if len(texto) > 200:
        texto = texto[:200]
        avisos.append(AVISO_NOMBRE_LARGO)
    estado_limpio = (estado or "").strip()
    if estado_limpio not in _ESTADOS_DE_CARPETA:
        avisos.append(AVISO_ESTADO_INVALIDO)
        estado_limpio = ""
    if estado_limpio == "todas":
        estado_limpio = ""
    marcas = {
        "por_confirmar": "1" if por_confirmar == "1" else "",
        "en_conflicto": "1" if en_conflicto == "1" else "",
    }
    if texto and not normalize_title(texto):
        avisos.append(AVISO_NOMBRE_SIN_PALABRAS)
    return {
        "nombre": texto, "estado": estado_limpio, **marcas,
        "avisos": avisos,
        "activo": bool(texto or estado_limpio or marcas["por_confirmar"] or marcas["en_conflicto"]),
    }


def _url_de_carpetas(*, limite: int, serie: str, filtros: dict,
                     desplazamiento: int | None = None) -> str:
    """URL canónica de §3.3: orden `limite, serie, nombre, estado, por_confirmar,
    en_conflicto, desplazamiento`; valores vacíos fuera y `desplazamiento` solo si no es 0.

    Sin filtro, la cadena es **idéntica** a la de antes de esta historia (criterio 6)."""
    valores: dict[str, str] = {"limite": str(limite)}
    if serie:
        valores["serie"] = serie
    for clave in ("nombre", "estado", "por_confirmar", "en_conflicto"):
        if filtros.get(clave):
            valores[clave] = str(filtros[clave])
    if desplazamiento:
        valores["desplazamiento"] = str(desplazamiento)
    return "/ui/pendientes/carpetas?" + urlencode(valores)


def _vista_carpetas(r: RespuestaCarpetas, *, serie_actual: dict | None = None,
                    serie_aviso: str | None = None,
                    estado_nuevos: str | None = None,
                    filtros: dict | None = None, avisos=(), url_base: str = "",
                    url_quitar_filtro: str = "", url_quitar_serie: str = "",
                    borradores_guardados=None) -> dict:
    """Prepara lo que pinta la plantilla SIN recalcular nada: señales, estados y etiquetas
    vienen del servicio (la misma respuesta que el JSON). Aquí solo se traducen los ids de
    `senales[].archivos` a nombres, que es presentación; `grupos[].archivos` contiene siempre
    a los afectados (contrato de 1a). La vista trabaja con `carpetas_utiles`, no con `grupos`:
    los grupos sin contexto son sueltos y no se paginan como carpetas."""
    grupos = []
    for g in r.grupos:
        nombres = {a.id: a.nombre for a in g.archivos}
        grupos.append({
            "g": g,
            "senales": [
                {"s": s, "afectados": [nombres[i] for i in s.archivos if i in nombres],
                 "sin_nombre": sum(1 for i in s.archivos if i not in nombres)}
                for s in g.senales
            ],
            "sin_mostrar": g.n_archivos - len(g.archivos),
            "sugerida_para_serie": bool(
                serie_actual and g.serie_sugerida is not None
                and str(g.serie_sugerida.series_id) == str(serie_actual["id"])
                # #382: el chip no afirma que la carpeta sea de la serie si solo la sugiere
                # una minoría (o empata). Sin recuento (fixtures antiguos) se mantiene.
                and (g.serie_sugerida.n_sugeridos == 0
                     or g.serie_sugerida.n_de_la_serie * 2 > g.serie_sugerida.n_sugeridos)
            ),
        })
    p = r.pagina
    filtros = filtros or {"nombre": "", "estado": "", "por_confirmar": "", "en_conflicto": ""}
    hay_filtro = r.filtro is not None
    # Con filtro, la paginación y el recuento usan N (las que coinciden); M no cambia de
    # significado (`totales.carpetas_utiles`). Sin filtro, N = M y todo es como siempre.
    total = r.filtro.coinciden if hay_filtro else r.totales.carpetas_utiles
    coinciden = r.filtro.coinciden if hay_filtro else 0
    contexto = ContextoCarpetas(
        nombre=filtros.get("nombre", ""), estado=filtros.get("estado", ""),
        por_confirmar=filtros.get("por_confirmar", ""),
        en_conflicto=filtros.get("en_conflicto", ""),
        serie=str(serie_actual["id"]) if serie_actual else "",
        limite="" if p.limite == GRUPOS_POR_PAGINA else str(p.limite),
        desplazamiento="" if p.desplazamiento == 0 else str(p.desplazamiento),
    )
    # Una página deja de existir si su offset ya cae fuera del conjunto actual. La
    # página 1 (offset 0) con cero grupos es el estado vacío normal, no una página rota.
    pagina_invalida = p.desplazamiento > 0 and p.desplazamiento >= total
    ultima = ((total - 1) // p.limite) * p.limite if total else 0
    desde = p.desplazamiento + 1 if r.grupos else 0
    return {
        "r": r,
        "grupos": grupos,
        "total_visible": r.totales.sin_serie + r.totales.serie_sugerida,
        "total_carpetas": total,
        "pagina_invalida": pagina_invalida,
        "ultima": ultima,
        "desde": desde,
        "hasta": p.desplazamiento + len(r.grupos),
        "anterior": (
            max(p.desplazamiento - p.limite, 0)
            if p.desplazamiento > 0 and not pagina_invalida else None
        ),
        "siguiente": (
            p.desplazamiento + p.limite if p.desplazamiento + p.limite < total else None
        ),
        "limite": p.limite,
        "serie_actual": serie_actual,
        "serie_aviso": serie_aviso,
        "estado_nuevos": estado_nuevos,
        "filtros": filtros,
        "hay_filtro": hay_filtro,
        "coinciden": coinciden,
        "avisos": list(avisos),
        "url_base": url_base,
        "url_quitar_filtro": url_quitar_filtro,
        "url_quitar_serie": url_quitar_serie,
        "borradores_guardados": borradores_guardados or {},
        "contexto_query": contexto.query,
        "contexto_campos": contexto.campos,
    }


async def _serie_del_filtro(db: AsyncSession, valor: str) -> tuple[dict | None, str | None]:
    """200 con aviso si `serie` no es UUID o no existe; nunca 422/500 por una URL."""
    if not valor:
        return None, None
    try:
        serie_id = UUID(valor)
    except (ValueError, TypeError):
        return None, ("No hemos encontrado esa serie. Se muestra la lista sin serie fijada. "
                      "Puede que se haya borrado o que el enlace esté incompleto.")
    fila = (await db.execute(
        select(Series.id, Series.title, Series.start_year).where(Series.id == serie_id)
    )).first()
    if fila is None:
        return None, ("No hemos encontrado esa serie. Se muestra la lista sin serie fijada. "
                      "Puede que se haya borrado o que el enlace esté incompleto.")
    return {"id": fila[0], "title": fila[1], "start_year": fila[2]}, None


async def _estado_nuevos(db: AsyncSession) -> str:
    """Disponibilidad de #326 sin disco: solo el marcador, leído con SELECT puro.
    `no_comprobado` = la lectura falló: no se sabe si la biblioteca está registrada."""
    if registro_biblioteca.estado_actual().en_marcha:
        return "en_marcha"
    try:
        if await RuntimeSettingsService(db).get_flag_sin_crear(_MARCADOR_ADOPCION):
            return "disponible"
    except Exception as exc:  # noqa: BLE001 — una oferta auxiliar no tumba la lista
        logger.warning("pendientes.marcador_fallo", error=type(exc).__name__)
        return "no_comprobado"      # no se afirma que no esté registrada
    return "no_disponible"


@router.get("/carpetas", response_class=HTMLResponse)
async def carpetas(
    request: Request,
    limite: int = Query(default=GRUPOS_POR_PAGINA, ge=1, le=LIMITE_MAXIMO),
    desplazamiento: int = Query(default=0, ge=0),
    serie: str = Query(default=""),
    nombre: str = Query(default=""),
    estado: str = Query(default=""),
    por_confirmar: str = Query(default=""),
    en_conflicto: str = Query(default=""),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Rebanada 1b: lo pendiente agrupado por carpeta, SOLO LECTURA. Misma respuesta que
    `GET /api/revision/carpetas`, con el filtro de lectura `solo_utiles`: los grupos sin
    contexto son sueltos y no se pintan como carpetas. No escribe, no mira el disco y no
    ofrece ninguna acción.

    BL-FILT1 (#397): `nombre` (contiene, sin mayúsculas ni tildes), `estado` (selector
    excluyente) y las marcas `por_confirmar`/`en_conflicto` se aplican **en memoria** sobre
    los grupos ya construidos (mismas dos consultas). Un valor inválido se descarta con un
    aviso: 200, nunca 422/500. El valor del filtro no se registra (§7)."""
    filtros = _filtros_de_url(nombre, estado, por_confirmar, en_conflicto)
    try:
        serie_valida = str(UUID(serie)) if serie else ""
    except (ValueError, TypeError):
        serie_valida = ""
    try:
        serie_actual, serie_aviso = await _serie_del_filtro(db, serie)
        servicio = RevisionCarpetas(db)
        respuesta = await servicio.carpetas(
            limite=limite, desplazamiento=desplazamiento, solo_utiles=True,
            nombre=filtros["nombre"], estado=filtros["estado"],
            por_confirmar=filtros["por_confirmar"] == "1",
            en_conflicto=filtros["en_conflicto"] == "1",
        )
        estado_nuevos = None
        if (serie_actual is not None and not respuesta.grupos
                and respuesta.filtro is None):
            estado_nuevos = await _estado_nuevos(db)
        borradores_guardados = await BorradoresRevision(db).listar()
    except Exception as exc:  # noqa: BLE001 — un fallo no puede dejar recuentos a medias
        logger.warning("pendientes.carpetas_fallo", error=type(exc).__name__)
        resp = templates.TemplateResponse(
            request, "carpetas.html",
            {"error": True, "serie": serie_valida,
             "url_reintentar": _url_de_carpetas(
                 limite=limite, serie=serie_valida, filtros=filtros)},
            status_code=503,
        )
        resp.headers["Cache-Control"] = "no-store"
        return resp
    serie_str = str(serie_actual["id"]) if serie_actual else ""
    sin_filtro = {**filtros, "nombre": "", "estado": "", "por_confirmar": "", "en_conflicto": ""}
    resp = templates.TemplateResponse(request, "carpetas.html", _vista_carpetas(
        respuesta, serie_actual=serie_actual, serie_aviso=serie_aviso,
        estado_nuevos=estado_nuevos, filtros=filtros, avisos=filtros["avisos"],
        borradores_guardados=borradores_guardados,
        url_base=_url_de_carpetas(limite=limite, serie=serie_str, filtros=filtros),
        url_quitar_filtro=_url_de_carpetas(limite=limite, serie=serie_str, filtros=sin_filtro),
        url_quitar_serie=_url_de_carpetas(limite=limite, serie="", filtros=filtros)))
    resp.headers["Cache-Control"] = "no-store"
    return resp


@router.get("/series-que-faltan", response_class=HTMLResponse)
async def lista_de_series_que_faltan(
    request: Request,
    desplazamiento: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """BL-INT12, fase 2: títulos de los pendientes que no están entre las series, SOLO LECTURA.
    No consulta fuentes ni mira el disco: cada enlace abre el asistente de una carpeta con el
    título ya escrito."""
    try:
        lista = await series_que_faltan.series_que_faltan(db, desplazamiento)
    except Exception as exc:  # noqa: BLE001 — un fallo no puede dejar recuentos a medias
        logger.warning("pendientes.series_que_faltan_fallo", error=type(exc).__name__)
        resp = templates.TemplateResponse(
            request, "series_que_faltan.html", {"error": True}, status_code=503)
    else:
        # `sufijo` y no `contexto_query`: ese nombre lo fija la petición, que aquí no trae origen.
        sufijo = ContextoCarpetas(
            origen=ORIGEN_FALTAN, desplazamiento=str(lista.desplazamiento or "")).query
        resp = templates.TemplateResponse(request, "series_que_faltan.html", {
            "error": False, "l": lista, "sufijo": sufijo, "ruta": RUTA_FALTAN})
    resp.headers["Cache-Control"] = "no-store"
    return resp


@router.get("/sueltos", response_class=HTMLResponse)
async def sueltos(
    request: Request,
    despues: str = Query(default=""),
    antes: str = Query(default=""),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Cola de sueltos de A, solo lectura, por cursor (U13b).

    Muestra `metadata.candidates[0]` como sugerencia guardada, no aplicada. No usa
    `tradition_guess`, no consulta la serie candidata y no ofrece ninguna acción de escritura.
    Una clave inválida o las dos a la vez dan la primera página; un fallo de lectura devuelve
    503 sin recuentos parciales.
    """
    k_despues, k_antes = ClavePendiente.desde_texto(despues), ClavePendiente.desde_texto(antes)
    if k_despues and k_antes:
        k_despues = k_antes = None
    try:
        pagina = await RevisionCarpetas(db).pagina_de_sueltos(
            despues=k_despues, antes=k_antes,
        )
    except Exception as exc:  # noqa: BLE001 — un fallo no puede dejar recuentos a medias
        logger.warning("pendientes.sueltos_fallo", error=type(exc).__name__)
        resp = templates.TemplateResponse(
            request, "sueltos.html", {"error": True}, status_code=503,
        )
        resp.headers["Cache-Control"] = "no-store"
        return resp

    for s in pagina.archivos:
        if s.candidata_ilegible:
            # Sin ruta ni nombre: el aviso no debe filtrar datos de la biblioteca al log.
            logger.warning("pendientes.sueltos_candidata_ilegible")
    contexto = {
        "error": False,
        "sueltos": [_card_suelto(s) for s in pagina.archivos],
        "total": pagina.total,
        "total_texto": f"{pagina.total:,}".replace(",", "."),
        "total_a": pagina.total_a,
        "total_a_texto": f"{pagina.total_a:,}".replace(",", "."),
        "desde": pagina.desde,
        "hasta": pagina.hasta,
        "anterior": None,
        "siguiente": None,
    }
    if pagina.archivos:
        primero, ultimo = pagina.archivos[0].clave, pagina.archivos[-1].clave
        if pagina.hay_anterior:
            contexto["anterior"] = _enlace_sueltos("antes", primero)
        if pagina.hay_siguiente:
            contexto["siguiente"] = _enlace_sueltos("despues", ultimo)
    resp = templates.TemplateResponse(request, "sueltos.html", contexto)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@router.get("/{file_id}/portada")
async def portada(file_id: UUID, request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    """BL-PORT8: la miniatura cacheada por archivo, también para un RAR."""
    path = await ruta_previa_de_archivo(db, file_id)
    if path is None:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    try:
        # La lectura de la caché es síncrona: fuera del event loop (M4).
        data = await asyncio.to_thread(path.read_bytes)
        etag = f'"{path.stat().st_mtime_ns}"'
    except OSError:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    return cached_image_response(request, data, "image/jpeg", etag)


@router.get("/{file_id}/buscar-serie", response_class=HTMLResponse)
async def buscar_serie(file_id: UUID, request: Request, q: str = "",
                        mostrar_tomos: str = Query(default=""),
                        db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    incluir = (mostrar_tomos or "").strip().lower() in ("1", "true", "si", "sí", "on")
    series_list = await ReviewService(db).search_series(
        q, incluir_one_shot=incluir)
    file = await db.get(File, file_id)
    return templates.TemplateResponse(
        request, "_resultados_serie.html",
        {"file_id": file_id, "series_list": series_list,
         "puede_vincular": bool(file and _puede_vincular(file))},
    )


@dataclass(frozen=True)
class Respuesta:
    """Cómo se le cuenta al coleccionista (y al cliente HTTP) cada resultado del servicio."""
    status: int
    texto: str = ""
    tipo: str = "warn"          # tipo de aviso (componentes de V2)
    asignado: bool = False      # ¿el archivo YA está asignado? (la tarjeta de «por revisar» sobra)


_TEXTO_ERROR_GENERICO = (
    "No se pudo organizar este archivo y el original no se ha tocado. Recarga la página y vuelve a "
    "intentarlo; si sigue igual, mira Estado."
)
_R = EstadoResultado
#: Resultado del servicio → respuesta. EXHAUSTIVA (una prueba recorre todos los estados) y sin
#: mostrar nunca `Resultado.motivo` tal cual: puede llevar rutas o textos del sistema.
RESPUESTAS: dict[EstadoResultado, Respuesta] = {
    _R.ASIGNADO: Respuesta(200, asignado=True),
    _R.YA_ASIGNADO: Respuesta(200, asignado=True),
    _R.ASIGNADO_LIMPIEZA_PENDIENTE: Respuesta(
        200, "Organizado. El archivo original sigue en la carpeta de revisión y se intentará "
             "retirar al reiniciar ZascArr.", "amber", asignado=True),
    _R.REPARACION_PENDIENTE: Respuesta(
        200, "La organización necesita revisión; se ha conservado el original. ZascArr volverá a "
             "comprobarla al reiniciar.", "amber", asignado=True),
    _R.COLISION_EDICION: Respuesta(
        409, f"No se organiza: {MOTIVO_COLISION_EDICION}. Ese número ya existe como otra edición "
             "(por ejemplo una grapa y un recopilatorio). Elige otro número o revísalo a mano."),
    _R.NO_ENCONTRADO: Respuesta(400, "El archivo o la serie ya no existen. Recarga la página."),
    _R.DATOS_NO_VALIDOS: Respuesta(400, "Escribe el número del tebeo antes de confirmar."),
    _R.OBRA_UNICA: Respuesta(
        409, "Esta serie está marcada como tomo único y no lleva números. No se ha tocado nada: "
             "pulsa «Ver antes de organizar» para decidir."),
    _R.DESTINO_OCUPADO: Respuesta(
        409, "Otro archivo ocupó el nombre de destino mientras se copiaba. No se ha tocado nada; "
             "inténtalo de nuevo."),
    _R.YA_EN_CURSO: Respuesta(
        409, "Este archivo ya se está organizando. Espera unos segundos y recarga.", "info"),
    _R.PROPIEDAD_PERDIDA: Respuesta(
        409, "Este archivo ya se está organizando. Espera unos segundos y recarga.", "info"),
    _R.PENDIENTE: Respuesta(
        503, "No se pudo confirmar la organización. Tus archivos están a salvo. Se reintentará al "
             "reiniciar ZascArr o al volver a organizar este archivo.", "amber"),
    _R.PENDIENTE_DE_COMPROBAR: Respuesta(
        503, "No se pudo comprobar si la organización se guardó. No se ha borrado nada; se "
             "comprobará al reiniciar ZascArr o al volver a organizar este archivo.", "amber"),
    _R.ERROR: Respuesta(500, _TEXTO_ERROR_GENERICO),
}


#: Excepción que el servicio no controló: el endpoint NO sabe hasta dónde llegó (puede haber
#: confirmado e incluso retirado el original), así que no promete nada sobre los archivos.
RESPUESTA_INESPERADA = Respuesta(
    500, "No se pudo comprobar que la operación terminara. Recarga la página para consultar su "
         "estado antes de volver a intentarlo.")


def interpretar(r: Resultado) -> Respuesta:
    """Los recuperables no se esconden: «asignado con limpieza pendiente» y «reparación
    pendiente» son éxito con aviso; «pendiente» y «pendiente de comprobar» son 503 con la tarjeta
    delante. Un estado sin tratar nunca queda mudo."""
    return RESPUESTAS.get(r.estado, RESPUESTA_INESPERADA)


#: Tras asignar o ignorar, el menú vuelve a pedir SUS contadores a la BD (`/ui/_nav/estado`, que ya
#: los calcula a partir de los pendientes reales). No se resta uno a ciegas: el número lo da la
#: consulta, no la respuesta.
#: Va como un elemento inerte DENTRO de la respuesta que sustituye a la tarjeta y se pide al
#: cargarse.
#: NO como cabecera `HX-Trigger`: htmx 4 la despacha sobre el elemento que hizo la petición,
#: que ya no está en el DOM cuando la tarjeta se reemplaza (`outerHTML`), y un evento de un nodo
#: desconectado no llega a `body` (comprobado en navegador real con un clic; con `htmx.ajax` sin
#: elemento origen sí «funcionaba»).
#: U12: junto al menú se refresca «Mostrando X–Y de N» con el MISMO mecanismo (un elemento
#: inerte que se pide al cargarse). Toma las claves de los extremos de `#pend-clave`; si no
#: hay lista en pantalla, `#pend-rango` no existe y no se intercambia nada.
#: `hx-sync="#pend-rango:replace"`: dos resoluciones seguidas lanzan dos refrescos; el último
#: REEMPLAZA (aborta) al que sigue en vuelo, así que una respuesta antigua que llegue tarde no
#: sobrescribe el rango más reciente. Es del propio htmx, sin JavaScript nuestro.
RECONTAR_MENU = (
    '<span class="nav-recuento" hidden hx-get="/ui/_nav/estado" hx-trigger="load" '
    'hx-swap="none"></span>'
    '<span class="pend-recuento" hidden hx-get="/ui/pendientes/rango" hx-trigger="load" '
    'hx-include="#pend-clave" hx-target="#pend-rango" hx-swap="outerHTML" '
    'hx-sync="#pend-rango:replace"></span>')


def _es_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request", "").lower() == "true"


@router.get("/{file_id}/asignar/previa", response_class=HTMLResponse)
async def previa_asignar(request: Request, file_id: UUID, series_id: UUID = Query(...),
                         issue_number: str = Query(default=""),
                         db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """F1 (#636/#272): enseña destino y nombre ANTES de mover; no escribe nada."""
    previa: PreviaAsignacion = await previsualizar_asignacion(
        db, get_settings().library_path, file_id, series_id, issue_number)
    resp = templates.TemplateResponse(request, "_previa_asignacion.html", {
        "previa": previa, "file_id": file_id, "series_id": series_id,
        "issue_number": (issue_number or "").strip(),
    })
    resp.headers["Cache-Control"] = "no-store"
    return resp


@router.post("/{file_id}/asignar", response_class=HTMLResponse)
async def asignar(request: Request, file_id: UUID, series_id: UUID = Form(...),
                  issue_number: str = Form(...), serie_normal: bool = Form(default=False),
                  db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """Asigna con el servicio RECUPERABLE (ADR 0006): copia verificada, confirmación en la BD y
    después se retira el original. El movimiento NO usa la sesión de la petición: el servicio
    confirma él mismo, así que la respuesta refleja lo que ya está guardado (el `commit` de
    `get_db` llega DESPUÉS de responder)."""
    if not (issue_number or "").strip():                       # sin tocar la BD
        r = Resultado(EstadoResultado.DATOS_NO_VALIDOS, "número vacío")
    else:
        try:
            r = await servicio_por_defecto().asignar(
                file_id, series_id, issue_number, serie_normal=serie_normal)
        except Exception as exc:  # noqa: BLE001 — nada llega al coleccionista como un 500 sin explicar
            logger.error("pendientes.asignar_fallo", error=type(exc).__name__)
            r = None
    resp = interpretar(r) if r is not None else RESPUESTA_INESPERADA
    aviso = {"tipo": resp.tipo, "texto": resp.texto}
    if resp.status == 200 and not resp.texto:
        # Recibo explícito: la tarjeta desaparece, pero queda constancia de lo hecho y la
        # puerta a la vista de desvinculación (que pide su propia confirmación).
        titulo = ("Organizado." if r is not None and r.estado == EstadoResultado.ASIGNADO
                  else "Ya estaba organizado.")
        return templates.TemplateResponse(
            request, "_accion_ok.html", {
                "titulo": titulo,
                "texto": ("El archivo se movió y renombró; se copió y verificó "
                          "antes de retirar el original."),
                "series_id": series_id,
                "deshacer_url": f"/ui/series/{series_id}/archivos/{file_id}/deshacer",
                "recontar_menu": RECONTAR_MENU,
            })
    if resp.status == 200:                  # asignado, con un aviso que no debe perderse
        return templates.TemplateResponse(
            request, "_asignacion_aviso.html", {"aviso": aviso, "recontar_menu": RECONTAR_MENU})
    if not _es_htmx(request):
        raise HTTPException(status_code=resp.status, detail=resp.texto)
    # HTMX sustituye la TARJETA entera: se devuelve la tarjeta con el motivo y el aviso,
    # no un JSON en crudo.
    file = await db.get(File, file_id)
    if file is None:
        return templates.TemplateResponse(
            request, "_asignacion_aviso.html", {"aviso": aviso}, status_code=resp.status)
    return templates.TemplateResponse(
        request, "_tarjeta_pendiente.html",
        {"c": await _card_sola(db, file, "organizar"), "aviso": aviso},
        status_code=resp.status)


@router.post("/{file_id}/vincular", response_class=HTMLResponse)
async def vincular(
    request: Request, file_id: UUID, series_id: UUID = Form(...),
    issue_number: str = Form(...), db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Vincular EN SU SITIO: no mueve ni renombra; solo si el Issue ya existe (#720)."""
    resultado = await vincular_en_sitio(db, file_id, series_id, issue_number)
    if resultado.estado == "vinculado":
        await db.commit()
        return templates.TemplateResponse(
            request, "_accion_ok.html",
            {"titulo": "Vinculado.", "texto": "No se ha movido ni renombrado nada.",
             "series_id": series_id,
             "deshacer_url": f"/ui/series/{series_id}/archivos/{file_id}/deshacer",
             "recontar_menu": RECONTAR_MENU})
    aviso = {"tipo": "warn", "texto": resultado.texto}
    file = await db.get(File, file_id)
    if not _es_htmx(request):
        raise HTTPException(status_code=409, detail=resultado.texto)
    if file is None:
        return templates.TemplateResponse(
            request, "_asignacion_aviso.html", {"aviso": aviso}, status_code=409)
    return templates.TemplateResponse(
        request, "_tarjeta_pendiente.html",
        {"c": await _card_sola(db, file, "vincular"), "aviso": aviso},
        status_code=409)


@router.post("/{file_id}/especial", response_class=HTMLResponse)
async def vincular_especial(
    request: Request, file_id: UUID,
    series_id: UUID = Form(...),
    titulo: str = Form(...),
    formato: str = Form("graphic_novel"),
    numeros: str = Form(""),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Vincula un archivo como publicación sin número (especial/tomo).

    No mueve el archivo: solo crea el Issue sin número y lo enlaza. La
    operación es manual y no pasa por el matcher.
    """
    try:
        await EspecialesService(db).vincular_especial(
            file_id, series_id, titulo, formato, mover=True,
            numeros_cubiertos=numeros)
        await db.commit()
    except EspecialSinNumeroError as exc:
        aviso = {"tipo": "warn", "texto": str(exc)}
        if not _es_htmx(request):
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        file = await db.get(File, file_id)
        if file is None:
            return templates.TemplateResponse(
                request, "_asignacion_aviso.html", {"aviso": aviso}, status_code=400)
        return templates.TemplateResponse(
            request, "_tarjeta_pendiente.html",
            {"c": await _card_sola(db, file, "especial"), "aviso": aviso},
            status_code=400)
    return templates.TemplateResponse(request, "_accion_ok.html", {
        "titulo": "Guardado como especial.",
        "texto": "Se ha movido a la carpeta «Especiales» de la serie.",
        "series_id": series_id,
        "deshacer_url": None,
        "recontar_menu": RECONTAR_MENU,
    })


@router.post("/{file_id}/one-shot", response_class=HTMLResponse)
async def crear_one_shot(
    request: Request, file_id: UUID,
    titulo: str = Form(default=""),
    formato: str = Form("graphic_novel"),
    tradicion: str = Form("american"),
    numero: str = Form(default=""),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """#1027: alta explícita de una obra autoconclusiva desde Pendientes.

    Crea la serie `ONE_SHOT` y su publicación, sin pedir número (solo se copia
    si llega uno de una fuente), y enlaza el archivo sin moverlo.
    """
    try:
        serie, _issue = await crear_obra_autoconclusiva(
            db, file_id, titulo, formato, tradicion=tradicion, numero=numero)
        await db.commit()
    except ObraAutoconclusivaError as exc:
        aviso = {"tipo": "warn", "texto": str(exc)}
        if not _es_htmx(request):
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        file = await db.get(File, file_id)
        if file is None:
            return templates.TemplateResponse(
                request, "_asignacion_aviso.html", {"aviso": aviso}, status_code=400)
        return templates.TemplateResponse(
            request, "_tarjeta_pendiente.html",
            {"c": await _card_sola(db, file, "one-shot"), "aviso": aviso},
            status_code=400)
    return templates.TemplateResponse(request, "_accion_ok.html", {
        "titulo": "Creado como tomo único.",
        "texto": ("La serie y su publicación ya existen; el archivo se ha enlazado "
                  "sin moverlo ni renombrarlo."),
        "series_id": serie.id,
        "deshacer_url": None,
        "recontar_menu": RECONTAR_MENU,
    })


async def _archivo_o_404(db: AsyncSession, file_id: UUID) -> File:
    archivo = await db.get(File, file_id)
    if archivo is None:
        raise HTTPException(status_code=404, detail="Archivo no encontrado")
    return archivo


def _sin_cache(resp: HTMLResponse) -> HTMLResponse:
    resp.headers["Cache-Control"] = "no-store"
    return resp


@router.get("/{file_id}/ignorar/confirmar", response_class=HTMLResponse)
async def confirmar_ignorar(request: Request, file_id: UUID,
                            db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """#1123: la confirmación de «Ignorar», en la propia tarjeta y sin efectos: no escribe nada."""
    f = await _archivo_o_404(db, file_id)
    return _sin_cache(templates.TemplateResponse(request, "_ignorar_confirmar.html", {"f": f}))


@router.get("/{file_id}/ignorar/cancelar", response_class=HTMLResponse)
async def cancelar_ignorar(request: Request, file_id: UUID,
                           db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """#1123: «Cancelar» devuelve el botón (con el foco) y la fila queda como estaba."""
    f = await _archivo_o_404(db, file_id)
    return _sin_cache(templates.TemplateResponse(
        request, "_ignorar_boton.html", {"f": f, "autofoco": True}))


@router.post("/{file_id}/ignorar", response_class=HTMLResponse)
async def ignorar(request: Request, file_id: UUID,
                  db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """Oculta el archivo de «Por revisar» (`review_dismissed`); no toca ruta ni bytes. Idempotente:
    un doble envío repite el recibo sin más efectos. #1123: la fila se SUSTITUYE por un recibo en
    su sitio (antes se borraba), con enlace a «Ignorados»."""
    try:
        await ReviewService(db).dismiss(file_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    # Se confirma AQUÍ y no en `get_db` (que lo hace DESPUÉS de responder): el menú pide su contador
    # en cuanto llega la respuesta y, si el commit aún no ha ocurrido, contaría el archivo ignorado.
    await db.commit()
    f = await _archivo_o_404(db, file_id)
    return _sin_cache(templates.TemplateResponse(
        request, "_ignorar_resultado.html", {"f": f, "recontar_menu": RECONTAR_MENU}))


_TAMANO_IGNORADOS = 50


@router.get("/ignorados", response_class=HTMLResponse)
async def ignorados(request: Request, pagina: int = Query(default=1, ge=1),
                    db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """#1123: bandeja de los archivos ignorados, con «Volver a Por revisar» por archivo."""
    servicio = ReviewService(db)
    try:
        total = await servicio.contar_ignorados()
        paginas = max(1, -(-total // _TAMANO_IGNORADOS))
        pagina = min(pagina, paginas)
        archivos = await servicio.listar_ignorados(
            desde=(pagina - 1) * _TAMANO_IGNORADOS, limite=_TAMANO_IGNORADOS)
    except Exception as exc:  # noqa: BLE001 — un fallo no puede dejar recuentos a medias
        logger.warning("pendientes.ignorados_fallo", error=type(exc).__name__)
        return _sin_cache(templates.TemplateResponse(
            request, "ignorados.html", {"error": True}, status_code=503))
    contexto = {
        "error": False, "archivos": [_card_ignorado(f) for f in archivos],
        "total_texto": _miles(total),
        "desde": (pagina - 1) * _TAMANO_IGNORADOS + 1 if archivos else 0,
        "hasta": (pagina - 1) * _TAMANO_IGNORADOS + len(archivos),
        "anterior": f"/ui/pendientes/ignorados?pagina={pagina - 1}" if pagina > 1 else None,
        "siguiente": f"/ui/pendientes/ignorados?pagina={pagina + 1}" if pagina < paginas else None,
    }
    return _sin_cache(templates.TemplateResponse(request, "ignorados.html", contexto))


def _card_ignorado(f: File) -> dict:
    ruta = Path(f.file_path)
    return {"file": f,
            "formato": ((f.file_format.value.upper() if getattr(f, "file_format", None) is not None
                         else ruta.suffix.lstrip(".").upper()) or "?"),
            "carpeta": ruta.parent.name or str(ruta.parent)}


@router.post("/{file_id}/restaurar", response_class=HTMLResponse)
async def restaurar(request: Request, file_id: UUID,
                    db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """#1123: devuelve el archivo a «Por revisar». Solo revierte `review_dismissed`; idempotente."""
    servicio = ReviewService(db)
    try:
        vuelve = await servicio.restore(file_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    # Se confirma aquí: el menú pide su contador al llegar la respuesta (como en `ignorar`).
    await db.commit()
    f = await _archivo_o_404(db, file_id)
    total = await servicio.contar_ignorados()
    return _sin_cache(templates.TemplateResponse(
        request, "_ignorado_devuelto.html",
        {"f": f, "vuelve": vuelve, "total_texto": _miles(total)}))
