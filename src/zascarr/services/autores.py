"""BL-AUT1 (#1739): unir dos autores que son la misma persona, y separarlos.

El repetido no se borra: queda como otro nombre del elegido (`Creator.unido_a_id`) y sus créditos
pasan a él. Así ninguna pantalla tiene que saber de uniones, y el nombre y la identidad del repetido
siguen reservados: una fuente que los traiga encuentra al elegido en vez de crearlo otra vez.

Ninguna función confirma la transacción: lo hace quien llama.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from zascarr.models import Creator, CreatorRole, Issue, IssueCreator, Series

UNIDO, NO_EXISTE, EL_MISMO, ENCADENADO = "unido", "no-existe", "el-mismo", "encadenado"

#: Series que enseña la página de un autor; el resto se ve en la Biblioteca filtrada.
MAX_SERIES = 50
_MAX_PARECIDOS = 10


@dataclass(frozen=True)
class FichaAutor:
    autor: Creator
    series: list[tuple[UUID, str]]
    total: int
    otros: list[Creator]


async def _bloquear(db: AsyncSession, *ids: UUID) -> dict[UUID, Creator]:
    """Los autores pedidos, con sus filas bloqueadas siempre en el mismo orden."""
    filas = (await db.execute(
        select(Creator).where(Creator.id.in_(ids)).order_by(Creator.id)
        .with_for_update().execution_options(populate_existing=True))).scalars().all()
    return {a.id: a for a in filas}


async def _unidos_a(db: AsyncSession, autor_id: UUID) -> list[Creator]:
    return list((await db.execute(
        select(Creator).where(Creator.unido_a_id == autor_id).order_by(Creator.name)
    )).scalars().all())


async def _creditos(db: AsyncSession, autor_id: UUID) -> set[tuple[UUID, str]]:
    filas = await db.execute(select(IssueCreator.issue_id, IssueCreator.role)
                             .where(IssueCreator.creator_id == autor_id))
    return {(numero, papel.value) for numero, papel in filas.all()}


async def _poner(db: AsyncSession, autor_id: UUID, creditos: set[tuple[UUID, str]]) -> None:
    if creditos:
        await db.execute(pg_insert(IssueCreator).on_conflict_do_nothing(), [
            {"issue_id": n, "creator_id": autor_id, "role": CreatorRole(p)} for n, p in creditos])


def _anotados(autor: Creator) -> dict[tuple[UUID, str], bool]:
    """Créditos que aportó un repetido → si el elegido ya los tenía por su cuenta."""
    return {(UUID(c["numero"]), c["papel"]): c["ya_era_suyo"] for c in autor.creditos_unidos or ()}


async def unir(db: AsyncSession, repetido_id: UUID, elegido_id: UUID) -> str:
    """Deja `repetido_id` como otro nombre de `elegido_id`. Repetirla no cambia nada."""
    if repetido_id == elegido_id:
        return EL_MISMO
    filas = await _bloquear(db, repetido_id, elegido_id)
    repetido, elegido = filas.get(repetido_id), filas.get(elegido_id)
    if repetido is None or elegido is None:
        return NO_EXISTE
    if repetido.unido_a_id == elegido_id:
        return UNIDO
    # D-4: un solo nivel. Con cadenas no se podría deshacer una sola unión.
    if repetido.unido_a_id or elegido.unido_a_id or await _unidos_a(db, repetido_id):
        return ENCADENADO

    suyos, del_elegido = await _creditos(db, repetido_id), await _creditos(db, elegido_id)
    # Lo que el elegido tiene solo porque lo trajo otro repetido no es suyo: si no se distingue, al
    # separar a los dos se quedaría con un crédito que nunca tuvo.
    prestados = {clave for otro in await _unidos_a(db, elegido_id)
                 for clave, ya in _anotados(otro).items() if not ya}
    repetido.creditos_unidos = [
        {"numero": str(n), "papel": p, "ya_era_suyo": (n, p) in del_elegido - prestados}
        for n, p in sorted(suyos, key=str)]
    repetido.unido_a_id = elegido_id
    await _poner(db, elegido_id, suyos)
    await db.execute(delete(IssueCreator).where(IssueCreator.creator_id == repetido_id)
                     .execution_options(synchronize_session=False))
    await db.flush()
    return UNIDO


async def separar(db: AsyncSession, repetido_id: UUID) -> UUID | None:
    """Deshace una unión y devuelve el elegido, o None si no estaba unido."""
    elegido_id = (await db.execute(
        select(Creator.unido_a_id).where(Creator.id == repetido_id))).scalar_one_or_none()
    if elegido_id is None:
        return None
    repetido = (await _bloquear(db, repetido_id, elegido_id)).get(repetido_id)
    if repetido is None or repetido.unido_a_id != elegido_id:
        return None  # otra petición la deshizo mientras esta esperaba
    anotados = _anotados(repetido)
    repetido.unido_a_id, repetido.creditos_unidos = None, None
    await db.flush()
    vivos = set((await db.execute(
        select(Issue.id).where(Issue.id.in_({n for n, _ in anotados})))).scalars().all())
    anotados = {c: ya for c, ya in anotados.items() if c[0] in vivos}
    await _poner(db, repetido_id, set(anotados))
    aun = {c for otro in await _unidos_a(db, elegido_id) for c in _anotados(otro)}
    for numero, papel in (c for c, ya in anotados.items() if not ya and c not in aun):
        await db.execute(
            delete(IssueCreator).where(
                IssueCreator.creator_id == elegido_id, IssueCreator.issue_id == numero,
                IssueCreator.role == CreatorRole(papel))
            .execution_options(synchronize_session=False))
    return elegido_id


async def elegido_de(db: AsyncSession, autor: Creator) -> Creator:
    """El propio autor, o aquel del que es otro nombre. Solo consulta si está unido."""
    if autor.unido_a_id is None:
        return autor
    return (await db.execute(
        select(Creator).where(Creator.id == autor.unido_a_id))).scalar_one()


def id_elegido(autor_id: UUID):
    """Expresión SQL: el id del elegido si `autor_id` está unido a otro; si no, el mismo."""
    unido = select(Creator.unido_a_id).where(Creator.id == autor_id).scalar_subquery()
    return func.coalesce(unido, autor_id)


def con_ese_nombre(texto: str):
    """Condición SQL: autores sin unir que se llaman así, también por sus otros nombres."""
    otro = aliased(Creator)
    patron = f"%{texto}%"
    return Creator.unido_a_id.is_(None) & (
        Creator.name.ilike(patron)
        | select(otro.id).where(otro.unido_a_id == Creator.id, otro.name.ilike(patron)).exists())


def _palabras(nombre: str | None) -> tuple[str, ...]:
    return tuple(sorted(re.findall(r"\w+", nombre or "")))


async def parecidos(db: AsyncSession, autor: Creator) -> list[Creator]:
    """Autores con las mismas palabras en otro orden o con otra puntuación (D-5)."""
    palabras = _palabras(autor.name_norm)
    if not palabras:
        return []
    filas = await db.execute(select(Creator.id, Creator.name_norm).where(
        Creator.unido_a_id.is_(None), Creator.id != autor.id))
    ids = [i for i, norm in filas.all() if _palabras(norm) == palabras][:_MAX_PARECIDOS]
    if not ids:
        return []
    return list((await db.execute(
        select(Creator).where(Creator.id.in_(ids)).order_by(Creator.name))).scalars().all())


async def ficha(db: AsyncSession, autor_id: UUID) -> FichaAutor | None:
    autor = await db.get(Creator, autor_id)
    if autor is None:
        return None
    suyas = (select(Issue.series_id).join(IssueCreator, IssueCreator.issue_id == Issue.id)
             .where(IssueCreator.creator_id == autor_id))
    filas = (await db.execute(
        select(Series.id, Series.title, func.count().over()).where(Series.id.in_(suyas))
        .order_by(Series.title, Series.id).limit(MAX_SERIES))).all()
    return FichaAutor(autor, [(i, t) for i, t, _ in filas], filas[0][2] if filas else 0,
                      await _unidos_a(db, autor_id))
