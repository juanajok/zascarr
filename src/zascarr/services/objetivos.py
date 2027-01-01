"""BL-OBJ1: «Quiero leer», las pocas series y sagas que la persona se propone leer.

Solo guarda lo que se apunta y calcula por dónde va; no busca, no descarga, no avisa y no marca
nada como leído. Qué toca leer lo deciden las reglas de las fichas de serie y de saga.
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.models import CompletionGoal, ReadingGoal, Series, StoryArc
from zascarr.services.arcos import DetalleArco, detalle_arco
from zascarr.services.lector import (
    ELEGIR,
    RELEER,
    CandidatoDeLectura,
    candidatos_de_series,
    elegir_destino_de_serie,
    terminado_para_seguir,
)

MAXIMO = 5
SERIE, SAGA = "serie", "saga"
APUNTADA, LLENO, NO_EXISTE = "apuntada", "lleno", "no_existe"
_DESTINOS = {SERIE: ("series_id", Series), SAGA: ("story_arc_id", StoryArc)}
#: Las dos listas de la persona tienen la misma forma y las mismas reglas de apuntado.
Lista = type[ReadingGoal] | type[CompletionGoal]


@dataclass(frozen=True)
class Objetivo:
    """Una tarjeta de «Quiero leer». Sin `enlace`, no hay nada que leer ahora."""
    tipo: str
    id: str
    titulo: str
    terminados: int = 0
    total: int = 0
    #: Números de una saga que no están en la biblioteca.
    faltan: int = 0
    accion: str | None = None
    enlace: str | None = None
    terminada: bool = False

    @property
    def ficha(self) -> str:
        return f"/ui/{'series' if self.tipo == SERIE else 'arcos'}/{self.id}"

    @property
    def progreso(self) -> str:
        if not self.total:
            return "Ahora mismo no hay nada que leer"
        palabra = "terminado" if self.total == 1 else "terminados"
        texto = f"{self.terminados} de {self.total} {palabra}"
        return f"{texto} y {self.faltan} que no tienes" if self.faltan else texto


async def esta_apuntada(db: AsyncSession, tipo: str, objeto_id: UUID,
                        lista: Lista = ReadingGoal) -> bool:
    columna = getattr(lista, _DESTINOS[tipo][0])
    return (await db.execute(
        select(lista.id).where(columna == objeto_id))).scalar_one_or_none() is not None


async def apuntar(db: AsyncSession, tipo: str, objeto_id: UUID,
                  lista: Lista = ReadingGoal) -> str:
    """Apunta una serie o saga; repetirlo no cambia nada. El commit es de quien llama."""
    # Dos pestañas a la vez no pueden dejar seis: la segunda espera al commit de la primera.
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:lista, 0))"),
                     {"lista": lista.__tablename__})
    campo, modelo = _DESTINOS[tipo]
    if await db.get(modelo, objeto_id) is None:
        return NO_EXISTE
    if await esta_apuntada(db, tipo, objeto_id, lista):
        return APUNTADA
    if (await db.execute(select(func.count()).select_from(lista))).scalar_one() >= MAXIMO:
        return LLENO
    db.add(lista(**{campo: objeto_id}))
    await db.flush()
    return APUNTADA


async def quitar(db: AsyncSession, tipo: str, objeto_id: UUID,
                 lista: Lista = ReadingGoal) -> None:
    await db.execute(delete(lista).where(getattr(lista, _DESTINOS[tipo][0]) == objeto_id))


def _accion(empezada: bool, que: str) -> str:
    return f"{'Continuar' if empezada else 'Empezar'} · {que}"


def _de_serie(series_id: str, titulo: str, candidatos: list[CandidatoDeLectura]) -> Objetivo:
    destino = elegir_destino_de_serie(candidatos)
    if destino is None:
        return Objetivo(SERIE, series_id, titulo)
    terminados = sum(1 for c in candidatos if terminado_para_seguir(
        c.estado, c.pagina, c.total_paginas, c.origen_total))
    base = {"tipo": SERIE, "id": series_id, "titulo": titulo,
            "terminados": terminados, "total": len(candidatos)}
    if terminados == len(candidatos) or destino.tipo == RELEER:
        return Objetivo(**base, terminada=True)
    que = f"#{destino.numero}" if destino.numero else "sin número"
    if destino.tipo == ELEGIR:
        return Objetivo(**base, accion=f"Elegir cómo leer · {que}",
                        enlace=f"/ui/series/{series_id}/numero/{destino.issue_id}")
    empezada = terminados > 0 or destino.pagina > 0
    return Objetivo(**base, accion=_accion(empezada, que), enlace=f"/ui/leer/{destino.archivo_id}")


def _de_saga(arco: DetalleArco) -> Objetivo:
    legibles = [f for f in arco.filas if f.archivo_id]
    base = {"tipo": SAGA, "id": arco.id, "titulo": arco.title,
            "terminados": sum(1 for f in legibles if f.terminado), "total": len(legibles),
            "faltan": sum(1 for f in arco.filas if not f.disponible)}
    d = arco.destino
    if d is None:
        return Objetivo(**base)
    if d.tipo == "releer":
        return Objetivo(**base, terminada=True)
    return Objetivo(**base, accion=_accion(d.tipo == "continuar", d.nombre),
                    enlace=f"/ui/leer/{d.archivo_id}?saga={arco.id}&en={d.issue_id}")


async def cargar(db: AsyncSession) -> list[Objetivo]:
    """Lo apuntado, de lo más antiguo a lo más reciente. Solo lectura.

    Tres consultas para todas las series; cada saga usa las de su ficha (cinco como mucho).
    """
    filas = (await db.execute(
        select(ReadingGoal.series_id, ReadingGoal.story_arc_id, Series.title)
        .outerjoin(Series, Series.id == ReadingGoal.series_id)
        .order_by(ReadingGoal.created_at, ReadingGoal.id)
    )).all()
    series = [f.series_id for f in filas if f.series_id is not None]
    candidatos = await candidatos_de_series(db, series) if series else {}
    lista = []
    for f in filas:
        if f.series_id is not None:
            lista.append(_de_serie(str(f.series_id), f.title, candidatos.get(f.series_id, [])))
        elif (arco := await detalle_arco(db, f.story_arc_id)) is not None:
            lista.append(_de_saga(arco))
    return lista
