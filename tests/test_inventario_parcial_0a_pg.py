# ruff: noqa: E501
"""BL-PARC0A C34 sobre Postgres real: el informe coincide con el del núcleo puro y no se modifica `files`.

Se salta sin `TEST_DATABASE_URL`.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest
from sqlalchemy import text

from tests._pg import url_asyncpg
from tests.test_vinculacion_previa_pg import entorno, url_bd  # noqa: F401  (fixtures compartidas)
from zascarr.core.inventario_parcial import Parametros, inventariar

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [pytest.mark.asyncio,
              pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")]

RUTA_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "medicion" / "contenido_parcial_0a.py"


def _script():
    spec = importlib.util.spec_from_file_location("contenido_parcial_0a_pg", RUTA_SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["contenido_parcial_0a_pg"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


async def test_0a_con_postgres_real_coincide_y_no_escribe(entorno, url_bd):  # noqa: F811
    from tests.test_vinculacion_previa_pg import archivos

    await archivos(entorno, "Alfa 1.cbz", "Alfa 2.cbz", "Alfa 2b.cbz", "Alfa 3a.cbz", "Beta 7.cbz",
                   en_disco=False, sha256_hash="a" * 64)
    await archivos(entorno, "Gamma 1.cbz", "Gamma 1.cbr", en_disco=False, carpeta="Comics/Gamma", is_missing=True)

    async def instantanea() -> list[tuple]:
        async with entorno.banco.fabrica() as s:
            return [tuple(r) for r in (await s.execute(text("SELECT * FROM files ORDER BY id"))).all()]

    antes = await instantanea()
    registros = await _script().leer_registros(url_asyncpg(url_bd))
    assert await instantanea() == antes
    assert len(registros) == 7 and sum(r.ausente for r in registros) == 2
    desde_bd = inventariar(registros, Parametros(), con_marco=True)
    puro = inventariar(list(reversed(registros)), Parametros(), con_marco=True)
    assert desde_bd.informe["huella_resultados"] == puro.informe["huella_resultados"]
    assert desde_bd.informe["resultados"]["grupos"]["g_plano_y_sufijo"] == 1
    assert desde_bd.informe["encabezado"]["poblacion"]["ausentes"] == 2
