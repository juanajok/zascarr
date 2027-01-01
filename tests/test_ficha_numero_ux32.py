# ruff: noqa: E501
"""BL-UX32: la ficha de un número dice de qué serie es y de qué trata, arriba.

Especificación: docs/design/especificacion-BL-UX32.md, contrato 8 a 12.
"""
from __future__ import annotations

import re
from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from tests.test_web_ficha_447 import _issue, _serie
from tests.test_web_series import FakeExecResult, FakeSession, use_fake_session
from zascarr.models import FileFormat
from zascarr.web import series as web_series


@pytest.fixture(autouse=True)
def _sin_pedir(monkeypatch):
    """Aquí no se mira si el número se puede pedir: U54 tiene sus pruebas con Postgres real."""
    async def _estado(self, issue):
        return "en_biblioteca"
    monkeypatch.setattr("zascarr.services.wishlist.WishlistService.estado_de_numero", _estado)


def _pedir(serie, issue) -> str:
    with use_fake_session(FakeSession([FakeExecResult([issue]), FakeExecResult([serie]),
                                       FakeExecResult([])])) as cliente:
        r = cliente.get(f"/ui/series/{serie.id}/numero/{issue.id}")
    assert r.status_code == 200
    return r.text


def _cabecera(html: str) -> str:
    return re.search(r'<div class="issue-titulos">(.*?)</div>', html, re.S).group(1)


def _archivo():
    return SimpleNamespace(id=uuid4(), file_name="Thorgal 03.cbz", file_format=FileFormat.CBZ,
                           file_size_bytes=2 * 1048576, is_missing=False)


# ── 8: la serie, encima del título (E4) ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize("anio,texto", [(1977, "Thorgal (1977)"), (None, "Thorgal")])
def test_la_serie_va_encima_y_enlaza(anio, texto):
    serie = _serie(start_year=anio)
    cabecera = _cabecera(_pedir(serie, _issue(series_id=serie.id)))
    enlace = f'<p class="titulo-frase issue-serie"><a href="/ui/series/{serie.id}">{texto}</a></p>'
    assert enlace in cabecera
    assert cabecera.index(enlace) < cabecera.index("<h1>Número 3</h1>")


def test_el_ano_no_se_repite():
    """En la Pi, «Forever Evil (2013)» ya lo lleva en el título."""
    serie = _serie(title="Forever Evil (2013)", start_year=2013)
    cabecera = _cabecera(_pedir(serie, _issue(series_id=serie.id)))
    assert ">Forever Evil (2013)</a>" in cabecera and "(2013) (2013)" not in cabecera


# ── 9: fecha y páginas (D3) ──────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("fecha,paginas,linea", [
    (date(2011, 8, 31), 43, "31 de agosto de 2011 · 43 páginas"),
    (date(2011, 8, 31), None, "31 de agosto de 2011"),
    (None, 43, "43 páginas"),
    (None, None, None),
])
def test_fecha_y_paginas_en_la_cabecera(fecha, paginas, linea):
    serie = _serie()
    html = _pedir(serie, _issue(series_id=serie.id, release_date=fecha, page_count=paginas))
    assert "Todo lo que ZascArr sabe" not in html
    cabecera = _cabecera(html)
    if linea is None:
        assert "series-intro" not in cabecera
    else:
        assert f'<p class="series-intro">{linea}</p>' in cabecera


# ── 10: la sinopsis (D2) ─────────────────────────────────────────────────────────────────────────────


def test_con_sinopsis_va_tras_la_cabecera():
    serie = _serie()
    html = _pedir(serie, _issue(series_id=serie.id, files=[_archivo()]))
    assert html.count('id="issue-sinopsis-titulo"') == 1
    assert (html.index('class="issue-acciones"') < html.index('id="issue-sinopsis-titulo"')
            < html.index("Thorgal llega a un país.") < html.index('id="tu-lectura-titulo"')
            < html.index('id="issue-datos-titulo"'))


@pytest.mark.parametrize("sinopsis", [None, "", "<p> </p>"])
def test_sin_sinopsis_se_queda_en_su_sitio(sinopsis):
    serie = _serie()
    html = _pedir(serie, _issue(series_id=serie.id, synopsis=sinopsis))
    assert html.count('id="issue-sinopsis-titulo"') == 1
    assert (html.index('id="tu-lectura-titulo"') < html.index('id="issue-datos-titulo"')
            < html.index("No consta todavía la sinopsis.") < html.index('id="issue-autores-titulo"'))


@pytest.mark.parametrize("sinopsis,antes_de_tu_lectura", [("Un país.", True), (None, False)])
def test_el_aviso_de_fandom_acompana_a_la_sinopsis_una_vez(sinopsis, antes_de_tu_lectura):
    serie = _serie()
    html = _pedir(serie, _issue(series_id=serie.id, synopsis=sinopsis, metadata_source="fandom_dc",
                                fandom_dc_slug="Thorgal Vol 1 3"))
    assert html.count("Parte de los datos de este número viene de") == 1
    aviso = html.index("Parte de los datos de este número viene de")
    assert (aviso < html.index('id="tu-lectura-titulo"')) is antes_de_tu_lectura
    assert aviso < html.index('id="issue-sinopsis-titulo"') or antes_de_tu_lectura


# ── 11: Colecciones ──────────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("con_datos", [True, False])
def test_colecciones_al_final_y_solo_si_hay(monkeypatch, con_datos):
    serie = _serie()
    vacio = {"synopsis": None, "release_date": None, "page_count": None}
    issue = _issue(series_id=serie.id, **({} if con_datos else vacio))
    sin = _pedir(serie, issue)
    assert "colecciones-numero" not in sin and "ninguna colección" not in sin
    monkeypatch.setattr(web_series, "colecciones_de_serie",
                        AsyncMock(return_value=[SimpleNamespace(id=uuid4(), name="Grapas")]))
    con = _pedir(serie, issue)
    assert con.count('id="colecciones-numero"') == 1 and "Grapas" in con
    anterior = 'id="issue-archivos-titulo"' if con_datos else "Todavía no hay información de este número"
    assert con.index(anterior) < con.index('id="colecciones-numero"')


# ── 12: Tu lectura (E5) ──────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("legible,ayuda", [
    (True, "El lector guarda por dónde vas. Márcalo como leído cuando lo termines."),
    (False, "Márcalo cuando lo termines."),
])
def test_la_ayuda_de_lectura_segun_haya_archivo_legible(monkeypatch, legible, ayuda):
    serie = _serie()
    archivo = SimpleNamespace(id=str(uuid4()), nombre="Thorgal 03.cbz", formato="cbz")
    monkeypatch.setattr(web_series, "archivo_por_defecto",
                        AsyncMock(return_value=archivo if legible else None))
    html = _pedir(serie, _issue(series_id=serie.id))
    assert "no lee el archivo" not in html
    bloque = html[html.index('id="tu-lectura-titulo"'):html.index('id="issue-datos-titulo"')]
    assert f'<p class="muted">{ayuda}</p>' in bloque
