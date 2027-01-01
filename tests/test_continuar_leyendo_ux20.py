"""BL-UX20: «Continuar leyendo» enseña en el Inicio todas las lecturas, no solo la última.

Especificación: `docs/design/especificacion-BL-UX20.md`.
"""
from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from tests.test_inicio import _cola
from tests.test_web_dashboard import FakeSession, pagina, vista
from zascarr.services import actividad, inicio, lector
from zascarr.services.library_adopter import EstadoAdopcion
from zascarr.web.library import templates as plantillas_biblioteca


def _lectura(n=1, pagina_actual=12, total=32, tipo=None):
    serie, numero, archivo = str(uuid4()), str(uuid4()), str(uuid4())
    c = actividad.ContinuarLeyendo(serie, f"Serie {n}", numero, str(n), None, pagina_actual, total)
    tipo = tipo or lector.LEER
    if tipo == "sin calcular":
        return c
    return replace(c, destino=lector.DestinoDeNumero(tipo, archivo if tipo == lector.LEER else None))


def _inicio_con(*lecturas) -> str:
    return pagina(replace(vista(registrados=1), continuar_fila=tuple(lecturas)))


def _fila(html: str) -> str:
    desde = html.index('class="continuar-fila')
    return html[desde:html.index("</section>", desde)]


def _tarjetas(html: str) -> list[str]:
    return re.findall(r'<a class="escaparate-tarjeta".*?</a>', html, re.S)


def _visible(fragmento: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", fragmento).split())


# ── R1 y R2 ───────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_inicio_recibe_la_lista_completa_en_orden(monkeypatch):
    lecturas = [_lectura(n, tipo="sin calcular") for n in (1, 2, 3)]
    monkeypatch.setattr(inicio.LibraryAdopter, "estado",
                        AsyncMock(return_value=EstadoAdopcion.HECHA))
    monkeypatch.setattr(actividad, "continuar_leyendo", AsyncMock(return_value=lecturas))
    monkeypatch.setattr(inicio, "anotar_destinos", AsyncMock(side_effect=lambda _db, x: x))
    v = await inicio.cargar_inicio(FakeSession(_cola()))
    assert [x.series_title for x in v.continuar_fila] == ["Serie 1", "Serie 2", "Serie 3"]
    assert v.continuar is None

    monkeypatch.setattr(actividad, "continuar_leyendo", AsyncMock(return_value=lecturas[:1]))
    v = await inicio.cargar_inicio(FakeSession(_cola()))
    assert v.continuar.series_title == "Serie 1" and v.continuar_fila == ()


def test_inicio_sin_lecturas_no_pinta_bloque():
    assert "Continuar leyendo" not in pagina(vista(registrados=1))


def test_inicio_con_una_conserva_la_tarjeta():
    c = inicio.ContinuarLeyendo(series_id=str(uuid4()), series_title="Thorgal",
                                issue_id=str(uuid4()), issue_number="3", issue_title=None)
    html = pagina(vista(registrados=1, continuar=c))
    assert 'class="continuar-leyendo' in html and "continuar-fila" not in html
    assert "biblioteca-escaparate.js" not in html


def test_inicio_con_varias_pinta_fila_a_todo_el_ancho():
    html = _inicio_con(_lectura(1), _lectura(2))
    assert re.search(r'class="continuar-fila[^"]*\binicio-ancha\b', html)
    assert re.search(r'class="latest-updates inicio-ancha"', html)
    fila = _fila(html)
    assert ">Continuar leyendo</h2>" in fila
    assert [t for t in re.findall(r"Serie \d", _visible(fila))][:1] == ["Serie 1"]
    assert len(_tarjetas(fila)) == 2
    assert "primary" not in fila and "<button" not in fila


# ── R3: la tarjeta ────────────────────────────────────────────────────────────────────────

def test_tarjeta_con_pagina_y_total():
    t = _tarjetas(_inicio_con(_lectura(1), _lectura(2)))[0]
    assert "#1" in t and "pág. 12 de 32" in _visible(t)
    assert re.search(r'class="barra-lectura" aria-hidden="true"', t)
    assert "width: 38%" in t


def test_tarjeta_pagina_no_pasa_del_total():
    t = _tarjetas(_inicio_con(_lectura(1, 40, 32), _lectura(2)))[0]
    assert "pág. 32 de 32" in _visible(t) and "width: 100%" in t


def test_tarjeta_sin_total():
    t = _tarjetas(_inicio_con(_lectura(1, 12, None), _lectura(2)))[0]
    assert "pág. 12" in _visible(t) and " de " not in _visible(t)
    assert 'class="barra-lectura"' not in t


def test_tarjeta_sin_empezar():
    for pagina_actual in (0, 1):
        t = _tarjetas(_inicio_con(_lectura(1, pagina_actual), _lectura(2)))[0]
        assert "Sin empezar" in t and "pág." not in t and 'class="barra-lectura"' not in t


def test_tarjeta_sin_numero_no_pinta_la_almohadilla():
    """Visto en la Pi: un tomo sin numeración pintaba una «#» suelta."""
    t = _tarjetas(_inicio_con(replace(_lectura(1), numero=""), _lectura(2)))[0]
    assert "Sin número" in t and "#" not in _visible(t)


def test_tarjeta_unica_sin_numero_no_pinta_la_almohadilla():
    c = inicio._tarjeta_unica(replace(_lectura(1, tipo="sin calcular"), numero=""))
    html = pagina(vista(registrados=1, continuar=c))
    assert "Sin número" in html and "#Sin número" not in html


# ── R4: adónde lleva ──────────────────────────────────────────────────────────────────────

def test_tarjeta_enlaza_al_lector():
    x = _lectura(1)
    t = _tarjetas(_inicio_con(x, _lectura(2)))[0]
    assert f'href="/ui/leer/{x.destino.archivo_id}"' in t
    assert '<span class="sr">Continuar leyendo: </span>' in t


def test_tarjeta_elegir_va_a_la_ficha():
    x = _lectura(1, tipo=lector.ELEGIR)
    t = _tarjetas(_inicio_con(x, _lectura(2)))[0]
    assert f'href="/ui/series/{x.series_id}/numero/{x.issue_id}"' in t
    assert "Elegir cómo leer: " in t


def test_tarjeta_sin_destino_va_a_la_serie():
    x = _lectura(1, tipo="sin calcular")
    t = _tarjetas(_inicio_con(x, _lectura(2)))[0]
    assert f'href="/ui/series/{x.series_id}"' in t


def test_el_texto_oculto_no_desborda_la_pagina():
    """El `.sr` (absolute) de las tarjetas fuera de vista se escapaba de la fila y ensanchaba la
    página a 320 px: la tarjeta tiene que ser su bloque contenedor."""
    css = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")
    assert "position: relative" in re.search(r"^\.escaparate-tarjeta \{([^}]*)\}", css, re.M).group(1)


# ── R5 y R6 ───────────────────────────────────────────────────────────────────────────────

def test_inicio_con_fila_carga_las_flechas():
    html = _inicio_con(_lectura(1), _lectura(2))
    fila = _fila(html)
    assert "escaparate-bloque" in html[html.index('class="continuar-fila'):][:200]
    assert 'class="escaparate-lista" tabindex="0"' in fila
    assert 'id="tpl-escaparate-nav"' in html and 'id="tpl-escaparate-flecha"' in html
    assert "/static/biblioteca-escaparate.js" in html


def test_escaparate_usa_la_misma_tarjeta():
    plantilla = plantillas_biblioteca.env.get_template("_escaparate.html")
    html = plantilla.render(continuar=[_lectura(1)], vistos=[], recien=[], redescubre=[],
                            autores=[], tradiciones=[], huecos=[], offset_sugerencias=0)
    [t] = _tarjetas(html.split('id="escaparate-accesos"')[0])
    assert "pág. 12 de 32" in _visible(t) and "barra-lectura" in t
