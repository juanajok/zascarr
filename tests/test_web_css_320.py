"""#1121 (UXA-04): Ajustes y la ficha de serie caben a 320 px y sus resúmenes son operables.

Mecanismo de cada fallo medido en navegador (320 px, datos poblados):
  · Ajustes llegaba a 336 px: una dirección larga en un `<code>` de las ayudas no se partía.
  · La ficha de serie llegaba a 465 px: `.chip` era `nowrap` y el nombre largo de una editorial
    no cabía.
  · Los resúmenes de las ayudas de Ajustes medían 22 px en escritorio (WCAG 2.5.8 pide 24; el
    contrato local, 40; en táctil ya llegan a 44 por la regla final de `web.css`).
La medición completa vive en el PR; aquí se fija el mecanismo, sin navegador.
"""
from __future__ import annotations

import re

from tests.test_web_css_contraste import _reglas


def _regla(selector: str) -> dict[str, str]:
    return next(d for s, d in _reglas() if s == selector)


def test_un_chip_con_un_nombre_largo_se_parte_en_vez_de_ensanchar_la_pagina():
    chip = _regla(".chip")
    assert chip.get("white-space") == "normal"
    assert chip.get("overflow-wrap") == "anywhere"
    assert chip.get("max-width") == "100%"


def test_una_ruta_larga_en_un_titulo_frase_se_parte():
    """BL-PORT9: el h2 con la ruta de carpeta del asistente ensanchaba la página a 464 px."""
    regla = next(d for s, d in _reglas() if s.startswith(".titulo-frase"))
    assert regla.get("overflow-wrap") == "anywhere"


def test_una_direccion_larga_en_una_ayuda_de_ajustes_se_parte():
    assert _regla(".ajustes-hint code").get("overflow-wrap") == "anywhere"


def test_los_resumenes_de_las_ayudas_de_ajustes_miden_40_px_tambien_en_escritorio():
    resumen = next(d for s, d in _reglas() if s == ".ajustes-mas summary" and "min-height" in d)
    minimo = float(re.match(r"(\d+(?:\.\d+)?)px", resumen["min-height"]).group(1))
    assert minimo >= 40


def test_el_panel_de_filtros_no_queda_en_una_ventanita_de_40dvh():
    from pathlib import Path

    css = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
    assert "max-height: 40dvh" not in css
    assert "padding-bottom: calc(var(--space-3) + 52px)" in css


def test_la_accion_de_lectura_de_la_ficha_no_se_solapa_con_el_resumen():
    """U22: el `.subtitle` general sube 6 px; detrás de `.series-leer` se comía la primera línea."""
    regla = _regla(".series-leer + .subtitle")
    assert regla.get("margin-top") == "var(--space-2)"


def test_los_chips_de_numero_de_la_ficha_pueden_envolver_a_320():
    """U22: la fila de tres controles por número no puede forzar scroll horizontal."""
    regla = _regla(".chip-previa-lista")
    assert regla.get("max-width") == "100%"
    assert regla.get("flex-wrap") == "wrap"


def test_el_panel_mas_tiene_altura_maxima_y_desplazamiento_propio():
    """U23: a 640×400 el panel de 8 entradas se salía por arriba; debe caber o hacer scroll."""
    regla = _regla(".nav-mas-panel")
    assert "dvh" in regla.get("max-height", "") or "vh" in regla.get("max-height", "")
    assert regla.get("overflow-y") == "auto"
