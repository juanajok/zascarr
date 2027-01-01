# ruff: noqa: F401, F811
"""BL-COMP1: decir y corregir qué números recopila un tomo, sobre PostgreSQL real."""
from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import select

from tests.test_asociar_fuente_b_pg import url_bd
from tests.test_vinculacion_previa_pg import cliente, entorno
from zascarr.models import (
    File,
    FileFormat,
    Issue,
    IssueFormat,
    ReadingProgress,
    ReadingStatus,
    Series,
    StoryArc,
    StoryArcIssue,
)
from zascarr.services import tomos
from zascarr.services.especiales import EspecialSinNumeroError
from zascarr.services.series import (
    condicion_estado_coleccion,
    numeros_poseidos,
    numeros_poseidos_por_serie,
)

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL")


async def _serie(s, total=6):
    sid = uuid4()
    s.add(Series(id=sid, title=f"Faros {sid.hex[:6]}", total_issues=total,
                 metadata_source="comic_vine"))
    await s.flush()
    return sid


async def _publicacion(s, sid, numero=None, formato=IssueFormat.TRADE_PAPERBACK, archivo=True):
    iid, fid = uuid4(), uuid4()
    s.add(Issue(id=iid, series_id=sid, issue_number=numero, title="Integral", volume=9,
                format=formato, metadata_={}))
    await s.flush()
    if archivo:
        s.add(File(id=fid, issue_id=iid, file_path=f"/tmp/{fid}.cbz", file_name="x.cbz",
                   file_format=FileFormat.CBZ, metadata_={"otra": "clave"}, is_missing=False))
        await s.flush()
    return iid, fid


async def _tiene(entorno, sid):
    """El mismo conjunto por los tres caminos: ficha, todas las series y Biblioteca."""
    async with entorno.banco.fabrica() as s:
        uno = await numeros_poseidos(s, sid)
        # La Biblioteca filtra con la misma cuenta escrita en SQL.
        ids = (await s.execute(select(Series.id).where(
            Series.id == sid, condicion_estado_coleccion("faltan")))).scalars().all()
        assert bool(ids) is bool({1, 2, 3, 4, 5, 6} - uno)
        assert (await numeros_poseidos_por_serie(s)).get(sid, set()) == uno
        return uno


async def _declara(entorno, sid, iid, texto):
    async with entorno.banco.fabrica() as s:
        await tomos.declarar(s, sid, iid, texto)
        await s.commit()


async def _numeros(entorno, sid):
    async with entorno.banco.fabrica() as s:
        return sorted((await s.execute(select(Issue.issue_number).where(
            Issue.series_id == sid, Issue.issue_number.is_not(None)))).scalars().all())


@pytest.mark.asyncio
async def test_p1_guardar_ampliar_reducir_y_vaciar(entorno):
    async with entorno.banco.fabrica() as s:
        sid = await _serie(s)
        iid, fid = await _publicacion(s, sid)
        await s.commit()
    for texto, esperado in (("1-3", {1, 2, 3}), ("1-3, 5", {1, 2, 3, 5}), ("2", {2}), ("", set())):
        await _declara(entorno, sid, iid, texto)
        assert await _tiene(entorno, sid) == esperado, texto
    async with entorno.banco.fabrica() as s:
        f = await s.get(File, fid)
        assert f.metadata_ == {"otra": "clave"}
    # D-5: los números que creó el tomo y nadie ha usado se retiran con la lista.
    assert await _numeros(entorno, sid) == []


@pytest.mark.asyncio
async def test_p2_dos_tomos_que_se_solapan(entorno):
    async with entorno.banco.fabrica() as s:
        sid = await _serie(s)
        a, fa = await _publicacion(s, sid)
        b, fb = await _publicacion(s, sid)
        await s.commit()
    await _declara(entorno, sid, a, "1-3")
    await _declara(entorno, sid, b, "3-5")
    await _declara(entorno, sid, b, "5")
    assert await _tiene(entorno, sid) == {1, 2, 3, 5}
    await _declara(entorno, sid, b, "1-5")
    async with entorno.banco.fabrica() as s:
        (await s.get(File, fb)).is_missing = True
        await s.commit()
    await _declara(entorno, sid, a, "1-3")
    assert await _tiene(entorno, sid) == {1, 2, 3}


@pytest.mark.asyncio
async def test_p3_solo_cuenta_con_el_archivo_disponible(entorno):
    async with entorno.banco.fabrica() as s:
        sid = await _serie(s)
        iid, fid = await _publicacion(s, sid)
        otra = await _serie(s)
        ajeno, _ = await _publicacion(s, otra)
        await s.commit()
    await _declara(entorno, sid, iid, "1-3")

    async def cambia(**campos):
        async with entorno.banco.fabrica() as s:
            f = await s.get(File, fid)
            for k, v in campos.items():
                setattr(f, k, v)
            await s.commit()
        return await _tiene(entorno, sid)

    assert await cambia(is_missing=True) == set()
    assert await cambia(is_missing=False) == {1, 2, 3}
    assert await cambia(issue_id=ajeno) == set()
    assert await cambia(issue_id=None) == set()
    assert await cambia(issue_id=iid) == {1, 2, 3}
    async with entorno.banco.fabrica() as s:
        # El mismo criterio para lo que cuenta fila a fila (porcentaje leído).
        cubiertos = (await s.execute(select(Issue.issue_number).where(
            Issue.series_id == sid, tomos.recopilado_en_un_tomo()))).scalars().all()
        fichas = (await s.execute(select(Issue.metadata_).where(
            Issue.series_id == sid, Issue.issue_number.is_not(None)))).scalars().all()
    assert sorted(cubiertos) == ["1", "2", "3"]
    assert fichas == [{"origen": "tomo"}] * 3          # #1729: no se escribe ninguna marca


@pytest.mark.asyncio
async def test_p4_lo_que_no_se_entiende_no_cambia_nada(entorno):
    async with entorno.banco.fabrica() as s:
        sid = await _serie(s)
        iid, _ = await _publicacion(s, sid)
        await s.commit()
    await _declara(entorno, sid, iid, "1-3")
    async with cliente() as c:
        for texto in ("3-1", "uno", "1-900"):
            r = await c.post(f"/ui/series/{sid}/numero/{iid}/recopila", data={"numeros": texto})
            assert r.status_code == 303
            html = (await c.get(r.headers["location"])).text
            assert "No se ha guardado" in html, texto
    assert await _tiene(entorno, sid) == {1, 2, 3}


@pytest.mark.asyncio
async def test_p5_donde_no_se_acepta(entorno):
    async with entorno.banco.fabrica() as s:
        sid, otra = await _serie(s), await _serie(s)
        grapa, _ = await _publicacion(s, sid, "4", IssueFormat.SINGLE_ISSUE)
        vacio, _ = await _publicacion(s, sid, archivo=False)
        tomo, _ = await _publicacion(s, sid)
        for serie, numero in ((sid, grapa), (sid, vacio)):
            with pytest.raises(EspecialSinNumeroError):
                await tomos.declarar(s, serie, numero, "1")
        await s.commit()
    async with cliente() as c:
        for ruta in (f"{otra}/numero/{tomo}", f"{sid}/numero/{uuid4()}"):
            r = await c.post(f"/ui/series/{ruta}/recopila", data={"numeros": "1"})
            assert r.status_code == 404
        for numero, hay in ((grapa, False), (vacio, False), (tomo, True)):
            html = (await c.get(f"/ui/series/{sid}/numero/{numero}")).text
            assert ("Números que recopila" in html) is hay
    assert await _tiene(entorno, sid) == {4}


@pytest.mark.asyncio
async def test_p7_se_ve_en_las_fichas_y_cambia_te_faltan(entorno):
    async with entorno.banco.fabrica() as s:
        sid = await _serie(s)
        await _publicacion(s, sid, "4", IssueFormat.SINGLE_ISSUE)
        sin_numero, _ = await _publicacion(s, sid)
        con_numero, _ = await _publicacion(s, sid, "1")
        await s.commit()
    async with cliente() as c:
        assert "Te faltan (5)" in (await c.get(f"/ui/series/{sid}")).text
        r = await c.post(f"/ui/series/{sid}/numero/{sin_numero}/recopila", data={"numeros": "1,2"})
        html = (await c.get(r.headers["location"])).text
        assert "Guardado" in html and 'value="1-2"' in html
        html = (await c.get(f"/ui/series/{sid}")).text
        assert "Te faltan (3)" in html and "recopila 1-2" in html
        await c.post(f"/ui/series/{sid}/numero/{con_numero}/recopila", data={"numeros": "5,6"})
        html = (await c.get(f"/ui/series/{sid}")).text
        assert "Te faltan (1)" in html and "recopila 5-6" in html


@pytest.mark.asyncio
async def test_p6_tomo_uno_que_recopila_el_uno(entorno):
    async with entorno.banco.fabrica() as s:
        sid = await _serie(s)
        iid, fid = await _publicacion(s, sid, "1")
        (await s.get(Issue, iid)).volume = 1
        await s.commit()
    await _declara(entorno, sid, iid, "1-6")
    assert await _tiene(entorno, sid) == {1, 2, 3, 4, 5, 6}
    async with cliente() as c:
        html = (await c.get(f"/ui/series/{sid}")).text
    assert "Te faltan" not in html and "recopila 1-6" in html
    async with entorno.banco.fabrica() as s:
        (await s.get(File, fid)).is_missing = True
        await s.commit()
    assert await _tiene(entorno, sid) == set()


def test_resumen_de_rangos():
    assert tomos.en_rangos(["1", "2", "3", "7", "9", "10"]) == "1-3, 7, 9-10"
    assert tomos.en_rangos([]) == "" and tomos.en_rangos(["4"]) == "4"


@pytest.mark.asyncio
async def test_p9_solo_se_retira_la_ficha_que_nadie_ha_usado(entorno):
    async with entorno.banco.fabrica() as s:
        sid = await _serie(s, total=9)
        iid, _ = await _publicacion(s, sid)
        otro, _ = await _publicacion(s, sid)
        s.add(Issue(series_id=sid, issue_number="9", metadata_={}))      # no la creó un tomo
        await s.commit()
    await _declara(entorno, sid, iid, "1-9")
    await _declara(entorno, sid, otro, "8")
    async with entorno.banco.fabrica() as s:
        por_numero = {i.issue_number: i for i in (await s.execute(select(Issue).where(
            Issue.series_id == sid, Issue.issue_number.is_not(None)))).scalars()}
        saga = StoryArc(id=uuid4(), title="Saga")
        s.add(saga)
        await s.flush()
        s.add(StoryArcIssue(story_arc_id=saga.id, issue_id=por_numero["3"].id, reading_order=1))
        s.add(ReadingProgress(issue_id=por_numero["4"].id, status=ReadingStatus.READING))
        por_numero["5"].title = "Con título"
        por_numero["6"].metadata_ = {**por_numero["6"].metadata_, "dato": "de una fuente"}
        await s.commit()
    await _declara(entorno, sid, iid, "1")
    assert await _numeros(entorno, sid) == ["1", "3", "4", "5", "6", "8", "9"]
    assert await _tiene(entorno, sid) == {1, 8}


def test_p9_mira_todas_las_tablas_que_nombran_un_numero():
    tablas = {c.table.name for c in tomos.referencias_a_numeros()}
    assert {"files", "story_arc_issues", "reading_progress", "issue_creators",
            "issue_characters"} <= tablas


@pytest.mark.asyncio
async def test_p10_un_tomo_que_cambia_de_serie_lleva_su_lista(entorno):
    async with entorno.banco.fabrica() as s:
        sid, otra = await _serie(s), await _serie(s)
        iid, fid = await _publicacion(s, sid)
        destino, _ = await _publicacion(s, otra, archivo=False)
        s.add(Issue(series_id=otra, issue_number="2", metadata_={}))
        await s.commit()
    await _declara(entorno, sid, iid, "1-3")
    async with entorno.banco.fabrica() as s:
        (await s.get(File, fid)).issue_id = destino
        await s.commit()
        assert (await s.execute(select(Issue.series_id, Issue.issue_number).where(
            tomos.recopilado_en_un_tomo(), Issue.series_id.in_([sid, otra])))).all() == [
                (otra, "2")]
    assert await _tiene(entorno, sid) == set() and await _tiene(entorno, otra) == {1, 2, 3}
