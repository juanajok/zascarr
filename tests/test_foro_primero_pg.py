# ruff: noqa: E501
"""BL-FORO4: lo que está en el foro se descarga antes que lo de Prowlarr."""
from __future__ import annotations

import os
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from tests.test_ciclo_deseados_pg import ajustes, mundo, url_bd  # noqa: F401
from zascarr.models import WishlistStatus
from zascarr.services.orchestrator import Orchestrator
from zascarr.services.prowlarr import SearchResult

con_bd = [pytest.mark.asyncio,
          pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL")]


def res(titulo, *, foro=False, ed2k=False, seeders=10, size=1024):
    ref = uuid4().hex
    url = f"ed2k://|file|{titulo}|{size}|{ref}|/" if ed2k else f"magnet:?xt=urn:btih:{ref}"
    return SearchResult(titulo, "forum:crg" if foro else "prueba", url, size, seeders, "comics")


def test_el_foro_va_delante_y_cada_fuente_conserva_su_orden():
    foro_ed2k = res("Batman 004 (2020).cbr", foro=True, ed2k=True, seeders=0)
    foro_ed2k_mejor = res("Batman 004 (2020).cbz", foro=True, ed2k=True, seeders=0)
    foro_magnet = res("Batman 004 (2020).cbr", foro=True, seeders=1)
    torrent = res("Batman 004 (2020).cbz", seeders=90)
    ed2k = res("Batman 004 (2020).cbz", ed2k=True, seeders=0)
    orden = Orchestrator(db=None)._ranked_candidates(
        [ed2k, torrent, foro_ed2k, foro_ed2k_mejor, foro_magnet], "Batman")
    assert orden == [foro_magnet, foro_ed2k_mejor, foro_ed2k, torrent, ed2k]


def test_el_foro_no_se_salta_los_filtros():
    enorme = res("Batman 004 (2020).cbz", foro=True, ed2k=True, size=999_999_999_999)
    assert Orchestrator(db=None)._ranked_candidates([enorme], "Batman") == []


@pytest.fixture
def banco(mundo, ajustes, monkeypatch):  # noqa: F811
    """Un resultado en el foro (ed2k) y otro en Prowlarr; `caidos` dice qué cliente no responde."""
    monkeypatch.setattr(ajustes, "amule_enabled", True)
    mundo.caidos, mundo.envios = set(), []
    original = mundo.orquestador

    def orquestador(s):
        orq = original(s)
        orq._forum_candidates = AsyncMock(return_value=[
            res("Batman 004 (2020).cbz", foro=True, ed2k=True, seeders=0)])

        async def transmission(url):
            mundo.envios.append("transmission")
            if "transmission" in mundo.caidos:
                raise ConnectionError
            return {"hashString": uuid4().hex}

        async def amule(url):
            mundo.envios.append("amule")
            return "amule" not in mundo.caidos

        orq._transmission.add_torrent.side_effect = transmission
        orq._amule = AsyncMock()
        orq._amule.login.return_value = True
        orq._amule.add_ed2k_link.side_effect = amule
        return orq

    monkeypatch.setattr(mundo, "orquestador", orquestador)
    return mundo


async def _deseo(mundo):  # noqa: F811
    serie = await mundo.serie("Batman")
    mundo.resultados = [res("Batman 004 (2020).cbz", seeders=90)]
    return await mundo.deseo(serie, issue_id=(await mundo.numero(serie, "4")).id)


class TestCiclo:
    pytestmark = con_bd

    @pytest.mark.parametrize("caidos,envios", [(set(), ["amule"]), ({"amule"}, ["amule", "transmission"])])
    async def test_el_ciclo_descarga_del_foro_y_si_no_puede_sigue(self, banco, caidos, envios):
        deseo = await _deseo(banco)
        banco.caidos = caidos
        assert await banco.ciclo() == 1
        fila = await banco.ver(deseo)
        assert banco.envios == envios and fila.download_backend == envios[-1]

    async def test_con_lo_guardado_un_cliente_caido_no_frena_al_otro(self, banco):
        deseo = await _deseo(banco)
        banco.caidos = {"amule", "transmission"}
        await banco.ciclo()
        fila = await banco.ver(deseo)
        assert fila.status == WishlistStatus.FAILED and len(fila.candidates) == 2
        banco.caidos = {"amule"}
        banco.envios.clear()
        await banco.pasan(60)
        assert await banco.ciclo() == 1
        fila = await banco.ver(deseo)
        assert banco.envios == ["amule", "transmission"] and len(banco.buscadas) == 1
        assert fila.status == WishlistStatus.DOWNLOADING and fila.retry_count == 0
