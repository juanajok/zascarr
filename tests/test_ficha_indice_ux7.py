"""BL-UX7: el índice de la ficha de serie acompaña en el escritorio y es una fila en el móvil.

Especificación: docs/design/especificacion-BL-UX7.md. Es solo CSS: las pruebas leen `web.css`.
"""
from __future__ import annotations

import re
from pathlib import Path

CSS = Path("src/zascarr/static/web.css").read_text()
ESCRITORIO = "@media (min-width: 861px)"
MOVIL = "@media (max-width: 860px)"


def _bloques(consulta: str) -> str:
    """El contenido de todos los bloques `@media` con esa consulta, juntos."""
    trozos, desde = [], 0
    while (inicio := CSS.find(consulta, desde)) != -1:
        abre = CSS.index("{", inicio)
        nivel, i = 0, abre
        while True:
            if CSS[i] == "{":
                nivel += 1
            elif CSS[i] == "}":
                nivel -= 1
                if nivel == 0:
                    break
            i += 1
        trozos.append(CSS[abre + 1:i])
        desde = i
    return "\n".join(trozos)


def _sin_media(css: str) -> str:
    """El CSS sin ningún bloque `@media` (las reglas de base)."""
    fuera, i = [], 0
    while (inicio := css.find("@media", i)) != -1:
        fuera.append(css[i:inicio])
        abre = css.index("{", inicio)
        nivel, j = 0, abre
        while True:
            if css[j] == "{":
                nivel += 1
            elif css[j] == "}":
                nivel -= 1
                if nivel == 0:
                    break
            j += 1
        i = j + 1
    fuera.append(css[i:])
    return "".join(fuera)


def _regla(css: str, selector: str) -> str:
    """Las declaraciones de todas las reglas cuyo selector es exactamente `selector`."""
    patron = re.compile(r"(?:^|[}\n])\s*" + re.escape(selector) + r"\s*\{([^}]*)\}")
    return " ".join(m.group(1) for m in patron.finditer(css))


# R1 ---------------------------------------------------------------------------------------------

def test_indice_sticky_solo_en_escritorio():
    escritorio = _regla(_bloques(ESCRITORIO), ".ficha-nav")
    assert "position: sticky" in escritorio and "top: 0" in escritorio
    assert "sticky" not in _regla(_sin_media(CSS), ".ficha-nav")


def test_indice_tiene_fondo_y_canto():
    escritorio = _regla(_bloques(ESCRITORIO), ".ficha-nav")
    assert "background: var(--paper)" in escritorio
    assert "border-bottom: var(--border-panel) solid var(--ink)" in escritorio
    assert re.search(r"padding(-block)?: var\(--space-\d\)", escritorio)


def test_indice_por_debajo_de_los_fijos():
    escritorio = _regla(_bloques(ESCRITORIO), ".ficha-nav")
    z = re.search(r"z-index: (\d+)", escritorio)
    assert z, "el índice necesita un z-index para pasar por encima del contenido"
    fijos = [int(n) for cuerpo in re.findall(r"\{([^{}]*position: fixed[^{}]*)\}", CSS)
             for n in re.findall(r"z-index: (\d+)", cuerpo)]
    encima = [n for n in fijos if n > 0]  # el fondo de trama del body está en 0, debajo de todo
    assert encima and 0 < int(z.group(1)) < min(encima)


def test_scroll_padding_evita_tapar_el_foco():
    regla = _regla(_bloques(ESCRITORIO), "html:has(.ficha-nav)")
    m = re.search(r"scroll-padding-top: (\d+(?:\.\d+)?)rem", regla)
    assert m, "falta scroll-padding-top en rem para la ficha"
    # Medido en el navegador: partido en dos filas, el índice mide 102 px; 7,5 rem son 120 px.
    assert float(m.group(1)) >= 7.5


# R2 ---------------------------------------------------------------------------------------------

def test_indice_una_fila_desplazable_en_movil():
    movil = _regla(_bloques(MOVIL), ".ficha-nav")
    for declaracion in ("flex-wrap: nowrap", "overflow-x: auto", "scrollbar-width: thin"):
        assert declaracion in movil, declaracion


def test_indice_se_parte_en_filas_en_escritorio():
    # En una fila desbordaba la página a 1280 px (la columna 1fr de .app crecía con ella).
    assert "flex-wrap: wrap" in _regla(_sin_media(CSS), ".ficha-nav")
    assert "nowrap" not in _regla(_bloques(ESCRITORIO), ".ficha-nav")
    assert "contain:" not in _regla(_sin_media(CSS), ".ficha-nav")


def test_indice_no_es_sticky_en_movil():
    assert "sticky" not in _regla(_bloques(MOVIL), ".ficha-nav")


def test_enlaces_del_indice_no_se_parten():
    base = _regla(_sin_media(CSS), ".ficha-nav .btn")
    movil = _regla(_bloques(MOVIL), ".ficha-nav .btn")
    assert "white-space: nowrap" in base + movil
    assert "flex: none" in movil
    assert "min-height: 40px" in base
