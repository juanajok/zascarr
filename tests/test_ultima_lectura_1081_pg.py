# ruff: noqa: F811
"""#1081: orden por última lectura real (MAX(last_read_at)), NULL al final."""
from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from tests.test_asociar_fuente_b_pg import url_bd  # noqa: F401
from tests.test_vinculacion_previa_pg import cliente, entorno  # noqa: F401
from zascarr.models import (
    File,
    FileFormat,
    Issue,
    ReadingGoal,
    ReadingProgress,
    ReadingStatus,
    Series,
)
from zascarr.services.series import SeriesService

pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="requiere TEST_DATABASE_URL")


async def _serie(s, titulo):
    sid = uuid4()
    s.add(Series(id=sid, title=titulo))
    iid = uuid4()
    s.add(Issue(id=iid, series_id=sid, issue_number="1", volume=1))
    s.add(File(id=uuid4(), issue_id=iid, file_path=f"/tmp/{iid}.cbz",
               file_name="1.cbz", file_format=FileFormat.CBZ, metadata_={},
               is_missing=False))
    await s.flush()
    return sid, iid


@pytest.mark.asyncio
async def test_orden_por_ultima_lectura_y_nulls_al_final(entorno):
    async with entorno.banco.fabrica() as s:
        _, i_a = await _serie(s, "Antigua")
        _, i_b = await _serie(s, "Reciente")
        await _serie(s, "Sin lectura")
        s.add_all([
            ReadingProgress(id=uuid4(), issue_id=i_a, status=ReadingStatus.COMPLETED,
                            last_read_at=datetime(2024, 1, 1, tzinfo=UTC)),
            ReadingProgress(id=uuid4(), issue_id=i_b, status=ReadingStatus.READING,
                            last_read_at=datetime(2025, 1, 1, tzinfo=UTC)),
        ])
        await s.commit()
    async with entorno.banco.fabrica() as s:
        items, total, _ = await SeriesService(s).list_series_paginado(
            orden="leido_ultimo", page_size=10)
        antes = len(s.sentencias) if hasattr(s, "sentencias") else None
    assert total == 3
    assert [x.title for x in items] == ["Reciente", "Antigua", "Sin lectura"]
    assert antes is None or antes <= 2


@pytest.mark.asyncio
async def test_la_tarjeta_distingue_lectura_en_curso_de_terminados(entorno):
    async with entorno.banco.fabrica() as s:
        _, i_curso = await _serie(s, "Con curso")
        _, i_hecho = await _serie(s, "Terminada")
        s.add_all([
            ReadingProgress(id=uuid4(), issue_id=i_curso, status=ReadingStatus.READING),
            ReadingProgress(id=uuid4(), issue_id=i_hecho, status=ReadingStatus.COMPLETED),
        ])
        await s.commit()
    async with entorno.banco.fabrica() as s:
        items, _, _ = await SeriesService(s).list_series_paginado(page_size=10)
    by_title = {x.title: x for x in items}
    assert by_title["Con curso"].lectura_en_curso is True
    assert by_title["Con curso"].lectura_leidos == 0
    assert by_title["Terminada"].lectura_en_curso is False
    assert by_title["Terminada"].lectura_leidos == 1


@pytest.mark.asyncio
async def test_biblioteca_cuenta_los_numeros_que_hay_en_casa(entorno):
    """U30: la Biblioteca no presenta el total de la fuente como algo que tienes."""
    sid = uuid4()
    ids = [uuid4() for _ in range(4)]
    async with entorno.banco.fabrica() as s:
        s.add(Series(id=sid, title="Cuatro números", total_issues=4))
        for numero, iid in enumerate(ids, start=1):
            s.add(Issue(id=iid, series_id=sid, issue_number=str(numero), volume=1))
            if numero <= 3:
                s.add(File(
                    id=uuid4(), issue_id=iid,
                    file_path=f"/tmp/{iid}.cbz", file_name=f"{numero}.cbz",
                    file_format=FileFormat.CBZ, metadata_={}, is_missing=False,
                ))
        await s.flush()
        s.add(ReadingProgress(
            id=uuid4(), issue_id=ids[0], status=ReadingStatus.READING, current_page=3,
        ))
        s.add(ReadingGoal(id=uuid4(), series_id=sid))
        await s.commit()

    async with cliente() as c:
        lista = await c.get("/ui/biblioteca?vista=lista")
        tarjetas = await c.get("/ui/biblioteca")
        inicio = await c.get("/ui/")

    assert lista.status_code == tarjetas.status_code == inicio.status_code == 200
    assert '<td data-label="Números (fuente)">4</td>' in lista.text
    assert '<td data-label="En tu biblioteca">3</td>' in lista.text
    assert "0 de 3 terminados" in tarjetas.text
    assert "0 de 4 terminados" not in tarjetas.text
    assert "0 de 3 terminados" in inicio.text
    assert "0 de 4 terminados" not in inicio.text

    async with entorno.banco.fabrica() as s:
        items, _, _ = await SeriesService(s).list_series_paginado(page_size=10)
    assert items[0].lectura_total == 3
