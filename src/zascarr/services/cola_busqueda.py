"""BL-COLA1: orden de las búsquedas manuales y de sus llamadas a fuentes.

Estado EN MEMORIA por bucle de eventos, igual que `cerrojo_de_busqueda` y la
cortesía: la app corre con un worker. La cortesía (`utils/cortesia.py`) sigue
mandando el espaçado y los bloqueos; esta cola solo evita que varias búsquedas
pidan la misma fuente a la vez.
"""
from __future__ import annotations

import asyncio
import weakref
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

#: Dos búsquedas manuales a la vez. Las demás esperan antes de tocar la BD.
MAX_BUSQUEDAS_MANUALES = 2

_LOCK = weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, dict[str, asyncio.Lock]]()
_CUPOS = weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore]()


@asynccontextmanager
async def cola_de_fuente(fuente: str) -> AsyncIterator[None]:
    """Turno FIFO para una fuente lógica; fuentes distintas no se bloquean."""
    bucle = asyncio.get_running_loop()
    candados = _LOCK.setdefault(bucle, {})
    candado = candados.get(fuente)
    if candado is None:
        candado = candados[fuente] = asyncio.Lock()
    async with candado:
        yield


@asynccontextmanager
async def cupo_de_busqueda() -> AsyncIterator[None]:
    """Cupo de búsquedas manuales simultáneas; la espera no abre BD."""
    bucle = asyncio.get_running_loop()
    cupo = _CUPOS.get(bucle)
    if cupo is None:
        cupo = _CUPOS[bucle] = asyncio.Semaphore(MAX_BUSQUEDAS_MANUALES)
    async with cupo:
        yield
