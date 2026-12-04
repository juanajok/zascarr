"""BL-BIB5: búsquedas de la Biblioteca guardadas con un nombre.

Única fuente de verdad de las reglas (nombre, duplicados, tope). La consulta llega ya validada
por `web.library.consulta_guardable`, que depende de la ruta de la Biblioteca. No hace `commit`.
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.models import LibrarySavedView

NOMBRE_MAX = 80
TOPE = 50

NOMBRE_VACIO = "Escribe un nombre para la búsqueda."
NOMBRE_LARGO = f"El nombre no puede pasar de {NOMBRE_MAX} caracteres."
NOMBRE_NO_VALIDO = "El nombre tiene caracteres no válidos."
NOMBRE_REPETIDO = "Ya tienes una búsqueda guardada con ese nombre."
CONSULTA_REPETIDA = "Esta búsqueda ya está guardada como «{nombre}»."
TOPE_ALCANZADO = f"Ya tienes {TOPE} búsquedas guardadas. Borra alguna para guardar otra."
NO_EXISTE = "Esa búsqueda ya no existe."


@dataclass(frozen=True)
class Resultado:
    ok: bool
    busqueda: LibrarySavedView | None = None
    error: str = ""
    tope: bool = False
    inexistente: bool = False


def _validar_nombre(valor: str) -> tuple[str, str]:
    nombre = (valor or "").strip()
    if not nombre:
        return "", NOMBRE_VACIO
    if len(nombre) > NOMBRE_MAX:
        return "", NOMBRE_LARGO
    if any(ord(c) < 32 or ord(c) == 127 for c in nombre):
        return "", NOMBRE_NO_VALIDO
    return nombre, ""


async def listar(db: AsyncSession) -> list[LibrarySavedView]:
    """Todas (como mucho `TOPE`), por nombre sin distinguir mayúsculas (D-4)."""
    return list((await db.execute(
        select(LibrarySavedView)
        .order_by(func.lower(LibrarySavedView.name), LibrarySavedView.id)
    )).scalars().all())


async def obtener(db: AsyncSession, busqueda_id: UUID) -> LibrarySavedView | None:
    return await db.get(LibrarySavedView, busqueda_id)


async def crear(db: AsyncSession, *, nombre: str, consulta: str) -> Resultado:
    limpio, error = _validar_nombre(nombre)
    if error:
        return Resultado(False, error=error)
    existentes = await listar(db)
    for fila in existentes:
        if fila.query == consulta:
            return Resultado(False, error=CONSULTA_REPETIDA.format(nombre=fila.name))
    if any(fila.name.lower() == limpio.lower() for fila in existentes):
        return Resultado(False, error=NOMBRE_REPETIDO)
    if len(existentes) >= TOPE:
        return Resultado(False, error=TOPE_ALCANZADO, tope=True)
    nueva = LibrarySavedView(name=limpio, query=consulta)
    db.add(nueva)
    await db.flush()
    return Resultado(True, busqueda=nueva)


async def renombrar(db: AsyncSession, busqueda_id: UUID, *, nombre: str) -> Resultado:
    fila = await obtener(db, busqueda_id)
    if fila is None:
        return Resultado(False, error=NO_EXISTE, inexistente=True)
    limpio, error = _validar_nombre(nombre)
    if error:
        return Resultado(False, busqueda=fila, error=error)
    if any(otra.id != fila.id and otra.name.lower() == limpio.lower()
           for otra in await listar(db)):
        return Resultado(False, busqueda=fila, error=NOMBRE_REPETIDO)
    fila.name = limpio
    await db.flush()
    return Resultado(True, busqueda=fila)


async def borrar(db: AsyncSession, busqueda_id: UUID) -> str | None:
    """Borra solo la búsqueda guardada; devuelve su nombre, o `None` si ya no existe."""
    fila = await obtener(db, busqueda_id)
    if fila is None:
        return None
    nombre = fila.name
    await db.delete(fila)
    await db.flush()
    return nombre
