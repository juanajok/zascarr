"""Herramientas sobre la biblioteca (BL-IA10 §3). Los campos de salida son una lista cerrada."""
from __future__ import annotations

from uuid import UUID

from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.core.matcher import normalize_title
from zascarr.models import ComicTradition, File, Issue, IssueFormat, Publisher, Series
from zascarr.services import coleccion, inicio, resumen
from zascarr.services.series import SeriesService
from zascarr.tools import cursores
from zascarr.tools.contrato import (
    ArgumentosNoValidosError,
    Avisos,
    Entrada,
    NoEncontradoError,
    Salida,
    ToolSpec,
)
from zascarr.tools.saneado import Saneador

HUECOS_POR_PAGINA = 100
_LEER = frozenset({"library:read"})


class Pagina(Entrada):
    limit: int = Field(20, ge=1, le=20)
    cursor: str | None = Field(None, max_length=100)


class BuscarSeries(Pagina):
    q: str = Field(min_length=1, max_length=200)
    tradicion: ComicTradition | None = None
    editorial_id: UUID | None = None


class DetalleSerie(Entrada):
    series_id: UUID
    cursor: str | None = Field(None, max_length=100)


class SinArgumentos(Entrada):
    pass


class SerieBreve(Salida):
    id: str
    titulo: str | None
    anio: int | None
    volumen: int | None
    tradicion: str | None
    editorial: str | None


class SeriesEncontradas(Salida):
    series: list[SerieBreve]
    total: int
    siguiente: str | None


class Detalle(SerieBreve):
    numeros_registrados: int
    estado: str
    faltan: list[int]
    total_faltan: int
    siguiente: str | None


class Numeros(Salida):
    tienes: int
    de: int
    series: int


class Estadisticas(Salida):
    series: int
    series_con_archivos: int
    archivos_registrados: int
    por_revisar: int
    ignorados: int
    numeros: Numeros | None


class Editorial(Salida):
    id: str
    nombre: str | None


class Taxonomia(Salida):
    tradiciones: list[str]
    formatos: list[str]
    editoriales: list[Editorial]
    siguiente: str | None


async def _editoriales(db: AsyncSession, series: list[Series]) -> dict:
    ids = {s.publisher_id for s in series if s.publisher_id}
    if not ids:
        return {}
    return dict((await db.execute(
        select(Publisher.id, Publisher.name).where(Publisher.id.in_(ids)))).all())


def _breve(serie: Series, editoriales: dict, saneador: Saneador) -> dict:
    return {"id": str(serie.id), "titulo": saneador.texto(serie.title), "anio": serie.start_year,
            "volumen": serie.volume,
            "tradicion": str(serie.tradition) if serie.tradition else None,
            "editorial": saneador.texto(editoriales.get(serie.publisher_id))}


async def buscar_series(db: AsyncSession, entrada: BuscarSeries, avisos: Avisos) -> dict:
    # Sin esto el servicio ignora el filtro y devuelve la biblioteca entera.
    # «_» sobrevive a la normalización y en un LIKE es un comodín: hace falta una letra o cifra.
    if not any(c.isalnum() for c in normalize_title(entrada.q)):
        raise ArgumentosNoValidosError
    pagina = cursores.pagina(entrada.cursor)
    series, total = await SeriesService(db).list_series(
        page=pagina, page_size=entrada.limit, search=entrada.q,
        tradition=entrada.tradicion, publisher_id=entrada.editorial_id)
    editoriales = await _editoriales(db, series)
    saneador = Saneador(avisos)
    avisos.truncated = pagina * entrada.limit < total
    return {"series": [_breve(s, editoriales, saneador) for s in series], "total": total,
            "siguiente": cursores.siguiente(pagina, avisos.truncated)}


async def detalle_serie(db: AsyncSession, entrada: DetalleSerie, avisos: Avisos) -> dict:
    pagina = cursores.pagina(entrada.cursor)
    serie = await db.get(Series, entrada.series_id)
    if serie is None:
        raise NoEncontradoError
    estado = await coleccion.estado_de_coleccion(db, serie)
    editoriales = await _editoriales(db, [serie])
    registrados = (await db.execute(
        select(func.count(func.distinct(Issue.id)))
        .join(File, File.issue_id == Issue.id)
        .where(Issue.series_id == serie.id, File.is_missing.is_(False)))).scalar()
    faltan = list(estado.faltantes)
    desde = (pagina - 1) * HUECOS_POR_PAGINA
    avisos.truncated = desde + HUECOS_POR_PAGINA < len(faltan)
    return {**_breve(serie, editoriales, Saneador(avisos)),
            "numeros_registrados": registrados or 0, "estado": estado.tipo,
            "faltan": faltan[desde:desde + HUECOS_POR_PAGINA], "total_faltan": len(faltan),
            "siguiente": cursores.siguiente(pagina, avisos.truncated)}


async def estadisticas_biblioteca(db: AsyncSession, _entrada: SinArgumentos,
                                  _avisos: Avisos) -> dict:
    cifras = await resumen.resumen_biblioteca(db)
    desglose = await inicio.desglose_registrados(db)
    completitud = cifras.completitud
    return {"series": cifras.total_series, "series_con_archivos": cifras.series_con_archivos,
            "archivos_registrados": cifras.archivos_registrados,
            "por_revisar": desglose.por_revisar, "ignorados": desglose.descartados,
            "numeros": {"tienes": completitud.tienes, "de": completitud.de,
                        "series": completitud.series} if completitud else None}


async def taxonomia(db: AsyncSession, entrada: Pagina, avisos: Avisos) -> dict:
    pagina = cursores.pagina(entrada.cursor)
    # Una de más, para saber si hay siguiente sin contar.
    filas = (await db.execute(
        select(Publisher.id, Publisher.name).order_by(Publisher.name, Publisher.id)
        .offset((pagina - 1) * entrada.limit).limit(entrada.limit + 1))).all()
    avisos.truncated = len(filas) > entrada.limit
    saneador = Saneador(avisos)
    return {"tradiciones": [t.value for t in ComicTradition],
            "formatos": [f.value for f in IssueFormat],
            "editoriales": [{"id": str(i), "nombre": saneador.texto(n)}
                            for i, n in filas[:entrada.limit]],
            "siguiente": cursores.siguiente(pagina, avisos.truncated)}


HERRAMIENTAS = (
    ToolSpec(name="buscar_series", title="Buscar series",
             description="Busca series de la biblioteca por título.",
             input_model=BuscarSeries, output_model=SeriesEncontradas,
             scopes=_LEER, handler=buscar_series),
    ToolSpec(name="detalle_serie", title="Detalle de una serie",
             description="Datos de una serie, por su identificador, y los números que le faltan.",
             input_model=DetalleSerie, output_model=Detalle,
             scopes=_LEER, max_results=HUECOS_POR_PAGINA, handler=detalle_serie),
    ToolSpec(name="estadisticas_biblioteca", title="Estadísticas de la biblioteca",
             description="Recuentos generales de la biblioteca.",
             input_model=SinArgumentos,
             output_model=Estadisticas, scopes=_LEER, handler=estadisticas_biblioteca),
    ToolSpec(name="taxonomia", title="Editoriales y tradiciones",
             description="Los valores con los que se clasifican las series de la biblioteca.",
             input_model=Pagina, output_model=Taxonomia,
             scopes=_LEER, handler=taxonomia),
)
