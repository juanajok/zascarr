"""U36/U43: la Biblioteca filtra por el género que ya muestra la ficha."""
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


async def _serie_con_genero(s, titulo: str, genero: str, numero: str, *,
                             name_es: str | None = None):
    fila = (await s.execute(select(Genre).where(Genre.name == genero))).scalar_one_or_none()
    if fila is None:
        fila = Genre(id=uuid4(), name=genero, name_es=name_es)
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
    return serie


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


@pytest.mark.asyncio
async def test_ciencia_ficcion_y_terror_por_sus_alias(entorno):
    """U43: se filtra por la etiqueta española aunque la fuente diga Sci-Fi u horror."""
    from sqlalchemy import func

    from zascarr.models import Genre

    async with entorno.banco.fabrica() as s:
        await _serie_con_genero(s, "AKIRA", "Sci-Fi", "1")
        await _serie_con_genero(s, "Noche de terror", "horror", "2")
        await s.commit()
        generos_antes = (await s.execute(select(func.count()).select_from(Genre))).scalar_one()

    async with cliente() as c:
        ciencia = await c.get("/ui/biblioteca?genero=ciencia+ficcion")
        fuente = await c.get("/ui/biblioteca?genero=sci_fi")
        terror = await c.get("/ui/biblioteca?genero=terror")
        misterio = await c.get("/ui/biblioteca?genero=misterio")

    assert "AKIRA" in ciencia.text and "Noche de terror" not in ciencia.text
    assert "AKIRA" in fuente.text
    assert "Noche de terror" in terror.text and "AKIRA" not in terror.text
    assert "AKIRA" not in misterio.text and "Noche de terror" not in misterio.text

    async with entorno.banco.fabrica() as s:
        generos_despues = (await s.execute(select(func.count()).select_from(Genre))).scalar_one()
    assert generos_despues == generos_antes


@pytest.mark.asyncio
async def test_ficha_muestra_la_etiqueta_espaniola(entorno):
    """U43: la ficha también usa el mapa compartido, no el nombre crudo de la fuente."""
    async with entorno.banco.fabrica() as s:
        serie = await _serie_con_genero(s, "AKIRA", "Sci-Fi", "1")
        await s.commit()

    async with cliente() as c:
        ficha = await c.get(f"/ui/series/{serie.id}")

    assert ficha.status_code == 200
    assert "Ciencia ficción" in ficha.text
    assert "Sci-Fi" not in ficha.text
