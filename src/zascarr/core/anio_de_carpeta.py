"""BL-MATCH3: el año de una carpeta que es solo un año, y si contradice el comienzo de una serie.

Un solo sitio para el matcher y para «Series que faltan».
Especificación: `docs/design/especificacion-BL-MATCH3.md`.

La regla es asimétrica: una serie de 1963 puede publicar un número en 1998, pero una que empieza
en 2011 no. Por eso el año solo descarta; que no contradiga a una serie no la confirma.
"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from zascarr.utils.naming import ParsedComicName

#: D-1: años de diferencia que se explican por el margen editorial (portada de enero, salida en otoño).
MARGEN = 1

#: R1: «1998», «1987-1990» o «1987-90», y nada más.
_SOLO_ANIO = re.compile(r"((?:19|20)\d{2})(?:\s*-\s*((?:19|20)\d{2}|\d{2}))?")

#: R5: el archivo o la serie pueden haber salido años después que las historias que recogen.
#: Ante cualquier indicio la regla se abstiene, así que la lista es amplia a propósito.
_REEDICION = re.compile(
    r"\b(?:integral\w*|omnibus|omnigold|deluxe|absolute|tomo|tpb|hc|hardcover|recopila\w*|"
    r"antolog\w*|facs[ií]mil\w*|reedici\w*|remaster\w*|biblioteca|colecci\w*|coleccionable\w*|"
    r"obras?|edici[oó]n|lo mejor|saga de)\b", re.IGNORECASE)


def anio_de_carpeta(nombre: str) -> int | None:
    """El año de una carpeta cuyo nombre es solo un año; de un intervalo, el último."""
    m = _SOLO_ANIO.fullmatch(nombre.strip())
    if m is None:
        return None
    primero, resto = int(m.group(1)), m.group(2)
    if resto is None:
        return primero
    ultimo = int(resto) if len(resto) == 4 else primero // 100 * 100 + int(resto)
    if len(resto) == 2 and ultimo < primero:      # «1999-02» acaba en 2002
        ultimo += 100
    return ultimo if ultimo >= primero else None


def anio_del_archivo(carpeta: str, nombre: str, parsed: ParsedComicName,
                     anio_de_comicinfo: int | None = None) -> int | None:
    """R1, R2 y R5: el año de la carpeta que vale como evidencia de ESTE archivo, o None.

    No vale si el archivo trae su propio año, si es un paquete o si puede ser una reedición."""
    if parsed.year is not None or anio_de_comicinfo is not None:
        return None
    if parsed.is_pack or parsed.edition_kind is not None or _REEDICION.search(nombre):
        return None
    return anio_de_carpeta(carpeta)


def empieza_despues(titulo: str, comienzo: int | None, anio: int | None) -> bool:
    """R3: la serie empieza demasiado tarde para haber publicado algo ese año."""
    if comienzo is None or anio is None or _REEDICION.search(titulo):
        return False
    return comienzo > anio + MARGEN
