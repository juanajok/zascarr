# ruff: noqa: F811
"""U48: «Por revisar» guía a quien acaba de instalar."""
from __future__ import annotations

import os

import pytest

from tests._uat import numero, serie
from tests.test_vinculacion_previa_pg import cliente, entorno, url_bd  # noqa: F401

pytestmark = [
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL"),
    pytest.mark.asyncio,
]


async def test_u48_c01_sin_nada_registrado_dice_que_hacer(entorno):
    async with cliente() as c:
        html = (await c.get("/ui/pendientes")).text
    assert "Nada pendiente" not in html
    assert "Aún no has registrado tu biblioteca" in html
    assert 'href="/ui/auditoria#registro"' in html


async def test_u48_c02_con_todo_clasificado_el_mensaje_no_cambia(entorno):
    async with entorno.banco.fabrica() as s:
        await numero(s, await serie(s, "Faro"), "1")
        await s.commit()
    async with cliente() as c:
        html = (await c.get("/ui/pendientes")).text
    assert "Nada pendiente" in html and "Aún no has registrado" not in html


async def test_u48_c03_la_lista_con_pendientes_no_paga_otra_consulta(entorno):
    from tests.test_vinculacion_previa_pg import archivos

    await archivos(entorno, "Flash 001.cbz")
    antes = len(entorno.banco.sentencias)
    async with cliente() as c:
        assert "Flash 001.cbz" in (await c.get("/ui/pendientes")).text
    assert not [q for q in entorno.banco.sentencias[antes:] if "EXISTS (SELECT files.id" in q]
