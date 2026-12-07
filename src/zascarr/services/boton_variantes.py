"""BL-IA02: botón con variantes (búsqueda determinista mejorada, sin IA).

Esqueleto para las pruebas en rojo; contrato en `docs/design/especificacion-BL-IA02.md` §4.1.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Consulta:
    variante: str
    fuente: str
    texto: str
    estado: str
    resultados: int


def elegir_edicion(candidatos, pistas):
    raise NotImplementedError


async def encontrar_edicion(titulo, anio, carpeta, fuentes, buscar_en, presupuesto=6):
    raise NotImplementedError


def extraer_numeros(nombre):
    raise NotImplementedError


def identificar_numero(candidatos_numero, numeros_de_la_edicion):
    raise NotImplementedError
