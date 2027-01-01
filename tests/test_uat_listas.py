# ruff: noqa: F811
"""U50 y U51: borrar una lista pide confirmación; la lista empieza por leer."""
from __future__ import annotations

import os

import pytest

from tests._uat import numero, serie
from tests.test_vinculacion_previa_pg import cliente, entorno, url_bd  # noqa: F401

from uuid import uuid4

from zascarr.models import ReadingList, ReadingStatus
from zascarr.services import listas_lectura

pytestmark = [
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL"),
    pytest.mark.asyncio,
]


LEIDO = ReadingStatus.COMPLETED


async def _lista(entorno, *numeros):
    """`numeros`: (estado, con_archivo). Devuelve el id de la lista y los de los números."""
    async with entorno.banco.fabrica() as s:
        sid = await serie(s, "Faro", 1999)
        lid = (await listas_lectura.crear(s, "Verano azul")).id
        ids = []
        for i, (estado, archivo) in enumerate(numeros, 1):
            ruta = entorno.lib / f"{i}.cbz"
            ruta.write_bytes(b"x")
            ids.append(await numero(s, sid, str(i), estado=estado, archivo=archivo,
                                    ruta=str(ruta)))
            await listas_lectura.anadir(s, lid, ids[-1])
        await s.commit()
    return lid, ids


async def _ver(ruta):
    async with cliente() as c:
        return await c.get(ruta)


async def test_u50_c01_borrar_abre_una_confirmacion(entorno):
    lid, _ = await _lista(entorno, (None, True), (None, True))
    html = (await _ver(f"/ui/listas/{lid}")).text
    assert f'href="/ui/listas/{lid}/borrar"' in html
    assert f'action="/ui/listas/{lid}/borrar"' not in html
    r = await _ver(f"/ui/listas/{lid}/borrar")
    assert r.status_code == 200 and "Verano azul" in r.text and "2 números" in r.text
    assert "No se borra ningún tebeo" in r.text


async def test_u50_c02_solo_el_si_la_borra(entorno):
    lid, _ = await _lista(entorno, (None, True))
    html = (await _ver(f"/ui/listas/{lid}/borrar")).text
    assert "Sí, borrar la lista" in html and "Volver sin borrar" in html
    async with entorno.banco.fabrica() as s:
        assert await s.get(ReadingList, lid) is not None
    async with cliente() as c:
        assert (await c.post(f"/ui/listas/{lid}/borrar")).status_code == 303
    async with entorno.banco.fabrica() as s:
        assert await s.get(ReadingList, lid) is None


async def test_u50_c03_una_lista_que_no_existe(entorno):
    r = await _ver(f"/ui/listas/{uuid4()}/borrar")
    assert r.status_code == 404 and "La lista ya no existe" in r.text


async def test_u51_c01_continua_por_el_primero_sin_leer_con_archivo(entorno):
    lid, _ = await _lista(entorno, (LEIDO, True), (None, False), (None, True))
    html = (await _ver(f"/ui/listas/{lid}")).text
    principal = html.split('class="btn primary"')[1].split("</p>")[0]
    assert "Continuar la lista" in principal and "Faro" in principal and "#3" in principal
    assert f"?lista={lid}" in principal


async def test_u51_c01_empieza_si_no_hay_ninguno_leido(entorno):
    lid, _ = await _lista(entorno, (None, True))
    assert "Empezar la lista" in (await _ver(f"/ui/listas/{lid}")).text


async def test_u51_c02_terminada_no_tiene_principal(entorno):
    lid, _ = await _lista(entorno, (LEIDO, True))
    assert 'class="btn primary"' not in (await _ver(f"/ui/listas/{lid}")).text


async def test_u51_c03_los_numeros_van_antes_y_el_formulario_plegado(entorno):
    lid, _ = await _lista(entorno, (None, True))
    html = (await _ver(f"/ui/listas/{lid}")).text
    assert html.index("lista-items") < html.index('name="description"')
    assert '<details class="lista-editar">' in html
    async with cliente() as c:
        r = await c.post(f"/ui/listas/{lid}/editar", data={"name": " "})
    assert r.status_code == 400 and '<details class="lista-editar" open>' in r.text


async def test_u51_c04_cada_numero_lleva_el_anio_de_su_serie(entorno):
    lid, _ = await _lista(entorno, (None, True))
    assert "Faro (1999) #1" in (await _ver(f"/ui/listas/{lid}")).text
