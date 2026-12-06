#!/usr/bin/env python3
"""medir_busqueda_fuentes.py — BL-IA01b: qué resolvería un agente que busca en las fuentes (G0-b).

Esqueleto para las pruebas en rojo: el contrato está en `docs/design/especificacion-BL-IA01b.md`.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Senal:
    titulo: str
    anio: int | None
    origen: str


@dataclass(frozen=True)
class ResultadoFuente:
    estado: str
    resultados: list


def poblacion(metas, vigentes):
    raise NotImplementedError


def muestra(ids, n, semilla):
    raise NotImplementedError


def senal(file_name, carpeta):
    raise NotImplementedError


def coincide(titulo, anio, otro_titulo, otro_anio):
    raise NotImplementedError


def en_catalogo(senal_, catalogo):
    raise NotImplementedError


def clasificar_elemento(senal_, n_catalogo, por_fuente):
    raise NotImplementedError


def wilson(k, n):
    raise NotImplementedError


def veredicto_g0b(**_):
    raise NotImplementedError


async def buscar(elementos, fuentes, buscar_en, *, tope_s, reloj):
    raise NotImplementedError


def _fuentes_encendidas():
    raise NotImplementedError


def _buscar_en_por_defecto():
    raise NotImplementedError


def _url_de_la_base():
    raise NotImplementedError


async def medir(url, *, muestra=100, semilla=1299, tope_minutos=45, _buscar_en=None):
    raise NotImplementedError


async def main_async(argv):
    raise NotImplementedError


def main(argv):
    raise NotImplementedError


if __name__ == "__main__":
    import sys

    sys.exit(main(sys.argv[1:]))
