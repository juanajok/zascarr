# ruff: noqa: F811
"""U46: un número que falta en el disco no es un «especial»."""
from __future__ import annotations

import os

import pytest

from tests._uat import numero, serie
from tests.test_vinculacion_previa_pg import cliente, entorno, url_bd  # noqa: F401

pytestmark = [
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL"),
    pytest.mark.asyncio,
]


async def _bloque(entorno, *numeros):
    async with entorno.banco.fabrica() as s:
        sid = await serie(s, "Capitana", 2016)
        for n, falta in numeros:
            await numero(s, sid, n, falta=falta)
        await s.commit()
    async with cliente() as c:
        html = (await c.get(f"/ui/series/{sid}")).text
    trozos = html.split('<h2 id="tomos-especiales">')
    return trozos[1].split("</section>")[0] if len(trozos) > 1 else ""


async def test_u46_c01_una_grapa_desaparecida_no_es_un_especial(entorno):
    assert await _bloque(entorno, ("1", False), ("2", True), ("3", False)) == ""


async def test_u46_c02_un_numero_con_letra_sigue_aunque_falte(entorno):
    bloque = await _bloque(entorno, ("1", False), ("2a", True))
    assert "#2a" in bloque
