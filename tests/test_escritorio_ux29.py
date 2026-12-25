"""BL-UX29: el escritorio aprovecha la pantalla (menú, losa del Inicio, enlace de salto)."""
from __future__ import annotations

import re
from pathlib import Path

CSS = re.sub(r"/\*.*?\*/", "", Path("src/zascarr/static/web.css").read_text(encoding="utf-8"),
             flags=re.S)
RATON = "(min-width: 861px) and (pointer: fine)"
ANCHA = "(min-width: 861px)"


def _bloques(condicion: str) -> str:
    """Cuerpos juntos de todas las consultas `@media` con esa condición exacta."""
    cuerpos = []
    for m in re.finditer(r"@media ([^{]+)\{", CSS):
        if m.group(1).strip() != condicion:
            continue
        nivel, i = 1, m.end()
        while nivel:
            nivel += {"{": 1, "}": -1}.get(CSS[i], 0)
            i += 1
        cuerpos.append(CSS[m.end():i - 1])
    return "\n".join(cuerpos)


def _regla(css: str, selector: str) -> str:
    """Declaraciones de las reglas cuyo selector es ese, en orden (la última manda)."""
    return ";".join(d for s, d in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
                    if selector in [x.strip() for x in s.split(",")])


def _sin_media() -> str:
    fuera, i = [], 0
    for m in re.finditer(r"@media [^{]+\{", CSS):
        if m.start() < i:
            continue
        fuera.append(CSS[i:m.start()])
        nivel, i = 1, m.end()
        while nivel:
            nivel += {"{": 1, "}": -1}.get(CSS[i], 0)
            i += 1
    return "".join([*fuera, CSS[i:]])


def test_el_menu_se_compacta_solo_con_raton_y_ventana_ancha():
    raton = _bloques(RATON)
    assert "min-height: 32px" in _regla(raton, ".side .nav-enlace")
    assert "margin-left: -32px" in _regla(raton, ".side .nav-ayuda")
    # Sin ratón (tableta apaisada) manda la regla de siempre.
    base = _sin_media()
    assert "min-height: 44px" in _regla(base, ".nav-enlace")
    assert "scrollbar-width: thin" in _regla(base, ".side")


def test_el_contenido_empieza_junto_a_la_fila_de_tareas():
    assert "padding-top: var(--space-2)" in _regla(_bloques(ANCHA),
                                                        ".app > .contenido > .content")


def test_la_losa_va_a_todo_el_ancho_y_las_cifras_en_fila():
    base = _sin_media()
    for vineta in (".inicio-losa", ".inicio-cifras"):
        assert "grid-column: 1 / -1" in _regla(base, vineta), vineta
        assert "span" not in _regla(base, vineta), vineta
    cifras = ".inicio-cifras .metrics-grid"
    assert "repeat(4, minmax(0, 1fr))" in _regla(base, cifras)
    assert "repeat(2, minmax(0, 1fr))" in _regla(_bloques("(max-width: 1100px)"), cifras)


def test_el_enlace_de_salto_se_esconde_respecto_a_la_ventana():
    base = _sin_media()
    assert "position: fixed" in _regla(base, ".skip")
    assert "top: -64px" in _regla(base, ".skip")
    assert "top: 8px" in _regla(base, ".skip:focus")


def test_los_campos_de_serie_caben_su_texto_en_escritorio():
    assert "width: min(100%, 28rem)" in _regla(_bloques(ANCHA), ".series-search")
