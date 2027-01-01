"""BL-COLA1: cola por fuente y cupo de búsquedas manuales."""
from __future__ import annotations

import asyncio

import pytest

from zascarr.services.cola_busqueda import cola_de_fuente, cupo_de_busqueda


@pytest.mark.asyncio
async def test_cola_fuente_serializa_la_misma_fuente():
    activas = 0
    maximo = 0

    async def operacion():
        nonlocal activas, maximo
        async with cola_de_fuente("foro"):
            activas += 1
            maximo = max(maximo, activas)
            await asyncio.sleep(0)
            activas -= 1

    await asyncio.gather(*(operacion() for _ in range(3)))

    assert maximo == 1


@pytest.mark.asyncio
async def test_cola_fuente_no_bloquea_fuentes_distintas():
    dentro_foro = asyncio.Event()
    dentro_prowlarr = asyncio.Event()

    async def foro():
        async with cola_de_fuente("foro"):
            dentro_foro.set()
            await asyncio.wait_for(dentro_prowlarr.wait(), 1)

    async def prowlarr():
        await asyncio.wait_for(dentro_foro.wait(), 1)
        async with cola_de_fuente("prowlarr"):
            dentro_prowlarr.set()

    await asyncio.gather(foro(), prowlarr())


@pytest.mark.asyncio
async def test_cola_fuente_libera_al_cancelar():
    await asyncio.sleep(0)

    async def operacion():
        async with cola_de_fuente("foro"):
            await asyncio.sleep(0)

    tarea = asyncio.create_task(operacion())
    tarea.cancel()
    with pytest.raises(asyncio.CancelledError):
        await tarea
    async with cola_de_fuente("foro"):
        pass


@pytest.mark.asyncio
async def test_cupo_manual_atiende_solo_dos_a_la_vez():
    activas = 0
    maximo = 0

    async def busqueda():
        nonlocal activas, maximo
        async with cupo_de_busqueda():
            activas += 1
            maximo = max(maximo, activas)
            await asyncio.sleep(0)
            activas -= 1

    await asyncio.gather(*(busqueda() for _ in range(4)))

    assert maximo == 2


@pytest.mark.asyncio
async def test_consultar_fuentes_usa_las_colas_de_fuente(monkeypatch):
    from zascarr.services.orchestrator import Orchestrator

    class Orq(Orchestrator):
        def __init__(self):
            super().__init__(db=None)
            self.activas = 0
            self.maximo = 0
            self.foro = 0

        async def _prowlarr_variantes(self, *args, **kwargs):
            self.activas += 1
            self.maximo = max(self.maximo, self.activas)
            await asyncio.sleep(0)
            self.activas -= 1
            return [], None

        async def _forum_candidates(self, query, numero=None):
            self.foro += 1
            return []

    class Ajustes:
        prowlarr_enabled = True
        blog_feed_enabled = False
        forum_enabled = False

    monkeypatch.setattr("zascarr.services.orchestrator.get_settings", lambda: Ajustes())
    orq = Orq()

    await asyncio.gather(*(orq.consultar_fuentes("x", set()) for _ in range(3)))

    assert orq.maximo == 1
    assert orq.foro == 3


@pytest.mark.asyncio
async def test_buscar_ahora_no_toca_la_bd_mientras_espera_turno(monkeypatch):
    """BL-COLA1: la puerta legal y la BD van después del cupo (regreso 2026-12-29)."""
    from uuid import uuid4
    from starlette.requests import Request
    from zascarr.web.wishlist import buscar_ahora

    llamada = asyncio.Event()

    async def legal(*args, **kwargs):
        llamada.set()

    monkeypatch.setattr("zascarr.web.wishlist.require_legal_acknowledgment", legal)
    peticion = Request({"type": "http", "method": "POST",
                        "path": f"/ui/wishlist/{uuid4()}/buscar-ahora", "headers": []})

    async with cupo_de_busqueda():
        async with cupo_de_busqueda():
            tarea = asyncio.create_task(buscar_ahora(uuid4(), peticion, db=object()))
            await asyncio.sleep(0)
            assert not llamada.is_set()
            tarea.cancel()
            with pytest.raises(asyncio.CancelledError):
                await tarea
