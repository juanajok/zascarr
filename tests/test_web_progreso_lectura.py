"""BL-INF10: progreso en la tarjeta y color de las pastillas de número."""
from __future__ import annotations

import re

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
REJILLA = (RAIZ / "src/zascarr/web/templates/_rejilla_biblioteca.html").read_text()
FICHA = (RAIZ / "src/zascarr/web/templates/series_detail.html").read_text()
CSS = (RAIZ / "src/zascarr/static/web.css").read_text()

def test_la_tarjeta_pinta_una_barra_accesible_bajo_la_portada():
    assert "library-card-progreso" in REJILLA and "barra-lectura" in REJILLA
    # BL-UX22: el progreso va en el nombre del enlace; la barra es un adorno para el lector de pantalla
    assert 'class="barra-lectura" aria-hidden="true"' in REJILLA
    assert "números leídos" in REJILLA and "% leído" in REJILLA

def test_las_pastillas_distinguen_leido_y_leyendo():
    """V14 (#750): ya no hay `.issue-chip`; el estado va en el chip y en el texto `sr`."""
    assert "issue-chip" not in FICHA
    assert 'lectura.estado == "completed"' in FICHA and 'lectura.estado == "reading"' in FICHA
    assert 'ui.chip("neutro", "#" ~ n|miles)' in FICHA      # leído
    assert 'ui.chip("info", "#" ~ n|miles)' in FICHA        # leyendo
    assert "leído" in FICHA and "leyendo" in FICHA    # texto sr, no solo color

def test_los_colores_usan_los_tokens_de_la_app():
    assert ".chip.info" in CSS and "var(--info-bg)" in CSS
    assert ".chip.ok" in CSS and "var(--ok-bg)" in CSS
    assert ".chip-falta" in CSS and "border-style: dashed" in CSS
    assert not re.search(r"\.issue-chip[\s.:{]", CSS)
    assert ".barra-lectura-relleno" in CSS and "background: var(--ok-solid)" in CSS


def test_la_tarjeta_dice_terminados_y_marca_lectura_en_curso():
    """U27: no se presenta «0% leído» si hay un número en estado Leyendo."""
    assert "lectura_en_curso" in REJILLA
    assert "En curso" in REJILLA
    assert "terminados" in REJILLA


def test_la_lista_dice_que_el_total_es_de_la_fuente():
    """U27: «Números» en la tabla es el total de la fuente, no los presentes en disco."""
    assert "Números (fuente)" in REJILLA
