# ruff: noqa: E501
"""
Ficha de serie (C2, ampliada en C1) — /ui/series/{id}.

C2 dejó solo números presentes/ausentes. C1 añade portada (cascada
unificada de 3 niveles, ver docstring de portada() abajo), editorial y
géneros, y un enlace de vuelta a /ui/biblioteca — sigue sin ser el
diseño final de una ficha de serie, solo deja de estar pelada.
"""
from __future__ import annotations

import asyncio
import hashlib
import threading
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import structlog
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from zascarr import database
from zascarr.api.series import huecos_de_serie, numeros_poseidos
from zascarr.config import get_settings
from zascarr.core.consolidacion.ambitos import CAMPOS_SERIE, ROLES, rol_de
from zascarr.database import get_db
from zascarr.models import (
    Collection,
    FieldProvenance,
    File,
    Issue,
    IssueFormat,
    MotivoRar,
    ReadingStatus,
    Series,
    SeriesKind,
    SeriesRecentView,
    Wishlist,
    WishlistOrigin,
    WishlistPolicy,
    WishlistStatus,
    collection_series,
)
from zascarr.services import completar, objetivos, tareas, tomos
from zascarr.services.archivos_por_numero import archivos_por_numero
from zascarr.services.arcos import sagas_de_serie
from zascarr.services.calidad import buscar_mejoras
from zascarr.services.coleccion import (
    ConflictoVersionError,
    cambiar_decision,
    conflicto_con_politica,
    estado_de_coleccion,
    version_de_decision,
)
from zascarr.services.colecciones import (
    colecciones_de_serie,
    etiqueta_politica,
    texto_de_veto,
)
from zascarr.services.comic_vine import es_portada_de_relleno
from zascarr.services.comicinfo_ficha import MAX_TOKEN_COMICINFO, ComicInfoFichaService
from zascarr.services.consolidacion.adaptadores import abrir_adaptadores
from zascarr.services.consolidacion.aplicador import Aplicador, PlanCaducadoError
from zascarr.services.consolidacion.aplicador_issue import (
    AplicadorIssue,
    PlanIssueCaducadoError,
)
from zascarr.services.consolidacion.consulta import cargar_contexto
from zascarr.services.consolidacion.consulta_issue import (
    IssueNoEncontradoError as IssueCCMNoEncontradoError,
)
from zascarr.services.consolidacion.consulta_issue import (
    cargar_contexto_issue,
)
from zascarr.services.consolidacion.recolector import Recolector
from zascarr.services.conversion import ConversionDeArchivo
from zascarr.services.descarga_dispositivo import explicar_aviso_de_http
from zascarr.services.discrepancias import (
    clave_valida,
    mantener_lo_mio,
)
from zascarr.services.discrepancias import (
    entrada as entrada_discrepancia,
)
from zascarr.services.edicion_manual import (
    campos_manuales,
    desbloquear_numero,
    desbloquear_serie,
)
from zascarr.services.edicion_manual import (
    guardar_numero as guardar_numero_manual,
)
from zascarr.services.edicion_manual import (
    guardar_serie as guardar_serie_manual,
)
from zascarr.services.enricher import puede_enlazarse_con_comic_vine
from zascarr.services.enriquecimiento_plan import (
    EnriquecimientoPlanService,
    ErrorDePlan,
)
from zascarr.services.especiales import EspecialSinNumeroError
from zascarr.services.etiquetas import (
    EtiquetaInvalida,
    anadir_etiqueta,
    etiquetas_de_serie,
    quitar_etiqueta,
    sugerencias_etiqueta,
)
from zascarr.services.etiquetas_iniciales import ideas_para_empezar
from zascarr.services.ficha_numero import (
    ROLES_ES,
    cargar_ficha_numero,
    cargar_ficha_serie,
    etiqueta_rol,
    partir_sinopsis,
)
from zascarr.services.ficha_numero import (
    TEXTOS as TEXTOS_FICHA,
)
from zascarr.services.lector import (
    CONTINUAR,
    archivo_por_defecto,
    archivos_legibles,
    destino_de_lectura_de_serie,
    preferido_guardado,
    total_paginas,
)
from zascarr.services.lectura import (
    TEXTOS_LECTURA,
    EstadoInvalidoError,
    EstadoLectura,
    NotaInvalidaError,
    ValoracionInvalidaError,
    lectura_de,
    lecturas_de_serie,
    marcar,
)
from zascarr.services.legal import is_acknowledged, require_legal_acknowledgment
from zascarr.services.notas import (
    NotaInvalidaError as NotaColeccionInvalidaError,
)
from zascarr.services.notas import (
    borrar_numero,
    borrar_serie,
    guardar_numero,
    guardar_serie,
    leer_numero,
    notas_de_serie,
    numero_existe,
)
from zascarr.services.ops_host import miles
from zascarr.services.orchestrator import (
    Orchestrator,
    crear_token_candidato,
    verificar_token_candidato,
)
from zascarr.services.politica import (
    horas_minimas,
    pendientes_de_buscar,
    politica_efectiva,
    querer_de_serie,
    retirar_de_serie,
    texto_de_cota,
)
from zascarr.services.portada_coleccion import portada_cacheada
from zascarr.services.portada_numero import ANCHO_FICHA, ANCHO_HD, ruta_previa
from zascarr.services.portada_serie import (
    MAX_CANDIDATAS,
    TIPO_ARCHIVO,
    TIPO_EXTERNA,
    archivo_de_portada,
    archivos_de_numero,
    candidatas_de_portada,
    eleccion_de_portada,
    guardar_eleccion,
    quitar_eleccion,
)
from zascarr.services.procedencia import NOMBRE_DE_FUENTE, procedencia_de_serie
from zascarr.services.propuestas_comicinfo import (
    ArchivoSinIssueError,
    PropuestasComicInfoService,
)
from zascarr.services.propuestas_comicinfo_sesion import (
    ALMACEN,
    SesionCaducadaError,
)
from zascarr.services.recuperar_numeros import contar_afectados
from zascarr.services.relacion_confirmada import (
    es_protegida,
    estado_de_relacion,
    relacion_actual,
)
from zascarr.services.relacionadas import relacionadas
from zascarr.services.series import Huecos, alternar_favorita, razon_de_no_calculable
from zascarr.services.tagger import _LOCK_DE
from zascarr.services.tokens_revision import (
    MAX_TOKEN_CONVERSION,
    MAX_TOKEN_MANTENER,
    SIN_PROCEDENCIA,
    MantenerFirmada,
    crear_token_mantener,
    verificar_token_mantener,
)
from zascarr.services.upgrades import perfil_y_objetivo
from zascarr.services.vinculacion import (
    ConflictoDeBloqueoError,
    ResultadoInciertoError,
    TokenCaducadoError,
    TokenInvalidoError,
)
from zascarr.services.wishlist import WishlistService
from zascarr.utils.cover import (
    CACHE_VERSION,
    CACHE_VERSION_ANTERIOR,
    CARPETA_EXTERNA,
    MAX_BYTES_PORTADA_PREVIA,
    SERIES_COVER_MAX_WIDTH,
    cached_image_response,
    es_candidato_de_portada,
    extract_cover_thumbnail,
    fetch_and_cache_cover,
    mejorar_portada_externa,
    portada_previa_suficiente,
    write_cover_cache,
)
from zascarr.utils.lector_rar import ErrorRar
from zascarr.utils.lector_rar import disponible as lector_rar_disponible
from zascarr.utils.portada_rar import (
    MOTIVOS_DEL_ARCHIVO,
    es_rar_candidato,
    escribir_marca,
    marca_vigente,
    portada_de_rar,
)
from zascarr.web.asistente_vinculacion import FORMATOS_LEGIBLES
from zascarr.web.atribucion import atribucion_de_relleno, atribucion_fandom
from zascarr.web.objetivos import AVISOS as AVISOS_QUIERO
from zascarr.web.retorno import volver_segura
from zascarr.web.routes import crear_templates

logger = structlog.get_logger()

_CONVERSIONES: dict[str, dict] = {}
_CONVERSIONES_ACTIVAS: dict[str, str] = {}
_CONVERSIONES_FIN: dict[str, float] = {}
_RETENCION_CONVERSIONES = 8.0
_MAX_CONVERSIONES = 20


def _podar_conversiones() -> None:
    ahora = time.monotonic()
    for tid, fin in list(_CONVERSIONES_FIN.items()):
        if ahora - fin >= _RETENCION_CONVERSIONES:
            _CONVERSIONES.pop(tid, None)
            _CONVERSIONES_FIN.pop(tid, None)
    while len(_CONVERSIONES) > _MAX_CONVERSIONES:
        viejo = next(iter(_CONVERSIONES))
        _CONVERSIONES.pop(viejo, None)
        _CONVERSIONES_FIN.pop(viejo, None)


def _lanzar_fondo(trabajo, real: bool):
    """Lanza la conversión; para dobles de test usa un hilo con su propio bucle."""
    if real:
        return asyncio.create_task(trabajo())
    hilo = threading.Thread(target=lambda: asyncio.run(trabajo()), daemon=True)
    hilo.start()
    return hilo


async def _esperar_resultado(tid: str, lanzado, real: bool, timeout: float = 0.5) -> bool:
    if real:
        await asyncio.wait({lanzado}, timeout=timeout)
        return lanzado.done()
    fin = time.monotonic() + timeout
    while time.monotonic() < fin:
        datos = _CONVERSIONES.get(tid)
        if datos and (datos.get("resultado") is not None or datos.get("error")):
            return True
        await asyncio.sleep(0.005)
    return False


def _resultado_conversion(tid: str) -> dict | None:
    return _CONVERSIONES.get(tid)


async def _fondo_confirmar(tid: str, token: str, file_id, serie_id, forzar: bool) -> None:
    try:
        tareas.actualizar(tid, fase="Convirtiendo", hechos=0, total=1)
        async with database.async_session_factory() as sesion:
            resultado = await _servicio_conversion(sesion).confirmar(
                token, forzar_compartido=forzar,
                file_id_esperado=file_id, serie_id_esperado=serie_id)
        _CONVERSIONES[tid]["resultado"] = resultado
        tareas.actualizar(tid, fase="Comprobando", hechos=1, total=1)
        tareas.terminar(tid, resumen="Conversión terminada")
    except BaseException as exc:
        logger.error("conversion.fondo_error", operacion="convertir", tipo=type(exc).__name__)
        _CONVERSIONES[tid]["error"] = type(exc).__name__
        _CONVERSIONES[tid]["error_obj"] = exc
        tareas.error(tid, tipo_error=type(exc).__name__)


async def _fondo_deshacer(tid: str, token: str, file_id, serie_id, forzar: bool) -> None:
    try:
        tareas.actualizar(tid, fase="Deshaciendo", hechos=0, total=1)
        async with database.async_session_factory() as sesion:
            resultado = await _servicio_conversion(sesion).deshacer(
                token, forzar_compartido=forzar,
                file_id_esperado=file_id, serie_id_esperado=serie_id)
        _CONVERSIONES[tid]["resultado"] = resultado
        tareas.actualizar(tid, fase="Comprobando", hechos=1, total=1)
        tareas.terminar(tid, resumen="Conversión deshecha")
    except BaseException as exc:
        logger.error("conversion.fondo_error", operacion="deshacer", tipo=type(exc).__name__)
        _CONVERSIONES[tid]["error"] = type(exc).__name__
        _CONVERSIONES[tid]["error_obj"] = exc
        tareas.error(tid, tipo_error=type(exc).__name__)


async def _fondo_lote(tid: str, serie_id) -> None:
    try:
        tareas.actualizar(tid, fase="Convirtiendo", hechos=0)
        async with database.async_session_factory() as sesion:
            servicio = _servicio_conversion(sesion)

            def _progreso(hechos: int, total: int) -> None:
                tareas.actualizar(tid, fase="Convirtiendo", hechos=hechos, total=total)

            _CONVERSIONES[tid]["resultado"] = await servicio.convertir_lote(
                serie_id, progreso=_progreso)
            _CONVERSIONES[tid]["lote"] = await servicio.previsualizar_lote(serie_id)
        tareas.terminar(tid, resumen="Lote convertido")
    except BaseException as exc:
        logger.error("conversion.fondo_error", operacion="lote", tipo=type(exc).__name__)
        _CONVERSIONES[tid]["error"] = type(exc).__name__
        tareas.error(tid, tipo_error=type(exc).__name__)


def _fragmento_en_curso(request, tid: str, series, lote: bool = False):
    t = next((x for x in tareas.snapshot(incluir_recientes=True)["tareas"] if x["id"] == tid), None)
    return templates.TemplateResponse(request, "_conversion_en_curso.html",
                                      {"series": series, "tid": tid, "t": t, "lote": lote})


#: #419: cuántos archivos «plausibles» (los que `es_candidato_de_portada` acepta) se abren como
#: máximo en una petición fría de portada. Los descartados no se abren ni gastan intento. El
#: fallo no se cachea, así que 3 acota el peor caso (tres aperturas por petición) sin recorrer
#: una serie de cientos de archivos.
MAX_INTENTOS_PORTADA = 3

#: #419: cuántos archivos se EVALÚAN como máximo por petición, los que se descartan por firma o por
#: formato conocido incluidos (leer la firma cuesta disco, y el fallo no se recuerda). Provisional (PO,
#: 2026-11-06). Una serie con más de 50 archivos y el primer legible más allá del 50º no obtiene esa
#: portada hasta que se rellene `formato_contenido` (y el orden los acerque).
MAX_EVALUADOS_PORTADA = 50

#: #418 (FR-17): tiempo total que una petición fría puede gastar abriendo candidatos. Agotado, no se
#: abren más (los siguientes se intentan en las peticiones que vengan: los fallidos quedan marcados).
PRESUPUESTO_PORTADA_S = 20.0

#: #418 (FR-18): generaciones de portada en curso, por serie. Una segunda petición de la misma serie
#: (la ficha y la rejilla se solapan) espera a la primera en vez de abrir otra vez los archivos.
_GENERANDO: dict[UUID, asyncio.Future] = {}
templates = crear_templates()
templates.env.filters["miles"] = miles
#: Con más números fuera de la cuenta que estos, la ficha dice cuántos son y no cuáles (BL-NUM1).
MAX_EXTRAS_NOMBRADOS = 5

router = APIRouter(prefix="/ui/series", tags=["ui"])

# U21 (#296): lo que lee la persona junto a la opción «Números que aún no han salido». Texto
# PROPIO de la interfaz, en español llano y sin el valor interno `futuros`;
# `services/politica.py::MOTIVO_POLITICA_FUTUROS` es el motivo técnico del orquestador y de sus
# pruebas, y no se toca.
MOTIVO_FUTUROS_EN_PANTALLA = (
    "las fuentes de datos no avisan de los números antes de que salgan"
)

# D8: lo que el selector OFRECE. `todos` no aparece (reservado hasta que D3 le
# dé significado, ver ficha) y `futuros` se pinta deshabilitado con su motivo —
# una opción que parece funcionar y no hace nada es peor que no ofrecerla.
_POLITICAS_OFRECIDAS = {
    WishlistPolicy.NONE: "No buscar nada por mi cuenta",
    WishlistPolicy.MISSING: "Completar la serie: buscar lo que me falta",
}


#: BL-R1b: por qué un archivo no ofrece «Deshacer esta vinculación», junto al archivo. Desde la
#: revisión de D9 (2026-10-23) solo queda `en_curso`: se desvincula cualquier archivo.
RAZONES_SIN_BOTON = {
    "en_curso": "Ahora mismo ZascArr trabaja con este archivo. Prueba de nuevo en unos minutos.",
}


async def _cuantos_retirados(db: AsyncSession, series: Series) -> int:
    """D8: los items retirados se ocultan del listado de deseos, así que la
    ficha de serie tiene que decir cuántos hay — si no, desaparecen sin rastro."""
    return (await db.execute(
        select(func.count())
        .select_from(Wishlist)
        .where(Wishlist.series_id == series.id)
        .where(Wishlist.origen == WishlistOrigin.POLICY)
        .where(Wishlist.status == WishlistStatus.RETIRADO)
    )).scalar() or 0


def _stmt_archivos_de_portada(series_id: UUID):
    """Archivos candidatos a portada de una serie: no ausentes, por `sort_order` ascendente con los sin
    número al final y `File.id` como desempate, para que dos peticiones frías elijan el mismo archivo."""
    return (
        select(File.id, File.file_path, File.metadata_["formato_contenido"])
        .join(Issue, File.issue_id == Issue.id)
        .where(Issue.series_id == series_id)
        .where(File.is_missing.is_(False))
        .order_by(Issue.sort_order.asc().nulls_last(), File.id.asc())
        .limit(MAX_EVALUADOS_PORTADA)
    )


def _primera_portada(archivos: list[tuple[UUID, str, dict | None]], covers: Path,
                     *, presupuesto_s: float = PRESUPUESTO_PORTADA_S,
                     estado: dict | None = None) -> tuple[bytes, str] | None:
    """Portada del primer archivo de `archivos` (ya ordenados y acotados) que la dé; todo en un solo
    hilo. Solo gasta intento el que se llega a abrir (ZIP por firma o formato guardado; RAR por
    firma); un fallo se registra sin ruta ni nombre de archivo (CLAUDE.md §5.4).

    #418: un RAR se lee con `utils/portada_rar`. Un RAR cuya portada ya falló y no ha cambiado (marca
    vigente en `covers/<CACHE_VERSION>/fallos`) se salta SIN abrirlo y sin gastar intento; un fallo del archivo deja
    marca, uno del entorno (herramienta ausente, error inesperado) no. Los ZIP se reintentan siempre.

    Si el lector está ocupado (otra generación tiene el turno) no se gasta intento ni se marca nada, se
    dejan de abrir RAR en esta petición (los ZIP siguientes sí se evalúan) y `estado["ocupado"]` lo dice
    (dictamen SecOps M-2 y N-2)."""
    marcas = covers / CACHE_VERSION
    intentos = 0
    limite = time.monotonic() + presupuesto_s
    # Con el interruptor apagado (`LECTOR_RAR_ENABLED=false`) ningún RAR se envía a `unar`: no es candidato,
    # no gasta intento y no deja marca; la herramienta ni se busca. Si no, se comprueba una sola vez y solo
    # si aparece un RAR.
    herramienta = None if get_settings().lector_rar_enabled else False
    rar_ocupado = False         # tras un turno vencido no se abren más RAR en esta petición, pero sí los ZIP
    for file_id, ruta, formato in archivos:
        path = Path(ruta)
        es_rar = es_rar_candidato(path, formato)
        if not es_rar and not es_candidato_de_portada(path, formato):
            continue
        if es_rar:
            if herramienta is None:
                herramienta = lector_rar_disponible()
            if rar_ocupado or not herramienta or marca_vigente(marcas, file_id, path):
                continue
        if intentos >= MAX_INTENTOS_PORTADA:
            break
        if time.monotonic() >= limite:
            logger.info("cover.presupuesto_agotado", intento=intentos)
            break
        intentos += 1
        if not es_rar:
            result = extract_cover_thumbnail(path, formato, ancho=SERIES_COVER_MAX_WIDTH)
            if result:
                if estado is not None:
                    # BL-INF6: la elección guarda QUÉ archivo dio la portada, no solo el número.
                    estado["file_id"] = file_id
                return result
            logger.info("cover.candidato_sin_portada", intento=intentos)
            continue
        try:
            resultado = portada_de_rar(path, covers, ancho=SERIES_COVER_MAX_WIDTH)
            if estado is not None:
                estado["file_id"] = file_id
            return resultado
        except ErrorRar as exc:
            if exc.motivo is MotivoRar.OCUPADO:
                # sin turno: este RAR no gastó intento y los siguientes se saltan en esta petición; los ZIP
                # que vengan después sí se evalúan (no necesitan el lector). Nada que recordar.
                logger.info("cover.lector_ocupado", intento=intentos)
                intentos -= 1
                rar_ocupado = True
                if estado is not None:
                    estado["ocupado"] = True
                continue
            logger.info("cover.candidato_sin_portada", intento=intentos, motivo=exc.motivo.value)
            if exc.motivo in MOTIVOS_DEL_ARCHIVO:
                escribir_marca(marcas, file_id, path, exc.motivo)
        except Exception as exc:      # error de entorno inesperado: se reintentará, sin marca
            logger.warning("cover.candidato_sin_portada", intento=intentos,
                           motivo=MotivoRar.INESPERADO.value, tipo=type(exc).__name__)
    return None


#: Resultado de una generación que no pudo ni intentarse porque el lector tenía otro turno: la ausencia es
#: pasajera (la respuesta no se cachea) y no hay nada que recordar.
LECTOR_OCUPADO = "ocupado"


def _generar_portada(archivos: list[tuple[UUID, str, dict | None]], covers: Path,
                     destino: Path) -> tuple[bytes, str, bool, bool] | str | None:
    """Saca la portada de los archivos y la escribe en `destino` (`v3`). `(bytes, tipo, escrita, efimera)`:
    si la caché no se puede escribir, `escrita` es `False` y se sirve igualmente lo extraído. `None`:
    no hay; `LECTOR_OCUPADO`: no la hay *ahora* por falta de turno del lector.

    H-1 (SecOps y QA): si se saltó un RAR candidato por falta de turno y aun así sale la portada de un
    archivo POSTERIOR, esa portada es **efímera**: se sirve pero NO se escribe en `v3` (ni se cachea en el
    navegador), para que la siguiente petición, con el lector libre, pruebe el RAR y guarde la correcta."""
    estado: dict = {}
    result = _primera_portada(archivos, covers, estado=estado)
    if result is None:
        return LECTOR_OCUPADO if estado.get("ocupado") else None
    data, content_type = result
    if estado.get("ocupado"):
        logger.info("cover.portada_efimera_por_lector_ocupado")
        return data, content_type, False, True
    try:
        write_cover_cache(destino, data)
    except OSError as exc:
        # FR-11 (#300): disco lleno, permiso denegado… El nombre del evento se conserva
        # (`cover.cache_sin_espacio`) porque hay alertas montadas sobre él.
        logger.warning("cover.cache_sin_espacio", motivo=type(exc).__name__,
                       errno=getattr(exc, "errno", None))
        return data, content_type, False, False
    return data, content_type, True, False


async def _portada_de_archivos(series_id: UUID, archivos: list[tuple[UUID, str, dict | None]],
                               covers: Path, destino: Path) -> tuple[bytes, str, bool, bool] | str | None:
    """Una sola generación por serie a la vez (FR-18): quien llega con otra en curso espera su
    resultado. Los fallos de la primera no se propagan a las que esperan (la siguiente petición
    reintenta)."""
    en_curso = _GENERANDO.get(series_id)
    if en_curso is not None:
        return await asyncio.shield(en_curso)
    futuro = asyncio.get_running_loop().create_future()
    _GENERANDO[series_id] = futuro
    try:
        resultado = await asyncio.to_thread(_generar_portada, archivos, covers, destino)
        futuro.set_result(resultado)
        return resultado
    finally:
        if not futuro.done():
            futuro.set_result(None)
        _GENERANDO.pop(series_id, None)


async def _veredicto(db: AsyncSession, series: Series, querer, politica: WishlistPolicy,
                     aviso_pendiente: bool, otra_edicion: bool = False) -> dict:
    """Qué dice el veredicto de la política (C6, FR-09/27/28/29). Precedencia con la política ACTIVA, donde cada nivel
    anula los siguientes: aviso legal pendiente > R = 0 > serie no calculable > cota de tiempo."""
    k = len(querer.numeros)
    ajustes = get_settings()
    r = ajustes.politica_busquedas_por_hora
    if politica == WishlistPolicy.NONE:
        return {"tipo": "ninguno",
                "no_calculable": otra_edicion or razon_de_no_calculable(series) is not None}
    if k >= 1 and aviso_pendiente:
        return {"tipo": "aviso_legal", "k": k}
    if k >= 1 and r == 0:
        return {"tipo": "r_cero", "k": k}
    if querer.motivo:
        # Efecto diferido (FR-13): el enriquecedor podría enlazar la serie con Comic Vine y darle total. Solo si hay
        # búsquedas posibles (R > 0 y aviso aceptado); en condicional y sin nombrar la fuente.
        diferido = (not querer.computable and r > 0 and not aviso_pendiente
                    and politica in (WishlistPolicy.MISSING, WishlistPolicy.ALL)
                    and puede_enlazarse_con_comic_vine(
                        series, ajustes.comicvine_enabled, ajustes.comicvine_api_key))
        return {"tipo": "motivo", "fuente": querer.fuente if not querer.computable else None,
                "diferido": diferido}
    if k >= 1:
        n = await pendientes_de_buscar(db, series, querer)
        if n >= 1:
            return {"tipo": "cota", "k": k, "r": r, "n": n, "cota": texto_de_cota(horas_minimas(n, r))}
        return {"tipo": "faltan", "k": k}
    return {"tipo": "completa"}


async def _causa_de_coleccion(db: AsyncSession, series: Series) -> str | None:
    """Texto llano de por qué la política efectiva no es la guardada (o None)."""
    colecciones = (await db.execute(
        select(Collection)
        .join(collection_series, collection_series.c.collection_id == Collection.id)
        .where(collection_series.c.series_id == series.id)
        .order_by(Collection.name)
    )).scalars().all()
    if not colecciones:
        return None
    vetos = [c for c in colecciones if c.auto_search.value == "excluir"]
    if vetos:
        return texto_de_veto(vetos[0].name)
    impulsos = [c for c in colecciones if c.auto_search.value == "incluir"]
    if impulsos:
        return f"La colección «{impulsos[0].name}» fuerza a buscar los números que faltan."
    return None


def _fuentes_de_seguimiento_activas() -> bool:
    """¿Hay alguna fuente configurada para detectar números nuevos?"""
    settings = get_settings()
    return bool(
        (getattr(settings, "forum_enabled", False)
         and getattr(settings, "forum_url", "")
         and getattr(settings, "forum_username", ""))
        or (getattr(settings, "prowlarr_enabled", False)
            and getattr(settings, "prowlarr_api_key", ""))
        or (getattr(settings, "blog_feed_enabled", False)
            and (getattr(settings, "blog_feed_url", "") or "").strip())
    )


def _contexto_seguimiento(series: Series, *,
                          aviso_legal_pendiente: bool | None = None,
                          activacion_bloqueada: bool = False,
                          volver: str | None = None) -> dict:
    return {
        "aviso_legal_pendiente": aviso_legal_pendiente,
        "activacion_bloqueada_por_aviso": activacion_bloqueada,
        "fuentes_descarga_activas": _fuentes_de_seguimiento_activas(),
        "es_obra_unica": series.kind == SeriesKind.ONE_SHOT,
        # Contexto BL-IT03 de la ficha: el fragmento re-renderizado debe
        # conservarlo para que el enlace al aviso vuelva a la ficha correcta.
        "volver": volver,
    }


async def _contexto_politica(db: AsyncSession, series: Series,
                             querer=None, retirados_ahora: int | None = None,
                             aviso_legal_pendiente: bool | None = None,
                             volver: str | None = None, otra_edicion: bool = False) -> dict:
    """Lo que la ficha de serie enseña sobre D8.

    Usa el MISMO predicado que genera (`services/politica.querer_de_serie`) — si
    la página recalculara por su cuenta, podría decir una cosa y hacerse otra —
    y `lote` para no prometer más búsquedas de las que caben en un ciclo.

    `retirados` es SIEMPRE el total de la serie (no lo que retiró este
    guardado): lo que acaba de retirarse va aparte, en `retirados_ahora`, para
    que la confirmación no se confunda con el acumulado.

    `aviso_legal_pendiente`: si el manejador ya consultó el acuse (puerta legal), se reutiliza;
    `None` = consultarlo aquí.
    """
    efectiva = await politica_efectiva(db, series)
    if querer is None:
        querer = await querer_de_serie(db, series, politica=efectiva)
    pendiente_de_aviso = (
        not await is_acknowledged(db) if aviso_legal_pendiente is None else aviso_legal_pendiente)
    politica_actual = series.wishlist_policy or WishlistPolicy.NONE
    causa = await _causa_de_coleccion(db, series)
    return {
        "politica_efectiva": efectiva,
        "politica_actual_etiqueta": etiqueta_politica(politica_actual),
        "politica_efectiva_etiqueta": etiqueta_politica(efectiva),
        "coleccion_causa": causa,
        "veredicto": await _veredicto(
            db, series, querer, efectiva, pendiente_de_aviso, otra_edicion),
        "querer": querer,
        "politica_actual": politica_actual,
        "politicas_ofrecidas": _POLITICAS_OFRECIDAS,
        "motivo_futuros": MOTIVO_FUTUROS_EN_PANTALLA,
        "lote": get_settings().orchestrator_politica_lote,
        # D8 + blindaje legal: el ciclo no genera ni busca sin acuse, así que
        # prometer búsquedas sin decirlo sería engañar.
        "aviso_legal_pendiente": pendiente_de_aviso,
        "retirados": await _cuantos_retirados(db, series),
        "retirados_ahora": retirados_ahora,
        # Contexto BL-IT03: el fragmento que devuelve htmx tiene que llevar el
        # mismo `volver` que la página, o el enlace al aviso lo pierde.
        "volver": volver,
    }


def _frase_de_extras(huecos: Huecos) -> str:
    """BL-NUM1: los números que tienes y no entran en la cuenta, dichos aparte para que sume."""
    if not huecos.computable or not huecos.fuera:
        return ""
    porque = ("que Comic Vine no tiene en esta serie" if huecos.con_lista
              else "que esta cuenta no incluye")
    nombres = [f"#{miles(n)}" for n in huecos.fuera]
    if len(nombres) == 1:
        return f"Además tienes el {nombres[0]}, {porque}."
    frase = f"Además tienes {len(nombres)} números {porque}"
    if len(nombres) > MAX_EXTRAS_NOMBRADOS:
        return f"{frase}."
    return f"{frase}: {', '.join(nombres[:-1])} y {nombres[-1]}."


def _otras_publicaciones(archivos, poseidos: set[int], formatos: dict[str, str]) -> list[dict]:
    """Publicaciones con archivo que no ocupan un hueco de grapa.

    Un tomo, un anual o un número ``2a`` no es la grapa #2: se muestran en la ficha
    pero NO entran en `present` ni en el cálculo de huecos. Los «sin número» ya
    tienen su propio bloque y no se duplican aquí.
    """
    otras: list[dict] = []
    for n in archivos:
        numero = (n.numero or "").strip()
        if not numero or numero == "(sin número)":
            continue
        es_grapa = numero.isdigit() and {a.formato_publicacion for a in n.archivos} <= {
            None, "", IssueFormat.SINGLE_ISSUE.value}
        # BL-COMP1: un tomo #1 no es la grapa #1, aunque la recopile y por eso cuente como tuya.
        if es_grapa and int(numero) in poseidos:
            continue
        if es_grapa and all(a.falta_en_disco for a in n.archivos):
            continue    # U46: una grapa desaparecida ya se cuenta en «Te faltan»
        formatos_publicacion = {
            a.formato_publicacion for a in n.archivos if a.formato_publicacion
        }
        formato = next(iter(formatos_publicacion), "") if len(formatos_publicacion) == 1 else "varios"
        otras.append({
            "issue_id": n.issue_id,
            "numero": numero,
            "titulo": n.titulo,
            "formato": formatos.get(formato, formato).capitalize(),
            "recopila": n.recopila,
        })
    return otras


def _contexto_obra_unica(series: Series, estado) -> dict:
    """Datos del badge/control one-shot; sin consultas extra en la ficha."""
    es = series.kind == SeriesKind.ONE_SHOT
    return {
        "es_obra_unica": es,
        # La ficha no consulta publicaciones: usa el recuento de presentación como
        # pista y la ruta hace la comprobación real (≤1 publicación).
        "puede_marcar_obra_unica": es or (series.total_issues or 0) <= 1,
        "estado_coleccion": estado,
    }


@router.post("/{series_id}/one-shot", response_class=HTMLResponse)
async def cambiar_obra_unica(
    series_id: UUID, request: Request, one_shot: bool = Form(default=False),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """#1027: marca o desmarca una serie existente como obra autoconclusiva.

    Solo se marca si tiene como mucho una publicación; desmarcar siempre vuelve
    a `regular` y no borra nada. No toca `wishlist_policy`; al marcarla se apaga
    el seguimiento de novedades (no aplica a una obra única).
    """
    series = (await db.execute(
        select(Series).where(Series.id == series_id))).scalar_one_or_none()
    if not series:
        raise HTTPException(status_code=404, detail="Serie no encontrada")
    publicaciones = (await db.execute(
        select(func.count(Issue.id)).where(Issue.series_id == series_id)
    )).scalar_one()
    aviso = None
    if one_shot:
        if publicaciones > 1:
            aviso = ("No se puede marcar como tomo único: tiene más de una publicación. "
                     "Una obra autoconclusiva solo puede tener una.")
        else:
            series.kind = SeriesKind.ONE_SHOT
            series.follow_new_issues = False
    else:
        if series.kind == SeriesKind.ONE_SHOT:
            series.kind = SeriesKind.REGULAR
    await db.flush()
    estado = await estado_de_coleccion(db, series)
    contexto = {
        "series": series,
        **_contexto_obra_unica(series, estado),
        "aviso_obra_unica": aviso,
    }
    return templates.TemplateResponse(request, "_obra_unica_serie.html", contexto)


async def _quiero_leer(db: AsyncSession, series_id: UUID) -> bool:
    """¿Está en «Quiero leer»? (BL-OBJ1); un fallo no puede romper la ficha."""
    try:
        return await objetivos.esta_apuntada(db, objetivos.SERIE, series_id)
    except Exception:  # noqa: BLE001
        logger.warning("serie.quiero_leer_fallo", series_id=str(series_id), exc_info=True)
        return False


async def _quiero_completar(db: AsyncSession, series_id: UUID) -> bool:
    """¿Está en «Quiero completar»? (BL-META1); un fallo no puede romper la ficha."""
    try:
        return await completar.esta_apuntada(db, objetivos.SERIE, series_id)
    except Exception:  # noqa: BLE001
        logger.warning("serie.quiero_completar_fallo", series_id=str(series_id), exc_info=True)
        return False


async def _numeros_perdidos(db: AsyncSession, series_id: UUID) -> int:
    """Archivos organizados sin guardar su número (BL-ASIG1); un fallo no puede romper la ficha."""
    try:
        return await contar_afectados(db, series_id)
    except Exception:  # noqa: BLE001
        logger.warning("serie.numeros_perdidos_fallo", series_id=str(series_id), exc_info=True)
        return 0


async def _destino_de_lectura(db: AsyncSession, series_id: UUID):
    """Botón de lectura de la ficha de serie (UXA-09); un fallo no puede romper la ficha."""
    try:
        destino = await destino_de_lectura_de_serie(db, series_id)
        if destino is not None and destino.tipo == CONTINUAR and destino.archivo_id:
            # Igual que en la ficha del número: la página no pasa del total del archivo.
            try:
                pagina = min(destino.pagina, await total_paginas(db, UUID(destino.archivo_id)))
            except Exception:  # noqa: BLE001 — sin total fiable no se promete una página
                pagina = 0
            destino = replace(destino, pagina=pagina)
        return destino
    except Exception:  # noqa: BLE001
        logger.warning("serie.destino_lectura_fallo", series_id=str(series_id), exc_info=True)
        return None


@router.get("/{series_id}", response_class=HTMLResponse)
async def detalle(series_id: UUID, request: Request, volver: str = Query(default=""),
                  coleccion: str = Query(default=""), nota: str = Query(default=""),
                  guardado: str = Query(default=""),
                  archivos: str = Query(default=""),
                  db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    series = (await db.execute(
        select(Series)
        .options(selectinload(Series.publisher), selectinload(Series.genres))
        .where(Series.id == series_id)
    )).scalar_one_or_none()
    if not series:
        raise HTTPException(status_code=404, detail="Serie no encontrada")

    poseidos = await numeros_poseidos(db, series.id)
    huecos = await huecos_de_serie(db, series, poseidos)
    estado_coleccion = await estado_de_coleccion(db, series, poseidos)
    aviso_coleccion = {
        "conflicto": "Esa serie tiene activada la búsqueda de faltantes. "
                     "Puedes dejar de completarla, pero la política no se cambia sola.",
        "guardado": "Guardado: sus huecos ya no cuentan como faltas.",
        "revertido": "Vuelve a contar como una serie que quieres completar.",
        "conflicto_version": "Otra pestaña cambió esta serie desde que abriste la ficha. "
                             "No se ha cambiado nada en esta pestaña: vuelve a intentarlo.",
    }.get(coleccion, "")

    politica = await _contexto_politica(db, series, otra_edicion=huecos.otra_edicion)
    archivos_de_serie = await archivos_por_numero(db, series.id)
    # Las consultas de la ficha van AL FINAL: no desplazan las colas de los dobles de prueba
    # que ya consumían las consultas históricas de esta ruta.
    ficha = await cargar_ficha_serie(db, series_id)
    lecturas = await lecturas_de_serie(db, series_id)
    nota_serie, notas_numeros = await notas_de_serie(db, series.id)
    sinopsis_visible, sinopsis_resto = partir_sinopsis(ficha.sinopsis) if ficha else ("", "")
    serie_vacia = bool(ficha) and not (ficha.sinopsis or series.publisher or series.start_year
                                       or series.end_year or ficha.autores)
    respuesta = templates.TemplateResponse(request, "series_detail.html", {
        "series": series, "present": sorted(poseidos),
        "ficha": ficha, "textos_ficha": TEXTOS_FICHA, "roles_ficha": ROLES_ES,
        "lecturas": lecturas,
        "sinopsis_visible": sinopsis_visible, "sinopsis_resto": sinopsis_resto,
        "serie_vacia": serie_vacia,
        "missing": huecos.faltantes, "huecos": huecos, "extras": _frase_de_extras(huecos),
        "nota_serie": nota_serie,
        "notas_numeros": notas_numeros,
        "nota_aviso": {
            "vacia": "La nota no puede estar vacía.",
            "larga": "La nota es demasiado larga (máximo 4000 caracteres).",
            "guardada": "Nota guardada.",
            "borrada": "Nota borrada.",
        }.get(nota, ""),
        "estado_coleccion": estado_coleccion,
        "aviso_coleccion": aviso_coleccion,
        "coleccion_exito": coleccion in ("guardado", "revertido"),
        "coleccion_version": version_de_decision(series),
        "conflicto_coleccion": conflicto_con_politica(series),
        **politica,
        "fuentes_descarga_activas": _fuentes_de_seguimiento_activas(),
        **_contexto_obra_unica(series, estado_coleccion),
        # BL-R1b: los archivos de cada número (consulta fija, no una por archivo).
        "archivos_por_numero": archivos_de_serie, "ver_archivos": archivos == "1",
        "hay_descargables": hay_algo_que_descargar(archivos_de_serie),
        "otras_publicaciones": _otras_publicaciones(
            archivos_de_serie, poseidos, FORMATOS_LEGIBLES),
        "formatos_legibles": FORMATOS_LEGIBLES,
        "procedencia": procedencia_de_serie(series),
        # SCR2: doble enlace visible (artículo + CC-BY-SA 3.0) cuando la identifica Fandom.
        "atribucion_fandom": atribucion_fandom(series),
        "atribucion_relleno": atribucion_de_relleno(series),
        "volver": volver_segura(volver, series_id),
        "razones_sin_boton": RAZONES_SIN_BOTON,
        "aviso_guardado": {
            "serie": "Guardado: la ficha muestra lo que has escrito.",
            "desbloqueado": "Ese dato vuelve a quedar a cargo del enriquecimiento; no se ha borrado.",
            "archivo": "Guardado: ese archivo abrirá «Leer».",
        }.get(guardado, ""),
        # BL-INF6: separador de caché del navegador de la portada; cambia al elegir otra.
        "portada_version": await _version_de_portada(db, series),
        # UXA-09: va la última, como el resto de consultas añadidas después de las históricas.
        "destino_lectura": await _destino_de_lectura(db, series_id),
        # BL-OBJ1
        "quiero_leer": await _quiero_leer(db, series_id),
        "quiero_completar": await _quiero_completar(db, series_id),
        "aviso_quiero": AVISOS_QUIERO.get(guardado),
        # BL-ASIG1
        "numeros_perdidos": await _numeros_perdidos(db, series_id),
    })
    # #233/BL-R4: el aviso de una propuesta sin aplicar y sus acciones no se sirven de caché.
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


# ── CCM (#1002): «Completar datos» y roles de las fuentes ──────────────────────────────────────

_ETIQUETAS_CCM = {
    "title": "Título",
    "start_year": "Año de inicio",
    "end_year": "Año de fin",
    "publisher_name": "Editorial",
    "language": "Idioma",
    "total_issues": "Números en total",
    "description": "Sinopsis",
}
_FUENTE_ID = {
    "comic_vine": "comic_vine_id",
    "anilist": "anilist_id",
    "tebeosfera": "tebeosfera_slug",
    "gcd": "gcd_id",
    "metron": "metron_id",
    "open_library": "open_library_id",
    "fandom_dc": "fandom_dc_slug",
    "fandom_marvel": "fandom_marvel_slug",
}
_ESTADOS_CCM = {
    "anadir": "Listo para añadir",
    "actualizar_misma_fuente": "La fuente corrigió su dato",
    "acuerdo": "Las fuentes coinciden",
    "conservar": "Se conserva el actual",
    "conflicto": "Hay discrepancia",
    "bloqueado": "Protegido",
    "sin_dato": "Sin datos",
}


async def _procedencia_ccm(db: AsyncSession, series_id: UUID) -> tuple[dict, dict]:
    filas = (await db.execute(
        select(FieldProvenance).where(
            FieldProvenance.entity_type == "series",
            FieldProvenance.entity_id == series_id,
        )
    )).scalars().all()
    return {f.field: (f.value if isinstance(f.value, dict) else None) for f in filas}, {
        f.field: f for f in filas}


def _roles_ccm(series: Series, contexto) -> list[dict]:
    con_ficha = {r.fuente for r in contexto.registros}
    salida = []
    for fuente, columna in _FUENTE_ID.items():
        if not getattr(series, columna, None):
            continue
        salida.append({
            "fuente": fuente,
            "nombre": NOMBRE_DE_FUENTE.get(fuente, fuente),
            "rol": rol_de(series, fuente).value,
            "tiene_ficha": fuente in con_ficha,
        })
    return salida


def _sugerencias_rol_ccm(series: Series, contexto) -> list[dict]:
    """Datos de edición que una fuente ya trajo pero el rol deja fuera."""
    alta = (series.metadata_ or {}).get("alta") if isinstance(series.metadata_, dict) else None
    origen_alta = str(alta.get("fuente") or "") if isinstance(alta, dict) else ""
    salida: list[dict] = []
    for registro in contexto.registros:
        if rol_de(series, registro.fuente).value != "obra_referencia":
            continue
        campos = registro.normalizado.get("edition_scope")
        if not isinstance(campos, dict) or not campos:
            continue
        etiquetas = [_ETIQUETAS_CCM.get(campo, campo) for campo in campos
                     if campo in _ETIQUETAS_CCM]
        if not etiquetas:
            continue
        salida.append({
            "fuente": registro.fuente,
            "nombre": NOMBRE_DE_FUENTE.get(registro.fuente, registro.fuente),
            "campos": etiquetas,
            "desde_alta": registro.fuente == origen_alta,
        })
    return salida


async def _datos_ccm(db: AsyncSession, series_id: UUID) -> dict:
    contexto = await cargar_contexto(db, series_id)
    prov, filas = await _procedencia_ccm(db, series_id)
    plan = contexto.plan()
    serie = contexto.serie
    return {
        "series": serie,
        "plan": plan,
        "roles": _roles_ccm(serie, contexto),
        "procedencia": procedencia_de_serie(serie, field_provenance=prov),
        "procedencia_filas": filas,
        "etiquetas": _ETIQUETAS_CCM,
        "estados": _ESTADOS_CCM,
        "huecos": tuple(c for c in plan.cambios if c.estado == "anadir"),
        "conflictos": tuple(c for c in plan.cambios if c.estado == "conflicto"),
        "bloqueados": tuple(c for c in plan.cambios if c.estado == "bloqueado"),
        "sin_dato": tuple(c for c in plan.cambios if c.estado == "sin_dato"),
        "con_ficha": bool(contexto.registros),
        "nombres_fuente": NOMBRE_DE_FUENTE,
        "sugerencias_rol": _sugerencias_rol_ccm(serie, contexto),
    }


def _redirect_datos(series_id: UUID, *, guardado: str = "", elegido: str = "",
                    recolectado: str = "", sin_fuentes: str = "",
                    error: str = "") -> RedirectResponse:
    destino = f"/ui/series/{series_id}/datos"
    if guardado:
        destino += f"?guardado={guardado}"
    elif elegido:
        destino += f"?elegido={elegido}"
    elif recolectado:
        destino += f"?recolectado={recolectado}"
    elif sin_fuentes:
        destino += "?sin_fuentes=1"
    elif error:
        destino += f"?error={error}"
    return RedirectResponse(destino, status_code=303)


@router.get("/{series_id}/datos", response_class=HTMLResponse)
async def datos_serie(series_id: UUID, request: Request,
                      guardado: str = Query(default=""),
                      elegido: str = Query(default=""),
                      recolectado: str = Query(default=""),
                      sin_fuentes: str = Query(default=""),
                      error: str = Query(default=""),
                      db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    try:
        contexto = await _datos_ccm(db, series_id)
    except Exception as exc:  # noqa: BLE001 — 404 controlado para una serie inexistente
        if exc.__class__.__name__ == "SerieNoEncontradaError":
            raise HTTPException(status_code=404, detail="Serie no encontrada") from None
        raise
    avisos = {
        "caducado": "La ficha cambió desde que abriste esta pantalla. No se ha cambiado nada; vuelve a cargarla.",
        "sin_ficha": "No hay fichas de fuentes asociadas para esta serie.",
    }
    contexto.update({
        "guardado": f"Guardados {guardado} cambios." if guardado.isdigit() and guardado != "0" else "",
        "elegido": f"Elegido el dato de {NOMBRE_DE_FUENTE.get(elegido, elegido)}." if elegido else "",
        "recolectado": (f"Recolectadas {recolectado} fichas de fuentes."
                        if recolectado.isdigit() and recolectado != "0" else ""),
        "sin_fuentes": ("No hay fuentes de metadatos activas. Enciéndelas en Ajustes."
                        if sin_fuentes == "1" else ""),
        "error": avisos.get(error, ""),
    })
    respuesta = templates.TemplateResponse(request, "datos_serie.html", contexto)
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.post("/{series_id}/datos/recolectar", response_class=HTMLResponse)
async def datos_recolectar(series_id: UUID, db: AsyncSession = Depends(get_db)):
    """Busca fichas de las fuentes asociadas a UNA serie.

    Es una acción explícita y acotada; no aplica metadatos. No se ejecuta en GET.
    """
    serie = await _serie_o_404(db, series_id)
    abierto = await abrir_adaptadores()
    try:
        informe = await Recolector(db, abierto["adaptadores"]).recolectar_serie(serie)
        await db.commit()
    finally:
        await abierto["pila"].aclose()
    if not abierto["adaptadores"]:
        return _redirect_datos(series_id, sin_fuentes="1")
    return _redirect_datos(series_id, recolectado=str(informe.guardados))


@router.post("/{series_id}/datos/aplicar", response_class=HTMLResponse)
async def datos_aplicar(series_id: UUID, db: AsyncSession = Depends(get_db)):
    try:
        contexto = await _datos_ccm(db, series_id)
        resultado = await Aplicador(db).aplicar(contexto["plan"])
        await db.commit()
    except PlanCaducadoError:
        await db.rollback()
        return _redirect_datos(series_id, error="caducado")
    except Exception as exc:  # noqa: BLE001
        if exc.__class__.__name__ == "SerieNoEncontradaError":
            await db.rollback()
            raise HTTPException(status_code=404, detail="Serie no encontrada") from None
        raise
    return _redirect_datos(series_id, guardado=str(resultado.aplicados))


@router.post("/{series_id}/datos/elegir", response_class=HTMLResponse)
async def datos_elegir(series_id: UUID, campo: str = Form(...), fuente: str = Form(...),
                       db: AsyncSession = Depends(get_db)):
    if campo not in CAMPOS_SERIE:
        raise HTTPException(status_code=400, detail="Campo no válido")
    try:
        contexto = await _datos_ccm(db, series_id)
        resultado = await Aplicador(db).aplicar(
            contexto["plan"], decisiones={campo: fuente}, solo_campos={campo})
        await db.commit()
    except PlanCaducadoError:
        await db.rollback()
        return _redirect_datos(series_id, error="caducado")
    except Exception as exc:  # noqa: BLE001
        if exc.__class__.__name__ == "SerieNoEncontradaError":
            await db.rollback()
            raise HTTPException(status_code=404, detail="Serie no encontrada") from None
        raise
    if not resultado.campos:
        return _redirect_datos(series_id, error="sin_ficha")
    return _redirect_datos(series_id, elegido=fuente)


@router.post("/{series_id}/datos/mantener", response_class=HTMLResponse)
async def datos_mantener(series_id: UUID, campo: str = Form(...), fuente: str = Form(...),
                          db: AsyncSession = Depends(get_db)):
    if campo not in CAMPOS_SERIE:
        raise HTTPException(status_code=400, detail="Campo no válido")
    try:
        await Aplicador(db).registrar_descarte(series_id, campo, fuente)
        await db.commit()
    except Exception as exc:  # noqa: BLE001
        if exc.__class__.__name__ == "SerieNoEncontradaError":
            await db.rollback()
            raise HTTPException(status_code=404, detail="Serie no encontrada") from None
        raise
    return _redirect_datos(series_id, guardado="0")


@router.post("/{series_id}/datos/rol", response_class=HTMLResponse)
async def datos_rol(series_id: UUID, fuente: str = Form(...), rol: str = Form(...),
                    db: AsyncSession = Depends(get_db)):
    if fuente not in _FUENTE_ID or rol not in ROLES:
        raise HTTPException(status_code=400, detail="Rol no válido")
    serie = await _serie_o_404(db, series_id)
    metadata = dict(serie.metadata_ or {})
    roles = dict(metadata.get("vinculos_rol") or {})
    roles[fuente] = rol
    metadata["vinculos_rol"] = roles
    serie.metadata_ = metadata
    await db.flush()
    await db.commit()
    return _redirect_datos(series_id)


# ── CCM-4 (#1003): «Completar datos» de un número ───────────────────────────────────────────────

_ETIQUETAS_ISSUE = {
    "title": "Título",
    "release_date": "Fecha",
    "page_count": "Páginas",
    "isbn": "ISBN",
    "synopsis": "Sinopsis",
}


def _roles_issue(issue: Issue, serie: Series) -> list[dict]:
    salida = []
    for fuente, columna in _FUENTE_ID.items():
        if not getattr(issue, columna, None):
            continue
        salida.append({"fuente": fuente, "nombre": NOMBRE_DE_FUENTE.get(fuente, fuente),
                       "rol": rol_de(serie, fuente).value})
    return salida


async def _datos_numero(db: AsyncSession, series_id: UUID, issue_id: UUID) -> dict:
    contexto = await cargar_contexto_issue(db, series_id, issue_id)
    plan = contexto.plan()
    provs = (await db.execute(
        select(FieldProvenance).where(
            FieldProvenance.entity_type == "issue",
            FieldProvenance.entity_id == issue_id)
    )).scalars().all()
    proc = {p.field: p for p in provs}
    return {
        "series": contexto.serie, "issue": contexto.issue, "plan": plan,
        "roles": _roles_issue(contexto.issue, contexto.serie),
        "etiquetas": _ETIQUETAS_ISSUE,
        "estados": _ESTADOS_CCM,
        "huecos": tuple(c for c in plan.cambios if c.estado == "anadir"),
        "conflictos": tuple(c for c in plan.cambios if c.estado == "conflicto"),
        "bloqueados": tuple(c for c in plan.cambios if c.estado == "bloqueado"),
        "sin_dato": tuple(c for c in plan.cambios if c.estado == "sin_dato"),
        "procedencia": proc,
        "nombres_fuente": NOMBRE_DE_FUENTE,
        "con_ficha": bool(contexto.registros),
    }


@router.get("/{series_id}/numero/{issue_id}/datos", response_class=HTMLResponse)
async def datos_numero(series_id: UUID, issue_id: UUID, request: Request,
                       guardado: str = Query(default=""),
                       elegido: str = Query(default=""),
                       db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    try:
        contexto = await _datos_numero(db, series_id, issue_id)
    except IssueCCMNoEncontradoError:
        raise HTTPException(status_code=404, detail="Número no encontrado") from None
    contexto.update({
        "guardado": f"Guardados {guardado} cambios." if guardado.isdigit() and guardado != "0" else "",
        "elegido": f"Elegido el dato de {NOMBRE_DE_FUENTE.get(elegido, elegido)}." if elegido else "",
    })
    respuesta = templates.TemplateResponse(request, "datos_numero.html", contexto)
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


def _redirect_numero(series_id: UUID, issue_id: UUID, *, guardado: str = "",
                     elegido: str = "", error: str = "") -> RedirectResponse:
    destino = f"/ui/series/{series_id}/numero/{issue_id}/datos"
    if guardado:
        destino += f"?guardado={guardado}"
    elif elegido:
        destino += f"?elegido={elegido}"
    elif error:
        destino += f"?error={error}"
    return RedirectResponse(destino, status_code=303)


@router.post("/{series_id}/numero/{issue_id}/datos/aplicar")
async def datos_numero_aplicar(series_id: UUID, issue_id: UUID,
                               db: AsyncSession = Depends(get_db)):
    try:
        contexto = await _datos_numero(db, series_id, issue_id)
        resultado = await AplicadorIssue(db).aplicar(contexto["plan"])
        await db.commit()
    except (IssueCCMNoEncontradoError, PlanIssueCaducadoError):
        await db.rollback()
        return _redirect_numero(series_id, issue_id, error="caducado")
    return _redirect_numero(series_id, issue_id, guardado=str(resultado.aplicados))


@router.post("/{series_id}/numero/{issue_id}/datos/elegir")
async def datos_numero_elegir(series_id: UUID, issue_id: UUID,
                              campo: str = Form(...), fuente: str = Form(...),
                              db: AsyncSession = Depends(get_db)):
    from dataclasses import replace

    from zascarr.core.consolidacion.ambitos import CAMPOS_ISSUE
    if campo not in CAMPOS_ISSUE:
        raise HTTPException(status_code=400, detail="Campo no válido")
    try:
        contexto = await _datos_numero(db, series_id, issue_id)
        plan = contexto["plan"]
        plan = replace(plan, cambios=tuple(
            replace(c, seleccionado=next(
                (x for x in c.candidatos if x.fuente == fuente), c.seleccionado))
            if c.campo == campo else c for c in plan.cambios))
        await AplicadorIssue(db).aplicar(plan)
        await db.commit()
    except (IssueCCMNoEncontradoError, PlanIssueCaducadoError):
        await db.rollback()
        return _redirect_numero(series_id, issue_id, error="caducado")
    return _redirect_numero(series_id, issue_id, elegido=fuente)


@router.post("/{series_id}/numero/{issue_id}/datos/mantener")
async def datos_numero_mantener(series_id: UUID, issue_id: UUID,
                                campo: str = Form(...), fuente: str = Form(...),
                                db: AsyncSession = Depends(get_db)):
    from zascarr.core.consolidacion.ambitos import CAMPOS_ISSUE
    if campo not in CAMPOS_ISSUE:
        raise HTTPException(status_code=400, detail="Campo no válido")
    try:
        await AplicadorIssue(db).registrar_descarte(issue_id, campo, fuente)
        await db.commit()
    except IssueCCMNoEncontradoError:
        await db.rollback()
        raise HTTPException(status_code=404, detail="Número no encontrado") from None
    return _redirect_numero(series_id, issue_id, guardado="0")


@router.post("/{series_id}/numero/{issue_id}/datos/rol")
async def datos_numero_rol(series_id: UUID, issue_id: UUID,
                           fuente: str = Form(...), rol: str = Form(...),
                           db: AsyncSession = Depends(get_db)):
    if fuente not in _FUENTE_ID or rol not in ROLES:
        raise HTTPException(status_code=400, detail="Rol no válido")
    # El rol se guarda en la serie (es el vínculo de identidad), no en el número.
    serie = await _serie_o_404(db, series_id)
    metadata = dict(serie.metadata_ or {})
    roles = dict(metadata.get("vinculos_rol") or {})
    roles[fuente] = rol
    metadata["vinculos_rol"] = roles
    serie.metadata_ = metadata
    await db.flush()
    await db.commit()
    return _redirect_numero(series_id, issue_id)


# ── BL-R4 (#233): «Mantener lo mío» sobre una discrepancia concreta ───────────────────────────────

_FALLOS_MANTENER: dict[str, str] = {
    "token_invalido": "Esa confirmación no es válida. No se ha cambiado nada: vuelve a abrirla desde la serie.",
    "token_caducado": "Esa confirmación ha caducado. No se ha cambiado nada: vuelve a abrirla desde la serie.",
    "resultado_incierto": "No sabemos si se llegó a guardar. Repite la operación: es segura y no duplica.",
    "conflicto_de_bloqueo": "Ahora mismo ZascArr está trabajando con este archivo. No se ha cambiado nada: vuelve a intentarlo.",
    "error_inesperado": "No se ha podido completar. No se ha cambiado nada.",
}


async def _archivo_e_issue(db: AsyncSession, series_id: UUID, file_id: UUID):
    """El archivo, su número y la relación D3 ACTUAL. Solo lectura."""
    f = (await db.execute(select(
        File.id, File.file_name, File.file_format, File.issue_id, File.metadata_source, File.metadata_,
    ).where(File.id == file_id))).first()
    if f is None:
        raise HTTPException(status_code=404, detail="Archivo no encontrado")
    issue = None
    if f.issue_id is not None:
        issue = (await db.execute(select(Issue.series_id, Issue.issue_number, Issue.format)
                                  .where(Issue.id == f.issue_id))).first()
    if issue is None or str(issue.series_id) != str(series_id):
        raise HTTPException(status_code=404, detail="Ese archivo no pertenece a esta serie")
    archivo = SimpleNamespace(issue_id=f.issue_id, metadata_source=f.metadata_source, metadata_=f.metadata_)
    issue_obj = SimpleNamespace(series_id=issue.series_id, issue_number=issue.issue_number, format=issue.format)
    return f, issue, archivo, issue_obj


async def _discrepancia_pendiente(db: AsyncSession, series_id: UUID, file_id: UUID, clave: str):
    """La entrada de D4 que se puede mantener: clave válida, existe, está pendiente y es de la relación actual."""
    if not clave_valida(clave):
        raise HTTPException(status_code=404, detail="Propuesta no encontrada")
    f, issue, archivo, issue_obj = await _archivo_e_issue(db, series_id, file_id)
    if not es_protegida(estado_de_relacion(archivo, issue_obj)):
        raise HTTPException(status_code=404, detail="Ese archivo no tiene una relación protegida")
    relacion = relacion_actual(archivo, issue_obj)
    d = entrada_discrepancia(f.metadata_, clave)
    if d is None or d.get("estado") != "pendiente" or d.get("relacion") != relacion:
        raise HTTPException(status_code=404, detail="Esa propuesta ya no está pendiente en esta ficha")
    return f, issue, d, relacion


def _mantener_no_store(resp: HTMLResponse) -> HTMLResponse:
    resp.headers["Cache-Control"] = "no-store"
    return resp


@router.get("/{series_id}/archivos/{file_id}/discrepancias/{clave}/mantener", response_class=HTMLResponse)
async def mantener_discrepancia(
    series_id: UUID, file_id: UUID, clave: str, request: Request,
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Confirmación explícita de «Mantener lo mío»: qué se mantiene y el token firmado; no escribe."""
    series = await _serie_o_404(db, series_id)
    f, issue, d, relacion = await _discrepancia_pendiente(db, series_id, file_id, clave)
    secreto = get_settings().secret_key
    if not secreto:
        raise HTTPException(status_code=503, detail="ZascArr no tiene clave para firmar; reinícialo.")
    token = crear_token_mantener(MantenerFirmada(
        file_id=str(f.id), clave=clave, issue_id=relacion["issue_id"], serie_id=relacion["serie_id"],
        vinculo_operacion=relacion["operacion_id"] or SIN_PROCEDENCIA, operacion=str(uuid4()),
    ), secreto)
    return _mantener_no_store(templates.TemplateResponse(request, "mantener_discrepancia.html", {
        "serie": series, "archivo": f, "issue": issue, "discrepancia": d, "fase": "vista_previa",
        "formatos_legibles": FORMATOS_LEGIBLES, "token": token, "r": None, "fallo": None,
    }))


@router.post("/{series_id}/archivos/{file_id}/discrepancias/{clave}/mantener", response_class=HTMLResponse)
async def confirmar_mantener_discrepancia(
    series_id: UUID, file_id: UUID, clave: str, request: Request,
    token: str = Form(..., min_length=1, max_length=MAX_TOKEN_MANTENER),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Ejecuta «Mantener lo mío» con SU token. No cambia la publicación ni toca archivos."""
    series = await _serie_o_404(db, series_id)
    base = {"serie": series, "archivo": None, "discrepancia": None, "fase": "resultado",
            "token": token, "r": None, "fallo": None}
    secreto = get_settings().secret_key
    firmado = verificar_token_mantener(token, secreto, ignorar_caducidad=True) if secreto else None
    if (firmado is None or firmado.file_id != str(file_id) or firmado.serie_id != str(series_id)
            or firmado.clave != clave):
        return _mantener_no_store(templates.TemplateResponse(request, "mantener_discrepancia.html", {
            **base, "fallo": _FALLOS_MANTENER["token_invalido"]}))
    try:
        r = await mantener_lo_mio(db, token, secret=secreto)
    except TokenInvalidoError:
        return _mantener_no_store(templates.TemplateResponse(request, "mantener_discrepancia.html",
                                                             {**base, "fallo": _FALLOS_MANTENER["token_invalido"]}))
    except TokenCaducadoError:
        return _mantener_no_store(templates.TemplateResponse(request, "mantener_discrepancia.html",
                                                             {**base, "fallo": _FALLOS_MANTENER["token_caducado"]}))
    except ResultadoInciertoError:
        return _mantener_no_store(templates.TemplateResponse(request, "mantener_discrepancia.html",
                                                             {**base, "fallo": _FALLOS_MANTENER["resultado_incierto"], "token": token}))
    except ConflictoDeBloqueoError:
        return _mantener_no_store(templates.TemplateResponse(request, "mantener_discrepancia.html",
                                                             {**base, "fallo": _FALLOS_MANTENER["conflicto_de_bloqueo"]}))
    return _mantener_no_store(templates.TemplateResponse(request, "mantener_discrepancia.html", {**base, "r": r}))


async def _serie_o_404(db: AsyncSession, series_id: UUID) -> Series:
    series = await db.get(Series, series_id)
    if series is None:
        raise HTTPException(status_code=404, detail="Serie no encontrada")
    return series


@router.post("/{series_id}/enriquecimiento/previsualizar", response_class=HTMLResponse)
async def previsualizar_enriquecimiento(
    series_id: UUID, request: Request, db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """#128: construye y firma un plan por campo; no escribe ni aplica nada."""
    series = await _serie_o_404(db, series_id)
    servicio = EnriquecimientoPlanService(db, get_settings().secret_key)
    try:
        plan = await servicio.previsualizar(series_id)
    except ErrorDePlan as exc:
        return templates.TemplateResponse(
            request, "enriquecimiento_previa.html",
            {"series": series, "plan": None, "error": str(exc)},
        )
    return templates.TemplateResponse(
        request, "enriquecimiento_previa.html",
        {"series": series, "plan": plan, "error": None},
    )


@router.post("/{series_id}/enriquecimiento/aplicar", response_class=HTMLResponse)
async def aplicar_enriquecimiento(
    series_id: UUID, request: Request, token: str = Form(...),
    campos: list[str] | None = Form(None), db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """#128: aplica el MISMO plan firmado y solo los campos seleccionados."""
    series = await _serie_o_404(db, series_id)
    servicio = EnriquecimientoPlanService(db, get_settings().secret_key)
    try:
        resultado = await servicio.aplicar(token, campos or [], series_id)
    except ErrorDePlan as exc:
        return templates.TemplateResponse(
            request, "enriquecimiento_resultado.html",
            {"series": series, "resultado": None, "error": str(exc)},
        )
    return templates.TemplateResponse(
        request, "enriquecimiento_resultado.html",
        {"series": series, "resultado": resultado, "error": None},
    )


@router.get("/{series_id}/sagas", response_class=HTMLResponse)
async def panel_sagas(series_id: UUID, request: Request,
                      db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """Fragmento perezoso: sagas en las que participa la serie y su posición.

    Sin sagas también se pinta, con su estado vacío: la barra de la ficha enlaza a `#sagas-serie`
    y, si la sección desaparecía, el enlace no llevaba a ninguna parte (revisión del 2026-11-22).
    """
    series = await _serie_o_404(db, series_id)
    sagas = await sagas_de_serie(db, series.id)
    respuesta = templates.TemplateResponse(
        request, "_sagas_serie.html", {"series": series, "sagas": sagas})
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.get("/{series_id}/relacionadas", response_class=HTMLResponse)
async def panel_relacionadas(series_id: UUID, request: Request,
                             db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """Fragmento perezoso: otras series tuyas relacionadas con esta y por qué (BL-GRAF1)."""
    series = await _serie_o_404(db, series_id)
    respuesta = templates.TemplateResponse(
        request, "_relacionadas_serie.html", {"relacionadas": await relacionadas(db, series.id)})
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.post("/{series_id}/vista", status_code=204)
async def registrar_vista(series_id: UUID, db: AsyncSession = Depends(get_db)) -> Response:
    """#1088: visita a la ficha, idempotente (upsert por PK). No hay GET que escriba."""
    if await db.get(Series, series_id) is None:
        raise HTTPException(status_code=404, detail="Serie no encontrada")
    await db.execute(
        pg_insert(SeriesRecentView).values(series_id=series_id, last_viewed_at=func.now())
        .on_conflict_do_update(index_elements=["series_id"],
                               set_={"last_viewed_at": func.now()}))
    await db.commit()
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.post("/{series_id}/favorito")
async def cambiar_favorita(series_id: UUID, request: Request, volver: str = Form(""),
                           origen: str = Form(""), favorito_ficha: str = Form(""),
                           db: AsyncSession = Depends(get_db)):
    """Marca/desmarca una serie como favorita local; sin efectos en archivos."""
    serie = await _serie_o_404(db, series_id)
    await alternar_favorita(db, serie.id)
    await db.commit()
    if request.headers.get("HX-Request") == "true":
        compacto = origen != "ficha" and not favorito_ficha
        anuncio = (f"Marcada como favorita: {serie.title}" if serie.favorite
                   else f"Quitada de favoritas: {serie.title}")
        respuesta = templates.TemplateResponse(
            request, "_favorito_boton.html",
            {"series": serie, "compacto": compacto, "anuncio": anuncio})
        respuesta.headers["Cache-Control"] = "no-store"
        return respuesta
    destino = volver if volver.startswith("/ui/") else f"/ui/series/{series_id}"
    return RedirectResponse(destino, status_code=303)


@router.get("/{series_id}/etiquetas", response_class=HTMLResponse)
async def panel_etiquetas(series_id: UUID, request: Request,
                          db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """Panel perezoso de etiquetas de la ficha (BL-ETQ1a)."""
    series = await _serie_o_404(db, series_id)
    etiquetas = await etiquetas_de_serie(db, series.id)
    iniciales = await ideas_para_empezar(db, series.id)
    respuesta = templates.TemplateResponse(
        request, "_etiquetas_serie.html",
        {"series": series, "etiquetas": etiquetas, "iniciales": iniciales,
         "mensaje": None, "error": None},
    )
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.get("/{series_id}/colecciones", response_class=HTMLResponse)
async def panel_colecciones(series_id: UUID, request: Request,
                            db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """Fragmento de las colecciones de la serie (puede estar en varias)."""
    series = await _serie_o_404(db, series_id)
    respuesta = templates.TemplateResponse(
        request, "_colecciones_serie.html",
        {"series": series,
         "colecciones": await colecciones_de_serie(db, series.id)})
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.get("/{series_id}/etiquetas/sugerir", response_class=HTMLResponse)
async def sugerir_etiqueta(series_id: UUID, request: Request, etiqueta: str = "",
                           db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    if not etiqueta.strip():
        return HTMLResponse("")
    series = await _serie_o_404(db, series_id)
    sugerencias = await sugerencias_etiqueta(db, etiqueta, series_id=series.id)
    respuesta = templates.TemplateResponse(
        request, "_sugerencias_etiqueta_serie.html",
        {"series": series, "sugerencias": sugerencias},
    )
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.post("/{series_id}/etiquetas", response_class=HTMLResponse)
async def anadir_etiqueta_web(series_id: UUID, request: Request,
                              etiqueta: str = Form(""),
                              db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    series = await _serie_o_404(db, series_id)
    mensaje = error = None
    try:
        resultado = await anadir_etiqueta(db, series.id, etiqueta)
        mensaje = resultado.mensaje
    except EtiquetaInvalida as exc:
        error = str(exc)
    etiquetas = await etiquetas_de_serie(db, series.id)
    iniciales = await ideas_para_empezar(db, series.id)
    respuesta = templates.TemplateResponse(
        request, "_etiquetas_serie.html",
        {"series": series, "etiquetas": etiquetas, "iniciales": iniciales,
         "mensaje": mensaje, "error": error},
    )
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.post("/{series_id}/etiquetas/quitar", response_class=HTMLResponse)
async def quitar_etiqueta_web(series_id: UUID, request: Request,
                              etiqueta: str = Form(""),
                              db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    series = await _serie_o_404(db, series_id)
    mensaje = error = None
    try:
        resultado = await quitar_etiqueta(db, series.id, etiqueta)
        mensaje = resultado.mensaje
    except EtiquetaInvalida as exc:
        error = str(exc)
    etiquetas = await etiquetas_de_serie(db, series.id)
    iniciales = await ideas_para_empezar(db, series.id)
    respuesta = templates.TemplateResponse(
        request, "_etiquetas_serie.html",
        {"series": series, "etiquetas": etiquetas, "iniciales": iniciales,
         "mensaje": mensaje, "error": error},
    )
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.post("/{series_id}/coleccion")
async def cambiar_coleccion(
    series_id: UUID, request: Request, accion: str = Form(...),
    version: int = Form(default=0), confirmar: str = Form(default=""),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """BL-WK2 (#340): marcar o revertir «no la voy a completar».

    La decisión vive en `Series.metadata_` (JSONB), no en `Series.status` ni en
    la política D8. Si la política busca faltantes, el primer POST **no escribe**:
    vuelve a la ficha con el aviso y un botón de confirmación explícita.
    """
    series = (await db.execute(
        select(Series).where(Series.id == series_id)
    )).scalar_one_or_none()
    if not series:
        raise HTTPException(status_code=404, detail="Serie no encontrada")
    if accion not in ("no_completar", "revertir"):
        raise HTTPException(status_code=422, detail="Acción de colección no válida")
    if accion == "no_completar":
        if conflicto_con_politica(series) and confirmar != "si":
            return RedirectResponse(
                url=f"/ui/series/{series_id}?coleccion=conflicto", status_code=303)
        destino = "guardado"
    else:
        destino = "revertido"
    try:
        await cambiar_decision(
            db, series_id, no_completar=(accion == "no_completar"),
            version_esperada=version)
    except ConflictoVersionError:
        # La ficha usa POST normal: se vuelve a ella (layout completo) con el
        # aviso y el foco, en vez de devolver un fragmento sin cabecera.
        return RedirectResponse(
            url=f"/ui/series/{series_id}?coleccion=conflicto_version", status_code=303)
    return RedirectResponse(
        url=f"/ui/series/{series_id}?coleccion={destino}", status_code=303)


@router.post("/{series_id}/politica", response_class=HTMLResponse)
async def cambiar_politica(series_id: UUID, request: Request,
                           wishlist_policy: str = Form(...),
                           volver: str = Form(default=""),
                           db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """D8: el selector de la ficha de serie.

    Mismo blindaje que el resto de escrituras de la UI: el valor del formulario
    se valida contra una lista blanca explícita, nunca se escribe el body tal
    cual. `futuros`/`todos` se rechazan aquí también, no solo ocultos en el
    `<select>` — un formulario manipulado no puede fijar un valor reservado.

    Efecto **asimétrico** a propósito (revisión de PR): la generación espera al
    siguiente ciclo, pero la retirada se aplica aquí mismo y solo para esta
    serie. Cuando el coleccionista pide parar, no puede seguir buscándose hasta
    una hora. Es el mismo `UPDATE` atómico del ciclo
    (`services/politica.py::retirar_de_serie`), así que da igual quién llegue
    antes.
    """
    series = (await db.execute(select(Series).where(Series.id == series_id))).scalar_one_or_none()
    if not series:
        raise HTTPException(status_code=404, detail="Serie no encontrada")
    volver = volver_segura(volver, series_id)
    try:
        politica = WishlistPolicy(wishlist_policy)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Política de búsqueda no válida") from exc
    if politica not in _POLITICAS_OFRECIDAS:
        raise HTTPException(
            status_code=422,
            detail="Esa política todavía no se puede aplicar — no hace nada",
        )
    # Puerta legal (C6, FR-20/21): SOLO al activar; desactivar nunca la exige. Va después del 404 y
    # del 422 y antes de escribir. Se responde 2xx (htmx no intercambia los 4xx) con el fragmento
    # SIN CAMBIOS, el aviso y el enlace.
    acuse = None
    if politica != WishlistPolicy.NONE:
        acuse = await is_acknowledged(db)
        if not acuse:
            contexto = await _contexto_politica(
                db, series, aviso_legal_pendiente=True, volver=volver)
            contexto["activacion_bloqueada_por_aviso"] = True
            return templates.TemplateResponse(
                request, "_politica_serie.html", {"series": series, **contexto}
            )
    series.wishlist_policy = politica
    await db.flush()

    efectiva = await politica_efectiva(db, series)
    querer = await querer_de_serie(db, series, politica=efectiva)
    retirados_ahora = await retirar_de_serie(db, series, querer)
    contexto = await _contexto_politica(
        db, series, querer=querer, retirados_ahora=retirados_ahora,
        aviso_legal_pendiente=None if acuse is None else not acuse,
        volver=volver)
    return templates.TemplateResponse(
        request, "_politica_serie.html", {"series": series, **contexto}
    )


@router.post("/{series_id}/seguimiento", response_class=HTMLResponse)
async def cambiar_seguimiento(
    series_id: UUID, request: Request,
    follow_new_issues: bool = Form(default=False),
    volver: str = Form(default=""),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """#993: activa/desactiva el seguimiento de números nuevos de una serie.

    Independiente de `wishlist_policy`: no la lee ni la escribe. Desactivar
    siempre se permite (y no borra deseos pendientes); activar exige el acuse
    legal, igual que la política. `follow_new_issues_since` solo se fija en la
    transición false→true y se conserva al desactivar.
    """
    series = (await db.execute(
        select(Series).where(Series.id == series_id))).scalar_one_or_none()
    if not series:
        raise HTTPException(status_code=404, detail="Serie no encontrada")
    volver = volver_segura(volver, series_id)
    if follow_new_issues:
        if series.kind == SeriesKind.ONE_SHOT:
            return templates.TemplateResponse(
                request, "_seguimiento_serie.html", {
                    "series": series,
                    **_contexto_seguimiento(
                        series, aviso_legal_pendiente=False, volver=volver),
                    "seguimiento_bloqueado_por_obra": True,
                })
        if not await is_acknowledged(db):
            return templates.TemplateResponse(
                request, "_seguimiento_serie.html", {
                    "series": series,
                    **_contexto_seguimiento(
                        series, aviso_legal_pendiente=True,
                        activacion_bloqueada=True, volver=volver),
                })
        if not series.follow_new_issues:
            series.follow_new_issues_since = datetime.now(UTC)
    series.follow_new_issues = follow_new_issues
    await db.flush()
    return templates.TemplateResponse(
        request, "_seguimiento_serie.html", {
            "series": series,
            **_contexto_seguimiento(
                series, aviso_legal_pendiente=False, volver=volver),
        })


@router.post("/{series_id}/nota")
async def guardar_nota_serie(
    series_id: UUID, texto: str = Form(default=""),
    accion: str = Form(default="guardar"), db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    await _serie_o_404(db, series_id)
    if accion not in ("guardar", "borrar"):
        raise HTTPException(status_code=422, detail="Acción de nota no válida")
    try:
        if accion == "borrar":
            await borrar_serie(db, series_id)
            destino = "borrada"
        else:
            await guardar_serie(db, series_id, texto)
            destino = "guardada"
    except NotaColeccionInvalidaError:
        destino = "vacia" if not (texto or "").strip() else "larga"
    return RedirectResponse(
        url=f"/ui/series/{series_id}?nota={destino}#notas-serie", status_code=303)


@router.post("/{series_id}/numero/{issue_id}/nota")
async def guardar_nota_numero(
    series_id: UUID, issue_id: UUID, texto: str = Form(default=""),
    accion: str = Form(default="guardar"), db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    if not await numero_existe(db, series_id, issue_id):
        raise HTTPException(status_code=404, detail="Número no encontrado")
    if accion not in ("guardar", "borrar"):
        raise HTTPException(status_code=422, detail="Acción de nota no válida")
    try:
        if accion == "borrar":
            await borrar_numero(db, issue_id)
            destino = "borrada"
        else:
            await guardar_numero(db, issue_id, texto)
            destino = "guardada"
    except NotaColeccionInvalidaError:
        destino = "vacia" if not (texto or "").strip() else "larga"
    return RedirectResponse(
        url=f"/ui/series/{series_id}/numero/{issue_id}?nota={destino}#nota-numero",
        status_code=303)


def _valores_serie(series: Series, valores: dict | None = None) -> dict:
    return valores or {
        "title": series.title or "",
        "start_year": "" if series.start_year is None else str(series.start_year),
        "end_year": "" if series.end_year is None else str(series.end_year),
        "publisher": series.publisher.name if series.publisher else "",
        "description": series.description or "",
        "total_issues": "" if series.total_issues is None else str(series.total_issues),
        "language": getattr(series, "language", "") or "",
        "volume": "" if getattr(series, "volume", None) is None else str(series.volume),
        "edition_kind": (getattr(series, "edition_kind", None).value
                         if getattr(series, "edition_kind", None) else ""),
    }


@router.get("/{series_id}/editar", response_class=HTMLResponse)
async def editar_serie_form(series_id: UUID, request: Request,
                            db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    series = (await db.execute(select(Series).options(selectinload(Series.publisher))
                               .where(Series.id == series_id))).scalar_one_or_none()
    if series is None:
        raise HTTPException(status_code=404, detail="Serie no encontrada")
    respuesta = templates.TemplateResponse(request, "editar_serie.html", {
        "series": series, "valores": _valores_serie(series), "errores": {},
        "campos_manuales": campos_manuales(series.metadata_),
    })
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.post("/{series_id}/editar", response_class=HTMLResponse)
async def editar_serie_guardar(
    series_id: UUID, request: Request,
    title: str = Form(default=""), start_year: str = Form(default=""),
    end_year: str = Form(default=""), publisher: str = Form(default=""),
    description: str = Form(default=""), total_issues: str = Form(default=""),
    language: str = Form(default=""), edition_kind: str = Form(default=""),
    volume: str = Form(default=""),
    db: AsyncSession = Depends(get_db),
) -> Response:
    resultado = await guardar_serie_manual(
        db, series_id, title=title, start_year=start_year, end_year=end_year,
        publisher=publisher, description=description, total_issues=total_issues,
        language=language, edition_kind=edition_kind, volume=volume)
    if not resultado.ok:
        # Primero el rollback y DESPUÉS la serie: tras el rollback los atributos caducan y la
        # plantilla los pedía fuera del contexto asíncrono (MissingGreenlet → 500 en cualquier
        # error de validación; hallado al probar el hallazgo 3 de benchmark-calidad-front).
        await db.rollback()
        series = (await db.execute(select(Series).options(selectinload(Series.publisher))
                                   .where(Series.id == series_id))).scalar_one()
        respuesta = templates.TemplateResponse(request, "editar_serie.html", {
            "series": series, "valores": {
                "title": title, "start_year": start_year, "end_year": end_year,
                "publisher": publisher, "description": description,
                "total_issues": total_issues, "language": language,
                "edition_kind": edition_kind, "volume": volume},
            "errores": resultado.errores, "campos_manuales": campos_manuales(series.metadata_),
        })
        respuesta.headers["Cache-Control"] = "no-store"
        return respuesta
    await db.commit()
    return RedirectResponse(f"/ui/series/{series_id}?guardado=serie", status_code=303)


@router.post("/{series_id}/editar/desbloquear/{campo}")
async def desbloquear_serie_campo(series_id: UUID, campo: str,
                                  db: AsyncSession = Depends(get_db)) -> Response:
    if not await desbloquear_serie(db, series_id, campo):
        raise HTTPException(status_code=404, detail="Campo no editable")
    await db.commit()
    return RedirectResponse(f"/ui/series/{series_id}?guardado=desbloqueado", status_code=303)


def _valores_numero(issue: Issue, valores: dict | None = None) -> dict:
    return valores or {
        "issue_number": issue.issue_number or "",
        "title": issue.title or "",
        "release_date": issue.release_date.isoformat() if issue.release_date else "",
        "format": issue.format.value if issue.format else "single_issue",
        "synopsis": issue.synopsis or "",
    }


@router.get("/{series_id}/numero/{issue_id}/editar", response_class=HTMLResponse)
async def editar_numero_form(series_id: UUID, issue_id: UUID, request: Request,
                             db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    fila = (await db.execute(select(Issue, Series).join(Series, Issue.series_id == Series.id)
                             .where(Issue.id == issue_id, Issue.series_id == series_id))).first()
    if fila is None:
        raise HTTPException(status_code=404, detail="Número no encontrado")
    issue, series = fila
    respuesta = templates.TemplateResponse(request, "editar_numero.html", {
        "series": series, "issue": issue, "valores": _valores_numero(issue), "errores": {},
        "formatos": FORMATOS_LEGIBLES, "campos_manuales": campos_manuales(issue.metadata_),
    })
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.post("/{series_id}/numero/{issue_id}/editar", response_class=HTMLResponse)
async def editar_numero_guardar(
    series_id: UUID, issue_id: UUID, request: Request,
    issue_number: str = Form(default=""), title: str = Form(default=""),
    release_date: str = Form(default=""), format: str = Form(default="single_issue"),
    synopsis: str = Form(default=""), db: AsyncSession = Depends(get_db),
) -> Response:
    resultado = await guardar_numero_manual(
        db, series_id, issue_id, issue_number=issue_number, title=title,
        release_date=release_date, format=format, synopsis=synopsis)
    if not resultado.ok:
        # Rollback ANTES de leer el número y la serie: después, sus atributos caducados se pedían
        # desde la plantilla (MissingGreenlet → 500 en cualquier error), como en «Editar la ficha».
        await db.rollback()
    fila = (await db.execute(select(Issue, Series).join(Series, Issue.series_id == Series.id)
                             .where(Issue.id == issue_id, Issue.series_id == series_id))).first()
    if fila is None:
        raise HTTPException(status_code=404, detail="Número no encontrado")
    issue, series = fila
    if not resultado.ok:
        respuesta = templates.TemplateResponse(request, "editar_numero.html", {
            "series": series, "issue": issue,
            "valores": {"issue_number": issue_number, "title": title,
                        "release_date": release_date, "format": format, "synopsis": synopsis},
            "errores": resultado.errores, "formatos": FORMATOS_LEGIBLES,
            "campos_manuales": campos_manuales(issue.metadata_),
        })
        respuesta.headers["Cache-Control"] = "no-store"
        return respuesta
    await db.commit()
    return RedirectResponse(
        f"/ui/series/{series_id}/numero/{issue_id}?guardado=numero", status_code=303)


@router.post("/{series_id}/numero/{issue_id}/editar/desbloquear/{campo}")
async def desbloquear_numero_campo(series_id: UUID, issue_id: UUID, campo: str,
                                   db: AsyncSession = Depends(get_db)) -> Response:
    if not await desbloquear_numero(db, series_id, issue_id, campo):
        raise HTTPException(status_code=404, detail="Campo no editable")
    await db.commit()
    return RedirectResponse(
        f"/ui/series/{series_id}/numero/{issue_id}?guardado=desbloqueado", status_code=303)


@router.post("/{series_id}/numero/{issue_id}/mejorar", response_class=HTMLResponse,
             dependencies=[Depends(require_legal_acknowledgment)])
async def buscar_mejora_numero(series_id: UUID, issue_id: UUID, request: Request,
                               db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """BL-D3: busca candidatos de mejor calidad; no envía nada ni toca la biblioteca."""
    ficha = await cargar_ficha_numero(db, series_id, issue_id)
    if ficha is None:
        raise HTTPException(status_code=404, detail="Número no encontrado")
    _perfil, objetivo = perfil_y_objetivo()
    resultado = await buscar_mejoras(
        db, ficha.serie, ficha.issue, min_tier=max(1, objetivo))
    secret = get_settings().secret_key
    filas = [{"mejora": m, "token": crear_token_candidato(issue_id, m.resultado, secret)}
             for m in resultado.candidatos]
    respuesta = templates.TemplateResponse(request, "mejores_numero.html", {
        "series": ficha.serie, "issue": ficha.issue, "resultado": resultado,
        "filas": filas, "mensaje": "", "exito": False,
    })
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.post("/{series_id}/numero/{issue_id}/mejorar/descargar",
             response_class=HTMLResponse,
             dependencies=[Depends(require_legal_acknowledgment)])
async def descargar_mejora_numero(series_id: UUID, issue_id: UUID, request: Request,
                                  token: str = Form(...),
                                  db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """BL-D3: el coleccionista confirma una edición concreta; solo entonces se envía."""
    ficha = await cargar_ficha_numero(db, series_id, issue_id)
    if ficha is None:
        raise HTTPException(status_code=404, detail="Número no encontrado")
    candidato = verificar_token_candidato(token, issue_id, get_settings().secret_key)
    if candidato is None:
        respuesta = templates.TemplateResponse(request, "mejores_numero.html", {
            "series": ficha.serie, "issue": ficha.issue, "resultado": None,
            "filas": [], "mensaje": "La oferta ha caducado. Vuelve a buscar la edición.",
            "exito": False,
        })
        respuesta.headers["Cache-Control"] = "no-store"
        return respuesta
    exito, mensaje = await Orchestrator(db).enviar_candidato_de_mejora(candidato)
    respuesta = templates.TemplateResponse(request, "mejores_numero.html", {
        "series": ficha.serie, "issue": ficha.issue, "resultado": None,
        "filas": [], "mensaje": mensaje, "exito": exito,
    })
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.post("/{series_id}/numero/{issue_id}/archivo-lectura")
async def elegir_archivo_lectura(series_id: UUID, issue_id: UUID, request: Request,
                                 accion: str = Form(default="elegir"),
                                 file_id: str = Form(default=""),
                                 db: AsyncSession = Depends(get_db)):
    """#1078: guarda/quita el archivo preferido en `Issue.metadata_`. Solo BD."""
    issue = await db.get(Issue, issue_id)
    if issue is None or issue.series_id != series_id:
        raise HTTPException(status_code=404, detail="Número no encontrado")
    metadata = dict(issue.metadata_ or {})
    if accion == "quitar":
        metadata.pop("lector_archivo", None)
    else:
        if not file_id:
            raise HTTPException(status_code=400, detail="Elige un archivo para leer.")
        legibles = {a.id for a in await archivos_legibles(db, issue_id)}
        if file_id not in legibles:
            raise HTTPException(status_code=400, detail="Ese archivo no se puede leer.")
        metadata["lector_archivo"] = file_id
    issue.metadata_ = metadata
    await db.commit()
    destino = f"/ui/series/{series_id}/numero/{issue_id}?guardado=archivo"
    if request.headers.get("HX-Request") == "true":
        return Response(status_code=204, headers={"HX-Redirect": destino})
    return RedirectResponse(destino, status_code=303)


def hay_algo_que_descargar(numeros: list) -> bool:
    """¿Hay algún archivo disponible para «Descargar la serie al dispositivo»? (BL-LEC13)"""
    return any(not a.falta_en_disco for n in numeros for a in n.archivos)


def destino_de_volver_numero(volver: str, series_id: UUID) -> str:
    """Destino de vuelta de la ficha de número, validado o la ficha de la serie."""
    return volver_segura(volver, series_id) or f"/ui/series/{series_id}"


def etiqueta_de_volver_numero(destino: str) -> str:
    """Texto del enlace de vuelta según el contexto original (no siempre la serie)."""
    from urllib.parse import urlsplit

    ruta = urlsplit(destino).path
    if ruta == "/ui/biblioteca":
        return "← Volver a la biblioteca"
    if ruta == "/ui/wishlist":
        return "← Volver a Deseados"
    if ruta.startswith("/ui/colecciones/"):
        return "← Volver a la colección"
    return "← Volver a la serie"


@router.get("/{series_id}/numero/{issue_id}", response_class=HTMLResponse)
async def detalle_numero(series_id: UUID, issue_id: UUID, request: Request,
                         volver: str = Query(default=""),
                         nota: str = Query(default=""),
                         guardado: str = Query(default=""),
                         db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """Ficha de un número: solo lectura, sin red y sin escrituras (#447)."""
    ficha = await cargar_ficha_numero(db, series_id, issue_id)
    if ficha is None:
        raise HTTPException(status_code=404, detail="Número no encontrado")
    autores = [
        {"etiqueta": etiqueta_rol(rol), "nombres": ficha.autores[rol]}
        for rol, _ in ROLES_ES if ficha.autores.get(rol)
    ]
    sinopsis_visible, sinopsis_resto = partir_sinopsis(ficha.sinopsis)
    lectura = await lectura_de(db, issue_id)
    lector_archivo = await archivo_por_defecto(db, issue_id)
    archivos_lectura = await archivos_legibles(db, issue_id)
    preferido_id = preferido_guardado(ficha.issue)
    preferido_invalido = bool(preferido_id) and not any(
        a.id == preferido_id for a in archivos_lectura)
    lector_pagina = lectura.current_page if lectura else 0
    releer = lectura is not None and lectura.estado is ReadingStatus.COMPLETED
    if lector_archivo is not None and lector_pagina:
        try:
            lector_pagina = min(lector_pagina, await total_paginas(
                db, UUID(lector_archivo.id)))
        except Exception:  # noqa: BLE001 — el botón no puede romper la ficha
            lector_pagina = 0
    destino_volver = destino_de_volver_numero(volver, series_id)
    # U54: solo se consulta si no hay nada que leer; con archivo, la respuesta ya se sabe.
    pedido = ("en_biblioteca" if lector_archivo is not None
              else await WishlistService(db).estado_de_numero(ficha.issue))
    respuesta = templates.TemplateResponse(request, "issue_detail.html", {
        "series": ficha.serie, "issue": ficha.issue, "ficha": ficha,
        "volver": destino_volver,
        "volver_etiqueta": etiqueta_de_volver_numero(destino_volver),
        # SCR2: doble enlace visible (artículo + CC-BY-SA 3.0) si el número lo trajo Fandom.
        "atribucion_fandom": atribucion_fandom(ficha.issue),
        "autores": autores, "textos": TEXTOS_FICHA,
        "sinopsis_visible": sinopsis_visible, "sinopsis_resto": sinopsis_resto,
        "lectura": lectura, "textos_lectura": TEXTOS_LECTURA,
        "lector_archivo": lector_archivo,
        "archivos_lectura": archivos_lectura,
        "preferido_id": preferido_id,
        "preferido_invalido": preferido_invalido,
        "lector_pagina": lector_pagina, "releer": releer, "pedido": pedido,
        "explicar_http": explicar_aviso_de_http(request.url.hostname, get_settings().base_url),
        "estados_lectura": ((ReadingStatus.UNREAD, "Sin leer"),
                            (ReadingStatus.READING, "Leyendo"),
                            (ReadingStatus.COMPLETED, "Leído")),
        "nota_numero": await leer_numero(db, issue_id),
        "admite_recopila": bool(ficha.archivos) and tomos.admite_lista(ficha.issue),
        "recopila": tomos.de_la_publicacion(ficha.issue),
        "recopila_mal": guardado == "recopila-no",
        "colecciones": await colecciones_de_serie(db, series_id),
        "aviso_guardado": {
            "numero": "Guardado: el número muestra lo que has escrito.",
            "desbloqueado": "Ese dato vuelve a quedar a cargo del enriquecimiento; no se ha borrado.",
            "archivo": "Guardado: ese archivo abrirá «Leer».",
            "pedido": "Añadido a Deseados.",
            "recopila": "Guardado: «Te faltan» ya cuenta con los números que recopila.",
        }.get(guardado, ""),
        "nota_aviso": {
            "vacia": "La nota no puede estar vacía.",
            "larga": "La nota es demasiado larga (máximo 4000 caracteres).",
            "guardada": "Nota guardada.",
            "borrada": "Nota borrada.",
        }.get(nota, ""),
    })
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.post("/{series_id}/numero/{issue_id}/recopila")
async def guardar_recopila(series_id: UUID, issue_id: UUID, numeros: str = Form(default=""),
                           db: AsyncSession = Depends(get_db)) -> Response:
    """BL-COMP1: qué números recopila este tomo. No mueve, no busca y no toca la lectura."""
    try:
        if not await tomos.declarar(db, series_id, issue_id, numeros[:300]):
            raise HTTPException(status_code=404, detail="Número no encontrado")
        await db.commit()
        aviso = "recopila"
    except EspecialSinNumeroError:
        await db.rollback()
        aviso = "recopila-no"
    return RedirectResponse(
        f"/ui/series/{series_id}/numero/{issue_id}?guardado={aviso}", status_code=303)


@router.post("/{series_id}/numero/{issue_id}/pedir",
             dependencies=[Depends(require_legal_acknowledgment)])
async def pedir_numero(series_id: UUID, issue_id: UUID,
                       db: AsyncSession = Depends(get_db)) -> Response:
    """U54: añade a Deseados un número que no está en la biblioteca."""
    issue = await db.get(Issue, issue_id)
    if issue is None or issue.series_id != series_id:
        raise HTTPException(status_code=404, detail="Número no encontrado")
    estado = await WishlistService(db).pedir_numero(issue)
    await db.commit()
    aviso = "?guardado=pedido" if estado == "se_puede_pedir" else ""
    return RedirectResponse(f"/ui/series/{series_id}/numero/{issue_id}{aviso}", status_code=303)


@router.post("/{series_id}/numero/{issue_id}/lectura")
@router.post("/{series_id}/numero/{issue_id}/leido")
async def marcar_leido(series_id: UUID, issue_id: UUID, request: Request,
                       estado: str = Form(...), rating: str | None = Form(default=None),
                       nota: str | None = Form(default=None),
                       origen: str = Form(default="fila"),
                       db: AsyncSession = Depends(get_db)) -> Response:
    """Marca el número; 303 sin JS y fragmento completo (fila o bloque) con HTMX."""
    modo = "bloque" if origen == "numero" else "fila"
    extras = {}
    if rating is not None:
        extras["rating"] = rating
    if nota is not None:
        extras["nota"] = nota
    try:
        lectura = await marcar(db, issue_id, estado, series_id=series_id, **extras)
    except IssueCCMNoEncontradoError:
        raise HTTPException(status_code=404, detail="Número no encontrado") from None
    except (EstadoInvalidoError, ValoracionInvalidaError, NotaInvalidaError) as exc:
        if request.headers.get("HX-Request") == "true":
            try:
                estado_enum = ReadingStatus(estado)
            except ValueError:
                estado_enum = ReadingStatus.UNREAD
            try:
                rating_int = int(rating) if rating not in (None, "") else None
            except (TypeError, ValueError):
                rating_int = None
            borrador = EstadoLectura(str(issue_id), estado_enum, rating_int, nota, None, None)
            respuesta = templates.TemplateResponse(
                request, "_lectura_control.html",
                {"series": SimpleNamespace(id=series_id), "issue_id": str(issue_id),
                 "lectura": borrador, "textos_lectura": TEXTOS_LECTURA, "modo": modo,
                 "error": str(exc), "origen": origen,
                 "estados_lectura": ((ReadingStatus.UNREAD, "Sin leer"),
                                     (ReadingStatus.READING, "Leyendo"),
                                     (ReadingStatus.COMPLETED, "Leído"))})
            respuesta.headers["Cache-Control"] = "no-store"
            return respuesta
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if request.headers.get("HX-Request") == "true":
        respuesta = templates.TemplateResponse(
            request, "_lectura_control.html",
            {"series": SimpleNamespace(id=series_id), "issue_id": str(issue_id),
             "lectura": lectura, "textos_lectura": TEXTOS_LECTURA, "modo": modo,
             "guardado": lectura.estado_es, "origen": origen,
             "estados_lectura": (
                 (ReadingStatus.UNREAD, "Sin leer"), (ReadingStatus.READING, "Leyendo"),
                 (ReadingStatus.COMPLETED, "Leído"))})
    else:
        destino = (f"/ui/series/{series_id}/numero/{issue_id}" if modo == "bloque"
                   else f"/ui/series/{series_id}?archivos=1#archivos-por-numero")
        respuesta = RedirectResponse(url=destino, status_code=303)
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.get("/{series_id}/previa", response_class=HTMLResponse)
async def previa_serie(series_id: UUID, request: Request, cerrar: bool = Query(False),
                       db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """Fragmento de previa de portada de una serie para las listas (foco o su botón).

    UATP-05 (#1143): con `cerrar=1` devuelve el hueco vacío sin tocar la BD ni el disco; es el
    cierre de Escape/clic que no sustituye el enlace (el foco se queda donde estaba).
    """
    if cerrar:
        return HTMLResponse("", headers={"Cache-Control": "no-store"})
    series = await db.get(Series, series_id)
    if series is None:
        if request.headers.get("HX-Request") == "true":
            return HTMLResponse("", headers={"Cache-Control": "no-store"})
        raise HTTPException(status_code=404, detail="Serie no encontrada")
    cache = portada_cacheada(Path(get_settings().covers_cache_path), series.id)
    src = f"/ui/series/{series.id}/portada" if cache is not None else None
    respuesta = templates.TemplateResponse(
        request, "_previa_serie.html", {"serie": series, "portada_src": src})
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.get("/{series_id}/numero/{issue_id}/previa", response_class=HTMLResponse)
async def previa_numero(series_id: UUID, issue_id: UUID, request: Request,
                        cerrar: bool = Query(False),
                        db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """BL-INF4: fragmento con la miniatura de la portada del número (hover/foco). Sin caché: es
    diminuto; la imagen y la miniatura en disco ya se cachean.

    UATP-05 (#1143): `cerrar=1` devuelve 200 vacío con `no-store` antes de consultar nada; así
    Escape/clic apartan la tarjeta sin mover el foco ni sustituir el chip.
    """
    if cerrar:
        return HTMLResponse("", headers={"Cache-Control": "no-store"})
    issue = await db.get(Issue, issue_id)
    if issue is None or issue.series_id != series_id:
        # htmx 4 intercambia también los 4xx: un chip obsoleto inyectaría el JSON del error en el
        # hueco de la previa. En una petición HTMX, vacío; en una visita directa, 404.
        if request.headers.get("HX-Request") == "true":
            return HTMLResponse("", headers={"Cache-Control": "no-store"})
        raise HTTPException(status_code=404, detail="Número no encontrado")
    numero, titulo = issue.issue_number or "", issue.title or ""
    ruta = await ruta_previa(db, series_id, issue_id)
    if ruta is None:
        respuesta: Response = HTMLResponse("")
    else:
        respuesta = templates.TemplateResponse(
            request, "_previa_numero.html",
            {"series_id": series_id, "issue_id": issue_id,
             "numero": numero, "titulo": titulo})
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.get("/{series_id}/numero/{issue_id}/previa.jpg")
async def previa_numero_imagen(series_id: UUID, issue_id: UUID, request: Request,
                               db: AsyncSession = Depends(get_db)) -> Response:
    """BL-INF4: la miniatura en sí (240 px), con ETag y caché privada de un día."""
    issue = await db.get(Issue, issue_id)
    if issue is None or issue.series_id != series_id:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    ruta = await ruta_previa(db, series_id, issue_id)
    if ruta is None:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    try:
        datos = await asyncio.to_thread(ruta.read_bytes)
        etag = f'"{ruta.stat().st_mtime_ns}"'
    except OSError:      # la caché desapareció entre leer y medir: sin previa, no 500
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    return cached_image_response(request, datos, "image/jpeg", etag)


@router.get("/{series_id}/numero/{issue_id}/portada.jpg")
async def portada_numero_imagen(series_id: UUID, issue_id: UUID, request: Request,
                                db: AsyncSession = Depends(get_db)) -> Response:
    """BL-INF8: la portada del número para su ficha (600 px), con ETag y caché privada."""
    issue = await db.get(Issue, issue_id)
    if issue is None or issue.series_id != series_id:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    ruta = await ruta_previa(db, series_id, issue_id, ancho=ANCHO_FICHA)
    if ruta is None:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    try:
        datos = await asyncio.to_thread(ruta.read_bytes)
        etag = f'"{ruta.stat().st_mtime_ns}"'
    except OSError:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    return cached_image_response(request, datos, "image/jpeg", etag)


@router.get("/{series_id}/numero/{issue_id}/portada-hd.jpg")
async def portada_numero_hd(series_id: UUID, issue_id: UUID, request: Request,
                           db: AsyncSession = Depends(get_db)) -> Response:
    """Visor #1044: portada ampliada (1200 px), misma caché e invalidación por huella."""
    issue = await db.get(Issue, issue_id)
    if issue is None or issue.series_id != series_id:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    ruta = await ruta_previa(db, series_id, issue_id, ancho=ANCHO_HD)
    if ruta is None:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    try:
        datos = await asyncio.to_thread(ruta.read_bytes)
        etag = f'"{ruta.stat().st_mtime_ns}"'
    except OSError:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    return cached_image_response(request, datos, "image/jpeg", etag)


@router.get("/{series_id}/portada-hd.jpg")
async def portada_serie_hd(series_id: UUID, request: Request,
                           db: AsyncSession = Depends(get_db)) -> Response:
    """#1044: portada de serie en HD (primera página del primer número disponible)."""
    await _serie_o_404(db, series_id)
    fila = (await db.execute(
        select(Issue.id)
        .join(File, File.issue_id == Issue.id)
        .where(Issue.series_id == series_id, File.is_missing.is_(False))
        .order_by(Issue.sort_order.asc().nulls_last(), File.id.asc())
        .limit(1)
    )).scalar_one_or_none()
    if fila is None:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    ruta = await ruta_previa(db, series_id, fila, ancho=1200)
    if ruta is None:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    try:
        datos = await asyncio.to_thread(ruta.read_bytes)
        etag = f'"{ruta.stat().st_mtime_ns}"'
    except OSError:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    return cached_image_response(request, datos, "image/jpeg", etag)


@router.get("/{series_id}/portada")
async def portada(series_id: UUID, request: Request,
                  db: AsyncSession = Depends(get_db)) -> Response:
    """Cascada de portada de serie (BL-PORT1, #300; #435, #418; #592, #600):

    0. La portada ELEGIDA a mano (BL-INF6): manda sobre todo lo demás —también sobre la previa con
       ancho suficiente de #435—; se materializa en `covers/v3/<id>.jpg` al elegir y se vuelve a
       materializar si el archivo cambió. Si ya no da portada, se sigue con la cascada sin borrar
       la elección. Ver `_portada_elegida`.
    1. Una portada previa con ancho suficiente (`portada_previa_suficiente`: la caché antigua
       `covers/<id>.jpg` o la externa `covers/externa/<id>.jpg`, con >= 300 px, #435) → servirla
       (ETag por su `mtime`, 304) **sin** extraer, sin red, sin escribir y sin copiarla.
    2. `covers/v3/<id>.jpg` ya escrita → servirla (ETag por `mtime`, 304). `v3` guarda SOLO portadas
       sacadas de un archivo; una `v2` anterior se ignora (no se borra).
    3. Si no, el primer `File` no ausente, por `sort_order`, que dé portada (#419): solo los que
       `es_candidato_de_portada` acepta (ZIP por contenido o RAR por firma, #418; ausencia conocida o
       firma ajena se saltan), con un tope de `MAX_INTENTOS_PORTADA` aperturas, de
       `MAX_EVALUADOS_PORTADA` archivos evaluados y de `PRESUPUESTO_PORTADA_S` segundos → extraer su
       primera página a 600, escribir `v3`, servirla. Un RAR que ya falló y no ha cambiado se salta
       sin abrirlo (marca por archivo). Si la escritura falla, se sirve igualmente lo extraído con
       un ETag de sus bytes (FR-11, PR-2). Una sola generación por serie a la vez (FR-18). Si un RAR
       candidato se saltó por falta de turno y sale la portada de un archivo posterior, esa portada se
       sirve sin escribir `v3` y con `no-store` (H-1): la siguiente petición prueba el RAR.
    4. Si no hay archivo utilizable, `covers/<id>.jpg` legada (de menos de 300 px) → servirla
       **sin red y sin copiarla** (respaldo que solo se lee).
    5. Si tampoco, la externa pequeña ya descargada, o `cover_url` → descargar una vez a 600,
       escribir `covers/externa/` (nunca en `v3`), servirla.
    6. Nada de eso → 404: el `<img>` cae al marcador CSS, sin texto nuevo.

    La regeneración es **perezosa**: solo al pedir la imagen; el HTML de
    Biblioteca/Inicio/ficha no extrae ni escribe nada (FR-16). Una ausencia de portada
    no se cachea (los archivos se reintentan), salvo los RAR que fallaron por una causa suya.
    Todo el trabajo bloqueante (zipfile, Pillow, disco, subprocesos, red) va en
    `asyncio.to_thread` o en un cliente async, para no congelar el event loop.
    """
    series = await db.get(Series, series_id)
    if not series:
        raise HTTPException(status_code=404, detail="Serie no encontrada")

    covers = get_settings().covers_cache_path
    v3_path = covers / CACHE_VERSION / f"{series_id}.jpg"
    v2_path = covers / CACHE_VERSION_ANTERIOR / f"{series_id}.jpg"
    legacy_path = covers / f"{series_id}.jpg"
    externa_path = covers / CARPETA_EXTERNA / f"{series_id}.jpg"

    # BL-INF6 (#592): la portada elegida a mano manda sobre la cascada. Su caché es la que regenera
    # la elección; si ya no está, `_portada_elegida` prueba a recuperarla y, si no, se sigue abajo.
    elegida = await _portada_elegida(series, db, covers, request)
    if elegida is not None:
        return elegida

    # #435 (BL-PORT5): una portada previa con resolución suficiente (la caché antigua o la externa, >=
    # 300 px) se conserva: se sirve ANTES que `v3` y que los archivos, sin extraer, sin red y sin
    # escribir ni copiar nada. Una `v2` ya escrita queda en disco, sin uso (#418).
    previa = await asyncio.to_thread(portada_previa_suficiente, covers, series_id)
    if previa is not None:
        # OCTA-E8: si la previa que iba a servirse es la externa y ya hay una
        # portada extraída del archivo (`v3`), la del archivo manda y la externa
        # deja de ser necesaria. Si no hay `v3`, BL-PORT5 conserva la externa.
        if previa.ruta == externa_path and v3_path.exists():
            await asyncio.to_thread(_borrar_portada_externa, externa_path)
        else:
            try:
                etag = _etag_for(previa.ruta)
            except OSError:       # desapareció entre leerla y servirla: el ETag sale de los bytes
                etag = _etag_de_bytes(previa.datos)
            return cached_image_response(request, previa.datos, "image/jpeg", etag)

    data_v3 = await asyncio.to_thread(_leer_cache_de_portada, v3_path)
    if data_v3 is not None:
        # OCTA-E8: una v3 de archivo hace redundante la externa; se retira.
        await asyncio.to_thread(_borrar_portada_externa, externa_path)
        return cached_image_response(request, data_v3, "image/jpeg", _etag_for(v3_path))

    # B7 (revisión de PR, 2026-09-26): un File con is_missing=True ya no
    # está en disco — sin este filtro, la portada podía intentar (y
    # fallar) extraer de un CBZ borrado en vez de probar el siguiente
    # número disponible o caer al cover_url externo.
    archivos = [(a[0], a[1], a[2]) for a in (await db.execute(_stmt_archivos_de_portada(series_id))).all()]
    result = await _portada_de_archivos(series_id, archivos, covers, v3_path)
    ocupado = result == LECTOR_OCUPADO
    if result and not ocupado:
        data, content_type, escrita, efimera = result
        if efimera:
            # H-1: salió de un archivo posterior porque un RAR anterior no tuvo turno; no se cachea
            return Response(content=data, media_type=content_type, headers={"Cache-Control": "no-store"})
        if escrita and v3_path.exists():
            # OCTA-E8: acabamos de extraer una portada suficiente del archivo;
            # la externa antigua ya no hace falta.
            await asyncio.to_thread(_borrar_portada_externa, externa_path)
        etag = _etag_for(v3_path) if escrita else _etag_de_bytes(data)
        return cached_image_response(request, data, content_type, etag)

    # #506: si no hay archivo disponible que dé portada, una `v2` ya extraída de un archivo real
    # sigue siendo mejor que el marcador y que el respaldo viejo. Se sirve sin copiarla ni borrarla.
    # Con el lector ocupado es un sustituto pasajero: no se cachea (la próxima petición puede
    # generar la `v3` correcta).
    data_v2 = await asyncio.to_thread(_leer_cache_de_portada, v2_path)
    if data_v2 is not None:
        data = data_v2
        if ocupado:
            return Response(content=data, media_type="image/jpeg",
                            headers={"Cache-Control": "no-store"})
        return cached_image_response(request, data, "image/jpeg", _etag_for(v2_path))

    # Respaldo: la caché antigua (240/320) se sirve sin red y no se copia. Si hay un archivo
    # utilizable se regenera arriba; esta rama es para archivos ausentes o ilegibles, o series que ya
    # solo conservan la caché vieja (Q-1 del PO).
    data_legacy = await asyncio.to_thread(_leer_cache_de_portada, legacy_path)
    if data_legacy is not None:
        data = data_legacy
        if ocupado:
            return Response(content=data, media_type="image/jpeg",
                            headers={"Cache-Control": "no-store"})
        return cached_image_response(request, data, "image/jpeg", _etag_for(legacy_path))

    # #418: la portada externa vive APARTE de `v3`: mientras no haya portada de archivo se siguen
    # evaluando los candidatos (barato: los fallidos están marcados) y la serie cambia sola cuando uno
    # se hace legible.
    data_externa = await asyncio.to_thread(_leer_cache_de_portada, externa_path)
    if data_externa is not None:
        data = data_externa
        if ocupado:
            return Response(content=data, media_type="image/jpeg",
                            headers={"Cache-Control": "no-store"})
        return cached_image_response(request, data, "image/jpeg", _etag_for(externa_path))

    # #311: si guardó la imagen de relleno de Comic Vine («Blank!»), no tiene portada.
    motivo_fallo: list[str] = []
    if (series.cover_url and not es_portada_de_relleno(series.cover_url)
            and await fetch_and_cache_cover(series.cover_url, externa_path,
                                            ancho=SERIES_COVER_MAX_WIDTH,
                                            motivo_fallo=motivo_fallo)):
        data = await asyncio.to_thread(_leer_cache_de_portada, externa_path)
        if data is not None:
            if ocupado:
                return Response(content=data, media_type="image/jpeg",
                                headers={"Cache-Control": "no-store"})
            return cached_image_response(request, data, "image/jpeg", _etag_for(externa_path))

    # Una espera de cortesía no es un «no hay portada» definitivo: el navegador no debe
    # cachear la ausencia (mañana podría descargarse).
    # Tampoco lo es un lector ocupado (#418): la portada puede salir en cuanto quede libre.
    sin_lector = (not get_settings().lector_rar_enabled) or not lector_rar_disponible()
    cabeceras = ({"Cache-Control": "no-store"}
                 if ("cortesia" in motivo_fallo or ocupado or sin_lector) else None)
    raise HTTPException(status_code=404, detail="Sin portada disponible", headers=cabeceras)


def _borrar_portada_externa(ruta: Path) -> None:
    """Borra la portada externa cacheada cuando ya hay una del archivo suficiente.

    Best-effort: si el fichero no está o no se puede borrar, la cascada sigue
    funcionando; no se registra la ruta.
    """
    try:
        ruta.unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        logger.warning("cover.externa_no_borrada", error=type(exc).__name__)


def _leer_cache_de_portada(path: Path) -> bytes | None:
    """Lee una caché de portada con el mismo tope que las previas (FR-09/AC-29).

    Una imagen mayor que `MAX_BYTES_PORTADA_PREVIA` no es una portada de ZascArr: no se
    sube a memoria en la Pi; se ignora y la cascada sigue.
    """
    try:
        if path.is_symlink() or not path.is_file():
            return None
        if path.stat().st_size > MAX_BYTES_PORTADA_PREVIA:
            return None
        return path.read_bytes()
    except OSError:
        return None


def _etag_for(path: Path) -> str:
    return f'"{path.stat().st_mtime}"'


def _etag_de_bytes(data: bytes) -> str:
    """ETag de una imagen servida sin caché en disco (FR-11, #300): deriva de los bytes
    servidos, así que el mismo dato da el mismo ETag y la segunda petición recibe un 304,
    sin depender del `mtime` de un fichero que no llegó a escribirse."""
    return f'"{hashlib.sha256(data).hexdigest()}"'


# ── BL-INF6 (#592): elegir la portada de la serie entre varias ───────────────────────────────────

#: El aviso que ve la persona cuando la candidata ya no está (archivo retirado, URL cambiada) o el
#: formulario llegó manipulado. Nunca se distingue el caso: no hay nada que la persona pueda hacer
#: distinto en uno u otro, y el detalle técnico no va a superficie (CLAUDE.md §6).
AVISO_PORTADA_YA_NO_ESTA = (
    "Esa portada ya no está disponible. No se ha cambiado nada: abre «Elegir portada» otra vez "
    "y elige una de las que aparecen ahora."
)
#: Frase única de confirmación: la garantía va junto a la acción, no en la cabecera (§6).
MENSAJE_PORTADA_ELEGIDA = (
    "Portada cambiada. Solo en ZascArr: no se ha escrito, movido ni renombrado ningún archivo."
)
MENSAJE_PORTADA_LECTOR_OCUPADO = (
    "Ahora mismo ZascArr está abriendo otro CBR. Espera unos segundos y vuelve a probar: no se ha "
    "cambiado nada."
)
MENSAJE_PORTADA_NO_SALIO = (
    "No se ha podido sacar la portada de ese archivo. Prueba con otro número: no se ha cambiado nada."
)
MENSAJE_PORTADA_SIN_ESPACIO = (
    "No se ha podido guardar la portada en la caché de ZascArr (espacio o permisos). No se ha "
    "cambiado nada."
)
MENSAJE_PORTADA_EXTERNA_PERDIDA = (
    "Esa portada externa ya no está en la caché de ZascArr. No se ha cambiado nada: vuelve a abrir "
    "la serie para que ZascArr la pueda volver a preparar."
)
MENSAJE_PORTADA_AUTOMATICA = (
    "Portada automática otra vez: ZascArr la vuelve a elegir como antes. No se ha tocado ningún "
    "archivo."
)
AVISO_SIN_ELECCION = (
    "No hay una portada elegida a mano que quitar: ZascArr ya la elige automáticamente."
)


async def _version_de_portada(db: AsyncSession, series: Series) -> str:
    """Separador de caché del navegador de la portada de la ficha. Cambia al elegir una portada,
    para que el `<img>` con `?v=` no siga 24 h con la anterior (R-01 de BL-PORT1), y también si el
    archivo elegido se reemplazó: la elección es una referencia, no bytes congelados. Sin elección,
    el `2` de siempre."""
    eleccion = eleccion_de_portada(series)
    if eleccion is None:
        return "2"
    base = str(eleccion.get("fecha") or "")
    if eleccion.get("tipo") == TIPO_ARCHIVO:
        archivos = await archivo_de_portada(db, series.id, UUID(str(eleccion["file_id"])))
        if archivos:
            base += f":{archivos[0][3]}"      # mtime del archivo: cambia si se reemplaza
    return hashlib.sha256(base.encode()).hexdigest()[:8]


def _url_de_portada(series: Series, version: str) -> str:
    return f"/ui/series/{series.id}/portada?v={version}"


def _nombre_de_fuente(series: Series) -> str:
    """El nombre de la fuente de la portada externa en llano («Comic Vine»), para el origen de la
    candidata. Sin fuente registrada no se inventa una: «una fuente externa»."""
    if not series.metadata_source:
        return "una fuente externa"
    return NOMBRE_DE_FUENTE.get(str(series.metadata_source), "una fuente externa")


#: SCR2: la atribución legal (artículo + licencia CC-BY-SA 3.0) vive en `web/atribucion.py`,
#: compartida con la ficha de número y las sagas. Se reexporta desde aquí para no romper a
#: quien ya la importaba de este módulo.


def _archivo_mas_nuevo_que_la_cache(ruta: Path, cache: Path, mtime_ns: int | None) -> bool:
    """¿El archivo de la elección cambió después de materializar la portada en `cache`?

    La elección guarda una REFERENCIA al archivo, no una copia congelada: si el CBZ se sustituye,
    la portada se vuelve a sacar del archivo nuevo. El instante sale de `File.file_mtime_ns` (lo
    escribe el rescan) y, si la fila no lo tiene, del propio disco; si no se puede leer, se sirve la
    caché que hay (la caché manda mientras el archivo no demuestre ser más nuevo)."""
    try:
        de_cache = cache.stat().st_mtime_ns
    except OSError:
        return True
    if mtime_ns is not None:
        return mtime_ns > de_cache
    try:
        return ruta.stat().st_mtime_ns > de_cache
    except OSError:
        return False


async def _portada_elegida(series: Series, db: AsyncSession, covers: Path,
                           request: Request) -> Response | None:
    """La portada elegida a mano (prioridad 0), o `None` para seguir la cascada de siempre.

    La elección GANA a todo, también a la «previa con ancho suficiente» de #435 que hoy se sirve
    antes de `covers/v3/<serie>.jpg`: si no, una externa previa taparía la elección. Es una
    referencia al archivo: si el archivo se reemplazó, se materializa otra vez (una sola escritura
    de 600 px) antes de servirlo. Si ya no da portada (archivo desaparecido, RAR con marca de
    fallo), se cae a la cascada SIN borrar la elección ni marcar un error falso."""
    eleccion = eleccion_de_portada(series)
    if eleccion is None:
        return None
    v3_path = covers / CACHE_VERSION / f"{series.id}.jpg"
    if eleccion["tipo"] == TIPO_EXTERNA:
        externa_path = covers / CARPETA_EXTERNA / f"{series.id}.jpg"
        if await asyncio.to_thread(externa_path.is_file):
            data = await asyncio.to_thread(externa_path.read_bytes)
            return cached_image_response(request, data, "image/jpeg", _etag_for(externa_path))
        # La externa desapareció: la cascada la puede volver a intentar desde `cover_url`.
        return None
    archivos = await archivo_de_portada(db, series.id, UUID(str(eleccion["file_id"])))
    if not archivos:
        # El archivo elegido ya no está en la biblioteca: fallback, la elección se conserva por si
        # vuelve (un disco desconectado, un reescaneo posterior).
        return None
    file_id, ruta, formato, mtime_ns = archivos[0]
    if (await asyncio.to_thread(v3_path.is_file)
            and not await asyncio.to_thread(_archivo_mas_nuevo_que_la_cache,
                                            Path(ruta), v3_path, mtime_ns)):
        data = await asyncio.to_thread(v3_path.read_bytes)
        return cached_image_response(request, data, "image/jpeg", _etag_for(v3_path))
    # El archivo cambió (o no hay caché): se materializa de nuevo; la caché vieja no se sirve.
    resultado = await asyncio.to_thread(_primera_portada, [(file_id, ruta, formato)], covers)
    if resultado is None:
        return None
    data, content_type = resultado
    escrita = True
    try:
        await asyncio.to_thread(write_cover_cache, v3_path, data)
    except OSError:
        escrita = False
    etag = _etag_for(v3_path) if escrita else _etag_de_bytes(data)
    return cached_image_response(request, data, content_type, etag)


async def _respuesta_panel_portada(series: Series, request: Request, db: AsyncSession, candidatas,
                                   *, mensaje: str | None, error: str | None,
                                   actualizar_cabecera: bool = False) -> HTMLResponse:
    """El panel «Elegir portada» completo (lo pinta el GET perezoso y lo repinta el POST)."""
    version = await _version_de_portada(db, series)
    respuesta = templates.TemplateResponse(request, "_elegir_portada.html", {
        "series": series,
        "candidatas": ([candidatas.externa] if candidatas.externa else []) + list(candidatas.numeros),
        "hay_mas": candidatas.hay_mas,
        "siguiente_desde": MAX_CANDIDATAS,
        "portada_actual": (_url_de_portada(series, version)
                           if candidatas.hay_portada_actual else None),
        "nombre_fuente": _nombre_de_fuente(series),
        "eleccion": eleccion_de_portada(series),
        "mensaje": mensaje,
        "error": error,
        "actualizar_cabecera": actualizar_cabecera,
    })
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


async def _candidatas_para_panel(db: AsyncSession, series: Series, *, desde: int = 0):
    return await candidatas_de_portada(db, series, desde=desde)


@router.get("/{series_id}/portada/elegir", response_class=HTMLResponse)
async def panel_elegir_portada(series_id: UUID, request: Request,
                               db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """BL-INF6: panel «Elegir portada». Se pide al desplegar (lazy): la ficha no genera ni pide
    miniaturas hasta entonces."""
    series = await _serie_o_404(db, series_id)
    candidatas = await _candidatas_para_panel(db, series)
    return await _respuesta_panel_portada(series, request, db, candidatas, mensaje=None, error=None)


@router.get("/{series_id}/portada/candidatas", response_class=HTMLResponse)
async def mas_candidatas_de_portada(series_id: UUID, request: Request,
                                    desde: int = Query(default=MAX_CANDIDATAS, ge=0),
                                    db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """BL-INF6: la siguiente tanda de números para el «Ver más números» del panel."""
    series = await _serie_o_404(db, series_id)
    candidatas = await _candidatas_para_panel(db, series, desde=desde)
    respuesta = templates.TemplateResponse(request, "_portada_candidatas.html", {
        "series": series,
        "candidatas": candidatas.numeros,
        "hay_mas": candidatas.hay_mas,
        "siguiente_desde": desde + MAX_CANDIDATAS,
        "nombre_fuente": _nombre_de_fuente(series),
    })
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.post("/{series_id}/portada/elegir", response_class=HTMLResponse)
async def elegir_portada_serie(series_id: UUID, request: Request,
                               tipo: str = Form(""), issue_id: str = Form(""),
                               file_id: str = Form(""), url: str = Form(""),
                               db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """BL-INF6: guarda la portada elegida y regenera SU caché (600 px).

    Seguridad sin token, por identidad del candidato: un `file_id` solo vale si es un archivo no
    ausente de un número de ESTA serie, y una `url` externa solo vale si es la `cover_url` que la
    serie ya tenía (la única externa que el panel ofrece). La acción es idempotente y reversible
    eligiendo otra; lo peor que consigue un formulario manipulado es volver a elegir una portada
    que ya estaba disponible. No se escribe en los archivos de la biblioteca.
    """
    series = await _serie_o_404(db, series_id)
    covers = get_settings().covers_cache_path
    mensaje = error = None

    if tipo == TIPO_ARCHIVO:
        try:
            issue_uuid, file_uuid = UUID(issue_id), UUID(file_id)
        except (ValueError, TypeError, AttributeError):
            error = AVISO_PORTADA_YA_NO_ESTA
        else:
            archivos = await archivos_de_numero(db, series.id, issue_uuid, file_id=file_uuid)
            if not archivos:
                error = AVISO_PORTADA_YA_NO_ESTA
            else:
                estado: dict = {}
                resultado = await asyncio.to_thread(
                    _primera_portada, archivos, covers, estado=estado)
                v3_path = covers / CACHE_VERSION / f"{series.id}.jpg"
                if resultado is None:
                    error = (MENSAJE_PORTADA_LECTOR_OCUPADO if estado.get("ocupado")
                             else MENSAJE_PORTADA_NO_SALIO)
                else:
                    datos, _tipo_imagen = resultado
                    try:
                        await asyncio.to_thread(write_cover_cache, v3_path, datos)
                    except OSError:
                        logger.warning("cover.eleccion_sin_espacio", serie=series.id)
                        error = MENSAJE_PORTADA_SIN_ESPACIO
                    else:
                        guardar_eleccion(series, tipo=TIPO_ARCHIVO,
                                         file_id=estado.get("file_id", file_uuid))
                        await db.flush()
                        mensaje = MENSAJE_PORTADA_ELEGIDA
    elif tipo == TIPO_EXTERNA:
        elegible = (series.cover_url and not es_portada_de_relleno(series.cover_url)
                    and url and url == series.cover_url)
        if not elegible:
            error = AVISO_PORTADA_YA_NO_ESTA
        else:
            ruta = await asyncio.to_thread(mejorar_portada_externa, covers, series.id)
            if ruta is None:
                error = MENSAJE_PORTADA_EXTERNA_PERDIDA
            else:
                guardar_eleccion(series, tipo=TIPO_EXTERNA, url=series.cover_url)
                await db.flush()
                mensaje = MENSAJE_PORTADA_ELEGIDA
    else:
        error = AVISO_PORTADA_YA_NO_ESTA

    candidatas = await _candidatas_para_panel(db, series)
    return await _respuesta_panel_portada(
        series, request, db, candidatas, mensaje=mensaje, error=error,
        actualizar_cabecera=mensaje is not None)


@router.post("/{series_id}/portada/quitar", response_class=HTMLResponse)
async def quitar_portada_serie(series_id: UUID, request: Request,
                               db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """BL-INF6: quita la elección y devuelve la serie a la portada automática.

    No borra ningún archivo de la biblioteca. De la caché de archivo (`v3`) solo retira la
    generada por la elección: si se quedara, la cascada seguiría sirviendo la portada elegida y
    «volver a la automática» no sería verdad. La `v3` se regenera sola (perezosa) cuando haga falta."""
    series = await _serie_o_404(db, series_id)
    covers = get_settings().covers_cache_path
    mensaje = error = None
    eleccion = eleccion_de_portada(series)
    if eleccion is None:
        error = AVISO_SIN_ELECCION
    else:
        quitar_eleccion(series)
        if eleccion["tipo"] == TIPO_ARCHIVO:
            v3_path = covers / CACHE_VERSION / f"{series.id}.jpg"
            try:
                await asyncio.to_thread(v3_path.unlink, missing_ok=True)
            except OSError:
                logger.warning("cover.eleccion_cache_no_borrada", serie=series.id)
        await db.flush()
        mensaje = MENSAJE_PORTADA_AUTOMATICA
    candidatas = await _candidatas_para_panel(db, series)
    return await _respuesta_panel_portada(
        series, request, db, candidatas, mensaje=mensaje, error=error,
        actualizar_cabecera=mensaje is not None)


@router.get("/{series_id}/portada/externa.jpg")
async def portada_externa_imagen(series_id: UUID, request: Request,
                                 db: AsyncSession = Depends(get_db)) -> Response:
    """BL-INF6: la portada externa cacheada como miniatura del selector. Solo lectura: si no
    existe, 404 sin caché (el marcador de `ui.portada` cubre el hueco)."""
    series = await db.get(Series, series_id)
    if series is None:
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    ruta = get_settings().covers_cache_path / CARPETA_EXTERNA / f"{series_id}.jpg"
    if not await asyncio.to_thread(ruta.is_file):
        return Response(status_code=404, headers={"Cache-Control": "no-store"})
    datos = await asyncio.to_thread(ruta.read_bytes)
    return cached_image_response(request, datos, "image/jpeg", f'"{ruta.stat().st_mtime_ns}"')


# ── #478/BL-CNV1: conversión CBR→CBZ (vista previa + confirmación) ───────────────────────────────

def _servicio_conversion(db):
    return ConversionDeArchivo(db, secret=get_settings().secret_key)


def _plantilla_conversion(request: Request) -> str:
    """Fragmento para HTMX; página completa cuando la piden navegando (enlace, URL a mano)."""
    if request.headers.get("HX-Request") == "true":
        return "_conversion_previa.html"
    return "conversion_pagina.html"


async def _serie_para_conversion(db, series_id, file_id):
    series = await _serie_o_404(db, series_id)
    return series


@router.get("/{series_id}/archivos/{file_id}/convertir", response_class=HTMLResponse)
async def convertir_vista_previa(series_id: UUID, file_id: UUID, request: Request,
                                 db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    try:
        series = await _serie_para_conversion(db, series_id, file_id)
    except HTTPException:
        if request.headers.get("HX-Request") == "true":
            return _sin_cache_conversion(HTMLResponse(""))
        raise
    try:
        vista = await _servicio_conversion(db).previsualizar(series_id, file_id)
    except Exception as exc:  # noqa: BLE001 — archivo/serie no encontrado
        if exc.__class__.__name__ in ("TokenInvalidoError", "SerieNoEncontrada"):
            raise HTTPException(status_code=404, detail="Archivo no encontrado") from None
        raise
    return _sin_cache_conversion(templates.TemplateResponse(
        request, _plantilla_conversion(request), {
            "series": series, "vista": vista, "modo": "convertir"}))


@router.post("/{series_id}/archivos/{file_id}/convertir", response_class=HTMLResponse)
async def convertir_confirmar(series_id: UUID, file_id: UUID, request: Request,
                              token: str = Form(..., max_length=MAX_TOKEN_CONVERSION),
                              forzar_compartido: str = Form(default=""),
                              db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    series = await _serie_o_404(db, series_id)
    clave = f"individual:{series_id}:{file_id}"
    ya = _CONVERSIONES_ACTIVAS.get(clave)
    if ya:
        return _sin_cache_conversion(_fragmento_en_curso(request, ya, series))
    tarea = tareas.iniciar("convertir", total=1,
                           enlace=f"/ui/series/{series_id}", origen=clave)
    if tarea is None:
        return _sin_cache_conversion(templates.TemplateResponse(
            request, "_conversion_error.html",
            {"series": series, "file_id": file_id,
             "mensaje": "Hay demasiadas tareas en curso. Inténtalo en un momento."}))
    tid = tarea.id
    servicio = _servicio_conversion(db)
    _podar_conversiones()
    _CONVERSIONES[tid] = {"tipo": "individual", "series": series,
                          "file_id": file_id, "resultado": None, "error": None}
    _CONVERSIONES_ACTIVAS[clave] = tid
    forzar = bool(forzar_compartido)

    async def _trabajo() -> None:
        try:
            if type(servicio).__name__ == "ConversionDeArchivo":
                await _fondo_confirmar(tid, token, file_id, series_id, forzar)
            else:
                tareas.actualizar(tid, fase="Convirtiendo", hechos=0, total=1)
                _CONVERSIONES[tid]["resultado"] = await servicio.confirmar(
                    token, forzar_compartido=forzar,
                    file_id_esperado=file_id, serie_id_esperado=series_id)
                tareas.actualizar(tid, fase="Comprobando", hechos=1, total=1)
                tareas.terminar(tid, resumen="Conversión terminada")
        except BaseException as exc:
            _CONVERSIONES[tid]["error"] = type(exc).__name__
            _CONVERSIONES[tid]["error_obj"] = exc
            tareas.error(tid, tipo_error=type(exc).__name__)
        finally:
            _CONVERSIONES_ACTIVAS.pop(clave, None)
            _CONVERSIONES_FIN[tid] = time.monotonic()

    real = type(servicio).__name__ == "ConversionDeArchivo"
    real = True
    lanzado = _lanzar_fondo(_trabajo, real)
    if await _esperar_resultado(tid, lanzado, real):
        datos = _CONVERSIONES[tid]
        if datos["error"]:
            exc = datos.get("error_obj")
            if exc is not None and type(exc).__name__ in ("TokenCaducadoError", "TokenInvalidoError"):
                if request.headers.get("HX-Request") == "true":
                    return _sin_cache_conversion(templates.TemplateResponse(
                        request, "_conversion_error.html",
                        {"series": series, "file_id": file_id, "mensaje": str(exc)}))
                codigo = 410 if type(exc).__name__ == "TokenCaducadoError" else 400
                raise HTTPException(status_code=codigo, detail=str(exc)) from None
            return _sin_cache_conversion(templates.TemplateResponse(
                request, "_conversion_error.html",
                {"series": series, "file_id": file_id,
                 "mensaje": "No se pudo completar la conversión."}))
        return _sin_cache_conversion(templates.TemplateResponse(
            request, "conversion_resultado.html",
            {"series": series, "resultado": datos["resultado"]}))
    return _sin_cache_conversion(_fragmento_en_curso(request, tid, series))


@router.get("/{series_id}/conversion/estado/{tid}", response_class=HTMLResponse)
async def conversion_estado(series_id: UUID, tid: str, request: Request,
                             db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    _podar_conversiones()
    datos = _CONVERSIONES.get(tid)
    if datos is None or str(datos["series"].id) != str(series_id):
        return _sin_cache_conversion(templates.TemplateResponse(
            request, "_conversion_error.html",
            {"series": None, "file_id": None, "mensaje": "La conversión ya no está disponible."},
            status_code=404))
    series = datos["series"]
    if datos.get("error"):
        return _sin_cache_conversion(templates.TemplateResponse(
            request, "_conversion_error.html",
            {"series": series, "file_id": datos.get("file_id"),
             "mensaje": "No se pudo completar la conversión."}))
    if datos.get("resultado") is not None:
        if datos["tipo"] == "lote":
            return _sin_cache_conversion(templates.TemplateResponse(
                request, "_conversion_lote.html",
                {"series": series, "lote": datos.get("lote"), "resultado": datos["resultado"]}))
        return _sin_cache_conversion(templates.TemplateResponse(
            request, "conversion_resultado.html",
            {"series": series, "resultado": datos["resultado"]}))
    return _sin_cache_conversion(_fragmento_en_curso(
        request, tid, series, lote=datos["tipo"] == "lote"))


@router.get("/{series_id}/archivos/{file_id}/convertir/deshacer", response_class=HTMLResponse)
async def deshacer_conversion_previa(series_id: UUID, file_id: UUID, request: Request,
                                     db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    try:
        series = await _serie_o_404(db, series_id)
    except HTTPException:
        if request.headers.get("HX-Request") == "true":
            return _sin_cache_conversion(HTMLResponse(""))
        raise
    try:
        vista = await _servicio_conversion(db).previsualizar_deshacer(series_id, file_id)
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=404, detail="No hay conversión que deshacer") from None
    return _sin_cache_conversion(templates.TemplateResponse(
        request, _plantilla_conversion(request), {
            "series": series, "vista": vista, "modo": "deshacer"}))


@router.post("/{series_id}/archivos/{file_id}/convertir/deshacer", response_class=HTMLResponse)
async def deshacer_conversion_confirmar(series_id: UUID, file_id: UUID, request: Request,
                                        token: str = Form(..., max_length=MAX_TOKEN_CONVERSION),
                                        forzar_compartido: str = Form(default=""),
                                        db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    series = await _serie_o_404(db, series_id)
    clave = f"deshacer:{series_id}:{file_id}"
    ya = _CONVERSIONES_ACTIVAS.get(clave)
    if ya:
        return _sin_cache_conversion(_fragmento_en_curso(request, ya, series))
    tarea = tareas.iniciar("deshacer", total=1,
                           enlace=f"/ui/series/{series_id}", origen=clave)
    if tarea is None:
        return _sin_cache_conversion(templates.TemplateResponse(
            request, "_conversion_error.html",
            {"series": series, "file_id": file_id,
             "mensaje": "Hay demasiadas tareas en curso. Inténtalo en un momento."}))
    tid = tarea.id
    _podar_conversiones()
    _CONVERSIONES[tid] = {"tipo": "deshacer", "series": series,
                          "file_id": file_id, "resultado": None, "error": None}
    _CONVERSIONES_ACTIVAS[clave] = tid
    forzar = bool(forzar_compartido)

    async def _trabajo() -> None:
        try:
            await _fondo_deshacer(tid, token, file_id, series_id, forzar)
        finally:
            _CONVERSIONES_ACTIVAS.pop(clave, None)
            _CONVERSIONES_FIN[tid] = time.monotonic()

    lanzado = _lanzar_fondo(_trabajo, True)
    if await _esperar_resultado(tid, lanzado, True):
        datos = _CONVERSIONES[tid]
        if datos.get("error"):
            exc = datos.get("error_obj")
            if exc is not None and type(exc).__name__ in ("TokenCaducadoError", "TokenInvalidoError"):
                if request.headers.get("HX-Request") == "true":
                    return _sin_cache_conversion(templates.TemplateResponse(
                        request, "_conversion_error.html",
                        {"series": series, "file_id": file_id, "mensaje": str(exc)}))
                codigo = 410 if type(exc).__name__ == "TokenCaducadoError" else 400
                raise HTTPException(status_code=codigo, detail=str(exc)) from None
            return _sin_cache_conversion(templates.TemplateResponse(
                request, "_conversion_error.html",
                {"series": series, "file_id": file_id,
                 "mensaje": "No se pudo deshacer la conversión."}))
        return _sin_cache_conversion(templates.TemplateResponse(
            request, "conversion_resultado.html",
            {"series": series, "resultado": datos["resultado"]}))
    return _sin_cache_conversion(_fragmento_en_curso(request, tid, series))


@router.get("/{series_id}/convertir", response_class=HTMLResponse)
async def convertir_lote_previa(series_id: UUID, request: Request,
                                db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    series = await _serie_o_404(db, series_id)
    lote = await _servicio_conversion(db).previsualizar_lote(series_id)
    return _sin_cache_conversion(templates.TemplateResponse(request, "_conversion_lote.html", {
        "series": series, "lote": lote, "resultado": None}))


@router.post("/{series_id}/convertir", response_class=HTMLResponse)
async def convertir_lote_confirmar(series_id: UUID, request: Request,
                                   db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    series = await _serie_o_404(db, series_id)
    clave = f"lote:{series_id}"
    ya = _CONVERSIONES_ACTIVAS.get(clave)
    if ya:
        return _sin_cache_conversion(_fragmento_en_curso(request, ya, series, lote=True))
    lote_previo = await _servicio_conversion(db).previsualizar_lote(series_id)
    total_lote = len(getattr(lote_previo, "archivos", []) or [])
    tarea = tareas.iniciar("convertir", total=total_lote or None,
                           enlace=f"/ui/series/{series_id}", origen=clave)
    if tarea is None:
        return _sin_cache_conversion(templates.TemplateResponse(
            request, "_conversion_error.html",
            {"series": series, "file_id": None,
             "mensaje": "Hay demasiadas tareas en curso. Inténtalo en un momento."}))
    tid = tarea.id
    servicio_lote = _servicio_conversion(db)
    if type(servicio_lote).__name__ != "ConversionDeArchivo":
        try:
            resultado = await servicio_lote.convertir_lote(series_id)
            lote = await servicio_lote.previsualizar_lote(series_id)
            tareas.terminar(tid, resumen="Lote convertido")
            return _sin_cache_conversion(templates.TemplateResponse(
                request, "_conversion_lote.html",
                {"series": series, "lote": lote, "resultado": resultado}))
        except BaseException as exc:
            tareas.error(tid, tipo_error=type(exc).__name__)
            raise
    _podar_conversiones()
    _CONVERSIONES[tid] = {"tipo": "lote", "series": series,
                          "resultado": None, "lote": None, "error": None}
    _CONVERSIONES_ACTIVAS[clave] = tid

    async def _trabajo() -> None:
        try:
            await _fondo_lote(tid, series_id)
        finally:
            _CONVERSIONES_ACTIVAS.pop(clave, None)
            _CONVERSIONES_FIN[tid] = time.monotonic()

    real = True
    lanzado = _lanzar_fondo(_trabajo, real)
    if await _esperar_resultado(tid, lanzado, real):
        datos = _CONVERSIONES[tid]
        if datos.get("error"):
            return _sin_cache_conversion(templates.TemplateResponse(
                request, "_conversion_error.html",
                {"series": series, "file_id": None,
                 "mensaje": "No se pudo completar la conversión."}))
        return _sin_cache_conversion(templates.TemplateResponse(
            request, "_conversion_lote.html",
            {"series": series, "lote": datos.get("lote"), "resultado": datos["resultado"]}))
    return _sin_cache_conversion(_fragmento_en_curso(request, tid, series, lote=True))


def _sin_cache_conversion(respuesta: HTMLResponse) -> HTMLResponse:
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


# CNV5-3: qué decir en la sección de fuentes sin consultar ninguna fuente.
def _fuentes_disponibles(series: Series) -> tuple[bool, str | None, str | None]:
    from zascarr.config import get_settings
    from zascarr.core.propuestas_comicinfo import (
        FuenteComicInfo,
        fuentes_para_tradicion,
    )

    identidades = any(getattr(series, campo, None) for campo in
                      ("comic_vine_id", "anilist_id", "tebeosfera_slug", "gcd_id"))
    if not identidades:
        return (False,
                "Esta serie todavía no está asociada a ninguna fuente. Asíciala primero para "
                "poder completar sus datos.", f"/ui/series/{series.id}/asociar")
    s = get_settings()
    encendidas = {
        FuenteComicInfo.COMIC_VINE: bool(getattr(s, "comicvine_enabled", False)),
        FuenteComicInfo.ANILIST: bool(getattr(s, "anilist_enabled", False)),
        FuenteComicInfo.TEBEOSFERA: bool(getattr(s, "tebeosfera_enabled", False)),
        FuenteComicInfo.GCD: bool(getattr(s, "gcd_enabled", False)),
    }
    admitidas = set(fuentes_para_tradicion(series.tradition))
    if not any(encendidas[f] and f in admitidas for f in FuenteComicInfo):
        return (False,
                "No hay fuentes de datos encendidas. Enciéndelas en Ajustes o guarda lo que ya "
                "tienes.", "/ui/ajustes")
    return True, None, None


def _bloqueados_de(issue: Issue, series: Series) -> set[str]:
    bloqueados: set[str] = set()
    for tag, (entidad, campo) in _LOCK_DE.items():
        objetivo = issue if entidad == "issue" else series
        if campo in (getattr(objetivo, "locked_fields", None) or []):
            bloqueados.add(tag)
    return bloqueados


def _fragmento_fuentes(request, series, sesion, *, estado: int = 200):
    respuesta = templates.TemplateResponse(
        request, "_comicinfo_fuentes.html",
        {"series": series, "sesion": sesion, "campos": sesion.campos_ui(),
         "estados": sesion.estados, "avisos": sesion.avisos})
    respuesta.headers["Cache-Control"] = "no-store"
    respuesta.status_code = estado
    return respuesta


@router.get("/{series_id}/archivos/{file_id}/comicinfo/fuentes", response_class=HTMLResponse)
async def comicinfo_fuentes(series_id: UUID, file_id: UUID, request: Request,
                            db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    series = await _serie_o_404(db, series_id)
    file = await db.get(File, file_id)
    issue = await db.get(Issue, file.issue_id) if file is not None and file.issue_id else None
    if file is None or issue is None or issue.series_id != series_id:
        raise HTTPException(status_code=404, detail="Archivo no encontrado",
                            headers={"Cache-Control": "no-store"})
    try:
        resultado = await PropuestasComicInfoService(db).proponer(file_id)
    except ArchivoSinIssueError:
        raise HTTPException(status_code=404, detail="Archivo no encontrado",
                            headers={"Cache-Control": "no-store"}) from None
    ruta = Path(file.file_path)
    try:
        st = ruta.stat()
        sha = hashlib.sha256(await asyncio.to_thread(ruta.read_bytes)).hexdigest()
    except OSError:
        raise HTTPException(status_code=404, detail="Archivo no encontrado",
                            headers={"Cache-Control": "no-store"}) from None
    sesion = ALMACEN.crear(
        file_id=file.id, serie_id=series.id, ruta=str(ruta), tamano=st.st_size,
        mtime_ns=st.st_mtime_ns, sha256=sha, propuestas=resultado.campos,
        estados=resultado.estados, avisos=resultado.avisos,
        bloqueados=_bloqueados_de(issue, series))
    return _fragmento_fuentes(request, series, sesion)


@router.post("/{series_id}/archivos/{file_id}/comicinfo/fuentes", response_class=HTMLResponse)
async def comicinfo_fuentes_guardar(series_id: UUID, file_id: UUID, request: Request,
                                    db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    series = await _serie_o_404(db, series_id)
    form = await request.form()
    operacion_id = str(form.get("operacion_id") or "")
    try:
        sesion = ALMACEN.obtener(operacion_id)
    except SesionCaducadaError:
        return _fragmento_caducado(request, series)
    if sesion.file_id != str(file_id) or sesion.serie_id != str(series_id):
        raise HTTPException(status_code=400, detail="La propuesta no es para este archivo.",
                            headers={"Cache-Control": "no-store"})
    file = await db.get(File, file_id)
    issue = await db.get(Issue, file.issue_id) if file is not None and file.issue_id else None
    if file is None or issue is None or issue.series_id != series_id:
        raise HTTPException(status_code=400, detail="El archivo ya no pertenece a esta serie.",
                            headers={"Cache-Control": "no-store"})
    ruta = Path(file.file_path)
    try:
        st = ruta.stat()
        sha_actual = hashlib.sha256(await asyncio.to_thread(ruta.read_bytes)).hexdigest()
    except OSError:
        st = None
        sha_actual = None
    if (st is None or str(ruta) != sesion.ruta or st.st_size != sesion.tamano
            or st.st_mtime_ns != sesion.mtime_ns or sha_actual != sesion.sha256):
        return _fragmento_cambiado(request, series)
    try:
        for clave, valor in form.multi_items():
            if clave.startswith("campo:"):
                tag = clave.split(":", 1)[1]
                sesion = ALMACEN.elegir(operacion_id, tag, str(valor) or None)
    except SesionCaducadaError:
        return _fragmento_caducado(request, series)
    except KeyError:
        raise HTTPException(status_code=400,
                            detail="Esa opción no es válida para este campo.",
                            headers={"Cache-Control": "no-store"}) from None
    return _fragmento_fuentes(request, series, sesion)


def _fragmento_caducado(request, series):
    respuesta = templates.TemplateResponse(
        request, "_comicinfo_fuentes.html",
        {"series": series, "sesion": None, "campos": (), "estados": (), "avisos": (),
         "mensaje": "La búsqueda de datos ha caducado. Vuelve a buscar; no se ha cambiado nada."})
    respuesta.headers["Cache-Control"] = "no-store"
    respuesta.status_code = 410
    return respuesta


def _fragmento_cambiado(request, series):
    respuesta = templates.TemplateResponse(
        request, "_comicinfo_fuentes.html",
        {"series": series, "sesion": None, "campos": (), "estados": (), "avisos": (),
         "mensaje": "El tebeo cambió desde que viste la vista previa. Vuelve a abrirla; "
                    "no se ha cambiado nada."})
    respuesta.headers["Cache-Control"] = "no-store"
    respuesta.status_code = 409
    return respuesta


# ── #480/BL-CNV3: ComicInfo desde la ficha (mismo plan de B6) ────────────────────────────────────

def _servicio_comicinfo(db):
    return ComicInfoFichaService(db)


def _sin_cache_comicinfo(respuesta: HTMLResponse) -> HTMLResponse:
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.get("/{series_id}/archivos/{file_id}/comicinfo", response_class=HTMLResponse)
async def comicinfo_vista_previa(series_id: UUID, file_id: UUID, request: Request,
                                 db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    series = await _serie_o_404(db, series_id)
    try:
        vista = await _servicio_comicinfo(db).previsualizar(series_id, file_id)
    except Exception as exc:  # noqa: BLE001
        if exc.__class__.__name__ == "TokenInvalidoError":
            raise HTTPException(status_code=404, detail="Archivo no encontrado") from None
        raise
    disponibles, mensaje, enlace = _fuentes_disponibles(series)
    return _sin_cache_comicinfo(templates.TemplateResponse(
        request, "_comicinfo_previa.html", {
            "series": series, "vista": vista, "file_id": file_id,
            "fuentes_disponibles": disponibles, "fuentes_mensaje": mensaje,
            "fuentes_enlace": enlace,
        }))


@router.post("/{series_id}/archivos/{file_id}/comicinfo", response_class=HTMLResponse)
async def comicinfo_guardar(series_id: UUID, file_id: UUID, request: Request,
                            token: str = Form(..., max_length=MAX_TOKEN_COMICINFO),
                            forzar_compartido: str = Form(default=""),
                            db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    series = await _serie_o_404(db, series_id)
    try:
        resultado = await _servicio_comicinfo(db).aplicar(
            token, forzar_compartido=bool(forzar_compartido),
            file_id_esperado=file_id, serie_id_esperado=series_id)
    except Exception as exc:  # noqa: BLE001
        if exc.__class__.__name__ == "TokenCaducadoError":
            raise HTTPException(status_code=410, detail=str(exc),
                                headers={"Cache-Control": "no-store"}) from None
        if exc.__class__.__name__ == "TokenInvalidoError":
            raise HTTPException(status_code=400, detail=str(exc),
                                headers={"Cache-Control": "no-store"}) from None
        raise
    plantilla = ("comicinfo_resultado.html"
                 if request.headers.get("HX-Request") == "true"
                 else "comicinfo_resultado_pagina.html")
    return _sin_cache_comicinfo(templates.TemplateResponse(
        request, plantilla, {"series": series, "resultado": resultado}))
