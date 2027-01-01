# ruff: noqa: E501
"""BL-IA03, pieza E: el libro `ia_gasto` sobre PostgreSQL real (especificación §7.1; I33, R6).

Atomicidad entre reservas concurrentes, reserva que consta aunque quien llama haga *rollback* y
la columna `detenida` (decisión E1 del PO). Usa meses de 2091 para no chocar con nada.
"""
from __future__ import annotations

import asyncio
import os
from datetime import date
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from tests._pg import url_asyncpg
from zascarr.services import ia_coste

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL")

MES = date(2091, 3, 1)
SIGUIENTE = date(2091, 4, 1)


def _estimacion(eur: str, modo: str = "por_uso") -> ia_coste.Estimacion:
    return ia_coste.Estimacion(eur=Decimal(eur), peticiones=1, modo=modo,
                               tarifa_entrada=Decimal("1"), tarifa_salida=Decimal("1"))


@pytest_asyncio.fixture
async def fabrica():
    motor = create_async_engine(url_asyncpg(URL), pool_size=25, max_overflow=0)
    f = async_sessionmaker(motor, expire_on_commit=False)

    async def limpiar():
        async with f() as s:
            await s.execute(text("DELETE FROM ia_gasto WHERE mes >= '2091-01-01'"))
            await s.commit()
    await limpiar()
    try:
        yield f
    finally:
        await limpiar()
        await motor.dispose()


@pytest.mark.asyncio
async def test_reserva_atomica_no_supera_el_tope_con_reservas_concurrentes(fabrica):
    libro = ia_coste.LibroGastoPostgres(fabrica)
    resultados = await asyncio.gather(*[
        libro.reservar(_estimacion("1"), mes=MES, tope_eur=Decimal("5"), tope_peticiones=None)
        for _ in range(20)])
    assert sum(r is not None for r in resultados) == 5
    estado = await libro.estado(MES)
    assert estado == ia_coste.EstadoMes(Decimal("5"), 5, False, True)


@pytest.mark.asyncio
async def test_reserva_atomica_en_cuota_fija_no_supera_las_peticiones(fabrica):
    libro = ia_coste.LibroGastoPostgres(fabrica)
    resultados = await asyncio.gather(*[
        libro.reservar(_estimacion("0", "cuota_fija"), mes=MES, tope_eur=Decimal("5"), tope_peticiones=3)
        for _ in range(12)])
    assert sum(r is not None for r in resultados) == 3
    assert (await libro.estado(MES)).peticiones == 3


@pytest.mark.asyncio
async def test_la_reserva_consta_aunque_la_sesion_de_quien_llama_haga_rollback(fabrica):
    libro = ia_coste.LibroGastoPostgres(fabrica)
    async with fabrica() as de_quien_llama:
        await de_quien_llama.execute(text("SELECT 1"))
        reserva = await libro.reservar(_estimacion("0.5"), mes=MES, tope_eur=Decimal("5"), tope_peticiones=None)
        assert reserva is not None
        await de_quien_llama.rollback()
    async with fabrica() as otra:
        fila = (await otra.execute(text("SELECT reservado_eur, peticiones FROM ia_gasto WHERE mes = :m"),
                                   {"m": MES})).one()
    assert fila == (Decimal("0.5000"), 1)


@pytest.mark.asyncio
async def test_ajuste_a_la_baja_devuelve_la_diferencia(fabrica):
    libro = ia_coste.LibroGastoPostgres(fabrica)
    reserva = await libro.reservar(_estimacion("0.0100"), mes=MES, tope_eur=Decimal("5"), tope_peticiones=None)
    await libro.ajustar(reserva, Decimal("0.0025"))
    assert await libro.estado(MES) == ia_coste.EstadoMes(Decimal("0.0025"), 1, False, True)


@pytest.mark.asyncio
async def test_liberar_devuelve_la_reserva(fabrica):
    libro = ia_coste.LibroGastoPostgres(fabrica)
    reserva = await libro.reservar(_estimacion("0.5"), mes=MES, tope_eur=Decimal("5"), tope_peticiones=None)
    await libro.liberar(reserva)
    assert await libro.estado(MES) == ia_coste.EstadoMes(Decimal("0"), 0, False, True)


@pytest.mark.asyncio
async def test_usage_mayor_que_la_reserva_se_apunta_y_detiene_la_funcion(fabrica):
    """I33 en el libro (E1): se apunta el real aunque pase del tope y la parada no la levanta
    subir el presupuesto; el mes siguiente empieza de cero."""
    libro = ia_coste.LibroGastoPostgres(fabrica)
    reserva = await libro.reservar(_estimacion("4.9"), mes=MES, tope_eur=Decimal("5"), tope_peticiones=None)
    await libro.ajustar(reserva, Decimal("7.25"))
    estado = await libro.estado(MES)
    assert estado == ia_coste.EstadoMes(Decimal("7.25"), 1, True, True)
    # Subir el presupuesto no reanuda.
    assert await libro.reservar(_estimacion("0.01"), mes=MES, tope_eur=Decimal("1000"), tope_peticiones=None) is None
    # Un real mayor que la reserva que aún cabe en el tope también para.
    r2 = await libro.reservar(_estimacion("0.01"), mes=SIGUIENTE, tope_eur=Decimal("5"), tope_peticiones=None)
    assert r2 is not None
    await libro.ajustar(r2, Decimal("0.02"))
    assert (await libro.estado(SIGUIENTE)).detenida
    assert await libro.reservar(_estimacion("0.01"), mes=SIGUIENTE, tope_eur=Decimal("5"), tope_peticiones=None) is None
    # Otro mes, de cero.
    assert await libro.reservar(_estimacion("0.01"), mes=date(2091, 5, 1), tope_eur=Decimal("5"),
                                tope_peticiones=None) is not None


@pytest.mark.asyncio
async def test_estado_sin_fila_es_cero(fabrica):
    assert await ia_coste.LibroGastoPostgres(fabrica).estado(MES) == ia_coste.EstadoMes(Decimal("0"), 0, False, False)
    async with fabrica() as s:
        assert await ia_coste.leer_estado(s, MES) == ia_coste.EstadoMes(Decimal("0"), 0, False, False)


# --- L1 (SecOps sobre 9aae3108): un apunte que no cabe o un ajuste que falla ----------------------


def _ajustes(**kw):
    from types import SimpleNamespace
    base = dict(ia_modo_coste="por_uso", ia_tarifa_entrada_eur_mtok="1000",
                ia_tarifa_salida_eur_mtok="1000", ia_presupuesto_mensual_eur="10",
                ia_peticiones_mes=0)
    return SimpleNamespace(**(base | kw))


def _reloj():
    from datetime import datetime
    return datetime(2091, 3, 15, 12, 0).astimezone()


def _responde(entrada, salida):
    from zascarr.services.ia_proveedor import RespuestaModelo

    async def llamar(cuerpo, *, settings):
        return RespuestaModelo("{}", entrada, salida)
    return llamar


def _fabrica_que_falla(fabrica, saltar: int, fallar: int):
    """Deja pasar `saltar` sesiones y rompe el `execute` de las `fallar` siguientes."""
    cuenta = [0]

    def nueva():
        s = fabrica()
        cuenta[0] += 1
        if saltar < cuenta[0] <= saltar + fallar:
            async def roto(*a, **k):
                raise OSError("bd caida")
            s.execute = roto
        return s
    return nueva


@pytest.mark.asyncio
async def test_usage_desmesurado_se_acota_al_tope_y_detiene_sin_desbordar(fabrica):
    libro = ia_coste.LibroGastoPostgres(fabrica)
    await ia_coste.llamar_con_reserva(b"x" * 100, settings=_ajustes(), libro=libro, reloj=_reloj,
                                      llamar=_responde(10**12, 10**12))
    estado = await libro.estado(MES)
    assert estado.detenida is True
    assert estado.reservado_eur == ia_coste.TOPE_APUNTE_EUR
    # Ni subiendo el presupuesto se vuelve a llamar este mes.
    with pytest.raises(ia_coste.PresupuestoAgotadoError) as e:
        await ia_coste.llamar_con_reserva(b"x", settings=_ajustes(ia_presupuesto_mensual_eur="1000000000"),
                                          libro=libro, reloj=_reloj, llamar=_responde(1, 1))
    assert e.value.motivo == "detenida"


@pytest.mark.asyncio
async def test_ajuste_que_falla_con_real_mayor_deja_detenida_y_lanza_error_propio(fabrica):
    # Sesión 1: reservar. Sesión 2: el UPDATE del ajuste falla. Sesión 3: la parada mínima funciona.
    libro = ia_coste.LibroGastoPostgres(_fabrica_que_falla(fabrica, saltar=1, fallar=1))
    with pytest.raises(ia_coste.GastoNoApuntadoError) as e:
        await ia_coste.llamar_con_reserva(b"x" * 10, settings=_ajustes(), libro=libro, reloj=_reloj,
                                          llamar=_responde(10_000, 10_000))
    assert "bd caida" not in str(e.value)
    estado = await ia_coste.LibroGastoPostgres(fabrica).estado(MES)
    assert estado.detenida is True
    assert estado.peticiones == 1  # la reserva sigue entera


@pytest.mark.asyncio
async def test_ajuste_y_parada_que_fallan_salen_como_error_propio(fabrica):
    libro = ia_coste.LibroGastoPostgres(_fabrica_que_falla(fabrica, saltar=1, fallar=2))
    with pytest.raises(ia_coste.GastoNoApuntadoError):
        await ia_coste.llamar_con_reserva(b"x" * 10, settings=_ajustes(), libro=libro, reloj=_reloj,
                                          llamar=_responde(10_000, 10_000))


@pytest.mark.asyncio
async def test_ajuste_a_la_baja_que_falla_lanza_error_propio_sin_parar(fabrica):
    libro = ia_coste.LibroGastoPostgres(_fabrica_que_falla(fabrica, saltar=1, fallar=1))
    with pytest.raises(ia_coste.GastoNoApuntadoError):
        await ia_coste.llamar_con_reserva(b"x" * 10, settings=_ajustes(), libro=libro, reloj=_reloj,
                                          llamar=_responde(1, 1))
    estado = await ia_coste.LibroGastoPostgres(fabrica).estado(MES)
    assert estado.detenida is False


@pytest.mark.asyncio
async def test_estimacion_que_no_cabe_en_la_columna_no_reserva_ni_toca_la_bd(fabrica):
    libro = ia_coste.LibroGastoPostgres(fabrica)
    enorme = _estimacion(str(ia_coste.TOPE_APUNTE_EUR + 1))
    assert await libro.reservar(enorme, mes=MES, tope_eur=Decimal("1e12"), tope_peticiones=None) is None
    assert (await libro.estado(MES)).existe is False
