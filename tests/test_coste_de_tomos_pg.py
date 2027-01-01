# ruff: noqa: F401, F811
"""#1729: lo que recopilan los tomos se cuenta de una pasada, sin repetirlo por serie ni por número.

No mide tiempos, que dependen de la carga del equipo. Ejecuta las pantallas de verdad, recoge sus
consultas y mira el plan de PostgreSQL. La primera versión de BL-COMP1 contaba serie a serie: su
coste estimado activaba el JIT y el filtro de la Biblioteca tardaba 7,5 s.
"""
from __future__ import annotations

import os

import pytest
from sqlalchemy import event, select, text

from tests.test_asociar_fuente_b_pg import url_bd
from tests.test_vinculacion_previa_pg import entorno
from zascarr.models import Issue
from zascarr.services.arcos import listar_arcos
from zascarr.services.lector import lecturas_por_numero
from zascarr.services.series import SeriesService, numeros_poseidos_por_serie

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL")

SERIES, NUMEROS = 300, 16
#: `jit_above_cost` de fábrica: por encima, PostgreSQL compila la consulta antes de ejecutarla.
COSTE_QUE_ACTIVA_EL_JIT = 100_000
DATOS = (
    f"""insert into series(id, title, tradition, total_issues, metadata_source)
        select gen_random_uuid(), 'S' || g, 'american', 25, 'comic_vine'
        from generate_series(1, {SERIES}) g""",
    f"""insert into issues(id, series_id, issue_number, format, metadata)
        select gen_random_uuid(), s.id, n::text, 'single_issue', '{{}}'
        from series s, generate_series(1, {NUMEROS}) n""",
    """insert into issues(id, series_id, title, format, metadata)
       select gen_random_uuid(), id, 'Tomo', 'trade_paperback', '{}' from series""",
    """insert into files(id, issue_id, file_path, file_name, file_format, metadata, is_missing)
       select gen_random_uuid(), id, id::text, 'x', 'cbz',
              case when title = 'Tomo' then '{"numeros_cubiertos": ["1", "2", "13"]}'::jsonb
                   else '{}'::jsonb end, false
       from issues where title = 'Tomo' or issue_number::int <= 12""",
    """insert into story_arcs(id, title)
       select gen_random_uuid(), 'A' || g from generate_series(1, 20) g""",
    """insert into story_arc_issues(story_arc_id, issue_id, reading_order)
       select a.id, i.id, row_number() over () from story_arcs a, issues i
       where i.issue_number = '13'""",
    """insert into reading_progress(id, issue_id, status, current_page)
       select gen_random_uuid(), id, 'completed', 1 from issues where title = 'Tomo'""",
)


def _nodos(plan: dict):
    yield plan
    for hijo in plan.get("Plans", []):
        yield from _nodos(hijo)


@pytest.mark.asyncio
async def test_los_tomos_se_cuentan_de_una_pasada(entorno):
    async with entorno.banco.fabrica() as s:
        for sentencia in DATOS:
            await s.execute(text(sentencia))
        await s.commit()
        await s.execute(text("analyze"))
        await s.commit()
        # Cada archivo una vez y, en las sagas, una vez por cada número que contienen.
        tope = (await s.execute(text(
            "select (select count(*) from files) + (select count(*) from story_arc_issues)"
        ))).scalar_one()
        ids = (await s.execute(
            select(Issue.id).where(Issue.issue_number == "13"))).scalars().all()
        biblioteca = SeriesService(s)
        pantallas = {
            "filtro «faltan»": lambda: biblioteca.list_series_paginado(
                page=1, page_size=24, coleccion="faltan"),
            "Biblioteca": lambda: biblioteca.list_series_paginado(page=1, page_size=24),
            "Inicio": lambda: numeros_poseidos_por_serie(s),
            "sagas": lambda: listar_arcos(s),
            "una saga larga": lambda: lecturas_por_numero(s, ids),
        }
        conexion = await s.connection()
        for pantalla, abrir in pantallas.items():
            vistas: list[tuple] = []

            def _apunta(_c, _cur, sentencia, parametros, *_resto, vistas=vistas):
                vistas.append((sentencia, parametros))

            event.listen(conexion.sync_connection, "before_cursor_execute", _apunta)
            try:
                await abrir()
            finally:
                event.remove(conexion.sync_connection, "before_cursor_execute", _apunta)
            con_tomos = [v for v in vistas if "jsonb_array_elements_text" in v[0]]
            assert con_tomos, f"{pantalla}: ya no consulta los tomos; revisa esta prueba"
            for sentencia, parametros in con_tomos:
                explicado = (await conexion.exec_driver_sql(
                    "EXPLAIN (ANALYZE, TIMING OFF, FORMAT JSON) " + sentencia,
                    parametros)).scalar_one()[0]
                coste = explicado["Plan"]["Total Cost"]
                assert coste < COSTE_QUE_ACTIVA_EL_JIT and "JIT" not in explicado, (pantalla, coste)
                listas = [n["Actual Loops"] for n in _nodos(explicado["Plan"])
                          if n.get("Function Name") == "jsonb_array_elements_text"]
                # Repetido por serie serían 300 veces los archivos.
                assert listas and max(listas) <= tope, (pantalla, listas)
