"""BL-CAD2: estado de fuente que sobrevive a un reinicio.

Solo los bloqueos (`429`/`flood`) se guardan; la espera de cola o de reintento
vive en el deseo (`next_retry_at`). La tabla es diminuta y no guarda URL,
consulta ni credenciales: fuente, origen, hasta, motivo y actualización.

`CortesiaProceso` sigue siendo puro (sin BD). Este servicio traduce entre sus
bloqueos en memoria y la tabla; la carga al arrancar no impide arrancar si la
lectura falla.
"""
from __future__ import annotations

from datetime import UTC, datetime

import structlog
from sqlalchemy import case, delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from zascarr.database import async_session_factory
from zascarr.models import BloqueoCortesia
from zascarr.utils.cortesia import cortesia_de_proceso

logger = structlog.get_logger()


async def guardar_bloqueo(
    fuente: str, host: str, hasta: datetime, motivo: str, *, fabrica=None
) -> bool:
    """Guarda o prolonga un bloqueo sin acortar uno vigente. Nunca lanza."""
    fabrica = fabrica or async_session_factory
    try:
        async with fabrica() as sesion:
            sentencia = pg_insert(BloqueoCortesia).values(
                fuente=fuente, host=host, bloqueada_hasta=hasta, motivo=motivo,
                actualizada_at=func.now(),
            )
            sentencia = sentencia.on_conflict_do_update(
                index_elements=["fuente", "host"],
                set_={
                    "bloqueada_hasta": func.greatest(
                        BloqueoCortesia.bloqueada_hasta, sentencia.excluded.bloqueada_hasta),
                    "motivo": case(
                        (sentencia.excluded.bloqueada_hasta > BloqueoCortesia.bloqueada_hasta,
                         sentencia.excluded.motivo),
                        else_=BloqueoCortesia.motivo),
                    "actualizada_at": func.now(),
                },
            )
            await sesion.execute(sentencia)
            await sesion.commit()
        return True
    except Exception:
        logger.exception("cortesia.guardar_bloqueo_fallido", fuente=fuente)
        return False


async def cargar_bloqueos(*, fabrica=None) -> int:
    """Aplica los bloqueos vigentes y borra los vencidos. Nunca lanza."""
    fabrica = fabrica or async_session_factory
    ahora = datetime.now(UTC)
    try:
        async with fabrica() as sesion:
            filas = (await sesion.execute(
                select(BloqueoCortesia).where(BloqueoCortesia.bloqueada_hasta > ahora)
            )).scalars().all()
            await sesion.execute(
                delete(BloqueoCortesia).where(BloqueoCortesia.bloqueada_hasta <= ahora))
            await sesion.commit()
    except Exception:
        logger.exception("cortesia.cargar_bloqueos_fallido")
        return 0
    for fila in filas:
        cortesia_de_proceso().restaurar_bloqueo(
            fila.fuente, fila.host, fila.bloqueada_hasta, fila.motivo)
    return len(filas)
