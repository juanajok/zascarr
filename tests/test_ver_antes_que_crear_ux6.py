"""BL-UX6: Colecciones y Listas muestran lo que tienes antes del alta."""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from zascarr.database import get_db
from zascarr.main import app
from zascarr.services.colecciones import ColeccionResumen, ResultadoColeccion
from zascarr.services.listas_lectura import ListaInvalidaError

CSS = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
PANTALLAS = [("colecciones", "Nueva colección", "nueva-coleccion"),
             ("listas", "Nueva lista", "nueva-lista")]


def _colecciones(n: int):
    return [ColeccionResumen(f"c{i}", f"Colección {i}", None, "heredar", 1) for i in range(n)]


def _listas(n: int):
    return [SimpleNamespace(id=f"l{i}", nombre=f"Lista {i}", leidos=0, total=1, descripcion=None)
            for i in range(n)]


def _pedir(metodo: str, url: str, n: int = 1, **kw):
    async def _db():
        yield SimpleNamespace(commit=AsyncMock(), rollback=AsyncMock(),
                              get=AsyncMock(return_value=None))

    app.dependency_overrides[get_db] = _db
    try:
        with patch("zascarr.web.colecciones.listar_colecciones",
                   AsyncMock(return_value=_colecciones(n))), \
             patch("zascarr.services.listas_lectura.listar",
                   AsyncMock(return_value=_listas(n))):
            return TestClient(app).request(metodo, url, **kw)
    finally:
        app.dependency_overrides.pop(get_db, None)


def _html(url: str, n: int = 1) -> str:
    r = _pedir("GET", url, n)
    assert r.status_code == 200
    return r.text


def _principal(html: str) -> str:
    return html[html.index("<h1"):html.index("</main>")]


def _abierto(html: str, ident: str) -> bool:
    etiqueta = re.search(rf'<details[^>]*id="{ident}"[^>]*>', html)
    assert etiqueta, ident
    return re.search(r"\sopen[\s>]", etiqueta.group(0)) is not None


def _principales(html: str) -> int:
    """Botones principales visibles: los de un `<details>` cerrado no cuentan."""
    visible = re.sub(r"<details(?![^>]*\sopen[\s>])[^>]*>.*?</details>", "",
                     _principal(html), flags=re.S)
    return len(re.findall(r'class="[^"]*\bprimary\b', visible))


# R1
def test_colecciones_lista_antes_que_formulario():
    html = _html("/ui/colecciones")
    assert html.index("Tus colecciones</h2>") < html.index('id="nueva-coleccion"')
    assert html.index('id="nueva-coleccion"') < html.index('class="colecciones-lista"')


def test_listas_lista_antes_que_formularios():
    html = _html("/ui/listas")
    cabecera = html.index("Tus listas</h2>")
    assert cabecera < html.index('id="nueva-lista"') < html.index('class="listas-indice"')
    assert cabecera < html.index('id="importar"') < html.index('class="listas-indice"')


@pytest.mark.parametrize("pantalla,n,texto", [
    ("colecciones", 1, "1 colección"), ("colecciones", 12, "12 colecciones"),
    ("listas", 1, "1 lista"), ("listas", 3, "3 listas")])
def test_recuento_singular_y_plural(pantalla, n, texto):
    html = _html(f"/ui/{pantalla}", n)
    assert re.search(rf'class="muted lista-recuento">{texto}<', html)
    assert re.search(r"\.lista-recuento\s*\{[^}]*tabular-nums", CSS)


@pytest.mark.parametrize("pantalla", ["colecciones", "listas"])
def test_sin_elementos_no_hay_recuento(pantalla):
    assert "lista-recuento" not in _html(f"/ui/{pantalla}", 0)


# R2
@pytest.mark.parametrize("url,etiquetas", [
    ("/ui/colecciones", ["Nueva colección"]),
    ("/ui/listas", ["Nueva lista", "Importar una lista"])])
def test_acciones_de_cabecera_son_details_neutros(url, etiquetas):
    html = _html(url)
    for etiqueta in etiquetas:
        assert f'<summary class="btn">{etiqueta}</summary>' in html
        assert f">{etiqueta}</h2>" not in html


def test_formulario_cerrado_por_defecto():
    assert not _abierto(_html("/ui/colecciones"), "nueva-coleccion")
    html = _html("/ui/listas")
    assert not _abierto(html, "nueva-lista") and not _abierto(html, "importar")


def test_abrir_nueva_abre_el_alta():
    assert _abierto(_html("/ui/colecciones?abrir=nueva"), "nueva-coleccion")
    html = _html("/ui/listas?abrir=nueva")
    assert _abierto(html, "nueva-lista") and not _abierto(html, "importar")
    html = _html("/ui/listas?abrir=importar")
    assert _abierto(html, "importar") and not _abierto(html, "nueva-lista")


def test_abrir_valor_desconocido_se_ignora():
    assert not _abierto(_html("/ui/colecciones?abrir=importar"), "nueva-coleccion")
    html = _html("/ui/listas?abrir=1")
    assert not _abierto(html, "nueva-lista") and not _abierto(html, "importar")


def test_error_al_crear_coleccion_reabre_el_formulario():
    fallo = ResultadoColeccion(False, errores={"name": "Ya existe una colección con ese nombre."})
    with patch("zascarr.web.colecciones.crear_coleccion", AsyncMock(return_value=fallo)):
        r = _pedir("POST", "/ui/colecciones/nueva", data={"name": "Grapas"})
    assert _abierto(r.text, "nueva-coleccion")
    assert 'value="Grapas"' in r.text and "Ya existe una colección" in r.text


def test_error_al_crear_lista_reabre_el_formulario():
    with patch("zascarr.services.listas_lectura.crear",
               AsyncMock(side_effect=ListaInvalidaError("Ponle un nombre a la lista."))):
        r = _pedir("POST", "/ui/listas/nueva", data={"name": "Mi orden"})
    assert r.status_code == 400
    assert _abierto(r.text, "nueva-lista") and not _abierto(r.text, "importar")
    assert 'value="Mi orden"' in r.text and "Ponle un nombre" in r.text


def test_error_al_importar_reabre_importar():
    r = _pedir("POST", "/ui/listas/importar")
    assert r.status_code == 400
    assert _abierto(r.text, "importar") and not _abierto(r.text, "nueva-lista")


def test_destino_abre_importar():
    html = _html("/ui/listas?destino=00000000-0000-0000-0000-000000000001")
    assert _abierto(html, "importar") and not _abierto(html, "nueva-lista")


def test_volver_a_subir_enlaza_importar_abierto():
    plantilla = Path("src/zascarr/web/templates/lista_importar.html").read_text(encoding="utf-8")
    assert 'href="/ui/listas?abrir=importar#importar"' in plantilla


def test_crear_es_principal_y_revisar_neutro():
    assert 'class="btn primary" type="submit">Crear colección<' in _html("/ui/colecciones")
    html = _html("/ui/listas")
    assert 'type="submit" class="btn primary">Crear lista<' in html
    assert 'type="submit" class="btn">Revisar el fichero<' in html


# R3
def test_colecciones_vacio_con_accion_principal_misma_etiqueta():
    html = _html("/ui/colecciones", 0)
    assert "Todavía no hay colecciones</h3>" in html
    assert ('<a class="btn primary" href="/ui/colecciones?abrir=nueva#nueva-coleccion">'
            "Nueva colección</a>") in html


def test_listas_vacio_con_accion_principal_misma_etiqueta():
    html = _html("/ui/listas", 0)
    assert "Todavía no tienes listas</h3>" in html
    assert "Crea una y añade números desde su ficha, o importa un fichero CBL." in html
    assert ('<a class="btn primary" href="/ui/listas?abrir=nueva#nueva-lista">'
            "Nueva lista</a>") in html
    assert '<summary class="btn">Importar una lista</summary>' in html


@pytest.mark.parametrize("pantalla,etiqueta,ident", PANTALLAS)
def test_vacio_sin_accion_si_el_alta_esta_abierta(pantalla, etiqueta, ident):
    html = _html(f"/ui/{pantalla}?abrir=nueva", 0)
    assert 'class="empty-state"' in html
    assert f'href="/ui/{pantalla}?abrir=nueva#{ident}"' not in html


@pytest.mark.parametrize("pantalla,etiqueta,ident", PANTALLAS)
def test_css_oculta_la_accion_del_vacio_al_abrir_el_alta(pantalla, etiqueta, ident):
    assert re.search(
        r"\.lista-alta:has\(\.alta-nueva\[open\]\)\s*~\s*\.empty-state \.btn\s*\{\s*display: none",
        CSS)
    assert re.search(rf'<details class="alta alta-nueva" id="{ident}"', _html(f"/ui/{pantalla}"))


@pytest.mark.parametrize("pantalla,etiqueta,ident", PANTALLAS)
def test_un_solo_principal_en_cada_estado(pantalla, etiqueta, ident):
    assert _principales(_html(f"/ui/{pantalla}", 0)) == 1
    assert _principales(_html(f"/ui/{pantalla}", 2)) == 0
    assert _principales(_html(f"/ui/{pantalla}?abrir=nueva", 0)) == 1
    assert _principales(_html(f"/ui/{pantalla}?abrir=nueva", 2)) == 1
