"""BL-UX11: buscar en tu biblioteca desde cualquier pantalla (especificación aprobada 2026-12-11).

Un formulario `GET /ui/biblioteca?q=` en la barra lateral y en el panel «Más» del móvil, y un bloque en
Inicio antes del de las fuentes. Sin JavaScript. No sale en la propia Biblioteca.
"""
from __future__ import annotations

import re
from pathlib import Path

from tests.test_web_dashboard import pagina, vista
from zascarr.web.routes import crear_templates

RAIZ = Path(__file__).resolve().parents[1]
STATIC = RAIZ / "src" / "zascarr" / "static"
CSS = (STATIC / "web.css").read_text(encoding="utf-8")


def _menu(ruta: str) -> str:
    env = crear_templates().env
    return env.from_string('{% import "_componentes.html" as ui %}{{ ui.menu(ruta) }}').render(ruta=ruta)


def _formularios_de_busqueda(html: str) -> list[str]:
    return re.findall(r'<form\b[^>]*role="search"[^>]*>.*?</form>', html, flags=re.S)


def test_barra_lateral_tiene_buscador_de_biblioteca():
    formularios = _formularios_de_busqueda(_menu("/ui/"))
    assert formularios, "falta el formulario role=search en la navegación"
    f = formularios[0]
    assert 'method="get"' in f and 'action="/ui/biblioteca"' in f
    assert 'type="search"' in f and 'name="q"' in f and 'maxlength="200"' in f and "required" in f
    assert "Buscar en tu biblioteca" in f
    assert "<label" in f


def test_buscador_sale_en_barra_y_en_mas_con_ids_distintos():
    html = _menu("/ui/")
    assert len(_formularios_de_busqueda(html)) == 2
    assert 'id="q-nav"' in html and 'id="q-nav-mas"' in html
    dentro_de_mas = html[html.index('class="nav-mas'):]
    assert 'id="q-nav-mas"' in dentro_de_mas and 'id="q-nav"' not in dentro_de_mas


def test_no_hay_buscador_global_en_la_propia_biblioteca():
    assert _formularios_de_busqueda(_menu("/ui/biblioteca")) == []
    assert _formularios_de_busqueda(_menu("/ui/series/1")) != []


def test_buscador_global_no_anade_javascript():
    assert "<script" not in _menu("/ui/")
    assert sorted(p.name for p in STATIC.glob("*.js")) == [
        "biblioteca-atajo.js", "biblioteca-escaparate.js", "biblioteca-filtros.js", "lector.js",
        "tema.js", "visor-portada.js", "wishlist-tanda.js"]


def test_inicio_busca_en_la_biblioteca_antes_que_en_las_fuentes():
    html = pagina(vista(registrados=1))
    assert 'id="q-inicio-biblioteca"' in html
    assert html.index('id="q-inicio-biblioteca"') < html.index('id="q-inicio"')
    assert html.index("Buscar en tu biblioteca") < html.index("Buscar una serie")


def test_inicio_fuentes_remite_al_buscador_de_biblioteca():
    html = pagina(vista(registrados=1))
    assert "para eso, «Buscar en tu biblioteca»" in html
    assert "para eso está" not in html


def test_el_buscador_global_cumple_tamano_tactil_y_de_texto():
    regla = re.search(r"\.nav-buscar\s+input\[type=\"search\"\]\s*\{([^}]*)\}", CSS)
    assert regla, "falta la regla CSS .nav-buscar input[type=\"search\"]"
    assert "min-height: 44px" in regla.group(1)
    assert "font-size" in regla.group(1)


def test_el_texto_de_ayuda_de_la_barra_cabe_en_el_campo_estrecho():
    """Comprobado en la Pi el 2026-12-11: en la barra lateral el campo mide ~130 px junto al botón y
    «Buscar en tu biblioteca…» se cortaba. La etiqueta ya lo dice completo; el texto de ayuda es corto."""
    f = _formularios_de_busqueda(_menu("/ui/"))[0]
    assert 'placeholder="Buscar…"' in f
    assert "Buscar en tu biblioteca" in f  # la etiqueta accesible no se acorta
