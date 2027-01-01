"""
Resumen de la biblioteca (V4): las cifras del Inicio, en un único sitio.

Hasta V3 estas consultas vivían dentro del router `web/dashboard.py` (V4a las extrajo SIN cambiar
ninguna cifra). V4b corrige lo que esas cifras afirmaban de más:

- «Completitud» dividía los números que HAY (de cualquier serie) entre la suma del catálogo de
  TODAS las fuentes: mezclaba unidades (grapas de Comic Vine, capítulos de AniList, «números» de
  Tebeosfera) y series sin catálogo. Ahora solo cuentan las series cuyo recuento está acreditado
  como de grapas (`UNIDAD_DE_GRAPA`), y si no hay ninguna NO hay cifra (`completitud is None`),
  no «0 %».
- «Números pendientes» = 0 podía significar «colección completa» o «no sé calcularlo». Ahora se
  acompaña de cuántas series se pudieron calcular y cuántas no.

Nota de modelo: `File` NO tiene `series_id`; la relación es File → Issue → Series.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.models import File, Issue, Series, SeriesKind
from zascarr.services.numeros_fuente import contar
from zascarr.services.series import (
    UNIDAD_DE_GRAPA,
    numeros_poseidos_por_serie,
)

# Cuántas series muestra «Últimas actualizaciones»: una fila de seis a todo el ancho o dos de tres
# a media fila (plantilla P1 del Inicio, docs/design/plantillas-de-pagina.md).
ULTIMAS_SERIES = 6


@dataclass(frozen=True)
class Completitud:
    """Cobertura SOLO de las series con recuento de grapas acreditado."""
    tienes: int
    de: int
    series: int

    @property
    def porcentaje(self) -> int:
        return round(self.tienes / self.de * 100)


@dataclass(frozen=True)
class ResumenBiblioteca:
    total_series: int
    series_con_archivos: int
    # Ficheros registrados y disponibles (no marcados como desaparecidos): lo que ZascArr tiene
    # anotado, NO una lectura del disco.
    archivos_registrados: int
    # Series cuyo catálogo permite contar huecos (recuento de grapas) y las que no.
    series_con_recuento: int
    huecos_pendientes: int
    completitud: Completitud | None
    ultimas_series: tuple[Series, ...]
    #: Series con la decisión explícita «no la voy a completar» (BL-WK2, #340).
    series_no_completar: int = 0

    @property
    def series_sin_recuento(self) -> int:
        return self.total_series - self.series_con_recuento - self.series_no_completar


async def resumen_biblioteca(db: AsyncSession) -> ResumenBiblioteca:
    """Las cifras del Inicio. Solo lee; no hace `commit`."""
    total_series = (await db.execute(select(func.count(Series.id)))).scalar() or 0

    # B7 (revisión de PR, 2026-09-26): un File con is_missing=True ya no
    # cuenta como "lo tienes" — sin este filtro, borrar un tebeo a mano
    # del disco no bajaba ni el contador de completitud ni "series con
    # archivos", contradiciendo lo que B7 promete en el badge de la fila.
    series_con_archivos = (await db.execute(
        select(func.count(func.distinct(Issue.series_id)))
        .join(File, File.issue_id == Issue.id)
        .where(File.is_missing.is_(False))
    )).scalar() or 0

    archivos_registrados = (await db.execute(
        select(func.count()).select_from(File).where(File.is_missing.is_(False))
    )).scalar() or 0

    # Huecos pendientes: UNA consulta para todas las series (no una query por
    # serie), luego se agrega en Python reusando la misma función pura
    # (`contar`, BL-NUM1) que usa la ficha de serie. La posesión sale del
    # DISCO (archivo disponible) y del formato, NO de `sort_order` — que ningún
    # código de main escribe y hacía que el contador sumara el catálogo entero.
    # Solo entran las series cuyo `total_issues` está acreditado como recuento
    # de grapas (ver `UNIDAD_DE_GRAPA`): sumar capítulos de AniList o "números"
    # de Tebeosfera con grapas sería mezclar unidades.
    series_totales = (await db.execute(
        select(Series.id, Series.total_issues, Series.metadata_source, Series.metadata_,
               Series.kind, Series.comic_vine_id, Series.locked_fields)
    )).all()

    poseidos_por_serie = await numeros_poseidos_por_serie(db)

    huecos_pendientes = 0
    series_con_recuento = 0
    numeros_con_recuento = 0
    series_no_completar = 0
    for fila in series_totales:
        # Los dobles de prueba antiguos devuelven 3 columnas (sin metadata).
        series_id, total, fuente = tuple(fila)[:3]
        metadata = tuple(fila)[3] if len(tuple(fila)) > 3 else None
        kind = tuple(fila)[4] if len(tuple(fila)) > 4 else None
        cv_id, protegidos = tuple(fila)[5:7] if len(tuple(fila)) > 6 else (None, None)
        if kind == SeriesKind.ONE_SHOT:
            continue                    # #1027: no suma números ni huecos de grapa
        if isinstance(metadata, dict) and (metadata.get("coleccion") or {}).get("no_completar"):
            series_no_completar += 1
            continue
        if fuente not in UNIDAD_DE_GRAPA or not total:
            continue
        cuenta = contar(total, poseidos_por_serie.get(series_id, set()), metadata=metadata,
                        comic_vine_id=cv_id, protegidos=protegidos)
        if cuenta.otra_edicion:
            continue                    # la ficha dice «No sabemos cuáles faltan»
        series_con_recuento += 1
        numeros_con_recuento += cuenta.total
        huecos_pendientes += len(cuenta.faltantes)

    completitud = None
    if numeros_con_recuento:
        completitud = Completitud(
            tienes=numeros_con_recuento - huecos_pendientes,
            de=numeros_con_recuento,
            series=series_con_recuento,
        )

    # Últimas series actualizadas: subconsulta con max(imported_at) por serie.
    last_import = (
        select(Issue.series_id.label("series_id"), func.max(File.imported_at).label("ultimo"))
        .join(File, File.issue_id == Issue.id)
        .where(File.is_missing.is_(False))
        .group_by(Issue.series_id)
        .subquery()
    )
    ultimas_series = (await db.execute(
        select(Series)
        .join(last_import, last_import.c.series_id == Series.id)
        .order_by(last_import.c.ultimo.desc())
        .limit(ULTIMAS_SERIES)
    )).scalars().all()

    return ResumenBiblioteca(
        total_series=total_series,
        series_con_archivos=series_con_archivos,
        archivos_registrados=archivos_registrados,
        series_con_recuento=series_con_recuento,
        huecos_pendientes=huecos_pendientes,
        completitud=completitud,
        ultimas_series=tuple(ultimas_series),
        series_no_completar=series_no_completar,
    )
