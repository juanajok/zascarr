"""Lector de tebeos CBZ (BL-LEC1, #824).

Solo lee archivos que el contrato #307 decide que son ZIP; un RAR real queda fuera
hasta BL-LEC4. No escribe en el archivo, no usa red y no depende de `Request`: el
router y OPDS-PSE (BL-LEC5) comparten estas funciones.
"""
from __future__ import annotations

import asyncio
import hashlib
import zipfile
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.core.comicinfo_write import MAX_COMICINFO_BYTES
from zascarr.core.formato_contenedor import (
    IMAGE_EXTS,
    MAX_ENTRADAS,
    VERSION_PAGINAS,
    EntradaNoLegible,
    es_basura_de_sistema,
    firma_de,
    leer_acotado,
    motivo_fuera_de_limite,
    natural_key,
    se_lee_como_zip,
)
from zascarr.core.importer_triage import parse_comic_info
from zascarr.models import (
    File,
    Firma,
    Issue,
    IssueFormat,
    ReadingList,
    ReadingListItem,
    ReadingProgress,
    ReadingStatus,
    Series,
    StoryArc,
    StoryArcIssue,
)
from zascarr.services.cache_lectura import CacheError, CacheLectura
from zascarr.services.series import huecos_de_serie, numero_de_grapa, numeros_poseidos
from zascarr.utils.cover import puede_dar_portada


class LectorError(Exception):
    """No se puede abrir el archivo; el mensaje es para el coleccionista."""


class PaginaFueraDeRangoError(LectorError):
    pass


class ArchivoNoLegibleError(LectorError):
    pass


SENTIDOS = {"ltr": "izquierda a derecha", "rtl": "derecha a izquierda"}
#: Una sola caché por proceso: comparte tareas, errores y cuota entre peticiones.
CACHE = CacheLectura.desde_ajustes()


def es_rar_real(f: File) -> bool:
    ext = _extension(f)
    fc = (f.metadata_ or {}).get("formato_contenido") or {}
    if ext not in (".cbr", ".cb7", ".rar"):
        return False
    if fc.get("firma") == "rar":
        return True
    if fc.get("firma") == "zip":
        return False
    # Metadatos antiguos sin formato: se mira la firma (512 B) para no romper los CBR legados.
    try:
        return firma_de(Path(f.file_path)) is Firma.RAR
    except OSError:
        return True


@dataclass(frozen=True)
class ArchivoDeLectura:
    id: str
    nombre: str
    formato: str


@dataclass(frozen=True)
class RecursoPagina:
    datos: bytes
    content_type: str
    etag: str


_CT = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".gif": "image/gif", ".webp": "image/webp", ".avif": "image/avif",
}


def _extension(f: File) -> str:
    if f.file_format is not None:
        return f".{f.file_format.value.lower()}"
    return Path(f.file_name).suffix.lower()


def _es_legible(f: File) -> bool:
    meta = f.metadata_ or {}
    fc = meta.get("formato_contenido")
    ext = _extension(f)
    # La conversión CBR→CBZ cambia `file_format` y la ruta, pero el `formato_contenido`
    # guardado puede seguir diciendo «rar»: el archivo ya es un ZIP y el botón debe salir.
    # La lectura vuelve a comprobar la firma antes de servir una página.
    if ext in (".cbz", ".zip") and (meta.get("conversion") or {}).get("estado") == "convertida":
        return True
    resultado = puede_dar_portada(ext, fc)
    if resultado is None:
        return ext in (".cbz", ".zip", ".cbr", ".cb7")
    if resultado:
        return True
    # BL-LEC4: un CBR/CB7 que es RAR se prepara con `unar` (si el lector está encendido).
    return es_rar_real(f) and get_settings().lector_rar_enabled


async def archivos_legibles(db: AsyncSession, issue_id: UUID) -> list[ArchivoDeLectura]:
    filas = list((await db.execute(
        select(File).where(File.issue_id == issue_id, File.is_missing.is_(False))
        .order_by(File.file_name)
    )).scalars().all())
    return [ArchivoDeLectura(str(f.id), f.file_name,
                             (f.file_format.value.upper() if f.file_format else "?"))
            for f in filas if _es_legible(f)]


def _por_defecto(candidatos: list, file_id_progreso: object,
                 file_id_preferido: object = None):
    """Regla única del archivo por defecto de un número (LEC1 y OPDS-PSE la comparten).

    Orden: preferido explícito → archivo del progreso → primero por nombre.
    `candidatos` ya viene ordenado y solo con archivos legibles; el preferido
    solo gana si sigue siendo legible.
    """
    if not candidatos:
        return None
    for buscado in (file_id_preferido, file_id_progreso):
        if buscado:
            for c in candidatos:
                if str(c.id) == str(buscado):
                    return c
    return candidatos[0]


def preferido_guardado(issue: Issue | None) -> str | None:
    """`Issue.metadata_["lector_archivo"]`, si es un id con forma de UUID."""
    metadata = getattr(issue, "metadata_", None) if issue is not None else None
    valor = (metadata or {}).get("lector_archivo")
    if not isinstance(valor, str):
        return None
    try:
        UUID(valor)
    except ValueError:
        return None
    return valor


async def archivo_por_defecto(db: AsyncSession, issue_id: UUID) -> ArchivoDeLectura | None:
    legibles = await archivos_legibles(db, issue_id)
    if not legibles:
        return None
    issue = await db.get(Issue, issue_id)
    progreso = (await db.execute(
        select(ReadingProgress).where(ReadingProgress.issue_id == issue_id)
    )).scalar_one_or_none()
    return _por_defecto(legibles, progreso.file_id if progreso is not None else None,
                        preferido_guardado(issue))


@dataclass(frozen=True)
class _Lote:
    """Archivos no desaparecidos, números y progresos de un conjunto de números."""
    con_archivo: set[UUID]
    legibles: dict[UUID, list[ArchivoDeLectura]]
    numeros: dict[UUID, Issue]
    progresos: dict[UUID, ReadingProgress]

    def por_defecto(self, issue_id: UUID) -> ArchivoDeLectura | None:
        progreso = self.progresos.get(issue_id)
        return _por_defecto(self.legibles.get(issue_id, []),
                            progreso.file_id if progreso is not None else None,
                            preferido_guardado(self.numeros.get(issue_id)))


def _como_archivo(f: File) -> ArchivoDeLectura:
    return ArchivoDeLectura(str(f.id), f.file_name,
                            f.file_format.value.upper() if f.file_format else "?")


async def _solo_legibles(archivos: list[File]) -> list[File]:
    """Filtra fuera del bucle: un CBR antiguo sin formato registrado mira su firma en disco."""
    return await asyncio.to_thread(lambda: [f for f in archivos if _es_legible(f)])


async def _cargar_lote(db: AsyncSession, ids: list[UUID]) -> _Lote:
    """Tres consultas, sea cual sea el número de ids."""
    archivos = list((await db.execute(
        select(File).where(File.issue_id.in_(ids), File.is_missing.is_(False))
        .order_by(File.file_name)
    )).scalars().all())
    issues = (await db.execute(select(Issue).where(Issue.id.in_(ids)))).scalars().all()
    progresos = (await db.execute(
        select(ReadingProgress).where(ReadingProgress.issue_id.in_(ids))
    )).scalars().all()
    legibles: dict[UUID, list[ArchivoDeLectura]] = {}
    for f in await _solo_legibles(archivos):
        legibles.setdefault(UUID(str(f.issue_id)), []).append(_como_archivo(f))
    return _Lote(
        con_archivo={UUID(str(f.issue_id)) for f in archivos}, legibles=legibles,
        numeros={UUID(str(i.id)): i for i in issues},
        progresos={UUID(str(p.issue_id)): p for p in progresos})


async def archivos_por_defecto(db: AsyncSession,
                               issue_ids: list) -> dict[UUID, ArchivoDeLectura]:
    """`archivo_por_defecto` de varios números en tres consultas (BL-LEC9).

    Misma regla (`_por_defecto`) que número a número; los números sin archivo
    legible no salen en el resultado. Sin números, no consulta nada.
    """
    ids = list(dict.fromkeys(UUID(str(i)) for i in issue_ids))
    if not ids:
        return {}
    lote = await _cargar_lote(db, ids)
    return {i: elegido for i in lote.legibles
            if (elegido := lote.por_defecto(i)) is not None}


# ── Qué archivo corresponde a cada número, también dentro de un tomo (BL-SAGA1) ──────────
@dataclass(frozen=True)
class LecturaDeNumero:
    """Cómo se lee un número. Sin argumentos: ni archivo propio ni tomo.

    `tomo_id` es el archivo de un tomo **válido** que recopila el número, se use o no.
    El progreso es el del número o, si se lee en el tomo (`por_tomo`), el del tomo.
    """
    disponible: bool = False
    propio: bool = False
    tomo_id: str | None = None
    archivo: ArchivoDeLectura | None = None
    por_tomo: bool = False
    estado: ReadingStatus = ReadingStatus.UNREAD
    pagina: int = 0
    ultima_lectura: datetime | None = None
    #: «Leído» el número o un tomo válido que lo recopila. Derivado: nunca se escribe.
    leido: bool = False
    total_paginas: int | None = None
    origen_total: str | None = None


def _uuid_o_none(valor: object) -> UUID | None:
    try:
        return UUID(valor) if isinstance(valor, str) else None
    except ValueError:
        return None


async def lecturas_por_numero(db: AsyncSession,
                              issue_ids: list) -> dict[UUID, LecturaDeNumero]:
    """Regla única de disponibilidad y lectura de un número en una saga; cuatro consultas.

    Primero el archivo propio legible (`_por_defecto`); si no, el tomo que lo recopila. La marca
    `cubierto_por_tomo` puede haber quedado obsoleta: solo vale si su archivo existe, no está
    desaparecido y sigue vinculado a un número de la misma serie. No la corrige.
    """
    ids = list(dict.fromkeys(UUID(str(i)) for i in issue_ids))
    if not ids:
        return {}
    lote = await _cargar_lote(db, ids)
    marcas = {i: marca for i, issue in lote.numeros.items()
              if (marca := _uuid_o_none((issue.metadata_ or {}).get("cubierto_por_tomo")))}
    tomos: dict[UUID, tuple[File, Issue, ReadingProgress | None]] = {}
    legibles: set[UUID] = set()
    if marcas:
        filas = (await db.execute(
            select(File, Issue, ReadingProgress)
            .join(Issue, Issue.id == File.issue_id)
            .outerjoin(ReadingProgress, ReadingProgress.issue_id == Issue.id)
            .where(File.id.in_(set(marcas.values())), File.is_missing.is_(False))
        )).all()
        tomos = {f.id: (f, issue, progreso) for f, issue, progreso in filas}
        legibles = {f.id for f in await _solo_legibles([f for f, _, _ in filas])}
    resultado = {}
    for issue_id in ids:
        issue = lote.numeros.get(issue_id)
        if issue is None:
            continue
        tomo = tomos.get(marcas.get(issue_id))
        if tomo is not None and tomo[1].series_id != issue.series_id:
            tomo = None
        propio = issue_id in lote.con_archivo
        archivo = lote.por_defecto(issue_id)
        progreso, fuente = lote.progresos.get(issue_id), issue
        leido = any(p is not None and p.status is ReadingStatus.COMPLETED
                    for p in (progreso, tomo[2] if tomo else None))
        por_tomo = False
        if archivo is None and tomo is not None:
            por_tomo = tomo[0].id in legibles or not propio
            if tomo[0].id in legibles:
                archivo = _como_archivo(tomo[0])
                fuente, progreso = tomo[1], tomo[2]
        resultado[issue_id] = LecturaDeNumero(
            disponible=propio or tomo is not None, propio=propio,
            tomo_id=str(tomo[0].id) if tomo else None, archivo=archivo, por_tomo=por_tomo,
            estado=progreso.status if progreso is not None else ReadingStatus.UNREAD,
            pagina=(progreso.current_page or 0) if progreso is not None else 0,
            ultima_lectura=progreso.last_read_at if progreso is not None else None,
            leido=leido, total_paginas=fuente.page_count,
            origen_total=(fuente.metadata_ or {}).get("page_count_origen"))
    return resultado


def nombre_de_numero(serie, issue) -> str:
    """«Serie #N»; sin número, su título; sin título, «Sin número»."""
    if issue.issue_number:
        return f"{serie.title} #{issue.issue_number}"
    return issue.title or "Sin número"


async def _abrir(db: AsyncSession, file_id: UUID) -> File:
    f = await db.get(File, file_id)
    if f is None or f.issue_id is None:
        raise ArchivoNoLegibleError("Ese archivo no está vinculado a un número.")
    if f.is_missing:
        raise ArchivoNoLegibleError("Ese archivo no está disponible en el disco.")
    ruta = Path(f.file_path)
    if ruta.is_symlink():
        raise ArchivoNoLegibleError("Ese archivo no se puede abrir con seguridad.")
    if not _es_legible(f):
        raise ArchivoNoLegibleError(
            "Este archivo no se puede leer todavía: no es un ZIP de tebeo. "
            "La lectura de CBR llegará en una próxima entrega.")
    return f


def _listado(path: Path) -> list[zipfile.ZipInfo]:
    if path.is_symlink() or not path.is_file():
        raise ArchivoNoLegibleError("El archivo no está en el disco.")
    ext = path.suffix.lower()
    try:
        firma = firma_de(path)
    except OSError as exc:
        raise ArchivoNoLegibleError("No se pudo leer el archivo.") from exc
    if not se_lee_como_zip(ext, firma):
        raise ArchivoNoLegibleError("Este archivo no es un tebeo ZIP legible.")
    if motivo_fuera_de_limite(path) is not None:
        raise ArchivoNoLegibleError(
            "El archivo tiene demasiadas entradas o un índice demasiado grande.")
    try:
        with zipfile.ZipFile(path) as zf:
            infos = [i for i in zf.infolist()
                     if not i.is_dir() and Path(i.filename).suffix.lower() in IMAGE_EXTS
                     and not es_basura_de_sistema(i.filename)]
    except (OSError, zipfile.BadZipFile, ValueError, NotImplementedError) as exc:
        raise ArchivoNoLegibleError("El archivo está dañado o incompleto.") from exc
    if len(infos) > MAX_ENTRADAS:
        raise ArchivoNoLegibleError(
            "El archivo tiene demasiadas páginas para abrirlo con seguridad.")
    infos.sort(key=lambda i: natural_key(i.filename))
    if not infos:
        raise ArchivoNoLegibleError("El archivo no tiene páginas de imagen.")
    return infos


def _leer_pagina(path: Path, n: int) -> RecursoPagina:
    infos = _listado(path)
    if n < 1 or n > len(infos):
        raise PaginaFueraDeRangoError("Esa página no existe.")
    info = infos[n - 1]
    try:
        with zipfile.ZipFile(path) as zf:
            datos = leer_acotado(zf, info)
    except (EntradaNoLegible, OSError, zipfile.BadZipFile) as exc:
        raise ArchivoNoLegibleError("No se pudo leer esa página del archivo.") from exc
    extension = Path(info.filename).suffix.lower()
    return RecursoPagina(datos, _CT.get(extension, "application/octet-stream"), "")


def _etag(f: File, n: int, path: Path) -> str:
    if f.sha256_hash:
        base = f.sha256_hash
    elif f.file_mtime_ns:
        base = str(f.file_mtime_ns)
    else:
        try:
            base = str(path.stat().st_mtime_ns)
        except OSError:
            base = hashlib.sha256(str(path).encode()).hexdigest()
    return f'"{base}-{VERSION_PAGINAS}-{n}"'


async def pagina(db: AsyncSession, file_id: UUID, n: int) -> RecursoPagina:
    f = await _abrir(db, file_id)
    path = Path(f.file_path)
    if not path.is_file():
        raise ArchivoNoLegibleError("El archivo no está en el disco.")
    if es_rar_real(f):
        if not (await asyncio.to_thread(CACHE._paginas, f)):
            raise ArchivoNoLegibleError("El tebeo todavía se está preparando.")
        try:
            datos, content_type = await asyncio.to_thread(CACHE.leer_pagina, f, n)
        except CacheError as exc:
            raise ArchivoNoLegibleError(str(exc)) from exc
        return RecursoPagina(datos, content_type, _etag(f, n, path))
    recurso = await asyncio.to_thread(_leer_pagina, path, n)
    return RecursoPagina(recurso.datos, recurso.content_type, _etag(f, n, path))


async def total_paginas(db: AsyncSession, file_id: UUID) -> int:
    f = await _abrir(db, file_id)
    if es_rar_real(f):
        return len(await asyncio.to_thread(CACHE._paginas, f))
    return len(await asyncio.to_thread(_listado, Path(f.file_path)))


async def _rellenar_page_count(db: AsyncSession, f: File, total: int) -> None:
    """#1079: rellena `Issue.page_count` si falta y hay un único archivo.

    Nunca pisa una cifra de una fuente o de ComicInfo; la que puso el propio lector sí se corrige
    (BL-LEC10). No decide nada cuando el número tiene varias ediciones con totales distintos.
    """
    issue = await db.get(Issue, f.issue_id)
    if issue is None or issue.page_count == total:
        return
    if issue.page_count is not None and (
            (issue.metadata_ or {}).get("page_count_origen") != "lector"):
        return
    cuantos = (await db.execute(
        select(func.count()).select_from(File).where(
            File.issue_id == f.issue_id, File.is_missing.is_(False))
    )).scalar_one()
    if cuantos != 1:
        return
    issue.page_count = total
    meta = dict(issue.metadata_ or {})
    meta["page_count_origen"] = "lector"
    issue.metadata_ = meta


async def guardar_progreso(db: AsyncSession, file_id: UUID, n: int) -> None:
    f = await _abrir(db, file_id)
    if es_rar_real(f):
        paginas = await asyncio.to_thread(CACHE._paginas, f)
        total = len(paginas)
    else:
        total = len(await asyncio.to_thread(_listado, Path(f.file_path)))
    if total == 0:
        raise ArchivoNoLegibleError("El tebeo todavía se está preparando.")
    n = max(1, min(int(n), total))
    await _rellenar_page_count(db, f, total)
    progreso = (await db.execute(
        select(ReadingProgress).where(ReadingProgress.issue_id == f.issue_id)
    )).scalar_one_or_none()
    if progreso is None:
        progreso = ReadingProgress(issue_id=f.issue_id, status=ReadingStatus.READING)
        db.add(progreso)
    progreso.file_id = f.id
    progreso.current_page = n
    if progreso.status is ReadingStatus.UNREAD:
        progreso.status = ReadingStatus.READING
    progreso.last_read_at = datetime.now(UTC)
    if progreso.started_at is None:
        progreso.started_at = progreso.last_read_at
    await db.flush()
    await db.commit()


def _manga_del_archivo(path: Path) -> str | None:
    """`<Manga>` del ComicInfo.xml, si el archivo lo trae. Solo lee esa entrada."""
    try:
        with zipfile.ZipFile(path) as zf:
            for info in zf.infolist():
                if Path(info.filename).name.lower() == "comicinfo.xml":
                    if info.file_size > MAX_COMICINFO_BYTES:
                        return None
                    datos = leer_acotado(zf, info, tope=MAX_COMICINFO_BYTES)
                    return parse_comic_info(datos).manga
    except (OSError, zipfile.BadZipFile, EntradaNoLegible, ValueError, SyntaxError):
        return None
    return None


async def sentido_de_lectura(db: AsyncSession, file_id: UUID) -> tuple[str, str]:
    """Devuelve `(sentido, origen)`; prioridad serie > ComicInfo > tradición."""
    f = await _abrir(db, file_id)
    issue = await db.get(Issue, f.issue_id)
    serie = await db.get(Series, issue.series_id) if issue is not None else None
    if serie is not None:
        elegido = (serie.metadata_ or {}).get("lector_sentido")
        if elegido in SENTIDOS:
            return elegido, "serie"
    manga = await asyncio.to_thread(_manga_del_archivo, Path(f.file_path))
    if manga == "YesAndRightToLeft":
        return "rtl", "comicinfo"
    tradicion = getattr(getattr(serie, "tradition", None), "value", None)
    if tradicion == "manga":
        return "rtl", "tradicion"
    return "ltr", "tradicion"


async def guardar_sentido(db: AsyncSession, file_id: UUID, sentido: str) -> None:
    if sentido not in SENTIDOS:
        raise LectorError("Ese sentido de lectura no existe.")
    f = await _abrir(db, file_id)
    issue = await db.get(Issue, f.issue_id)
    serie = await db.get(Series, issue.series_id) if issue is not None else None
    if serie is None:
        raise ArchivoNoLegibleError("Ese archivo no está vinculado a una serie.")
    serie.metadata_ = {**(serie.metadata_ or {}), "lector_sentido": sentido}
    await db.flush()
    await db.commit()


async def numero_de(db: AsyncSession, file_id: UUID) -> Issue | None:
    f = await db.get(File, file_id)
    if f is None or f.issue_id is None:
        return None
    return await db.get(Issue, f.issue_id)


LEER = "leer"
FALTA = "falta"
SIN_SIGUIENTE = "sin_siguiente"
FIN_DE_LISTA = "fin_de_lista"
FIN_DE_SAGA = "fin_de_saga"
#: BL-SAGA1: cuántos números saltados se nombran antes de «y N más».
MAX_NOMBRES_SALTADOS = 3


@dataclass(frozen=True)
class Siguiente:
    estado: str
    serie: Series | None = None
    numero: int | None = None
    issue: Issue | None = None
    archivo: ArchivoDeLectura | None = None
    #: BL-LEC9: lista de lectura desde la que se abrió el lector (contexto ya validado).
    lista: ReadingList | None = None
    #: BL-LEC9: números de la lista sin archivo legible saltados hasta el siguiente.
    saltados: int = 0
    #: BL-SAGA1: saga desde la que se lee (contexto ya validado) y número por el que se va.
    saga: StoryArc | None = None
    en: str | None = None
    #: BL-SAGA1: el siguiente se lee en un tomo; su nombre visible; y los que se saltan.
    en_tomo: bool = False
    nombre: str = ""
    no_legibles: tuple[str, ...] = ()

    @property
    def texto_no_legibles(self) -> str:
        """«A #1», «A #1 y B #2» o «A #1, B #2, C #3 y N más»."""
        nombres = list(self.no_legibles[:MAX_NOMBRES_SALTADOS])
        resto = len(self.no_legibles) - len(nombres)
        if resto:
            nombres.append(f"{resto} más")
        if len(nombres) < 2:
            return "".join(nombres)
        return f"{', '.join(nombres[:-1])} y {nombres[-1]}"


def _max_grapa(issues: list[Issue]) -> int | None:
    valores = [numero_de_grapa(getattr(i, "issue_number", None), getattr(i, "format", None))
               for i in issues]
    enteros = [v for v in valores if v is not None]
    return max(enteros) if enteros else None


async def siguiente_numero(db: AsyncSession, file_id: UUID) -> Siguiente:
    """Siguiente grapa de la serie de `file_id`, sin usar `sort_order`.

    Prioriza la grapa del número (o la mayor cubierta por un pack), comprueba
    posesión real y solo dice «te falta» cuando el total y los huecos son
    fiables. Requiere que el archivo exista y esté vinculado.
    """
    f = await db.get(File, file_id)
    if f is None or f.issue_id is None:
        return Siguiente(SIN_SIGUIENTE)
    actual = await db.get(Issue, f.issue_id)
    if actual is None:
        return Siguiente(SIN_SIGUIENTE)
    serie = await db.get(Series, actual.series_id)
    if serie is None:
        return Siguiente(SIN_SIGUIENTE)
    ids = list(f.covered_issue_ids or [])
    cubiertos = [actual]
    if ids:
        cubiertos = list((await db.execute(
            select(Issue).where(Issue.id.in_(ids))
        )).scalars().all()) or [actual]
    g = _max_grapa(cubiertos)
    if g is None:
        return Siguiente(SIN_SIGUIENTE, serie=serie)
    k = g + 1
    poseidos = await numeros_poseidos(db, serie.id)
    if k in poseidos:
        # `numeros_poseidos` normaliza «006» a 6: no se compara el texto crudo.
        candidatos = (await db.execute(
            select(Issue).where(
                Issue.series_id == serie.id,
                Issue.format == IssueFormat.SINGLE_ISSUE,
            ).order_by(Issue.id)
        )).scalars().all()
        issue = next((i for i in candidatos
                      if numero_de_grapa(i.issue_number, i.format) == k), None)
        archivo = await archivo_por_defecto(db, issue.id) if issue is not None else None
        if issue is not None and archivo is not None:
            return Siguiente(LEER, serie, k, issue, archivo)
        return Siguiente(SIN_SIGUIENTE, serie=serie)
    huecos = await huecos_de_serie(db, serie, poseidos=poseidos)
    if huecos.computable and k in huecos.faltantes:
        return Siguiente(FALTA, serie, k)
    return Siguiente(SIN_SIGUIENTE, serie=serie)


LISTA_ID_MAX = 36


def lista_id_de(texto: str | None) -> UUID | None:
    """Id de lista, saga o número recibido en la URL o el formulario; `None` si no vale.

    Nunca lanza: un valor raro no puede dar 422 ni romper el lector.
    """
    if not texto or len(texto) > LISTA_ID_MAX:
        return None
    try:
        return UUID(texto)
    except (ValueError, TypeError, AttributeError):
        return None


async def siguiente_de_la_lista(db: AsyncSession, file_id: UUID,
                                lista_id: UUID) -> Siguiente | None:
    """Siguiente número de la lista de lectura `lista_id` tras el de `file_id` (BL-LEC9).

    `None` = contexto no válido (la lista no existe o no contiene el número ni
    ninguno de los que cubre el pack): quien llama sigue la serie como siempre.
    La posición actual es la mayor de las filas del número o de los que cubre
    (D-6); los números sin archivo legible se saltan y se cuentan (D-2). Sin
    candidatos legibles, `FIN_DE_LISTA`: nunca `FALTA` ni el siguiente de la
    serie (D-4). No escribe nada.
    """
    f = await db.get(File, file_id)
    if f is None or f.issue_id is None:
        return None
    lista = await db.get(ReadingList, lista_id)
    if lista is None:
        return None
    filas = (await db.execute(
        select(ReadingListItem, Issue, Series)
        .join(Issue, Issue.id == ReadingListItem.issue_id)
        .join(Series, Series.id == Issue.series_id)
        .where(ReadingListItem.reading_list_id == lista_id)
        .order_by(ReadingListItem.position)
    )).all()
    propios = {str(f.issue_id), *(str(i) for i in (f.covered_issue_ids or []))}
    posiciones = [fila.position for fila, _, _ in filas if str(fila.issue_id) in propios]
    if not posiciones:
        return None
    actual = max(posiciones)
    candidatos = [(issue, serie) for fila, issue, serie in filas if fila.position > actual]
    archivos = await archivos_por_defecto(db, [issue.id for issue, _ in candidatos])
    saltados = 0
    for issue, serie in candidatos:
        archivo = archivos.get(UUID(str(issue.id)))
        if archivo is not None:
            return Siguiente(LEER, serie, None, issue, archivo, lista=lista, saltados=saltados)
        saltados += 1
    return Siguiente(FIN_DE_LISTA, lista=lista, saltados=saltados)


def orden_de_saga() -> tuple:
    """Orden único de una saga: la posición admite empates y el id los hace estables."""
    return (StoryArcIssue.reading_order, Series.title, Issue.issue_number, Issue.id)


async def siguiente_de_la_saga(db: AsyncSession, file_id: UUID, saga_id: UUID,
                               en_id: UUID) -> Siguiente | None:
    """Siguiente número de la saga tras `en_id`, leído en el archivo `file_id` (BL-SAGA1).

    `None` = contexto no válido: la saga no existe, no contiene `en_id`, o el archivo no es
    suyo ni de un tomo válido que lo recopile. `en_id` hace falta porque un tomo puede cubrir
    varios puntos de la saga. Se avanza por la secuencia, no por la posición (admite empates);
    los números del mismo archivo se omiten y los que no se pueden leer se nombran. No escribe.
    """
    f = await db.get(File, file_id)
    if f is None or f.issue_id is None:
        return None
    saga = await db.get(StoryArc, saga_id)
    if saga is None:
        return None
    filas = [(issue, serie) for _, issue, serie in (await db.execute(
        select(StoryArcIssue, Issue, Series)
        .join(Issue, Issue.id == StoryArcIssue.issue_id)
        .join(Series, Series.id == Issue.series_id)
        .where(StoryArcIssue.story_arc_id == saga_id)
        .order_by(*orden_de_saga())
    )).all()]
    indice = next((n for n, (issue, _) in enumerate(filas) if str(issue.id) == str(en_id)), None)
    if indice is None:
        return None
    lecturas = await lecturas_por_numero(db, [issue.id for issue, _ in filas[indice:]])
    actual = lecturas.get(en_id)
    if str(f.issue_id) != str(en_id) and (actual is None or actual.tomo_id != str(f.id)):
        return None
    saltados: list[str] = []
    for issue, serie in filas[indice + 1:]:
        lectura = lecturas.get(UUID(str(issue.id)), LecturaDeNumero())
        nombre = nombre_de_numero(serie, issue)
        if lectura.archivo is None:
            saltados.append(nombre)
        elif lectura.archivo.id != str(f.id):
            return Siguiente(LEER, serie, None, issue, lectura.archivo, saga=saga, en=str(en_id),
                             en_tomo=lectura.por_tomo, nombre=nombre,
                             no_legibles=tuple(saltados))
    return Siguiente(FIN_DE_SAGA, saga=saga, en=str(en_id), no_legibles=tuple(saltados))


# ── Destino de lectura de una serie (UXA-09, #1126) ──────────────────────────────────────
CONTINUAR = "continuar"
RELEER = "releer"
ELEGIR = "elegir"


@dataclass(frozen=True)
class CandidatoDeLectura:
    """Un número con al menos un archivo legible, con lo que hace falta para elegirlo."""
    issue_id: str
    numero: str | None
    orden: float | None
    archivos: list
    preferido: str | None
    estado: ReadingStatus
    pagina: int
    file_id_progreso: str | None
    ultima_lectura: datetime | None
    #: BL-UX9: para saber si está en la última página de verdad.
    total_paginas: int | None = None
    origen_total: str | None = None


@dataclass(frozen=True)
class DestinoDeSerie:
    """Qué ofrece la ficha de serie como lectura principal.

    `archivo_id` es `None` cuando el número tiene varias ediciones legibles sin preferida ni
    progreso: la ficha no elige por la persona y la lleva a la ficha del número (`ELEGIR`).
    """
    tipo: str
    issue_id: str
    numero: str | None
    archivo_id: str | None
    pagina: int = 0


def _clave_de_orden(c: CandidatoDeLectura) -> tuple:
    return (c.orden is None, c.orden if c.orden is not None else 0.0, c.numero or "")


def terminado_para_seguir(estado: ReadingStatus | None, pagina: int | None,
                          total: int | None, origen_total: str | None) -> bool:
    """BL-UX9 (R1): ¿se ofrece ya el siguiente en vez de este número? Función pura.

    «Leído», o «En lectura» en la última página de un total contado por el lector. Un total de una
    fuente o de ComicInfo puede no coincidir con el archivo y escondería un tebeo a medias.
    No marca nada: el estado guardado no cambia (D-LEC-2).
    """
    if estado is ReadingStatus.COMPLETED:
        return True
    return bool(estado is ReadingStatus.READING and origen_total == "lector"
                and total and pagina and pagina >= total)


def elegir_destino_de_serie(candidatos: list[CandidatoDeLectura]) -> DestinoDeSerie | None:
    """Regla única del botón de lectura de la serie. Función pura.

    1. «Continuar»: hay un número «leyendo» con página guardada → el de lectura más reciente.
    2. «Leer»: el primer número sin terminar, en el orden de la serie.
    3. «Releer»: todo está terminado → el primero.
    El archivo sale de la misma regla que la ficha del número (`_por_defecto`: preferido →
    archivo del progreso → primero por nombre), salvo que haya varias ediciones y ninguna señal
    que desempate: entonces `ELEGIR`.
    """
    if not candidatos:
        return None
    ordenados = sorted(candidatos, key=_clave_de_orden)
    terminados = {c.issue_id for c in ordenados if terminado_para_seguir(
        c.estado, c.pagina, c.total_paginas, c.origen_total)}
    retomables = [c for c in ordenados if c.estado == ReadingStatus.READING and c.pagina > 0
                  and c.issue_id not in terminados]
    if retomables:
        elegido = max(retomables, key=lambda c: c.ultima_lectura
                      or datetime.min.replace(tzinfo=UTC))
        tipo = CONTINUAR
    else:
        sin_terminar = [c for c in ordenados
                        if c.issue_id not in terminados and c.estado != ReadingStatus.DROPPED]
        elegido, tipo = (sin_terminar[0], LEER) if sin_terminar else (ordenados[0], RELEER)
    # BL-UX4: la misma regla de archivo que «Continuar leyendo» del Inicio y del Escaparate.
    destino = destino_de_numero(elegido.archivos, elegido.file_id_progreso, elegido.preferido)
    if destino.tipo != LEER:
        return DestinoDeSerie(ELEGIR, elegido.issue_id, elegido.numero, None)
    return DestinoDeSerie(tipo, elegido.issue_id, elegido.numero, destino.archivo_id,
                          elegido.pagina if tipo == CONTINUAR else 0)


async def candidatos_de_series(
        db: AsyncSession, series_ids: list) -> dict[UUID, list[CandidatoDeLectura]]:
    """Números legibles de cada serie, con su progreso. Dos consultas, sea cual sea el número de
    series; una serie sin nada legible no sale."""
    filas = (await db.execute(
        select(Issue, File).join(File, File.issue_id == Issue.id)
        .where(Issue.series_id.in_(series_ids), File.is_missing.is_(False))
        .order_by(File.file_name)
    )).all()
    legibles = {f.id for f in await _solo_legibles([f for _, f in filas])}
    por_numero: dict = {}
    for issue, f in filas:
        if f.id in legibles:
            por_numero.setdefault(issue.id, (issue, []))[1].append(_como_archivo(f))
    if not por_numero:
        return {}
    progresos = {p.issue_id: p for p in (await db.execute(
        select(ReadingProgress).where(ReadingProgress.issue_id.in_(list(por_numero)))
    )).scalars().all()}
    candidatos: dict[UUID, list[CandidatoDeLectura]] = {}
    for issue_id, (issue, archivos) in por_numero.items():
        p = progresos.get(issue_id)
        candidatos.setdefault(issue.series_id, []).append(CandidatoDeLectura(
            issue_id=str(issue_id), numero=issue.issue_number, orden=issue.sort_order,
            archivos=archivos, preferido=preferido_guardado(issue),
            estado=p.status if p is not None else ReadingStatus.UNREAD,
            pagina=p.current_page if p is not None and p.current_page else 0,
            file_id_progreso=str(p.file_id) if p is not None and p.file_id else None,
            ultima_lectura=p.last_read_at if p is not None else None,
            total_paginas=issue.page_count,
            origen_total=(issue.metadata_ or {}).get("page_count_origen")))
    return candidatos


async def destino_de_lectura_de_serie(db: AsyncSession, series_id: UUID) -> DestinoDeSerie | None:
    """Destino de lectura de la serie o `None` si ningún número tiene un archivo legible."""
    por_serie = await candidatos_de_series(db, [series_id])
    return elegir_destino_de_serie([c for cs in por_serie.values() for c in cs])


# ── Destino de «Continuar leyendo» (BL-UX4) ──────────────────────────────────────────────
#: El número no tiene ningún archivo que el lector abra: se va a su ficha.
SIN_ARCHIVO = "sin_archivo"

logger = structlog.get_logger()


@dataclass(frozen=True)
class DestinoDeNumero:
    """Adónde lleva «Continuar leyendo» para un número.

    `LEER` con `archivo_id` abre el lector (que reanuda solo en la página guardada); `ELEGIR` y
    `SIN_ARCHIVO` llevan a la ficha del número.
    """
    tipo: str
    archivo_id: str | None = None


def destino_de_numero(archivos: list, file_id_progreso: object,
                      preferido: object) -> DestinoDeNumero:
    """Regla del archivo de un número, la misma que la ficha de serie. Función pura.

    `archivos` ya viene ordenado por nombre y solo con los legibles. Con varios y sin preferido
    ni archivo del progreso entre ellos, ZascArr no elige la edición por la persona.
    """
    if not archivos:
        return DestinoDeNumero(SIN_ARCHIVO)
    signals = {str(x) for x in (preferido, file_id_progreso) if x}
    if len(archivos) > 1 and not any(str(a.id) in signals for a in archivos):
        return DestinoDeNumero(ELEGIR)
    return DestinoDeNumero(LEER, str(_por_defecto(archivos, file_id_progreso, preferido).id))


async def destinos_de_numeros(db: AsyncSession, issue_ids: list) -> dict[str, DestinoDeNumero]:
    """`destino_de_numero` de varios números en dos consultas; sin números, ninguna."""
    if not issue_ids:
        return {}
    filas = (await db.execute(
        select(Issue, File).join(File, File.issue_id == Issue.id)
        .where(Issue.id.in_(list(issue_ids)), File.is_missing.is_(False))
        .order_by(File.file_name)
    )).all()
    numeros: dict[str, Issue] = {}
    legibles: dict[str, list[ArchivoDeLectura]] = {}
    for issue, f in filas:
        numeros[str(issue.id)] = issue
        if _es_legible(f):
            legibles.setdefault(str(issue.id), []).append(ArchivoDeLectura(
                str(f.id), f.file_name, f.file_format.value.upper() if f.file_format else "?"))
    progresos = {str(p.issue_id): p for p in (await db.execute(
        select(ReadingProgress).where(ReadingProgress.issue_id.in_(list(issue_ids)))
    )).scalars().all()}
    destinos = {}
    for issue_id in (str(i) for i in issue_ids):
        p = progresos.get(issue_id)
        destinos[issue_id] = destino_de_numero(
            legibles.get(issue_id, []),
            p.file_id if p is not None else None,
            preferido_guardado(numeros.get(issue_id)))
    return destinos


async def anotar_destinos(db: AsyncSession, items: list) -> list:
    """Añade `destino` a cada elemento de «Continuar leyendo» (Inicio o Escaparate).

    Si el cálculo falla, devuelve los elementos sin destino: la pantalla pinta el enlace de antes
    y nunca se queda en blanco. El aviso no lleva rutas ni títulos.
    """
    if not items:
        return items
    try:
        destinos = await destinos_de_numeros(db, [UUID(str(i.issue_id)) for i in items])
    except Exception as exc:  # noqa: BLE001 — un fallo aquí no puede romper el Inicio
        logger.warning("lector.destino_continuar_fallo", error=type(exc).__name__)
        return items
    return [replace(i, destino=destinos.get(str(i.issue_id), DestinoDeNumero(SIN_ARCHIVO)))
            for i in items]


# ── OPDS-PSE (BL-LEC5, #828) ─────────────────────────────────────────────────────────────
#: Solo se anuncian páginas que un cliente OPDS lee tal cual: no se recodifica nada.
_PSE_CT = {"image/jpeg", "image/png", "image/gif"}
_PSE_EXTS = {ext for ext, ct in _CT.items() if ct in _PSE_CT}


@dataclass(frozen=True)
class Streaming:
    file_id: str
    count: int
    content_type: str
    ultima_leida: int | None


def pagina_pse_a_lector(numero_pse: int) -> int:
    """Página de OPDS-PSE (0 a N-1, especificación 1.0) → página del lector (1 a N)."""
    return numero_pse + 1


def ultima_leida_pse(current_page: int | None) -> int | None:
    """`pse:lastRead` a partir de `ReadingProgress.current_page`.

    Se envía la página en la que estás, 1-basada, tal cual (como hace Komga con su
    `readProgress.page`); `0` o ausente = sin empezar, y el atributo se omite. La
    especificación 1.0 no define `lastRead`: la base está sin probar con una app real.
    """
    if current_page is None or current_page < 1:
        return None
    return current_page


#: Medidas de ZIP ya hechas, por (ruta, mtime_ns, tamaño): un cambio del archivo la invalida.
#: Acotada para no crecer sin límite en una Pi de 512 MiB.
_MEDIDAS: dict[tuple[str, int, int], tuple[int, str] | None] = {}
_MEDIDAS_MAX = 4096
#: Medidas nuevas por petición del feed: abrir un ZIP en un disco USB frío cuesta, y una
#: serie de cientos de números no debe bloquear el feed. El resto se completa en las
#: siguientes peticiones (lo ya medido no cuenta).
MAX_MEDIDAS_NUEVAS = 150
_FALTA = object()


#: Marca de «no se pudo leer ahora»: un error de disco (USB ocupado) es pasajero y no se memoriza.
_TRANSITORIO = object()


def _medir_streaming(f: File) -> tuple[int, str] | None | object:
    """`(páginas, tipo)` si el archivo se puede servir YA y sin recodificar; si no, `None`.

    Devuelve `_TRANSITORIO` si falló por un error de disco, que puede no repetirse.
    """
    try:
        if es_rar_real(f):
            nombres = [p.name for p in CACHE._paginas(f)]
        else:
            nombres = [i.filename for i in _listado(Path(f.file_path))]
    except OSError:
        return _TRANSITORIO
    except LectorError as exc:
        return _TRANSITORIO if isinstance(exc.__cause__, OSError) else None
    if not nombres:
        return None
    exts = {Path(n).suffix.lower() for n in nombres}
    if not exts <= _PSE_EXTS:
        return None
    return len(nombres), _CT[Path(nombres[0]).suffix.lower()]


def _medir_todos(archivos: dict[UUID, File]) -> dict[UUID, tuple[int, str]]:
    medidos = {}
    nuevas = 0
    for issue_id, f in archivos.items():
        # Un RAR depende del estado de su caché de lectura (listar un directorio, barato):
        # no se memoriza. El ZIP sí, por ruta + fecha + tamaño.
        clave = None
        if not es_rar_real(f):
            try:
                st = Path(f.file_path).stat()
            except OSError:
                continue
            clave = (f.file_path, st.st_mtime_ns, st.st_size)
            previa = _MEDIDAS.get(clave, _FALTA)
            if previa is not _FALTA:
                if previa is not None:
                    medidos[issue_id] = previa
                continue
            if nuevas >= MAX_MEDIDAS_NUEVAS:
                continue
            nuevas += 1
        medida = _medir_streaming(f)
        if medida is _TRANSITORIO:
            continue
        if clave is not None:
            if len(_MEDIDAS) >= _MEDIDAS_MAX:
                _MEDIDAS.clear()
            _MEDIDAS[clave] = medida
        if medida is not None:
            medidos[issue_id] = medida
    return medidos


async def streaming_de_numeros(db: AsyncSession, issue_ids: list[UUID]) -> dict[UUID, Streaming]:
    """Qué números de una lista anuncian OPDS-PSE: uno por número, con el archivo por defecto.

    Un RAR solo cuenta si su caché de BL-LEC4 ya está lista (nunca se prepara desde aquí).
    """
    if not issue_ids:
        return {}
    filas = (await db.execute(
        select(File).where(File.issue_id.in_(issue_ids), File.is_missing.is_(False))
        .order_by(File.file_name)
    )).scalars().all()
    progresos = {p.issue_id: p for p in (await db.execute(
        select(ReadingProgress).where(ReadingProgress.issue_id.in_(issue_ids))
    )).scalars().all()}
    legibles: dict[UUID, list[File]] = {}
    for f in filas:
        if _es_legible(f):
            legibles.setdefault(f.issue_id, []).append(f)
    elegidos = {
        iid: _por_defecto(fs, getattr(progresos.get(iid), "file_id", None))
        for iid, fs in legibles.items()
    }
    medidos = await asyncio.to_thread(_medir_todos, elegidos)
    salida: dict[UUID, Streaming] = {}
    for iid, (cuenta, tipo) in medidos.items():
        progreso = progresos.get(iid)
        salida[iid] = Streaming(
            str(elegidos[iid].id), cuenta, tipo,
            ultima_leida_pse(progreso.current_page if progreso is not None else None))
    return salida


async def pagina_pse(db: AsyncSession, file_id: UUID, numero_pse: int) -> RecursoPagina:
    """Una página para un cliente OPDS-PSE: mismo servicio y mismos bytes que `/ui/leer`."""
    if numero_pse < 0:
        raise PaginaFueraDeRangoError("Esa página no existe.")
    recurso = await pagina(db, file_id, pagina_pse_a_lector(numero_pse))
    if recurso.content_type not in _PSE_CT:
        raise ArchivoNoLegibleError("Esa página no se puede servir sin recodificarla.")
    return recurso
