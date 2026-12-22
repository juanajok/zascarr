"""#1088: consultas acotadas de actividad de lectura, visitas y novedades.

Solo lectura. Cada carrusel resuelve su información en una consulta (o CTE),
sin N+1 y con `LIMIT` explícito. Las series vacías (sin archivos locales) no
entran en los carruseles.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.core.importer_triage import natural_key
from zascarr.models import (
    Creator,
    File,
    Issue,
    IssueCreator,
    ReadingProgress,
    ReadingStatus,
    Series,
    SeriesRecentView,
    series_genres,
)
from zascarr.services.lector import terminado_para_seguir

_NUMERO_SECUENCIAL = re.compile(r"^\d+(?:[.,]\d+)?$")


if TYPE_CHECKING:
    from zascarr.services.lector import DestinoDeNumero


@dataclass(frozen=True)
class ContinuarLeyendo:
    series_id: str
    series_title: str
    issue_id: str
    numero: str
    titulo: str | None
    pagina: int
    total_paginas: int | None
    #: BL-UX4: adónde lleva «Continuar leyendo» (`services.lector.anotar_destinos`); `None` si no
    #: se pudo calcular, y entonces la plantilla enlaza como antes.
    destino: DestinoDeNumero | None = None


@dataclass(frozen=True)
class UltimoLeido:
    series_id: str
    series_title: str
    last_read_at: datetime


@dataclass(frozen=True)
class PorEmpezar:
    series_id: str
    series_title: str
    total_numeros: int


@dataclass(frozen=True)
class RecienIncorporado:
    series_id: str
    series_title: str
    issue_id: str | None
    numero: str | None
    titulo: str | None
    imported_at: datetime
    tipo: str  # "serie_nueva" | "numero_nuevo"


def _es_secuencial(numero: str | None) -> bool:
    return bool(numero and _NUMERO_SECUENCIAL.match(numero))


async def continuar_leyendo(db: AsyncSession, limite: int = 6) -> list[ContinuarLeyendo]:
    """Números en curso o el siguiente tras el último terminado, con archivo local.

    «Terminado» según `terminado_para_seguir` (BL-UX9). La usan el Escaparate y el Inicio.

    Primero acota las series con actividad por `MAX(last_read_at)` (CTE) y solo
    carga los números de esas series; el anual/especial se acepta como
    candidato cuando no hay siguiente regular, sin romper el orden canónico.
    """
    series_act = (select(Issue.series_id.label("series_id"),
                         func.max(ReadingProgress.last_read_at).label("actividad"))
                  .join(ReadingProgress, ReadingProgress.issue_id == Issue.id)
                  .where(ReadingProgress.status.in_(
                      [ReadingStatus.READING, ReadingStatus.COMPLETED]))
                  .group_by(Issue.series_id)
                  .order_by(func.max(ReadingProgress.last_read_at).desc().nulls_last())
                  # Margen: las series sin siguiente número ya no ocupan tarjeta.
                  .limit(limite * 10).subquery())
    filas = (await db.execute(
        select(Issue.series_id, Series.title, Issue.id, Issue.issue_number,
               Issue.title.label("issue_title"), Issue.sort_order, Issue.page_count,
               Issue.metadata_.label("metadata_"),
               ReadingProgress.status, ReadingProgress.current_page,
               series_act.c.actividad)
        .join(Series, Series.id == Issue.series_id)
        .join(series_act, series_act.c.series_id == Issue.series_id)
        .outerjoin(ReadingProgress, ReadingProgress.issue_id == Issue.id)
        .where(Issue.id.in_(select(File.issue_id).where(
            File.issue_id.is_not(None), File.is_missing.is_(False))))
        .order_by(series_act.c.actividad.desc().nulls_last(),
                  Issue.sort_order.asc().nulls_last(),
                  Issue.issue_number)
        .limit(max(limite * 120, 240))
    )).all()
    por_serie: dict[str, list] = {}
    actividad: dict[str, object] = {}
    for fila in filas:
        sid = str(fila.series_id)
        por_serie.setdefault(sid, []).append(fila)
        actividad[sid] = fila.actividad
    resultado: list[ContinuarLeyendo] = []
    # Una serie sin fecha de lectura (datos antiguos) va al final.
    for serie_id in sorted(por_serie, reverse=True, key=lambda x: (
            actividad[x] is not None, actividad[x] or 0)):
        issues = por_serie[serie_id]
        issues.sort(key=lambda f: (f.sort_order is None, f.sort_order or 0.0,
                                   natural_key(f.issue_number or "")))
        terminados = [i for i, f in enumerate(issues) if terminado_para_seguir(
            f.status, f.current_page, f.page_count,
            (f.metadata_ or {}).get("page_count_origen"))]
        elegido = next((f for i, f in enumerate(issues)
                        if f.status is ReadingStatus.READING and i not in terminados), None)
        if elegido is None:
            if not terminados:
                continue
            candidatos = issues[terminados[-1] + 1:]
            elegido = next((f for f in candidatos if _es_secuencial(f.issue_number)), None)
            if elegido is None and candidatos:
                elegido = candidatos[0]
        if elegido is None:
            continue
        resultado.append(ContinuarLeyendo(
            serie_id, elegido.title, str(elegido.id), elegido.issue_number or "",
            elegido.issue_title, int(elegido.current_page or 0), elegido.page_count))
        if len(resultado) >= limite:
            break
    return resultado


async def ultimos_leidos(db: AsyncSession, limite: int = 6) -> list[UltimoLeido]:
    """MAX(last_read_at) por serie, sin duplicar filas."""
    filas = (await db.execute(
        select(Issue.series_id, Series.title, func.max(ReadingProgress.last_read_at))
        .join(Issue, Issue.id == ReadingProgress.issue_id)
        .join(Series, Series.id == Issue.series_id)
        .where(ReadingProgress.last_read_at.is_not(None))
        .group_by(Issue.series_id, Series.title)
        .order_by(func.max(ReadingProgress.last_read_at).desc())
        .limit(limite)
    )).all()
    return [UltimoLeido(str(sid), title, fecha) for sid, title, fecha in filas]


async def por_empezar(db: AsyncSession, limite: int = 6) -> list[PorEmpezar]:
    """Series con archivos y ninguna actividad de lectura."""
    con_archivos = select(File.issue_id).where(File.is_missing.is_(False))
    filas = (await db.execute(
        select(Issue.series_id, Series.title, func.count(func.distinct(Issue.id)))
        .join(Series, Series.id == Issue.series_id)
        .where(Issue.id.in_(con_archivos))
        .where(~Issue.series_id.in_(select(Issue.series_id).join(
            ReadingProgress, ReadingProgress.issue_id == Issue.id).where(
                ReadingProgress.status.in_([ReadingStatus.READING, ReadingStatus.COMPLETED]))))
        .group_by(Issue.series_id, Series.title)
        .order_by(func.count(func.distinct(Issue.id)).desc(), Series.title)
        .limit(limite)
    )).all()
    return [PorEmpezar(str(sid), title, int(total)) for sid, title, total in filas]


async def recien_incorporados(db: AsyncSession, limite: int = 6) -> list[RecienIncorporado]:
    """Primeras incorporaciones: serie nueva o número nuevo real.

    Excluye sustituciones y variantes porque solo cuenta el PRIMER archivo de
    cada Issue (`MIN(imported_at)`) y un Issue solo es «nuevo» si no existía
    material de la serie antes de su primera incorporación.
    """
    primera_serie = (select(File.issue_id, func.min(File.imported_at).label("imported_at"))
                     .where(File.issue_id.is_not(None), File.is_missing.is_(False))
                     .group_by(File.issue_id).subquery())
    min_serie = (select(Issue.series_id, func.min(File.imported_at).label("primera"),
                        func.max(File.imported_at).label("ultima"),
                        func.count(func.distinct(Issue.id)).label("numeros"))
                 .join(File, File.issue_id == Issue.id)
                 .where(File.is_missing.is_(False))
                 .group_by(Issue.series_id).subquery())
    filas = (await db.execute(
        select(Issue.series_id, Series.title, Issue.id, Issue.issue_number,
               Issue.title, primera_serie.c.imported_at, min_serie.c.primera,
               min_serie.c.numeros, min_serie.c.ultima, Issue.created_at)
        .join(primera_serie, primera_serie.c.issue_id == Issue.id)
        .join(Series, Series.id == Issue.series_id)
        .join(min_serie, min_serie.c.series_id == Issue.series_id)
        .order_by(primera_serie.c.imported_at.desc(), Series.title,
                  Issue.sort_order.asc().nulls_last(), Issue.issue_number)
        .limit(limite * 8)
    )).all()
    vistas: set[str] = set()
    resultado: list[RecienIncorporado] = []
    for sid, title, iid, numero, issue_title, importado, primera, numeros, ultima, creado in filas:
        sid = str(sid)
        if sid in vistas:
            continue
        # Sustitución: el Issue ya existía antes de que llegara este archivo y
        # la serie ya tenía material. No es una incorporación nueva.
        if (creado is not None and importado is not None and primera is not None
                and creado < importado and primera < importado):
            continue
        # Una serie con varios números importados en momentos distintos ya existía:
        # su primera incorporación es la base, no una novedad. Un pack nuevo entra
        # con todos los números en el mismo instante y sí es «serie_nueva».
        if importado == primera and numeros > 1 and ultima != primera:
            continue
        vistas.add(sid)
        tipo = "serie_nueva" if importado == primera else "numero_nuevo"
        resultado.append(RecienIncorporado(
            sid, title, str(iid), numero, issue_title, importado, tipo))
        if len(resultado) >= limite:
            break
    return resultado


@dataclass(frozen=True)
class VistaReciente:
    series_id: str
    series_title: str
    last_viewed_at: datetime


@dataclass(frozen=True)
class AutorDestacado:
    creator_id: str
    nombre: str
    total: int


@dataclass(frozen=True)
class Sugerencia:
    series_id: str
    series_title: str
    motivo: str


async def vistos_recientemente(db: AsyncSession, limite: int = 6) -> list[VistaReciente]:
    """Series visitadas, solo con archivos locales, por última visita."""
    filas = (await db.execute(
        select(Series.id, Series.title, SeriesRecentView.last_viewed_at)
        .join(SeriesRecentView, SeriesRecentView.series_id == Series.id)
        .where(Series.id.in_(select(Issue.series_id).join(
            File, File.issue_id == Issue.id).where(File.is_missing.is_(False))))
        .order_by(SeriesRecentView.last_viewed_at.desc())
        .limit(limite)
    )).all()
    return [VistaReciente(str(sid), title, visto) for sid, title, visto in filas]


async def autores_destacados(db: AsyncSession, limite: int = 6) -> list[AutorDestacado]:
    """Autores con más números con archivo local."""
    filas = (await db.execute(
        select(Creator.id, Creator.name, func.count(func.distinct(Issue.id)))
        .join(IssueCreator, IssueCreator.creator_id == Creator.id)
        .join(Issue, Issue.id == IssueCreator.issue_id)
        .where(Issue.id.in_(select(File.issue_id).where(File.is_missing.is_(False))))
        .group_by(Creator.id, Creator.name)
        .order_by(func.count(func.distinct(Issue.id)).desc(), Creator.name)
        .limit(limite)
    )).all()
    return [AutorDestacado(str(cid), nombre, int(total)) for cid, nombre, total in filas]


async def redescubre(db: AsyncSession, limite: int = 4, offset: int = 0) -> list[Sugerencia]:
    """Heurística local determinista: series sin actividad, por título.

    `offset` rota la lista sin escribir nada; el mismo offset da el mismo
    resultado (no hay aleatoriedad).
    """
    con_archivos = select(File.issue_id).where(File.is_missing.is_(False))
    sin_actividad = ~Issue.series_id.in_(select(Issue.series_id).join(
        ReadingProgress, ReadingProgress.issue_id == Issue.id).where(
            ReadingProgress.status.in_([ReadingStatus.READING, ReadingStatus.COMPLETED])))
    filas = (await db.execute(
        select(Series.id, Series.title)
        .join(Issue, Issue.series_id == Series.id)
        .where(Issue.id.in_(con_archivos), sin_actividad)
        .group_by(Series.id, Series.title)
        .order_by(Series.title, Series.id)
        .offset(max(0, offset)).limit(limite)
    )).all()
    return [Sugerencia(str(sid), title, "Por empezar") for sid, title in filas]


@dataclass(frozen=True)
class TradicionConConteo:
    tradition: str
    total: int


async def tradiciones_con_conteo(db: AsyncSession) -> list[TradicionConConteo]:
    """Conteo de series con archivos por tradición (una consulta)."""
    filas = (await db.execute(
        select(Series.tradition, func.count(func.distinct(Series.id)))
        .join(Issue, Issue.series_id == Series.id)
        .where(Issue.id.in_(select(File.issue_id).where(File.is_missing.is_(False))))
        .where(Series.tradition.is_not(None))
        .group_by(Series.tradition)
        .order_by(func.count(func.distinct(Series.id)).desc(), Series.tradition)
    )).all()
    return [TradicionConConteo(str(t.value if hasattr(t, "value") else t), int(n))
            for t, n in filas]


async def redescubre_completo(
        db: AsyncSession, limite: int = 4, offset: int = 0) -> list[Sugerencia]:
    """Sugerencias explicables en una sola CTE: favoritas, casi completas,
    antiguas nunca abiertas y, como relleno, series por empezar."""
    con_archivos = (select(
        Issue.series_id, func.count(func.distinct(Issue.id)).label("con_archivo"))
                    .join(File, File.issue_id == Issue.id)
                    .where(File.is_missing.is_(False))
                    .group_by(Issue.series_id).subquery())
    actividad = (select(Issue.series_id).join(ReadingProgress, ReadingProgress.issue_id == Issue.id)
                 .where(ReadingProgress.status.in_(
                     [ReadingStatus.READING, ReadingStatus.COMPLETED])))
    favoritas = (select(Series.id.label("series_id"), Series.title.label("title"),
                        sa.literal("Favorita").label("motivo"))
                 .join(con_archivos, con_archivos.c.series_id == Series.id)
                 .where(Series.favorite.is_(True), ~Series.id.in_(actividad)))
    casi = (select(Series.id, Series.title, sa.literal("Casi completa"))
            .join(con_archivos, con_archivos.c.series_id == Series.id)
            .where(Series.total_issues.is_not(None))
            .where(con_archivos.c.con_archivo >= Series.total_issues - 2)
            .where(con_archivos.c.con_archivo < Series.total_issues))
    antiguas = (select(Series.id, Series.title, sa.literal("Antigua sin abrir"))
                .join(con_archivos, con_archivos.c.series_id == Series.id)
                .join(Issue, Issue.series_id == Series.id)
                .join(File, File.issue_id == Issue.id)
                .where(~Series.id.in_(actividad))
                .group_by(Series.id, Series.title)
                .having(func.min(File.imported_at) < func.now() - sa.text("interval '365 days'")))
    por_empezar = (select(Series.id, Series.title, sa.literal("Por empezar"))
                   .join(con_archivos, con_archivos.c.series_id == Series.id)
                   .where(~Series.id.in_(actividad)))
    consulta = favoritas.union_all(casi, antiguas, por_empezar).subquery()
    # Una serie puede encajar en varias heurísticas: se queda una sola vez,
    # con el primer motivo por orden estable.
    numeradas = (select(consulta.c.series_id, consulta.c.title, consulta.c.motivo,
                        func.row_number().over(
                            partition_by=consulta.c.series_id,
                            order_by=(consulta.c.motivo, consulta.c.title)).label("rn"))
                 .subquery())
    filas = (await db.execute(
        select(numeradas.c.series_id, numeradas.c.title, numeradas.c.motivo)
        .where(numeradas.c.rn == 1)
        .order_by(numeradas.c.motivo, numeradas.c.title, numeradas.c.series_id)
        .offset(max(0, offset)).limit(limite)
    )).all()
    return [Sugerencia(str(sid), title, str(motivo)) for sid, title, motivo in filas]


async def mas_de_la_serie(db: AsyncSession, series_id, limite: int = 4) -> list[dict]:
    """Otras series del mismo autor o género, con archivos (una consulta)."""
    autores = (select(IssueCreator.creator_id).join(Issue, Issue.id == IssueCreator.issue_id)
               .where(Issue.series_id == series_id))
    generos = (select(series_genres.c.genre_id).where(series_genres.c.series_id == series_id))
    por_autor = (select(Series.id, Series.title, sa.literal("Mismo autor"))
                 .where(Series.id.in_(select(Issue.series_id).join(
                     IssueCreator, IssueCreator.issue_id == Issue.id)
                     .where(IssueCreator.creator_id.in_(autores)))))
    por_genero = (select(Series.id, Series.title, sa.literal("Mismo género"))
                  .where(Series.id.in_(select(series_genres.c.series_id)
                                       .where(series_genres.c.genre_id.in_(generos)))))
    union = por_autor.union_all(por_genero).subquery()
    filas = (await db.execute(
        select(union.c.id, union.c.title, union.c[2])
        .where(union.c.id != series_id)
        .where(union.c.id.in_(select(Issue.series_id).join(
            File, File.issue_id == Issue.id).where(File.is_missing.is_(False))))
        .distinct().limit(limite)
    )).all()
    return [{"series_id": str(i), "title": t, "motivo": str(m)} for i, t, m in filas]
