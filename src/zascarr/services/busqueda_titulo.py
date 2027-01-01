"""U49: una sola regla para buscar series por lo que el coleccionista recuerda del título."""
from __future__ import annotations

import re

from sqlalchemy import ColumnElement, and_, or_

from zascarr.core.matcher import normalize_title
from zascarr.models import Series

_ANIO = re.compile(r"(?:19|20)\d{2}")


def condicion_de_titulo(texto: str | None) -> ColumnElement[bool] | None:
    """Series cuyo título contiene todas las palabras, en cualquier orden.

    Sin tildes ni mayúsculas (`title_norm`) y admitiendo trozos de palabra. Un año vale si está
    en el título o es el de inicio. Un texto en blanco no filtra (`None`); uno hecho solo de
    signos se busca tal cual, porque normalizado queda vacío y devolvería toda la biblioteca.
    """
    texto = (texto or "").strip()
    if not texto:
        return None
    palabras = normalize_title(texto).split()
    # `_` cuenta como letra para `normalize_title`, pero no es una palabra que se recuerde.
    if not any(c.isalnum() for p in palabras for c in p):
        return Series.title.icontains(texto, autoescape=True)
    condiciones: list[ColumnElement[bool]] = []
    for palabra in palabras:
        en_titulo = Series.title_norm.contains(palabra, autoescape=True)
        condiciones.append(or_(en_titulo, Series.start_year == int(palabra))
                           if _ANIO.fullmatch(palabra) else en_titulo)
    return and_(*condiciones)
