"""Interfaz (BL-IA11 §3.2); sin implementar."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Conexion:
    id: str
    scopes: frozenset


async def comprobar(clave, *, sesiones=None):
    raise NotImplementedError


async def crear(db, *, label, incluir_pendientes):
    raise NotImplementedError


async def listar(db):
    raise NotImplementedError


async def revocar(db, ident):
    raise NotImplementedError
