"""BL-AUT1 (#1739): unir dos autores (o personajes) que son el mismo, y separarlos.

El repetido no se borra: queda como otro nombre del elegido (`unido_a_id`) y sus créditos pasan a
él. Así ninguna pantalla tiene que saber de uniones, y el nombre y la identidad del repetido siguen
reservados: una fuente que los traiga encuentra al elegido en vez de crearlo otra vez.

Ninguna función confirma la transacción: lo hace quien llama.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import Table, and_, delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from zascarr.models import (
    Character,
    Creator,
    CreatorRole,
    Issue,
    IssueCreator,
    Series,
    issue_characters,
)

UNIDO, NO_EXISTE, EL_MISMO, ENCADENADO = "unido", "no-existe", "el-mismo", "encadenado"

#: Series que enseña la página de un autor o personaje; el resto se ve en la Biblioteca filtrada.
MAX_SERIES = 50
_MAX_PARECIDOS = 10


@dataclass(frozen=True)
class Tipo:
    """Lo que cambia entre autores y personajes: dónde se guardan y cómo se citan en un número."""

    modelo: type
    enlace: Table
    columna: str        # columna de `enlace` que apunta al modelo
    dato: str           # la otra columna de `enlace`: el papel, o si es protagonista
    anotado: str        # con qué clave se anota `dato` en `creditos_unidos`
    dato_en_clave: bool  # ¿puede salir dos veces en un número con distinto `dato`?

    @property
    def quien(self):
        return self.enlace.c[self.columna]


AUTOR = Tipo(Creator, IssueCreator.__table__, "creator_id", "role", "papel", True)
PERSONAJE = Tipo(Character, issue_characters, "character_id", "is_main", "principal", False)

#: Un crédito: número y, si distingue, papel.
Clave = tuple[UUID, Any]


@dataclass(frozen=True)
class Ficha:
    quien: Creator | Character
    series: list[tuple[UUID, str]]
    total: int
    otros: list[Creator | Character]


async def _bloquear(db: AsyncSession, tipo: Tipo, *ids: UUID) -> dict[UUID, Any]:
    """Las filas pedidas, bloqueadas siempre en el mismo orden."""
    m = tipo.modelo
    filas = (await db.execute(
        select(m).where(m.id.in_(ids)).order_by(m.id)
        .with_for_update().execution_options(populate_existing=True))).scalars().all()
    return {f.id: f for f in filas}


async def _unidos_a(db: AsyncSession, tipo: Tipo, elegido_id: UUID) -> list:
    m = tipo.modelo
    return list((await db.execute(
        select(m).where(m.unido_a_id == elegido_id).order_by(m.name))).scalars().all())


async def _creditos(db: AsyncSession, tipo: Tipo, quien: UUID) -> dict[Clave, Any]:
    filas = await db.execute(select(tipo.enlace.c.issue_id, tipo.enlace.c[tipo.dato])
                             .where(tipo.quien == quien))
    return {(n, d if tipo.dato_en_clave else None): d for n, d in filas.all()}


async def _poner(db: AsyncSession, tipo: Tipo, quien: UUID, creditos: dict[Clave, Any]) -> None:
    if creditos:
        await db.execute(pg_insert(tipo.enlace).on_conflict_do_nothing(), [
            {"issue_id": n, tipo.columna: quien, tipo.dato: d}
            for (n, _), d in creditos.items()])


def _anotados(tipo: Tipo, fila) -> dict[Clave, tuple[Any, bool]]:
    """Créditos que aportó un repetido → (papel o protagonista, ¿el elegido ya lo tenía?)."""
    salida = {}
    for c in fila.creditos_unidos or ():
        dato = CreatorRole(c[tipo.anotado]) if tipo is AUTOR else c[tipo.anotado]
        clave = (UUID(c["numero"]), dato if tipo.dato_en_clave else None)
        salida[clave] = (dato, c["ya_era_suyo"])
    return salida


async def unir(db: AsyncSession, tipo: Tipo, repetido_id: UUID, elegido_id: UUID) -> str:
    """Deja `repetido_id` como otro nombre de `elegido_id`. Repetirla no cambia nada."""
    if repetido_id == elegido_id:
        return EL_MISMO
    filas = await _bloquear(db, tipo, repetido_id, elegido_id)
    repetido, elegido = filas.get(repetido_id), filas.get(elegido_id)
    if repetido is None or elegido is None:
        return NO_EXISTE
    if repetido.unido_a_id == elegido_id:
        return UNIDO
    # D-4: un solo nivel. Con cadenas no se podría deshacer una sola unión.
    if repetido.unido_a_id or elegido.unido_a_id or await _unidos_a(db, tipo, repetido_id):
        return ENCADENADO

    suyos = await _creditos(db, tipo, repetido_id)
    del_elegido = set(await _creditos(db, tipo, elegido_id))
    # Lo que el elegido tiene solo porque lo trajo otro repetido no es suyo: si no se distingue, al
    # separar a los dos se quedaría con un crédito que nunca tuvo.
    prestados = {clave for otro in await _unidos_a(db, tipo, elegido_id)
                 for clave, (_, ya) in _anotados(tipo, otro).items() if not ya}
    repetido.creditos_unidos = [
        {"numero": str(clave[0]), tipo.anotado: dato.value if tipo is AUTOR else dato,
         "ya_era_suyo": clave in del_elegido - prestados}
        for clave, dato in sorted(suyos.items(), key=str)]
    repetido.unido_a_id = elegido_id
    await _poner(db, tipo, elegido_id, suyos)
    await db.execute(delete(tipo.enlace).where(tipo.quien == repetido_id))
    await db.flush()
    return UNIDO


async def separar(db: AsyncSession, tipo: Tipo, repetido_id: UUID) -> UUID | None:
    """Deshace una unión y devuelve el elegido, o None si no estaba unido."""
    m = tipo.modelo
    elegido_id = (await db.execute(
        select(m.unido_a_id).where(m.id == repetido_id))).scalar_one_or_none()
    if elegido_id is None:
        return None
    repetido = (await _bloquear(db, tipo, repetido_id, elegido_id)).get(repetido_id)
    if repetido is None or repetido.unido_a_id != elegido_id:
        return None  # otra petición la deshizo mientras esta esperaba
    anotados = _anotados(tipo, repetido)
    repetido.unido_a_id, repetido.creditos_unidos = None, None
    await db.flush()
    vivos = set((await db.execute(
        select(Issue.id).where(Issue.id.in_({n for n, _ in anotados})))).scalars().all())
    anotados = {c: v for c, v in anotados.items() if c[0] in vivos}
    await _poner(db, tipo, repetido_id, {c: dato for c, (dato, _) in anotados.items()})
    aun = {c for otro in await _unidos_a(db, tipo, elegido_id) for c in _anotados(tipo, otro)}
    for clave, (dato, ya) in anotados.items():
        if ya or clave in aun:
            continue
        condicion = and_(tipo.quien == elegido_id, tipo.enlace.c.issue_id == clave[0])
        if tipo.dato_en_clave:
            condicion &= tipo.enlace.c[tipo.dato] == dato
        await db.execute(delete(tipo.enlace).where(condicion))
    return elegido_id


async def elegido_de(db: AsyncSession, fila):
    """La propia fila, o aquella de la que es otro nombre. Solo consulta si está unida."""
    if fila.unido_a_id is None:
        return fila
    m = type(fila)
    return (await db.execute(select(m).where(m.id == fila.unido_a_id))).scalar_one()


def id_elegido(tipo: Tipo, quien: UUID):
    """Expresión SQL: el id del elegido si `quien` está unido a otro; si no, el mismo."""
    m = tipo.modelo
    return func.coalesce(select(m.unido_a_id).where(m.id == quien).scalar_subquery(), quien)


def con_ese_nombre(tipo: Tipo, texto: str):
    """Condición SQL: los que no están unidos y se llaman así, también por sus otros nombres."""
    m, otro = tipo.modelo, aliased(tipo.modelo)
    patron = f"%{texto}%"
    return m.unido_a_id.is_(None) & (
        m.name.ilike(patron)
        | select(otro.id).where(otro.unido_a_id == m.id, otro.name.ilike(patron)).exists())


def _formas(nombre: str) -> set[str]:
    """Con qué se compara un nombre: sus palabras sin orden y sus letras sin espacios ni guiones."""
    plano = "".join(c for c in unicodedata.normalize("NFKD", nombre.casefold())
                    if not unicodedata.combining(c))
    palabras = re.findall(r"\w+", plano)
    return {" ".join(sorted(palabras)), "".join(palabras)} - {""}


async def parecidos(db: AsyncSession, tipo: Tipo, fila) -> list:
    """Los que tienen las mismas palabras en otro orden o solo cambian en espacios y guiones."""
    m, formas = tipo.modelo, _formas(fila.name)
    filas = await db.execute(select(m.id, m.name).where(m.unido_a_id.is_(None), m.id != fila.id))
    ids = [i for i, nombre in filas.all() if formas & _formas(nombre)][:_MAX_PARECIDOS]
    if not ids:
        return []
    return list((await db.execute(
        select(m).where(m.id.in_(ids)).order_by(m.name))).scalars().all())


async def ficha(db: AsyncSession, tipo: Tipo, quien: UUID) -> Ficha | None:
    fila = await db.get(tipo.modelo, quien)
    if fila is None:
        return None
    suyas = (select(Issue.series_id).join(tipo.enlace, tipo.enlace.c.issue_id == Issue.id)
             .where(tipo.quien == quien))
    filas = (await db.execute(
        select(Series.id, Series.title, func.count().over()).where(Series.id.in_(suyas))
        .order_by(Series.title, Series.id).limit(MAX_SERIES))).all()
    return Ficha(fila, [(i, t) for i, t, _ in filas], filas[0][2] if filas else 0,
                 await _unidos_a(db, tipo, quien))
