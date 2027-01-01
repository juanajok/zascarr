# ruff: noqa: F811
"""U52: añadir a una saga un número de una serie con título repetido."""
from __future__ import annotations

import os

import pytest

from tests._uat import numero, serie
from tests.test_vinculacion_previa_pg import cliente, entorno, url_bd  # noqa: F401

from datetime import date
from uuid import uuid4

from sqlalchemy import select

from zascarr.models import StoryArc, StoryArcIssue
from zascarr.services.arcos import agregar_numero

pytestmark = [
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL"),
    pytest.mark.asyncio,
]


async def _saga(entorno):
    aid = uuid4()
    async with entorno.banco.fabrica() as s:
        s.add(StoryArc(id=aid, title="Eclipse"))
        ids = {a: await numero(s, await serie(s, "Capitana Nébula", a), "1",
                               release_date=date(a, 3, 1)) for a in (2016, 2021)}
        await numero(s, await serie(s, "Faro", 1999), "1")
        await s.commit()
    return aid, ids


async def _anadir(entorno, aid, texto):
    async with entorno.banco.fabrica() as s:
        r = await agregar_numero(s, aid, serie=texto, numero="1")
        await s.commit()
        filas = (await s.execute(select(StoryArcIssue.issue_id).where(
            StoryArcIssue.story_arc_id == aid))).scalars().all()
    return r, filas


async def test_u52_c01_titulo_con_anio(entorno):
    aid, ids = await _saga(entorno)
    r, filas = await _anadir(entorno, aid, "Capitana Nébula (2021)")
    assert r.ok, r.errores
    assert filas == [ids[2021]]


async def test_u52_c02_el_aviso_distingue_varias_de_ninguna(entorno):
    aid, _ = await _saga(entorno)
    r, filas = await _anadir(entorno, aid, "Capitana Nébula")
    assert not r.ok and filas == []
    assert "«Capitana Nébula (2016)»" in r.errores["serie"]
    assert "«Capitana Nébula (2021)»" in r.errores["serie"]
    r, _ = await _anadir(entorno, aid, "Patrulla")
    assert "No hay ninguna serie" in r.errores["serie"] and "«Patrulla»" in r.errores["serie"]


async def test_u52_c03_sin_tildes_ni_mayusculas(entorno):
    aid, ids = await _saga(entorno)
    r, filas = await _anadir(entorno, aid, "capitana nebula (2016)")
    assert r.ok and filas == [ids[2016]]
    assert (await _anadir(entorno, aid, "FARO"))[0].ok


async def test_u52_c04_recargar_tras_un_error_vuelve_a_la_saga(entorno):
    aid, _ = await _saga(entorno)
    async with cliente() as c:
        r = await c.get(f"/ui/arcos/{aid}/numeros")
    assert r.status_code == 303 and r.headers["location"] == f"/ui/arcos/{aid}"


async def test_u52_c05_fechas_en_espanol(entorno):
    aid, _ = await _saga(entorno)
    await _anadir(entorno, aid, "Capitana Nébula (2016)")
    async with cliente() as c:
        html = (await c.get(f"/ui/arcos/{aid}")).text
    assert "1 de marzo de 2016" in html and "2016-03-01" not in html
