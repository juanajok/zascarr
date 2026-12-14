"""BL-UX14: el chip de tareas no empuja la lista en el móvil.

Especificación: docs/design/especificacion-BL-UX14.md. Lectura estática de `web.css` y `base.html`:
una prueba por criterio.
"""
from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CSS = (RAIZ / "src/zascarr/static/web.css").read_text(encoding="utf-8")
BASE = (RAIZ / "src/zascarr/web/templates/base.html").read_text(encoding="utf-8")


def _bloques(cabecera: str) -> str:
    """Contenido de todos los bloques `@media (...)` cuya cabecera es exactamente `cabecera`."""
    salida = []
    for m in re.finditer(re.escape(cabecera) + r"\s*\{", CSS):
        i, nivel = m.end(), 1
        while nivel:
            nivel += {"{": 1, "}": -1}.get(CSS[i], 0)
            i += 1
        salida.append(CSS[m.end():i - 1])
    return "\n".join(salida)


MOVIL = _bloques("@media (max-width: 860px)")


def _regla(css: str, selector: str) -> str:
    """Declaraciones de la regla cuyo selector es exactamente `selector`."""
    hallado = [m.group(1) for m in re.finditer(
        r"(?:^|\}|\*/)\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", css)]
    assert hallado, f"no hay regla «{selector}»"
    return " ".join(hallado)


def test_ux14_chip_fijo_en_movil():
    assert "position: fixed" in _regla(MOVIL, ".tareas-fuera")


def test_ux14_chip_anclado_sobre_la_barra():
    r = _regla(MOVIL, ".tareas-fuera")
    assert re.search(r"right:\s*var\(--space-2\)", r)
    assert re.search(r"bottom:\s*calc\(60px \+ var\(--border-panel\) \+ var\(--space-2\)\)", r)
    assert re.search(r"margin:\s*0\b", r) and re.search(r"width:\s*auto", r)


def test_ux14_chip_por_debajo_de_la_barra():
    z = int(re.search(r"z-index:\s*(\d+)", _regla(MOVIL, ".tareas-fuera")).group(1))
    barra = int(re.search(r"z-index:\s*(\d+)", _regla(MOVIL, ".nav")).group(1))
    assert 30 < z < barra


def test_ux14_chip_conserva_44px():
    assert re.search(r"min-height:\s*44px", _regla(CSS, ".tareas-chip"))
    assert re.search(r"min-height:\s*44px", _regla(MOVIL, ".tareas-fuera .tareas-chip"))


def test_ux14_panel_abierto_acotado():
    r = _regla(MOVIL, ".tareas-fuera .tareas-panel[open]")
    assert re.search(r"max-height:\s*min\(60vh,\s*520px\)", r)
    assert "overflow: auto" in r
    assert re.search(r"width:\s*min\(360px,\s*calc\(100vw - var\(--space-4\)\)\)", r)


def test_ux14_escritorio_no_cambia():
    base = _regla(CSS.replace(MOVIL, ""), ".tareas-fuera")
    assert "position: relative" in base and "fixed" not in base
    assert "margin: 0 auto var(--space-2)" in base


def test_ux14_lector_lo_oculta():
    assert re.search(r"body:has\(\.lector-escena\) \.tareas-fuera", CSS)


def test_ux14_base_html_sin_cambios_de_contrato():
    for pieza in ('id="tareas-anuncio" class="tareas-anuncio sr" role="status"',
                  'class="tareas-fuera"', 'id="tareas-global"', 'id="tareas-hay"',
                  'id="tareas-detalles" class="tareas-panel"', 'hx-trigger="load, every 10s"'):
        assert pieza in BASE, pieza
