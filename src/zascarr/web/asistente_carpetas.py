# ruff: noqa: E501
"""Asistente «Elegir la serie de una carpeta», primer paso (#118, MIT-M3-US01): descubrir o crear desde un grupo.

Es el primer paso del asistente de la rebanada 2e sobre los servicios 2a–2d: **no hay otro asistente paralelo** y este
módulo no tiene lógica de negocio propia. Pinta lo que ya calculan `DescubrimientoDeGrupo` (2a) y `buscar_a_ritmo`
(el mismo ritmo de cortesía que `POST /api/revision/descubrir`).

Qué hace y qué NO hace (criterios de #118):
- **Abrir** el asistente enseña el grupo y una consulta propuesta editable. No consulta ninguna fuente.
- **Buscar** es a petición, con la consulta que la persona ve (propuesta o editada) y sin crear ni vincular nada.
- **Elegir** una candidata (o dar los datos a mano) exige la tradición explícita, conserva el grupo y **no crea la
  serie**: devuelve el resumen de la elección. La vista previa del alta y la confirmación son #119.
- El camino **a mano** se abre sin consultar fuentes ni necesitar claves.

Los fallos recuperables se pintan dentro de la página con 200 (htmx no sustituye una respuesta 4xx).
"""
from __future__ import annotations

from urllib.parse import urlencode
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.api.revision import buscar_a_ritmo
from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.models import ComicTradition, File, MetadataSource
from zascarr.services.alta_serie import AltaDeSerie
from zascarr.services.descubrimiento_grupo import (
    DescubrimientoDeGrupo,
    GrupoNoEncontradoError,
    RespuestaDescubrir,
    tradiciones_de_la_carpeta,
)
from zascarr.services.discovery import (
    CAPACIDAD_BUSQUEDA,
    FUENTE_APAGADA,
    FUENTE_CONFIGURACION_INCOMPLETA,
    FUENTE_FALLO_TRANSITORIO,
    FUENTE_LIMITE_DE_CORTESIA,
    FUENTE_OK,
    FUENTE_SIN_RESULTADOS,
    EstadoFuente,
    fuentes_encendidas,
)
from zascarr.services.portada_comparacion import comparar_portada_con_numero
from zascarr.services.portada_fuente import (
    EstadoPortadaNumero,
    ResultadoPortadaNumero,
    fuentes_activas_con_portada_de_numero,
    portada_de_numero_en_fuente,
)
from zascarr.services.portada_numero import puede_tener_previa, ruta_previa_de_archivo
from zascarr.services.review import ReviewService
from zascarr.services.revision_carpetas import RevisionCarpetas
from zascarr.services.tokens_revision import (
    MAX_CLAVE_GRUPO,
    MAX_TITULO,
    MAX_TOKEN_CANDIDATA,
    contexto_de_alcance,
    verificar_token_candidata,
)
from zascarr.services.tomo_sin_numero import (
    SinNumeroError,
    opciones_sin_numero,
    vincular_sin_numero,
)
from zascarr.services.tradicion_clara import tradicion_clara
from zascarr.services.vinculacion_previa import (
    estado_del_numero_de_un_archivo,
    numero_del_archivo_pendiente,
)
from zascarr.utils.url_portada import es_url_de_portada_permitida
from zascarr.web.descubrir_texto import detalles_visibles
from zascarr.web.discovery import cover_host_allowed, preparar_vista_previa
from zascarr.web.library import _TRADICION_LABEL
from zascarr.web.pendientes import RECONTAR_MENU
from zascarr.web.routes import crear_templates

templates = crear_templates()

router = APIRouter(prefix="/ui/pendientes/carpetas/asistente", tags=["ui"])

RUTA = "/ui/pendientes/carpetas/asistente"

_NOMBRE_FUENTE = {
    "comic_vine": "Comic Vine", "anilist": "AniList", "tebeosfera": "Tebeosfera",
    "gcd": "GCD", "metron": "Metron", "open_library": "Open Library",
    "fandom_dc": "DC Database", "fandom_marvel": "Marvel Database"}

#: Estados del conjunto cerrado #133 que implican que la fuente SÍ llegó a consultarse (o se
#: intentó). Los demás (apagada, sin configurar) no generan tráfico.
_ESTADOS_QUE_CONSULTAN = (FUENTE_OK, FUENTE_SIN_RESULTADOS, FUENTE_FALLO_TRANSITORIO, FUENTE_LIMITE_DE_CORTESIA)

#: Prefijo del aviso del servicio que no tiene estado por fuente (resultado que no se puede firmar).
_PREFIJO_DE_OMISION = "Se han omitido"

MENSAJE_SIN_CLAVE = "ZascArr no tiene clave para firmar lo que ves: reinícialo e inténtalo de nuevo."
MENSAJE_BUSQUEDA_CADUCADA = ("Esa búsqueda ya no vale (ha caducado o no es de esta carpeta). "
                         "Vuelve a buscar para elegir de nuevo.")
MENSAJE_FALTA_TRADICION = "Elige la tradición antes de continuar: ninguna se da por buena."
#: U19 (ficha §6.4). Volver nunca lanza una búsqueda: lo que no se puede reconstruir sin consultar fuentes se dice.
MENSAJE_ELECCION_CADUCADA = ("Lo que elegiste caducó (se conserva 15 minutos) o no es de esta carpeta. Vuelve a buscar: no se "
                             "hace sola, porque consultaría las fuentes.")
MENSAJE_TRADICION_NO_VALE = "La tradición no es válida: vuelve a elegirla."
MENSAJE_DECISION_YA_NO_VALE = ("Lo que habías decidido sobre las series parecidas ya no vale, porque esas series han cambiado. "
                               "Decide de nuevo.")
MENSAJE_FALTAN_DATOS = "Faltan los datos para preparar el alta: vuelve a elegir la serie."
#: BL-ALTA1 (R2/R8): el archivo ya no existe, está vinculado o ignorado, no es de esa carpeta o su id no vale.
MENSAJE_ARCHIVO_NO_PENDIENTE = "Ese archivo ya no está pendiente."


def _archivo_valido(archivo: str | None) -> str:
    """El id canónico del archivo, `""` si no hay alcance de archivo, o `None` si lo que llegó no es un id."""
    texto = (archivo or "").strip()
    if not texto:
        return ""
    try:
        return str(UUID(texto))
    except ValueError:
        return None


def _alcance(clave: str, archivo: str | None) -> tuple[str | None, str | None]:
    """(contexto firmado, id del archivo) de la petición. Sin archivo, el contexto es la propia `clave`. El contexto es `None`
    si el id del archivo no vale o si, con él, el contexto no cabe en lo que firman los tokens (carpeta de ruta enorme)."""
    id_ = _archivo_valido(archivo)
    if id_ is None:
        return None, None
    contexto = contexto_de_alcance(clave, id_ or None)
    return (contexto if len(contexto) <= MAX_CLAVE_GRUPO else None), id_


def _tradiciones() -> list[tuple[str, str]]:
    return [(t.value, _TRADICION_LABEL[t]) for t in ComicTradition]


def _etiqueta_de_tradicion(valor: str) -> str:
    try:
        return _TRADICION_LABEL[ComicTradition(valor)]
    except ValueError:
        return valor


def _sin_cache(resp: HTMLResponse) -> HTMLResponse:
    resp.headers["Cache-Control"] = "no-store"
    return resp


def _fragmento_error(request: Request, texto: str) -> HTMLResponse:
    return _sin_cache(templates.TemplateResponse(request, "_asistente_error.html", {"texto": texto}))


def _pista_de_carpeta(clave: str, tradiciones: list[str]) -> dict | None:
    """«La carpeta X suele guardar: …». Una pista de lectura: no marca ninguna opción."""
    if not tradiciones:
        return None
    return {"carpeta": clave.split("/", 1)[0], "etiquetas": [_etiqueta_de_tradicion(t) for t in tradiciones]}


async def _pagina(request: Request, db: AsyncSession, clave: str, *, manual_abierto: bool = False,
                  consulta: str = "", archivo: str = "", buscar: bool = False, titulo: str = "") -> HTMLResponse:
    contexto, id_ = _alcance(clave, archivo)
    apertura = None
    if contexto is not None:
        try:
            apertura = await DescubrimientoDeGrupo(db, secret=get_settings().secret_key or "").abrir(contexto)
        except GrupoNoEncontradoError:
            apertura = None
    if apertura is None:
        resp = templates.TemplateResponse(
            request, "asistente_carpeta.html",
            # `archivo` solo cuenta aquí como «hubo alcance de archivo» (aunque su id no valiera): el aviso es el del archivo.
            {"apertura": None, "clave": clave, "archivo": id_ or (archivo or "").strip()}, status_code=404)
        return _sin_cache(resp)
    # UXA-11 (#1128): sin fuentes encendidas, o sin título que proponer, buscar fuera no lleva a nada:
    # la acción principal pasa a ser elegir una serie que ya está en la biblioteca.
    n_fuentes = fuentes_encendidas(get_settings())
    return _sin_cache(templates.TemplateResponse(request, "asistente_carpeta.html", {
        "n_fuentes": n_fuentes,
        "local_primero": n_fuentes == 0 or not apertura.consulta_propuesta,
        "apertura": apertura, "clave": clave, "archivo": id_ or "",
        "pista": _pista_de_carpeta(clave, apertura.tradiciones_de_la_carpeta),
        "manual_abierto": manual_abierto, "tradiciones": _tradiciones(),
        "titulo": titulo or apertura.consulta_propuesta, "anio": "", "error": None, "tradicion_elegida": "",
        "consulta_escrita": consulta,
        # BL-UX3 R1: solo con alcance «un archivo», alguna fuente encendida y un título que proponer. La búsqueda la pide la
        # propia página al cargarse; abrir no consulta nada en el servidor.
        "buscar_al_abrir": bool(buscar and id_ and n_fuentes > 0 and apertura.consulta_propuesta and not consulta),
    }))


@router.get("", response_class=HTMLResponse)
async def abrir(
    request: Request, clave: str = Query(..., min_length=1, max_length=MAX_CLAVE_GRUPO),
    consulta: str = Query(default="", max_length=200), archivo: str = Query(default="", max_length=64),
    buscar: str = Query(default="", max_length=1), db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Abre el asistente sobre un grupo (o, con `archivo`, sobre UN archivo de él: BL-ALTA1). **No consulta ninguna fuente** (ni usa la red). `consulta` (U19, al volver) solo
    rellena el campo de búsqueda: nunca la ejecuta."""
    return await _pagina(request, db, clave, consulta=consulta, archivo=archivo, buscar=buscar == "1")


def _detalles_de(r) -> dict[str, EstadoFuente]:
    """Los detalles por fuente. Si un contrato antiguo solo trae `fuentes`, se completa el estado
    sin inventar motivo ni plazo (la UI no deduce causas)."""
    if r.detalles:
        return r.detalles
    return {nombre: EstadoFuente(fuente=nombre, capacidad=CAPACIDAD_BUSQUEDA, estado=estado)
            for nombre, estado in r.fuentes.items()}


@router.post("/buscar", response_class=HTMLResponse)
async def buscar(
    request: Request,
    clave: str = Form(..., min_length=1, max_length=MAX_CLAVE_GRUPO),
    consulta: str = Form(default="", max_length=200),
    archivo: str = Form(default="", max_length=64),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Busca en las fuentes, A PETICIÓN y con la consulta que la persona ve. No crea series ni vincula archivos."""
    contexto, id_ = _alcance(clave, archivo)
    if contexto is None or (id_ and await RevisionCarpetas(db).archivos_del_grupo(contexto) is None):
        return _fragmento_error(request, MENSAJE_ARCHIVO_NO_PENDIENTE)       # sin consultar ninguna fuente
    ajustes = get_settings()
    archivo_row = await db.get(File, UUID(id_)) if id_ else None
    numero_leido = None
    numero_por_comprobar = False
    con_portada_archivo = False
    if archivo_row is not None:
        numero_leido, numero_por_comprobar = numero_del_archivo_pendiente(archivo_row)
        con_portada_archivo = puede_tener_previa(
            archivo_row.file_path, (archivo_row.metadata_ or {}).get("formato_contenido"),
            lector_rar=getattr(ajustes, "lector_rar_enabled", True))
    comun = {
        "clave": clave, "archivo": id_ or "",
        "archivo_nombre": archivo_row.file_name if archivo_row is not None else None,
        "numero_leido": numero_leido, "numero_por_comprobar": numero_por_comprobar,
        "con_portada_archivo": con_portada_archivo,
        "fuentes_con_portada": fuentes_activas_con_portada_de_numero(ajustes),
    }
    try:
        r: RespuestaDescubrir = await buscar_a_ritmo(db, contexto, consulta)
    except HTTPException as e:
        espera = e.headers.get("Retry-After") if e.headers else None
        return _sin_cache(templates.TemplateResponse(request, "_asistente_resultados.html", {
            "error": str(e.detail), "espera": espera, "r": None, **comun}))
    fuentes = [
        {"nombre": d.fuente, "capacidad": d.capacidad, "estado": d.estado, "chip": d.chip,
         "texto": d.texto, "motivo": d.motivo, "reintentar_en": d.reintentar_en}
        for d in detalles_visibles(_detalles_de(r))
    ]
    respondieron = [f["nombre"] for f in fuentes if f["estado"] in (FUENTE_OK, FUENTE_SIN_RESULTADOS)]
    con_error = [f for f in fuentes if f["estado"] == FUENTE_FALLO_TRANSITORIO]
    con_limite = [f for f in fuentes if f["estado"] == FUENTE_LIMITE_DE_CORTESIA]
    sin_configurar = [f for f in fuentes if f["estado"] == FUENTE_CONFIGURACION_INCOMPLETA]
    apagadas = [f for f in fuentes if f["estado"] == FUENTE_APAGADA]
    hubo_consulta = any(f["estado"] in _ESTADOS_QUE_CONSULTAN for f in fuentes)
    # El estado de cada fuente ya se pinta desde `detalles` (con motivo y reintento); de los avisos
    # del servicio solo se conserva lo que NO tiene estado por fuente: resultados omitidos al firmar.
    avisos_de_omision = [a for a in r.avisos if a.startswith(_PREFIJO_DE_OMISION)]
    return _sin_cache(templates.TemplateResponse(request, "_asistente_resultados.html", {
        "error": None, "espera": None, "r": r, "fuentes": fuentes,
        "con_error": con_error, "con_limite": con_limite, "sin_configurar": sin_configurar,
        "apagadas": apagadas, "respondieron": respondieron, "hubo_consulta": hubo_consulta,
        "avisos_de_omision": avisos_de_omision,
        "tradiciones": _tradiciones(),
        "pista": _pista_de_carpeta(clave, tradiciones_de_la_carpeta(clave)),
        "etiqueta_de_tradicion": _etiqueta_de_tradicion,
        "nombre_fuente": lambda v: _NOMBRE_FUENTE.get(v, v),
        **comun,
    }))


def _mensaje_portada(resultado: ResultadoPortadaNumero, numero: str) -> str | None:
    """Lo que se dice cuando no hay dos portadas que enseñar. Sin veredicto de parecido."""
    estado = resultado.estado
    if estado is EstadoPortadaNumero.OK:
        return None
    if estado is EstadoPortadaNumero.SIN_NUMERO:
        return f"Esta fuente no tiene el nº {numero}."
    if estado is EstadoPortadaNumero.SIN_PORTADA:
        return f"Esta fuente no tiene la portada del nº {numero}."
    if estado is EstadoPortadaNumero.NO_SOPORTADA:
        return "Esta fuente no ofrece la portada de los números."
    if estado is EstadoPortadaNumero.APAGADA:
        return "Esta fuente está apagada en Ajustes."
    if estado is EstadoPortadaNumero.SIN_CONFIGURAR:
        return "Esta fuente no tiene su clave configurada."
    if estado is EstadoPortadaNumero.CORTESIA:
        espera = f" en {round(resultado.espera_s)} s" if resultado.espera_s else ""
        return f"La fuente ha pedido esperar. Vuelve a intentarlo{espera}."
    return "No se ha podido consultar esta fuente. Vuelve a intentarlo."


@router.post("/comparar-portada", response_class=HTMLResponse)
async def comparar_portada(
    request: Request,
    clave: str = Form(..., min_length=1, max_length=MAX_CLAVE_GRUPO),
    archivo: str = Form(default="", max_length=64),
    candidata_comparar: str = Form(..., min_length=1, max_length=MAX_TOKEN_CANDIDATA),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """BL-PORT9: pide y enseña la portada del número en la fuente de una candidata.

    Solo lee: no crea series ni vinculación. Si el dHash de las dos imágenes está dentro del
    umbral medido, añade la pista positiva de coincidencia; si no, no afirma nada y deja las dos
    portadas para que la persona decida.
    """
    contexto, id_ = _alcance(clave, archivo)
    if contexto is None or not id_:
        return _fragmento_error(request, MENSAJE_ARCHIVO_NO_PENDIENTE)
    ajustes = get_settings()
    secreto = ajustes.secret_key
    if not secreto:
        return _fragmento_error(request, MENSAJE_SIN_CLAVE)
    firmada = verificar_token_candidata(candidata_comparar, contexto, secreto)
    if firmada is None:
        return _fragmento_error(request, MENSAJE_BUSQUEDA_CADUCADA)
    if await RevisionCarpetas(db).archivos_del_grupo(contexto) is None:
        return _fragmento_error(request, MENSAJE_ARCHIVO_NO_PENDIENTE)
    archivo_row = await db.get(File, UUID(id_))
    if archivo_row is None or archivo_row.issue_id is not None or archivo_row.review_dismissed:
        return _fragmento_error(request, MENSAJE_ARCHIVO_NO_PENDIENTE)
    archivo_nombre = archivo_row.file_name
    numero, _por_confirmar = numero_del_archivo_pendiente(archivo_row)
    if numero is None:
        return _sin_cache(templates.TemplateResponse(request, "_comparar_portada.html", {
            "archivo": id_, "archivo_nombre": archivo_nombre, "numero": None,
            "mensaje": "Este archivo no tiene un número que comparar."}))
    ruta_local = await ruta_previa_de_archivo(db, UUID(id_))
    if ruta_local is None:
        return _sin_cache(templates.TemplateResponse(request, "_comparar_portada.html", {
            "archivo": id_, "archivo_nombre": archivo_nombre, "numero": numero,
            "mensaje": "Este archivo no tiene una portada que comparar."}))
    resultado = await portada_de_numero_en_fuente(
        firmada.fuente, firmada.id_externo, numero, settings=ajustes)
    if resultado.estado is EstadoPortadaNumero.OK and resultado.url:
        fuente = MetadataSource(firmada.fuente)
        if (not es_url_de_portada_permitida(resultado.url)
                or not cover_host_allowed(resultado.url, fuente)):
            resultado = ResultadoPortadaNumero(EstadoPortadaNumero.SIN_PORTADA)
    mensaje = _mensaje_portada(resultado, numero)
    portada_fuente = None
    if resultado.estado is EstadoPortadaNumero.OK and resultado.url:
        portada_fuente = "/ui/descubrir/portada?" + urlencode(
            {"url": resultado.url, "source": firmada.fuente})
    coincide = None
    if portada_fuente and resultado.url:
        coincide = await comparar_portada_con_numero(
            ruta_local, resultado.url, settings=ajustes)
    return _sin_cache(templates.TemplateResponse(request, "_comparar_portada.html", {
        "archivo": id_, "archivo_nombre": archivo_nombre, "numero": numero,
        "portada_local": f"/ui/pendientes/{id_}/portada",
        "portada_fuente": portada_fuente, "coincide": coincide, "mensaje": mensaje,
        "fuente_nombre": _NOMBRE_FUENTE.get(firmada.fuente, firmada.fuente),
        "candidata_titulo": firmada.titulo,
    }))


@router.get("/manual", response_class=HTMLResponse)
async def manual(
    request: Request, clave: str = Query(..., min_length=1, max_length=MAX_CLAVE_GRUPO),
    titulo: str = Query(default="", max_length=MAX_TITULO), archivo: str = Query(default="", max_length=64),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """El formulario a mano. **No consulta fuentes ni necesita sus claves**; solo lee el grupo para precargar el título."""
    if "hx-request" not in request.headers:
        # Un enlace directo (sin htmx): la página completa con el formulario ya abierto, no un fragmento suelto.
        return await _pagina(request, db, clave, manual_abierto=True, archivo=archivo, titulo=titulo)
    contexto, id_ = _alcance(clave, archivo)
    if contexto is None:
        return _fragmento_error(request, MENSAJE_ARCHIVO_NO_PENDIENTE)
    propuesta = titulo
    try:
        if not propuesta:
            propuesta = (await DescubrimientoDeGrupo(db, secret="").abrir(contexto)).consulta_propuesta
    except GrupoNoEncontradoError:
        return _fragmento_error(request, MENSAJE_ARCHIVO_NO_PENDIENTE if id_ else "Esa carpeta ya no tiene pendientes.")
    return _sin_cache(templates.TemplateResponse(request, "_asistente_manual.html", {
        "clave": clave, "archivo": id_ or "", "titulo": propuesta, "anio": "", "error": None, "tradicion_elegida": "",
        "tradiciones": _tradiciones(),
        "pista": _pista_de_carpeta(clave, tradiciones_de_la_carpeta(clave)),
    }))


@router.post("/elegir", response_class=HTMLResponse)
async def elegir(
    request: Request,
    clave: str = Form(..., min_length=1, max_length=MAX_CLAVE_GRUPO),
    candidata: str = Form(..., min_length=1, max_length=MAX_TOKEN_CANDIDATA),
    tradition: str | None = Form(default=None, max_length=40),
    consulta: str = Form(default="", max_length=200),
    archivo: str = Form(default="", max_length=64),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Anota la elección de una candidata de fuente con la tradición que ELIGE la persona y enseña la VISTA PREVIA del alta
    (U19, D2). **Elegir no crea la serie ni vincula archivos**: la vista previa es de solo lectura y crear es su botón, con su
    propio token; vincular es otro paso con su propia revisión y confirmación. Conserva el grupo de origen."""
    contexto, id_ = _alcance(clave, archivo)
    if contexto is None:
        return _fragmento_error(request, MENSAJE_ARCHIVO_NO_PENDIENTE)
    pista = _pista_de_carpeta(clave, tradiciones_de_la_carpeta(clave))
    tradicion = None
    if tradition:
        try:
            tradicion = ComicTradition(tradition)
        except ValueError:
            return _fragmento_error(request, "La tradición elegida no es válida: elige una de la lista.")
    secreto = get_settings().secret_key
    if not secreto:
        return _fragmento_error(request, MENSAJE_SIN_CLAVE)
    firmada = verificar_token_candidata(candidata, contexto, secreto)
    if firmada is None:
        return _fragmento_error(request, MENSAJE_BUSQUEDA_CADUCADA)
    clara = None
    if tradicion is None:
        # BL-UX3 R2 (D2): si la fuente y la carpeta dejan clara la tradición, se aplica (visible y cambiable en la vista previa).
        clara = tradicion_clara(firmada.tradicion, firmada.procedencia, tradiciones_de_la_carpeta(clave))
        if clara is not None:
            tradicion = ComicTradition(clara.valor)
    if tradicion is None:
        # La tradición se pide en el paso de confirmación, no en la tarjeta de resultados.
        return _sin_cache(templates.TemplateResponse(request, "_asistente_tradicion.html", {
            "clave": clave, "archivo": id_ or "", "candidata": candidata, "consulta": consulta,
            "titulo": firmada.titulo, "anio": firmada.anio,
            "sugerida": _etiqueta_de_tradicion(firmada.tradicion) if firmada.tradicion else None,
            "procedencia": firmada.procedencia,
            "tradiciones": _tradiciones(), "pista": pista,
            "contexto_campos": [],
        }))
    plantilla, contexto = await preparar_vista_previa(
        request, db, candidata=candidata, titulo=None, anio=None, clave=clave, tradition=tradicion, consulta=consulta,
        archivo=id_ or None)
    if plantilla == "_fragmento_sin_clave":
        return _fragmento_error(request, MENSAJE_SIN_CLAVE)
    return _sin_cache(templates.TemplateResponse(request, "_asistente_eleccion.html", {
        **contexto, "plantilla": plantilla, "clave": clave, "archivo": id_ or "", "origen": "fuente", "candidata": candidata,
        "tradition": tradicion.value, "consulta": consulta,
        "eleccion_fuente": _NOMBRE_FUENTE.get(firmada.fuente, firmada.fuente), "eleccion_titulo": firmada.titulo,
        "eleccion_anio": firmada.anio, "eleccion_tradicion": _TRADICION_LABEL[tradicion],
        "eleccion_sugerida": None if clara else (_etiqueta_de_tradicion(firmada.tradicion) if firmada.tradicion else None),
        "tradicion_clara": None if clara is None else {"motivo": clara.motivo, "carpeta": clave.split("/", 1)[0]}}))


# ── U19: volver sin perder la elección (ficha §6.4) ──────────────────────────────────────────────

def _pagina_alta(request: Request, **ctx) -> HTMLResponse:
    return _sin_cache(templates.TemplateResponse(request, "asistente_alta.html", ctx))


@router.get("/alta", response_class=HTMLResponse)
async def alta_previa(
    request: Request,
    clave: str = Query(..., min_length=1, max_length=MAX_CLAVE_GRUPO),
    candidata: str | None = Query(default=None, max_length=MAX_TOKEN_CANDIDATA),
    titulo: str | None = Query(default=None, max_length=MAX_TITULO),
    anio: str | None = Query(default=None, max_length=100),
    tradition: str = Query(default="", max_length=40),
    consulta: str = Query(default="", max_length=200),
    decision: str = Query(default="", max_length=20),
    serie_id: str = Query(default="", max_length=64),
    archivo: str = Query(default="", max_length=64),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Reconstruye la VISTA PREVIA del alta de una elección (candidata firmada o datos a mano). **Solo lectura**: no crea
    nada, no consulta fuentes y se puede recargar. La candidata firmada es la única referencia a lo elegido; si caducó o no es
    de esta carpeta se dice y se ofrece volver a buscar (sin buscar). Crear la serie sigue siendo el botón de la vista previa.

    Conserva también la decisión ya tomada entre series parecidas («es esta» o «crear otra»), **revalidándola**: si las parecidas
    cambiaron y ya no vale, se dice y se vuelve a la pantalla de decidir; nunca se da por buena en silencio."""
    contexto, id_ = _alcance(clave, archivo)
    base = {"clave": clave, "archivo": id_ or "", "consulta": consulta}
    if contexto is None:
        return _pagina_alta(request, **base, aviso=MENSAJE_ARCHIVO_NO_PENDIENTE)
    secreto = get_settings().secret_key
    if not secreto:
        return _pagina_alta(request, **base, aviso=MENSAJE_SIN_CLAVE)
    try:
        elegida = ComicTradition(tradition)
    except ValueError:
        return _pagina_alta(request, **base, aviso=MENSAJE_TRADICION_NO_VALE)
    if candidata:
        if verificar_token_candidata(candidata, contexto, secreto) is None:
            return _pagina_alta(request, **base, aviso=MENSAJE_ELECCION_CADUCADA)
    elif not (titulo or "").strip():
        return _pagina_alta(request, **base, aviso=MENSAJE_FALTAN_DATOS)
    decidida = decision if decision in ("reutilizar", "crear_igualmente") else None
    elegida_id = _uuid_o_none(serie_id) if decidida == "reutilizar" else None
    if decidida == "reutilizar" and elegida_id is None:
        decidida = None
    plantilla, contexto = await preparar_vista_previa(
        request, db, candidata=candidata, titulo=titulo, anio=anio, clave=clave, tradition=elegida,
        decision=decidida, serie_id=elegida_id, consulta=consulta, archivo=id_ or None)
    aviso_decision = None
    if decidida and plantilla == "_alta_error.html" and contexto.get("codigo") == "decision_invalida":
        plantilla, contexto = await preparar_vista_previa(
            request, db, candidata=candidata, titulo=titulo, anio=anio, clave=clave, tradition=elegida, consulta=consulta,
            archivo=id_ or None)
        aviso_decision = MENSAJE_DECISION_YA_NO_VALE
    if plantilla == "_fragmento_sin_clave":
        return _pagina_alta(request, **base, aviso=MENSAJE_SIN_CLAVE)
    return _pagina_alta(request, **{**base, **contexto}, plantilla=plantilla, aviso_decision=aviso_decision)


def _uuid_o_none(texto: str | None) -> UUID | None:
    try:
        return UUID(texto) if texto else None
    except ValueError:
        return None


@router.get("/alta/resultado", response_class=HTMLResponse)
async def alta_resultado(
    request: Request,
    clave: str = Query(..., min_length=1, max_length=MAX_CLAVE_GRUPO),
    series_id: str = Query(default="", max_length=64),
    operacion: str = Query(default="", max_length=64),
    archivo: str = Query(default="", max_length=64),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Lo que CONSTA de un alta al volver a ella. **Solo lectura**: no repite el alta ni la deshace, y no ofrece «Deshacer».
    Solo afirma lo comprobable: una fila de `alta_operaciones` existe únicamente si el alta CREÓ la serie (reutilizar no
    escribe nada y el comprobante se purga), así que sin ella solo se dice que la serie existe."""
    secreto = get_settings().secret_key
    sid = _uuid_o_none(series_id)
    hechos = None
    if secreto and sid is not None:
        hechos = await AltaDeSerie(db, secret=secreto).hechos_del_alta(sid, _uuid_o_none(operacion))
    contexto, id_ = _alcance(clave, archivo)
    grupo = None if contexto is None else await RevisionCarpetas(db).archivos_del_grupo(contexto)
    pendientes = None if grupo is None else len(grupo[1])
    # BL-ALTA1 (R5): con alcance «un archivo», lo que sigue depende de si su número está acreditado. «Usar esta serie»
    # (una serie que ya tienes) llega aquí sin alta: `hechos` solo dice que la serie existe.
    estado = await estado_del_numero_de_un_archivo(db, id_) if id_ else None
    acreditado = None if estado is None else estado == "acreditado"
    # BL-UX2: si el nombre no trae número, se ofrece decir qué es (obra entera o tomo suelto).
    opciones = (await opciones_sin_numero(db, id_, sid)
                if acreditado is False and sid is not None else None)
    return _sin_cache(templates.TemplateResponse(request, "asistente_alta_resultado.html", {
        "clave": clave, "archivo": id_ or "", "acreditado": acreditado,
        "por_comprobar": estado == "por_comprobar", "opciones": opciones,
        "series_id": series_id, "hechos": hechos, "pendientes": pendientes}))


@router.post("/sin-numero", response_class=HTMLResponse)
async def vincular_tomo_sin_numero(
    request: Request,
    clave: str = Form(..., min_length=1, max_length=MAX_CLAVE_GRUPO),
    archivo: UUID = Form(...),
    series_id: UUID = Form(...),
    que: str = Form(..., max_length=10),
    titulo: str = Form(default="", max_length=1000),
    formato: str = Form(..., max_length=32),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """BL-UX2: vincula sin mover un archivo cuyo nombre no trae número. El archivo ha de ser de `clave`."""
    contexto, _ = _alcance(clave, str(archivo))
    if contexto is None or await RevisionCarpetas(db).archivos_del_grupo(contexto) is None:
        texto = "Ese archivo ya no está pendiente. No se ha vinculado nada."
    else:
        try:
            await vincular_sin_numero(db, file_id=archivo, series_id=series_id, que=que,
                                      titulo=titulo, formato=formato)
            # Antes de responder: el menú pide su contador en cuanto llega la respuesta.
            await db.commit()
            return _sin_cache(templates.TemplateResponse(request, "_tomo_vinculado.html", {
                "series_id": series_id, "archivo": archivo, "recontar_menu": RECONTAR_MENU}))
        except SinNumeroError as exc:
            await db.rollback()
            texto = str(exc)
    return _sin_cache(templates.TemplateResponse(
        request, "_tomo_vinculado.html", {"error": texto}, status_code=409))


@router.get("/locales", response_class=HTMLResponse)
async def locales(
    request: Request,
    clave: str = Query(..., min_length=1, max_length=MAX_CLAVE_GRUPO),
    q: str = Query(default="", max_length=200),
    archivo: str = Query(default="", max_length=64),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Series que ya tienes en tu biblioteca y se llaman como `q` (U19, D1). **Solo lectura y solo la base local**: no
    consulta ninguna fuente y no crea nada. Nada llega preseleccionado, ni siquiera con un único resultado: elegir una es un
    enlace a la revisión, que no vincula nada hasta que se confirma. Muestra título, año y tradición, que ya vienen en la misma
    consulta (sin consultas por fila)."""
    texto = q.strip()
    encontradas = await ReviewService(db).search_series(texto) if texto else []
    return _sin_cache(templates.TemplateResponse(request, "_asistente_locales.html", {
        "clave": clave, "archivo": _archivo_valido(archivo) or "", "q": texto, "series": [
            {"series_id": str(x.id), "titulo": x.title, "anio": x.start_year,
             "tradicion": _TRADICION_LABEL.get(x.tradition, str(x.tradition))} for x in encontradas]}))
