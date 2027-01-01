"""BL-INT7b-4: qué número se enseña en «Por revisar» cuando la lectura actual no da uno fiable.

Contrato: `docs/design/especificacion-BL-INT7b-4.md` §3. Módulo puro: sin BD, red ni ficheros. No
decide nada: quien lo usa enseña el número con su procedencia y la persona confirma. Ni el matcher
ni el importador lo usan.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

import structlog

from zascarr.core.numeracion_resuelta import Funcion, NumeracionResuelta, resolver_numeracion
from zascarr.utils.naming import ParsedComicName

log = structlog.get_logger()

#: Nombres que recuerda la caché: varias páginas de «Por revisar» y las dos lecturas del asistente.
MAX_NOMBRES = 512

_ANIO = re.compile(r"(?:19|20)\d{2}")
#: N1b: un marcador editorial delante manda sobre la sospecha de que la cifra sea un año.
_ANIO_CON_MARCADOR = re.compile(
    r"(?:#|\b(?:n[º°.]|no\.|n[uú]m(?:ero)?\b\.?|issue\b|tomo\b|t))\s*(?:19|20)\d{2}(?!\d)",
    re.IGNORECASE)
_FUNCIONES = (Funcion.NUMERO_EDITORIAL, Funcion.TOMO)

Procedencia = Literal["nombre", "recuperado", "ninguno"]


@dataclass(frozen=True)
class NumeroLeido:
    """El número que se enseña y de dónde sale."""
    numero: str | None
    procedencia: Procedencia

    @property
    def recuperado(self) -> bool:
        return self.procedencia == "recuperado"


@lru_cache(maxsize=MAX_NOMBRES)
def resolver_en_cache(nombre: str) -> NumeracionResuelta:
    """El resultado puro del resolutor para un nombre: nada de la persona ni del catálogo."""
    return resolver_numeracion(nombre)


def _recuperar(nombre: str) -> str | None:
    """El número de una lectura única, sin ceros a la izquierda (como el parser), o `None`."""
    try:
        r = resolver_en_cache(nombre)
        p = r.principal
        if r.resolucion != "unica" or p is None or p.funcion not in _FUNCIONES:
            return None
        escrito = str(p.detalle.get("numero", p.literal)).strip()
    except Exception as exc:  # noqa: BLE001 — N5: una lectura extra no puede romper la pantalla
        log.warning("numero_para_revisar.fallo", error=type(exc).__name__)
        return None
    if not escrito[:1].isdigit():
        return None
    sin_ceros = escrito.lstrip("0")
    return sin_ceros if sin_ceros[:1].isdigit() else f"0{sin_ceros}"


def numero_para_revisar(nombre: str, parsed: ParsedComicName) -> NumeroLeido:
    """N1…N5: la lectura actual, salvo que no haya número (o parezca un año) y el resolutor dé una
    lectura única."""
    actual = parsed.issue_number or None
    lectura_actual = NumeroLeido(actual, "nombre" if actual else "ninguno")
    if parsed.is_annual or parsed.is_special or parsed.is_pack:
        return lectura_actual
    if actual and (not _ANIO.fullmatch(actual) or _ANIO_CON_MARCADOR.search(nombre)):
        return lectura_actual
    numero = _recuperar(nombre)
    if numero is None or numero == actual:
        return lectura_actual
    return NumeroLeido(numero, "recuperado")
