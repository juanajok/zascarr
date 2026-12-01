"""HTML de una fuente → texto plano, para enseñarlo sin interpretarlo.

Las fuentes (Comic Vine, sobre todo) entregan descripciones en HTML. Esto las convierte en
texto: sin etiquetas, sin el contenido de `script`/`style`, con las entidades decodificadas y
los espacios colapsados. Nunca interpreta el HTML. Vive en `utils` porque lo usan la web
(Descubrir, U14) y el servicio del asistente de carpetas (#311), que limpia **antes** de
recortar.
"""
from __future__ import annotations

import re
from html import unescape
from html.parser import HTMLParser

_BLOQUES = frozenset({
    "p", "br", "div", "li", "ul", "ol", "tr", "td", "th", "table", "blockquote", "section",
    "article", "h1", "h2", "h3", "h4", "h5", "h6"})
_OCULTOS = frozenset({"script", "style"})


class _APlano(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.partes: list[str] = []
        self._ocultos = 0

    def handle_starttag(self, tag, attrs):
        if tag in _OCULTOS:
            self._ocultos += 1
        elif tag in _BLOQUES:
            self.partes.append(" ")

    def handle_startendtag(self, tag, attrs):
        if tag in _BLOQUES:
            self.partes.append(" ")

    def handle_endtag(self, tag):
        if tag in _OCULTOS:
            self._ocultos = max(0, self._ocultos - 1)
        elif tag in _BLOQUES:
            self.partes.append(" ")

    def handle_data(self, data):
        if not self._ocultos:
            self.partes.append(data)


_ETIQUETA_CORTADA = re.compile(r"<[^>]*$")
_ETIQUETAS = re.compile(r"<[^>]*>")

#: El criterio de «tiene HTML» de F4a (#1186): entidades conocidas o etiquetas. Lo usan
#: `sinopsis_de_fuente` y, como expresión de Postgres, la limpieza de lo ya guardado.
PATRON_HTML = r"&(amp|lt|gt|quot|#39|nbsp);|</?[a-zA-Z][^>]*>"
_HTML = re.compile(PATRON_HTML)


def parece_html(texto: str | None) -> bool:
    """¿El texto tiene entidades o etiquetas HTML? (criterio de F4a)."""
    return bool(texto and _HTML.search(texto))


def sinopsis_de_fuente(valor: object) -> str | None:
    """BL-SINOP1 R1: la sinopsis que entrega una fuente, tal como se guarda.

    Solo pasa por `texto_plano` lo que tiene HTML: a un texto plano le uniría los párrafos y le
    cortaría un «<3». Sin texto devuelve `None`.
    """
    if valor is None:
        return None
    texto = str(valor).strip()
    if parece_html(texto):
        texto = texto_plano(texto)
    return texto or None


def texto_de_wiki(valor: object) -> str | None:
    """BL-SINOP2 R1: el texto que entrega una wiki, con las entidades traducidas (una pasada).

    No quita etiquetas: `fandom.limpiar_markup` ya lo hizo, y aquí un «<» es texto. Sin texto
    devuelve `None`.
    """
    if valor is None:
        return None
    return " ".join(unescape(str(valor)).split()) or None


def texto_plano(crudo: str | None) -> str:
    """El HTML de la fuente como texto: sin etiquetas, sin el contenido de `script`/`style`, con las
    entidades decodificadas y los espacios colapsados. Nunca interpreta el HTML (se escapa)."""
    if not crudo:
        return ""
    p = _APlano()
    try:
        p.feed(crudo)
        p.close()
        texto = "".join(p.partes)
    except Exception:  # noqa: BLE001 — un HTML que el analizador no admite no puede tumbar la búsqueda
        texto = _ETIQUETAS.sub(" ", crudo)
    texto = " ".join(texto.split())
    return _ETIQUETA_CORTADA.sub("", texto).strip()
