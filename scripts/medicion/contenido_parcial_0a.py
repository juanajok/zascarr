"""BL-PARC0A — inventario 0A del «contenido parcial». ESQUELETO (rojo de SDD+TDD)."""
from __future__ import annotations


async def leer_con(conexion):
    raise NotImplementedError


async def leer_registros(url):
    raise NotImplementedError


def main(argv=None, *, leer=leer_registros) -> int:
    raise NotImplementedError
