"""BL-UX17 (lote 14): la fila de acciones de Biblioteca.

Especificación: docs/design/especificacion-BL-UX17.md. Cada prueba lleva el criterio que cubre.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.test_biblioteca_barra import _index
from zascarr.services.comicinfo import TEXTOS_COMICINFO
from zascarr.web.routes import crear_templates

RAIZ = Path(__file__).resolve().parent.parent
PLANTILLAS = RAIZ / "src/zascarr/web/templates"

DESTINOS = (
    ("/ui/mejoras", "Mejoras", "Mejores copias para números que ya tienes."),
    ("/ui/arcos", "Sagas en orden",
     "Los números de una historia que cruza series, en el orden en que ocurre."),
    ("/ui/biblioteca/comicinfo", "Leer la información de mis archivos",
     "Revisa los datos que ya traen tus CBZ vinculados y guarda solo los que falten."),
)


@pytest.fixture(scope="module")
def html() -> str:
    return crear_templates().env.get_template("_biblioteca_auxiliar.html").render()


def _css() -> str:
    return (RAIZ / "src/zascarr/static/web.css").read_text(encoding="utf-8")


def _regla(selector: str) -> str:
    """Cuerpo de la primera regla CSS cuyo selector es exactamente `selector`."""
    hallada = re.search(rf"(?m)^{re.escape(selector)}\s*\{{([^}}]*)\}}", _css())
    assert hallada, f"falta la regla {selector}"
    return hallada.group(1)


def _nav(html: str) -> str:
    return re.search(r"<section\b[^>]*otras-pantallas.*?</section>", html, re.S).group(0)


def test_ux17_un_solo_boton_y_tres_enlaces(html):  # R1
    assert html.count("<button") == 1
    assert html.count('class="btn sm biblioteca-accion"') == 1
    for url, _, _ in DESTINOS:
        ancla = re.search(rf'<a\b[^>]*href="{url}"[^>]*>', html).group(0)
        assert not re.search(r'class="[^"]*\bbtn\b', ancla)


def test_ux17_actualizar_conserva_sus_contratos(html):  # R1
    assert 'hx-post="/ui/biblioteca/actualizar"' in html
    assert 'hx-target="#actualizar-estado"' in html and 'hx-swap="outerHTML"' in html
    boton = re.search(r"<button\b[^>]*>", html).group(0)
    assert 'id="actualizar-boton"' in boton and 'aria-describedby="actualizar-garantia"' in boton
    bloque = re.search(r'<div id="actualizar-biblioteca"[^>]*>', html).group(0)
    assert 'hx-get="/ui/biblioteca/actualizar"' in bloque and 'hx-trigger="load"' in bloque


def test_ux17_boton_y_estado_comparten_fila(html):  # R1
    fila = html.index('class="biblioteca-actualizar-fila"')
    assert fila < html.index('id="actualizar-boton"') < html.index('id="actualizar-biblioteca"')
    assert html.index('id="actualizar-biblioteca"') < html.index("otras-pantallas")
    regla = _regla(".biblioteca-actualizar-fila")
    assert "display: flex;" in regla and "flex-wrap: wrap;" in regla
    assert "stretch" not in regla and "align-items: flex-start;" in regla
    assert ".biblioteca-accion-ayuda" not in _css()


def test_ux17_otras_pantallas_estructura_y_orden(html):  # R2
    nav = _nav(html)
    rotulo = re.search(r'<h2 id="([^"]+)"[^>]*>Otras pantallas</h2>', nav)
    assert rotulo and f'aria-labelledby="{rotulo.group(1)}"' in nav
    assert nav.count("<li") == 3
    assert re.findall(r'href="([^"]+)"', nav) == [url for url, _, _ in DESTINOS]
    for _, etiqueta, _ in DESTINOS:
        assert etiqueta in nav


def test_ux17_frases_enlazadas_y_sin_estilo_de_aviso(html):  # R2
    nav = _nav(html)
    assert "caption" not in nav and "aviso" not in nav
    for url, _, frase in DESTINOS:
        ident = re.search(rf'href="{url}"[^>]*aria-describedby="([^"]+)"', nav).group(1)
        parrafo = re.search(rf'<p id="{ident}" class="([^"]*)">([^<]*)</p>', nav)
        assert parrafo and "muted" in parrafo.group(1).split()
        assert parrafo.group(2) == frase


def test_ux17_flecha_es_svg(html):  # R2
    nav = _nav(html)
    enlaces = re.findall(r"<a\b.*?</a>", nav, re.S)
    assert len(enlaces) == 3
    assert all("<svg" in a for a in enlaces)
    assert "›" not in nav and "→" not in nav


def test_ux17_css_rejilla_sin_estirar():  # R2
    rejilla = _regla(".otras-pantallas ul")
    assert re.search(r"grid-template-columns: repeat\(auto-fit, minmax\(min\(100%, 14rem\), 1fr\)\);", rejilla)
    assert "align-items: start;" in rejilla
    assert "box-shadow" not in _regla(".otras-pantallas a")
    assert "background" not in _regla(".otras-pantallas a")


def test_ux17_aparece_en_los_dos_modos():  # R2
    pagina = _index("/ui/biblioteca")
    assert pagina.count("Otras pantallas") == 1
    assert 'class="biblioteca-actualizar-fila"' in pagina
    fuente = (PLANTILLAS / "biblioteca.html").read_text(encoding="utf-8")
    incluye = '{% include "_biblioteca_auxiliar.html" %}'
    escaparate, gestion = fuente.split('{% if modo == "escaparate" %}', 1)[1].split("{% else %}", 1)
    assert incluye in escaparate and incluye in gestion


def test_ux17_frases_no_se_separan_de_su_pantalla(html):  # R3
    from zascarr.web.menu import FRASES_OTRAS_PANTALLAS

    assert set(FRASES_OTRAS_PANTALLAS) == {"mejoras", "comicinfo"}
    mejoras = (PLANTILLAS / "mejoras.html").read_text(encoding="utf-8")
    assert f'<p class="subtitle">{FRASES_OTRAS_PANTALLAS["mejoras"]}' in mejoras
    assert TEXTOS_COMICINFO["entrada"].startswith(FRASES_OTRAS_PANTALLAS["comicinfo"])
    fuente = (PLANTILLAS / "_biblioteca_auxiliar.html").read_text(encoding="utf-8")
    for frase in FRASES_OTRAS_PANTALLAS.values():
        assert frase in html and frase not in fuente


def test_ux17_glosario_otras_pantallas():  # R4
    claude = (RAIZ / "CLAUDE.md").read_text(encoding="utf-8")
    reglas = claude.split("### 14.2", 1)[1].split("### 14.3", 1)[0]
    assert "**Otras pantallas**" in reglas
