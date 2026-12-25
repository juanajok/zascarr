"""BL-NUM1: lo que tienes de la serie más lo que te falta es siempre el total."""
from __future__ import annotations

import html
import re
from types import SimpleNamespace

import pytest

from tests.test_lector_siguiente import _async, _db, _mundo
from tests.test_web_series import (
    FakeExecResult,
    FakeSession,
    acuse,
    make_series,
    retirados,
    use_fake_session,
)
from zascarr.models import WishlistPolicy
from zascarr.services import lector
from zascarr.services import series as modulo_series
from zascarr.services.coleccion import COMPLETA, FALTAN, NO_CALCULABLE, estado_puro
from zascarr.services.politica import querer_de_serie
from zascarr.services.series import huecos_de_serie

MILLON = 1_000_000
#: Las nueve series de la Pi cuya cuenta no sumaba el 2026-12-25: total de la fuente, su lista y lo
#: que hay en disco. Shadow of the Bat, Batman y The Flash usan huecos equivalentes a los reales.
CASOS = {
    "Animal Man": (30, range(30), {0, 1, 4}),
    "Batman": (716, [*range(714), MILLON], set(range(407))),
    "Shadow of the Bat": (96, [*range(95), MILLON], set(range(95)) - {10, 20}),
    "Booster Gold": (49, [*range(48), MILLON], set(range(48))),
    "Flashpoint": (5, range(1, 6), set(range(6))),
    "Green Lantern": (67, range(1, 68), set(range(26))),
    "Runaways": (1, [1], set(range(1, 19))),
    "The Flash": (250, [*range(248), MILLON], set(range(126))),
    "WildC.A.T.s": (51, range(51), set(range(25)) | {30}),
}


def numeros_esperados(serie) -> frozenset[int]:
    return modulo_series.numeros_esperados(serie)


def _serie(total, lista=None, *, cv_id=77, volumen=77, locked=(), **kw):
    serie = make_series(total_issues=total, **kw)
    serie.comic_vine_id = cv_id
    serie.locked_fields = list(locked)
    serie.metadata_ = {} if lista is None else {
        "numeros_fuente": {"volumen": volumen, "numeros": sorted(lista), "otros": [],
                           "fecha": "2026-12-25", "ultimo_intento": "2026-12-25"}}
    return serie


# ── Criterio 6: qué números tiene la serie ────────────────────────────────────────────────────

def test_usa_la_lista_solo_si_es_de_la_misma_serie():
    assert numeros_esperados(_serie(6, [1, 2, 3])) == {1, 2, 3}
    assert numeros_esperados(_serie(4)) == {1, 2, 3, 4}
    assert numeros_esperados(_serie(4, [0, 1], volumen=78)) == {1, 2, 3, 4}
    assert numeros_esperados(_serie(4, [0, 1], cv_id=None)) == {1, 2, 3, 4}
    assert numeros_esperados(_serie(4, [])) == {1, 2, 3, 4}
    assert numeros_esperados(_serie(None)) == frozenset()


@pytest.mark.parametrize("rara", [None, "x", {"numeros_fuente": 3}, {"numeros_fuente": {
    "volumen": 77, "numeros": "123"}}])
def test_un_metadata_raro_no_rompe_la_cuenta(rara):
    serie = _serie(2)
    serie.metadata_ = rara
    assert numeros_esperados(serie) == {1, 2}


def test_el_total_a_mano_manda():
    assert numeros_esperados(_serie(4, [0, 1], locked=["total_issues"])) == {1, 2, 3, 4}
    assert numeros_esperados(_serie(4, [0, 1], locked=["title"])) == {0, 1}


# ── Criterio 7: la cuenta siempre suma ────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.parametrize("con_lista", [True, False])
@pytest.mark.parametrize("nombre", CASOS)
async def test_lo_que_tienes_mas_lo_que_falta_es_el_total(nombre, con_lista):
    total, lista, tengo = CASOS[nombre]
    huecos = await huecos_de_serie(None, _serie(total, lista if con_lista else None), set(tengo))
    assert huecos.total == (len(set(lista)) if con_lista else total)
    assert huecos.tienes + len(huecos.fuera) == len(tengo)
    assert huecos.con_lista is con_lista
    if nombre == "Runaways" and con_lista:
        assert not huecos.computable and huecos.faltantes == []
        return
    assert huecos.computable and huecos.tienes + len(huecos.faltantes) == huecos.total
    if con_lista:
        assert set(huecos.faltantes) <= set(lista)          # ningún número inventado


@pytest.mark.asyncio
@pytest.mark.parametrize(("nombre", "tienes", "faltan", "fuera"), [
    ("Flashpoint", 5, [], (0,)), ("Booster Gold", 48, [MILLON], ()),
    ("Green Lantern", 25, list(range(26, 68)), (0,))])
async def test_las_series_de_la_pi(nombre, tienes, faltan, fuera):
    total, lista, tengo = CASOS[nombre]
    huecos = await huecos_de_serie(None, _serie(total, lista), set(tengo))
    assert (huecos.tienes, huecos.faltantes, huecos.fuera) == (tienes, faltan, fuera)


# ── Criterio 8: el lector y la política ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_el_lector_no_pide_un_numero_que_no_existe(tmp_path, monkeypatch):
    f, issue, serie = _mundo(tmp_path, numero="5", total=6)
    serie.comic_vine_id = 39997
    serie.locked_fields = []
    monkeypatch.setattr(lector, "numeros_poseidos", lambda *_: _async(set(range(6))))
    serie.metadata_ = {}
    antes = await lector.siguiente_numero(_db(f, issue, serie), f.id)
    assert antes.estado == lector.FALTA and antes.numero == 6
    serie.metadata_ = {"numeros_fuente": {"volumen": 39997, "numeros": [1, 2, 3, 4, 5]}}
    despues = await lector.siguiente_numero(_db(f, issue, serie), f.id)
    assert despues.estado == lector.SIN_SIGUIENTE


# ── D2: la mayoría de los números no son de esa serie ─────────────────────────────────────────

@pytest.mark.asyncio
async def test_mayoria_fuera_no_se_calcula_ni_se_busca():
    serie = _serie(1, [1])
    assert estado_puro(serie, set(range(1, 19))).tipo == NO_CALCULABLE
    assert estado_puro(serie, {1, 2}).tipo == COMPLETA             # uno y uno: no es la mayoría
    assert estado_puro(_serie(5, range(1, 6)), {1, 9}).tipo == FALTAN
    assert estado_puro(_serie(1), set(range(1, 19))).tipo == COMPLETA   # sin lista no se sabe
    filas = [(str(n), "single_issue", True) for n in range(1, 19)]
    for politica in (WishlistPolicy.MISSING, WishlistPolicy.ALL):
        sesion = FakeSession([FakeExecResult([]), FakeExecResult(filas)])
        querer = await querer_de_serie(sesion, serie, politica=politica)
        assert querer.numeros == frozenset() and not querer.computable
        assert "puede ser otra edición" in querer.motivo


@pytest.mark.asyncio
async def test_todos_pide_la_lista_y_no_el_rango():
    sesion = FakeSession([FakeExecResult([]), FakeExecResult([("0", "single_issue", True)])])
    serie = _serie(4, [0, 1, 2, MILLON])
    querer = await querer_de_serie(sesion, serie, politica=WishlistPolicy.ALL)
    assert querer.numeros == {0, 1, 2, MILLON}


# ── Textos de la ficha ────────────────────────────────────────────────────────────────────────

def _ficha(serie, numeros) -> str:
    filas = [(str(n), "single_issue", True) for n in sorted(numeros)]
    sesion = FakeSession([FakeExecResult([serie]), FakeExecResult(filas), acuse(), retirados(),
                          FakeExecResult([])])
    with use_fake_session(sesion) as client:
        respuesta = client.get(f"/ui/series/{serie.id}")
    assert respuesta.status_code == 200
    return respuesta.text


def _cuenta(pagina: str) -> str:
    trozos = re.findall(r'<p class="subtitle">(.*?)</p>', pagina, re.S)
    texto = next(t for t in trozos if "en tu biblioteca" in t)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", texto)).split())


CV = "que Comic Vine no tiene en esta serie"


@pytest.mark.parametrize(("total", "lista", "tengo", "esperado"), [
    (5, range(1, 6), range(1, 6), "5 números en total — 5 en tu biblioteca, 0 te faltan."),
    (5, range(1, 6), range(6),
     f"5 números en total — 5 en tu biblioteca, 0 te faltan. Además tienes el #0, {CV}."),
    (67, range(1, 68), [*range(1, 68), 68, 69],
     "67 números en total — 67 en tu biblioteca, 0 te faltan. "
     f"Además tienes 2 números {CV}: #68 y #69."),
    (3, range(1, 4), [1, 2, 3, MILLON, 5, 0],
     "3 números en total — 3 en tu biblioteca, 0 te faltan. "
     f"Además tienes 3 números {CV}: #0, #5 y #1.000.000."),
    (20, range(1, 21), range(1, 27),
     f"20 números en total — 20 en tu biblioteca, 0 te faltan. Además tienes 6 números {CV}."),
    (6, None, range(6), "6 números en total — 5 en tu biblioteca, 1 te falta. "
     "Además tienes el #0, que esta cuenta no incluye."),
    (2, None, [0, 1, 2, 3], "2 números en total — 2 en tu biblioteca, 0 te faltan. "
     "Además tienes 2 números que esta cuenta no incluye: #0 y #3."),
    (1, None, range(1, 19), "1 número en total — 1 en tu biblioteca, 0 te faltan. "
     "Además tienes 17 números que esta cuenta no incluye."),
])
def test_textos_de_la_ficha(total, lista, tengo, esperado):
    assert _cuenta(_ficha(_serie(total, lista), tengo)) == esperado


def test_texto_si_puede_ser_otra_edicion():
    serie = _serie(1, [1])
    pagina = _ficha(serie, range(1, 19))
    assert _cuenta(pagina) == (
        "1 número según la fuente — 18 en tu biblioteca. No sabemos cuáles faltan: la mayoría de "
        "tus números no están en la serie de Comic Vine que tiene asignada; puede ser otra "
        "edición. Buscar en otra fuente")
    cuenta = re.search(r'<p class="subtitle">(.*?)</p>', pagina, re.S).group(1)
    assert f'href="/ui/series/{serie.id}/asociar"' in cuenta
    assert "la tienes completa" not in pagina and "Te faltan (" not in pagina
    assert "«completar» tampoco podría buscar nada por ahora" in pagina


def test_los_numeros_largos_llevan_punto_en_te_faltan():
    pagina = _ficha(_serie(3, [1, 2, MILLON]), [1, 2])
    assert "#1.000.000" in pagina and "#1000000" not in pagina


def test_la_api_devuelve_los_numeros_de_la_lista():
    serie = _serie(49, CASOS["Booster Gold"][1])
    filas = [(str(n), "single_issue", True) for n in range(48)]
    with use_fake_session(FakeSession([FakeExecResult([serie]), FakeExecResult(filas)])) as client:
        assert client.get(f"/api/series/{serie.id}/missing").json() == [MILLON]


def test_una_serie_sin_metadata_ni_candados_se_cuenta_como_siempre():
    """Los objetos aún sin pasar por la base no tienen `metadata_` ni `locked_fields`."""
    assert numeros_esperados(SimpleNamespace(total_issues=2)) == {1, 2}
