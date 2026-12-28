"""BL-QUIERO2: por qué una búsqueda aparta un resultado y cómo se enseña lo apartado.

Sin red ni base de datos: el orquestador decide el motivo de cada uno y aquí se agrupan.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from zascarr.services.prowlarr import SearchResult

#: Filas que se enseñan de cada grupo: con un nombre corto hay cientos de resultados ajenos.
TOPE_POR_GRUPO = 5


class MotivoApartado(StrEnum):
    """El filtro que aparta un resultado. El orden de declaración es el de la pantalla."""

    NADIE_LO_COMPARTE = "nadie_lo_comparte"
    PESA_DEMASIADO = "pesa_demasiado"
    TOMO = "tomo"
    OTRO_NUMERO = "otro_numero"
    SIN_NUMERO = "sin_numero"
    OTRA_SERIE = "otra_serie"
    SIN_EL_NOMBRE = "sin_el_nombre"

    @property
    def titulo(self) -> str:
        return _TITULOS[self]

    @property
    def en_frase(self) -> str:
        """El título dentro de una frase: solo cambia la primera letra («MB» no se toca)."""
        return self.titulo[0].lower() + self.titulo[1:]

    @property
    def puede_no_llegar(self) -> bool:
        return self is MotivoApartado.NADIE_LO_COMPARTE


_TITULOS = {
    MotivoApartado.NADIE_LO_COMPARTE: "Encaja, pero nadie lo comparte ahora",
    MotivoApartado.PESA_DEMASIADO: "Encaja, pero pesa más de 500 MB",
    MotivoApartado.TOMO: "Tomo o recopilatorio",
    MotivoApartado.OTRO_NUMERO: "Otro número",
    MotivoApartado.SIN_NUMERO: "Sin número en el nombre",
    MotivoApartado.OTRA_SERIE: "Otra serie",
    MotivoApartado.SIN_EL_NOMBRE: "No lleva el nombre de la serie",
}

#: Encajan con lo pedido (serie y número) y se apartan solo por cómo se descargan.
ENCAJAN = frozenset({MotivoApartado.NADIE_LO_COMPARTE, MotivoApartado.PESA_DEMASIADO})
#: Llevan el nombre, pero no son el número pedido de la serie pedida.
NO_ES_EL_NUMERO = frozenset({MotivoApartado.TOMO, MotivoApartado.OTRO_NUMERO,
                             MotivoApartado.SIN_NUMERO, MotivoApartado.OTRA_SERIE})


@dataclass(frozen=True)
class GrupoApartado:
    motivo: MotivoApartado
    visibles: list[SearchResult]
    total: int

    @property
    def titulo(self) -> str:
        return self.motivo.titulo

    @property
    def resto(self) -> int:
        return self.total - len(self.visibles)


def _sin_extension_de_tebeo(resultado: SearchResult) -> bool:
    nombre = resultado.title.lower()
    return not (".cbz" in nombre or ".cbr" in nombre)


def agrupar(apartados: Iterable[tuple[SearchResult, MotivoApartado]]) -> list[GrupoApartado]:
    """Los grupos con algo, en el orden de `MotivoApartado`; dentro, primero `.cbz` y `.cbr`."""
    por_motivo: dict[MotivoApartado, list[SearchResult]] = {}
    for resultado, motivo in apartados:
        por_motivo.setdefault(motivo, []).append(resultado)
    return [
        GrupoApartado(motivo, sorted(lista, key=_sin_extension_de_tebeo)[:TOPE_POR_GRUPO],
                      len(lista))
        for motivo in MotivoApartado
        if (lista := por_motivo.get(motivo))
    ]
