# ruff: noqa: E501
"""
Router de descubrimiento de series (C0) — /ui/descubrir.

Busca en fuentes externas (Comic Vine/AniList/Tebeosfera, vía DiscoveryService) y da de alta la `Series` local que
Wishlist y el matcher necesitan para funcionar. Dar de alta una serie es catalogar metadatos, no descargar nada: a
diferencia de `/ui/wishlist/anadir`, estas rutas NO llevan `require_legal_acknowledgment`.

La creación es en DOS PASOS y delega en `AltaDeSerie` (I2 de #114; ADR 0008 §2, ADR 0010 P-1): **Revisar** (vista previa,
no escribe nada) y **Crear** (confirmación con el token de la vista previa). El navegador nunca aporta los datos de la serie:
reenvía el token que el servidor firmó al buscar y la tradición que elige la persona.
"""
from __future__ import annotations

import asyncio
import contextlib
import dataclasses
from typing import Literal
from urllib.parse import urlencode, urlsplit
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.api.revision import ejecutar_vinculacion
from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.models import ComicTradition, File, MetadataSource
from zascarr.services import quiero
from zascarr.services.alta_serie import (
    AltaDeSerie,
    AltaError,
    DatosManuales,
    NoSePuedeDeshacerError,
    ParecidasNuevasError,
)
from zascarr.services.descubrimiento_grupo import GrupoNoEncontradoError
from zascarr.services.descubrimiento_libre import firmar_resultados
from zascarr.services.discovery import DiscoveryService
from zascarr.services.fandom import CDN_HOST as FANDOM_CDN_HOST
from zascarr.services.identificadores import ResolucionIdentificador
from zascarr.services.idiomas import coincide_idioma
from zascarr.services.legal import require_legal_acknowledgment
from zascarr.services.tokens_revision import (
    CLAVE_SIN_GRUPO,
    MAX_CLAVE_GRUPO,
    MAX_TITULO,
    MAX_TOKEN_ALTA,
    MAX_TOKEN_CANDIDATA_SIN_GRUPO,
    archivo_de_un_token,
    contexto_de_alcance,
    grupo_de_un_token,
    verificar_token_alta,
)
from zascarr.services.tomo_sin_numero import (
    FORMATOS_EN_EL_ALTA,
    SinNumeroError,
    opciones_sin_numero,
    sin_numero_en_el_nombre,
    vincular_sin_numero,
)
from zascarr.services.tradicion_clara import tradicion_clara
from zascarr.services.vinculacion_previa import (
    VistaPreviaDeVinculacion,
    estado_del_numero_de_un_archivo,
    numero_acreditado_de_un_archivo,
)
from zascarr.utils.cover import (
    cached_image_response,
    clave_portada_descubrir,
    fetch_and_cache_cover,
    ruta_portada_descubrir,
)
from zascarr.utils.naming import parse_comic_filename
from zascarr.web import quiero as web_quiero
from zascarr.web.componentes import tipo_aviso
from zascarr.web.descubrir_texto import (
    detalles_visibles,
    enumerar,
    etiqueta_fuente,
    fuentes_que_se_consultan,
    resumir,
    texto_plano,
)
from zascarr.web.library import _TRADICION_LABEL
from zascarr.web.pendientes import RECONTAR_MENU
from zascarr.web.routes import crear_templates

logger = structlog.get_logger()

templates = crear_templates()
# U14: la fuente se muestra con su nombre y la descripción como texto (nunca el HTML de la fuente).
templates.env.filters["etiqueta_fuente"] = etiqueta_fuente
templates.env.filters["texto_plano"] = texto_plano


def _preseleccionada(sugerida: ComicTradition | None, procedencia) -> str:
    """BL-QUIERO1 (R1.2): la tradición marcada de antemano, solo si la fuente la da por clara."""
    clara = tradicion_clara(sugerida.value if sugerida else None,
                            getattr(procedencia, "value", procedencia), [])
    return sugerida.value if clara and sugerida else ""


templates.env.globals["tradicion_preseleccionada"] = _preseleccionada

router = APIRouter(prefix="/ui/descubrir", tags=["ui"])

# Portadas de RESULTADOS de búsqueda (aún sin Series creada, así que no
# hay /ui/series/{id}/portada al que apuntar). Este proxy es la única
# forma segura de mostrarlas sin hotlinkear el navegador directo al CDN
# externo (regla permanente, §3.1.4) — pero a diferencia del cascade de
# portadas ya existente, la URL la elige la petición, no la BD, así que
# hace falta una lista blanca de host por fuente: sin ella, este
# endpoint sería un proxy abierto de imágenes arbitrarias (SSRF real,
# no teórico — cualquiera podría usarlo para sondear red interna).
# Comic Vine: dominio de imagen no verificado en vivo todavía (sin
# COMICVINE_API_KEY a mano en esta sesión) — se permiten los dos
# dominios documentados/conocidos de CBS Interactive; revisar si
# alguna vez se ve un 400 real con una key configurada.
_ALLOWED_COVER_HOSTS: dict[MetadataSource, tuple[str, ...]] = {
    MetadataSource.COMIC_VINE: ("comicvine.gamespot.com", "cbsistatic.com"),
    MetadataSource.ANILIST: ("anilist.co",),
    MetadataSource.GCD: ("comics.org",),
    MetadataSource.OPEN_LIBRARY: ("covers.openlibrary.org",),
    MetadataSource.FANDOM_DC: (FANDOM_CDN_HOST,),
    MetadataSource.FANDOM_MARVEL: (FANDOM_CDN_HOST,),
}


def cover_host_allowed(url: str, source: MetadataSource) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    if not host:
        return False
    return any(
        host == dominio or host.endswith(f".{dominio}")
        for dominio in _ALLOWED_COVER_HOSTS.get(source, ())
    )


@router.get("", response_class=HTMLResponse)
async def index(request: Request, q: str = Query(default="", max_length=200), idioma: str = "") -> HTMLResponse:
    """`?q=` (V4: «Buscar una serie» del Inicio) prellena la caja y lanza la búsqueda al cargar."""
    fuentes = fuentes_que_se_consultan(get_settings())
    return templates.TemplateResponse(request, "descubrir.html", {
        "q": q.strip(), "idioma": idioma.strip().lower()[:10], "clave": None, "titulo": "", "anio": "", "error": None, "tradicion_elegida": "",
        "tradiciones": _tradiciones(), "pista": None,
        "buscando_en": enumerar(fuentes) if fuentes else None})


def _tradiciones() -> list[tuple[str, str]]:
    return [(t.value, _TRADICION_LABEL[t]) for t in ComicTradition]


def _contexto_identificador(resolucion: ResolucionIdentificador,
                            identificador: str) -> dict:
    """Contexto de la página de Descubrir para una resolución por identificador."""
    fuentes = fuentes_que_se_consultan(get_settings())
    base = {
        "q": "", "clave": None, "titulo": "", "anio": "", "error": None,
        "tradicion_elegida": "", "tradiciones": _tradiciones(), "pista": None,
        "buscando_en": enumerar(fuentes) if fuentes else None, "identificador": identificador,
        "camino": resolucion.camino, "serie_local": resolucion.ya_local,
        # BL-UX26: si no se ha encontrado, lo escrito queda a la vista para corregirlo.
        "por_corregir": resolucion.camino not in ("identificador", "ya_local"),
        "pagina_completa": True,
    }
    if resolucion.camino == "identificador" and resolucion.resultado is not None:
        secreto = get_settings().secret_key
        if not secreto:
            base.update({"resultados": [], "hay_resultados": False, "avisos": [
                "ZascArr no puede firmar el resultado: reinícialo e inténtalo de nuevo."],
                "anuncio": "No se puede firmar el resultado.", "clase_aviso": tipo_aviso("amber").clase,
                "detalles": [], "consultadas": "", "hay_consultadas": False})
            return base
        firmados, omitidas = firmar_resultados([resolucion.resultado], secreto)
        avisos = [] if not omitidas else [
            "El resultado no se puede guardar: falta un identificador o título válido."]
        detalles = detalles_visibles(
            {resolucion.identificador.fuente.value: resolucion.estado}) if resolucion.estado else []
        fuente = etiqueta_fuente(resolucion.identificador.fuente.value)
        base.update({
            "resultados": firmados, "hay_resultados": True, "avisos": avisos,
            "anuncio": f"Encontrada por identificador en {fuente}. Confírmala tú.",
            "clase_aviso": tipo_aviso("amber").clase, "detalles": detalles,
            "consultadas": fuente, "hay_consultadas": True,
            "camino_texto": (f"Encontrada por identificador en {fuente}, sin buscar por título. "
                            "Confírmala tú: un resultado no es certeza."),
        })
        return base
    detalles = []
    if resolucion.estado is not None:
        detalles = detalles_visibles({resolucion.estado.fuente: resolucion.estado})
        if resolucion.motivo:   # el motivo ya sale en el aviso: junto a la fuente se diría dos veces
            detalles = [dataclasses.replace(d, motivo=None) for d in detalles]
    base.update({
        "resultados": [], "hay_resultados": False,
        "avisos": [resolucion.motivo] if resolucion.motivo else [],
        "anuncio": resolucion.motivo or "", "clase_aviso": tipo_aviso("amber").clase,
        "detalles": detalles, "consultadas": "",
        # El recuento «Sin coincidencias en…» es de la búsqueda por título; aquí ya lo dice el aviso.
        "hay_consultadas": False,
    })
    return base


@router.get("/identificador", response_class=HTMLResponse)
async def por_identificador(request: Request,
                            identificador: str = Query(default="", max_length=500),
                            db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """BL-R5 (#234): resolver por identificador exacto antes que por título.

    Solo se consulta la fuente al enviar el formulario; la forma se valida antes.
    """
    resolucion = await DiscoveryService(db).resolver_identificador(identificador)
    respuesta = templates.TemplateResponse(
        request, "descubrir.html", _contexto_identificador(resolucion, identificador))
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


def _fragmento_sin_clave(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "_alta_error.html",
        {"texto": "ZascArr no tiene clave para firmar lo que ves: reinícialo e inténtalo de nuevo."})


@router.get("/buscar", response_class=HTMLResponse)
async def buscar(request: Request, q: str = "", idioma: str = "", db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    idioma = idioma.strip().lower()[:10]
    busqueda = (await DiscoveryService(db).search_detallada(q, idioma=idioma) if idioma
                else await DiscoveryService(db).search_detallada(q))
    secreto = get_settings().secret_key
    if not secreto:
        return _fragmento_sin_clave(request)
    resultados = [r for r in busqueda.resultados if coincide_idioma(r.idioma, idioma)]
    firmados, omitidas = firmar_resultados(resultados, secreto)
    # U14: la web explica el estado de CADA fuente ella misma (qué no respondió y que las demás sí); los avisos
    # de texto del servicio ya no se pintan (llevaban `.env` y nombres de variables).
    resumen = resumir(busqueda.fuentes, len(firmados), busqueda.detalles)
    avisos = list(resumen.avisos)
    if omitidas:
        avisos.append(f"Se han omitido {omitidas} resultado(s) cuyo título o identificador no se puede guardar.")
    respuesta = templates.TemplateResponse(
        request, "_resultados_descubrir.html",
        {"resultados": firmados, "avisos": avisos, "tradiciones": _tradiciones(), "idioma": idioma,
         "hay_resultados": bool(resultados), "anuncio": resumen.anuncio,
         "clase_aviso": tipo_aviso("amber").clase,       # el aspecto de «aviso», SIN su `role` (ver la plantilla)
         "consultadas": enumerar(resumen.consultadas), "hay_consultadas": bool(resumen.consultadas),
         # #133: fuente + capacidad + estado + motivo y, solo si consta, cuándo reintentar.
         "detalles": detalles_visibles(busqueda.detalles)},
    )
    # BL-QUIERO1 (R8): la búsqueda queda en la dirección y se recupera al volver (p. ej. del aviso
    # legal). Reemplaza, no apila.
    consulta = q.strip()
    respuesta.headers["HX-Replace-Url"] = (
        "/ui/descubrir?" + urlencode({"q": consulta, **({"idioma": idioma} if idioma else {})})
        if consulta and len(consulta) <= 200 else "/ui/descubrir")
    return respuesta


@router.get("/portada")
async def portada(request: Request, url: str, source: MetadataSource):
    """Portada de un candidato de búsqueda, antes de que exista una
    Series — bug real, reportado ("¿puede tener algo así como el
    pantallazo [de Sonarr]?"). Caché en disco por hash de la URL
    (content-addressed: no hay series_id todavía), mismas cabeceras
    de caché que el resto de portadas de la app."""
    if not cover_host_allowed(url, source):
        raise HTTPException(status_code=400, detail="Host de portada no permitido")

    clave = clave_portada_descubrir(url)
    cache_path = ruta_portada_descubrir(url, get_settings())

    motivo_fallo: list[str] = []
    if not await asyncio.to_thread(cache_path.exists) and not await fetch_and_cache_cover(
        url, cache_path, motivo_fallo=motivo_fallo
    ):
        # Una espera de cortesía no es un «no hay portada» definitivo: no se cachea el 404.
        cabeceras = {"Cache-Control": "no-store"} if "cortesia" in motivo_fallo else None
        raise HTTPException(status_code=404, detail="Sin portada disponible", headers=cabeceras)

    data = await asyncio.to_thread(cache_path.read_bytes)
    return cached_image_response(request, data, "image/jpeg", clave)


def _servicio(db: AsyncSession) -> AltaDeSerie | None:
    secreto = get_settings().secret_key
    return AltaDeSerie(db, secret=secreto) if secreto else None


#: Los `AltaError` cuyo mensaje YA está escrito para la persona. Cualquier otro código (o una excepción base) no muestra su
#: texto —podría ser un identificador, un UUID o un detalle interno—: sale el mensaje de reserva.
_CODIGOS_CON_MENSAJE_PROPIO = frozenset({
    "token_invalido", "datos_invalidos", "decision_invalida", "demasiadas_parecidas", "la_serie_ya_no_existe",
    "identificador_cambiado", "alta_deshecha", "alta_serie_ausente",
})
_MENSAJES_POR_CODIGO = {
    "serie_no_encontrada": "La serie ya no está en tu biblioteca; no hay nada que deshacer.",
}
_MENSAJE_DE_RESERVA = "No se ha podido completar la operación. Vuelve a buscar el título e inténtalo de nuevo."


def _texto_de(exc: AltaError) -> str:
    codigo = getattr(exc, "codigo", "")
    if codigo in _MENSAJES_POR_CODIGO:
        return _MENSAJES_POR_CODIGO[codigo]
    return str(exc) if codigo in _CODIGOS_CON_MENSAJE_PROPIO else _MENSAJE_DE_RESERVA


def _error(request: Request, texto: str, **extra) -> HTMLResponse:
    """Los fallos recuperables se pintan DENTRO de la tarjeta (con 200): htmx no sustituye una respuesta 4xx."""
    return templates.TemplateResponse(request, "_alta_error.html", {"texto": texto, **extra})


def _campos_de_origen(candidata: str | None, titulo: str | None, anio: int | None, clave: str | None,
                      archivo: str | None = None) -> list[tuple[str, str]]:
    """Lo que hay que reenviar para poder REVISAR DE NUEVO: la candidata firmada, o los datos escritos a mano (y el grupo
    del que se parte, si lo hay; y el archivo, si el alcance es «un archivo», BL-ALTA1). La persona los escribió; lo que
    ejecuta la confirmación sigue siendo solo el token."""
    de_la_carpeta = [("clave", clave), *([("archivo", archivo)] if archivo else [])] if clave else []
    if candidata:
        return [("candidata", candidata), *de_la_carpeta]
    return [("titulo", titulo or ""), ("anio", "" if anio is None else str(anio)), *de_la_carpeta]


def _anio_de(texto: str | None) -> int | None:
    """El año escrito a mano: vacío = sin año. Lo demás tiene que ser un número; el rango lo valida el servicio."""
    t = (texto or "").strip()
    if not t:
        return None
    try:
        return int(t)
    except ValueError:
        raise ValueError("El año debe ser un número (por ejemplo, 1987) o dejarse en blanco.") from None


def _plantilla_formulario_a_mano(*, clave: str | None, titulo: str, anio: str, error: str | None, archivo: str | None = None,
                                 tradicion: str = "") -> tuple[str, dict]:
    """El formulario de alta a mano, con el motivo del error y lo que la persona había escrito (nada se pierde)."""
    return "_alta_manual_form.html", {
        "clave": clave, "archivo": archivo, "titulo": titulo, "anio": anio, "error": error,
        "tradicion_elegida": tradicion, "tradiciones": _tradiciones(), "pista": None}


async def preparar_vista_previa(
    request: Request, db: AsyncSession, *, candidata: str | None, titulo: str | None, anio: str | None,
    clave: str | None, tradition: ComicTradition, decision: Literal["reutilizar", "crear_igualmente"] | None = None,
    serie_id: UUID | None = None, consulta: str | None = None, archivo: str | None = None,
) -> tuple[str, dict]:
    """La vista previa del alta como (plantilla, contexto), SIN escribir nada. La comparten `POST /revisar` y el GET gemelo
    del asistente de carpeta (U19, que la reconstruye al volver): una sola definición. Una candidata puede venir con la
    carpeta (`clave`, la del asistente: el token de la candidata está firmado para ella) o sin ella (Descubrir libre).
    `archivo` (BL-ALTA1) acota el alcance a UN archivo de esa carpeta: se firma con ella y viaja con cada paso."""
    contexto = contexto_de_alcance(clave, archivo or None) if clave else None
    servicio = _servicio(db)
    a_mano = not candidata
    if servicio is None:
        return "_fragmento_sin_clave", {}
    elegida = tradition
    anio_valor: int | None = None
    if a_mano:
        try:
            anio_valor = _anio_de(anio)
        except ValueError as exc:
            return _plantilla_formulario_a_mano(clave=clave, archivo=archivo, titulo=titulo or "", anio=anio or "",
                                                error=str(exc), tradicion=elegida.value)
    try:
        if a_mano:
            datos = DatosManuales(titulo=titulo or "", anio=anio_valor)
            if clave:
                vista = await servicio.previsualizar(contexto, tradicion=elegida, manual=datos, decision=decision,
                                                     serie_id=serie_id)
            else:
                vista = await servicio.previsualizar_sin_grupo(
                    tradicion=elegida, manual=datos, decision=decision, serie_id=serie_id)
        elif clave:
            vista = await servicio.previsualizar(contexto, tradicion=elegida, candidata=candidata, decision=decision,
                                                 serie_id=serie_id)
        else:
            vista = await servicio.previsualizar_sin_grupo(
                tradicion=elegida, candidata=candidata, decision=decision, serie_id=serie_id)
    except GrupoNoEncontradoError:
        return "_alta_error.html", {"texto": "Esa carpeta ya no tiene pendientes: la serie se puede crear desde Descubrir.",
                                    "codigo": "grupo_no_encontrado"}
    except AltaError as exc:
        if a_mano and getattr(exc, "codigo", "") in ("datos_invalidos", "demasiadas_parecidas"):
            return _plantilla_formulario_a_mano(clave=clave, archivo=archivo, titulo=titulo or "", anio=anio or "",
                                                error=_texto_de(exc), tradicion=elegida.value)
        return "_alta_error.html", {"texto": _texto_de(exc), "codigo": getattr(exc, "codigo", "")}
    campos = _campos_de_origen(candidata, vista.titulo, vista.anio, clave, archivo)
    if clave and consulta:
        campos.append(("consulta", consulta))             # la búsqueda de la que se parte: solo para «volver», nunca se ejecuta
    return "_alta_vista_previa.html", {
        "vista": vista, "campos_origen": campos,
        "tradicion": elegida.value, "tradicion_etiqueta": _TRADICION_LABEL[elegida], "tradiciones": _tradiciones(),
        "clave": clave, "archivo": archivo or "",
        "directo": await _vincular_directo(db, vista, archivo),
        "sin_numero": await _vincular_directo_sin_numero(db, vista, archivo),
    }


async def _vincular_directo_sin_numero(db: AsyncSession, vista, archivo: str | None) -> dict | None:
    """BL-UX8 R1: como `_vincular_directo`, para el nombre que no trae número ni es un paquete. Solo lee."""
    if not archivo or vista.accion != "crear":
        return None
    fichero = await db.get(File, UUID(archivo))
    if fichero is None or fichero.issue_id is not None or fichero.review_dismissed:
        return None
    if not sin_numero_en_el_nombre(fichero.file_name):
        return None
    return {"nombre": fichero.file_name, "formatos": FORMATOS_EN_EL_ALTA}


async def _vincular_directo(db: AsyncSession, vista, archivo: str | None) -> dict | None:
    """BL-UX3 R3: con UN archivo, serie nueva y número acreditado en el nombre, la vista previa ofrece crear y vincular de una vez.
    `None` en cualquier otro caso (la pantalla es la de siempre). Solo lee."""
    if not archivo or vista.accion != "crear" or await numero_acreditado_de_un_archivo(db, archivo) is not True:
        return None
    fichero = await db.get(File, UUID(archivo))
    numero, _ = VistaPreviaDeVinculacion._numero_del_nombre(parse_comic_filename(fichero.file_name).issue_number)
    return {"nombre": fichero.file_name, "numero": numero}


@router.post("/revisar", response_class=HTMLResponse)
async def revisar(
    request: Request,
    candidata: str | None = Form(default=None, max_length=MAX_TOKEN_CANDIDATA_SIN_GRUPO),
    titulo: str | None = Form(default=None, max_length=MAX_TITULO),
    anio: str | None = Form(default=None, max_length=100),
    clave: str | None = Form(default=None, max_length=MAX_CLAVE_GRUPO),
    tradition: ComicTradition = Form(...),
    decision: Literal["reutilizar", "crear_igualmente"] | None = Form(default=None),
    serie_id: UUID | None = Form(default=None),
    consulta: str | None = Form(default=None, max_length=200),
    archivo: str | None = Form(default=None, max_length=64),
    intencion: Literal["quiero"] | None = Form(default=None),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Paso 1: la vista previa de lo que pasaría. NO escribe nada. La tradición la elige la persona (sin valor por defecto).

    Dos orígenes, ninguno consulta fuentes en este paso: una candidata firmada al buscar (Descubrir, o el asistente de una
    carpeta, con su `clave`) o los datos a mano —título, año opcional y tradición—, con o sin la carpeta de la que se parte
    (`clave`). #189, U19."""
    plantilla, contexto = await preparar_vista_previa(
        request, db, candidata=candidata, titulo=titulo, anio=anio, clave=clave, tradition=tradition,
        decision=decision, serie_id=serie_id, consulta=consulta, archivo=archivo)
    if plantilla == "_fragmento_sin_clave":
        return _fragmento_sin_clave(request)
    # BL-QUIERO1 (R1.5): «Lo quiero» solo en Descubrir sin carpeta.
    if intencion == "quiero" and not clave and plantilla == "_alta_vista_previa.html":
        vista = contexto["vista"]
        if vista.token:
            return await _confirmacion_de_quiero(request, db, vista.token)
        contexto["campos_origen"].append(("intencion", intencion))     # aún hay que elegir (R1.4)
    return templates.TemplateResponse(request, plantilla, contexto)


CONFIRMACION_CADUCADA = "La vista previa ya no es válida o ha caducado: vuelve a buscar el título."


async def _confirmacion_de_quiero(request: Request, db: AsyncSession, token: str,
                                  **extra) -> HTMLResponse:
    """La pregunta sobre lo que firmó la vista previa (BL-QUIERO1 R2). No escribe nada."""
    alta = verificar_token_alta(token, get_settings().secret_key)
    if alta is None or alta.clave != CLAVE_SIN_GRUPO:
        return _error(request, CONFIRMACION_CADUCADA)
    titulo, anio, tradicion = alta.titulo, alta.anio, alta.tradicion
    if alta.modo == "reutilizar":
        serie = await web_quiero.serie_de(db, UUID(alta.serie_id or ""))
        if serie is None:
            return _error(request, web_quiero.SERIE_AUSENTE)
        datos = await quiero.pregunta_para_serie(db, serie)
        titulo, anio, tradicion = serie.title, serie.start_year, serie.tradition
    else:
        datos = quiero.pregunta_para_nueva(alta.fuente, alta.total)
    return await web_quiero.pregunta(
        request, db, datos, titulo=titulo, anio=anio, tradicion=tradicion,
        accion="/ui/descubrir/lo-quiero", campos=[("token", token)], buscar=True, **extra)


@router.post("/lo-quiero", response_class=HTMLResponse,
             dependencies=[Depends(require_legal_acknowledgment)])
async def lo_quiero(
    request: Request, token: str = Form(..., min_length=1, max_length=MAX_TOKEN_ALTA),
    alcance: quiero.Alcance = Form(...), numero: str = Form(default="", max_length=20),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """«Sí, lo quiero»: el alta, lo pedido y la búsqueda. Son dos operaciones seguidas (R3.5)."""
    servicio = _servicio(db)
    if servicio is None:
        return _fragmento_sin_clave(request)
    alta = verificar_token_alta(token, get_settings().secret_key)
    if alta is None or alta.clave != CLAVE_SIN_GRUPO:
        return _error(request, CONFIRMACION_CADUCADA)
    reintento = {"mensaje_error": "", "elegida": alcance.value, "numero": numero}
    # Lo elegido se comprueba ANTES del alta: algo mal escrito no deja una serie a medias.
    try:
        if alta.modo == "reutilizar":
            existente = await web_quiero.serie_de(db, UUID(alta.serie_id or ""))
            if existente is None:
                return _error(request, web_quiero.SERIE_AUSENTE)
            datos = await quiero.pregunta_para_serie(db, existente)
        else:
            datos = quiero.pregunta_para_nueva(alta.fuente, alta.total)
        elegido = quiero.validar(datos, alcance, numero)
    except quiero.PeticionNoValidaError as exc:
        return await _confirmacion_de_quiero(
            request, db, token, **{**reintento, "mensaje_error": str(exc)})
    try:
        resultado = await servicio.confirmar(token)
    except ParecidasNuevasError as exc:
        return _error(request, "Han aparecido series parecidas desde la vista previa: vuelve a "
                               "buscar el título y decide de nuevo.", parecidas=exc.nuevas)
    except AltaError as exc:
        return _error(request, _texto_de(exc))
    except Exception as exc:  # noqa: BLE001 — ver `crear`: repetir es seguro
        logger.error("descubrir.lo_quiero_fallo", error=type(exc).__name__)
        return _error(request, MENSAJE_RESULTADO_DESCONOCIDO)
    series_id = UUID(str(resultado.serie.series_id))
    creada = resultado.resultado == "creada"
    try:
        serie = await web_quiero.serie_de(db, series_id)
        if not creada:
            elegido = quiero.validar(await quiero.pregunta_para_serie(db, serie), alcance, numero)
        return await web_quiero.pedir_y_responder(
            request, db, serie, alcance, elegido, buscar=True,
            total=alta.total if creada else None, deshacer=resultado.deshacer)
    except Exception as exc:  # noqa: BLE001 — la serie ya está: se dice, con salida
        logger.error("descubrir.lo_quiero_sin_guardar", error=type(exc).__name__)
        with contextlib.suppress(Exception):
            await db.rollback()
        return templates.TemplateResponse(request, "_quiero_fallo.html", {
            "token": token, "alcance": alcance.value, "numero": numero, "series_id": series_id})


MENSAJE_RESULTADO_DESCONOCIDO = (
    "No se sabe si la serie llegó a crearse. No la des por hecha ni por fallida: comprueba el resultado. Repetirlo es "
    "seguro: si ya se creó verás la misma serie y no se duplica.")


MENSAJE_NUMERO_POR_COMPROBAR = (
    "Hay que comprobar el número de este archivo: repite la vista previa, crea la serie y revisa después el vínculo. "
    "No se ha creado ni vinculado nada.")


@router.post("/crear", response_class=HTMLResponse)
async def crear(
    request: Request,
    token: str = Form(..., min_length=1, max_length=MAX_TOKEN_ALTA),
    candidata: str | None = Form(default=None, max_length=MAX_TOKEN_CANDIDATA_SIN_GRUPO),
    titulo: str | None = Form(default=None, max_length=MAX_TITULO),
    anio: str | None = Form(default=None, max_length=100),
    clave: str | None = Form(default=None, max_length=MAX_CLAVE_GRUPO),
    tradition: ComicTradition | None = Form(default=None),
    archivo: str | None = Form(default=None, max_length=64),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Paso 2: ejecuta EXACTAMENTE lo que enseñó la vista previa (solo el token). Ya no acepta los datos de la serie.

    Escribe como mucho UNA fila de `series` y su comprobante; no vincula ni toca archivos. Si el alta parte de una carpeta
    (el grupo va DENTRO del token firmado), el resultado ofrece pasar a la revisión de archivos (#119), que tiene su propia
    confirmación; sin carpeta dice que no hay nada que vincular."""
    servicio = _servicio(db)
    if servicio is None:
        return _fragmento_sin_clave(request)
    try:
        anio_valor = _anio_de(anio)
    except ValueError:
        anio_valor = None
    origen = _campos_de_origen(candidata, titulo, anio_valor, clave, archivo)
    try:
        resultado = await servicio.confirmar(token)
    except ParecidasNuevasError as exc:
        return _error(request, "Han aparecido series parecidas desde la vista previa: revísalas y decide de nuevo.",
                      parecidas=exc.nuevas, campos_origen=origen,
                      tradicion=tradition.value if tradition else None, tradiciones=_tradiciones(), clave=clave)
    except AltaError as exc:
        return _error(request, _texto_de(exc))
    except Exception as exc:  # noqa: BLE001 — nada llega al coleccionista como un 500 sin explicar
        # Un fallo que no es del contrato (la conexión, p. ej.): no se sabe si se llegó a crear. El mismo token es
        # idempotente (comprobante en `alta_operaciones`): repetirlo devuelve la serie o la crea UNA vez. Se registra
        # solo el TIPO: el mensaje puede llevar el título o el token.
        logger.error("descubrir.crear_fallo", error=type(exc).__name__)
        return templates.TemplateResponse(request, "_alta_error.html", {
            "texto": MENSAJE_RESULTADO_DESCONOCIDO, "reintentar_token": token, "campos_origen": origen,
            "tradicion": tradition.value if tradition else None, "clave": clave})
    secreto = get_settings().secret_key
    grupo = grupo_de_un_token(token, secreto)
    # BL-ALTA1 (R5): con alcance «un archivo» (lo dice el token firmado, no el formulario), el siguiente paso depende de
    # si el número de ese archivo está acreditado.
    archivo_firmado = archivo_de_un_token(token, secreto)
    estado = await estado_del_numero_de_un_archivo(db, archivo_firmado) if archivo_firmado else None
    acreditado = None if estado is None else estado == "acreditado"
    # BL-UX2: si el nombre no trae número, se ofrece decir qué es (obra entera o tomo suelto).
    opciones = (await opciones_sin_numero(db, archivo_firmado, UUID(str(resultado.serie.series_id)))
                if acreditado is False else None)
    return templates.TemplateResponse(request, "_alta_resultado.html", {
        "r": resultado, "grupo": grupo, "archivo": archivo_firmado or "", "acreditado": acreditado,
        "por_comprobar": estado == "por_comprobar", "opciones": opciones})


@router.post("/crear-y-vincular", response_class=HTMLResponse)
async def crear_y_vincular(
    request: Request, token: str = Form(..., min_length=1, max_length=MAX_TOKEN_ALTA),
    que: Literal["obra", "suelto"] | None = Form(default=None),
    titulo: str = Form(default="", max_length=1000),
    formato: str = Form(default="", max_length=32),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """BL-UX3 R3 y BL-UX8 (con `que`: el nombre no trae número): crea la serie (con el token de la vista previa) y vincula SU archivo, sin moverlo ni renombrarlo.
    Son dos operaciones seguidas, no una transacción: si falla la segunda, la serie queda creada y se dice.
    El archivo sale del token firmado, nunca del formulario."""
    servicio = _servicio(db)
    if servicio is None:
        return _fragmento_sin_clave(request)
    secreto = get_settings().secret_key
    grupo, archivo = grupo_de_un_token(token, secreto), archivo_de_un_token(token, secreto)
    if not grupo or not archivo:
        return _error(request, "Esta acción solo vale para un archivo de «Por revisar»: repite la vista previa.")
    # BL-INT7b-4 (E5): se comprueba ANTES de crear la serie; la página pudo abrirse antes, o la petición ser directa.
    if await estado_del_numero_de_un_archivo(db, archivo) == "por_comprobar":
        return _error(request, MENSAJE_NUMERO_POR_COMPROBAR)
    try:
        resultado = await servicio.confirmar(token)
    except ParecidasNuevasError:
        return _error(request, "Han aparecido series parecidas desde la vista previa: revísalas y decide de nuevo.")
    except AltaError as exc:
        return _error(request, _texto_de(exc))
    except Exception as exc:  # noqa: BLE001 — ver `crear`: el mismo token es idempotente
        logger.error("descubrir.crear_y_vincular_fallo", error=type(exc).__name__)
        return templates.TemplateResponse(request, "_alta_error.html", {"texto": MENSAJE_RESULTADO_DESCONOCIDO, "reintentar_token": token})
    serie = resultado.serie
    base = {"titulo": serie.titulo, "series_id": serie.series_id, "archivo": archivo, "grupo": grupo, "recontar_menu": RECONTAR_MENU,
            "deshacer": resultado.deshacer}
    fichero = await db.get(File, UUID(archivo))
    if fichero is not None and fichero.issue_id is not None:
        return templates.TemplateResponse(request, "_alta_vinculada.html", {**base, "estado": "ya", "nombre": fichero.file_name})
    if que is not None:
        return await _vincular_tomo(request, db, base, que=que, titulo=titulo, formato=formato)
    try:
        contexto = contexto_de_alcance(grupo, archivo)
        previa = await VistaPreviaDeVinculacion(db, secret=secreto).previsualizar(
            contexto, UUID(str(serie.series_id)), marcados={archivo})
        if not previa.token:
            raise ValueError(previa.motivo_sin_token or "sin token")
        informe = await ejecutar_vinculacion(db, previa.token)
        nombre = fichero.file_name if fichero is not None else ""
        numero = next((a.numero for a in previa.archivos if a.id == archivo), None)
        return templates.TemplateResponse(request, "_alta_vinculada.html", {
            **base, "estado": "hecho", "nombre": nombre, "numero": numero, "informe": informe})
    except Exception as exc:  # noqa: BLE001 — la serie ya existe: se dice, con salidas
        logger.warning("descubrir.crear_y_vincular_sin_vinculo", error=type(exc).__name__)
        with contextlib.suppress(Exception):
            await db.rollback()
        motivo = exc.detail.get("mensaje") if isinstance(exc, HTTPException) and isinstance(exc.detail, dict) else None
        return templates.TemplateResponse(request, "_alta_vinculada.html", {
            **base, "estado": "parcial", "motivo": motivo or "no se pudo completar la revisión"})


async def _vincular_tomo(
    request: Request, db: AsyncSession, base: dict, *, que: str, titulo: str, formato: str,
) -> HTMLResponse:
    """BL-UX8 R4: la serie ya está creada; vincula el archivo sin número. Si falla, ofrece las opciones de BL-UX2."""
    archivo, serie_id = UUID(base["archivo"]), UUID(str(base["series_id"]))
    fichero = await db.get(File, archivo)
    nombre = fichero.file_name if fichero is not None else ""
    try:
        await vincular_sin_numero(db, file_id=archivo, series_id=serie_id, que=que, titulo=titulo, formato=formato)
        # Antes de responder: el menú pide su contador en cuanto llega la respuesta.
        await db.commit()
    except Exception as exc:  # noqa: BLE001 — la serie ya existe: se dice, con salidas
        logger.warning("descubrir.crear_y_vincular_sin_vinculo", error=type(exc).__name__)
        with contextlib.suppress(Exception):
            await db.rollback()
        motivo = str(exc) if isinstance(exc, SinNumeroError) else "No se pudo completar."
        return templates.TemplateResponse(request, "_alta_vinculada.html", {
            **base, "estado": "parcial", "motivo": motivo.rstrip("."), "clave": base["grupo"],
            "opciones": await opciones_sin_numero(db, base["archivo"], serie_id)})
    return templates.TemplateResponse(request, "_alta_vinculada.html", {
        **base, "estado": "hecho", "nombre": nombre, "como": "obra entera" if que == "obra" else "tomo suelto"})


_MOTIVOS_DE_NO_DESHACER = {
    "no_creada_por_esta_operacion": "Esa serie no la creó esta operación, así que no se puede deshacer desde aquí.",
    "tiene_archivos": "La serie ya tiene archivos vinculados, así que no se puede deshacer.",
    "tiene_numeros": "La serie ya tiene números, así que no se puede deshacer.",
    "operacion_viva": "La serie tiene una operación en curso: espera a que termine.",
    "tiene_deseados": "La serie ya tiene deseados o una política de búsqueda, así que no se puede deshacer.",
}


@router.post("/deshacer", response_class=HTMLResponse)
async def deshacer(
    request: Request, series_id: UUID = Form(...), operacion_id: UUID = Form(...),
    con_deseos: bool = Form(default=False),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Deshace el alta SOLO si la creó esa operación y nada depende de la serie (lo comprueba el servicio)."""
    servicio = _servicio(db)
    if servicio is None:
        return _fragmento_sin_clave(request)
    try:
        extra = {"con_deseos": True, "ocupada": quiero.en_marcha} if con_deseos else {}
        hecho = await servicio.deshacer(series_id, operacion_id, **extra)
    except NoSePuedeDeshacerError as exc:
        # BL-QUIERO1 (R7): al deshacer un «Lo quiero», la salida es Deseados.
        if con_deseos and exc.motivo != "no_creada_por_esta_operacion":
            return templates.TemplateResponse(
                request, "_quiero_no_deshecho.html", {"series_id": series_id})
        return _error(request, _MOTIVOS_DE_NO_DESHACER.get(exc.motivo, "No se puede deshacer."))
    except AltaError as exc:
        return _error(request, _texto_de(exc))
    return templates.TemplateResponse(request, "_alta_deshecha.html", {"hecho": hecho})
