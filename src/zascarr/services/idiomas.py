"""Idiomas: selección de catálogo y lo que un release declara.

La selección de catálogo (Biblioteca, Deseados, Descubrir) conserva los
resultados sin idioma, según el contrato de `idioma-busquedas`. El idioma de
descarga de un deseo es otra cosa: no se adivina del contenido, solo se
reconoce el que un release declara en un grupo del nombre (`[ESP]`). Lo que no
declara queda como «sin declarar» y se decide a mano.
"""
from __future__ import annotations

import re
import unicodedata

from sqlalchemy import func, or_

#: Nombres de los idiomas que ya usaba la Biblioteca y el selector de catálogo.
IDIOMAS = (("es", "Español"), ("en", "Inglés"), ("fr", "Francés"),
           ("ja", "Japonés"), ("it", "Italiano"), ("pt", "Portugués"),
           ("de", "Alemán"))
ETIQUETAS_IDIOMA: dict[str, str] = {
    "es": "Español", "en": "Inglés", "fr": "Francés", "ja": "Japonés",
    "it": "Italiano", "pt": "Portugués", "de": "Alemán", "ca": "Catalán",
    "eu": "Euskera", "gl": "Gallego", "nl": "Neerlandés", "ru": "Ruso",
    "ar": "Árabe", "ko": "Coreano", "zh": "Chino",
}
#: Opciones del selector de idioma de descarga. El valor vacío = cualquier idioma.
OPCIONES_IDIOMA: tuple[tuple[str, str], ...] = (
    ("", "Cualquier idioma"),
    ("es", "Español"), ("en", "Inglés"), ("fr", "Francés"), ("ja", "Japonés"),
    ("it", "Italiano"), ("pt", "Portugués"), ("de", "Alemán"),
    ("ca", "Catalán"), ("eu", "Euskera"), ("gl", "Gallego"),
    ("nl", "Neerlandés"), ("ru", "Ruso"), ("ar", "Árabe"),
    ("ko", "Coreano"), ("zh", "Chino"),
)

_ALIAS: dict[str, str] = {
    "es": "es", "esp": "es", "spa": "es", "spanish": "es", "espanol": "es",
    "español": "es", "castellano": "es", "latino": "es", "espanola": "es",
    "española": "es",
    "en": "en", "eng": "en", "english": "en", "ingles": "en", "inglés": "en",
    "fr": "fr", "fre": "fr", "fra": "fr", "french": "fr", "frances": "fr",
    "francés": "fr", "francais": "fr",
    "ja": "ja", "jpn": "ja", "japanese": "ja", "japones": "ja", "japonés": "ja",
    "it": "it", "ita": "it", "italian": "it", "italiano": "it",
    "pt": "pt", "por": "pt", "portuguese": "pt", "portugues": "pt",
    "portugués": "pt",
    "de": "de", "ger": "de", "deu": "de", "german": "de", "aleman": "de",
    "alemán": "de",
    "ca": "ca", "catalan": "ca", "catalán": "ca",
    "eu": "eu", "euskera": "eu", "vasc": "eu", "vasco": "eu",
    "gl": "gl", "gallego": "gl", "galician": "gl",
    "nl": "nl", "dutch": "nl", "neerlandes": "nl", "neerlandés": "nl",
    "ru": "ru", "rus": "ru", "russian": "ru", "ruso": "ru",
    "ar": "ar", "ara": "ar", "arabic": "ar", "arabe": "ar", "árabe": "ar",
    "ko": "ko", "kor": "ko", "korean": "ko", "coreano": "ko",
    "zh": "zh", "chi": "zh", "zho": "zh", "chinese": "zh", "chino": "zh",
}
_GRUPO = re.compile(r"\[([^\]]+)\]|\(([^)]+)\)|\{([^}]+)\}")
_NO_IDIOMA = {"sub", "subs", "subtitulado", "subtitulada", "vose", "vos"}


def _normalizar(texto: str) -> str:
    sin_acentos = "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return sin_acentos.casefold().strip()


def coincide_idioma(valor: str | None, elegido: str) -> bool:
    """El idioma desconocido se conserva junto con las coincidencias."""
    normalizado = (valor or "").strip().lower()
    return (not elegido or not normalizado
            or _ALIAS.get(normalizado, normalizado) == elegido.strip().lower())


def condicion_idioma(columna, elegido: str):
    """Condición SQL equivalente, antes de contar y paginar."""
    normalizado = func.lower(func.trim(columna))
    return or_(columna.is_(None), normalizado == "", normalizado == elegido.strip().lower())


def idioma_canonico(valor: str | None) -> str | None:
    """Código ISO corto si el valor es un idioma conocido; None si no."""
    if not valor:
        return None
    texto = str(valor).strip().lower().replace("_", "-")
    if texto in _ALIAS:
        return _ALIAS[texto]
    base = texto.split("-", 1)[0]
    return _ALIAS.get(base)


def idioma_declarado(titulo: str) -> str | None:
    """Idioma que el nombre del release declara dentro de un grupo, o None.

    Varios grupos con el mismo idioma valen; dos idiomas distintos en los grupos
    son ambiguos y no se decide. Un grupo de subtítulos (`VOSE`, `Sub Esp`) no
    cuenta: no declara el idioma del tebeo.
    """
    encontrados: set[str] = set()
    for coincidencia in _GRUPO.finditer(titulo or ""):
        grupo = next(g for g in coincidencia.groups() if g is not None)
        tokens = [t for t in re.split(r"[^0-9a-z]+", _normalizar(grupo)) if t]
        if any(t in _NO_IDIOMA for t in tokens):
            continue
        for token in tokens:
            codigo = _ALIAS.get(token)
            if codigo:
                encontrados.add(codigo)
    return next(iter(encontrados)) if len(encontrados) == 1 else None


def etiqueta_idioma(valor: str | None) -> str | None:
    if not valor:
        return None
    codigo = idioma_canonico(valor) or str(valor)
    return ETIQUETAS_IDIOMA.get(codigo, str(valor))
