# ruff: noqa: E501
"""#447 web: ficha de serie y de número con TestClient (sin red)."""
from __future__ import annotations

import re
from datetime import date
from html import unescape
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from tests.test_web_series import FakeExecResult, FakeSession, make_series, use_fake_session
from zascarr.models import CreatorRole, FileFormat
from zascarr.services.series import Huecos


@pytest.fixture(autouse=True)
def _sin_pedir(monkeypatch):
    """Aquí no se mira si el número se puede pedir: U54 tiene sus pruebas con Postgres real."""
    async def _estado(self, issue):
        return "en_biblioteca"
    monkeypatch.setattr("zascarr.services.wishlist.WishlistService.estado_de_numero", _estado)


def _issue(**extra):
    base = dict(id=uuid4(), series_id=uuid4(), issue_number="3", title="El país Qâ",
                release_date=date(1981, 6, 1), page_count=48,
                synopsis="<p>Thorgal <b>llega</b> a un país.</p>", metadata_source="manual",
                credits=[], files=[])
    base.update(extra)
    return SimpleNamespace(**base)


def _serie(**extra):
    base = dict(id=uuid4(), title="Thorgal", start_year=1977, end_year=2000,
                publisher=SimpleNamespace(name="Norma"), description="<p>Una serie.</p>",
                metadata_source="comic_vine", locked_fields=[], metadata_={},
                total_issues=None, tradition=None)
    base.update(extra)
    return SimpleNamespace(**base)


def test_ficha_de_numero_muestra_texto_plano_autores_y_archivos():
    serie = _serie()
    issue = _issue(series_id=serie.id, credits=[
        SimpleNamespace(role=CreatorRole.WRITER,
                        creator=SimpleNamespace(name="Ana", metadata_source="manual")),
        SimpleNamespace(role=CreatorRole.PENCILER,
                        creator=SimpleNamespace(name="Bea", metadata_source="manual")),
    ], files=[
        SimpleNamespace(id=uuid4(), file_name="Thorgal 03.cbz", file_format=FileFormat.CBZ,
                        file_size_bytes=2 * 1048576, is_missing=False),
    ])
    with use_fake_session(FakeSession([FakeExecResult([issue]), FakeExecResult([serie]), FakeExecResult([])])) as client:
        r = client.get(f"/ui/series/{serie.id}/numero/{issue.id}")
    assert r.status_code == 200
    assert "Número 3" in r.text and "El país Qâ" in r.text
    assert f"/ui/series/{serie.id}/numero/{issue.id}/portada.jpg" in r.text
    assert f"/ui/series/{serie.id}/portada?v=2" not in r.text
    assert "Editorial" in r.text and "Norma" in r.text
    assert "Publicación" in r.text and "1 de junio de 1981" in r.text
    assert "Thorgal llega a un país." in r.text
    assert "<b>llega</b>" not in r.text
    assert "Guion" in r.text and "Dibujo" in r.text
    assert "Thorgal 03.cbz" in r.text
    assert "De dónde sale cada dato" in r.text
    assert "Puesto a mano" in r.text
    assert "Origen no registrado" not in r.text
    assert "None" not in r.text


def test_ficha_de_numero_muestra_colecciones_de_su_serie():
    from types import SimpleNamespace as NS
    from unittest.mock import patch

    serie = _serie()
    issue = _issue(series_id=serie.id)
    with patch("zascarr.web.series.colecciones_de_serie",
               AsyncMock(return_value=[NS(id=uuid4(), name="Grapas")])):
        with use_fake_session(FakeSession([FakeExecResult([issue]), FakeExecResult([serie]),
                                           FakeExecResult([])])) as client:
            r = client.get(f"/ui/series/{serie.id}/numero/{issue.id}")
    assert r.status_code == 200
    assert "Colecciones" in r.text and "Grapas" in r.text
    assert "Este número está en las colecciones de su serie." in r.text


def test_ficha_de_numero_sin_datos_dice_que_falta():
    serie = _serie(publisher=None, start_year=None, end_year=None)
    issue = _issue(series_id=serie.id, synopsis=None, release_date=None, page_count=None,
                   title=None, metadata_source=None)
    with use_fake_session(FakeSession([FakeExecResult([issue]), FakeExecResult([serie]), FakeExecResult([])])) as client:
        r = client.get(f"/ui/series/{serie.id}/numero/{issue.id}")
    assert r.status_code == 200
    assert "Todavía no hay información de este número" in r.text
    assert "No consta todavía" not in r.text
    assert "None" not in r.text


def test_ficha_de_serie_incluye_bloque_y_ordena_sin_romper():
    serie = make_series(total_issues=3)
    with use_fake_session(FakeSession([FakeExecResult([serie])]
                                      + [FakeExecResult([])] * 12)) as client:
        r = client.get(f"/ui/series/{serie.id}")
    assert r.status_code == 200
    assert "Sobre esta serie" in r.text
    assert "Autores principales" in r.text
    assert "No consta todavía" in r.text
    # La acción principal sigue antes del bloque nuevo (presupuesto #208/#304).
    assert r.text.index("Añadir números del disco") < r.text.index("Sobre esta serie")


def test_ficha_de_numero_404_y_no_store():
    serie = _serie()
    with use_fake_session(FakeSession([FakeExecResult([])])) as client:
        r = client.get(f"/ui/series/{serie.id}/numero/{uuid4()}")
    assert r.status_code == 404
    # La ruta de una ficha existente no-store se comprueba en el caso 200.
    issue = _issue(series_id=serie.id)
    with use_fake_session(FakeSession([FakeExecResult([issue]), FakeExecResult([serie]), FakeExecResult([])])) as client:
        ok = client.get(f"/ui/series/{serie.id}/numero/{issue.id}")
    assert ok.status_code == 200 and ok.headers["cache-control"] == "no-store"


def test_ficha_de_numero_atribuye_a_fandom_con_articulo_y_licencia():
    """SCR2 (AC-03/AC-16): un número traído de una wiki enlaza su página y la licencia."""
    serie = _serie()
    issue = _issue(series_id=serie.id, metadata_source="fandom_dc",
                   fandom_dc_slug="Thorgal Vol 1 3")
    with use_fake_session(FakeSession([FakeExecResult([issue]), FakeExecResult([serie]),
                                      FakeExecResult([])])) as client:
        r = client.get(f"/ui/series/{serie.id}/numero/{issue.id}")
    assert r.status_code == 200
    assert 'href="https://dc.fandom.com/wiki/Thorgal_Vol_1_3"' in r.text
    assert 'href="https://creativecommons.org/licenses/by-sa/3.0/"' in r.text
    assert "DC Database" in r.text and "Creative Commons BY-SA 3.0" in r.text
    assert "La portada no está incluida en esa licencia." in r.text


def test_ficha_de_numero_parcial_sin_autores_ni_archivos():
    serie = _serie()
    issue = _issue(series_id=serie.id, credits=[], files=[])
    with use_fake_session(FakeSession([FakeExecResult([issue]), FakeExecResult([serie]), FakeExecResult([])])) as client:
        r = client.get(f"/ui/series/{serie.id}/numero/{issue.id}")
    assert r.status_code == 200
    assert "No constan todavía los autores" in r.text
    assert "No hay ningún archivo vinculado" in r.text
    assert "Todavía no hay información de este número" not in r.text


def test_series_fuentes_sigue_dentro_de_la_cabecera_y_chip_con_sr():
    serie = make_series(total_issues=1)
    with use_fake_session(FakeSession([FakeExecResult([serie])]
                                      + [FakeExecResult([])] * 12)) as client:
        r = client.get(f"/ui/series/{serie.id}")
    html = r.text
    assert html.index("Aviso legal") < html.index("Sobre esta serie")
    # Sin autores, la nota de procedencia no tiene nada que explicar (revisión del 2026-11-21).
    assert "Los que más números firman" not in html
    # La altura de 40 px se comprueba por selector en test_web_css_contraste.


def test_procedencia_de_autores_muestra_nombres_y_origen(monkeypatch):
    from zascarr.services.ficha_numero import AutorPrincipal, FichaSerie
    from zascarr.web import series as web_series
    serie = make_series(total_issues=1)
    ficha = FichaSerie(serie=serie, sinopsis="", autores={
        "writer": [AutorPrincipal(nombre="Ana", papel="writer", numeros=3)]},
        origen_autores="Comic Vine", autores_texto="Guion: Ana")
    monkeypatch.setattr(web_series, "cargar_ficha_serie", AsyncMock(return_value=ficha))
    with use_fake_session(FakeSession([FakeExecResult([serie])]
                                      + [FakeExecResult([])] * 12)) as client:
        r = client.get(f"/ui/series/{serie.id}")
    assert "Guion: Ana" in r.text
    assert "Comic Vine" in r.text


def test_hrefs_de_chip_y_archivo_por_numero(monkeypatch):

    from zascarr.services.archivos_por_numero import NumeroConArchivos
    from zascarr.services.ficha_numero import FichaSerie, NumeroEnlace
    from zascarr.web import series as web_series
    serie = make_series(total_issues=1)
    ficha = FichaSerie(serie=serie, sinopsis="", numeros=[
        NumeroEnlace(id="issue-1", numero="01", tiene_archivos=True)])
    monkeypatch.setattr(web_series, "cargar_ficha_serie", AsyncMock(return_value=ficha))
    monkeypatch.setattr(web_series, "numeros_poseidos", AsyncMock(return_value={"01"}))
    monkeypatch.setattr(web_series, "huecos_de_serie", AsyncMock(return_value=Huecos(
        computable=True, faltantes=[], motivo=None)))
    monkeypatch.setattr(web_series, "archivos_por_numero", AsyncMock(return_value=[
        NumeroConArchivos(issue_id="issue-1", numero="01", archivos=[])]))
    with use_fake_session(FakeSession([FakeExecResult([serie])]
                                      + [FakeExecResult([])] * 8)) as client:
        r = client.get(f"/ui/series/{serie.id}")
    assert r.status_code == 200
    assert f'href="/ui/series/{serie.id}/numero/issue-1"' in r.text
    assert "ver información del número 01" in r.text
    assert f'hx-get="/ui/series/{serie.id}/convertir"' in r.text
    assert f'hx-get="/ui/series/{serie.id}/numero/issue-1/previa"' in r.text
    assert 'class="previa-numero"' in r.text
    assert 'id="previa-issue-1"' in r.text
    assert 'id="previa-archivo-issue-1"' in r.text
    assert 'hx-target="#previa-archivo-issue-1"' in r.text
    assert "Ver portada" in r.text
    assert 'hx-target="next .previa-numero"' in r.text
    assert 'role="status"' in r.text
    assert 'aria-live="polite"' in r.text and 'aria-atomic="true"' in r.text
    assert re.search(r'<span class="previa-numero"[^>]*aria-hidden', r.text) is None
    assert 'hx-trigger="mouseenter delay:150ms, focusin delay:150ms"' in r.text


def test_ficha_de_numero_ofrece_convertir_solo_para_cbr():
    serie = _serie()
    cbr = SimpleNamespace(id=uuid4(), file_name="Thorgal 03.cbr", file_format=FileFormat.CBR,
                          file_size_bytes=2 * 1048576, is_missing=False,
                          sha256_hash="a" * 64)
    cbz = SimpleNamespace(id=uuid4(), file_name="Thorgal 04.cbz", file_format=FileFormat.CBZ,
                          file_size_bytes=1, is_missing=False, sha256_hash="a" * 64)
    issue = _issue(series_id=serie.id, files=[cbr, cbz])
    with use_fake_session(FakeSession([FakeExecResult([issue]), FakeExecResult([serie]),
                                       FakeExecResult([]), FakeExecResult([])])) as client:
        r = client.get(f"/ui/series/{serie.id}/numero/{issue.id}")
    assert r.status_code == 200
    assert f"/ui/series/{serie.id}/archivos/{cbr.id}/convertir" in r.text
    assert f'hx-target="#resultado-conversion-{cbr.id}"' in r.text
    assert f"/archivos/{cbz.id}/convertir" not in r.text
    # BL-R6: mismo SHA-256 → copia exacta; se puede separar sin borrar.
    assert "Copia exacta" in r.text
    assert f"/ui/series/{serie.id}/archivos/{cbr.id}/deshacer" in r.text
    assert "Separar del número" in r.text


def test_especial_sin_numero_se_pinta_con_titulo_no_con_hashtag_vacio(monkeypatch):

    from zascarr.services.archivos_por_numero import NumeroConArchivos
    from zascarr.services.ficha_numero import FichaSerie
    from zascarr.web import series as web_series

    serie = make_series(total_issues=1)
    ficha = FichaSerie(serie=serie, sinopsis="", numeros=[])
    monkeypatch.setattr(web_series, "cargar_ficha_serie", AsyncMock(return_value=ficha))
    monkeypatch.setattr(web_series, "numeros_poseidos", AsyncMock(return_value=set()))
    monkeypatch.setattr(web_series, "huecos_de_serie", AsyncMock(return_value=Huecos(
        computable=True, faltantes=[], motivo=None)))
    monkeypatch.setattr(web_series, "archivos_por_numero", AsyncMock(return_value=[
        NumeroConArchivos(issue_id="issue-1", numero="(sin número)",
                          titulo="Bad Weekend", archivos=[])]))
    with use_fake_session(FakeSession([FakeExecResult([serie])]
                                      + [FakeExecResult([])] * 8)) as client:
        r = client.get(f"/ui/series/{serie.id}")
    assert r.status_code == 200
    assert "Sin número · Bad Weekend" in r.text
    assert "#(sin número)" not in r.text


def test_cierre_con_escape_en_los_chips_de_la_ficha(monkeypatch):
    """UATP-05 (#1143): Escape/clic vacían el hueco sin sustituir enlace ni botón."""

    from zascarr.services.archivos_por_numero import NumeroConArchivos
    from zascarr.services.ficha_numero import FichaSerie, NumeroEnlace
    from zascarr.web import series as web_series
    serie = make_series(total_issues=1)
    ficha = FichaSerie(serie=serie, sinopsis="", numeros=[
        NumeroEnlace(id="issue-1", numero="01", tiene_archivos=True)])
    monkeypatch.setattr(web_series, "cargar_ficha_serie", AsyncMock(return_value=ficha))
    monkeypatch.setattr(web_series, "numeros_poseidos", AsyncMock(return_value={"01"}))
    monkeypatch.setattr(web_series, "huecos_de_serie", AsyncMock(return_value=Huecos(
        computable=True, faltantes=[], motivo=None)))
    monkeypatch.setattr(web_series, "archivos_por_numero", AsyncMock(return_value=[
        NumeroConArchivos(issue_id="issue-1", numero="01", archivos=[])]))
    with use_fake_session(FakeSession([FakeExecResult([serie])]
                                      + [FakeExecResult([])] * 8)) as client:
        r = client.get(f"/ui/series/{serie.id}")
    html = unescape(r.text)

    anclado = re.search(r'<span class="chip-previa"[^>]*>', html).group(0)
    assert f'hx-get="/ui/series/{serie.id}/numero/issue-1/previa?cerrar=1"' in anclado
    assert "keyup[key=='Escape']" in anclado
    assert "click from:'find .previa-numero'" in anclado
    assert 'hx-target="#previa-issue-1"' in anclado
    assert 'hx-sync="closest .chip-previa:replace"' in anclado

    fijo = re.search(r'<span class="chip-previa chip-previa-lista"[^>]*>', html).group(0)
    assert f'hx-get="/ui/series/{serie.id}/numero/issue-1/previa?cerrar=1"' in fijo
    assert 'hx-target="#previa-archivo-issue-1"' in fijo
    assert "keyup[key=='Escape']" in fijo
    assert "click from:'find .previa-numero'" in fijo
    assert 'hx-sync="closest .chip-previa:replace"' in fijo

    # Enter abre la ficha con el href: el enlace anclado no dispara petición al pulsarlo.
    enlace_anclado = re.search(r'<a class="chip-enlace"[^>]*>', html).group(0)
    assert "mouseenter delay:150ms, focusin delay:150ms" in enlace_anclado
    assert 'hx-trigger="click"' not in enlace_anclado
    # La fija ya no se abre por hover: su enlace solo escucha el foco.
    enlace_fijo = re.search(r'<a [^>]*hx-target="#previa-archivo-issue-1"[^>]*>', html).group(0)
    assert 'hx-trigger="focusin delay:150ms"' in enlace_fijo
    assert "mouseenter" not in enlace_fijo
