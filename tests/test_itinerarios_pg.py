# ruff: noqa: E501, F401, F811
"""BL-ITIN1: obras de la biblioteca y lista guardada sobre PostgreSQL real."""
from __future__ import annotations

import os
from uuid import uuid4

import pytest

from tests.test_actividad_pg import _archivo, _issue, _serie
from tests.test_asociar_fuente_b_pg import url_bd  # noqa: F401
from tests.test_vinculacion_previa_pg import cliente, entorno  # noqa: F401
from zascarr.models import StoryArc, StoryArcIssue
from zascarr.services import itinerarios, listas_lectura

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL")


@pytest.mark.asyncio
async def test_obras_lagunas_y_lista(entorno):
    async with entorno.banco.fabrica() as s:
        sid = await _serie(s, "Batman")
        i10 = await _issue(s, sid, "10")
        i2 = await _issue(s, sid, "2")
        falta = await _issue(s, sid, "3")
        await _archivo(s, i10, "10.cbz")
        await _archivo(s, i2, "2.cbz")
        saga = uuid4()
        s.add(StoryArc(id=saga, title="Búhos"))
        await s.flush()
        s.add(StoryArcIssue(story_arc_id=saga, issue_id=i10, reading_order=1))
        s.add(StoryArcIssue(story_arc_id=saga, issue_id=falta, reading_order=2))
        guia = uuid4()
        s.add(StoryArc(id=guia, title="De una guía", metadata_={"origen": "continuity_guide"}))
        guia2 = uuid4()
        s.add(StoryArc(id=guia2, title="De otra guía", metadata_={"origen": "reading_orders"}))
        sin_archivo = await _serie(s, "Sin archivo")
        i_sin = await _issue(s, sin_archivo, "1")
        saga_sin_archivo = uuid4()
        s.add(StoryArc(id=saga_sin_archivo, title="Saga sin archivo"))
        await s.flush()
        s.add(StoryArcIssue(story_arc_id=guia, issue_id=i2, reading_order=1))
        s.add(StoryArcIssue(story_arc_id=guia2, issue_id=i2, reading_order=1))
        s.add(StoryArcIssue(story_arc_id=saga_sin_archivo, issue_id=i_sin, reading_order=1))
        await s.commit()
    async with entorno.banco.fabrica() as s:
        assert {(o.tipo, o.titulo) for o in await itinerarios.obras(s)} == {("serie", "Batman"), ("saga", "Búhos")}
        assert await itinerarios.lagunas(s, saga) == ("Batman #3",)
        lista = await itinerarios.guardar_lista(s, "Ruta", [f"saga:{saga}", f"serie:{sid}", "serie:basura", f"serie:{uuid4()}"])
        await s.commit()
    async with entorno.banco.fabrica() as s:
        detalle = await listas_lectura.detalle(s, lista)
        assert [i.numero for i in detalle["items"]] == ["10", "2"]
        assert await itinerarios.guardar_lista(s, "Vacía", []) is None


@pytest.mark.asyncio
async def test_la_lista_tiene_tope_de_500(entorno):
    async with entorno.banco.fabrica() as s:
        sid = await _serie(s, "Serie larga")
        for n in range(501):
            iid = await _issue(s, sid, str(n))
            await _archivo(s, iid, f"{n}.cbz")
        await s.commit()
    async with entorno.banco.fabrica() as s:
        lista = await itinerarios.guardar_lista(s, "Larga", [f"serie:{sid}"])
        await s.commit()
    assert lista is not None
    async with entorno.banco.fabrica() as s:
        detalle = await listas_lectura.detalle(s, lista)
    assert len(detalle["items"]) == itinerarios.MAXIMO_LISTA == 500
