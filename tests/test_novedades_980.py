"""#980: Novedades enseña antes lo tuyo y con menos ruido (especificacion-novedades-980.md)."""
from __future__ import annotations

import re
from datetime import date
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from zascarr.database import get_db
from zascarr.models import WishlistPolicy
from zascarr.services import novedades as servicio
from zascarr.services.novedades import Novedad, Semana, construir_semana, etiqueta_semana_corta

INICIO = date(2026, 11, 16)
FIN = date(2026, 11, 22)
URL = "/ui/novedades?semana=2026-11-16"


def _nov(serie, *, propia=False, interes=False, fecha=INICIO, publicado=True, **kw):
    return Novedad(
        cv_id=1, volumen_id=None, serie=serie, numero="1", fecha=fecha, publicado=publicado,
        editorial=kw.pop("editorial", "DC Comics"), url=None, interes=interes,
        series_id=uuid4() if propia else None, **kw)


def _html(monkeypatch, novedades, url=URL, **semana):
    from zascarr.main import app
    from zascarr.web import novedades as web

    async def _cargar(db, inicio, **kw):
        return Semana(inicio=INICIO, fin=FIN, novedades=list(novedades), **semana)

    monkeypatch.setattr(web, "cargar_semana", _cargar)
    app.dependency_overrides[get_db] = lambda: object()
    try:
        r = TestClient(app).get(f"{url}&cargar=1")
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert r.status_code == 200
    return r.text.split('id="novedades-semana"', 1)[1].split("</main>", 1)[0], r.text


class _SinFilas:
    async def execute(self, _consulta):
        return SimpleNamespace(all=lambda: [])


def _fuentes(monkeypatch, *, encendido, clave):
    from zascarr.services.novedades_es import ResultadoES

    async def _es(**kw):
        return ResultadoES(filas=[SimpleNamespace(
            titulo="Conan 1", fecha=INICIO, url=None, fuente="Panini", editorial="Panini Comics")])

    monkeypatch.setattr(servicio, "get_settings", lambda: SimpleNamespace(
        comicvine_enabled=encendido, comicvine_api_key=clave, covers_cache_path="/nada"))
    monkeypatch.setattr(servicio, "cargar_novedades_es", _es)


# ── NV-1 ────────────────────────────────────────────────────────────────────
async def test_nv1_fuente_apagada_se_distingue_de_la_fallida(monkeypatch):
    _fuentes(monkeypatch, encendido=False, clave="")
    semana = await servicio.cargar_semana(_SinFilas(), INICIO)
    assert semana.fuentes_apagadas == ("Comic Vine",) and semana.fuentes_fallidas == ()
    _fuentes(monkeypatch, encendido=True, clave="")
    semana = await servicio.cargar_semana(_SinFilas(), INICIO)
    assert semana.fuentes_apagadas == () and semana.fuentes_fallidas == ("Comic Vine",)


@pytest.mark.parametrize("extra", ["", "&todo=1", "&todo=1&editorial=DC Comics"])
def test_nv1_el_aviso_sobrevive_a_los_filtros(monkeypatch, extra):
    html, _ = _html(monkeypatch, [_nov("Batman", propia=True)], URL + extra,
                    fuentes_apagadas=("Comic Vine",))
    assert "Comic Vine está apagado" in html and "EE. UU." in html
    assert 'href="/ui/ajustes#ajustes-fuentes"' in html
    assert "No se pudo consultar" not in html


def test_nv1_sin_fuentes_apagadas_no_hay_aviso(monkeypatch):
    html, _ = _html(monkeypatch, [_nov("Batman", propia=True)])
    assert "está apagado" not in html


# ── NV-2 ────────────────────────────────────────────────────────────────────
def test_nv2_etiqueta_corta_de_semana():
    assert etiqueta_semana_corta(INICIO) == "16–22 nov"
    assert etiqueta_semana_corta(date(2026, 11, 30)) == "30 nov – 6 dic"
    assert etiqueta_semana_corta(date(2026, 12, 28)) == "28 dic 2026 – 3 ene 2027"


def test_nv2_la_semana_va_en_una_fila_y_los_filtros_plegados(monkeypatch):
    html, _ = _html(monkeypatch, [_nov("Batman", propia=True)])
    nav = html.split('class="semana-nav"', 1)[1].split("</div>", 1)[0]
    assert "16–22 nov" in nav
    assert 'aria-label="Semana anterior"' in nav and 'aria-label="Semana siguiente"' in nav
    filtros = re.search(r'<details class="novedades-filtros"([^>]*)>(.*?)</details>', html, re.S)
    assert filtros and "open" not in filtros.group(1)
    assert 'name="semana"' in filtros.group(2) and 'name="editorial"' in filtros.group(2)
    assert html.index("semana-nav") < html.index("de tus series") < html.index("novedades-filtros")


def test_nv2_los_filtros_se_abren_con_editorial_activa(monkeypatch):
    html, _ = _html(monkeypatch, [_nov("Batman", propia=True)], URL + "&editorial=DC Comics")
    assert re.search(r'<details class="novedades-filtros" open', html)


# ── NV-4 ────────────────────────────────────────────────────────────────────
def test_nv4_anunciado_y_publicado_solo_en_el_dia(monkeypatch):
    jueves = date(2026, 11, 19)
    html, _ = _html(monkeypatch, [
        _nov("Batman", propia=True), _nov("Superman", propia=True),
        _nov("Flash", propia=True, fecha=jueves, publicado=False),
        _nov("Robin", propia=True, fecha=jueves, publicado=False)])
    titulos = re.findall(r"<h2[^>]*>(.*?)</h2>", html, re.S)
    assert ["Publicado" in t for t in titulos] == [True, False]
    assert ["Anunciado" in t for t in titulos] == [False, True]
    assert html.count("Publicado") == 1 and html.count("Anunciado") == 1


# ── NV-5 ────────────────────────────────────────────────────────────────────
def test_nv5_primero_lo_que_sigues_sin_tocar_la_api():
    lote = [_nov("Ajena"), _nov("Mía", propia=True), _nov("Seguida", propia=True, interes=True)]
    semana = Semana(inicio=INICIO, fin=FIN, novedades=lote)
    assert [n.serie for n in semana.dias[0][1]] == ["Seguida", "Mía", "Ajena"]
    assert [n.serie for n in semana.novedades] == ["Ajena", "Mía", "Seguida"]


# ── NV-6 ────────────────────────────────────────────────────────────────────
def test_nv6_buscar_en_descubrir_solo_en_las_ajenas(monkeypatch):
    html, _ = _html(monkeypatch, [_nov("Batman", propia=True), _nov("Zot & Cía")], URL + "&todo=1")
    enlaces = re.findall(r'href="(/ui/descubrir\?q=[^"]*)"', html)
    assert enlaces == ["/ui/descubrir?q=Zot%20%26%20C%C3%ADa"]
    assert "Buscar en Descubrir" in html


# ── NV-7 ────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize(("dato", "esperado"), [
    ("2026-11-12", date(2026, 11, 12)), (None, None), ("", None), ("pronto", None)])
def test_nv7_store_date_de_comic_vine(dato, esperado):
    item = {"id": 1, "issue_number": "1", "cover_date": "2026-11-17", "store_date": dato,
            "site_detail_url": None, "volume": {"id": 1, "name": "Batman"}}
    serie = SimpleNamespace(id=uuid4(), title="Batman", comic_vine_id=1,
                            wishlist_policy=WishlistPolicy.NONE, publisher_name=None)
    semana = construir_semana([item], inicio=INICIO, series=[serie], wishlist_series=set())
    assert semana.novedades[0].venta == esperado


def test_nv7_la_pantalla_distingue_portada_y_venta(monkeypatch):
    html, pagina = _html(monkeypatch, [_nov("Batman", propia=True, venta=date(2026, 11, 12)),
                                       _nov("Flash", propia=True)])
    assert html.count("A la venta el 12 de noviembre") == 1 and html.count("A la venta") == 1
    assert "fecha de portada" in pagina and "fecha de venta" in pagina


# ── NV-8 ────────────────────────────────────────────────────────────────────
def test_nv8_entrada_breve_y_sin_leyenda(monkeypatch):
    _, pagina = _html(monkeypatch, [_nov("Batman", propia=True)])
    entrada = re.search(r'<p class="subtitle">(.*?)</p>', pagina, re.S).group(1)
    assert len(entrada.split()) <= 17 and "biblioteca" in entrada
    assert "todavía no ha salido" not in pagina


# ── NV-9 a NV-12: estados vacíos y de error ─────────────────────────────────
@pytest.mark.parametrize(("lote", "extra", "titulo"), [
    ([], "", "No hay novedades disponibles esta semana."),
    ([_nov("Ajena")], "", "No hemos encontrado novedades de tus series esta semana."),
    ([_nov("Ajena")], "&todo=1&editorial=Otra", "No hay novedades para esta editorial."),
])
def test_nv9_titulos_de_los_vacios_en_frase(monkeypatch, lote, extra, titulo):
    html, _ = _html(monkeypatch, lote, URL + extra)
    assert re.search(r'<h2 class="titulo-frase">' + re.escape(titulo), html)


def test_nv10_la_semana_vacia_lleva_a_la_siguiente(monkeypatch):
    html, _ = _html(monkeypatch, [], URL + "&todo=1")
    vacio = html.split('class="empty-state"', 1)[1].split("</div>", 1)[0].replace("&amp;", "&")
    assert 'href="/ui/novedades?semana=2026-11-23&todo=1"' in vacio
    assert "Ver la semana siguiente" in vacio


@pytest.mark.parametrize(("encendido", "clave", "fallidas"), [
    (False, "", ("Norma", "Panini")), (True, "", ("Comic Vine", "Norma", "Panini"))])
async def test_nv11_si_fallan_todas_es_un_error_que_las_nombra(
        monkeypatch, encendido, clave, fallidas):
    from zascarr.services.novedades_es import ResultadoES

    async def _es(**kw):
        return ResultadoES(fallos=("Norma", "Panini"))

    _fuentes(monkeypatch, encendido=encendido, clave=clave)
    monkeypatch.setattr(servicio, "cargar_novedades_es", _es)
    with pytest.raises(servicio.NovedadesError) as exc:
        await servicio.cargar_semana(_SinFilas(), INICIO)
    assert all(f in str(exc.value) for f in fallidas)


def test_nv11_el_error_ofrece_reintentar(monkeypatch):
    from zascarr.main import app
    from zascarr.web import novedades as web

    async def _falla(db, inicio, **kw):
        raise servicio.NovedadesError("No se pudo consultar: Norma.")

    monkeypatch.setattr(web, "cargar_semana", _falla)
    app.dependency_overrides[get_db] = lambda: object()
    try:
        r = TestClient(app).get(URL + "&todo=1&cargar=1")
    finally:
        app.dependency_overrides.pop(get_db, None)
    html = r.text.replace("&amp;", "&")
    assert 'href="/ui/novedades?semana=2026-11-16&todo=1">Volver a intentarlo</a>' in html


def test_nv12_fuente_caida_y_semana_vacia(monkeypatch):
    html, _ = _html(monkeypatch, [], fuentes_fallidas=("Norma",))
    assert "No se pudo consultar: Norma" in html and "puede que falten novedades" in html
    assert "El resto de la semana sí se muestra" not in html
