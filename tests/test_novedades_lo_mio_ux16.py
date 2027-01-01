"""BL-UX16: Novedades enseña primero lo mío (D8 de la revisión UX del 2026-12-17)."""
from __future__ import annotations

import re
from datetime import date
from uuid import uuid4

from fastapi.testclient import TestClient

from zascarr.database import get_db
from zascarr.services.novedades import Novedad, Semana

INICIO = date(2026, 11, 16)
SERIE_ID = uuid4()


def _nov(serie, *, propia, editorial="DC Comics", interes=False, fuente="Comic Vine"):
    return Novedad(
        cv_id=1, volumen_id=None, serie=serie, numero="1", fecha=INICIO, publicado=True,
        editorial=editorial, url=None, interes=interes,
        series_id=uuid4() if propia else None, fuente=fuente)


def _pedir(monkeypatch, novedades, url="/ui/novedades?semana=2026-11-16", fallidas=()):
    from zascarr.main import app
    from zascarr.web import novedades as web

    async def _cargar(db, inicio, **kw):
        return Semana(inicio=inicio, fin=inicio, novedades=list(novedades),
                      fuentes_fallidas=tuple(fallidas))

    monkeypatch.setattr(web, "cargar_semana", _cargar)
    app.dependency_overrides[get_db] = lambda: object()
    try:
        # U44: la semana completa (la primera respuesta puede ser solo «Consultando…»).
        return TestClient(app).get(f"{url}&cargar=1")
    finally:
        app.dependency_overrides.pop(get_db, None)


def _mixta():
    return [_nov("Batman", propia=True, interes=True),
            _nov("Superman", propia=True, editorial="Panini"),
            _nov("Revista Japonesa", propia=False, editorial=None),
            _nov("Otra Ajena", propia=False, editorial="Marvel")]


def test_ux16_por_defecto_solo_lo_mio(monkeypatch):
    r = _pedir(monkeypatch, _mixta())
    assert "Batman" in r.text and "Superman" in r.text
    assert "Revista Japonesa" not in r.text and "Otra Ajena" not in r.text


def test_ux16_resumen_y_enlace_ver_todo(monkeypatch):
    r = _pedir(monkeypatch, _mixta())
    assert "2 novedades de tus series" in r.text
    assert "Ver las 4 de todas las series" in r.text
    assert 'href="/ui/novedades?semana=2026-11-16&amp;todo=1"' in r.text \
        or 'href="/ui/novedades?semana=2026-11-16&todo=1"' in r.text


def test_ux16_todo_ensena_todo(monkeypatch):
    r = _pedir(monkeypatch, _mixta(), url="/ui/novedades?semana=2026-11-16&todo=1")
    for nombre in ("Batman", "Superman", "Revista Japonesa", "Otra Ajena"):
        assert nombre in r.text
    assert "4 novedades · 2 de tus series" in r.text
    assert "Ver solo lo mío" in r.text


def test_ux16_todo_raro_cuenta_como_ausente(monkeypatch):
    r = _pedir(monkeypatch, _mixta(), url="/ui/novedades?semana=2026-11-16&todo=quiza")
    assert "Revista Japonesa" not in r.text and "Ver las 4 de todas las series" in r.text


def test_ux16_la_navegacion_conserva_todo(monkeypatch):
    r = _pedir(monkeypatch, _mixta(),
               url="/ui/novedades?semana=2026-11-16&todo=1&editorial=Panini")
    enlaces = re.findall(r'href="(/ui/novedades\?semana=[^"]+)"', r.text)
    sem = [e for e in enlaces if "2026-11-09" in e or "2026-11-23" in e]
    assert len(sem) == 2
    assert all("todo=1" in e and "editorial=Panini" in e for e in sem)
    assert re.search(r'<input[^>]*type="hidden"[^>]*name="todo"[^>]*value="1"', r.text)


def test_ux16_lo_mio_vacio_ofrece_ver_todas(monkeypatch):
    ajenas = [_nov(f"Ajena {i}", propia=False) for i in range(3)]
    r = _pedir(monkeypatch, ajenas)
    assert "No hemos encontrado novedades de tus series esta semana." in r.text
    assert "Hay 3 novedades disponibles entre todas las series." in r.text
    assert "Ver todas las novedades" in r.text and "todo=1" in r.text
    assert "Ajena 0" not in r.text  # no vuelve sola a «Ver todo»


def test_ux16_semana_sin_nada_mantiene_el_vacio(monkeypatch):
    r = _pedir(monkeypatch, [])
    assert "No hay novedades disponibles esta semana." in r.text
    assert "No hemos encontrado" not in r.text and "Ver todas las novedades" not in r.text


def test_ux16_editorial_vacia_ofrece_quitar_filtro(monkeypatch):
    r = _pedir(monkeypatch, _mixta(),
               url="/ui/novedades?semana=2026-11-16&todo=1&editorial=Planeta")
    assert "No hay novedades para esta editorial." in r.text
    assert "Quitar filtro de editorial" in r.text


def test_ux16_fuente_caida_se_mantiene_con_el_vacio(monkeypatch):
    ajenas = [_nov("Ajena", propia=False)]
    r = _pedir(monkeypatch, ajenas, fallidas=("Panini",))
    assert "No se pudo consultar: Panini" in r.text
    assert "No hemos encontrado novedades de tus series" in r.text


def test_ux16_editoriales_del_alcance(monkeypatch):
    r = _pedir(monkeypatch, _mixta())
    opciones = re.findall(r'<option value="([^"]*)"', r.text)
    assert "DC Comics" in opciones and "Panini" in opciones
    assert "Marvel" not in opciones  # solo está en una novedad ajena


def test_ux16_filtro_activo_no_se_oculta(monkeypatch):
    r = _pedir(monkeypatch, _mixta(), url="/ui/novedades?semana=2026-11-16&editorial=Marvel")
    assert re.search(r'<option value="Marvel"\s+selected', r.text)
    assert "Quitar filtro" in r.text


def test_ux16_sin_editorial_no_se_pinta(monkeypatch):
    r = _pedir(monkeypatch, _mixta(), url="/ui/novedades?semana=2026-11-16&todo=1")
    assert "Editorial sin dato" not in r.text


def test_ux16_subtitulo_dice_biblioteca(monkeypatch):
    r = _pedir(monkeypatch, _mixta())
    assert ("Novedades de la semana según Comic Vine, Norma y Panini, "
            "comparadas con las series de tu biblioteca.") in r.text
    assert "series que sigues" not in r.text


def test_ux16_la_api_no_cambia(monkeypatch):
    from zascarr.main import app
    from zascarr.web import novedades as web

    async def _cargar(db, inicio, **kw):
        return Semana(inicio=inicio, fin=inicio, novedades=_mixta())

    monkeypatch.setattr(web, "cargar_semana", _cargar)
    app.dependency_overrides[get_db] = lambda: object()
    try:
        r = TestClient(app).get("/api/novedades?semana=2026-11-16")
    finally:
        app.dependency_overrides.pop(get_db, None)
    assert r.status_code == 200 and r.json()["total"] == 4
