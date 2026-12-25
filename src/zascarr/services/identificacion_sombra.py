# ruff: noqa: E501
"""BL-INT8, fase de diagnóstico: pregunta al matcher real por cada archivo registrado, sin escribir nada.

Contrato: `docs/design/especificacion-BL-INT8.md`. Quien llama abre la transacción (`REPEATABLE READ, READ ONLY`) y la
termina en `ROLLBACK`. La decisión la toma `decidir_por_nombre`, el del importador: aquí no hay otro matcher. No abre archivos.
"""
from __future__ import annotations

import hashlib
import inspect
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from typing import Any

from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.core import (
    carpetas,
    cohort,
    identificacion_sombra,
    interpretaciones,
    matcher,
    numeracion,
    numeracion_resuelta,
    numero_para_revisar,
    volumen,
)
from zascarr.core.cohort import detectar_ordenes_de_lectura
from zascarr.core.identificacion_sombra import (
    Causa,
    Ficha,
    Pistas,
    Subcausa,
    diagnosticar,
    informe,
    lecturas_admisibles,
    subcausa_de_lectura,
)
from zascarr.core.interpretaciones import FalloDeEvaluacion
from zascarr.core.matcher import (
    CATALOG_ALIASES,
    FUZZY_THRESHOLD,
    SIMILARITY_THRESHOLD,
    MatchResult,
    MatchStatus,
    SeriesHit,
    SeriesMatcher,
    normalize_title,
)
from zascarr.core.numeracion_resuelta import NumeracionResuelta, resolver_numeracion, valor
from zascarr.models import File, Issue, MetadataSource, Series
from zascarr.services import importer
from zascarr.services.decision_interpretacion import MedicionIncompleta, _aislada
from zascarr.services.importer import decidir_por_nombre, parsear_nombre
from zascarr.services.revision_carpetas import _carpetas_de_una_ruta
from zascarr.utils import naming
from zascarr.utils.naming import ANNUAL_PATTERN, ParsedComicName, parse_comic_filename

#: Los que deciden el resultado: si cambia alguno, dos informes no son comparables.
_MODULOS = (matcher, importer, naming, volumen, cohort, carpetas, interpretaciones, numeracion, numeracion_resuelta,
            numero_para_revisar, identificacion_sombra)
_PLANES = ("enable_indexscan", "enable_indexonlyscan", "enable_bitmapscan")


@dataclass(frozen=True)
class Medicion:
    fichas: list[Ficha]
    informe: dict[str, Any]


@dataclass(frozen=True)
class _Archivo:
    id: str
    ruta: Path
    parsed: ParsedComicName                             # como lo lee el importador
    simple: ParsedComicName                             # como lo lee «Por revisar»
    numeracion: NumeracionResuelta | None               # solo la de los pendientes
    clave: str                                          # carpeta inmediata
    contextual: str | None
    serie_id: str | None
    issue_id: str | None
    a_mano: bool


def firma(r: MatchResult | FalloDeEvaluacion) -> tuple:
    """Lo que no puede cambiar de una ejecución a otra: estado, serie, número y candidatas."""
    if isinstance(r, FalloDeEvaluacion):
        return ("error", r.tipo)
    return str(r.status), str(r.series_id), str(r.issue_id), tuple(sorted(str(h.series_id) for h in r.candidates))


def _sha_modulos() -> str:
    h = hashlib.sha256()
    for m in _MODULOS:
        h.update(Path(inspect.getfile(m)).read_bytes())
    return h.hexdigest()


async def _poblacion(db: AsyncSession, biblioteca: PurePosixPath) -> list[_Archivo]:
    filas = (await db.execute(
        select(File.id, File.file_path, File.file_name, File.metadata_source, File.issue_id, File.review_dismissed, Issue.series_id)
        .outerjoin(Issue, Issue.id == File.issue_id).where(File.is_missing.is_(False)).order_by(File.file_path))).all()
    por: dict[str, list[Any]] = defaultdict(list)
    for f in filas:
        por[str(PurePosixPath(f.file_path).parent)].append(f)
    salida = []
    for fs in por.values():                             # los hermanos dan contexto aunque estén ignorados
        nombres = [f.file_name for f in fs]
        pistas = detectar_ordenes_de_lectura(nombres)
        for f in fs:
            if f.issue_id is None and f.review_dismissed:
                continue
            ruta = Path(f.file_path)
            div = carpetas.dividir_ruta(_carpetas_de_una_ruta(f.file_path, biblioteca))
            parsed = parsear_nombre(ruta, pistas.get(f.file_name))[0]
            salida.append(_Archivo(
                str(f.id), ruta, parsed, parse_comic_filename(f.file_name),
                resolver_numeracion(f.file_name, parser=parsed) if f.issue_id is None else None, div.clave, div.contextual,
                str(f.series_id) if f.series_id else None, str(f.issue_id) if f.issue_id else None, f.metadata_source == MetadataSource.MANUAL))
    return salida


class _ConsultaFallidaError(Exception):
    """Un error SQL ya aislado. Lleva solo el tipo: el mensaje podría tener nombres o rutas."""


class _Pasada:
    """La sesión que ve el matcher en UNA pasada: cada consulta va en su `SAVEPOINT` y no se repite para los archivos que la
    comparten. En una instantánea fija da lo mismo. No se comparte entre pasadas: anularía la comprobación de estabilidad (E4)."""

    def __init__(self, db: AsyncSession):
        self._db = db
        self._vistas: dict[tuple[str, str], Any] = {}

    async def execute(self, sentencia: Any, params: dict[str, Any]) -> Any:
        clave = (str(sentencia), repr(sorted(params.items())))
        if clave not in self._vistas:
            async def consultar():
                return (await self._db.execute(sentencia, params)).freeze()
            r = await _aislada(self._db, consultar)
            if isinstance(r, FalloDeEvaluacion):
                raise _ConsultaFallidaError(r.tipo)
            self._vistas[clave] = r
        return self._vistas[clave]()


class _Sonda:
    """Preguntas al matcher por un título, sin número: `decide()` devuelve entonces las series que reconoce."""

    def __init__(self, m: SeriesMatcher):
        self._m = m
        self._vistas: dict[tuple, list[SeriesHit]] = {}

    async def series(self, a: _Archivo, titulo: str) -> list[SeriesHit]:
        clave = (normalize_title(titulo), a.parsed.year, a.ruta.parent)
        if clave not in self._vistas:
            r = await self._m.decide(_triaje(a.ruta), extractor=lambda _n: (titulo, None, a.parsed.year))
            self._vistas[clave] = r.candidates
        return self._vistas[clave]


def _triaje(ruta: Path) -> SimpleNamespace:
    return SimpleNamespace(path=ruta, strong_candidate=False, comic_info=None)


def _otros_titulos(a: _Archivo) -> list[str]:
    """Los otros títulos que se han leído: el alternativo del parser, el de 7a y el de la carpeta."""
    c = carpetas.analizar_carpeta(a.contextual) if a.contextual else None
    todos = [a.parsed.series_alternativa, a.simple.series, *((c.titulo, c.titulo_completo) if c else ())]
    por = {normalize_title(t): t for t in todos if t}
    por.pop(normalize_title(a.parsed.series), None)
    por.pop("", None)
    return list(por.values())


def _buenas(hits: list[SeriesHit]) -> list[SeriesHit]:
    return [h for h in hits if h.score >= FUZZY_THRESHOLD]


async def _pistas(a: _Archivo, r: MatchResult, sonda: _Sonda) -> tuple[Pistas, list[SeriesHit]]:
    p, n, resuelto = a.parsed, a.numeracion, r.status is not MatchStatus.UNSORTED
    hits = list(r.candidates)
    if not _buenas(hits) and p.series and (not p.issue_number or p.is_annual):
        # Un anual sin serie anual llega sin candidatas: interesa saber si al menos está la serie madre.
        titulo = ANNUAL_PATTERN.sub(" ", p.series) if p.is_annual else p.series
        hits = await sonda.series(a, titulo)
    buenas = _buenas(hits)
    alternativa = False
    if not buenas and not resuelto:
        for t in _otros_titulos(a):
            otras = await sonda.series(a, t)
            alternativa, hits = alternativa or bool(_buenas(otras)), hits or otras
    empate = not p.issue_number and len([h for h in buenas if buenas[0].score - h.score < 0.05]) > 1
    return Pistas(
        titulo=bool(p.series), candidata=resuelto or bool(buenas), alternativa=alternativa, parecida=bool(hits), numero=bool(p.issue_number),
        destino=resuelto and r.issue_id is not None, empate=empate, sin_ese_numero=resuelto and r.issue_id is None,
        nota="" if resuelto or not r.notes else r.notes[0],
        lectura=subcausa_de_lectura(n, p) if n and p.issue_number else None), buenas


def _contraste(a: _Archivo, r: MatchResult) -> str:
    if r.status is MatchStatus.UNSORTED or r.issue_id is None:
        return "sin_destino"
    return "mismo_numero" if str(r.issue_id) == a.issue_id else "otro_numero" if str(r.series_id) == a.serie_id else "otra_serie"


async def _ficha(a: _Archivo, r: MatchResult | FalloDeEvaluacion, sonda: _Sonda, sin_numero: set[str]) -> Ficha:
    p = a.parsed
    hoy = {valor(p.issue_number)} if p.issue_number else set()
    comun: dict[str, Any] = {
        "id": a.id, "carpeta": a.clave, "titulo": normalize_title(p.series), "numero": p.issue_number or None,
        "volumen": None if p.volumen_es_el_numero else p.volume, "formato": p.edition_kind, "propia": p.is_annual or p.is_special,
        "adicional": bool(a.numeracion and lecturas_admisibles(a.numeracion).keys() - hoy), "vinculado": a.issue_id is not None, "a_mano": a.a_mano, "firma": firma(r),
        "en_interfaz": numero_para_revisar.numero_para_revisar(a.ruta.name, a.simple).recuperado}
    try:
        if isinstance(r, FalloDeEvaluacion):
            return Ficha(**comun, causa=Causa.SIN_CLASIFICAR, sub=Subcausa.ERROR)
        if a.issue_id is not None:                      # a un vinculado no se le busca causa: se contrasta
            return Ficha(**comun, causa=Causa.IDENTIFICADO, contraste=_contraste(a, r))
        pistas, buenas = await _pistas(a, r, sonda)
    except _ConsultaFallidaError:
        return Ficha(**comun, causa=Causa.SIN_CLASIFICAR, sub=Subcausa.ERROR)
    causa, sub = diagnosticar(pistas)
    serie = str(r.series_id) if r.series_id else str(buenas[0].series_id) if buenas else None
    return Ficha(**comun, causa=causa, sub=sub, serie=serie,
                 obra_entera=sub is Subcausa.SIN_NUMERO and len(buenas) == 1 and serie in sin_numero)


async def _corte_empatado(db: AsyncSession, archivos: list[_Archivo]) -> dict[str, int]:
    """Títulos en que la quinta serie parecida empata con la sexta: el matcher se queda con cinco sin desempate (H1 de BL-INT4)."""
    por: dict[str, int] = defaultdict(int)
    for a in archivos:
        if a.parsed.series:
            norm = normalize_title(a.parsed.series)
            por[normalize_title(CATALOG_ALIASES.get(norm, norm))] += 1
    empatados = []
    for norm in por:
        notas = (await db.execute(text(
            "SELECT similarity(title_norm, :n) AS s, title_norm = :n AS exacta FROM series WHERE title_norm % :n ORDER BY s DESC LIMIT 6"), {"n": norm})).all()
        if len(notas) == 6 and not notas[0].exacta and notas[4].s == notas[5].s >= SIMILARITY_THRESHOLD:
            empatados.append(norm)
    return {"titulos": len(empatados), "archivos": sum(por[n] for n in empatados)}


async def _decidir(m: SeriesMatcher, archivos: list[_Archivo]) -> dict[str, MatchResult | FalloDeEvaluacion]:
    salida: dict[str, MatchResult | FalloDeEvaluacion] = {}
    for a in archivos:
        try:
            salida[a.id] = await decidir_por_nombre(m, _triaje(a.ruta), a.parsed)
        except MedicionIncompleta:
            raise
        except Exception as e:  # noqa: BLE001 — un nombre raro no para la medición; sin nombre ni ruta
            salida[a.id] = FalloDeEvaluacion(type(e).__name__)
    return salida


async def medir(db: AsyncSession, *, biblioteca: PurePosixPath | str) -> Medicion:
    """La decisión de hoy para cada archivo registrado, dos veces, y su diagnóstico."""
    archivos = await _poblacion(db, PurePosixPath(str(biblioteca)))
    catalogo = tuple((await db.execute(text(
        "SELECT (SELECT count(*) FROM series), (SELECT count(*) FROM issues), (SELECT count(*) FROM files)"))).one())
    vacio = or_(Issue.issue_number.is_(None), Issue.issue_number == "")
    sin_numero = {str(x) for x in (await db.execute(
        select(Series.id).join(Issue).group_by(Series.id).having(func.count() == 1, func.bool_and(vacio)))).scalars()}
    m = SeriesMatcher(_Pasada(db))  # type: ignore[arg-type]
    una = await _decidir(m, archivos)
    for plan in _PLANES:                                # E4: con el mismo plan, repetir podría esconder el problema
        await db.execute(text(f"SET LOCAL {plan} TO off"))
    otra = await _decidir(SeriesMatcher(_Pasada(db)), archivos[::-1])  # type: ignore[arg-type]
    for plan in _PLANES:
        await db.execute(text(f"SET LOCAL {plan} TO DEFAULT"))
    sonda, fichas = _Sonda(m), []
    for a in archivos:
        f = await _ficha(a, una[a.id], sonda, sin_numero)
        fichas.append(f if f.firma == firma(otra[a.id]) else Ficha(**{**vars(f), "estable": False}))
    huella = hashlib.sha256("\n".join(sorted(f"{a.id}:{a.issue_id or ''}" for a in archivos)).encode()).hexdigest()
    return Medicion(fichas, informe(
        fichas, huella_ids=huella, sha_modulos=_sha_modulos(), catalogo=catalogo,
        corte_empatado=await _corte_empatado(db, [a for a in archivos if a.issue_id is None])))
