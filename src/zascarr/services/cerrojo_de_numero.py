"""El cerrojo de «serie + número»: quien lo tiene es el único que puede crear ese número.

Lo comparten el asistente (`vinculacion.py`) y el importador (`numero_pedido.py`, BL-INT9 R9). Nadie
espera por él DENTRO de Postgres: se intenta hasta una hora límite. El importador lo conserva hasta
que guarda el ciclo entero, y una espera cruzada le haría perderlo.
"""
from __future__ import annotations

import asyncio
import time
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

PAUSA_S = 0.2


async def tomar_cerrojo_de_numero(
    db: AsyncSession, serie_id: UUID | str, numero: str, *, hasta: float,
) -> bool:
    """`True` si se obtiene antes de `hasta` (`time.monotonic`). Dura lo que la transacción.

    «011» y «11» son el mismo número: comparten cerrojo."""
    clave = numero.strip().lower().lstrip("0") or "0"
    while True:
        if (await db.execute(
                text("SELECT pg_try_advisory_xact_lock("
                     "hashtextextended('vinc_num:' || :s || ':' || :n, 0))"),
                {"s": str(serie_id), "n": clave})).scalar_one():
            return True
        if time.monotonic() >= hasta:
            return False
        await asyncio.sleep(PAUSA_S)
