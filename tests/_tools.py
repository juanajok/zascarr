"""Dobles y utilidades comunes de las pruebas de `zascarr.tools` (BL-IA10)."""
from __future__ import annotations

import time
from contextlib import asynccontextmanager
from uuid import uuid4

from zascarr.tools.contrato import ToolContext
from zascarr.tools.ejecutor import ejecutar

AMBITOS = frozenset({"library:read", "pending:read", "system:read"})


class Resultado:
    def __init__(self, filas):
        self._filas = filas

    def all(self):
        return self._filas

    def scalar(self):
        return self._filas


class FakeSession:
    """Cola de resultados; `get` por identificador. No admite escrituras."""

    def __init__(self, cola=(), objetos=None):
        self.cola = list(cola)
        self.objetos = objetos or {}
        self.sentencias: list[str] = []
        self.abierta = 0
        self.rollbacks = 0

    async def execute(self, sentencia):
        texto = str(sentencia)
        self.sentencias.append(texto)
        if texto.startswith("SET TRANSACTION"):
            return Resultado([])
        return Resultado(self.cola.pop(0))

    async def get(self, _modelo, ident):
        return self.objetos.get(ident)

    async def rollback(self):
        self.rollbacks += 1


def sesiones(db):
    @asynccontextmanager
    async def _abrir():
        db.abierta += 1
        yield db

    return _abrir


class Cuota:
    def __init__(self, queda=True):
        self.queda = queda

    def permitir(self, _principal):
        return self.queda


def contexto(ambitos=AMBITOS, plazo=30.0):
    return ToolContext(principal_id="prueba", channel="mcp", scopes=frozenset(ambitos),
                       request_id=uuid4(), deadline=time.monotonic() + plazo)


async def llamar(db, nombre, argumentos=None, *, ambitos=AMBITOS, plazo=30.0, cuota=None):
    return await ejecutar(nombre, argumentos or {}, contexto(ambitos, plazo),
                          sesiones=sesiones(db), cuota=cuota or Cuota())
