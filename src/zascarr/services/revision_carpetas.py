# ruff: noqa: E501
"""Superficie de revisión de solo lectura (rebanada 1): lo pendiente, agrupado por su carpeta.

Contrato en `docs/design/rebanada-1-superficie-de-revision.md`. Resumen de lo que NO hace, que es la razón de
ser de la rebanada: no escribe en la base de datos, no mira el disco, no usa la red y no ofrece ninguna acción
(crear serie, asignar, mover). Solo reúne lo que ya está en `files` y `series` y lo explica.

Dos conjuntos disjuntos de archivos, ambos con `issue_id IS NULL` y sin descartar:

- **A, «Sin serie»**: exactamente el filtro de «Por revisar» (`ReviewService._condiciones_pendientes()`,
  reutilizado, no copiado: el recuento coincide con el número del menú).
- **B, «Serie sugerida, falta confirmar número y edición»**: el importador o el registro encontraron una serie
  candidata pero no el número, y por eso no están en «Por revisar» (eran invisibles).

Una carpeta es una PISTA: el nombre exacto de una serie no la convierte en clasificación. Toda señal de
conflicto (año, calificador de saga, título exacto sin nada que lo corrobore…) marca el grupo «en conflicto»
y no se oculta ni se degrada. No existe un estado «lista».
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.core.anio_de_carpeta import anio_del_archivo
from zascarr.core.carpetas import (
    UMBRAL_AUTOR_O_CONTENEDOR,
    analizar_carpeta,
    dividir_ruta,
    texto_incluye,
)
from zascarr.core.matcher import normalize_title
from zascarr.models import File, Series
from zascarr.services.review import POR_PAGINA, SIN_FECHA, ClavePendiente, ReviewService
from zascarr.services.tokens_revision import separar_alcance
from zascarr.utils.naming import parse_comic_filename

Estado = Literal["sin_serie", "serie_sugerida", "mixto"]
Severidad = Literal["conflicto", "aviso", "informativa"]

#: Textos fijos que ve la persona: UNA sola fuente. Nunca «reconocido», «clasificado» ni «lista».
ETIQUETAS: dict[str, str] = {
    "sin_serie": "Sin serie",
    "serie_sugerida": "Serie sugerida, falta confirmar número y edición",
    "mixto": "Mezcla: archivos sin serie y con serie sugerida (falta confirmar número y edición)",
    "por_confirmar": "por confirmar",
    "en_conflicto": "en conflicto",
}

LIMITE_POR_DEFECTO = 200
LIMITE_MAXIMO = 1000
#: Archivos que se muestran por grupo (todos los de serie sugerida, que son pocos).
MUESTRA_DE_ARCHIVOS = 20


# ── Contrato de salida ────────────────────────────────────────────────────────────────────────────

class CarpetaLimpiaOut(BaseModel):
    titulo: str
    anio: int | None
    volumen: int | None
    calificadores: list[str]


class PatronDeNombres(BaseModel):
    titulo_dominante: str | None
    proporcion: float
    titulos_distintos: int


class SerieSugerida(BaseModel):
    series_id: str
    titulo: str
    anio: int | None
    puntuacion: float
    #: Registros con sugerencia en el grupo y cuántos de ellos apuntan a esta serie (#382).
    n_sugeridos: int = 0
    n_de_la_serie: int = 0
    #: Series distintas sugeridas por el grupo (#382): decide «otra serie»/«otras series».
    n_series_distintas: int = 0


class Senal(BaseModel):
    codigo: str
    severidad: Severidad
    texto: str
    #: Archivos concretos a los que se refiere la señal (los que discrepan); vacío si es del grupo entero.
    archivos: list[str] = []


class ArchivoRevision(BaseModel):
    id: str
    nombre: str
    estado: Literal["sin_serie", "serie_sugerida"]


class Grupo(BaseModel):
    clave: str
    carpeta_contextual: str | None
    ascendentes: list[str]
    carpeta_limpia: CarpetaLimpiaOut | None
    estado: Estado
    etiqueta: str
    n_archivos: int
    patron_de_nombres: PatronDeNombres
    serie_sugerida: SerieSugerida | None
    por_confirmar: bool
    en_conflicto: bool
    senales: list[Senal]
    archivos: list[ArchivoRevision]


class Totales(BaseModel):
    sin_serie: int
    serie_sugerida: int
    grupos: int
    #: Archivos con serie sugerida cuya serie ya no existe: no se muestran en ningún grupo, se cuentan.
    candidata_inexistente: int
    #: Grupos con contexto (A+B válidos) y su desglose por población.
    carpetas_utiles: int
    carpetas_utiles_sin_serie: int
    carpetas_utiles_serie_sugerida: int
    #: Partición de cada población entre carpetas útiles y sueltos (contexto ausente).
    sin_serie_en_carpetas: int
    sin_serie_sueltos: int
    serie_sugerida_en_carpetas: int
    serie_sugerida_sueltos: int
    sueltos: int


class Pagina(BaseModel):
    limite: int
    desplazamiento: int


class Filtro(BaseModel):
    """El filtro aplicado y cuántas carpetas coinciden (**N**), distinto de **M**
    (`totales.carpetas_utiles`, que conserva su significado sin filtrar). Se omite del
    JSON cuando no hay filtro (BL-FILT1, #397)."""

    nombre: str
    estado: str
    por_confirmar: bool
    en_conflicto: bool
    #: N: carpetas útiles que pasan el filtro (M = `totales.carpetas_utiles`).
    coinciden: int


class RespuestaCarpetas(BaseModel):
    generado: str
    totales: Totales
    pagina: Pagina
    grupos: list[Grupo]
    #: `None` sin filtro: la API no gana claves (AC-21).
    filtro: Filtro | None = None


@dataclass(frozen=True)
class CandidataGuardada:
    """La candidata guardada en `metadata.candidates[0]`, ya validada para mostrarla.

    No se comprueba si la serie existe: U13b no consulta `series` (eso es
    `candidata_inexistente` de la vista de carpetas). La tradición sugerida no
    interviene: una candidata sin tradición sigue siendo una candidata.
    """

    series_id: str
    titulo: str
    anio: int | None
    puntuacion: int


@dataclass(frozen=True)
class Suelto:
    """Un archivo de A sin carpeta contextual, con la posición de su cursor."""

    clave: ClavePendiente
    id: str
    nombre: str
    candidata: CandidataGuardada | None = None
    candidata_ilegible: bool = False


@dataclass(frozen=True)
class PaginaSueltos:
    """Una página de la cola de sueltos; `total_a` es el total de «Por revisar»."""

    archivos: list[Suelto]
    total: int
    total_a: int
    desde: int
    hasta: int
    hay_anterior: bool
    hay_siguiente: bool


# ── Lectura ───────────────────────────────────────────────────────────────────────────────────────

@dataclass
class _Candidata:
    series_id: UUID
    puntuacion: float


@dataclass
class _Archivo:
    id: str
    nombre: str
    sin_serie: bool
    carpetas: tuple[str, ...]
    titulo: str                      # título del nombre del archivo, tal cual lo parsea el parser
    titulo_norm: str
    anio: int | None
    candidata: _Candidata | None = None
    #: BL-MATCH3: el año de su carpeta, si es solo un año y vale como evidencia de este archivo.
    anio_de_carpeta: int | None = None


#: El pendiente leído, para quien lo agrupa de otra forma (`services/series_que_faltan.py`).
ArchivoPendiente = _Archivo


@dataclass
class _Acumulado:
    archivos: list[_Archivo] = field(default_factory=list)


def _top_candidata(crudo: object) -> _Candidata | None:
    """La mejor candidata de `metadata.candidates`, o None. Tolera datos mal formados: nunca falla."""
    if not isinstance(crudo, list):
        return None
    mejor: _Candidata | None = None
    for c in crudo:
        if not isinstance(c, dict):
            continue
        try:
            sid, score = UUID(str(c["series_id"])), float(c.get("score") or 0.0)
        except (KeyError, ValueError, TypeError):
            continue
        if mejor is None or score > mejor.puntuacion:
            mejor = _Candidata(sid, score)
    return mejor


def _candidata_guardada(metadata: object) -> tuple[CandidataGuardada | None, bool]:
    """Lee SOLO `metadata.candidates[0]` para la tarjeta de U13b.

    Devuelve `(candidata, ilegible)`. Una lista ausente o vacía es «sin candidata»;
    una lista que no es lista o un primer candidato sin serie/título/puntuación utilizable
    es «no se pudo leer». No se consulta la serie ni se usa `tradition_guess`.
    """
    if not isinstance(metadata, dict):
        return None, False
    crudo = metadata.get("candidates")
    if crudo is None:
        return None, False
    if not isinstance(crudo, list):
        return None, True
    if not crudo:
        return None, False
    primero = crudo[0]
    if not isinstance(primero, dict):
        return None, True
    series_id = primero.get("series_id")
    titulo = primero.get("title")
    if not isinstance(series_id, str) or not isinstance(titulo, str):
        return None, True
    series_id = series_id.strip()
    titulo = titulo.strip()
    if not series_id or not titulo:
        return None, True
    puntuacion = primero.get("score")
    if isinstance(puntuacion, bool) or not isinstance(puntuacion, (int, float)):
        return None, True
    if not (0 <= puntuacion <= 1):
        return None, True
    puntuacion = float(puntuacion)
    anio = primero.get("start_year")
    if isinstance(anio, bool):
        return None, True
    if anio is not None and not isinstance(anio, int):
        if not isinstance(anio, str):
            return None, True
        try:
            anio = int(anio)
        except ValueError:
            return None, True
    return CandidataGuardada(
        series_id=series_id,
        titulo=titulo,
        anio=anio,
        puntuacion=round(puntuacion * 100),
    ), False


def _carpetas_de_una_ruta(file_path: str, biblioteca: PurePosixPath) -> tuple[str, ...]:
    ruta = PurePosixPath(file_path)
    try:
        relativa = ruta.relative_to(biblioteca)
    except ValueError:
        # Fuera de la biblioteca configurada (p. ej. la ruta cambió): se agrupa por su ruta completa.
        relativa = PurePosixPath(*ruta.parts[1:]) if ruta.is_absolute() else ruta
    return relativa.parts[:-1]


def clave_de_grupo(file_path: str) -> str:
    """La `clave` del grupo (carpeta) al que pertenece un archivo: la MISMA definición que usa `RevisionCarpetas`. Es
    pura (sin disco ni base de datos); la usa «Buscar edición en las fuentes» de «Por revisar» (BL-ALTA1)."""
    biblioteca = PurePosixPath(str(get_settings().library_path))
    return dividir_ruta(_carpetas_de_una_ruta(file_path, biblioteca)).clave


def condicion_con_serie_sugerida():
    """El conjunto B: con serie sugerida y sin número, así que no están en «Por revisar»."""
    candidatas = File.metadata_["candidates"]
    hay_candidatas = case(
        (func.jsonb_typeof(candidatas) == "array", func.jsonb_array_length(candidatas)),
        else_=0,
    ) > 0
    return and_(
        File.issue_id.is_(None),
        File.review_dismissed.is_(False),
        File.metadata_["match_status"].astext != "unsorted",
        hay_candidatas,
    )


class RevisionCarpetas:
    """Servicio de solo lectura. Dos consultas a lo sumo, vengan 20 filas o 20.000."""

    def __init__(
        self,
        db: AsyncSession,
        biblioteca: PurePosixPath | str | None = None,
        ahora: Callable[[], datetime] | None = None,
    ):
        self._db = db
        self._biblioteca = PurePosixPath(str(biblioteca or get_settings().library_path))
        self._ahora = ahora or (lambda: datetime.now(UTC))

    # Puro: sin disco (`PurePosixPath` no consulta nada).
    def _carpetas_de(self, file_path: str) -> tuple[str, ...]:
        return _carpetas_de_una_ruta(file_path, self._biblioteca)

    async def carpetas(
        self, limite: int = LIMITE_POR_DEFECTO, desplazamiento: int = 0,
        solo_utiles: bool = False, *, nombre: str = "", estado: str = "",
        por_confirmar: bool = False, en_conflicto: bool = False,
    ) -> RespuestaCarpetas:
        """Carpetas pendientes, con filtro **en memoria** sobre los grupos ya construidos
        (decisión del PO del 2026-11-01: sin prefiltro SQL ni consultas nuevas, BL-FILT1).

        `nombre` se compara con el título visible (`Grupo.clave`) con `normalize_title`;
        `estado` es excluyente y las dos marcas se combinan con Y. El filtro se aplica
        DESPUÉS de `solo_utiles` y ANTES de paginar, y no reordena."""
        limite = max(1, min(limite, LIMITE_MAXIMO))
        desplazamiento = max(0, desplazamiento)
        estado = estado if estado in ("sin_serie", "serie_sugerida", "mixto") else ""
        nombre_norm = normalize_title(nombre)
        hay_filtro = bool(nombre) or bool(estado) or por_confirmar or en_conflicto

        filas = await self._leer()
        ids = {f.candidata.series_id for f in filas if f.candidata}
        series = await self._series(ids)

        validos: list[_Archivo] = []
        sin_serie_total = sugeridas_total = huerfanas = 0
        for f in filas:
            if f.sin_serie:
                sin_serie_total += 1
            elif f.candidata and f.candidata.series_id in series:
                sugeridas_total += 1
            else:
                huerfanas += 1
                continue
            validos.append(f)

        grupos_por_clave: dict[str, _Acumulado] = {}
        divisiones = {}
        for f in validos:
            div = dividir_ruta(f.carpetas)
            divisiones[div.clave] = div
            grupos_por_clave.setdefault(div.clave, _Acumulado()).archivos.append(f)

        grupos = [
            self._grupo(clave, divisiones[clave], acum.archivos, series)
            for clave, acum in grupos_por_clave.items()
        ]
        grupos.sort(key=lambda g: (not g.en_conflicto, -g.n_archivos, g.clave))

        # La paginación se aplica DESPUÉS de filtrar: una página de la vista contiene
        # 50 carpetas útiles, no 50 claves de las que algunas son sueltos.
        utiles = [g for g in grupos if g.carpeta_contextual is not None]
        utiles_todas = utiles
        if hay_filtro:
            utiles = [
                g for g in utiles
                if self._pasa_filtro(g, nombre_norm, estado, por_confirmar, en_conflicto)
            ]
        lista = utiles if solo_utiles else grupos
        total_visible = len(utiles) if hay_filtro else None
        desglose = {
            clave: (
                sum(1 for a in acum.archivos if a.sin_serie),
                sum(1 for a in acum.archivos if not a.sin_serie),
            )
            for clave, acum in grupos_por_clave.items()
        }
        # M (`carpetas_utiles`) se cuenta SIEMPRE sin filtrar; el filtro solo cambia N, la
        # lista de la página y `filtro.coinciden`.
        totales = self._totales(
            grupos, {g.clave for g in utiles_todas}, desglose,
            sin_serie_total, sugeridas_total, huerfanas,
        )

        return RespuestaCarpetas(
            generado=self._ahora().astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            totales=totales,
            pagina=Pagina(limite=limite, desplazamiento=desplazamiento),
            grupos=lista[desplazamiento:desplazamiento + limite],
            filtro=(
                Filtro(nombre=nombre, estado=estado, por_confirmar=por_confirmar,
                       en_conflicto=en_conflicto, coinciden=total_visible)
                if hay_filtro else None
            ),
        )

    @staticmethod
    def _pasa_filtro(
        grupo: Grupo, nombre_norm: str, estado: str,
        por_confirmar: bool, en_conflicto: bool,
    ) -> bool:
        """Criterios activos combinados con **Y**. Un `nombre` que normaliza a vacío no
        restringe (la vista ya avisa); una combinación contradictoria da conjunto vacío, no
        error."""
        if nombre_norm and nombre_norm not in normalize_title(grupo.clave):
            return False
        if estado and grupo.estado != estado:
            return False
        if por_confirmar and not grupo.por_confirmar:
            return False
        return not (en_conflicto and not grupo.en_conflicto)

    @staticmethod
    def _totales(
        grupos: list[Grupo], utiles: set[str], desglose: dict[str, tuple[int, int]],
        sin_serie_total: int, sugeridas_total: int, huerfanas: int,
    ) -> Totales:
        """Recuentos de A/B, de grupos y de la partición carpeta/suelto.

        `carpetas_utiles` no se fija a las 108 de la referencia: se calcula sobre A+B
        válidos. `grupos` conserva su significado (todas las claves, incluidas las que
        no tienen contexto). `candidata_inexistente` queda fuera de las sumas.

        El desglose sale de los acumulados completos, no de `Grupo.archivos`: esa
        lista es una muestra de hasta 20 y no permite distinguir A de B en un grupo
        mixto grande."""
        todas = set(desglose)
        sueltas = todas - utiles
        sin_serie_en_carpetas = sum(desglose[c][0] for c in utiles)
        sin_serie_sueltos = sum(desglose[c][0] for c in sueltas)
        serie_sugerida_en_carpetas = sum(desglose[c][1] for c in utiles)
        serie_sugerida_sueltos = sum(desglose[c][1] for c in sueltas)
        return Totales(
            sin_serie=sin_serie_total,
            serie_sugerida=sugeridas_total,
            grupos=len(grupos),
            candidata_inexistente=huerfanas,
            carpetas_utiles=len(utiles),
            carpetas_utiles_sin_serie=sum(1 for c in utiles if desglose[c][0]),
            carpetas_utiles_serie_sugerida=sum(1 for c in utiles if desglose[c][1]),
            sin_serie_en_carpetas=sin_serie_en_carpetas,
            sin_serie_sueltos=sin_serie_sueltos,
            serie_sugerida_en_carpetas=serie_sugerida_en_carpetas,
            serie_sugerida_sueltos=serie_sugerida_sueltos,
            sueltos=sin_serie_sueltos + serie_sugerida_sueltos,
        )

    async def archivos_del_grupo(self, clave: str):
        """Los archivos pendientes de UNA carpeta y su división en tradición/contexto, o `None` si no hay ninguno.
        La misma lectura (una consulta) y la misma agrupación que `carpetas()`: no hay una segunda definición de
        «grupo». Lo usan los pasos siguientes de la rebanada 2 (descubrir, vista previa)."""
        # BL-ALTA1: `clave` puede ser el contexto de un alcance «un archivo» (`clave␀archivo=<id>`): el grupo es ese solo
        # archivo, con la carpeta que le da contexto. Es el único punto donde se aplica: todo lo que se calcula después
        # (consulta, señales, revisión) parte de esta lectura.
        clave, archivo_id = separar_alcance(clave)
        pertenecen = [(dividir_ruta(a.carpetas), a) for a in await self._leer()]
        del_grupo = [(d, a) for d, a in pertenecen if d.clave == clave and (archivo_id is None or a.id == archivo_id)]
        if not del_grupo:
            return None
        return del_grupo[0][0], sorted((a for _, a in del_grupo), key=lambda a: (a.nombre, a.id))

    async def pagina_de_sueltos(
        self,
        *,
        despues: ClavePendiente | None = None,
        antes: ClavePendiente | None = None,
        limite: int = POR_PAGINA,
    ) -> PaginaSueltos:
        """Cola de los sueltos de A, por cursor sobre `(imported_at DESC, id DESC)` (U13b).

        Lee A una vez, aplica la MISMA regla de contexto que `carpetas()` y pagina en memoria.
        No hay `OFFSET`, no se consulta `series` (la candidata guardada se muestra tal cual) y
        la respuesta solo lleva la página. Un cursor que ya no existe o las dos claves a la vez
        caen en la primera página, igual que en la cola de U12.
        """
        limite = max(1, min(limite, POR_PAGINA))
        filas = (await self._db.execute(
            select(File.id, File.file_name, File.file_path, File.metadata_, File.imported_at)
            .where(*ReviewService._condiciones_pendientes())
        )).all()
        # Se ordena aquí para que el cursor y la lista usen exactamente el mismo criterio,
        # también cuando `imported_at` es NULL (se trata como la fecha más antigua).
        filas = sorted(
            filas,
            key=lambda f: (f.imported_at or SIN_FECHA, f.id),
            reverse=True,
        )

        total_a = len(filas)
        sueltos: list[Suelto] = []
        for fid, nombre, ruta, metadata, imported_at in filas:
            if dividir_ruta(self._carpetas_de(ruta)).contextual is not None:
                continue
            candidata, ilegible = _candidata_guardada(metadata)
            sueltos.append(Suelto(
                clave=ClavePendiente(imported_at or SIN_FECHA, fid),
                id=str(fid),
                nombre=nombre,
                candidata=candidata,
                candidata_ilegible=ilegible,
            ))

        total = len(sueltos)
        if not total:
            return PaginaSueltos([], 0, total_a, 0, 0, False, False)

        if despues is not None and antes is None:
            indice = next((i for i, s in enumerate(sueltos) if s.clave == despues), None)
            inicio = indice + 1 if indice is not None else 0
            if inicio >= total:                 # el cursor era el último: se vuelve al principio
                inicio = 0
            fin = min(inicio + limite, total)
        elif antes is not None and despues is None:
            indice = next((i for i, s in enumerate(sueltos) if s.clave == antes), None)
            if indice is None or indice == 0:   # no hay nada antes: primera página
                inicio, fin = 0, min(limite, total)
            else:
                inicio, fin = max(0, indice - limite), indice
        else:
            inicio, fin = 0, min(limite, total)

        pagina = sueltos[inicio:fin]
        return PaginaSueltos(
            archivos=pagina,
            total=total,
            total_a=total_a,
            desde=inicio + 1 if pagina else 0,
            hasta=fin,
            hay_anterior=inicio > 0,
            hay_siguiente=fin < total,
        )

    async def pendientes(self) -> list[ArchivoPendiente]:
        """Los pendientes con lo que dice su nombre, sin agrupar: la misma lectura que `carpetas()` (BL-INT12, fase 2)."""
        return await self._leer()

    async def _leer(self) -> list[_Archivo]:
        """UNA consulta para A ∪ B, columnas mínimas. A reutiliza el filtro de «Por revisar».

        Sin ORDER BY: el orden de la respuesta lo fija `carpetas()` (grupos por conflicto, tamaño y clave;
        archivos por nombre e id), no el que devuelva la base de datos."""
        es_a = and_(*ReviewService._condiciones_pendientes())
        candidatas = File.metadata_["candidates"]
        es_b = condicion_con_serie_sugerida()
        filas = (await self._db.execute(
            select(File.id, File.file_path, File.file_name, es_a.label("es_a"), candidatas.label("cand"))
            .where(or_(es_a, es_b))
        )).all()

        salida: list[_Archivo] = []
        for fid, ruta, nombre, sin_serie, cand in filas:
            p = parse_comic_filename(nombre)
            carpetas = self._carpetas_de(ruta)
            salida.append(_Archivo(
                id=str(fid), nombre=nombre, sin_serie=bool(sin_serie),
                carpetas=carpetas,
                anio_de_carpeta=anio_del_archivo(carpetas[-1] if carpetas else "", nombre, p),
                titulo=p.series, titulo_norm=normalize_title(p.series), anio=p.year,
                candidata=None if sin_serie else _top_candidata(cand),
            ))
        return salida

    async def _series(self, ids: set[UUID]) -> dict[UUID, tuple[str, int | None]]:
        if not ids:
            return {}
        filas = (await self._db.execute(
            select(Series.id, Series.title, Series.start_year).where(Series.id.in_(ids))
        )).all()
        return {sid: (titulo, anio) for sid, titulo, anio in filas}

    # ── Un grupo ─────────────────────────────────────────────────────────────────────────────────

    def _grupo(self, clave, div, archivos: list[_Archivo], series) -> Grupo:
        sugeridos = [a for a in archivos if not a.sin_serie]
        sin_serie = [a for a in archivos if a.sin_serie]
        if sugeridos and sin_serie:
            estado: Estado = "mixto"
        else:
            estado = "serie_sugerida" if sugeridos else "sin_serie"

        patron = self._patron(archivos)
        sugerida, candidatas_distintas = self._serie_sugerida(sugeridos, series)
        carpeta = analizar_carpeta(div.contextual) if div.contextual else None
        senales = self._senales(
            carpeta, candidatas_distintas, patron, archivos, series, tiene_contexto=bool(div.contextual),
        )
        en_conflicto = any(s.severidad == "conflicto" for s in senales)

        muestra = sorted(sugeridos, key=lambda a: (a.nombre, a.id)) + sorted(
            sin_serie, key=lambda a: (a.nombre, a.id))[:MUESTRA_DE_ARCHIVOS]
        return Grupo(
            clave=clave,
            carpeta_contextual=div.contextual,
            ascendentes=list(div.ascendentes),
            carpeta_limpia=None if carpeta is None else CarpetaLimpiaOut(
                titulo=carpeta.titulo, anio=carpeta.anio, volumen=carpeta.volumen,
                calificadores=carpeta.calificadores,
            ),
            estado=estado,
            etiqueta=ETIQUETAS[estado],
            n_archivos=len(archivos),
            patron_de_nombres=patron,
            serie_sugerida=sugerida,
            por_confirmar=bool(sugeridos),          # al conjunto B siempre le falta el número
            en_conflicto=en_conflicto,
            senales=senales,
            archivos=[ArchivoRevision(
                id=a.id, nombre=a.nombre, estado="sin_serie" if a.sin_serie else "serie_sugerida",
            ) for a in muestra],
        )

    @staticmethod
    def _patron(archivos: list[_Archivo]) -> PatronDeNombres:
        con_titulo = [a for a in archivos if a.titulo_norm]
        if not con_titulo:
            return PatronDeNombres(titulo_dominante=None, proporcion=0.0, titulos_distintos=0)
        cuenta = Counter(a.titulo_norm for a in con_titulo)
        # Desempate determinista: más frecuente y, a igualdad, el menor alfabéticamente.
        dominante = min(cuenta, key=lambda k: (-cuenta[k], k))
        formas = Counter(a.titulo for a in con_titulo if a.titulo_norm == dominante)
        visible = min(formas, key=lambda t: (-formas[t], t))
        return PatronDeNombres(
            titulo_dominante=visible,
            proporcion=round(cuenta[dominante] / len(archivos), 3),
            titulos_distintos=len(cuenta),
        )

    @staticmethod
    def _serie_sugerida(sugeridos: list[_Archivo], series) -> tuple[SerieSugerida | None, int]:
        """La serie que más archivos del grupo sugieren (desempate: mayor puntuación, luego id) y cuántas
        series distintas se sugieren. La puntuación es la MENOR entre los archivos que sugieren ESA serie (no cuenta lo que
        sugieren las otras candidatas, que ya se señala aparte con `candidatas_distintas`)."""
        if not sugeridos:
            return None, 0
        por_serie: dict[UUID, list[float]] = {}
        for a in sugeridos:
            por_serie.setdefault(a.candidata.series_id, []).append(a.candidata.puntuacion)
        elegida = min(por_serie, key=lambda s: (-len(por_serie[s]), -max(por_serie[s]), str(s)))
        titulo, anio = series[elegida]
        return SerieSugerida(
            series_id=str(elegida), titulo=titulo, anio=anio, puntuacion=min(por_serie[elegida]),
            n_sugeridos=len(sugeridos), n_de_la_serie=len(por_serie[elegida]),
            n_series_distintas=len(por_serie),
        ), len(por_serie)

    @staticmethod
    def _senales(carpeta, candidatas_distintas, patron, archivos, series, *, tiene_contexto) -> list[Senal]:
        """Las señales del grupo. Cada comprobación se hace **por archivo contra SU PROPIA candidata**: una
        mayoría (el año o el título que dominan, la serie más sugerida) nunca puede tapar la discrepancia de
        un archivo minoritario. La evidencia de la carpeta se conserva además de la de cada archivo."""
        senales: list[Senal] = []
        conflictos: list[Senal] = []
        sugeridos = sorted((a for a in archivos if not a.sin_serie), key=lambda a: (a.nombre, a.id))

        if sugeridos:
            titulos_serie: dict[UUID, str] = {}
            hallazgos = _Hallazgos()
            for a in sugeridos:
                titulo_serie, anio_serie = series[a.candidata.series_id]
                if a.candidata.series_id not in titulos_serie:
                    titulos_serie[a.candidata.series_id] = normalize_title(titulo_serie)
                hallazgos.evaluar(a, titulo_serie, titulos_serie[a.candidata.series_id], anio_serie, carpeta)

            if hallazgos.anio_carpeta or hallazgos.anio_archivo:
                partes = []
                if hallazgos.anio_carpeta:
                    anios = sorted({anio for _, anio in hallazgos.anio_carpeta})
                    sugerido = ("la serie sugerida empieza en " if len(anios) == 1
                                else "las series sugeridas empiezan en ")
                    partes.append(f"La carpeta dice {carpeta.anio}; {sugerido}{', '.join(map(str, anios))}.")
                if hallazgos.anio_archivo:
                    n = len(hallazgos.anio_archivo)
                    ejemplo = hallazgos.anio_archivo[0]
                    partes.append(
                        f"{n} archivo{'s' if n > 1 else ''} lleva{'n' if n > 1 else ''} un año que no cuadra "
                        f"con su serie sugerida (por ejemplo, {ejemplo[1]} frente a {ejemplo[2]})."
                    )
                afectados = {a for a, _ in hallazgos.anio_carpeta} | {a for a, *_ in hallazgos.anio_archivo}
                conflictos.append(Senal(
                    codigo="anio_discrepa", severidad="conflicto", texto=" ".join(partes),
                    archivos=sorted(afectados),
                ))
            if hallazgos.sin_calificador:
                que_anade = list(dict.fromkeys(q for _, qs in hallazgos.sin_calificador for q in qs))
                conflictos.append(Senal(
                    codigo="calificador_de_carpeta", severidad="conflicto",
                    texto="La carpeta añade " + ", ".join(f"«{q}»" for q in que_anade) + ".",
                    archivos=sorted({a for a, _ in hallazgos.sin_calificador}),
                ))
            if candidatas_distintas > 1:
                conflictos.append(Senal(
                    codigo="candidatas_distintas", severidad="conflicto",
                    texto=f"Los archivos del grupo sugieren {candidatas_distintas} series distintas.",
                ))
            if hallazgos.titulo_distinto:
                n = len(hallazgos.titulo_distinto)
                _, titulo, titulo_serie = hallazgos.titulo_distinto[0]
                conflictos.append(Senal(
                    codigo="titulo_distinto", severidad="conflicto",
                    texto=f"{n} archivo{'s' if n > 1 else ''} no tiene{'n' if n > 1 else ''} el título de su "
                          f"serie sugerida (por ejemplo, «{titulo}» frente a «{titulo_serie}»).",
                    archivos=sorted({a for a, *_ in hallazgos.titulo_distinto}),
                ))
            if hallazgos.exacto_sin_corroboracion:
                conflictos.append(Senal(
                    codigo="titulo_exacto_sin_corroboracion", severidad="conflicto",
                    texto="El título coincide con la serie sugerida, pero ni un año ni un volumen lo corroboran.",
                    archivos=sorted(hallazgos.exacto_sin_corroboracion),
                ))
            senales.extend(conflictos)

        if patron.titulos_distintos >= UMBRAL_AUTOR_O_CONTENEDOR:
            senales.append(Senal(
                codigo="carpeta_de_autor_o_contenedor", severidad="aviso",
                texto=f"La carpeta reúne {patron.titulos_distintos} títulos distintos: "
                      "parece de autor o de contenedor, no de una serie.",
            ))
        # Solo si TODOS los archivos con serie sugerida corroboran, y nunca junto a un conflicto.
        if sugeridos and not conflictos and hallazgos.corroboran == len(sugeridos):
            senales.append(Senal(
                codigo="coincide_y_corrobora", severidad="informativa",
                texto="El título coincide con la serie sugerida y el año o el volumen lo corroboran.",
            ))
        if not tiene_contexto:
            senales.append(Senal(
                codigo="sin_contexto_de_carpeta", severidad="informativa",
                texto="Estos archivos no están en una carpeta de serie.",
            ))
        return senales


class _Hallazgos:
    """Lo que se encuentra al comparar CADA archivo con su propia candidata (acumulado, sin votar)."""

    def __init__(self) -> None:
        self.anio_carpeta: list[tuple[str, int]] = []              # (archivo, año de la serie)
        self.anio_archivo: list[tuple[str, int, int]] = []         # (archivo, año del archivo, año de la serie)
        self.sin_calificador: list[tuple[str, list[str]]] = []     # (archivo, calificadores que su serie no lleva)
        self.titulo_distinto: list[tuple[str, str, str]] = []      # (archivo, título del archivo, título de la serie)
        self.exacto_sin_corroboracion: list[str] = []
        self.corroboran = 0

    def evaluar(self, a: _Archivo, titulo_serie: str, titulo_serie_norm: str, anio_serie: int | None,
                carpeta) -> None:
        # Un archivo «Batman 01» en `Batman - Saga de X (2019)` es de la serie «Batman - Saga de X» si ESA es
        # la serie sugerida: el calificador de la carpeta no cuenta como título distinto.
        titulo_igual = bool(a.titulo_norm) and (
            a.titulo_norm == titulo_serie_norm
            or (carpeta is not None and a.titulo_norm == normalize_title(carpeta.titulo)
                and normalize_title(carpeta.titulo_completo) == titulo_serie_norm)
        )
        carpeta_anio = carpeta.anio if carpeta is not None else None
        discrepa_carpeta = bool(carpeta_anio and anio_serie and abs(carpeta_anio - anio_serie) > 1)
        discrepa_archivo = bool(a.anio and anio_serie and abs(a.anio - anio_serie) > 1)
        anio_ok = bool(anio_serie and (
            (carpeta_anio and abs(carpeta_anio - anio_serie) <= 1) or (a.anio and abs(a.anio - anio_serie) <= 1)
        ))
        volumen_ok = bool(
            carpeta is not None and carpeta.volumen is not None
            and texto_incluye(titulo_serie, f"Vol {carpeta.volumen}")
        )
        faltan = [] if carpeta is None else [q for q in carpeta.calificadores if not texto_incluye(titulo_serie, q)]

        if discrepa_carpeta:
            self.anio_carpeta.append((a.id, anio_serie))
        if discrepa_archivo:
            self.anio_archivo.append((a.id, a.anio, anio_serie))
        if faltan:
            self.sin_calificador.append((a.id, faltan))
        if not titulo_igual:
            self.titulo_distinto.append((a.id, a.titulo or "(sin título legible)", titulo_serie))
        if titulo_igual and not (anio_ok or volumen_ok) and not (discrepa_carpeta or discrepa_archivo):
            self.exacto_sin_corroboracion.append(a.id)
        if titulo_igual and (anio_ok or volumen_ok) and not (discrepa_carpeta or discrepa_archivo or faltan):
            self.corroboran += 1


def senales_contra_serie(archivos: list[_Archivo], carpeta, titulo: str, anio: int | None, *,
                         tiene_contexto: bool) -> list[Senal]:
    """Las señales de la rebanada 1 evaluadas como si `(titulo, anio)` fuera la serie candidata de TODOS los
    archivos del grupo. Es el MISMO cálculo que ve la persona en la superficie de revisión (no se reescribe):
    se limita a poner esa candidata a cada archivo y llamar a `_senales`."""
    sid = uuid4()
    candidata = _Candidata(sid, 1.0)
    todos = [replace(a, sin_serie=False, candidata=candidata) for a in archivos]
    return RevisionCarpetas._senales(
        carpeta, 1, RevisionCarpetas._patron(todos), todos, {sid: (titulo, anio)},
        tiene_contexto=tiene_contexto,
    )
