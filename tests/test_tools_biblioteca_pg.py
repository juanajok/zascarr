"""BL-IA10 con Postgres real: paginación estable, cifras del Inicio y sesión de solo lectura."""
from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import delete, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from tests._pg import url_asyncpg
from tests._tools import Cuota, contexto
from zascarr.models import ComicTradition, File, Issue, Publisher, Series
from zascarr.services.inicio import desglose_registrados
from zascarr.services.resumen import resumen_biblioteca
from zascarr.tools import ejecutor
from zascarr.tools.contrato import ToolSpec

pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="necesita Postgres (TEST_DATABASE_URL)")
MARCA = "Zqxia10"


@pytest.fixture
async def fabrica():
    motor = create_async_engine(url_asyncpg(os.environ["TEST_DATABASE_URL"]))
    sesiones = async_sessionmaker(motor, expire_on_commit=False)
    momento = datetime(2026, 12, 1, tzinfo=UTC)
    editorial = Publisher(id=uuid4(), name=f"{MARCA} Editorial")
    series = [Series(id=uuid4(), title=f"{MARCA} igual", tradition=ComicTradition.TEBEO,
                     publisher_id=editorial.id) for _ in range(5)]
    numero = Issue(id=uuid4(), series_id=series[0].id, issue_number="1")

    def archivo(n, **campos):
        return File(id=uuid4(), file_path=f"/biblioteca/{MARCA}/{n}.cbz",
                    file_name=f"{MARCA} {n}.cbz", file_format="cbz", imported_at=momento, **campos)

    archivos = [archivo(n, metadata_={"match_status": "unsorted"}) for n in range(5)]
    archivos.append(archivo(9, issue_id=numero.id, metadata_={}))
    async with sesiones() as db:
        db.add(editorial)
        await db.flush()
        db.add_all(series)
        await db.flush()
        db.add(numero)
        await db.flush()
        db.add_all(archivos)
        await db.commit()
    try:
        yield sesiones
    finally:
        async with sesiones() as db:
            await db.execute(delete(File).where(File.id.in_([a.id for a in archivos])))
            await db.execute(delete(Issue).where(Issue.id == numero.id))
            await db.execute(delete(Series).where(Series.id.in_([s.id for s in series])))
            await db.execute(delete(Publisher).where(Publisher.id == editorial.id))
            await db.commit()
        await motor.dispose()


async def llamar(fabrica, nombre, argumentos=None):
    r = await ejecutor.ejecutar(nombre, argumentos or {}, contexto(),
                                sesiones=fabrica, cuota=Cuota())
    assert r.status == "ok", r
    return r


async def recorrer(fabrica, nombre, clave, argumentos):
    vistos, cursor = [], None
    for _ in range(50):
        r = await llamar(fabrica, nombre, {**argumentos, "cursor": cursor})
        vistos += [fila["id"] for fila in r.data[clave]]
        cursor = r.data["siguiente"]
        if cursor is None:
            return vistos
    raise AssertionError("la paginación no termina")


async def test_buscar_series_pagina_estable_con_titulos_iguales(fabrica):
    vistos = await recorrer(fabrica, "buscar_series", "series", {"q": MARCA, "limit": 2})
    assert len(vistos) == len(set(vistos)) == 5


async def test_listar_pendientes_no_repite_ni_salta_con_la_misma_fecha(fabrica):
    todo = await recorrer(fabrica, "listar_pendientes", "pendientes", {"limit": 20})
    a_dos = await recorrer(fabrica, "listar_pendientes", "pendientes", {"limit": 2})
    assert a_dos == todo and len(set(todo)) == len(todo) >= 5


async def test_estadisticas_cuadran_con_el_inicio(fabrica):
    r = await llamar(fabrica, "estadisticas_biblioteca")
    async with fabrica() as db:
        resumen = await resumen_biblioteca(db)
        desglose = await desglose_registrados(db)
    assert r.data["series"] == resumen.total_series
    assert r.data["archivos_registrados"] == resumen.archivos_registrados
    assert r.data["por_revisar"] == desglose.por_revisar
    assert r.data["ignorados"] == desglose.descartados


async def test_detalle_y_taxonomia_contra_la_base_real(fabrica):
    r = await llamar(fabrica, "buscar_series", {"q": MARCA})
    con_numero = [await llamar(fabrica, "detalle_serie", {"series_id": s["id"]})
                  for s in r.data["series"]]
    assert sorted(d.data["numeros_registrados"] for d in con_numero) == [0, 0, 0, 0, 1]
    assert con_numero[0].data["editorial"] == f"{MARCA} Editorial"
    taxonomia = await llamar(fabrica, "taxonomia")
    assert taxonomia.data["editoriales"]


async def test_la_sesion_de_una_herramienta_rechaza_escribir(fabrica, monkeypatch):
    errores = []

    async def _escribe(db, _entrada, _salida):
        try:
            await db.execute(text("UPDATE series SET favorite = true"))
        except Exception as exc:
            errores.append(str(exc))
            raise

    original = ejecutor.REGISTRO["estadisticas_biblioteca"]
    malo = ToolSpec(**{**dict(original), "handler": _escribe})
    monkeypatch.setattr(ejecutor, "REGISTRO", {**ejecutor.REGISTRO, malo.name: malo})

    r = await ejecutor.ejecutar(malo.name, {}, contexto(), sesiones=fabrica, cuota=Cuota())

    assert r.status != "ok"
    assert errores and "read-only" in errores[0]
