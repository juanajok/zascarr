"""U44: Novedades abre al momento y trae la semana después."""
from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from zascarr.database import get_db
from zascarr.services.novedades import Novedad, Semana

INICIO = date(2026, 11, 16)
URL = "/ui/novedades?semana=2026-11-16"


def _pedir(monkeypatch, url=URL, *, en_memoria=False):
    from zascarr.main import app
    from zascarr.web import novedades as web

    llamadas = []

    async def _cargar(db, inicio, **kw):
        llamadas.append(inicio)
        return Semana(inicio=inicio, fin=inicio, novedades=[Novedad(
            cv_id=1, volumen_id=None, serie="Batman", numero="1", fecha=INICIO, publicado=True,
            editorial="DC", url=None, interes=False, series_id=None, fuente="Comic Vine")])

    monkeypatch.setattr(web, "cargar_semana", _cargar)
    monkeypatch.setattr(web, "semana_en_memoria", lambda inicio, **kw: en_memoria, raising=False)
    app.dependency_overrides[get_db] = lambda: object()
    try:
        return TestClient(app).get(url), llamadas
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_u44_c01_responde_sin_consultar_fuentes(monkeypatch):
    r, llamadas = _pedir(monkeypatch)
    assert r.status_code == 200 and llamadas == []
    assert "Consultando las novedades de la semana" in r.text
    assert "No hay novedades" not in r.text


def test_u44_c02_el_contenido_se_pide_por_htmx_con_sus_filtros(monkeypatch):
    r, _ = _pedir(monkeypatch, URL + "&todo=1&editorial=DC")
    html = r.text.replace("&amp;", "&")
    assert 'hx-get="/ui/novedades?semana=2026-11-16&todo=1&editorial=DC&cargar=1"' in html
    assert 'hx-trigger="load"' in html and 'hx-select="#novedades-semana"' in html
    completa, llamadas = _pedir(monkeypatch, URL + "&todo=1&cargar=1")
    assert llamadas == [INICIO] and "Batman" in completa.text
    assert 'id="novedades-semana"' in completa.text
    assert "Consultando las novedades" not in completa.text


def test_u44_c03_con_la_semana_en_memoria_sale_completa(monkeypatch):
    r, llamadas = _pedir(monkeypatch, URL + "&todo=1", en_memoria=True)
    assert llamadas == [INICIO] and "Batman" in r.text
    assert "hx-select=\"#novedades-semana\"" not in r.text


def test_u44_c03_en_memoria_exige_todas_las_fuentes_encendidas(monkeypatch):
    from types import SimpleNamespace

    from zascarr.services import novedades, novedades_es

    hoy = date(2026, 11, 18)
    ajustes = SimpleNamespace(comicvine_enabled=False, comicvine_api_key="")
    monkeypatch.setattr(novedades, "get_settings", lambda: ajustes)
    novedades.limpiar_cache()
    novedades_es.limpiar_cache()
    try:
        assert novedades.semana_en_memoria(INICIO, hoy=hoy) is False
        ahora = novedades.time.monotonic()
        novedades_es._CACHE[hoy] = (ahora, novedades_es.ResultadoES())
        assert novedades.semana_en_memoria(INICIO, hoy=hoy) is True
        ajustes.comicvine_enabled, ajustes.comicvine_api_key = True, "x"
        assert novedades.semana_en_memoria(INICIO, hoy=hoy) is False
        novedades._CACHE[INICIO] = (ahora, [])
        assert novedades.semana_en_memoria(INICIO, hoy=hoy) is True
    finally:
        novedades.limpiar_cache()
        novedades_es.limpiar_cache()


def test_u44_c04_sin_javascript_hay_un_enlace(monkeypatch):
    r, _ = _pedir(monkeypatch)
    html = r.text.replace("&amp;", "&")
    dentro = html.split('id="novedades-semana"')[1].split("<noscript>")[1].split("</noscript>")[0]
    assert 'href="/ui/novedades?semana=2026-11-16&cargar=1"' in dentro
    assert "Ver las novedades" in dentro
