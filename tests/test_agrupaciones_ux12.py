"""BL-UX12 (F4, lote 11): cuatro frases que distinguen colecciones, listas, sagas y búsquedas guardadas.

Especificación: docs/design/especificacion-BL-UX12.md. Cada prueba lleva el criterio que cubre.
Las frases se repiten aquí A PROPÓSITO: son el contrato; el código las guarda una sola vez (R5).
"""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from zascarr.database import get_db
from zascarr.main import app
from zascarr.services.arcos import ArcoResumen, PaginaArcos
from zascarr.services.colecciones import ColeccionResumen
from zascarr.web import menu as menu_mod
from zascarr.web.menu import ENTRADAS, entradas_para
from zascarr.web.routes import crear_templates

RAIZ = Path(__file__).resolve().parent.parent
PLANTILLAS = RAIZ / "src/zascarr/web/templates"

FRASES = {
    "colecciones": "Grupos de series que tú armas; ZascArr busca solo lo que les falta.",
    "listas": "Números concretos en el orden en que quieres leerlos; pueden mezclar series.",
    "sagas": "Los números de una historia que cruza series, en el orden en que ocurre.",
    "busquedas": "Filtros de la Biblioteca guardados con un nombre; se recalculan cada vez que los abres.",
}


@pytest.fixture(scope="module")
def env():
    return crear_templates().env


def _menu(env, ruta="/ui/") -> str:
    return env.from_string("{{ ui.menu(ruta) }}").render(ruta=ruta)


def _pedir(url: str, *, n: int = 1) -> str:
    async def _db():
        yield SimpleNamespace(commit=AsyncMock(), rollback=AsyncMock(), get=AsyncMock(return_value=None),
                              execute=AsyncMock(return_value=SimpleNamespace(
                                  scalar_one_or_none=lambda: None)))

    app.dependency_overrides[get_db] = _db
    pagina = PaginaArcos([ArcoResumen("a1", "Year One", False, 2, 1)], 1, 1, 1, 0, 1)
    try:
        with patch("zascarr.web.colecciones.listar_colecciones", AsyncMock(return_value=[
                ColeccionResumen(f"c{i}", f"Colección {i}", None, "heredar", 1) for i in range(n)])), \
             patch("zascarr.services.listas_lectura.listar", AsyncMock(return_value=[
                 SimpleNamespace(id=f"l{i}", nombre=f"Lista {i}", leidos=0, total=1, descripcion=None)
                 for i in range(n)])), \
             patch("zascarr.web.arcos.listar_arcos", AsyncMock(return_value=pagina)), \
             patch("zascarr.web.arcos._novedades_de_herald", AsyncMock(return_value=[])):
            r = TestClient(app).get(url)
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert r.status_code == 200
    return r.text


def _subtitulo(html: str) -> str:
    return re.search(r'<p class="subtitle">(.*?)</p>', html, re.S).group(1)


# ── R1. Menú ──────────────────────────────────────────────────────────────────────────────
def test_menu_solo_colecciones_y_listas_llevan_frase():
    con_ayuda = {e.clave: e.ayuda for e in ENTRADAS if e.ayuda}
    assert con_ayuda == {"colecciones": FRASES["colecciones"], "listas": FRASES["listas"]}


def test_menu_pinta_la_frase_de_colecciones_y_listas(env):
    html = _menu(env)
    for clave in ("colecciones", "listas"):
        # Barra lateral y panel «Más»: las entradas secundarias salen dos veces.
        assert html.count(FRASES[clave]) == 2
    assert html.count('class="nav-ayuda"') == 4
    for otra in ("sagas", "busquedas"):
        assert FRASES[otra] not in html


def test_frase_del_menu_se_enlaza_con_aria_describedby(env):
    html = _menu(env)
    ids = re.findall(r'\sid="([^"]+)"', html)
    assert len(ids) == len(set(ids)), "ids repetidos en el menú"
    for url in ("/ui/colecciones", "/ui/listas"):
        enlaces = re.findall(rf'<a href="{url}"[^>]*>', html)
        assert len(enlaces) == 2
        for e in enlaces:
            ident = re.search(r'aria-describedby="([^"]+)"', e).group(1)
            assert html.count(f'id="{ident}"') == 1
    # La frase no entra en el nombre accesible del enlace.
    assert re.search(r'<span id="[^"]+" class="nav-ayuda" aria-hidden="true">', html)


def test_movil_frases_en_mas_y_no_en_la_barra(env):
    assert all(e.ayuda is None for e in entradas_para("b") if e.movil_principal)
    assert all(e.ayuda is None for e in entradas_para("a") if e.movil_principal)
    html = _menu(env)
    panel = html[html.index('class="nav-mas-panel"'):]
    assert FRASES["colecciones"] in panel and FRASES["listas"] in panel


def test_urls_del_menu_sin_cambios():
    assert {e.clave: e.url for e in ENTRADAS} == {
        "inicio": "/ui/", "revisar": "/ui/pendientes", "biblioteca": "/ui/biblioteca",
        "mejoras": "/ui/mejoras", "colecciones": "/ui/colecciones", "listas": "/ui/listas",
        "duplicados": "/ui/auditoria", "descubrir": "/ui/descubrir", "novedades": "/ui/novedades",
        "deseados": "/ui/wishlist", "estado": "/estado", "ajustes": "/ui/ajustes"}


# ── R2. Biblioteca ────────────────────────────────────────────────────────────────────────
def test_biblioteca_sagas_con_frase(env):
    html = env.get_template("_biblioteca_auxiliar.html").render()
    assert FRASES["sagas"] in html
    assert html.index("Sagas en orden") < html.index(FRASES["sagas"])
    ident = re.search(r'href="/ui/arcos"[^>]*aria-describedby="([^"]+)"', html).group(1)
    assert f'id="{ident}"' in html
    for otra in ("colecciones", "listas", "busquedas"):
        assert FRASES[otra] not in html


def test_biblioteca_busquedas_con_frase_y_sin_hueco(env):
    plantilla = env.get_template("_busquedas_lista.html")
    una = [SimpleNamespace(url="/ui/biblioteca?q=x", nombre="Manga", recortada=False)]
    con = plantilla.render(busquedas=una, fallo=False, fuera_de_banda=False)
    assert "Búsquedas guardadas (1)" in con and FRASES["busquedas"] in con
    fallo = plantilla.render(busquedas=[], fallo=True, fuera_de_banda=False)
    assert 'href="/ui/biblioteca/busquedas">Búsquedas guardadas</a>' in fallo
    assert FRASES["busquedas"] in fallo
    vacio = plantilla.render(busquedas=[], fallo=False, fuera_de_banda=False)
    assert vacio.strip() == '<div id="busquedas-guardadas"></div>'
    # El enlace de respaldo de la propia Biblioteca (antes de que cargue el fragmento).
    origen = (PLANTILLAS / "biblioteca.html").read_text(encoding="utf-8")
    marcador = re.search(r'<div id="busquedas-guardadas".*?</div>', origen, re.S).group(0)
    assert "caption" in marcador


# ── R3. Listas y sagas ────────────────────────────────────────────────────────────────────
def test_sagas_subtitulo_sin_la_palabra_lista():
    html = _pedir("/ui/arcos")
    assert _subtitulo(html) == "La historia de un arco, en el orden en que ocurre; puede cruzar series."
    assert "Listas de lectura que cruzan series" not in html
    assert "lista" not in _subtitulo(html).lower()


def test_sagas_enlaza_a_listas():
    html = _pedir("/ui/arcos")
    assert re.search(r'¿Quieres tu propio orden\? <a href="/ui/listas">Mira Listas</a>\.', html)


def test_listas_enlaza_a_sagas():
    html = _pedir("/ui/listas")
    assert re.search(
        r'¿Buscas una historia que ya viene ordenada\? <a href="/ui/arcos">Mira Sagas en orden</a>\.', html)
    assert _subtitulo(html) == "Agrupa números concretos en el orden en que quieres leerlos."


# ── R4. «No toca tus archivos» ────────────────────────────────────────────────────────────
def _bloque(html: str, ident: str) -> str:
    return re.search(rf'<details[^>]*id="{ident}".*?</details>', html, re.S).group(0)


def test_garantia_no_toca_archivos_en_crear_y_importar():
    colecciones = _pedir("/ui/colecciones")
    texto = "Crear una colección no mueve ni cambia ningún archivo."
    bloque = _bloque(colecciones, "nueva-coleccion")
    assert bloque.index("Crear colección</button>") < bloque.index(texto)
    listas = _pedir("/ui/listas")
    texto = "Crear una lista no mueve ni cambia ningún archivo."
    bloque = _bloque(listas, "nueva-lista")
    assert bloque.index("Crear lista</button>") < bloque.index(texto)
    texto = "Solo se lee el fichero; no se mueve ni se cambia ningún archivo tuyo."
    bloque = _bloque(listas, "importar")
    assert bloque.index("Revisar el fichero</button>") < bloque.index(texto)


# ── Las frases viven una sola vez ─────────────────────────────────────────────────────────
def test_frases_unicas_en_menu_py():
    assert {
        "colecciones": FRASES["colecciones"], "listas": FRASES["listas"],
        "sagas": FRASES["sagas"], "busquedas": FRASES["busquedas"]} == menu_mod.FRASES_AGRUPACIONES
    for frase in FRASES.values():
        for p in PLANTILLAS.rglob("*.html"):
            assert frase not in p.read_text(encoding="utf-8"), f"{p.name} repite una frase a mano"
        fuentes = [p for p in (RAIZ / "src/zascarr").rglob("*.py")
                   if frase in p.read_text(encoding="utf-8")]
        assert [p.name for p in fuentes] == ["menu.py"], frase


# ── R5. Glosario ──────────────────────────────────────────────────────────────────────────
def test_glosario_recoge_las_cuatro_frases():
    texto = (RAIZ / "CLAUDE.md").read_text(encoding="utf-8")
    assert "BL-UX12" in texto and "FRASES_AGRUPACIONES" in texto
    assert "«lista» nunca nombra una saga" in texto
