"""BL-ALIAS1: qué alias activos se convierten en consultas de búsqueda.

Puro: no toca la BD ni la red. El título canónico y los alias activos son
consultas aditivas; el orden solo decide qué alias entran cuando se alcanza el
tope. `MAX_ALIAS_POR_SERIE` es el número de alias, sin contar el título.
"""
from __future__ import annotations

from collections.abc import Iterable

from zascarr.core.matcher import normalize_title

MAX_ALIAS_POR_SERIE = 3


def alias_para_consulta(titulo: str, locales: Iterable[str],
                        importados: Iterable[str]) -> tuple[str, ...]:
    """Los patrones que se preguntarán además del título, con tope y sin repetir.

    Primero los locales activos (son la corrección humana de esta instalación),
    después los importados activos. Los que ya vinieran normalizados no cambian;
    se normaliza por si un llamador entrega texto de un catálogo.
    """
    vistos: set[str] = set()
    salida: list[str] = []
    norm_titulo = normalize_title(titulo or "")
    if norm_titulo:
        vistos.add(norm_titulo)
    for patron in (*locales, *importados):
        norm = normalize_title(patron or "")
        if not norm or norm in vistos:
            continue
        vistos.add(norm)
        salida.append(norm)
        if len(salida) == MAX_ALIAS_POR_SERIE:
            break
    return tuple(salida)
