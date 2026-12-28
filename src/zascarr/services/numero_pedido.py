"""¿Este archivo es el número que pidió un deseo? (BL-INT9, parte A)

El importador pregunta aquí antes de crear un número en una serie que ya tiene otros. Ante la duda,
nada cambia: el archivo va a «Por revisar».
Especificación: `docs/design/especificacion-BL-INT9.md` §4.
"""
from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Collection
from dataclasses import dataclass, replace
from pathlib import Path
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.core.identidad_descarga import acredita_el_numero
from zascarr.core.importer_triage import TriageResult
from zascarr.core.matcher import MatchResult, MatchStatus
from zascarr.models import Series, Wishlist, WishlistStatus
from zascarr.services.cerrojo_de_numero import PAUSA_S, tomar_cerrojo_de_numero
from zascarr.services.compartidos import carpeta_transmission_local
from zascarr.services.numeros_fuente import numero_entero
from zascarr.services.orchestrator import DownloadBackend, Orchestrator
from zascarr.services.series import lista_fiable, numeros_poseidos
from zascarr.utils.naming import ParsedComicName

#: Cuánto intenta el importador bloquear la serie, el deseo y el número antes de dejarlo.
ESPERA_MAXIMA_S = 5.0


@dataclass(frozen=True)
class Pedido:
    """Un número que falta, pedido por un deseo que se está descargando."""
    series_id: UUID
    numero: int
    cliente: DownloadBackend

    @property
    def deseos(self) -> Select:
        return _deseos([self.series_id], self.numero, self.cliente)


def _deseos(series: Collection[UUID], numero: int, cliente: DownloadBackend) -> Select:
    return select(Wishlist.id).where(
        Wishlist.series_id.in_(series), Wishlist.numero == numero,
        Wishlist.status == WishlistStatus.DOWNLOADING,
        Wishlist.download_backend == cliente.value)


def numero_leido(tr: TriageResult, parsed: ParsedComicName | None) -> int | None:
    """El número con el que ha buscado el lector, si es un entero."""
    return numero_entero(
        tr.comic_info.number if tr.strong_candidate else parsed and parsed.issue_number)


def cliente_de_la_carpeta(ruta: Path, ajustes) -> DownloadBackend | None:
    """R19: el único cliente en cuya carpeta está el archivo, o `None`.

    Compara las carpetas reales (dispositivo e inodo), no sus nombres: dos montajes del mismo
    directorio son el mismo, y entonces no se sabe de quién es. Tampoco si una no se puede leer."""
    def identidad(carpeta: str | Path) -> tuple[int, int] | None:
        try:
            datos = os.stat(carpeta)
        except FileNotFoundError:       # el cliente no se usa: su carpeta no contiene nada
            return None
        return datos.st_dev, datos.st_ino

    clientes = []
    try:
        contienen = {identidad(carpeta) for carpeta in ruta.parents}
        for cliente, raiz in (
                (DownloadBackend.TRANSMISSION, carpeta_transmission_local(ajustes)),
                (DownloadBackend.AMULE, ajustes.amule_incoming_dir)):
            if raiz and identidad(raiz) in contienen - {None}:
                clientes.append(cliente)
    except OSError:
        return None
    return clientes[0] if len(clientes) == 1 else None


async def lo_pide_otra_edicion(
    db: AsyncSession, ruta: Path, result: MatchResult, numero: int | None, ajustes,
) -> bool:
    """R21: solo el número decidió entre ediciones empatadas, y otra de ellas lo tiene pedido."""
    otras = [h.series_id for h in result.empatadas_por_numero if h.series_id != result.series_id]
    if not otras or numero is None:
        return False
    cliente = await asyncio.to_thread(cliente_de_la_carpeta, ruta, ajustes)
    return cliente is not None and (
        await db.execute(_deseos(otras, numero, cliente))).first() is not None


async def acreditar(
    db: AsyncSession, ruta: Path, result: MatchResult, tr: TriageResult, numero: int | None,
    ajustes,
) -> Pedido | None:
    """R1 a R6 y R19: el pedido al que responde el archivo, si nada lo contradice."""
    if (result.status != MatchStatus.DIRECT or result.series_id is None
            or result.issue_id is not None or numero is None):
        return None
    cliente = await asyncio.to_thread(cliente_de_la_carpeta, ruta, ajustes)
    if cliente is None:
        return None
    pedido = Pedido(result.series_id, numero, cliente)
    if (await db.execute(pedido.deseos)).first() is None:
        return None
    serie = await db.get(Series, pedido.series_id)
    if serie is None:
        return None
    objetivo = replace(await Orchestrator(db).objetivo_de_serie(serie.id), numero=numero)
    if not acredita_el_numero(ruta, objetivo, serie.start_year, tr.comic_info):
        return None
    lista = lista_fiable(serie, await numeros_poseidos(db, serie.id))
    return pedido if lista is None or numero in lista else None


async def _bloquear(db: AsyncSession, filas: Select, *, hasta: float, **modo) -> bool:
    """Bloquea las filas sin esperar dentro de Postgres; `False` si ya no están o no se puede."""
    while True:
        if (await db.execute(filas.with_for_update(skip_locked=True, **modo))).first() is not None:
            return True
        # O ya no existe, y no hay nada que esperar, o la tiene otra sesión.
        if (await db.execute(filas)).first() is None or time.monotonic() >= hasta:
            return False
        await asyncio.sleep(PAUSA_S)


async def bloquear(db: AsyncSession, pedido: Pedido) -> bool:
    """R20 y R9: el deseo sigue descargándose, y nadie puede cancelarlo ni crear el número hasta que
    acabe la transacción. Siempre en este orden: serie → deseo → número."""
    hasta = time.monotonic() + ESPERA_MAXIMA_S
    return (
        await _bloquear(db, select(Series.id).where(Series.id == pedido.series_id),
                        hasta=hasta, read=True, key_share=True)
        and await _bloquear(db, pedido.deseos, hasta=hasta, read=True)
        and await tomar_cerrojo_de_numero(
            db, pedido.series_id, str(pedido.numero), hasta=hasta))
