#!/usr/bin/env python3
"""medir_ambiguedad_cola.py — BL-IA01 (#1299): cuántos pendientes deja ambiguos el emparejador (puerta G0).

Esqueleto para las pruebas en rojo: el contrato está en `docs/design/especificacion-BL-IA01.md`.
"""
from __future__ import annotations

PREFIJOS: dict[str, str] = {}
FRAGMENTOS: tuple[str, ...] = ()


def clasificar(meta, vigentes) -> str:
    raise NotImplementedError


def veredicto_g0(*, ambiguos: int, no_evaluables: int, total: int,
                 umbral_numero: int, umbral_porcentaje: int) -> str:
    raise NotImplementedError


def porcentaje(a: int, total: int) -> str:
    raise NotImplementedError


def _url_de_la_base() -> str:
    raise NotImplementedError


async def medir(url: str, *, umbral_numero: int = 100, umbral_porcentaje: int = 15,
                _durante=None) -> dict:
    raise NotImplementedError


async def main_async(argv: list[str]) -> int:
    raise NotImplementedError


def main(argv: list[str]) -> int:
    raise NotImplementedError
