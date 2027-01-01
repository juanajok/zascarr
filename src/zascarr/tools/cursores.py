"""Cursores opacos de página (`p2`, `p3`…). Vienen del cliente: se leen con desconfianza."""
from __future__ import annotations

import re

from zascarr.tools.contrato import ArgumentosNoValidosError

_PAGINA = re.compile(r"p([2-9]|[1-9][0-9]{1,5})")


def pagina(cursor: str | None) -> int:
    if cursor is None:
        return 1
    encontrado = _PAGINA.fullmatch(cursor)
    if encontrado is None:
        raise ArgumentosNoValidosError
    return int(encontrado.group(1))


def siguiente(actual: int, quedan: bool) -> str | None:
    return f"p{actual + 1}" if quedan else None
