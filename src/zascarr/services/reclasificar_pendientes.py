"""BL-IA01c: reclasificar los pendientes con el emparejador actual.

Contrato: `docs/design/especificacion-BL-IA01c.md`.

Cada pendiente guarda la decisión que tomó el emparejador al registrarse o importarse. Aquí se
vuelve a pedir la decisión **de hoy**, solo por el nombre (`parsear_nombre` + `decidir_por_nombre`,
como BL-VINC1; no se lee el archivo), y se refresca la sugerencia guardada (`notes`, `candidates`,
`match_score` y el motivo de guarda). **Nunca vincula, mueve, renombra ni borra**: si hoy el
emparejador vincularía, esa serie queda la primera y «Por revisar» la ofrece como sugerencia de un
clic (ADR 0008). Se guarda el estado anterior y el aplicado para poder deshacer sin pisar
decisiones posteriores.

Con `ocultos` (BL-MATCH3 R7) mira los otros pendientes: los que tienen serie sugerida y por eso no
están en «Por revisar». Solo cambia los que hoy se frenan porque la serie empezó después del año de
su carpeta: pasan a la cola con su motivo. Los demás no se tocan.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from typing import Any

import structlog
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from zascarr.core.cohort import detectar_ordenes_de_lectura
from zascarr.core.matcher import MatchStatus, SeriesMatcher
from zascarr.models import File, Series
from zascarr.services.importer import (
    anotar_motivo_de_guarda,
    decidir_por_nombre,
    parsear_nombre,
    serialize_candidates,
)
from zascarr.services.review import ReviewService
from zascarr.services.revision_carpetas import condicion_con_serie_sugerida
from zascarr.utils.bloqueo_archivo import bloquear_archivo

logger = structlog.get_logger()

#: Las claves de `files.metadata` que escribe la reclasificación y que `deshacer` restaura.
CLAVES_RECLASIFICADAS: tuple[str, ...] = (
    "notes", "candidates", "match_score", "review_motivo", "review_motivo_guarda")
#: Con `ocultos` cambia además el estado, que es lo que los saca a la cola.
CLAVES_DE_OCULTOS: tuple[str, ...] = (*CLAVES_RECLASIFICADAS, "match_status")
MARCA = "reclasificacion"
INCOMPATIBLE = "incompatible_por_anio"
COMPATIBLE = "omitido:compatible"
ORIGEN_COMICINFO = "comicinfo_xml"


@dataclass
class Resumen:
    revisados: int = 0
    por_resultado: dict[str, int] = field(default_factory=dict)
    omitidos: dict[str, int] = field(default_factory=dict)
    errores: int = 0
    restaurados: int = 0
    solo_lectura: bool = False

    def omitir(self, motivo: str) -> None:
        self.omitidos[motivo] = self.omitidos.get(motivo, 0) + 1

    def contar(self, resultado: str) -> None:
        self.por_resultado[resultado] = self.por_resultado.get(resultado, 0) + 1


# ── Estado de las claves (ausente ≠ nulo) ───────────────────────────────────────────────────────

def estado_de_claves(meta: Mapping[str, Any],
                     claves: tuple[str, ...] = CLAVES_RECLASIFICADAS) -> dict[str, Any]:
    """Las claves reclasificadas: las presentes con su valor (también `null`) y las ausentes."""
    return {"valores": {k: meta[k] for k in claves if k in meta},
            "ausentes": [k for k in claves if k not in meta]}


def _es_pendiente(fila: File) -> bool:
    meta = fila.metadata_ or {}
    return (fila.issue_id is None and not fila.review_dismissed
            and meta.get("match_status") == "unsorted")


def _es_oculto(fila: File) -> bool:
    meta = fila.metadata_ or {}
    return (fila.issue_id is None and not fila.review_dismissed
            and meta.get("match_status") not in (None, "unsorted")
            and bool(meta.get("candidates")))


def _primera_serie(candidatos: object) -> str | None:
    if isinstance(candidatos, list) and candidatos and isinstance(candidatos[0], dict):
        valor = candidatos[0].get("series_id")
        return str(valor) if valor else None
    return None


# ── Decisión de hoy ─────────────────────────────────────────────────────────────────────────────

async def _pistas(db: AsyncSession, carpetas: set[str]) -> dict[str, dict]:
    """Pistas de cohorte por carpeta, con TODOS los archivos de cada carpeta (como BL-VINC1)."""
    por_carpeta: dict[str, list[str]] = defaultdict(list)
    for ruta, nombre in (await db.execute(select(File.file_path, File.file_name))).all():
        carpeta = str(PurePosixPath(ruta).parent)
        if carpeta in carpetas:
            por_carpeta[carpeta].append(nombre)
    return {c: detectar_ordenes_de_lectura(nombres) for c, nombres in por_carpeta.items()}


async def _decision_de_hoy(db: AsyncSession, fila: File, pistas: Mapping[str, dict],
                           ocultos: bool) -> tuple[dict[str, Any] | None, str]:
    """El `metadata` nuevo (sin la marca) y el resultado (`sugerencia_*` / `sin_sugerencia`).

    Con `ocultos`, `None` si el año no contradice su serie: ese archivo no se toca."""
    ruta = Path(fila.file_path)
    pista = pistas.get(str(PurePosixPath(fila.file_path).parent), {}).get(fila.file_name)
    parsed, _aplicada = parsear_nombre(ruta, pista)
    decision = await decidir_por_nombre(
        SeriesMatcher(db), SimpleNamespace(path=ruta, strong_candidate=False, comic_info=None),
        parsed)
    if ocultos and not decision.anio_incompatible:
        return None, COMPATIBLE
    candidatos = serialize_candidates(decision.candidates)
    if decision.status in (MatchStatus.DIRECT, MatchStatus.FUZZY) and decision.series_id:
        elegida = str(decision.series_id)
        primera = next((c for c in candidatos if c["series_id"] == elegida), None)
        if primera is None:
            serie = await db.get(Series, decision.series_id)
            primera = {"series_id": elegida, "title": serie.title if serie else "",
                       "start_year": serie.start_year if serie else None,
                       "score": decision.score}
        candidatos = [primera, *(c for c in candidatos if c["series_id"] != elegida)]

    anterior = dict(fila.metadata_ or {})
    nuevo = dict(anterior)
    nuevo.pop(MARCA, None)
    nuevo.update({"notes": list(decision.notes), "candidates": candidatos,
                  "match_score": decision.score})
    nuevo = anotar_motivo_de_guarda(nuevo, decision.motivo_revision)

    if ocultos:
        nuevo["match_status"] = MatchStatus.UNSORTED.value
        return nuevo, INCOMPATIBLE

    antes, ahora = _primera_serie(anterior.get("candidates")), _primera_serie(candidatos)
    if ahora is None:
        resultado = "sin_sugerencia"
    elif ahora != antes:
        resultado = "sugerencia_nueva"
    else:
        resultado = "sugerencia_igual"
    return nuevo, resultado


# ── Reclasificar ────────────────────────────────────────────────────────────────────────────────

async def _candidatos(db: AsyncSession, version: str, resumen: Resumen,
                      ocultos: bool) -> list[str]:
    """Los pendientes a reclasificar, en orden de `File.id`; cuenta las omisiones de partida."""
    condiciones = ((condicion_con_serie_sugerida(),) if ocultos
                   else ReviewService._condiciones_pendientes())
    filas = (await db.execute(
        select(File.id, File.metadata_source, File.metadata_[MARCA]["version"].astext)
        .where(*condiciones)
        .order_by(File.id))).all()
    elegidos: list[str] = []
    for fid, origen, version_previa in filas:
        if origen == ORIGEN_COMICINFO:
            resumen.omitir("omitido:comicinfo")
        elif version_previa == version and not ocultos:
            resumen.omitir("omitido:sin_cambios_de_version")
        else:
            elegidos.append(str(fid))
    return elegidos


async def reclasificar(fabrica: async_sessionmaker, *, version: str, simular: bool = False,
                       lote: int = 50, ocultos: bool = False,
                       _al_empezar_archivo: Callable[[str], Awaitable[None]] | None = None,
                       ) -> Resumen:
    """Refresca la sugerencia guardada de cada pendiente con la decisión de hoy (o solo cuenta)."""
    resumen = Resumen()
    if simular:
        return await _simular(fabrica, version, resumen, ocultos)
    sigue_pendiente = _es_oculto if ocultos else _es_pendiente
    claves = CLAVES_DE_OCULTOS if ocultos else CLAVES_RECLASIFICADAS

    async with fabrica() as db:
        ids = await _candidatos(db, version, resumen, ocultos)
        if not ids:
            return resumen
        rutas = (await db.execute(select(File.file_path).where(File.id.in_(ids)))).scalars().all()
        pistas = await _pistas(db, {str(PurePosixPath(r).parent) for r in rutas})

    for inicio in range(0, len(ids), lote):
        async with fabrica() as db:
            cuenta = Counter()
            for fid in ids[inicio:inicio + lote]:
                if _al_empezar_archivo is not None:
                    await _al_empezar_archivo(fid)
                try:
                    async with db.begin_nested():
                        await bloquear_archivo(db, fid)
                        fila = (await db.execute(
                            select(File).where(File.id == fid)
                            .execution_options(populate_existing=True))).scalar_one_or_none()
                        if fila is None or not sigue_pendiente(fila):
                            resumen.omitir("omitido:cambio_durante")
                            continue
                        if fila.metadata_source == ORIGEN_COMICINFO:
                            resumen.omitir("omitido:comicinfo")
                            continue
                        previo = dict(fila.metadata_ or {})
                        if not ocultos and (previo.get(MARCA) or {}).get("version") == version:
                            resumen.omitir("omitido:sin_cambios_de_version")
                            continue
                        nuevo, resultado = await _decision_de_hoy(db, fila, pistas, ocultos)
                        if nuevo is None:
                            resumen.omitir(resultado)
                            continue
                        nuevo[MARCA] = {
                            "fecha": datetime.now(UTC).replace(microsecond=0).isoformat(),
                            "version": version, "resultado": resultado,
                            "previo": estado_de_claves(previo, claves),
                            "aplicado": estado_de_claves(nuevo, claves),
                        }
                        fila.metadata_ = nuevo
                        await db.flush()
                    resumen.revisados += 1
                    resumen.contar(resultado)
                    cuenta[resultado] += 1
                except Exception as exc:  # noqa: BLE001 — un archivo raro no para el lote; sin ruta
                    resumen.errores += 1
                    logger.warning("reclasificar.error", error=type(exc).__name__)
            await db.commit()
            logger.info("reclasificar.lote", **dict(cuenta))
    return resumen


async def _simular(fabrica: async_sessionmaker, version: str, resumen: Resumen,
                   ocultos: bool) -> Resumen:
    """Lo mismo, en una transacción de solo lectura: cuenta y no escribe."""
    async with fabrica() as db:
        await db.connection(execution_options={
            "isolation_level": "REPEATABLE READ", "postgresql_readonly": True})
        resumen.solo_lectura = (await db.execute(
            text("SELECT current_setting('transaction_read_only')"))).scalar_one() == "on"
        ids = await _candidatos(db, version, resumen, ocultos)
        if ids:
            filas = (await db.execute(select(File).where(File.id.in_(ids)).order_by(File.id))
                     ).scalars().all()
            pistas = await _pistas(db, {str(PurePosixPath(f.file_path).parent) for f in filas})
            for fila in filas:
                try:
                    nuevo, resultado = await _decision_de_hoy(db, fila, pistas, ocultos)
                except Exception as exc:  # noqa: BLE001
                    resumen.errores += 1
                    logger.warning("reclasificar.error", error=type(exc).__name__)
                    continue
                if nuevo is None:
                    resumen.omitir(resultado)
                    continue
                resumen.revisados += 1
                resumen.contar(resultado)
        await db.rollback()
    return resumen


# ── Deshacer ────────────────────────────────────────────────────────────────────────────────────

async def deshacer(fabrica: async_sessionmaker, *, lote: int = 50,
                   ocultos: bool = False) -> Resumen:
    """Restaura `previo` donde nada cambió desde la reclasificación; si cambió, no toca nada.

    Con `ocultos`, solo lo que hizo `reclasificar(ocultos=True)`."""
    resumen = Resumen()
    con_marca = File.metadata_.has_key(MARCA)
    if ocultos:
        con_marca &= File.metadata_[MARCA]["resultado"].astext == INCOMPATIBLE
    async with fabrica() as db:
        ids = [str(i) for i in (await db.execute(
            select(File.id).where(con_marca).order_by(File.id))).scalars()]

    for inicio in range(0, len(ids), lote):
        async with fabrica() as db:
            for fid in ids[inicio:inicio + lote]:
                try:
                    async with db.begin_nested():
                        await bloquear_archivo(db, fid)
                        fila = (await db.execute(
                            select(File).where(File.id == fid)
                            .execution_options(populate_existing=True))).scalar_one_or_none()
                        meta = dict((fila.metadata_ if fila is not None else None) or {})
                        marca = meta.get(MARCA)
                        if fila is None or not isinstance(marca, dict):
                            resumen.omitir("omitido:sin_marca")
                            continue
                        if not _es_pendiente(fila):
                            resumen.omitir("omitido:ya_no_pendiente")
                            continue
                        claves = (CLAVES_DE_OCULTOS if marca.get("resultado") == INCOMPATIBLE
                                  else CLAVES_RECLASIFICADAS)
                        if estado_de_claves(meta, claves) != marca.get("aplicado"):
                            resumen.omitir("omitido:cambio_posterior")
                            continue
                        previo = marca.get("previo") or {}
                        for clave in claves:
                            meta.pop(clave, None)
                        meta.update(previo.get("valores") or {})
                        meta.pop(MARCA, None)
                        fila.metadata_ = meta
                        await db.flush()
                    resumen.restaurados += 1
                except Exception as exc:  # noqa: BLE001
                    resumen.errores += 1
                    logger.warning("reclasificar.deshacer_error", error=type(exc).__name__)
            await db.commit()
    return resumen
