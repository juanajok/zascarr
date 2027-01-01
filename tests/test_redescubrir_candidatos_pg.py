# ruff: noqa: E501, F401, F811
"""BL-REDESC1: la consulta de candidatos sobre PostgreSQL real."""
from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from tests.test_actividad_pg import _archivo, _issue, _serie
from tests.test_asociar_fuente_b_pg import url_bd  # noqa: F401
from tests.test_vinculacion_previa_pg import cliente, entorno  # noqa: F401
from zascarr.models import ReadingProgress, ReadingStatus
from zascarr.services import redescubrir

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL")


@pytest.mark.asyncio
async def test_candidatos_cuentan_lecturas_y_omiten_series_sin_archivo(entorno):
    cuando = datetime(2025, 1, 2, tzinfo=UTC)
    async with entorno.banco.fabrica() as s:
        sid = await _serie(s, "Thorgal")
        i1 = await _issue(s, sid, "1")
        i2 = await _issue(s, sid, "2")
        await _issue(s, sid, "3")  # sin archivo: no cuenta
        await _archivo(s, i1, "1.cbz")
        await _archivo(s, i1, "1-bis.cbz")  # dos copias del mismo número
        await _archivo(s, i2, "2.cbz")
        s.add(ReadingProgress(id=uuid4(), issue_id=i1, status=ReadingStatus.COMPLETED,
                              completed_at=cuando, last_read_at=cuando))
        vacia = await _serie(s, "Sin archivos")
        await _issue(s, vacia, "1")
        await s.commit()
    async with entorno.banco.fabrica() as s:
        candidatos = await redescubrir.candidatos(s)
        recientes = await redescubrir.leidos_ultimamente(s)
    assert [(c.titulo, c.numeros, c.leidos, c.leyendo) for c in candidatos] == [("Thorgal", 2, 1, 0)]
    assert candidatos[0].ultima == cuando and candidatos[0].editorial is None
    assert recientes == ["Thorgal"]
