# ruff: noqa: F401, F811
"""BL-OBJ1: «Quiero leer», lo que la persona se propone leer, sobre PostgreSQL real."""
from __future__ import annotations

import asyncio
import os
import re
from dataclasses import replace
from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text

from tests._pg import alembic, bd_efimera
from tests.test_asociar_fuente_b_pg import url_bd
from tests.test_vinculacion_previa_pg import cliente, entorno
from tests.test_web_dashboard import pagina, vista
from zascarr.models import (
    File,
    FileFormat,
    Issue,
    ReadingGoal,
    ReadingProgress,
    ReadingStatus,
    Series,
    StoryArc,
    StoryArcIssue,
)
from zascarr.services import inicio, objetivos

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL")

SERIE, SAGA = "serie", "saga"


async def _numero(s, sid, numero, orden, *, archivo=FileFormat.CBZ, estado=None, pagina_=0,
                  total=20, origen="lector"):
    iid = uuid4()
    s.add(Issue(id=iid, series_id=sid, issue_number=numero, sort_order=float(orden),
                page_count=total, metadata_={"page_count_origen": origen}))
    await s.flush()
    if archivo is not None:
        s.add(File(id=uuid4(), issue_id=iid, file_path=f"/tmp/{uuid4()}.{archivo.value}",
                   file_name="x", file_format=archivo, metadata_={}, is_missing=False))
    if estado is not None:
        s.add(ReadingProgress(issue_id=iid, status=estado, current_page=pagina_,
                              last_read_at=datetime.now(UTC)))
    await s.flush()
    return iid


async def _serie(s, titulo, *numeros):
    """Serie con un número por cada diccionario de `numeros` (argumentos de `_numero`)."""
    sid = uuid4()
    s.add(Series(id=sid, title=titulo))
    await s.flush()
    return sid, [await _numero(s, sid, str(n), n, **kw) for n, kw in enumerate(numeros, 1)]


async def _saga(s, titulo, *issue_ids):
    aid = uuid4()
    s.add(StoryArc(id=aid, title=titulo))
    await s.flush()
    s.add_all([StoryArcIssue(story_arc_id=aid, issue_id=i, reading_order=n)
               for n, i in enumerate(issue_ids, 1)])
    await s.flush()
    return aid


async def _cargar(entorno):
    async with entorno.banco.fabrica() as s:
        return await objetivos.cargar(s)


async def _uno(entorno, tipo, objeto_id):
    async with entorno.banco.fabrica() as s:
        await objetivos.apuntar(s, tipo, objeto_id)
        await s.commit()
    [x] = await _cargar(entorno)
    return x


@pytest.mark.asyncio
async def test_apuntar_y_quitar_es_idempotente(entorno):
    async with entorno.banco.fabrica() as s:
        sid, [iid] = await _serie(s, "Faros", {})
        aid = await _saga(s, "La noche", iid)
        await s.commit()
    rutas = (f"/ui/series/{sid}", f"/ui/arcos/{aid}")
    async with cliente() as c:
        for ruta in rutas:
            assert "Quiero leerla" in (await c.get(ruta)).text
            for _ in range(2):
                r = await c.post(f"{ruta}/quiero-leer", data={"accion": "apuntar"})
                assert r.status_code == 303 and r.headers["location"].startswith(ruta)
            assert "Ya no quiero leerla" in (await c.get(ruta)).text
        assert [x.titulo for x in await _cargar(entorno)] == ["Faros", "La noche"]
        for ruta in rutas:
            for _ in range(2):
                r = await c.post(f"{ruta}/quiero-leer", data={"accion": "quitar"})
                assert r.status_code == 303
        for ruta in ("/ui/series", "/ui/arcos"):
            r = await c.post(f"{ruta}/{uuid4()}/quiero-leer", data={"accion": "apuntar"})
            assert r.status_code == 404
        r = await c.post(f"{rutas[0]}/quiero-leer", data={"accion": "otra"})
        assert r.status_code == 422
    assert await _cargar(entorno) == []


@pytest.mark.asyncio
async def test_no_mas_de_cinco(entorno):
    async with entorno.banco.fabrica() as s:
        ids = [(await _serie(s, f"Serie {n}", {}))[0] for n in range(7)]
        for sid in ids[:4]:
            assert await objetivos.apuntar(s, SERIE, sid) == objetivos.APUNTADA
        await s.commit()

    async def intento(sid):
        async with entorno.banco.fabrica() as s:
            r = await objetivos.apuntar(s, SERIE, sid)
            await asyncio.sleep(0.1)
            await s.commit()
            return r

    assert sorted(await asyncio.gather(*map(intento, ids[4:]))) == sorted(
        [objetivos.APUNTADA, objetivos.LLENO, objetivos.LLENO])
    assert len(await _cargar(entorno)) == 5
    # Volver a apuntar una que ya está no choca con el tope.
    assert await intento(ids[0]) == objetivos.APUNTADA
    apuntadas = {x.id for x in await _cargar(entorno)}
    fuera = next(str(i) for i in ids if str(i) not in apuntadas)
    async with cliente() as c:
        r = await c.post(f"/ui/series/{fuera}/quiero-leer", data={"accion": "apuntar"})
        html = (await c.get(r.headers["location"])).text
    assert "Ya tienes cinco" in html and "Quiero leerla" in html


@pytest.mark.asyncio
async def test_terminado_como_en_continuar_leyendo(entorno):
    leyendo = ReadingStatus.READING
    async with entorno.banco.fabrica() as s:
        sid, _ = await _serie(
            s, "Forever", {"estado": ReadingStatus.COMPLETED},
            {"estado": leyendo, "pagina_": 20},
            {"estado": leyendo, "pagina_": 20, "origen": "comicinfo"},   # total no fiable
            {"estado": leyendo, "pagina_": 7})
        await s.commit()
    x = await _uno(entorno, SERIE, sid)
    assert (x.terminados, x.total) == (2, 4)
    async with entorno.banco.fabrica() as s:
        leidos = (await s.execute(select(func.count()).select_from(ReadingProgress).where(
            ReadingProgress.status == ReadingStatus.COMPLETED))).scalar_one()
    assert leidos == 1      # no marca nada


@pytest.mark.asyncio
async def test_total_de_lo_que_puedes_leer(entorno):
    async with entorno.banco.fabrica() as s:
        sid, _ = await _serie(s, "Con huecos", {}, {"archivo": None}, {"archivo": FileFormat.PDF})
        _, numeros = await _serie(s, "Otra", {"estado": ReadingStatus.COMPLETED}, {},
                                  {"archivo": None}, {"archivo": None})
        aid = await _saga(s, "Cruce", *numeros)
        await s.commit()
    x = await _uno(entorno, SERIE, sid)
    assert (x.terminados, x.total, x.faltan) == (0, 1, 0)
    async with entorno.banco.fabrica() as s:
        await objetivos.quitar(s, SERIE, sid)
        await s.commit()
    y = await _uno(entorno, SAGA, aid)
    assert (y.terminados, y.total, y.faltan) == (1, 2, 2)
    assert y.progreso == "1 de 2 terminados y 2 que no tienes"


@pytest.mark.asyncio
async def test_estados_de_la_tarjeta(entorno):
    hecho = {"estado": ReadingStatus.COMPLETED}
    async with entorno.banco.fabrica() as s:
        nueva, _ = await _serie(s, "Nueva", {}, {})
        empezada, _ = await _serie(s, "Empezada", hecho, {})
        acabada, _ = await _serie(s, "Acabada", hecho)
        vacia, _ = await _serie(s, "Vacía", {"archivo": None})
        _, ajenos = await _serie(s, "The Flash", hecho, {})
        saga = await _saga(s, "Cruce", *ajenos)
        for tipo, i in ((SERIE, nueva), (SERIE, empezada), (SERIE, acabada), (SERIE, vacia),
                        (SAGA, saga)):
            await objetivos.apuntar(s, tipo, i)
            await s.commit()
    x = {o.titulo: o for o in await _cargar(entorno)}
    assert list(x) == ["Nueva", "Empezada", "Acabada", "Vacía", "Cruce"]     # orden de apuntado
    assert x["Nueva"].accion == "Empezar · #1" and x["Nueva"].enlace.startswith("/ui/leer/")
    assert x["Empezada"].accion == "Continuar · #2"
    assert x["Acabada"].terminada and x["Acabada"].enlace is None
    assert x["Vacía"].enlace is None and x["Vacía"].progreso == "Ahora mismo no hay nada que leer"
    assert x["Cruce"].accion == "Continuar · The Flash #2"
    assert f"?saga={saga}&en={ajenos[1]}" in x["Cruce"].enlace


@pytest.mark.asyncio
async def test_un_numero_nuevo_la_reabre(entorno):
    async with entorno.banco.fabrica() as s:
        sid, _ = await _serie(s, "Crece", {"estado": ReadingStatus.COMPLETED})
        await s.commit()
    assert (await _uno(entorno, SERIE, sid)).terminada
    async with entorno.banco.fabrica() as s:
        await _numero(s, sid, "2", 2)
        await s.commit()
    [x] = await _cargar(entorno)
    assert not x.terminada and x.accion == "Continuar · #2"


@pytest.mark.asyncio
async def test_borrado_en_cascada(entorno):
    async with entorno.banco.fabrica() as s:
        sid, [iid] = await _serie(s, "Efímera", {})
        aid = await _saga(s, "Efímera también", iid)
        await objetivos.apuntar(s, SERIE, sid)
        await objetivos.apuntar(s, SAGA, aid)
        await s.commit()
        await objetivos.quitar(s, SAGA, aid)
        await s.commit()
        assert await s.get(StoryArc, aid) is not None
        await objetivos.apuntar(s, SAGA, aid)
        await s.commit()
        await s.execute(text("DELETE FROM story_arcs"))
        await s.execute(text("DELETE FROM series"))
        await s.commit()
        assert (await s.execute(select(func.count()).select_from(ReadingGoal))).scalar_one() == 0


@pytest.mark.asyncio
async def test_inicio_sin_bloque_o_con_fallo(entorno, monkeypatch):
    async with cliente() as c:
        assert "quiero-leer" not in (await c.get("/ui/")).text
        monkeypatch.setattr(inicio.objetivos, "cargar", AsyncMock(side_effect=RuntimeError("x")))
        r = await c.get("/ui/")
    assert r.status_code == 200 and "quiero-leer" not in r.text


@pytest.mark.asyncio
async def test_inicio_ensena_y_quita(entorno):
    async with entorno.banco.fabrica() as s:
        sid, _ = await _serie(s, "Faros", {"estado": ReadingStatus.COMPLETED}, {})
        await objetivos.apuntar(s, SERIE, sid)
        await s.commit()
    async with cliente() as c:
        html = (await c.get("/ui/")).text
        assert "1 de 2 terminados" in html and "Continuar · #2" in html
        r = await c.post(f"/ui/series/{sid}/quiero-leer",
                         data={"accion": "quitar", "origen": "inicio"})
        assert r.headers["location"] == "/ui/?quitada=1"
        html = (await c.get("/ui/?quitada=1")).text
    assert "Quitada de «Quiero leer»." in html and 'id="h-quiero-leer"' not in html


def test_accesibilidad_del_bloque():
    x = objetivos.Objetivo(
        tipo=SERIE, id=str(uuid4()), titulo="El faro de los inviernos", terminados=1, total=3,
        accion="Continuar · #2", enlace="/ui/leer/abc")
    html = pagina(replace(vista(registrados=1), objetivos=(x, replace(
        x, titulo="Acabada", terminados=3, terminada=True, accion=None, enlace=None))))
    desde = html.index('class="quiero-leer')
    bloque = html[desde:html.index("</section>", desde)]
    visible = " ".join(re.sub(r"<[^>]+>", " ", bloque).split())
    assert "primary" not in bloque
    assert "Continuar · #2 de El faro de los inviernos" in visible
    assert "Quitar de «Quiero leer»: El faro de los inviernos" in visible
    assert 'aria-label="Terminados de El faro de los inviernos"' in bloque
    assert bloque.count("<h3") == 2 and "Terminada" in visible


@pytest.mark.asyncio
async def test_consultas_acotadas(entorno):
    async def consultas():
        antes = len(entorno.banco.sentencias)
        await _cargar(entorno)
        return len(entorno.banco.sentencias) - antes

    async with entorno.banco.fabrica() as s:
        ids = [(await _serie(s, f"Serie {n}", {}, {}))[0] for n in range(5)]
        await objetivos.apuntar(s, SERIE, ids[0])
        await s.commit()
    una = await consultas()
    async with entorno.banco.fabrica() as s:
        for sid in ids[1:]:
            await objetivos.apuntar(s, SERIE, sid)
        await s.commit()
    assert await consultas() == una


@pytest.mark.asyncio
async def test_migracion_reading_goals():
    import asyncpg
    async with bd_efimera(os.environ["TEST_DATABASE_URL"]) as url:
        alembic(url, "upgrade", "0055")
        con = await asyncpg.connect(url)
        try:
            sid = await con.fetchval(
                "INSERT INTO series (id, title, tradition) "
                "VALUES (gen_random_uuid(), 'X', 'american') RETURNING id")
            alta = "INSERT INTO reading_goals (id, series_id) VALUES (gen_random_uuid(), $1)"
            await con.execute(alta, sid)
            with pytest.raises(asyncpg.UniqueViolationError):
                await con.execute(alta, sid)
            with pytest.raises(asyncpg.CheckViolationError):
                await con.execute(alta, None)
        finally:
            await con.close()
        alembic(url, "downgrade", "0054")
        con = await asyncpg.connect(url)
        try:
            assert await con.fetchval("SELECT to_regclass('reading_goals')") is None
            assert await con.fetchval("SELECT count(*) FROM series") == 1
        finally:
            await con.close()
