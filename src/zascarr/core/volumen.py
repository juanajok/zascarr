"""El volumen de una serie y el que declara un archivo.

Un solo sitio para el matcher (la guarda de BL-MATCH1) y para los vínculos dudosos (BL-VINC1).
Especificación: `docs/design/especificacion-BL-MATCH1.md`.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

#: El volumen en un título («Vol. 3», «Volume 2», «v2», «Tomo 1»).
VOLUMEN = re.compile(r"\b(?:vol(?:ume|umen)?|v|tomo)\.?\s*(\d+)\b", re.IGNORECASE)
#: Lo mismo, hasta el final: para comparar títulos sin su volumen (BL-VINC1 R6).
_VOLUMEN_HASTA_EL_FINAL = re.compile(
    r"\b(?:vol(?:ume|umen)?|v|tomo)\.?\s*\d+\b.*$", re.IGNORECASE)
#: BL-MATCH1 E2: en una carpeta, «Tomo N» suele ser un tomo y no el volumen de la serie.
_VOLUMEN_DE_SERIE_EN_CARPETA = re.compile(
    r"\b(?:vol(?:ume|umen)?|v)\.?\s*(\d+)\b", re.IGNORECASE)
#: BL-MATCH1 E1: un número de este rango es un año («v2016»), no un volumen ordinal.
_ANIOS = range(1900, 2100)


def normalizar(texto: str | None) -> str:
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    t = re.sub(r"\(.*?\)|\[.*?\]", " ", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def base_titulo(texto: str | None) -> str:
    """El título sin volumen (ni lo que le sigue), paréntesis ni corchetes, normalizado."""
    return normalizar(_VOLUMEN_HASTA_EL_FINAL.sub("", texto or ""))


def habla_de(nombre_carpeta: str, titulo: str) -> bool:
    """El título de la carpeta habla de la serie si uno empieza por el otro (BL-VINC1 R6)."""
    bc, bs = base_titulo(nombre_carpeta), base_titulo(titulo)
    return bool(bc and bs and (bc.startswith(bs) or bs.startswith(bc)))


def volumen_explicito(volumen: int | None, titulo: str | None) -> int | None:
    """`Series.volume` o, si está vacío, el del título («Batman Vol 1»)."""
    if volumen is not None:
        return volumen
    m = VOLUMEN.search(titulo or "")
    return int(m.group(1)) if m else None


def volumen_para_la_guarda(
    ruta: Path, titulo: str, volumen_del_nombre: int | None, es_el_numero: bool = False,
) -> int | None:
    """BL-MATCH1 R1: el volumen que el archivo declara frente a la serie `titulo`, o None.

    El del nombre, salvo que ese marcador haga de número del archivo; si el nombre no declara
    ninguno, el de la carpeta más cercana que diga «Vol» o «v», y solo si la carpeta habla de la
    serie. Un año no es un volumen, y el del nombre no se sustituye entonces por el de la carpeta.
    """
    volumen = None if es_el_numero else volumen_del_nombre
    if volumen is None:
        for parte in reversed(ruta.parts[:-1]):
            m = _VOLUMEN_DE_SERIE_EN_CARPETA.search(parte)
            if m:
                volumen = int(m.group(1)) if habla_de(ruta.parent.name, titulo) else None
                break
    return None if volumen is None or volumen in _ANIOS else volumen


def volumen_contradice(
    declarado: int, de_la_serie: int | None, comienzo: int | None,
) -> bool | None:
    """BL-INT9: ¿el volumen declarado no es el de la serie? `None` si no hay con qué compararlo.

    Un año («v2016») se compara con el comienzo de la serie, con el margen de ±1 del matcher."""
    if declarado in _ANIOS:
        return None if comienzo is None else abs(declarado - comienzo) > 1
    if de_la_serie is None or de_la_serie in _ANIOS:
        return None
    return declarado != de_la_serie


_ANIO_ENTRE_PARENTESIS = re.compile(r"\((\d{4})\)")


def pistas_de_carpeta(carpeta: str | None, nombre: str,
                      titulo: str | None) -> tuple[int | None, int | None]:
    """BL-IA05 C3: (volumen, año) que dice la carpeta INMEDIATA, solo si habla de la serie.

    Nunca mira una carpeta superior. El año vale si es el único entre paréntesis."""
    carpeta = Path(carpeta or "").name
    if not carpeta or not habla_de(carpeta, titulo or ""):
        return None, None
    volumen = volumen_para_la_guarda(Path(carpeta) / nombre, titulo or "", None)
    anios = {int(a) for a in _ANIO_ENTRE_PARENTESIS.findall(carpeta) if int(a) in _ANIOS}
    return volumen, anios.pop() if len(anios) == 1 else None
