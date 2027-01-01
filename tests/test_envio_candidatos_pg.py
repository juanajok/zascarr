# ruff: noqa: E501
"""BL-ENVIO1 (R2, R3) con Postgres real: qué se hace cuando un enlace guardado no sirve."""
from __future__ import annotations

import os
from uuid import uuid4

import pytest

from tests.test_ciclo_deseados_pg import (  # noqa: F401
    ajustes,
    mundo,
    resultado,
    url_bd,
)
from zascarr.models import WishlistStatus
from zascarr.services import orchestrator as o
from zascarr.services.causa_deseo import causa_de_motivo
from zascarr.services.enlace_torrent import EnlaceNoSirveError, FuenteSinRespuestaError

pytestmark = [pytest.mark.asyncio,
              pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL")]


@pytest.fixture
def enlaces(mundo, monkeypatch):  # noqa: F811
    """Qué pasa al enviar cada título: una excepción, o nada si sirve."""
    fallos: dict[str, Exception] = {}
    original = mundo.orquestador

    def orquestador(s):
        orq = original(s)

        async def enviar(url):
            titulo = next(r.title for r in mundo.resultados if r.download_url == url)
            mundo.enviadas.append(titulo)
            if titulo in fallos:
                raise fallos[titulo]
            return {"hashString": uuid4().hex}

        orq._transmission.add_torrent.side_effect = enviar
        return orq

    monkeypatch.setattr(mundo, "orquestador", orquestador)
    return fallos


async def _deseo_con_dos(mundo):  # noqa: F811
    serie = await mundo.serie("Batman")
    deseo = await mundo.deseo(serie, issue_id=(await mundo.numero(serie, "4")).id)
    mundo.resultados = [resultado("Batman 004 (2020) A.cbz", seeders=9),
                        resultado("Batman 004 (2020) B.cbz", seeders=3)]
    return deseo


async def test_un_enlace_muerto_tiene_su_propio_motivo(mundo, enlaces):  # noqa: F811
    deseo = await _deseo_con_dos(mundo)
    for r in mundo.resultados:
        enlaces[r.title] = EnlaceNoSirveError("http_410")
    await mundo.ciclo()
    fila = await mundo.ver(deseo)
    assert fila.status == WishlistStatus.FAILED
    assert fila.last_error == o.MOTIVO_ENLACE_NO_SIRVE
    assert causa_de_motivo(fila.last_error).tipo == "fallo"
    assert "no respondió" not in fila.last_error


async def test_si_el_enlace_guardado_no_sirve_se_prueba_el_siguiente(mundo, enlaces):  # noqa: F811
    deseo = await _deseo_con_dos(mundo)
    a, b = (r.title for r in mundo.resultados)
    enlaces.update({a: ConnectionError(), b: ConnectionError()})
    await mundo.ciclo()
    enlaces.clear()
    enlaces[a] = EnlaceNoSirveError("http_410")
    mundo.enviadas.clear()
    await mundo.pasan(60)
    assert await mundo.ciclo() == 1
    assert mundo.enviadas == [a, b] and len(mundo.buscadas) == 1
    fila = await mundo.ver(deseo)
    assert fila.status == WishlistStatus.DOWNLOADING and fila.retry_count == 0


async def test_sin_ningun_enlace_que_sirva_se_vuelve_a_buscar(mundo, enlaces):  # noqa: F811
    deseo = await _deseo_con_dos(mundo)
    for r in mundo.resultados:
        enlaces[r.title] = ConnectionError()
    await mundo.ciclo()
    for r in mundo.resultados:
        enlaces[r.title] = EnlaceNoSirveError("http_410")
    await mundo.pasan(60)
    await mundo.ciclo()
    fila = await mundo.ver(deseo)
    assert fila.candidates == [] and fila.retry_count == 2
    assert len(mundo.buscadas) == 1
    await mundo.pasan(24 * 60)
    await mundo.ciclo()
    assert len(mundo.buscadas) == 2


@pytest.mark.parametrize("fallo,motivo", [
    (ConnectionError(), o.MOTIVO_TRANSMISSION_INACCESIBLE),
    (FuenteSinRespuestaError("ConnectError"), o.MOTIVO_FUENTE_INACCESIBLE)])
async def test_si_falla_el_cliente_se_conservan_los_candidatos(mundo, enlaces, fallo, motivo):  # noqa: F811
    deseo = await _deseo_con_dos(mundo)
    for r in mundo.resultados:
        enlaces[r.title] = fallo
    await mundo.ciclo()
    mundo.enviadas.clear()
    await mundo.pasan(60)
    await mundo.ciclo()
    fila = await mundo.ver(deseo)
    assert len(mundo.enviadas) == 1 and len(fila.candidates) == 2
    assert fila.last_error == motivo and len(mundo.buscadas) == 1


async def test_lo_ya_enviado_no_deja_el_deseo_parado(mundo, enlaces):  # noqa: F811
    """Todos enviados antes y el deseo otra vez por buscar: se busca, no se queda en cabeza."""
    deseo = await _deseo_con_dos(mundo)
    enlaces.update({r.title: ConnectionError() for r in mundo.resultados})
    await mundo.ciclo()
    for r in mundo.resultados:
        o._marcar_enviado(deseo.id, r.download_url)
    await mundo.pasan(24 * 60)
    await mundo.ciclo()
    assert len(mundo.buscadas) == 2
