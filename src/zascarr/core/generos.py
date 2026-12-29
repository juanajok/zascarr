"""U43: etiquetas y alias de los géneros que llegan de las fuentes.

La tabla `genres` guarda el nombre de la fuente en `name` y, en las filas
semilla, su traducción en `name_es`. Las fuentes también crean filas nuevas
con nombres como «Sci-Fi», «Action» o «Psychological». Este módulo es el único
sitio que conoce las equivalencias: la ficha las usa para mostrar y el filtro
para buscar, sin reescribir filas ni inventar taxonomía.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from zascarr.core.matcher import normalize_title


@dataclass(frozen=True)
class _Grupo:
    etiqueta: str
    alias: tuple[str, ...]


def _normalizar(texto: str | None) -> str:
    """Misma normalización que el título, pero con guion bajo como espacio.

    `f_title_norm()` en PostgreSQL también convierte el guion bajo en espacio;
    el espejo de Python conserva el `_` en `normalize_title()`. Sin este paso,
    el patrón de SQL y el nombre canónico no se reconocerían.
    """
    return normalize_title(texto or "").replace("_", " ").strip()


_GRUPOS: tuple[_Grupo, ...] = (
    _Grupo("Superhéroes", ("superhero", "superheroes", "super heroes", "superhéroes",
                           "superhéroe", "superheroico", "superheroicos")),
    _Grupo("Ciencia ficción", ("sci_fi", "sci fi", "sci-fi", "science fiction",
                               "ciencia ficcion", "ciencia-ficcion")),
    _Grupo("Fantasía", ("fantasy", "fantasia", "fantasía")),
    _Grupo("Terror", ("horror", "terror")),
    _Grupo("Crimen / Noir", ("crime_noir", "crime noir", "crime", "noir", "crimen",
                              "crimen noir", "crimen / noir")),
    _Grupo("Misterio", ("mystery", "misterio")),
    _Grupo("Humor", ("humor", "comedy", "comedia")),
    _Grupo("Aventura", ("adventure", "aventura")),
    _Grupo("Acción", ("action", "accion")),
    _Grupo("Psicológico", ("psychological", "psicologico")),
    _Grupo("Histórico", ("historical", "historico")),
    _Grupo("Costumbrista", ("slice_of_life", "slice of life", "costumbrista")),
    _Grupo("Underground / Alternativo", ("underground", "alternativo",
                                         "underground alternativo")),
    _Grupo("Autobiográfico", ("autobiographical", "autobiografico")),
    _Grupo("Deportivo", ("sports", "sport", "deportivo")),
    _Grupo("Mecha", ("mecha",)),
    _Grupo("Drama", ("drama",)),
    _Grupo("Romance", ("romance", "romántico", "romantico")),
    _Grupo("Thriller", ("thriller", "suspense", "suspenso")),
    _Grupo("Sobrenatural", ("supernatural", "sobrenatural")),
)


def etiqueta_genero(nombre: str | None, name_es: str | None = None) -> str:
    """La etiqueta visible de un género; nunca inventa un nombre si no lo conoce."""
    if name_es and name_es.strip():
        return name_es.strip()
    original = (nombre or "").strip()
    if not original:
        return ""
    normal = _normalizar(original)
    for grupo in _GRUPOS:
        if normal == _normalizar(grupo.etiqueta):
            return grupo.etiqueta
        if any(normal == _normalizar(alias) for alias in grupo.alias):
            return grupo.etiqueta
    return original


def etiquetas_de_generos(generos: Iterable[object]) -> str:
    """Etiquetas visibles de una serie, sin repetir, en el orden de la relación."""
    etiquetas: list[str] = []
    vistas: set[str] = set()
    for genero in generos:
        etiqueta = etiqueta_genero(getattr(genero, "name", None),
                                    getattr(genero, "name_es", None))
        clave = _normalizar(etiqueta)
        if etiqueta and clave not in vistas:
            vistas.add(clave)
            etiquetas.append(etiqueta)
    return ", ".join(etiquetas)


def patrones_de_genero(texto: str) -> tuple[str, ...]:
    """Términos normalizados que puede usar el filtro para un texto de género.

    Incluye el texto tal cual (el comportamiento de U36) y, si coincide con
    una etiqueta o un alias conocido, todas las formas de ese grupo. «Ciencia
    ficción» busca también «Sci-Fi», «sci_fi» y «Science Fiction»; «Terror»
    busca también «horror». Las mayúsculas, tildes y signos no cuentan.
    """
    consulta = _normalizar(texto)
    if not consulta:
        return ()
    patrones = {consulta}
    for grupo in _GRUPOS:
        etiqueta = _normalizar(grupo.etiqueta)
        alias = {_normalizar(a) for a in grupo.alias}
        if consulta in etiqueta or any(consulta in a for a in alias):
            patrones.add(etiqueta)
            patrones.update(alias)
    return tuple(sorted(patrones))
