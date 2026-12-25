"""BL-INT12, fase 2: los títulos de los pendientes que no están entre las series de la biblioteca.

Contrato en `docs/design/especificacion-BL-INT12-fase2.md`. **Solo lectura**: no consulta fuentes,
no mira el disco y no decide nada. Los pendientes y sus carpetas salen de `RevisionCarpetas`, y si
una serie ya existe lo dice el matcher (`SeriesMatcher.find_series`): aquí no hay otra definición
de ninguna de las dos cosas.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.core.carpetas import RutaDividida, analizar_carpeta, dividir_ruta
from zascarr.core.matcher import FUZZY_THRESHOLD, SeriesHit, SeriesMatcher, normalize_title
from zascarr.services.revision_carpetas import ArchivoPendiente, RevisionCarpetas

#: R3: por debajo, el título solo se cuenta.
MIN_ARCHIVOS = 3
#: R10: títulos que se comparan con la biblioteca (una o dos consultas cada uno) y filas por página.
MAX_TITULOS = 200
POR_PAGINA = 50

Estado = Literal["falta", "parecida", "ya_la_tienes"]


@dataclass(frozen=True)
class CarpetaDelTitulo:
    clave: str
    n: int
    #: Todos los pendientes de esa carpeta, también los de otros títulos.
    n_carpeta: int


@dataclass(frozen=True)
class TituloPendiente:
    titulo: str
    n: int
    carpetas: tuple[CarpetaDelTitulo, ...]
    estado: Estado = "falta"
    #: Con `ya_la_tienes`, las series con ese título; con `parecida`, solo la más parecida.
    series: tuple[SeriesHit, ...] = ()


@dataclass(frozen=True)
class SeriesQueFaltan:
    filas: tuple[TituloPendiente, ...] = ()
    ya_las_tienes: tuple[TituloPendiente, ...] = ()
    total: int = 0
    desplazamiento: int = 0
    anterior: int | None = None
    siguiente: int | None = None
    pendientes: int = 0
    #: Títulos con menos de `MIN_ARCHIVOS` y archivos sin título legible (R11).
    titulos_menores: int = 0
    sin_titulo: int = 0
    #: `MAX_TITULOS` si se quedaron títulos sin mirar (R10); si no, `None`.
    tope: int | None = None


@dataclass
class _Acumulado:
    formas: Counter[str] = field(default_factory=Counter)
    carpetas: Counter[str] = field(default_factory=Counter)


def _titulo_de(a: ArchivoPendiente, div: RutaDividida) -> str:
    """R2: el del nombre del archivo o, si no dice ninguno o son solo cifras, el de la carpeta."""
    if a.titulo_norm and not a.titulo_norm.isdigit():
        return a.titulo
    return analizar_carpeta(div.contextual).titulo if div.contextual else ""


def agrupar(archivos: Iterable[ArchivoPendiente]) -> tuple[list[TituloPendiente], int]:
    """Los pendientes sin serie sugerida, por título, y cuántos no tienen título legible."""
    grupos: dict[str, _Acumulado] = defaultdict(_Acumulado)
    por_carpeta: Counter[str] = Counter()
    sin_titulo = 0
    for a in archivos:
        div = dividir_ruta(a.carpetas)
        por_carpeta[div.clave] += 1
        if not a.sin_serie:
            continue
        titulo = _titulo_de(a, div)
        norma = normalize_title(titulo)
        if not norma:
            sin_titulo += 1
            continue
        grupos[norma].formas[titulo] += 1
        grupos[norma].carpetas[div.clave] += 1
    titulos = [
        (norma, TituloPendiente(
            # Como `RevisionCarpetas._patron`: la forma más repetida y, si empatan, la menor.
            titulo=min(g.formas, key=lambda t: (-g.formas[t], t)),
            n=sum(g.carpetas.values()),
            carpetas=tuple(CarpetaDelTitulo(c, n, por_carpeta[c])
                           for c, n in sorted(g.carpetas.items(), key=lambda x: (-x[1], x[0]))),
        ))
        for norma, g in grupos.items()
    ]
    titulos.sort(key=lambda x: (-x[1].n, x[0]))
    return [t for _, t in titulos], sin_titulo


async def _comparar(matcher: SeriesMatcher, t: TituloPendiente) -> TituloPendiente:
    """R4 a R6: qué dice el matcher de ese título."""
    series = await matcher.find_series(t.titulo)
    iguales = tuple(s for s in series if s.score >= 1)
    if iguales:
        return TituloPendiente(t.titulo, t.n, t.carpetas, "ya_la_tienes", iguales)
    parecidas = [s for s in series if s.score >= FUZZY_THRESHOLD]
    if parecidas:
        mejor = max(parecidas, key=lambda s: s.score)
        return TituloPendiente(t.titulo, t.n, t.carpetas, "parecida", (mejor,))
    return t


async def series_que_faltan(db: AsyncSession, desplazamiento: int = 0) -> SeriesQueFaltan:
    archivos = await RevisionCarpetas(db).pendientes()
    titulos, sin_titulo = agrupar(archivos)
    con_suficientes = [t for t in titulos if t.n >= MIN_ARCHIVOS]
    matcher = SeriesMatcher(db)
    comparados = [await _comparar(matcher, t) for t in con_suficientes[:MAX_TITULOS]]
    faltan = [t for t in comparados if t.estado != "ya_la_tienes"]
    # La lista se acorta al trabajarla: una página que ya no existe lleva a la última.
    ultima = max(len(faltan) - 1, 0) // POR_PAGINA * POR_PAGINA
    inicio = min(max(desplazamiento, 0) // POR_PAGINA * POR_PAGINA, ultima)
    return SeriesQueFaltan(
        filas=tuple(faltan[inicio:inicio + POR_PAGINA]),
        ya_las_tienes=tuple(t for t in comparados if t.estado == "ya_la_tienes"),
        total=len(faltan),
        desplazamiento=inicio,
        anterior=inicio - POR_PAGINA if inicio else None,
        siguiente=inicio + POR_PAGINA if inicio + POR_PAGINA < len(faltan) else None,
        pendientes=sum(1 for a in archivos if a.sin_serie),
        titulos_menores=len(titulos) - len(con_suficientes),
        sin_titulo=sin_titulo,
        tope=MAX_TITULOS if len(con_suficientes) > MAX_TITULOS else None,
    )
