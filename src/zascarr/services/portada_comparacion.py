"""BL-PORT9: comparar la portada local de un archivo con la portada de su número en la fuente.

La única pista automática es positiva: `True` cuando las dos imágenes se leen y su dHash está a
<= 11 bits. `False` y `None` no se enseñan como «no se parece»; la persona ve las dos portadas.
"""
from __future__ import annotations

import asyncio
from pathlib import Path

from zascarr.config import get_settings
from zascarr.utils.cover import fetch_and_cache_cover, ruta_portada_descubrir
from zascarr.utils.portada_hash import coinciden_las_portadas


async def comparar_portada_con_numero(
    ruta_local: Path, url_fuente: str, *, settings=None,
) -> bool | None:
    """Descarga (o reutiliza) la portada de la fuente en la caché existente y la compara.

    Devuelve `True` solo si hay coincidencia acreditada, `False` si las dos se leen y no coincide,
    y `None` si falta alguna imagen o no se puede leer. No escribe en la base ni en la biblioteca.
    """
    ajustes = settings or get_settings()
    destino = ruta_portada_descubrir(url_fuente, ajustes)
    if (not await asyncio.to_thread(destino.exists)
            and not await fetch_and_cache_cover(url_fuente, destino)):
        return None
    try:
        local, fuente = await asyncio.to_thread(
            lambda: (ruta_local.read_bytes(), destino.read_bytes()))
    except OSError:
        return None
    return await asyncio.to_thread(coinciden_las_portadas, local, fuente)
