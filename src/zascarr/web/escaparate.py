"""#1101: contexto del modo Escaparate (solo lectura, sin N+1 por bloque)."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.services import actividad, ia_ajustes, lector

LIMITE = 6


async def contexto(db: AsyncSession) -> dict:
    # Una sola consulta para «Continuar leyendo» y para lo que se dejó hace tiempo (BL-BIB7).
    empezadas = await actividad.continuar_leyendo(db, actividad.MAX_EMPEZADAS)
    continuar = empezadas[:actividad.LIMITE_CONTINUAR]
    redescubre = await actividad.redescubre(db, empezadas=empezadas)
    datos = {
        "continuar": continuar,
        "vistos": await actividad.vistos_recientemente(db, LIMITE),
        "recien": await actividad.recien_incorporados(db, LIMITE),
        "redescubre": redescubre.lista,
        **_boton(redescubre, 0),
        "autores": await actividad.autores_destacados(db, LIMITE),
        "tradiciones": await actividad.tradiciones_con_conteo(db),
        "huecos": [],
        # BL-REDESC1: sin IA configurada no se enseña nada de ella (ADR 0031).
        "ia_redescubrir": ia_ajustes.ia_configurada(get_settings()),
    }
    # BL-UX4: al final, para que un fallo no deje la sesión a medias para los demás bloques.
    datos["continuar"] = await lector.anotar_destinos(db, continuar)
    return datos


def _boton(redescubre: actividad.Redescubrir, offset: int) -> dict:
    """«Cambiar sugerencias»: solo si hay más de una página, y adónde lleva."""
    return {"hay_mas_sugerencias": redescubre.total > actividad.SUGERENCIAS_POR_PAGINA,
            "offset_siguiente": offset + actividad.SUGERENCIAS_POR_PAGINA}


async def sugerencias(db: AsyncSession, *, offset: int = 0) -> dict:
    redescubre = await actividad.redescubre(db, offset=offset)
    return {"sugerencias": redescubre.lista, **_boton(redescubre, offset)}
