"""BL-META1: «Quiero completar», las pocas series y sagas que la persona se propone completar.

Solo guarda lo apuntado y calcula cuánto falta con las cuentas de las fichas: no busca, no
descarga, no avisa y no cambia «Qué buscar». Sin IA.
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.models import CompletionGoal, Series
from zascarr.services import objetivos
from zascarr.services.arcos import DetalleArco, detalle_arco
from zascarr.services.coleccion import decision_no_completar
from zascarr.services.objetivos import SAGA, SERIE
from zascarr.services.series import huecos_de_serie

NO_PROCEDE = "no_procede"
NO_CALCULABLE = "Ahora no se puede calcular lo que falta"
NO_COMPLETAR = "La marcaste como «No la voy a completar»"


@dataclass(frozen=True)
class Meta:
    """Una tarjeta de «Quiero completar». Sin `total`, `motivo` dice por qué no hay cuenta."""
    tipo: str
    id: str
    titulo: str
    tienes: int = 0
    total: int = 0
    motivo: str = NO_CALCULABLE

    @property
    def ficha(self) -> str:
        return f"/ui/{'series' if self.tipo == SERIE else 'arcos'}/{self.id}"

    @property
    def faltan(self) -> int:
        return self.total - self.tienes

    @property
    def completa(self) -> bool:
        return self.total > 0 and self.faltan == 0

    @property
    def progreso(self) -> str:
        if not self.total:
            return self.motivo
        cuenta = f"{self.tienes} de {self.total}"
        if not self.faltan:
            return cuenta
        return f"{cuenta} · te {'falta' if self.faltan == 1 else 'faltan'} {self.faltan}"


async def _de_serie(db: AsyncSession, serie: Series) -> Meta:
    base = {"tipo": SERIE, "id": str(serie.id), "titulo": serie.title}
    if decision_no_completar(serie):
        return Meta(**base, motivo=NO_COMPLETAR)
    huecos = await huecos_de_serie(db, serie)
    if not huecos.computable:
        return Meta(**base)
    return Meta(**base, tienes=huecos.tienes, total=huecos.total)


def _de_saga(arco: DetalleArco) -> Meta:
    return Meta(SAGA, arco.id, arco.title, total=len(arco.filas),
                tienes=sum(1 for f in arco.filas if f.disponible))


async def _meta(db: AsyncSession, tipo: str, objeto_id: UUID) -> Meta | None:
    if tipo == SERIE:
        serie = await db.get(Series, objeto_id)
        return await _de_serie(db, serie) if serie is not None else None
    arco = await detalle_arco(db, objeto_id)
    return _de_saga(arco) if arco is not None else None


async def esta_apuntada(db: AsyncSession, tipo: str, objeto_id: UUID) -> bool:
    return await objetivos.esta_apuntada(db, tipo, objeto_id, CompletionGoal)


async def apuntar(db: AsyncSession, tipo: str, objeto_id: UUID) -> str:
    """Apunta si hay algo que completar y se puede contar. El commit es de quien llama."""
    if not await esta_apuntada(db, tipo, objeto_id):
        meta = await _meta(db, tipo, objeto_id)
        if meta is None:
            return objetivos.NO_EXISTE
        if not meta.faltan:
            return NO_PROCEDE
    return await objetivos.apuntar(db, tipo, objeto_id, CompletionGoal)


async def quitar(db: AsyncSession, tipo: str, objeto_id: UUID) -> None:
    await objetivos.quitar(db, tipo, objeto_id, CompletionGoal)


async def cargar(db: AsyncSession) -> list[Meta]:
    """Lo apuntado, de lo más antiguo a lo más reciente. Solo lectura, cinco como mucho."""
    filas = (await db.execute(
        select(CompletionGoal.series_id, CompletionGoal.story_arc_id)
        .order_by(CompletionGoal.created_at, CompletionGoal.id)
    )).all()
    metas = [await _meta(db, SERIE if f.series_id else SAGA, f.series_id or f.story_arc_id)
             for f in filas]
    return [m for m in metas if m is not None]
