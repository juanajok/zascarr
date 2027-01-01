"""BL-UX22: la tarjeta de la Biblioteca dice cada dato una vez y solo si hay algo que decir."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.test_web_library import FakeExecResult, FakeSession, make_series, use_fake_session
from zascarr.models import ComicTradition

CSS = Path("src/zascarr/static/web.css").read_text(encoding="utf-8")


def _tarjeta(leidos: int = 0, total: int = 0, en_curso: int = 0, *,
             anio: int | None = 1977,
             tradicion: ComicTradition | None = ComicTradition.FRANCO_BELGIAN) -> str:
    """HTML de una única tarjeta, de su envoltorio al botón de favorito."""
    serie = make_series("Thorgal")
    serie.start_year = anio
    serie.tradition = tradicion
    sesion = FakeSession([FakeExecResult([]), FakeExecResult(1),
                          FakeExecResult([(serie, leidos, total, en_curso)])])
    with use_fake_session(sesion) as client:
        r = client.get("/ui/biblioteca")
    assert r.status_code == 200
    inicio = r.text.index('<div class="library-card-wrap">')
    return r.text[inicio:r.text.index('class="favorito-form"', inicio)]


def _visible(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def test_ux22_sin_lectura_no_hay_progreso():
    t = _tarjeta(0, 407)
    assert "leído" not in _visible(t)
    assert "barra-lectura" not in t and "library-card-progreso" not in t


def test_ux22_con_lectura_se_ve_el_progreso():
    t = _tarjeta(3, 8)
    assert "38% leído · 3 de 8" in _visible(t) and "barra-lectura-relleno" in t


def test_ux22_una_lectura_en_curso_no_se_esconde():
    t = _tarjeta(0, 2, 1)
    assert "En curso" in _visible(t) and "barra-lectura-relleno" in t


def test_ux22_anio_y_tradicion_una_sola_vez():
    v = _visible(_tarjeta(0, 8))
    assert v.count("1977") == 1
    assert v.count("Franco-belga (BD)") == 1


def test_ux22_sin_datos_no_hay_pildoras():
    assert "library-card-chips" not in _tarjeta(0, 8, anio=None, tradicion=None)


def test_ux22_pildoras_de_44_en_tactil():
    regla = re.search(
        r"@media \(max-width: 640px\), \(pointer: coarse\) \{\s*"
        r"\.library-card-chips \.chip-filtro \{([^}]*)\}", CSS)
    assert regla, "falta la regla táctil de las píldoras de la tarjeta"
    assert "min-height: 44px" in regla.group(1) and "min-width: 44px" in regla.group(1)
    assert ".library-card-meta" not in CSS


@pytest.mark.parametrize(("leidos", "total", "en_curso", "nombre"), [
    (0, 8, 0, "Thorgal"),
    (3, 8, 0, "Thorgal, 3 de 8 números leídos"),
    (0, 2, 1, "Thorgal, en curso, 0 de 2 números leídos"),
])
def test_ux22_nombre_accesible_con_progreso(leidos, total, en_curso, nombre):
    t = _tarjeta(leidos, total, en_curso)
    enlace = re.search(r'<a class="library-card"[^>]*>', t).group(0)
    assert f'aria-label="{nombre}"' in enlace
    assert 'role="progressbar"' not in t
    if leidos or en_curso:
        assert re.search(r'class="barra-lectura" aria-hidden="true"', t)
