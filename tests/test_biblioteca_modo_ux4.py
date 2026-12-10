"""BL-UX4: selector de modo de la Biblioteca como grupo, «Explorar» y clase propia de Colecciones.

Especificación: docs/design/especificacion-BL-UX4.md.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from zascarr.web.library import _leer_filtros, templates

PLANTILLAS = Path("src/zascarr/web/templates")
CSS = Path("src/zascarr/static/web.css")


def _selector(modo: str) -> str:
    return templates.env.get_template("_selector_modo.html").render(modo=modo)


def _opciones(html: str) -> list[str]:
    return re.findall(r"<a\b[^>]*>.*?</a>", html, re.S)


def _sin_comentarios(fuente: str) -> str:
    return re.sub(r"\{#.*?#\}", "", fuente, flags=re.S)


def _visible(html: str) -> str:
    return re.sub(r"<[^>]+>", " ", html)


# R1 ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("modo", ["gestion", "escaparate"])
def test_selector_de_modo_es_un_grupo_con_aria_current(modo):
    html = _selector(modo)
    assert re.search(r'role="group"[^>]*aria-label="Modo de la biblioteca"', html)
    assert "barra-vista" in html and "barra-modo" in html
    opciones = _opciones(html)
    assert len(opciones) == 2
    actuales = [o for o in opciones if 'aria-current="page"' in o]
    assert len(actuales) == 1
    assert "barra-vista-opcion-actual" in actuales[0]
    assert f"modo={modo}" in actuales[0]
    for o in opciones:
        assert "barra-vista-opcion" in o


@pytest.mark.parametrize("modo", ["gestion", "escaparate"])
def test_selector_de_modo_no_usa_primary(modo):
    html = _selector(modo)
    assert "primary" not in html
    assert not re.search(r'class="[^"]*\bbtn\b', html)
    assert "selector-modo" not in html


def test_selector_de_modo_conserva_los_destinos():
    hrefs = re.findall(r'href="([^"]+)"', _selector("gestion"))
    assert hrefs == ["/ui/biblioteca?modo=gestion", "/ui/biblioteca?modo=escaparate"]
    bib = (PLANTILLAS / "biblioteca.html").read_text()
    assert 'include "_selector_modo.html"' in bib


def _bloques_media(css: str, consulta: str) -> str:
    """El contenido de todos los bloques `@media` con esa consulta, juntos."""
    trozos, desde = [], 0
    while (inicio := css.find(consulta, desde)) != -1:
        abre = css.index("{", inicio)
        nivel, i = 0, abre
        while True:
            if css[i] == "{":
                nivel += 1
            elif css[i] == "}":
                nivel -= 1
                if nivel == 0:
                    break
            i += 1
        trozos.append(css[abre + 1:i])
        desde = i
    return "\n".join(trozos)


def test_css_barra_modo_no_oculta_el_texto_en_movil():
    css = CSS.read_text()
    movil = _bloques_media(css, "@media (max-width: 480px)")
    regla = re.search(r"\.barra-modo \.barra-vista-opcion\s*\{([^}]*)\}", movil)
    assert regla, "falta la regla del selector de modo en el bloque de 480 px"
    assert "width: auto" in regla.group(1)
    # El texto del modo no usa la clase que el móvil oculta.
    assert "barra-vista-texto" not in _selector("gestion")


def test_sin_reglas_de_selector_modo():
    assert "selector-modo" not in CSS.read_text()


# R2 ---------------------------------------------------------------------------------------------

def test_el_modo_se_llama_explorar():
    textos = [_visible(o).strip() for o in _opciones(_selector("gestion"))]
    assert textos == ["Explorar", "Escaparate"]


def test_gestion_no_aparece_en_la_superficie():
    for nombre in ("biblioteca.html", "_selector_modo.html", "_biblioteca_auxiliar.html",
                   "_escaparate.html"):
        fuente = (PLANTILLAS / nombre).read_text()
        assert "Gestión" not in fuente, nombre
        assert "Gestión" not in _sin_comentarios(fuente), nombre
    for modo in ("gestion", "escaparate"):
        assert "Gestión" not in _visible(_selector(modo))


def test_url_modo_gestion_sigue_funcionando():
    filtros = _leer_filtros("1", "", "", "", "", "", "", "", "", "", modo="gestion")
    assert filtros.modo == "gestion"
    assert 'href="/ui/biblioteca?modo=gestion"' in _selector("escaparate")


def test_glosario_define_los_modos_de_la_biblioteca():
    claude = Path("CLAUDE.md").read_text()
    fila = next((linea for linea in claude.splitlines()
                 if linea.startswith("| **modos de la Biblioteca** |")), None)
    assert fila, "falta la fila «modos de la Biblioteca» en §14.1"
    celdas = [c.strip() for c in fila.strip("|").split("|")]
    assert "«Explorar»" in celdas[2] and "«Escaparate»" in celdas[2]
    assert "«Gestión»" in celdas[3]
    valores = claude[claude.index("### 14.3"):claude.index("### 14.4")]
    assert "`gestion`" in valores and "`escaparate`" in valores


# R3 ---------------------------------------------------------------------------------------------

def test_colecciones_usa_su_propia_clase():
    fuente = (PLANTILLAS / "colecciones.html").read_text()
    assert 'class="colecciones-lista"' in fuente
    assert "arcos-lista" not in fuente


def test_css_colecciones_lista_tiene_regla():
    css = CSS.read_text()
    regla = re.search(r"(?m)^[^{}]*\.colecciones-lista\b[^{}]*\{([^}]*)\}", css)
    assert regla, "falta la regla de .colecciones-lista"
    for propiedad in ("list-style: none", "display: grid", "gap: var(--space-2)"):
        assert propiedad in regla.group(1)
