"""BL-NUM1: qué números tiene una serie según su fuente, y la cuenta de lo que tienes y te falta.

Antes se guardaba solo CUÁNTOS números tiene la serie y se suponía que iban del 1 al total. Comic
Vine incluye en ese total el #0, el #1.000.000 o el #½, así que la cuenta no sumaba y se pedían
números que no existen. Ahora se guarda la LISTA en `metadata_["numeros_fuente"]`; con ella
cuenta `contar`.

Puro: sin base de datos ni red. La consulta vive en `EnrichmentService._actualizar_numeros_cv` y la
misma regla en SQL, en `services/series.py::condicion_estado_coleccion`.
"""
from __future__ import annotations

import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

#: Clave de la lista en `Series.metadata_`.
CLAVE = "numeros_fuente"
#: Cada cuánto se relee la lista de una serie (D3 del PO, 2026-12-25).
TTL_NUMEROS = timedelta(days=7)
#: Cotas de lo que se guarda de un tercero y no es un número entero («½», «23.1»).
MAX_OTROS = 50
MAX_TEXTO_OTRO = 20

_ENTERO = re.compile(r"[0-9]{1,7}")


@dataclass(frozen=True)
class Cuenta:
    """Lo que tienes DE la lista y lo que te falta suman siempre `total`; `fuera` va aparte."""
    total: int
    tienes: int
    faltantes: list[int]
    fuera: tuple[int, ...]
    con_lista: bool

    @property
    def otra_edicion(self) -> bool:
        """D2 del PO: con más números fuera de la lista que dentro, la serie asignada no es esa."""
        return self.con_lista and len(self.fuera) > self.tienes


def lista_vigente(metadata: Any, comic_vine_id: int | None,
                  protegidos: Collection[str] | None) -> frozenset[int] | None:
    """La lista guardada, si es de ESTA serie y la persona no ha escrito el total a mano."""
    if comic_vine_id is None or "total_issues" in (protegidos or ()):
        return None
    entrada = metadata.get(CLAVE) if isinstance(metadata, dict) else None
    if not isinstance(entrada, dict) or entrada.get("volumen") != comic_vine_id:
        return None
    numeros = entrada.get("numeros")
    return frozenset(numeros) if isinstance(numeros, list) and numeros else None


def contar(total: int | None, poseidos: Collection[int], *, metadata: Any = None,
           comic_vine_id: int | None = None, protegidos: Collection[str] | None = None) -> Cuenta:
    """La única cuenta de números: sobre la lista de la fuente o, sin ella, del 1 al total."""
    lista = lista_vigente(metadata, comic_vine_id, protegidos)
    esperados = lista if lista is not None else frozenset(range(1, (total or 0) + 1))
    tengo = frozenset(poseidos)
    return Cuenta(total=len(esperados), tienes=len(tengo & esperados),
                  faltantes=sorted(esperados - tengo), fuera=tuple(sorted(tengo - esperados)),
                  con_lista=lista is not None)


def numero_entero(texto: str | None) -> int | None:
    """El número si es un entero como los de la lista («007» es 7); con letra o decimal, `None`."""
    texto = (texto or "").strip()
    return int(texto) if _ENTERO.fullmatch(texto) else None


def _separar(valores: Iterable[object]) -> tuple[list[int], list[str]]:
    enteros: set[int] = set()
    otros: list[str] = []
    for valor in valores:
        texto = "".join(c for c in str(valor or "") if c.isprintable()).strip()[:MAX_TEXTO_OTRO]
        if _ENTERO.fullmatch(texto):
            enteros.add(int(texto))
        elif texto and texto not in otros and len(otros) < MAX_OTROS:
            otros.append(texto)
    return sorted(enteros), otros


def aplicar_numeros(serie: Any, respuesta: list[str] | None, ahora: datetime) -> bool:
    """Guarda la lista completa de la fuente y pone al día `total_issues`; `True` si había lista.

    Sin lista utilizable solo anota el intento: la que hubiera de esta misma serie se conserva.
    """
    metadata = dict(serie.metadata_ or {})
    volumen = int(serie.comic_vine_id)
    previa = metadata.get(CLAVE)
    entrada = dict(previa) if isinstance(previa, dict) and previa.get("volumen") == volumen else {}
    entrada.update(volumen=volumen, ultimo_intento=ahora.isoformat())
    numeros, otros = _separar(respuesta or [])
    if numeros:
        entrada.update(numeros=numeros, otros=otros, fecha=ahora.isoformat())
        serie.total_issues = len(respuesta or [])
    # Un dict nuevo: SQLAlchemy no detecta las mutaciones in-place de JSONB.
    serie.metadata_ = {**metadata, CLAVE: entrada}
    return bool(numeros)
