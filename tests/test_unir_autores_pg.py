# ruff: noqa: F401, F811
"""BL-AUT1 (#1739): unir dos autores que son la misma persona, y separarlos."""
from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import select

from tests._pg import alembic, bd_efimera
from tests.test_asociar_fuente_b_pg import url_bd
from tests.test_vinculacion_previa_pg import Banco, cliente, entorno
from zascarr.core.importer_triage import ComicInfo
from zascarr.models import Creator, CreatorRole, Issue, IssueCreator, Series
from zascarr.services import uniones
from zascarr.services.comic_vine import CVCredit
from zascarr.services.comicinfo import _aplicar_creditos
from zascarr.services.enricher import EnrichmentService
from zascarr.services.series import SeriesService

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL")

AUTOR = uniones.AUTOR
GUION, DIBUJO = CreatorRole.WRITER, CreatorRole.PENCILER


async def _autor(s, nombre, **campos):
    aid = uuid4()
    s.add(Creator(id=aid, name=nombre, **campos))
    await s.flush()
    return aid


async def _numero(s, titulo, *creditos):
    """Serie con un número y esos créditos `(autor, papel)`."""
    sid, iid = uuid4(), uuid4()
    s.add(Series(id=sid, title=titulo))
    await s.flush()
    s.add(Issue(id=iid, series_id=sid, issue_number="1"))
    await s.flush()
    s.add_all([IssueCreator(issue_id=iid, creator_id=a, role=r) for a, r in creditos])
    await s.flush()
    return sid, iid


async def _creditos(s, autor):
    filas = await s.execute(select(IssueCreator.issue_id, IssueCreator.role)
                            .where(IssueCreator.creator_id == autor))
    return {(i, r) for i, r in filas.all()}


@pytest.mark.asyncio
async def test_p1_unir_y_separar(entorno):
    async with entorno.banco.fabrica() as s:
        bueno, malo = await _autor(s, "Frank Miller"), await _autor(s, "Miller, Frank")
        _, comun = await _numero(s, "Ronin", (bueno, GUION), (malo, GUION), (malo, DIBUJO))
        _, suyo = await _numero(s, "Sin City", (malo, GUION))
        _, previo = await _numero(s, "300", (bueno, GUION))
        antes = await _creditos(s, bueno), await _creditos(s, malo)

        assert await uniones.unir(s, AUTOR, malo, bueno) == uniones.UNIDO
        assert await _creditos(s, bueno) == antes[0] | antes[1]
        assert await _creditos(s, malo) == set()

        # Uno que llega después se queda con el elegido al separar (D-3).
        _, nuevo = await _numero(s, "Elektra", (bueno, GUION))
        assert await uniones.separar(s, AUTOR, malo) == bueno
        assert await _creditos(s, bueno) == antes[0] | {(nuevo, GUION)}
        assert await _creditos(s, malo) == antes[1]
        assert comun and suyo and previo


@pytest.mark.asyncio
@pytest.mark.parametrize("orden", [(0, 1), (1, 0)])
async def test_p2_dos_repetidos_con_el_mismo_credito(entorno, orden):
    async with entorno.banco.fabrica() as s:
        bueno = await _autor(s, "Ana Ruiz")
        malos = [await _autor(s, "Ruiz, Ana"), await _autor(s, "A. Ruiz")]
        _, iid = await _numero(s, "Faros", *((m, GUION) for m in malos))
        for m in malos:
            assert await uniones.unir(s, AUTOR, m, bueno) == uniones.UNIDO
        await uniones.separar(s, AUTOR, malos[orden[0]])
        assert await _creditos(s, bueno) == {(iid, GUION)}, "el otro repetido aún lo aporta"
        await uniones.separar(s, AUTOR, malos[orden[1]])
        assert await _creditos(s, bueno) == set(), "nunca fue suyo"
        assert [await _creditos(s, m) for m in malos] == [{(iid, GUION)}] * 2


@pytest.mark.asyncio
async def test_separar_tras_borrar_un_numero(entorno):
    async with entorno.banco.fabrica() as s:
        bueno, malo = await _autor(s, "Ana Ruiz"), await _autor(s, "Ruiz, Ana")
        _, a = await _numero(s, "Uno", (malo, GUION))
        _, b = await _numero(s, "Dos", (malo, GUION))
        await uniones.unir(s, AUTOR, malo, bueno)
        await s.delete(await s.get(Issue, a))
        await s.flush()
        assert await uniones.separar(s, AUTOR, malo) == bueno
        assert await _creditos(s, malo) == {(b, GUION)}


@pytest.mark.asyncio
@pytest.mark.parametrize("fuente", ["cv_nombre", "cv_id", "fandom", "comicinfo"])
async def test_p3_las_fuentes_usan_el_elegido(entorno, fuente):
    async with entorno.banco.fabrica() as s:
        bueno = await _autor(s, "Frank Miller")
        malo = await _autor(s, "Miller, Frank", comic_vine_id=9 if fuente == "cv_id" else None)
        await uniones.unir(s, AUTOR, malo, bueno)
        _, iid = await _numero(s, "Ronin")
        issue = await s.get(Issue, iid)
        # Los dos nombres en el mismo número: un solo crédito.
        nombres = ["Miller, Frank", "Frank Miller"]
        if fuente == "fandom":
            await EnrichmentService(s)._apply_credits_fandom(issue, {"writer": nombres}, "fandom_dc")
        elif fuente == "comicinfo":
            await _aplicar_creditos(s, issue, ComicInfo(credits={"writer": nombres}), avisos=[])
        else:
            await EnrichmentService(s)._apply_credits(issue, [
                CVCredit(cv_id=9, name="Otra grafía" if fuente == "cv_id" else nombres[0],
                         roles=["writer"]),
                CVCredit(cv_id=None, name=nombres[1], roles=["writer"])])
        await s.flush()
        assert await _creditos(s, bueno) == {(iid, GUION)}
        assert await _creditos(s, malo) == set()
        assert len((await s.execute(select(Creator.id))).all()) == 2
        # La identidad de Comic Vine es del nombre que la trae, no del elegido.
        ids = dict((await s.execute(select(Creator.id, Creator.comic_vine_id))).all())
        assert ids == {bueno: None, malo: 9 if fuente.startswith("cv") else None}


@pytest.mark.asyncio
async def test_p4_lo_que_no_se_puede(entorno):
    async with entorno.banco.fabrica() as s:
        a, b, c = [await _autor(s, n) for n in ("Uno", "Dos", "Tres")]
        assert await uniones.unir(s, AUTOR, a, a) == uniones.EL_MISMO
        assert await uniones.unir(s, AUTOR, uuid4(), a) == uniones.NO_EXISTE
        assert await uniones.unir(s, AUTOR, a, uuid4()) == uniones.NO_EXISTE
        assert await uniones.unir(s, AUTOR, a, b) == uniones.UNIDO
        assert await uniones.unir(s, AUTOR, a, b) == uniones.UNIDO, "repetir no cambia nada"
        assert await uniones.unir(s, AUTOR, a, c) == uniones.ENCADENADO
        assert await uniones.unir(s, AUTOR, c, a) == uniones.ENCADENADO
        assert await uniones.unir(s, AUTOR, b, c) == uniones.ENCADENADO
        assert await uniones.unir(s, AUTOR, c, b) == uniones.UNIDO, "el elegido puede recibir más"
        assert await uniones.separar(s, AUTOR, a) == b
        assert await uniones.separar(s, AUTOR, a) is None
        assert await uniones.separar(s, AUTOR, uuid4()) is None


@pytest.mark.asyncio
async def test_p5_buscar_y_proponer(entorno):
    async with entorno.banco.fabrica() as s:
        bueno, malo = await _autor(s, "José Ortiz"), await _autor(s, "Ortiz Moya, J.")
        girado, otro = await _autor(s, "Ortiz, Jose"), await _autor(s, "José Ortiz Gil")
        sid, _ = await _numero(s, "Hombre", (malo, DIBUJO))
        assert [a.id for a in await uniones.parecidos(s, AUTOR, await s.get(Creator, bueno))] == [girado]
        await uniones.unir(s, AUTOR, malo, bueno)
        servicio = SeriesService(s)
        assert [a.id for a in await servicio.search_creators("moya")] == [bueno]
        assert {a.id for a in await servicio.search_creators("ortiz")} == {bueno, girado, otro}
        # Una búsqueda guardada con el repetido filtra por el elegido.
        for autor in (bueno, malo):
            series, total, _ = await servicio.list_series_paginado(author_id=autor)
            assert ([x.id for x in series], total) == ([sid], 1)
            assert (await servicio.nombres_de_filtros(author_id=autor))["author"] == "José Ortiz"


@pytest.mark.asyncio
async def test_p6_por_la_web(entorno):
    async with entorno.banco.fabrica() as s:
        bueno, malo = await _autor(s, "Ana <b>Ruiz</b>"), await _autor(s, "<b>Ruiz</b>, Ana")
        sid, _ = await _numero(s, "Faros & mar", (malo, GUION))
        await s.commit()
    async with cliente() as c:
        r = await c.get(f"/ui/autores/{bueno}")
        assert r.status_code == 200
        assert "<b>Ruiz" not in r.text
        assert r.text.count("<nav") == (await c.get("/ui/listas")).text.count("<nav")
        assert f"/ui/autores/{bueno}/unir?con={malo}" in r.text, "propone el parecido"

        buscado = (await c.get(f"/ui/autores/{malo}", params={"q": "ana"})).text
        assert f"/ui/autores/{malo}/unir?con={bueno}" in buscado
        assert "Sin coincidencias" in (await c.get(f"/ui/autores/{malo}", params={"q": "zzz"})).text

        r = await c.get(f"/ui/autores/{malo}/unir", params={"con": str(bueno)})
        assert r.status_code == 200 and "Faros &amp; mar" in r.text
        assert f'value="{bueno}"' in r.text and f'value="{malo}"' in r.text
        async with entorno.banco.fabrica() as s:
            assert (await s.get(Creator, malo)).unido_a_id is None, "ver no cambia nada"

        datos = {"con": str(bueno), "queda": str(bueno)}
        r = await c.post(f"/ui/autores/{malo}/unir", data=datos)
        assert (r.status_code, r.headers["location"]) == (303, f"/ui/autores/{bueno}?guardado=unido")
        r = await c.get(r.headers["location"])
        assert "Otros nombres" in r.text and f"/ui/series/{sid}" in r.text
        assert f'action="/ui/autores/{malo}/separar"' in r.text

        r = await c.get(f"/ui/autores/{malo}")
        assert (r.status_code, r.headers["location"]) == (303, f"/ui/autores/{bueno}")
        # Una dirección guardada con el repetido sigue valiendo; su enlace lleva al elegido.
        guardada = (await c.get("/ui/biblioteca", params={"author_id": str(malo)})).text
        assert f'href="/ui/autores/{malo}"' in guardada and f"/ui/series/{sid}" in guardada

        r = await c.post(f"/ui/autores/{malo}/separar")
        assert (r.status_code, r.headers["location"]) == (303, f"/ui/autores/{bueno}?guardado=separado")
        assert "Otros nombres" not in (await c.get(r.headers["location"])).text


@pytest.mark.asyncio
async def test_p6_rechazos_por_la_web(entorno):
    async with entorno.banco.fabrica() as s:
        a, b, d = [await _autor(s, n) for n in ("Uno", "Dos", "Tres")]
        await uniones.unir(s, AUTOR, a, b)
        await s.commit()
    nadie = uuid4()
    async with cliente() as c:
        assert (await c.get(f"/ui/autores/{nadie}")).status_code == 404
        assert (await c.get(f"/ui/autores/{b}/unir", params={"con": str(nadie)})).status_code == 404
        assert (await c.post(f"/ui/autores/{nadie}/separar")).status_code == 404
        # Quedarse con alguien que no es ninguno de los dos.
        r = await c.post(f"/ui/autores/{b}/unir", data={"con": str(d), "queda": str(nadie)})
        assert r.status_code == 422
        # «Dos» ya tiene otro nombre: no puede pasar a serlo de «Tres».
        r = await c.post(f"/ui/autores/{b}/unir", data={"con": str(d), "queda": str(d)})
        assert r.headers["location"] == f"/ui/autores/{b}?guardado=encadenado"
        assert "sepáralos" in (await c.get(r.headers["location"])).text.lower()


@pytest.mark.asyncio
async def test_p7_migracion():
    import asyncpg
    async with bd_efimera(os.environ["TEST_DATABASE_URL"]) as url:
        alembic(url, "upgrade", "0061")
        con = await asyncpg.connect(url)
        try:
            a, b = [await con.fetchval("INSERT INTO creators (id, name) VALUES "
                                       "(gen_random_uuid(), $1) RETURNING id", n) for n in "AB"]
            with pytest.raises(asyncpg.CheckViolationError):
                await con.execute("UPDATE creators SET unido_a_id = id")
            sid = await con.fetchval("INSERT INTO series (id, title, tradition) VALUES "
                                     "(gen_random_uuid(), 'X', 'american') RETURNING id")
            i1, i2 = [await con.fetchval(
                "INSERT INTO issues (id, series_id, issue_number) VALUES (gen_random_uuid(), $1, $2) "
                "RETURNING id", sid, n) for n in "12"]
            for issue, autor in ((i1, a), (i1, b), (i2, b)):
                await con.execute("INSERT INTO issue_creators (issue_id, creator_id, role) "
                                  "VALUES ($1, $2, 'writer')", issue, autor)
        finally:
            await con.close()
        banco = Banco(url)
        async with banco.fabrica() as s:
            assert await uniones.unir(s, AUTOR, b, a) == uniones.UNIDO
            await s.commit()
        await banco.cerrar()
        con = await asyncpg.connect(url)
        try:
            # El elegido no se puede borrar mientras guarde los créditos de otro.
            with pytest.raises(asyncpg.ForeignKeyViolationError):
                await con.execute("DELETE FROM creators WHERE id = $1", a)
        finally:
            await con.close()
        alembic(url, "downgrade", "0060")
        con = await asyncpg.connect(url)
        try:
            filas = await con.fetch("SELECT issue_id, creator_id FROM issue_creators")
            assert {tuple(f) for f in filas} == {(i1, a), (i1, b), (i2, b)}, "bajar también separa"
        finally:
            await con.close()
        alembic(url, "upgrade", "0061")
