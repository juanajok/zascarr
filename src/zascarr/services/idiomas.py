"""Selección de idiomas sin inventar el dato cuando no consta."""
from __future__ import annotations

from sqlalchemy import func, or_

IDIOMAS = (("es", "Español"), ("en", "Inglés"), ("fr", "Francés"),
           ("ja", "Japonés"), ("it", "Italiano"), ("pt", "Portugués"),
           ("de", "Alemán"))
_ALIAS = {"spanish": "es", "español": "es", "espanol": "es",
          "english": "en", "french": "fr", "japanese": "ja",
          "italian": "it", "portuguese": "pt", "german": "de"}


def coincide_idioma(valor: str | None, elegido: str) -> bool:
    """El idioma desconocido se conserva junto con las coincidencias."""
    normalizado = (valor or "").strip().lower()
    return (not elegido or not normalizado
            or _ALIAS.get(normalizado, normalizado) == elegido.strip().lower())


def condicion_idioma(columna, elegido: str):
    """Condición SQL equivalente, antes de contar y paginar."""
    normalizado = func.lower(func.trim(columna))
    return or_(columna.is_(None), normalizado == "", normalizado == elegido.strip().lower())
