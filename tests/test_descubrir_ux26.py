"""BL-UX26: en Descubrir el campo va primero y buscar por identificador no da avisos falsos."""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from zascarr.database import get_db
from zascarr.main import app
from zascarr.models import ComicTradition, MetadataSource
from zascarr.services.discovery import (
    CAPACIDAD_DETALLE,
    FUENTE_FALLO_TRANSITORIO,
    FUENTE_OK,
    FUENTE_SIN_RESULTADOS,
    DiscoveryResult,
    EstadoFuente,
)
from zascarr.services.identificadores import Identificador, ResolucionIdentificador

RAIZ = Path(__file__).resolve().parents[1]
CSS = (RAIZ / "src/zascarr/static/web.css").read_text(encoding="utf-8")
FRASE = "Busca una serie y añádela a tu biblioteca."
SIN_FUENTES = "No hay ninguna fuente activa"
CV = Identificador(MetadataSource.COMIC_VINE, "12345")


def _get(monkeypatch, url: str, *, fuentes: bool = True, resolucion=None) -> str:
    ajustes = SimpleNamespace(secret_key="secreto-de-prueba", comicvine_enabled=fuentes,
                              comicvine_api_key="k", gcd_enabled=fuentes)
    monkeypatch.setattr("zascarr.web.discovery.get_settings", lambda: ajustes)

    async def _db():
        yield SimpleNamespace()

    monkeypatch.setitem(app.dependency_overrides, get_db, _db)
    with patch("zascarr.web.discovery.DiscoveryService.resolver_identificador",
               AsyncMock(return_value=resolucion)):
        r = TestClient(app).get(url)
    assert r.status_code == 200
    return r.text


def _por_identificador(monkeypatch, resolucion, **kw) -> str:
    url = "/ui/descubrir/identificador?identificador=lo-que-escribi"
    return _get(monkeypatch, url, resolucion=resolucion, **kw)


def _estado(estado: str, motivo: str | None = None) -> EstadoFuente:
    return EstadoFuente(fuente="comic_vine", capacidad=CAPACIDAD_DETALLE, estado=estado,
                        motivo=motivo)


INVALIDO = ResolucionIdentificador(camino="invalido", motivo="Motivo de prueba.")
SIN_RESULTADO = ResolucionIdentificador(
    camino="sin_resultado", identificador=CV, motivo="Motivo de prueba.",
    estado=_estado(FUENTE_SIN_RESULTADOS, "La misma causa, contada de otra manera."))
ERROR = ResolucionIdentificador(
    camino="error", identificador=CV, motivo="Motivo de prueba.",
    estado=_estado(FUENTE_FALLO_TRANSITORIO, "Motivo de prueba."))
FALLIDAS = [INVALIDO, SIN_RESULTADO, ERROR]


def _encontrada() -> ResolucionIdentificador:
    return ResolucionIdentificador(
        camino="identificador", identificador=CV, estado=_estado(FUENTE_OK),
        motivo="Encontrada por identificador en comic_vine.",
        resultado=DiscoveryResult(
            source=MetadataSource.COMIC_VINE, external_id="12345", title="Superman",
            start_year=1987, description=None, cover_url=None,
            site_url="https://comicvine.gamespot.com/volume/4050-12345/",
            tradition_guess=ComicTradition.AMERICAN))


def _ya_local() -> ResolucionIdentificador:
    return ResolucionIdentificador(
        camino="ya_local", identificador=CV, motivo="Esa serie ya está en tu biblioteca.",
        ya_local=SimpleNamespace(id=uuid4(), title="Superman"))


def _etiqueta(html: str, clase: str) -> str:
    """La etiqueta `<details>` de esa clase."""
    return re.search(rf'<details class="{clase}"[^>]*>', html).group(0)


# ── R1 y R2: qué va primero ───────────────────────────────────────────────────────────────
def test_el_campo_va_antes_que_los_desplegables(monkeypatch):
    html = _get(monkeypatch, "/ui/descubrir")
    main = html[html.index('id="main"'):]
    orden = [main.index(x) for x in (
        'class="subtitle"', 'class="series-search"', 'id="resultados-descubrir"',
        'class="identificador-form"', 'class="alta-a-mano"', 'class="politica-detalles"',
        'class="fuentes-licencias"')]
    assert orden == sorted(orden)
    assert "<details" not in main[:main.index('class="series-search"')]


def test_las_licencias_se_conservan_y_van_al_final(monkeypatch):
    html = _get(monkeypatch, "/ui/descubrir")
    final = html[html.rindex("<details", 0, html.index('class="site-footer"')):]
    assert "Metron: datos bajo CC BY-SA 4.0; no se usan sus portadas." in final
    assert "Open Library: datos de Internet Archive" in final
    assert "Las demás fuentes enlazan su ficha y sus condiciones." in final


def test_la_frase_de_entrada_cabe_en_el_presupuesto(monkeypatch):
    html = _get(monkeypatch, "/ui/descubrir")
    frase = re.search(r'<p class="subtitle">([^<]*)</p>', html).group(1)
    assert frase == FRASE and len(frase.split()) <= 20


# ── R3: el ancho ──────────────────────────────────────────────────────────────────────────
def test_en_movil_el_campo_ocupa_el_ancho(monkeypatch):
    assert 'id="q-descubrir"' in _get(monkeypatch, "/ui/descubrir")
    css = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    antes = css[:re.search(r"#q-descubrir\s*\{[^}]*width:\s*100%", css).start()]
    assert antes[antes.rindex("@media"):].startswith("@media (max-width: 860px)")


# ── R4 y R5: «no hay fuentes», solo si es verdad ──────────────────────────────────────────
def test_sin_fuentes_sigue_el_aviso_y_el_alta_a_mano_abierta(monkeypatch):
    html = _get(monkeypatch, "/ui/descubrir", fuentes=False)
    assert SIN_FUENTES in html and 'href="/ui/ajustes"' in html
    assert " open" in _etiqueta(html, "alta-a-mano")


@pytest.mark.parametrize("resolucion", [*FALLIDAS, _encontrada(), _ya_local()],
                         ids=lambda r: r.camino)
def test_por_identificador_no_se_dice_que_no_hay_fuentes_si_las_hay(monkeypatch, resolucion):
    """Regresión: el router pasaba `buscando_en: None` y la página lo leía como «ninguna»."""
    html = _por_identificador(monkeypatch, resolucion)
    assert SIN_FUENTES not in html and 'id="buscando-descubrir"' in html
    assert " open" not in _etiqueta(html, "alta-a-mano")


def test_por_identificador_sin_fuentes_si_se_dice(monkeypatch):
    html = _por_identificador(monkeypatch, INVALIDO, fuentes=False)
    assert SIN_FUENTES in html and " open" in _etiqueta(html, "alta-a-mano")


# ── R6 a R8: después de buscar por identificador ──────────────────────────────────────────
@pytest.mark.parametrize("resolucion", FALLIDAS, ids=lambda r: r.camino)
def test_el_motivo_del_identificador_se_dice_una_vez(monkeypatch, resolucion):
    html = _por_identificador(monkeypatch, resolucion)
    assert html.count("Motivo de prueba.") == 1
    assert "contada de otra manera" not in html


def test_que_ya_esta_en_la_biblioteca_se_dice_una_vez(monkeypatch):
    html = _por_identificador(monkeypatch, _ya_local())
    assert html.count("Esa serie ya está en tu biblioteca.") == 1 and "Abrir la serie" in html


def test_el_identificador_escrito_queda_a_la_vista_si_hay_que_corregirlo(monkeypatch):
    for resolucion in FALLIDAS:
        html = _por_identificador(monkeypatch, resolucion)
        assert " open" in _etiqueta(html, "identificador-form"), resolucion.camino
        assert 'value="lo-que-escribi"' in html
    for resolucion in (_encontrada(), _ya_local()):
        html = _por_identificador(monkeypatch, resolucion)
        assert " open" not in _etiqueta(html, "identificador-form"), resolucion.camino
    assert " open" not in _etiqueta(_get(monkeypatch, "/ui/descubrir"), "identificador-form")


def test_con_la_serie_ya_en_la_biblioteca_se_puede_buscar_otra(monkeypatch):
    """El destino existe y contiene el aviso: la búsqueda siguiente lo sustituye."""
    html = _por_identificador(monkeypatch, _ya_local())
    assert html.count('id="resultados-descubrir"') == 1
    assert html.index('id="resultados-descubrir"') < html.index("Abrir la serie")
