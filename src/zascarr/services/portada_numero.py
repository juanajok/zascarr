"""BL-INF4 (#590): miniatura de la portada de un número, cacheada por archivo.

La usan la vista previa al pasar el ratón por los chips de la ficha (esta historia), la ficha
del número, el selector de portada (BL-INF6), las tarjetas de Biblioteca (BL-INF7) y, desde
BL-PORT8, la miniatura de un archivo sin número en «Por revisar». La clave de caché siempre es
el archivo.

- **Sin red**: la portada sale del propio archivo del número (ZIP por contenido, RAR con `unar`
  a través del turno único y los topes de #418).
- **Caché por `File.id`** en `<covers>/v3/numero/<file_id>.jpg` (240 px, previa) y
  `<file_id>-<ancho>.jpg` (p. ej. 600 px, ficha del número): un número con el mismo archivo
  reutiliza la miniatura; la marca de fallo RAR se invalida por `mtime`/tamaño.
- **Una sola generación por (archivo, ancho)** (lock `asyncio`) y escritura atómica.
- **Respeta `LECTOR_RAR_ENABLED=false`**: con el lector apagado, un RAR no es candidato y no se
  envía a `lsar`/`unar` (ADR-0015, FR-34 de BL-PORT3).
- No escribe en la biblioteca ni en la base de datos.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import tempfile
import time
from pathlib import Path
from uuid import UUID
from weakref import WeakValueDictionary

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.core.formato_contenedor import VERSION_PAGINAS
from zascarr.models import File, Firma, Issue
from zascarr.utils.cover import (
    CACHE_VERSION,
    es_candidato_de_portada,
    extract_cover_thumbnail,
    puede_tener_portada,
)
from zascarr.utils.espacio import comprobar_espacio
from zascarr.utils.lector_rar import ErrorRar
from zascarr.utils.lector_rar import disponible as lector_rar_disponible
from zascarr.utils.portada_rar import (
    EXTENSIONES_RAR,
    MOTIVOS_DEL_ARCHIVO,
    es_rar_candidato,
    escribir_marca,
    marca_vigente,
    portada_de_rar,
)

logger = structlog.get_logger()

#: Ancho de la miniatura de la vista previa (hover/foco).
ANCHO_PREVIA = 240
#: Ancho de la portada en la ficha del número (mismo tamaño que la portada de serie).
ANCHO_FICHA = 600
#: Portada ampliada del visor (HD).
ANCHO_HD = 1200
#: Archivos que se miran como mucho por número (hay números con varias ediciones/archivos).
MAX_ARCHIVOS_NUMERO = 3
#: Tope de tiempo para no bloquear un hover con una serie de CBR lentos.
PRESUPUESTO_PREVIA_S = 6.0
#: Presupuesto de memoria por miniatura: una página de 40 Mpx no se decodifica para 240 px.
#: 12 Mpx cubre los escaneos 4K habituales (2619×4106 ≈ 10,75 Mpx) sin abrir la puerta a
#: páginas desmedidas; antes 6 Mpx los rechazaba y los marcaba como «sin portada» para siempre.
MAX_PIXELES_PREVIA = 12_000_000
MAX_PIXELES_FICHA = 12_000_000
MAX_PIXELES_HD = 20_000_000
#: Generaciones simultáneas como máximo en todo el proceso.
_GENERACIONES = asyncio.Semaphore(2)

#: Un lock por (archivo, ancho) mientras dura una generación; se libera solo al terminar.
_cerrojos: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()


def _huella(path: Path) -> dict | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return {"tamano": st.st_size, "mtime_ns": st.st_mtime_ns}


def _camino_huella(camino: Path, *, negativa: bool = False) -> Path:
    sufijo = ".sin-portada.json" if negativa else ".json"
    return camino.with_name(camino.name + sufijo)


def _huella_vigente(camino: Path, path: Path, *, negativa: bool = False) -> bool:
    huella = _huella(path)
    if huella is None:
        return False
    try:
        guardada = json.loads(_camino_huella(camino, negativa=negativa).read_text())
    except (OSError, ValueError, TypeError):
        return not negativa
    # BL-LEC10: un «sin portada» decidido con otra regla de páginas no vale.
    if negativa and guardada.get("version") != VERSION_PAGINAS:
        return False
    return (guardada.get("tamano") == huella["tamano"]
            and guardada.get("mtime_ns") == huella["mtime_ns"])


def _escribir_huella(camino: Path, path: Path, *, negativa: bool = False) -> None:
    huella = _huella(path)
    if huella is None:
        return
    try:
        camino.parent.mkdir(parents=True, exist_ok=True)
        if negativa:
            huella["version"] = VERSION_PAGINAS
        _camino_huella(camino, negativa=negativa).write_text(json.dumps(huella))
    except OSError as exc:
        logger.warning("previa.huella_sin_escribir", motivo=type(exc).__name__)


def carpeta_de_previas(settings=None) -> Path:
    return Path((settings or get_settings()).covers_cache_path) / CACHE_VERSION / "numero"


def _camino(carpeta: Path, file_id: UUID, ancho: int) -> Path:
    sufijo = "" if ancho == ANCHO_PREVIA else f"-{ancho}"
    return carpeta / f"{file_id}{sufijo}.jpg"


def puede_tener_previa(ruta: str | Path, formato_contenido: dict | None = None, *,
                       lector_rar: bool = True) -> bool:
    """¿Merece la pena pedir la miniatura cacheada de este archivo? **Sin E/S.**

    Es el predicado de la tarjeta de «Por revisar» (BL-PORT8): a diferencia de
    `puede_tener_portada`, que es el del extractor ZIP, aquí un `.cbr`/`.rar` RAR o desconocido
    cuenta cuando el lector de RAR está encendido. No abre ni hace `stat`: decide con la
    extensión y el `formato_contenido` ya guardado. Si no hay nada guardado, pide (el servicio
    resolverá por firma); si lo guardado dice que no es RAR ni un ZIP-tebeo, no pide.
    """
    if puede_tener_portada(ruta, formato_contenido):
        return True
    if not lector_rar:
        return False
    ext = Path(str(ruta)).suffix.lower()
    if not ext or ext not in EXTENSIONES_RAR:
        return False
    firma = (formato_contenido or {}).get("firma")
    return not firma or firma in (Firma.RAR.value, Firma.ILEGIBLE.value)


async def _archivos_del_numero(db: AsyncSession, serie_id: UUID,
                               issue_id: UUID) -> list[tuple[UUID, str, dict | None]]:
    filas = (await db.execute(
        select(File.id, File.file_path, File.metadata_["formato_contenido"])
        .join(Issue, File.issue_id == Issue.id)
        .where(Issue.id == issue_id, Issue.series_id == serie_id, File.is_missing.is_(False))
        .order_by(File.file_path)
        .limit(MAX_ARCHIVOS_NUMERO)
    )).all()
    return [(fid, str(ruta), formato) for fid, ruta, formato in filas]


def _generar(archivos: list[tuple[UUID, str, dict | None]],
             settings, ancho: int, max_pixeles: int,
             estado: dict | None = None) -> tuple[bytes, UUID] | None:
    """Extrae la primera página del primer archivo que pueda darla. Sin BD y sin locks: se llama
    desde un hilo. El interruptor del lector de RAR se respeta igual que en `_primera_portada`.

    `estado["agotado"]` distingue un fallo de contenido de haberse quedado sin presupuesto:
    solo el segundo no debe dejar caché negativa, porque mañana el mismo archivo puede caber.
    """
    if estado is not None:
        estado["agotado"] = False
        estado["no_concluyente"] = False
        estado["rar"] = set()
    covers = Path(settings.covers_cache_path)
    marcas = covers / CACHE_VERSION
    limite = time.monotonic() + PRESUPUESTO_PREVIA_S
    herramienta = None if getattr(settings, "lector_rar_enabled", True) else False
    for file_id, ruta, formato in archivos:
        if time.monotonic() >= limite:
            if estado is not None:
                estado["agotado"] = True
            break
        path = Path(ruta)
        es_rar = es_rar_candidato(path, formato)
        if not es_rar and not es_candidato_de_portada(path, formato):
            continue
        if es_rar:
            if estado is not None:
                estado["rar"].add(file_id)
            if herramienta is False:
                continue
            if herramienta is None:
                herramienta = lector_rar_disponible()
            if not herramienta:
                if estado is not None:
                    estado["no_concluyente"] = True
                continue
            if marca_vigente(marcas, file_id, path):
                continue
            try:
                datos, _tipo = portada_de_rar(path, covers, ancho=ancho,
                                              max_pixeles=max_pixeles)
                return datos, file_id
            except ErrorRar as exc:
                if exc.motivo in MOTIVOS_DEL_ARCHIVO:
                    escribir_marca(marcas, file_id, path, exc.motivo)
                elif estado is not None:
                    estado["no_concluyente"] = True
                continue
            except Exception:      # error de entorno inesperado: se reintenta, sin marca
                if estado is not None:
                    estado["no_concluyente"] = True
                continue
        resultado = extract_cover_thumbnail(path, formato, ancho=ancho,
                                            max_pixeles=max_pixeles)
        if resultado:
            return resultado[0], file_id
    return None


async def _ruta_previa_de_archivos(archivos: list[tuple[UUID, str, dict | None]], *,
                                   ancho: int, settings,
                                   solo_archivo: bool = False) -> Path | None:
    """Núcleo compartido: caché por archivo, generación y marcas. Sin BD.

    `solo_archivo` es el camino de «Por revisar» (BL-PORT8): no añade huella negativa genérica
    a un RAR y respeta los fallos no concluyentes; el de número conserva su política anterior.
    """
    carpeta = carpeta_de_previas(settings)
    if not archivos:
        return None
    for file_id, ruta, _formato in archivos:
        camino = _camino(carpeta, file_id, ancho)
        if camino.is_file() and _huella_vigente(camino, Path(ruta)):
            return camino
    if all(_huella_vigente(_camino(carpeta, fid, ancho), Path(ruta), negativa=True)
           for fid, ruta, _formato in archivos):
        return None
    cerrojo = _cerrojos.setdefault(f"{archivos[0][0]}:{ancho}", asyncio.Lock())
    async with cerrojo:
        for file_id, ruta, _formato in archivos:
            camino = _camino(carpeta, file_id, ancho)
            if camino.is_file() and _huella_vigente(camino, Path(ruta)):
                return camino
        if all(_huella_vigente(_camino(carpeta, fid, ancho), Path(ruta), negativa=True)
               for fid, ruta, _formato in archivos):
            return None
        max_pixeles = (MAX_PIXELES_PREVIA if ancho == ANCHO_PREVIA
                       else MAX_PIXELES_HD if ancho == ANCHO_HD else MAX_PIXELES_FICHA)
        estado_generacion: dict = {}
        try:
            async with _GENERACIONES:
                generado = await asyncio.wait_for(
                    asyncio.to_thread(_generar, archivos, settings, ancho, max_pixeles,
                                      estado_generacion),
                    timeout=PRESUPUESTO_PREVIA_S)
        except TimeoutError:
            logger.warning("previa.tiempo_agotado", ancho=ancho)
            return None
        if generado is None and estado_generacion.get("agotado"):
            # No es «este archivo no tiene portada»: es que no ha cabido en el presupuesto.
            # No se cachea en negativo para que un reintento posterior sí lo intente.
            logger.info("previa.presupuesto_generacion_agotado", ancho=ancho)
            return None
        if generado is None and solo_archivo and estado_generacion.get("no_concluyente"):
            logger.info("previa.fallo_no_concluyente", ancho=ancho)
            return None
        if generado is None:
            rar = estado_generacion.get("rar") or set()
            # Con el lector apagado, cualquier ausencia de un número es de configuración: no se
            # cachea en negativo (mismo criterio que antes de compartir el núcleo).
            rar_apagado = bool(rar) and not getattr(settings, "lector_rar_enabled", True)
            for file_id, ruta, _formato in archivos:
                if rar_apagado:
                    continue
                # En «Por revisar», un RAR se rige por su marca (que conserva su caducidad) y no
                # añade una huella negativa genérica que la haría permanente. Un ZIP sí la conserva.
                if solo_archivo and file_id in rar:
                    continue
                _escribir_huella(_camino(carpeta, file_id, ancho), Path(ruta), negativa=True)
            return None
        datos, file_id = generado
        try:
            carpeta.mkdir(parents=True, exist_ok=True)
            comprobar_espacio(carpeta, len(datos), "guardar la miniatura")
            fd, temporal = tempfile.mkstemp(prefix=f".{file_id}.", suffix=".jpg", dir=str(carpeta))
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(datos)
                destino = _camino(carpeta, file_id, ancho)
                os.replace(temporal, destino)
            finally:
                with contextlib.suppress(OSError):
                    Path(temporal).unlink(missing_ok=True)
        except OSError as exc:   # disco lleno/permiso: degradar a «sin previa», no 500
            logger.warning("previa.cache_sin_escribir", motivo=type(exc).__name__)
            return None
        for fid, ruta, _formato in archivos:
            _escribir_huella(_camino(carpeta, fid, ancho), Path(ruta))
        return destino


async def ruta_previa(db: AsyncSession, serie_id: UUID, issue_id: UUID, *,
                      ancho: int = ANCHO_PREVIA, settings=None) -> Path | None:
    """La portada del número (generándola si toca) o `None` si no hay.

    #603: presupuesto y concurrencia acotados (wait_for + semáforo global), consulta de archivos
    corta y conexión liberada antes de esperar el lock, caché invalidada por huella y caché
    negativa para no repetir extracciones sin portada (BL-PORT8 comparte el núcleo).
    """
    settings = settings or get_settings()
    archivos = await _archivos_del_numero(db, serie_id, issue_id)
    if callable(getattr(db, "rollback", None)):
        with contextlib.suppress(Exception):
            await db.rollback()
    return await _ruta_previa_de_archivos(archivos, ancho=ancho, settings=settings)


async def ruta_previa_de_archivo(db: AsyncSession, file_id: UUID, *,
                                 ancho: int = ANCHO_PREVIA, settings=None) -> Path | None:
    """La miniatura cacheada de un archivo suelto, sin exigir número ni serie.

    La usa la tarjeta de «Por revisar» (BL-PORT8). Reutiliza la misma caché por `File.id` que
    `ruta_previa`; devuelve `None` si la fila no existe o está marcada ausente.
    """
    settings = settings or get_settings()
    file = await db.get(File, file_id)
    if file is None or bool(getattr(file, "is_missing", False)):
        return None
    archivo = (
        file.id,
        str(file.file_path),
        (file.metadata_ or {}).get("formato_contenido"),
    )
    if callable(getattr(db, "rollback", None)):
        with contextlib.suppress(Exception):
            await db.rollback()
    return await _ruta_previa_de_archivos([archivo], ancho=ancho, settings=settings,
                                          solo_archivo=True)
