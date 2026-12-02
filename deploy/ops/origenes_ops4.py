"""Versiones de origen de OPS4 auditadas, desde las que se admite migrar.

La lista vive en el código y se revisa con el SHA que la cambia: el operador no
la amplía desde el entorno ni a partir de lo que encuentre instalado
(docs/design/especificacion-ops4-origenes-auditados.md).

Guarda commits y no identidades porque la identidad instalada depende del
perfil de renderizado de cada host: el migrador la reconstruye para cada commit
con el perfil local y la compara con la instalada.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

_SHA40 = re.compile(r"[0-9a-f]{40}\Z")


@dataclass(frozen=True)
class OrigenAuditado:
    """Commit auditado y referencia breve al dictamen de SecOps que lo admite."""

    sha: str
    dictamen: str


#: Vacía: ninguna generación OPS4 se ha auditado ni desplegado todavía. Añadir
#: una entrada exige el dictamen de SecOps sobre el SHA que la añade.
ORIGENES_AUDITADOS: tuple[OrigenAuditado, ...] = ()


def validar(origenes: Iterable[OrigenAuditado]) -> None:
    """Eleva `ValueError` ante un SHA mal formado o repetido o un dictamen vacío."""
    vistos: set[str] = set()
    for origen in origenes:
        if not isinstance(origen, OrigenAuditado):
            raise ValueError("entrada de origen inválida")
        if not isinstance(origen.sha, str) or _SHA40.fullmatch(origen.sha) is None:
            raise ValueError("SHA de origen inválido")
        if origen.sha in vistos:
            raise ValueError("SHA de origen repetido")
        if not isinstance(origen.dictamen, str) or not origen.dictamen.strip():
            raise ValueError("origen sin dictamen")
        vistos.add(origen.sha)
