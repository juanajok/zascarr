# ruff: noqa: F401, F811
"""BL-AUT1 §6 (#1739): unir dos personajes que son el mismo, y separarlos."""
from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import insert, select

from tests._pg import alembic, bd_efimera
from tests.test_asociar_fuente_b_pg import url_bd
from tests.test_vinculacion_previa_pg import Banco, cliente, entorno
from zascarr.models import Character, Creator, Issue, Series, issue_characters
from zascarr.services import uniones
from zascarr.services.enricher import EnrichmentService
from zascarr.services.series import SeriesService

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL")

PERSONAJE = uniones.PERSONAJE


async def _personaje(s, nombre):
    pid = uuid4()
    s.add(Character(id=pid, name=nombre))
    await s.flush()
    return pid


async def _numero(s, titulo, *salen):
    """Serie con un número en el que salen esos personajes `(id, protagonista)`."""
    sid, iid = uuid4(), uuid4()
    s.add(Series(id=sid, title=titulo))
    await s.flush()
    s.add(Issue(id=iid, series_id=sid, issue_number="1"))
    await s.flush()
    for pid, principal in salen:
        await s.execute(insert(issue_characters).values(
            issue_id=iid, character_id=pid, is_main=principal))
    return sid, iid


async def _sale(s, pid):
    filas = await s.execute(select(issue_characters.c.issue_id, issue_characters.c.is_main)
                            .where(issue_characters.c.character_id == pid))
    return {(i, m) for i, m in filas.all()}


@pytest.mark.asyncio
async def test_p8_unir_y_separar(entorno):
    async with entorno.banco.fabrica() as s:
        bueno, malo = await _personaje(s, "Spider-Man"), await _personaje(s, "Spiderman")
        _, comun = await _numero(s, "Equipo", (bueno, False), (malo, True))
        _, suyo = await _numero(s, "Red", (malo, True))
        _, nulo = await _numero(s, "Antiguo", (malo, None))
        antes = await _sale(s, bueno), await _sale(s, malo)
        assert await uniones.unir(s, PERSONAJE, malo, bueno) == uniones.UNIDO
        assert await _sale(s, bueno) == {(comun, False), (suyo, True), (nulo, None)}
        assert await _sale(s, malo) == set()
        assert await uniones.unir(s, PERSONAJE, bueno, malo) == uniones.ENCADENADO
        assert await uniones.separar(s, PERSONAJE, malo) == bueno
        assert (await _sale(s, bueno), await _sale(s, malo)) == antes


@pytest.mark.asyncio
async def test_p9_comic_vine_usa_el_elegido(entorno):
    async with entorno.banco.fabrica() as s:
        bueno, malo = await _personaje(s, "Spider-Man"), await _personaje(s, "Spiderman")
        await uniones.unir(s, PERSONAJE, malo, bueno)
        _, iid = await _numero(s, "Red")
        issue = await s.get(Issue, iid)
        await EnrichmentService(s)._aplicar_personajes(issue, ["Spiderman", "SPIDER-MAN"])
        await s.flush()
        assert await _sale(s, bueno) == {(iid, False)}
        assert await _sale(s, malo) == set()
        assert len((await s.execute(select(Character.id))).all()) == 2


@pytest.mark.asyncio
async def test_p10_buscar_proponer_y_filtrar(entorno):
    async with entorno.banco.fabrica() as s:
        bueno, malo = await _personaje(s, "Spider-Man"), await _personaje(s, "Trepamuros")
        junto = await _personaje(s, "Spidérman")
        await _personaje(s, "Spider-Man (Miles Morales)")
        sid, _ = await _numero(s, "Red", (malo, True))
        parecidos = await uniones.parecidos(s, PERSONAJE, await s.get(Character, bueno))
        assert [p.id for p in parecidos] == [junto]
        await uniones.unir(s, PERSONAJE, malo, bueno)
        servicio = SeriesService(s)
        assert [p.id for p in await servicio.search_characters("trepa")] == [bueno]
        for pid in (bueno, malo):
            series, total, _ = await servicio.list_series_paginado(character_id=pid)
            assert ([x.id for x in series], total) == ([sid], 1)
            assert (await servicio.nombres_de_filtros(character_id=pid))["character"] == "Spider-Man"


@pytest.mark.asyncio
async def test_p11_por_la_web(entorno):
    async with entorno.banco.fabrica() as s:
        bueno, malo = await _personaje(s, "Spider-Man"), await _personaje(s, "Spiderman")
        autor = uuid4()
        s.add(Creator(id=autor, name="Ana"))
        sid, _ = await _numero(s, "Red", (malo, True))
        await s.commit()
    async with cliente() as c:
        assert (await c.get(f"/ui/personajes/{autor}")).status_code == 404
        r = await c.get("/ui/biblioteca", params={"character_id": str(bueno)})
        assert f'href="/ui/personajes/{bueno}"' in r.text and "Unir con otro personaje" in r.text
        r = await c.get(f"/ui/personajes/{bueno}")
        assert f"/ui/personajes/{bueno}/unir?con={malo}" in r.text
        assert "autor" not in r.text.split("<main", 1)[1].split("</main>")[0].lower()
        r = await c.get(f"/ui/personajes/{bueno}/unir", params={"con": str(malo)})
        assert r.status_code == 200 and "Unir dos personajes" in r.text
        r = await c.post(f"/ui/personajes/{bueno}/unir", data={"con": str(malo), "queda": str(bueno)})
        assert r.headers["location"] == f"/ui/personajes/{bueno}?guardado=unido"
        r = await c.get(r.headers["location"])
        assert f"/ui/series/{sid}" in r.text and f"/ui/personajes/{malo}/separar" in r.text
        r = await c.post(f"/ui/personajes/{malo}/separar")
        assert r.headers["location"] == f"/ui/personajes/{bueno}?guardado=separado"


@pytest.mark.asyncio
async def test_p12_migracion():
    import asyncpg
    async with bd_efimera(os.environ["TEST_DATABASE_URL"]) as url:
        alembic(url, "upgrade", "0062")
        banco = Banco(url)
        async with banco.fabrica() as s:
            bueno, malo = await _personaje(s, "A"), await _personaje(s, "B")
            _, comun = await _numero(s, "Uno", (bueno, False), (malo, True))
            _, suyo = await _numero(s, "Dos", (malo, True))
            assert await uniones.unir(s, PERSONAJE, malo, bueno) == uniones.UNIDO
            await s.commit()
        await banco.cerrar()
        alembic(url, "downgrade", "0061")
        con = await asyncpg.connect(url)
        try:
            filas = await con.fetch("SELECT issue_id, character_id, is_main FROM issue_characters")
            assert {tuple(f) for f in filas} == {
                (comun, bueno, False), (comun, malo, True), (suyo, malo, True)}
        finally:
            await con.close()
        alembic(url, "upgrade", "0062")
