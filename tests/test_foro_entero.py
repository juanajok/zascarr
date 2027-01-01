# ruff: noqa: E501
"""BL-FORO3: enlaces enteros, temas del número primero, esperas a mitad y fallos dichos."""
from __future__ import annotations

import httpx
import pytest

from tests.test_foro_consulta_por_serie import (
    _deseo,
    _ed2k,
    _fuentes_encendidas,  # noqa: F401
    _orquestador,
    _torrent,
)
from tests.test_forum_scraper import Foro, _foro_encendido  # noqa: F401
from zascarr.services import forum_scraper as modulo
from zascarr.services import orchestrator as o
from zascarr.services.causa_deseo import causa_de_motivo
from zascarr.services.orchestrator import Orchestrator, _nombre_de_fichero_de_enlace
from zascarr.utils.cortesia import CortesiaEnEspera

H = "ABCDEF0123456789ABCDEF0123456789"


def enlace(nombre: str) -> str:
    return f"ed2k://|file|{nombre}|1234|{H}|/"


def test_un_magnet_con_entidades_conserva_su_nombre():
    html = '<a href="magnet:?xt=urn:btih:abc&amp;dn=Castillo%20004.cbz&amp;tr=http%3A%2F%2Ft">x</a>'
    _, [magnet] = modulo.enlaces_de_html(html)
    assert magnet == "magnet:?xt=urn:btih:abc&dn=Castillo%20004.cbz&tr=http%3A%2F%2Ft"
    assert _nombre_de_fichero_de_enlace(magnet) == "Castillo 004.cbz"


@pytest.mark.parametrize("html,nombre", [
    (f'<a href="{enlace("Dragón de Prueba 004.cbz")}">x</a>', "Dragón de Prueba 004.cbz"),
    (f"<a href='{enlace('Llano%20004.cbz')}'>x</a>", "Llano%20004.cbz"),
    ('<a href="' + enlace("Ra's al Ghul 1.cbz") + '">x</a>', "Ra's al Ghul 1.cbz"),
    ('<a href="' + enlace("Ra&#39;s &amp; Cía 1.cbz") + '">x</a>', "Ra's & Cía 1.cbz"),
    (f"<p>{enlace('Suelto en el texto 1.cbz')} gracias</p>", "Suelto en el texto 1.cbz"),
])
def test_un_ed2k_llega_entero(html, nombre):
    [ed2k], _ = modulo.enlaces_de_html(html)
    assert ed2k == enlace(nombre)


def test_los_enlaces_no_se_mezclan_ni_se_repiten():
    html = f'{enlace("Uno 1.cbz")}<br>{enlace("Dos 2.cbz")} {enlace("Uno 1.cbz")}'
    assert modulo.enlaces_de_html(html)[0] == [enlace("Uno 1.cbz"), enlace("Dos 2.cbz")]


def _pagina(titulos: list[str]) -> str:
    return "".join(f'<a href="/index.php?showtopic={i}">{t}</a>' for i, t in enumerate(titulos, 1))


def _foro(titulos: list[str], tema=None) -> Foro:
    def responder(peticion: httpx.Request) -> httpx.Response:
        if "act=Search" in str(peticion.url):
            return httpx.Response(200, text=_pagina(titulos))
        n = int(peticion.url.params["showtopic"])
        if tema and (r := tema(n)) is not None:
            return r
        return httpx.Response(200, text=f'<a href="{enlace(titulos[n - 1] + ".cbz")}">x</a>')
    return Foro("", responder)


@pytest.mark.asyncio
@pytest.mark.parametrize("titulo", ["Viento 11", "Viento 011 (2020)", "Viento [1-25]"])
async def test_se_abren_primero_los_temas_con_el_numero(titulo):
    titulos = [f"Viento {n}" for n in range(101, 112)] + [titulo]
    scraper = _foro(titulos).scraper()
    resultados = await scraper.use_ipb_search("Viento", numero=11)
    assert resultados[0].topic_title == titulo and len(resultados) == 10
    assert [r.topic_title for r in resultados[1:3]] == ["Viento 101", "Viento 102"]
    assert scraper.sin_abrir == 2


def _flood(desde: int):
    return lambda n: httpx.Response(200, text='<div class="errorwrap">Flood control: espera 30 segundos</div>') if n >= desde else None


@pytest.mark.asyncio
async def test_una_espera_a_mitad_conserva_lo_leido(monkeypatch):
    def lee(html):
        if "Flood" in html:
            raise CortesiaEnEspera("foro", "x", 30.0, "flood")
    scraper = _foro(["A 1", "A 2", "A 3"], _flood(3)).scraper()
    monkeypatch.setattr(scraper, "_comprobar_flood", lee)
    resultados = await scraper.use_ipb_search("A")
    assert [r.topic_title for r in resultados] == ["A 1", "A 2"] and scraper.a_medias


@pytest.mark.asyncio
async def test_una_espera_sin_nada_leido_se_propaga(monkeypatch):
    def lee(html):
        if "Flood" in html:
            raise CortesiaEnEspera("foro", "x", 30.0, "flood")
    scraper = _foro(["A 1", "A 2"], _flood(1)).scraper()
    monkeypatch.setattr(scraper, "_comprobar_flood", lee)
    with pytest.raises(CortesiaEnEspera):
        await scraper.use_ipb_search("A")


@pytest.mark.asyncio
async def test_los_temas_ilegibles_son_un_fallo():
    scraper = _foro(["A 1"], lambda _n: httpx.Response(404)).scraper()
    assert await scraper.use_ipb_search("A") == [] and scraper.fallo


# ── El orquestador ──────────────────────────────────────────────────────────

def _con_scraper(monkeypatch, *, login=True, sin_abrir=0, a_medias=False, fallo=False, nombres=()):
    """El `_forum_fallback` de verdad con un foro falso; devuelve (orquestador, números pedidos)."""
    pedidos: list[int | None] = []

    class ForoFalso:
        def __init__(self, **_k):
            self.sin_abrir, self.a_medias, self.fallo = sin_abrir, a_medias, fallo

        async def login(self, *_a):
            return login

        async def use_ipb_search(self, _q, *, numero=None):
            pedidos.append(numero)
            return [modulo.ForumResult("t", "u", [_ed2k(n).download_url for n in nombres], [])]

    monkeypatch.setattr(modulo, "ForumScraper", ForoFalso)
    orq = _orquestador()
    orq._forum_fallback = Orchestrator._forum_fallback.__get__(orq)
    return orq, pedidos


@pytest.mark.asyncio
async def test_con_temas_sin_abrir_el_siguiente_numero_vuelve_a_preguntar(monkeypatch):
    for sin_abrir, esperados in ((2, [16, 17]), (0, [16])):
        orq, pedidos = _con_scraper(monkeypatch, sin_abrir=sin_abrir, nombres=["Absolute Batman 16.cbr"])
        await orq._search_and_rank(_deseo(numero=16))
        await orq._search_and_rank(_deseo(numero=17))
        assert pedidos == esperados


@pytest.mark.asyncio
async def test_lo_leido_a_medias_que_no_sirve_es_una_espera(monkeypatch):
    orq, pedidos = _con_scraper(monkeypatch, a_medias=True, nombres=["Absolute Batman 16.cbr"])
    item = _deseo(numero=17)
    await orq._search_and_rank(item)
    assert item.last_error == o.MOTIVO_FORO_ESPERA
    [hallado] = await orq._search_and_rank(_deseo(numero=16))
    assert hallado.title == "Absolute Batman 16.cbr" and pedidos == [17, 16]


@pytest.mark.asyncio
@pytest.mark.parametrize("caso", [{"login": False}, {"fallo": True}])
async def test_si_el_foro_falla_se_dice(monkeypatch, caso):
    orq, _ = _con_scraper(monkeypatch, **caso)
    for otros in ([], [_torrent("Otra cosa 3.cbz")]):
        orq._prowlarr.search.return_value = otros
        item = _deseo()
        await orq._search_and_rank(item)
        assert item.last_error == o.MOTIVO_FORO_FALLO
    assert causa_de_motivo(o.MOTIVO_FORO_FALLO).destino.endswith("#ajustes-foro")


@pytest.mark.asyncio
async def test_el_fallo_de_un_deseo_no_se_achaca_al_siguiente():
    orq = _orquestador(foro=[])
    orq.foro_fallo = True
    item = _deseo()
    await orq._search_and_rank(item)
    assert item.last_error == o.MOTIVO_SIN_RESULTADOS


