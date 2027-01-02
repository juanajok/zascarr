"""BL-FORO5: lo leído en el foro se aprovecha entre deseos y ciclos; los anuales se encuentran."""
from __future__ import annotations

from unittest.mock import AsyncMock
from urllib.parse import parse_qs

import httpx
import pytest

from tests.test_foro_consulta_por_serie import _fuentes_encendidas  # noqa: F401
from tests.test_forum_scraper import Foro, _foro_encendido  # noqa: F401
from zascarr.services import forum_scraper as modulo
from zascarr.services.memoria_foro import EDAD_CICLO_S, EDAD_MANUAL_S, MemoriaDelForo
from zascarr.services.orchestrator import Orchestrator
from zascarr.utils.cortesia import CortesiaEnEspera

pytestmark = pytest.mark.asyncio


class Banco:
    """Un foro con temas por consulta; apunta lo que se le pide."""

    def __init__(self, temas: dict[str, list[str]], *, filas=True):
        self.temas, self.filas = temas, filas
        self.buscadas: list[str] = []
        self.abiertos: list[str] = []
        self.todos = list(dict.fromkeys(t for lista in temas.values() for t in lista))
        self.fallan: set[str] = set()
        self.ahora = 1000.0
        self.memoria = MemoriaDelForo(reloj=lambda: self.ahora)

    def _responder(self, peticion: httpx.Request) -> httpx.Response:
        if "act=Search" in str(peticion.url):
            consulta = parse_qs(peticion.content.decode("latin-1"))["keywords"][0]
            self.buscadas.append(consulta)
            filas = []
            for titulo in self.temas.get(consulta, []):
                n = self.todos.index(titulo) + 1
                marca = "<!-- Begin Topic Entry -->" if self.filas else ""
                filas.append(f'{marca}<a href="/index.php?showtopic={n}&amp;s=SESION">{titulo}</a>')
            return httpx.Response(200, text="".join(filas) or "<p>Nada</p>")
        titulo = self.todos[int(peticion.url.params["showtopic"]) - 1]
        self.abiertos.append(titulo)
        if titulo in self.fallan:
            return httpx.Response(404)
        return httpx.Response(200, text=f'<a href="ed2k://|file|{titulo}.cbz|9|{"A" * 32}|/">x</a>')

    def scraper(self, edad=EDAD_CICLO_S):
        s = Foro("", self._responder).scraper()
        s._politica_busqueda = s._politica  # sin los 25 s entre búsquedas
        s.memoria, s.edad_max_s = self.memoria, edad
        return s


async def test_otro_deseo_de_la_serie_solo_abre_lo_que_falta():
    banco = Banco({"Viento": [f"Viento {n}" for n in range(1, 26)]})
    await banco.scraper().use_ipb_search("Viento", numero=3)
    assert len(banco.abiertos) == 10
    banco.abiertos.clear()
    segundo = await banco.scraper().use_ipb_search("Viento", numero=20)
    assert segundo[0].topic_title == "Viento 20" and len(segundo) == 10
    assert banco.abiertos == ["Viento 20"] and banco.buscadas == ["Viento"]


async def test_lo_caducado_se_vuelve_a_leer():
    banco = Banco({"Viento": ["Viento 1"]})
    await banco.scraper().use_ipb_search("Viento")
    banco.ahora += EDAD_CICLO_S + 1
    await banco.scraper().use_ipb_search("Viento")
    assert banco.buscadas == ["Viento"] * 2 and banco.abiertos == ["Viento 1"] * 2


async def test_sin_memoria_todo_sigue_igual():
    banco = Banco({"Viento": ["Viento 1"]})
    banco.memoria = None
    for _ in range(2):
        scraper = banco.scraper()
        assert scraper.necesita_red("Viento") is True
        await scraper.use_ipb_search("Viento")
    assert banco.buscadas == ["Viento"] * 2


async def test_una_espera_no_se_recuerda_pero_lo_leido_si(monkeypatch):
    banco = Banco({"Viento": ["Viento 1", "Viento 2"]})
    scraper = banco.scraper()
    leer = scraper._get

    async def a_medias(url, **kw):
        if "showtopic=2" in url:
            raise CortesiaEnEspera("foro", "x", 30.0, "flood")
        return await leer(url, **kw)

    monkeypatch.setattr(scraper, "_get", a_medias)
    await scraper.use_ipb_search("Viento")
    assert scraper.a_medias
    banco.abiertos.clear()
    assert banco.scraper().necesita_red("Viento") is True
    assert len(await banco.scraper().use_ipb_search("Viento")) == 2
    assert banco.abiertos == ["Viento 2"] and banco.buscadas == ["Viento"]


async def test_un_tema_ilegible_no_se_recuerda():
    banco = Banco({"Viento": ["Viento 1"]})
    banco.fallan = {"Viento 1"}
    assert await banco.scraper().use_ipb_search("Viento") == []
    banco.fallan = set()
    assert len(await banco.scraper().use_ipb_search("Viento")) == 1


@pytest.mark.parametrize("consulta", ["Flash Annual", "Flash Anual"])
async def test_un_anual_se_busca_en_los_temas_de_su_serie(consulta):
    banco = Banco({"Flash": ["Flash", "Flash (Volumen 2)", "Flash (Anuales USA)", "Flash Anual"]})
    resultados = await banco.scraper().use_ipb_search(consulta, numero=1)
    assert banco.buscadas == [consulta, "Flash"]
    assert [r.topic_title for r in resultados] == [
        "Flash (Anuales USA)", "Flash Anual", "Flash", "Flash (Volumen 2)"]
    assert banco.scraper().necesita_red(consulta, 1) is False


async def test_un_anual_con_temas_propios_no_busca_mas():
    banco = Banco({"Batman Annual": ["Batman Anual (USA Annual)"], "Batman": ["Batman"]})
    await banco.scraper().use_ipb_search("Batman Annual", numero=1)
    assert banco.buscadas == ["Batman Annual"]


async def test_una_pagina_vacia_no_abre_la_navegacion():
    banco = Banco({"Hawkworld": ["campaña de donaciones"]}, filas=False)
    assert await banco.scraper().use_ipb_search("Hawkworld") == []
    assert banco.abiertos == []


async def test_primero_los_temas_con_el_nombre_entero():
    banco = Banco({"Vision": ["Television 11", "Supervision", "La Visión y la Bruja", "Visión 11"]})
    resultados = await banco.scraper().use_ipb_search("Vision", numero=11)
    assert [r.topic_title for r in resultados] == [
        "Visión 11", "La Visión y la Bruja", "Television 11", "Supervision"]


async def test_la_memoria_tiene_tope_y_no_guarda_la_sesion():
    banco = Banco({"Viento": ["Viento 1"]})
    await banco.scraper().use_ipb_search("Viento")
    assert "SESION" not in repr(vars(banco.memoria))
    memoria = MemoriaDelForo(max_listas=2, max_temas=2)
    for n in range(5):
        memoria.guardar_lista("foro", f"q{n}", [])
        memoria.guardar_tema(f"u{n}", object())
    assert memoria.lista("foro", "q4", 60) == [] and memoria.lista("foro", "q2", 60) is None
    assert memoria.tema("u4", 60) is not None and memoria.tema("u2", 60) is None


# ── El orquestador ──────────────────────────────────────────────────────────

@pytest.fixture
def conectado(monkeypatch):
    banco = Banco({"Viento": ["Viento 1", "Viento 2"]})
    banco.entradas = 0
    banco.edades = []
    monkeypatch.setattr("zascarr.services.orchestrator.MEMORIA_DEL_FORO", banco.memoria,
                        raising=False)

    def crear(**_k):
        scraper = banco.scraper(None)
        scraper.memoria = None

        async def login(*_a):
            banco.entradas += 1
            banco.edades.append(scraper.edad_max_s)
            return True

        scraper.login = login
        return scraper

    monkeypatch.setattr(modulo, "ForumScraper", crear)
    return banco


async def test_la_memoria_sirve_a_otro_ciclo(conectado):
    for _ in range(2):
        assert len(await Orchestrator(db=None)._forum_candidates("Viento", 1)) == 1
    assert conectado.buscadas == ["Viento"] and len(conectado.abiertos) == 2


async def test_con_todo_en_memoria_no_se_entra(conectado):
    for _ in range(3):
        await Orchestrator(db=None)._forum_candidates("Viento", 1)
    assert conectado.entradas == 1


async def test_buscar_ahora_no_usa_lo_viejo(conectado):
    await Orchestrator(db=None)._forum_candidates("Viento", 1)
    conectado.ahora += EDAD_MANUAL_S + 1
    orq = Orchestrator(db=None)

    async def buscar(_item):
        await orq._forum_candidates("Viento", 1)

    orq._search_and_rank = AsyncMock(side_effect=buscar)
    await orq.preview_candidates(object())
    assert conectado.edades == [EDAD_CICLO_S, EDAD_MANUAL_S]
    assert conectado.buscadas == ["Viento"] * 2


@pytest.mark.parametrize("href", [
    "https://atacante.example/x?showtopic=1", "index.php?showtopic=1\tx"])
async def test_un_enlace_hostil_ni_se_abre_ni_se_recuerda(href):
    foro = Foro(f'<a href="{href}">Viento 1</a>')
    scraper = foro.scraper()
    scraper.memoria = memoria = MemoriaDelForo()
    assert await scraper.use_ipb_search("Viento") == []
    assert foro.hosts == ["foro.example"]
    assert memoria.lista(scraper._base, "Viento", 60) == []
