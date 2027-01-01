"""BL-GRAF1: qué otras series tuyas tienen que ver con una, y por qué. Solo lectura y sin IA.

Las relaciones salen de lo registrado (sagas, autores y personajes de los números). El género solo
rellena: une series que no tienen nada más en común.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, literal, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.models import (
    Character,
    Creator,
    CreatorRole,
    File,
    Genre,
    Issue,
    IssueCreator,
    Series,
    StoryArc,
    StoryArcIssue,
    issue_characters,
    series_genres,
)

MAX_SERIES, MIN_SERIES, MAX_NOMBRES, MAX_HILOS = 8, 4, 2, 6
SAGA, AUTOR, PERSONAJE, GENERO = range(4)       # de la relación más fuerte a la más débil
_ROTULOS = {SAGA: ("Saga", "Sagas"), AUTOR: ("Autor", "Autores"),
            PERSONAJE: ("Personaje", "Personajes"), GENERO: ("Género", "Géneros")}
_FILTROS = {AUTOR: "author_id", PERSONAJE: "character_id"}
#: Un rotulista o un traductor comunes no relacionan dos obras para quien lee (D-2).
_FIRMAN = (CreatorRole.WRITER, CreatorRole.PENCILER)


@dataclass(frozen=True)
class SerieRelacionada:
    id: str
    titulo: str
    razones: tuple[str, ...]


@dataclass(frozen=True)
class Hilo:
    """Un autor o personaje que comparten varias series: enlaza a la Biblioteca filtrada."""
    nombre: str
    enlace: str


@dataclass(frozen=True)
class Relacionadas:
    series: tuple[SerieRelacionada, ...] = ()
    hilos: tuple[Hilo, ...] = ()


def _razon(tipo: int, nombres: list[str]) -> str:
    visibles, resto = nombres[:MAX_NOMBRES], len(nombres) - MAX_NOMBRES
    return (f"{_ROTULOS[tipo][len(nombres) > 1]}: {', '.join(visibles)}"
            + (f" y {resto} más" if resto > 0 else ""))


def _consulta(series_id):
    def _comparten(tipo, entidad, nombre, serie, desde, columna):
        """Pares (serie, entidad) de las demás series que tienen una entidad de esta."""
        de_esta = desde(select(columna)).where(serie == series_id)
        return (desde(select(serie.label("serie"), literal(tipo).label("tipo"),
                             entidad.id.label("entidad"), nombre.label("nombre")))
                .join(entidad, entidad.id == columna)
                .where(columna.in_(de_esta), serie != series_id).distinct())

    def _sagas(q):
        return q.select_from(Issue).join(StoryArcIssue, StoryArcIssue.issue_id == Issue.id)

    def _autores(q):
        return (q.select_from(Issue).join(IssueCreator, IssueCreator.issue_id == Issue.id)
                .where(IssueCreator.role.in_(_FIRMAN)))

    def _personajes(q):
        return q.select_from(Issue).join(
            issue_characters, issue_characters.c.issue_id == Issue.id)

    def _generos(q):
        return q.select_from(series_genres)

    pares = union_all(
        _comparten(SAGA, StoryArc, StoryArc.title, Issue.series_id, _sagas,
                   StoryArcIssue.story_arc_id),
        _comparten(AUTOR, Creator, Creator.name, Issue.series_id, _autores,
                   IssueCreator.creator_id),
        _comparten(PERSONAJE, Character, Character.name, Issue.series_id, _personajes,
                   issue_characters.c.character_id),
        _comparten(GENERO, Genre, func.coalesce(Genre.name_es, Genre.name),
                   series_genres.c.series_id, _generos, series_genres.c.genre_id),
    ).subquery("pares")
    con_archivo = (select(Issue.series_id).join(File, File.issue_id == Issue.id)
                   .where(File.is_missing.is_(False)))
    return (select(Series.id, Series.title, pares.c.tipo, pares.c.entidad, pares.c.nombre)
            .join(pares, pares.c.serie == Series.id)
            .where(Series.id.in_(con_archivo))
            .order_by(pares.c.tipo, pares.c.nombre, pares.c.entidad))


async def relacionadas(db: AsyncSession, series_id) -> Relacionadas:
    """Las series relacionadas y los hilos de los que tirar, en una consulta."""
    titulos: dict[str, str] = {}
    nombres: dict[str, dict[int, list[str]]] = {}
    compartidas: dict[tuple[int, str], set[str]] = {}
    nombre_de: dict[tuple[int, str], str] = {}
    for serie, titulo, tipo, entidad, nombre in (await db.execute(_consulta(series_id))).all():
        serie, clave = str(serie), (tipo, str(entidad))
        titulos[serie], nombre_de[clave] = titulo, nombre
        nombres.setdefault(serie, {}).setdefault(tipo, []).append(nombre)
        compartidas.setdefault(clave, set()).add(serie)

    def _orden(serie: str):
        por_tipo = nombres[serie]
        concretas = sum(len(n) for t, n in por_tipo.items() if t != GENERO)
        cuantas = concretas or len(por_tipo[GENERO])
        return min(por_tipo), -cuantas, titulos[serie].casefold(), serie

    ordenadas = sorted(titulos, key=_orden)
    fuertes = [s for s in ordenadas if min(nombres[s]) != GENERO][:MAX_SERIES]
    hueco = max(0, MIN_SERIES - len(fuertes))
    relleno = [s for s in ordenadas if min(nombres[s]) == GENERO][:hueco]
    elegidas = tuple(
        SerieRelacionada(s, titulos[s], tuple(
            _razon(t, n) for t, n in sorted(nombres[s].items())
            if t != GENERO or len(nombres[s]) == 1))
        for s in fuertes + relleno)
    hilos = sorted((c for c, series in compartidas.items() if c[0] in _FILTROS and len(series) > 1),
                   key=lambda c: (c[0], -len(compartidas[c]), nombre_de[c].casefold(), c[1]))
    return Relacionadas(elegidas, tuple(
        Hilo(nombre_de[c], f"/ui/biblioteca?modo=gestion&{_FILTROS[c[0]]}={c[1]}")
        for c in hilos[:MAX_HILOS]))
