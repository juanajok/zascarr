# ruff: noqa: E501
"""Recuperar los números que un tomo único perdió al organizar (BL-ASIG1 §3).

Hasta BL-ASIG1, organizar un archivo en una serie marcada como tomo único guardaba la publicación SIN el número elegido. La operación
recordaba el número, así que nunca volvía a cuadrar con la base de datos: el original no se retiraba y el archivo quedaba repetido en
el disco. Este módulo detecta esas operaciones con una consulta, enseña qué haría y, SOLO si la persona lo confirma, escribe el número.

Qué NO hace: no se ejecuta solo (ni al arrancar ni al desplegar), no borra ficheros por su cuenta y no relaja ninguna comprobación.
Los originales los retira después `AsignacionService.reconciliar`, el camino de siempre: relee las dos copias y compara su sha256.

Contrato: `docs/design/especificacion-BL-ASIG1.md`.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal
from uuid import UUID

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.core.formato_contenedor import natural_key
from zascarr.models import (
    AsignacionEstado,
    AsignacionOperacion,
    File,
    Issue,
    IssueFormat,
    Series,
    SeriesKind,
)
from zascarr.services import tareas
from zascarr.services.asignacion import AsignacionService, EstadoResultado, servicio_por_defecto
from zascarr.services.borrado_serie import SerieNoEncontradaError
from zascarr.services.tokens_revision import crear_token, verificar_token

logger = structlog.get_logger()

PROPOSITO = "recuperar_numeros"
_BLOQUEO = "issue_number"


class TokenNoValidoError(Exception):
    """El token falta, está manipulado, es de otra serie o ha caducado: no se escribe nada."""


@dataclass(frozen=True)
class ArchivoAfectado:
    operacion_id: UUID
    issue_id: UUID
    numero: str
    formato: IssueFormat
    original: str
    nombre: str
    bytes: int


@dataclass(frozen=True)
class PreviaRecuperacion:
    titulo: str
    pasa_a_serie_normal: bool
    elegibles: list[ArchivoAfectado]
    fuera: list[ArchivoAfectado]          # ya hay otra publicación con ese número en la serie
    sin_numero: int                       # publicaciones sin número que se quedan como están
    originales: int                       # de los elegibles, cuántos originales siguen en el disco…
    bytes: int                            # …y cuánto ocupan
    por_retirar: int                      # operaciones con su número bien puesto y el original por retirar
    token: str | None


@dataclass(frozen=True)
class ResultadoRecuperacion:
    resultado: Literal["recuperado", "cambio", "nada"]
    recuperados: int = 0
    operaciones: list[UUID] = field(default_factory=list)


def _afectadas(columnas, serie_id: UUID):
    """Operaciones confirmadas cuyo archivo sigue donde lo dejaron, en una publicación SIN número de la misma serie."""
    op = AsignacionOperacion
    return (select(*columnas).select_from(op)
            .join(File, (File.id == op.file_id) & (File.file_path == op.destino))
            .join(Issue, (Issue.id == File.issue_id) & (Issue.series_id == op.series_id))
            .where(op.series_id == serie_id, op.estado == AsignacionEstado.CONFIRMADA, Issue.issue_number.is_(None)))


async def contar_afectados(db: AsyncSession, serie_id: UUID) -> int:
    return (await db.execute(_afectadas([func.count()], serie_id))).scalar_one()


def _en_disco(rutas: Sequence[str]) -> set[str]:
    presentes = set()
    for ruta in rutas:
        try:
            if Path(ruta).is_file():
                presentes.add(ruta)
        except OSError:                   # un disco que no responde: no se promete que se vaya a borrar
            continue
    return presentes


class RecuperacionDeNumeros:
    def __init__(self, db: AsyncSession, *, secret: str):
        self._db = db
        self._secret = secret

    async def previsualizar(self, serie_id: UUID) -> PreviaRecuperacion:
        """Lo que se haría. Solo lee: sin candados, sin `commit` y sin abrir ficheros (solo mira si los originales están)."""
        previa, huella = await self._leer(serie_id)
        if not previa.elegibles:
            return previa
        token = crear_token(PROPOSITO, str(serie_id), {"huella": huella}, self._secret)
        return PreviaRecuperacion(**{**previa.__dict__, "token": token})

    async def confirmar(self, serie_id: UUID, token: str) -> ResultadoRecuperacion:
        """Escribe los números en UNA transacción, con las filas bloqueadas y todo comprobado de nuevo.

        Si lo que hay ya no es lo que se enseñó, no escribe nada. No borra ningún fichero."""
        datos = verificar_token(token, PROPOSITO, str(serie_id), self._secret)
        if datos is None:
            raise TokenNoValidoError
        try:
            resultado = await self._en_transaccion(serie_id, datos.get("huella"))
            await self._db.commit()       # sin cambios, solo suelta los candados
        except BaseException:
            await self._db.rollback()
            raise
        logger.info("recuperar_numeros.confirmado", serie_id=str(serie_id), resultado=resultado.resultado,
                    recuperados=resultado.recuperados)
        return resultado

    async def _en_transaccion(self, serie_id: UUID, huella: object) -> ResultadoRecuperacion:
        db = self._db
        op = AsignacionOperacion
        # Con la serie bloqueada nadie le añade una publicación; con el resto, nadie cambia lo que se comprueba aquí.
        serie = (await db.execute(select(Series).where(Series.id == serie_id).with_for_update())).scalar_one_or_none()
        if serie is None:
            raise SerieNoEncontradaError(str(serie_id))
        archivos = [f for (_, f) in (await db.execute(select(op.id, op.file_id).where(
            op.series_id == serie_id, op.estado == AsignacionEstado.CONFIRMADA).order_by(op.id).with_for_update())).all()]
        await db.execute(select(File.id).where(File.id.in_(archivos)).order_by(File.id).with_for_update(read=True))
        issues = {i.id: i for i in (await db.execute(select(Issue).where(
            Issue.series_id == serie_id).order_by(Issue.id).with_for_update())).scalars()}

        previa, actual = await self._leer(serie_id)
        if not previa.elegibles:
            return ResultadoRecuperacion("nada")
        if actual != huella:
            return ResultadoRecuperacion("cambio")
        for a in previa.elegibles:
            issue = issues[a.issue_id]
            fijados = list(issue.locked_fields or [])
            issue.issue_number = a.numero
            # `graphic_novel` lo puso el mismo defecto; si la persona fijó un formato a mano, manda el suyo.
            if issue.format == IssueFormat.GRAPHIC_NOVEL and "format" not in fijados:
                issue.format = a.formato
            if _BLOQUEO not in fijados:   # el número lo eligió la persona: ninguna fuente lo cambia
                issue.locked_fields = [*fijados, _BLOQUEO]
        if serie.kind == SeriesKind.ONE_SHOT:
            serie.kind = SeriesKind.REGULAR
        await db.flush()
        return ResultadoRecuperacion("recuperado", len(previa.elegibles), [a.operacion_id for a in previa.elegibles])

    async def _leer(self, serie_id: UUID) -> tuple[PreviaRecuperacion, str]:
        db = self._db
        op = AsignacionOperacion
        serie = (await db.execute(select(Series.title, Series.kind).where(Series.id == serie_id))).one_or_none()
        if serie is None:
            raise SerieNoEncontradaError(str(serie_id))
        filas = (await db.execute(_afectadas(
            [op.id, op.issue_number, op.formato, op.origen, op.destino, op.size_bytes, Issue.id.label("issue_id")],
            serie_id))).all()
        afectados = sorted((ArchivoAfectado(f.id, f.issue_id, f.issue_number, f.formato, f.origen, Path(f.destino).name,
                                            f.size_bytes) for f in filas),
                           key=lambda a: (natural_key(a.numero), a.original))
        confirmadas = (await db.execute(select(func.count()).select_from(op).where(
            op.series_id == serie_id, op.estado == AsignacionEstado.CONFIRMADA))).scalar_one()
        ocupados = {n for (n,) in (await db.execute(select(Issue.issue_number).where(
            Issue.series_id == serie_id, Issue.issue_number.is_not(None)))).all()}
        sin_numero = (await db.execute(select(func.count()).select_from(Issue).where(
            Issue.series_id == serie_id, Issue.issue_number.is_(None)))).scalar_one()

        # Dos afectados con el mismo número, o que comparten publicación, no se deciden aquí.
        veces = Counter(a.numero for a in afectados)
        compartidas = Counter(a.issue_id for a in afectados)
        elegibles, fuera = [], []
        for a in afectados:
            claro = a.numero not in ocupados and veces[a.numero] == 1 and compartidas[a.issue_id] == 1
            (elegibles if claro else fuera).append(a)
        presentes = await asyncio.to_thread(_en_disco, [a.original for a in elegibles])
        previa = PreviaRecuperacion(
            titulo=serie.title, pasa_a_serie_normal=serie.kind == SeriesKind.ONE_SHOT, elegibles=elegibles, fuera=fuera,
            sin_numero=sin_numero - len({a.issue_id for a in afectados}), originales=len(presentes),
            bytes=sum(a.bytes for a in elegibles if a.original in presentes),
            por_retirar=confirmadas - len(afectados), token=None)
        # Lo que la persona vio, originales incluidos: si uno aparece después, no se borra sin haberlo dicho.
        visto = [serie.kind.value, previa.sin_numero, sorted(str(a.operacion_id) for a in fuera),
                 [[str(a.operacion_id), str(a.issue_id), a.numero, a.original in presentes] for a in elegibles]]
        return previa, hashlib.sha256(json.dumps(visto, ensure_ascii=False).encode()).hexdigest()


# ── Retirar los originales, después de confirmar ──────────────────────────────────────────────────

_en_marcha: set[asyncio.Task] = set()


async def retirar_originales(serie_id: UUID, operaciones: Iterable[UUID], servicio: AsignacionService) -> int:
    """Termina SOLO estas operaciones por el camino de siempre. Devuelve cuántos originales no se pudieron retirar."""
    pendientes = list(operaciones)
    tarea = tareas.iniciar("numeros", total=len(pendientes), enlace=f"/ui/series/{serie_id}/recuperar-numeros",
                           origen=f"numeros:{serie_id}")
    quedan = 0
    try:
        for hechos, op_id in enumerate(pendientes, 1):
            resultados = await servicio.reconciliar([op_id])
            quedan += any(r.estado is not EstadoResultado.ASIGNADO for r in resultados)
            if tarea is not None:
                tareas.actualizar(tarea.id, hechos=hechos)
    except BaseException as exc:
        if tarea is not None:
            tareas.error(tarea.id, tipo_error=type(exc).__name__)
        raise
    if tarea is not None:
        tareas.terminar(tarea.id, resumen="Originales retirados" if not quedan else f"Por retirar: {quedan}")
    logger.info("recuperar_numeros.originales", serie_id=str(serie_id), pedidos=len(pendientes), quedan=quedan)
    return quedan


async def _retirar_sin_propagar(serie_id: UUID, operaciones: list[UUID]) -> None:
    try:
        await retirar_originales(serie_id, operaciones, servicio_por_defecto())
    except Exception as exc:  # noqa: BLE001 — tarea de fondo: lo que quede lo termina el siguiente arranque
        logger.warning("recuperar_numeros.originales_fallo", serie_id=str(serie_id), error=type(exc).__name__)


def lanzar_retirada(serie_id: UUID, operaciones: list[UUID]) -> None:
    """Releer 25 tebeos en una Pi tarda: la respuesta no espera. Si se corta, lo termina el siguiente arranque."""
    tarea = asyncio.create_task(_retirar_sin_propagar(serie_id, operaciones))
    _en_marcha.add(tarea)                 # sin una referencia, el recolector podría llevársela a medias
    tarea.add_done_callback(_en_marcha.discard)
