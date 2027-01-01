"""#1101: modo Escaparate, precedencia y sugerencias."""
from __future__ import annotations

from pathlib import Path

from zascarr.web.library import _leer_filtros


def _leer(**kw):
    return _leer_filtros("1", kw.pop("q", ""), kw.pop("tradition", ""),
                         "", "", "", kw.pop("vista", ""), "", "", "", **kw)


def test_precedencia_escaparate():
    assert _leer().modo == "gestion"
    assert _leer(modo="escaparate").modo == "escaparate"
    assert _leer(modo="escaparate", q="thorgal").modo == "gestion"
    assert _leer(modo="escaparate", tradition="tebeo").modo == "gestion"
    assert _leer(modo="escaparate", vista="lista").modo == "gestion"
    assert _leer(modo="inventado").modo == "gestion"


def test_plantilla_escaparate_y_sugerencias():
    bib = Path("src/zascarr/web/templates/biblioteca.html").read_text()
    sel = Path("src/zascarr/web/templates/_selector_modo.html").read_text()
    esc = Path("src/zascarr/web/templates/_escaparate.html").read_text()
    sug = Path("src/zascarr/web/templates/_sugerencias_escaparate.html").read_text()
    css = Path("src/zascarr/static/web.css").read_text()
    assert 'include "_escaparate.html"' in bib
    assert "Escaparate" in sel and "Explorar" in sel
    for bloque in ("Continuar leyendo", "Vistos recientemente", "Recién incorporados",
                   "Redescubre tu estantería", "Accesos rápidos", "Autores destacados"):
        assert bloque in esc
    assert "Cambiar sugerencias" in sug and "hx-get" in sug
    assert "sugerencias" in sug
    assert ".escaparate" in css and "@media (prefers-reduced-motion: reduce)" in css


def test_selector_aria_css_y_vacio():
    sel = Path("src/zascarr/web/templates/_selector_modo.html").read_text()
    sug = Path("src/zascarr/web/templates/_sugerencias_escaparate.html").read_text()
    esc = Path("src/zascarr/web/templates/_escaparate.html").read_text()
    css = Path("src/zascarr/static/web.css").read_text()
    assert 'aria-current="page"' in sel and "barra-modo" in sel
    assert "No hay más sugerencias por ahora" in sug
    assert "min-width: 0" in css and "scrollbar-width: none" in css
    assert "::-webkit-scrollbar { display: none; }" in css
    assert "Todavía no hay actividad" in esc
    assert 'tabindex="0"' in esc and "ui.portada" in esc
    assert "ui.chip" in esc


def test_relacionadas_usa_las_tarjetas_del_escaparate():
    bloque = Path("src/zascarr/web/templates/_relacionadas_serie.html").read_text()
    assert "escaparate-lista" in bloque and "escaparate-tarjeta" in bloque
    css = Path("src/zascarr/static/web.css").read_text()
    regla = css.split(".relacionadas-hilos .chip {", 1)[1].split("}", 1)[0]
    assert "min-height: 44px" in regla


def test_flechas_funcionan_con_lista_anidada_y_tras_swap():
    from pathlib import Path as _P
    js = _P("src/zascarr/static/biblioteca-escaparate.js").read_text()
    assert "lista.before(caja)" in js
    assert 'addEventListener("htmx:afterSwap"' in js
    assert js.index('addEventListener("htmx:afterSwap"') < js.index("  init();")
