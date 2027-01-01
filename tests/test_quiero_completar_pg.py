# ruff: noqa: F401, F811
"""BL-META1: «Quiero completar», lo que la persona se propone completar, sobre PostgreSQL real."""
from __future__ import annotations

import asyncio
import os
import re
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text

from tests._pg import alembic, bd_efimera
from tests.test_asociar_fuente_b_pg import url_bd
from tests.test_quiero_leer_pg import _saga
from tests.test_vinculacion_previa_pg import cliente, entorno
from zascarr.models import (
    CompletionGoal,
    File,
    FileFormat,
    Issue,
    IssueFormat,
    Series,
    Wishlist,
    WishlistPolicy,
)
from zascarr.services import coleccion, completar, inicio, objetivos

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL")

SERIE, SAGA = objetivos.SERIE, objetivos.SAGA


async def _numero(s, sid, n, *, tengo=True):
    iid = uuid4()
    s.add(Issue(id=iid, series_id=sid, issue_number=str(n), sort_order=float(n),
                format=IssueFormat.SINGLE_ISSUE, metadata_={}))
    await s.flush()
    if tengo:
        s.add(File(id=uuid4(), issue_id=iid, file_path=f"/tmp/{uuid4()}.cbz", file_name="x",
                   file_format=FileFormat.CBZ, metadata_={}, is_missing=False))
        await s.flush()
    return iid


async def _serie(s, titulo, *tengo, total=None):
    """Serie con esos números en la biblioteca; con `total`, sus huecos son calculables."""
    sid = uuid4()
    s.add(Series(id=sid, title=titulo, total_issues=total,
                 metadata_source="comic_vine" if total else None))
    await s.flush()
    return sid, [await _numero(s, sid, n) for n in tengo]


async def _cargar(entorno):
    async with entorno.banco.fabrica() as s:
        return await completar.cargar(s)


async def _apuntar(entorno, tipo, objeto_id):
    async with entorno.banco.fabrica() as s:
        r = await completar.apuntar(s, tipo, objeto_id)
        await s.commit()
        return r


@pytest.mark.asyncio
async def test_p1_apuntar_y_quitar_es_idempotente(entorno):
    async with entorno.banco.fabrica() as s:
        sid, [iid] = await _serie(s, "Faros", 1, total=3)
        aid = await _saga(s, "La noche", iid, await _numero(s, sid, 2, tengo=False))
        await s.commit()
    rutas = (f"/ui/series/{sid}", f"/ui/arcos/{aid}")
    async with cliente() as c:
        for ruta in rutas:
            assert "Quiero completarla" in (await c.get(ruta)).text
            for _ in range(2):
                r = await c.post(f"{ruta}/quiero-completar", data={"accion": "apuntar"})
                assert r.status_code == 303 and r.headers["location"].startswith(ruta)
            html = (await c.get(r.headers["location"])).text
            assert "Apuntada en «Quiero completar»" in html
            assert "Ya no quiero completarla" in html
        assert [x.titulo for x in await _cargar(entorno)] == ["Faros", "La noche"]
        for ruta in rutas:
            for _ in range(2):
                r = await c.post(f"{ruta}/quiero-completar", data={"accion": "quitar"})
                assert r.status_code == 303
        for ruta in ("/ui/series", "/ui/arcos"):
            r = await c.post(f"{ruta}/{uuid4()}/quiero-completar", data={"accion": "apuntar"})
            assert r.status_code == 404
    assert await _cargar(entorno) == []


@pytest.mark.asyncio
async def test_p2_cinco_como_mucho_y_aparte_de_quiero_leer(entorno):
    async with entorno.banco.fabrica() as s:
        ids = [(await _serie(s, f"Serie {n}", 1, total=2))[0] for n in range(7)]
        for sid in ids[:5]:
            assert await objetivos.apuntar(s, SERIE, sid) == objetivos.APUNTADA
        for sid in ids[:4]:
            assert await completar.apuntar(s, SERIE, sid) == objetivos.APUNTADA
        await s.commit()

    async def intento(sid):
        async with entorno.banco.fabrica() as s:
            r = await completar.apuntar(s, SERIE, sid)
            await asyncio.sleep(0.1)
            await s.commit()
            return r

    assert sorted(await asyncio.gather(*map(intento, ids[4:]))) == sorted(
        [objetivos.APUNTADA, objetivos.LLENO, objetivos.LLENO])
    apuntadas = {x.id for x in await _cargar(entorno)}
    assert len(apuntadas) == 5
    fuera = next(str(i) for i in ids if str(i) not in apuntadas)
    async with cliente() as c:
        r = await c.post(f"/ui/series/{fuera}/quiero-completar", data={"accion": "apuntar"})
        assert "Ya tienes cinco" in (await c.get(r.headers["location"])).text


@pytest.mark.asyncio
async def test_p3_la_misma_cuenta_que_la_ficha(entorno):
    async with entorno.banco.fabrica() as s:
        sid, numeros = await _serie(s, "Con huecos", 1, 2, 4, total=6)
        aid = await _saga(s, "Cruce", *numeros, await _numero(s, sid, 5, tengo=False))
        await s.commit()
    await _apuntar(entorno, SERIE, sid)
    await _apuntar(entorno, SAGA, aid)
    serie, saga = await _cargar(entorno)
    assert (serie.tienes, serie.total) == (3, 6) and serie.progreso == "3 de 6 · te faltan 3"
    assert (saga.tienes, saga.total) == (3, 4) and saga.progreso == "3 de 4 · te falta 1"
    async with cliente() as c:
        assert "Te faltan (3)" in (await c.get(f"/ui/series/{sid}")).text


@pytest.mark.asyncio
async def test_p4_no_se_ofrece_ni_se_acepta_sin_algo_que_completar(entorno):
    async with entorno.banco.fabrica() as s:
        sin_cuenta, _ = await _serie(s, "Sin total", 1)
        entera, [iid] = await _serie(s, "Entera", 1, total=1)
        descartada, _ = await _serie(s, "Descartada", 1, total=3)
        coleccion.marcar_no_completar(await s.get(Series, descartada))
        saga = await _saga(s, "Saga entera", iid)
        await s.commit()
    async with cliente() as c:
        for ruta in (*(f"/ui/series/{i}" for i in (sin_cuenta, entera, descartada)),
                     f"/ui/arcos/{saga}"):
            assert "uiero completarla" not in (await c.get(ruta)).text, ruta
            r = await c.post(f"{ruta}/quiero-completar", data={"accion": "apuntar"})
            assert r.status_code == 303
            assert "No se ha apuntado" in (await c.get(r.headers["location"])).text, ruta
    assert await _cargar(entorno) == []


@pytest.mark.asyncio
async def test_p5_estados_de_la_tarjeta(entorno):
    async with entorno.banco.fabrica() as s:
        sid, _ = await _serie(s, "Cambia", 1, total=2)
        await s.commit()
    assert await _apuntar(entorno, SERIE, sid) == objetivos.APUNTADA
    async with entorno.banco.fabrica() as s:
        await _numero(s, sid, 2)
        await s.commit()
    [x] = await _cargar(entorno)
    assert x.completa and x.progreso == "2 de 2"
    async with cliente() as c:
        assert "Ya no quiero completarla" in (await c.get(f"/ui/series/{sid}")).text

    async def cambia(**campos):
        async with entorno.banco.fabrica() as s:
            serie = await s.get(Series, sid)
            for k, v in campos.items():
                setattr(serie, k, v)
            await s.commit()
        [x] = await _cargar(entorno)
        return x

    x = await cambia(total_issues=3)
    assert not x.completa and x.progreso == "2 de 3 · te falta 1"
    x = await cambia(total_issues=None)
    assert not x.total and x.progreso == "Ahora no se puede calcular lo que falta"
    async with entorno.banco.fabrica() as s:
        coleccion.marcar_no_completar(await s.get(Series, sid))
        await s.commit()
    [x] = await _cargar(entorno)
    assert not x.total and x.progreso == "La marcaste como «No la voy a completar»"


@pytest.mark.asyncio
async def test_p6_inicio_ensena_y_quita(entorno, monkeypatch):
    async with entorno.banco.fabrica() as s:
        sid, _ = await _serie(s, "Faros", 1, total=3)
        await s.commit()
    async with cliente() as c:
        assert "h-quiero-completar" not in (await c.get("/ui/")).text
        await _apuntar(entorno, SERIE, sid)
        html = (await c.get("/ui/")).text
        bloque = html.split('aria-labelledby="h-quiero-completar"', 1)[1].split("</section>", 1)[0]
        visible = " ".join(re.sub(r"<[^>]+>", " ", bloque).split())
        assert "1 de 3 · te faltan 2" in visible and "Ver lo que falta de Faros" in visible
        assert "Quitar de «Quiero completar»: Faros" in visible and "primary" not in bloque
        r = await c.post(f"/ui/series/{sid}/quiero-completar",
                         data={"accion": "quitar", "origen": "inicio"})
        html = (await c.get(r.headers["location"])).text
        assert "Quitada de «Quiero completar»." in html and "h-quiero-completar" not in html
        monkeypatch.setattr(inicio.completar, "cargar", AsyncMock(side_effect=RuntimeError("x")))
        r = await c.get("/ui/")
    assert r.status_code == 200 and "h-quiero-completar" not in r.text


@pytest.mark.asyncio
async def test_p7_apuntar_no_busca_nada(entorno):
    async with entorno.banco.fabrica() as s:
        sid, _ = await _serie(s, "Faros", 1, total=3)
        await s.commit()
    await _apuntar(entorno, SERIE, sid)
    async with entorno.banco.fabrica() as s:
        assert (await s.execute(select(func.count()).select_from(Wishlist))).scalar_one() == 0
        assert (await s.get(Series, sid)).wishlist_policy == WishlistPolicy.NONE


@pytest.mark.asyncio
async def test_p8_borrado_en_cascada(entorno):
    async with entorno.banco.fabrica() as s:
        sid, [iid] = await _serie(s, "Efímera", 1, total=2)
        aid = await _saga(s, "También", iid, await _numero(s, sid, 2, tengo=False))
        await completar.apuntar(s, SERIE, sid)
        await completar.apuntar(s, SAGA, aid)
        await s.commit()
        await s.execute(text("DELETE FROM story_arcs"))
        await s.execute(text("DELETE FROM series"))
        await s.commit()
        assert (await s.execute(select(func.count()).select_from(CompletionGoal))).scalar_one() == 0


@pytest.mark.asyncio
async def test_p8_migracion():
    import asyncpg
    async with bd_efimera(os.environ["TEST_DATABASE_URL"]) as url:
        alembic(url, "upgrade", "0060")
        con = await asyncpg.connect(url)
        try:
            sid = await con.fetchval(
                "INSERT INTO series (id, title, tradition) "
                "VALUES (gen_random_uuid(), 'X', 'american') RETURNING id")
            for tabla in ("reading_goals", "completion_goals"):
                await con.execute(
                    f"INSERT INTO {tabla} (id, series_id) VALUES (gen_random_uuid(), $1)", sid)
            alta = "INSERT INTO completion_goals (id, series_id) VALUES (gen_random_uuid(), $1)"
            with pytest.raises(asyncpg.UniqueViolationError):
                await con.execute(alta, sid)
            with pytest.raises(asyncpg.CheckViolationError):
                await con.execute(alta, None)
        finally:
            await con.close()
        alembic(url, "downgrade", "0059")
        con = await asyncpg.connect(url)
        try:
            assert await con.fetchval("SELECT to_regclass('completion_goals')") is None
            assert await con.fetchval("SELECT count(*) FROM reading_goals") == 1
        finally:
            await con.close()
