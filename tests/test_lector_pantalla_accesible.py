"""Acceso directo a pantalla completa desde la barra del lector."""

import re
from pathlib import Path


def test_pantalla_completa_visible_en_barra():
    plantilla = Path("src/zascarr/web/templates/lector.html").read_text(encoding="utf-8")
    barra = plantilla.split('<header class="lector-barra"', 1)[1].split('</header>', 1)[0]
    boton = 'id="lector-pantalla-completa"'
    assert barra.count(boton) == 1
    assert barra.index(boton) < barra.index('id="lector-menu"')
    assert 'hidden>Pantalla completa</button>' in barra


def test_pantalla_completa_oculta_sin_api():
    css = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
    assert re.search(r"#lector-pantalla-completa\[hidden\]\s*\{\s*display:\s*none\s*;", css)
