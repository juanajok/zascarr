"""BL-PURGA1: las limpiezas de comprobantes respetan su tope, elija Postgres el plan que elija.

El «plan malo» hace que Postgres repita la subconsulta de la purga para cada fila. Con
`IN (SELECT … LIMIT … FOR UPDATE SKIP LOCKED)` cada repetición toma las siguientes y borra todo.
"""
from __future__ import annotations

import json
import os
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from types import ModuleType

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from tests._pg import exigir_nombre_de_prueba, url_asyncpg
from zascarr.services import (
    alta_serie,
    asociacion_fuente,
    discrepancias,
    retirada_serie,
    retirar_asociacion,
    vinculacion,
)

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")

SECRETO = "s" * 32
SOBRAN = 50


@dataclass(frozen=True)
class Purga:
    modulo: ModuleType
    tabla: str
    tipo: str | None
    ejecutar: Callable[[AsyncSession], Awaitable[None]]

    @property
    def lote(self) -> int:
        return self.modulo.LOTE_DE_PURGA


PURGAS = {
    "alta_serie": Purga(alta_serie, "alta_operaciones", None,
                        lambda s: alta_serie.AltaDeSerie(s, secret=SECRETO)._purgar()),
    "vinculacion": Purga(vinculacion, "vinculacion_operaciones", None,
                         lambda s: vinculacion.VinculacionDeArchivos(s, secret=SECRETO)._purgar()),
    "discrepancias": Purga(discrepancias, "vinculacion_operaciones", None,
                           lambda s: discrepancias._purgar(s)),
    "asociacion_fuente": Purga(asociacion_fuente, "vinculacion_operaciones", asociacion_fuente.TIPO_INFORME,
                               lambda s: asociacion_fuente.AsociacionDeFuente(s, secret=SECRETO)._purgar()),
    "retirada_serie": Purga(retirada_serie, "vinculacion_operaciones", retirada_serie.TIPO_INFORME,
                            lambda s: retirada_serie.RetiradaDeSerie(s, secret=SECRETO)._purgar()),
    "retirar_asociacion": Purga(retirar_asociacion, "vinculacion_operaciones", retirar_asociacion.TIPO_INFORME,
                                lambda s: retirar_asociacion.RetirarAsociacionDeFuente(s, secret=SECRETO)._purgar()),
}


@pytest.fixture
async def motor():
    exigir_nombre_de_prueba(URL)
    motor = create_async_engine(url_asyncpg(URL))
    yield motor
    await motor.dispose()


async def _plan_malo(s: AsyncSession) -> None:
    for ajuste in ("enable_hashjoin", "enable_mergejoin", "enable_material", "enable_hashagg", "enable_sort"):
        await s.execute(text(f"SET LOCAL {ajuste} = off"))


async def _sembrar(s: AsyncSession, purga: Purga, n: int, *, horas: int = 30, caducado: bool = True,
                   tipo: str | None = None) -> list[str]:
    """`n` comprobantes, insertados en el orden en que se habrían creado (así están en una tabla real, y es el
    peor caso); devuelve sus identificadores del más antiguo al más reciente."""
    columnas = {"alta_operaciones": ("estado", "'creada'"), "vinculacion_operaciones": ("resultado", "CAST(:r AS jsonb)")}
    columna, valor = columnas[purga.tabla]
    parametros = {"n": n, "h": horas, "d": -1 if caducado else 1}
    if columna == "resultado":
        parametros["r"] = json.dumps({"tipo": tipo or purga.tipo or "cualquiera"})
    filas = await s.execute(text(
        f"INSERT INTO {purga.tabla} (operacion_id, series_id, {columna}, token_hasta, creada) "
        f"SELECT gen_random_uuid(), gen_random_uuid(), {valor}, now() + make_interval(hours => :d), "
        "now() - make_interval(hours => :h, secs => g) FROM generate_series(1, :n) AS g "
        "ORDER BY g DESC RETURNING CAST(operacion_id AS text)"), parametros)
    return list(filas.scalars())


async def _ids(s: AsyncSession, tabla: str) -> set[str]:
    return set((await s.execute(text(f"SELECT CAST(operacion_id AS text) FROM {tabla}"))).scalars())


@pytest.mark.parametrize("nombre", PURGAS)
async def test_la_purga_no_pasa_del_tope_con_el_plan_malo(motor, nombre):
    purga = PURGAS[nombre]
    async with AsyncSession(motor) as s:           # no se confirma nada: al cerrar, se revierte
        await s.execute(text(f"DELETE FROM {purga.tabla}"))
        await _sembrar(s, purga, purga.lote + SOBRAN)
        await _plan_malo(s)
        await purga.ejecutar(s)
        assert len(await _ids(s, purga.tabla)) == SOBRAN


@pytest.mark.parametrize("nombre", PURGAS)
async def test_se_borran_las_mas_antiguas_y_solo_las_que_tocan(motor, nombre):
    purga = PURGAS[nombre]
    async with AsyncSession(motor) as s:
        await s.execute(text(f"DELETE FROM {purga.tabla}"))
        candidatas = await _sembrar(s, purga, purga.lote + SOBRAN)
        intocables = [*await _sembrar(s, purga, 3, horas=48, caducado=False),     # token vigente
                      *await _sembrar(s, purga, 3, horas=1)]                      # de hace menos de 24 h
        if purga.tipo is not None:
            intocables += await _sembrar(s, purga, 3, horas=48, tipo="de_otro_tipo")
        await _plan_malo(s)
        await purga.ejecutar(s)
        assert await _ids(s, purga.tabla) == {*candidatas[purga.lote:], *intocables}


@pytest.mark.parametrize("nombre", PURGAS)
async def test_no_espera_a_las_filas_retenidas(motor, nombre):
    purga = PURGAS[nombre]
    async with AsyncSession(motor) as s:
        sembradas = await _sembrar(s, purga, purga.lote + SOBRAN)
        await s.commit()
    try:
        async with AsyncSession(motor) as otra, AsyncSession(motor) as s:
            await otra.execute(text(
                f"SELECT operacion_id FROM {purga.tabla} WHERE operacion_id = ANY(CAST(:ids AS uuid[])) FOR UPDATE"),
                {"ids": sembradas[:10]})                                          # las 10 más antiguas
            antes = len(await _ids(s, purga.tabla))
            await s.execute(text("SET LOCAL statement_timeout = 3000"))
            await _plan_malo(s)
            await purga.ejecutar(s)
            quedan = await _ids(s, purga.tabla)
            assert antes - len(quedan) == purga.lote
            assert set(sembradas[:10]) <= quedan
    finally:
        async with AsyncSession(motor) as s:
            await s.execute(text(f"DELETE FROM {purga.tabla} WHERE operacion_id = ANY(CAST(:ids AS uuid[]))"),
                            {"ids": sembradas})
            await s.commit()
