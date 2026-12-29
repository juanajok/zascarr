"""U36: la Biblioteca filtra por el género que ya muestra la ficha."""
from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import select

from tests.test_asociar_fuente_b_pg import url_bd  # noqa: F401
from tests.test_vinculacion_previa_pg import cliente, entorno  # noqa: F401
from zascarr.models import (
    ComicTradition,
    File,
    FileFormat,
    Genre,
    Issue,
    Series,
    series_genres,
)

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"),
    reason="requiere TEST_DATABASE_URL (Postgres real)",
)


async def _serie_con_genero(s, titulo: str, genero: str, numero: str):
    fila = (await s.execute(select(Genre).where(Genre.name == genero))).scalar_one_or_none()
    if fila is None:
        fila = Genre(id=uuid4(), name=genero)
        s.add(fila)
        await s.flush()
    serie = Series(id=uuid4(), title=titulo, tradition=ComicTradition.AMERICAN,
                   total_issues=1)
    s.add(serie)
    await s.flush()
    issue = Issue(id=uuid4(), series_id=serie.id, issue_number=numero, volume=1)
    s.add(issue)
    await s.flush()
    s.add(File(id=uuid4(), issue_id=issue.id, file_path=f"/tmp/{uuid4()}.cbz",
               file_name=f"{numero}.cbz", file_format=FileFormat.CBZ,
               metadata_={}, is_missing=False))
    await s.execute(series_genres.insert().values(
        series_id=serie.id, genre_id=fila.id))
    await s.flush()


@pytest.mark.asyncio
async def test_filtra_por_genero_y_combina_con_la_busqueda(entorno):
    async with entorno.banco.fabrica() as s:
        await _serie_con_genero(s, "Ciencia ficción: Las estrellas", "Ciencia ficción", "1")
        await _serie_con_genero(s, "Misterio: La sombra", "Misterio", "2")
        await s.commit()

    async with cliente() as c:
        r = await c.get("/ui/biblioteca?genero=ciencia+ficcion")
        combinada = await c.get("/ui/biblioteca?genero=ciencia+ficcion&q=estrellas")

    assert r.status_code == 200
    assert "Ciencia ficción: Las estrellas" in r.text
    assert "Misterio: La sombra" not in r.text
    assert '<label for="f-genero">Género</label>' in r.text
    assert 'name="genero"' in r.text and 'value="ciencia ficcion"' in r.text
    assert "Género: ciencia ficcion" in r.text
    assert "Quitar filtro: Género: ciencia ficcion" in r.text

    assert combinada.status_code == 200
    assert "Ciencia ficción: Las estrellas" in combinada.text
    assert "Misterio: La sombra" not in combinada.text
    assert "Búsqueda: «estrellas»" in combinada.text


@pytest.mark.asyncio
async def test_un_genero_sin_tilde_encuentra_el_nombre_con_tilde(entorno):
    async with entorno.banco.fabrica() as s:
        await _serie_con_genero(s, "Ciencia ficción: Las estrellas", "Ciencia ficción", "1")
        await s.commit()

    async with cliente() as c:
        r = await c.get("/ui/biblioteca?genero=CIENCIA+FICCION")

    assert r.status_code == 200
    assert "Ciencia ficción: Las estrellas" in r.text
    assert 'value="CIENCIA FICCION"' in r.text
    assert "Género: CIENCIA FICCION" in r.text
