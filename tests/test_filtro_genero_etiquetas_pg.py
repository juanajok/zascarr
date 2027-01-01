"""U62: el filtro «Género» encuentra también las series etiquetadas con ese género.

Especificación: `docs/design/especificacion-U62-genero-en-etiquetas.md`.
"""
from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from tests.test_asociar_fuente_b_pg import url_bd  # noqa: F401
from tests.test_vinculacion_previa_pg import cliente, entorno  # noqa: F401
from zascarr.models import (
    File,
    FileFormat,
    Genre,
    Issue,
    Series,
    Tag,
    series_genres,
    series_tags,
)
from zascarr.services.series import SeriesService

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"),
    reason="requiere TEST_DATABASE_URL (Postgres real)",
)


async def _serie(s, titulo: str, *etiquetas: str, oculta: bool = False) -> Series:
    serie = Series(id=uuid4(), title=titulo)
    s.add(serie)
    await s.flush()
    for nombre in etiquetas:
        tag = (await s.execute(select(Tag).where(
            func.lower(Tag.name) == nombre.lower()))).scalar_one_or_none()
        if tag is None:
            tag = Tag(id=uuid4(), name=nombre)
            s.add(tag)
            await s.flush()
        await s.execute(series_tags.insert().values(
            series_id=serie.id, tag_id=tag.id, source="manual", oculta=oculta))
    return serie


async def _titulos(s, genero: str, **filtros) -> list[str]:
    series, total = await SeriesService(s).list_series(genre=genero, **filtros)
    assert total == len(series)
    return sorted(serie.title for serie in series)


@pytest.mark.asyncio
async def test_c01_una_etiqueta_que_es_el_genero_basta(entorno):
    async with entorno.banco.fabrica() as s:
        serie = await _serie(s, "La sombra U62", "misterio", "política")
        issue = Issue(id=uuid4(), series_id=serie.id, issue_number="1", volume=1)
        s.add(issue)
        await s.flush()
        s.add(File(id=uuid4(), issue_id=issue.id, file_path=f"/tmp/{uuid4()}.cbz",
                   file_name="1.cbz", file_format=FileFormat.CBZ, metadata_={}, is_missing=False))
        await _serie(s, "Sin nada U62")
        await s.commit()

    async with cliente() as c:
        r = await c.get("/ui/biblioteca?genero=Misterio")

    assert r.status_code == 200
    assert "La sombra U62" in r.text and "Sin nada U62" not in r.text
    async with entorno.banco.fabrica() as s:
        assert await _titulos(s, "Misterio") == ["La sombra U62"]


@pytest.mark.parametrize(("etiqueta", "buscado"), [
    ("horror", "Terror"), ("ciencia ficción", "sci-fi"), ("Ciencia Ficción", "ciencia ficcion"),
    ("western", "WESTERN"), ("bélico", "belico"),
])
@pytest.mark.asyncio
async def test_c02_valen_los_equivalentes_y_las_etiquetas_propias(entorno, etiqueta, buscado):
    async with entorno.banco.fabrica() as s:
        await _serie(s, "Buscada U62", etiqueta)
        await _serie(s, "Ajena U62", "costumbrista")
        await s.commit()
        assert await _titulos(s, buscado) == ["Buscada U62"]


@pytest.mark.asyncio
async def test_c03_la_etiqueta_cuenta_entera(entorno):
    async with entorno.banco.fabrica() as s:
        await _serie(s, "Puños U62", "artes marciales")
        await _serie(s, "Negra U62", "comedia negra")
        await s.commit()
        assert await _titulos(s, "arte") == []
        assert await _titulos(s, "humor") == []


@pytest.mark.asyncio
async def test_c04_una_etiqueta_oculta_no_cuenta(entorno):
    async with entorno.banco.fabrica() as s:
        await _serie(s, "Oculta U62", "terror", oculta=True)
        await s.commit()
        assert await _titulos(s, "Terror") == []


@pytest.mark.asyncio
async def test_c05_sale_una_vez_y_se_combina(entorno):
    async with entorno.banco.fabrica() as s:
        doble = await _serie(s, "Doble U62", "terror", "horror")
        await _serie(s, "Otra U62", "terror")
        genero = (await s.scalars(select(Genre).where(Genre.name == "horror"))).first()
        if genero is None:
            genero = Genre(id=uuid4(), name="horror")
            s.add(genero)
            await s.flush()
        await s.execute(series_genres.insert().values(series_id=doble.id, genre_id=genero.id))
        await s.commit()
        assert await _titulos(s, "Terror") == ["Doble U62", "Otra U62"]
        assert await _titulos(s, "Terror", search="doble") == ["Doble U62"]


@pytest.mark.asyncio
async def test_c06_filtrar_no_cambia_generos_ni_etiquetas(entorno):
    async with entorno.banco.fabrica() as s:
        await _serie(s, "La sombra U62", "misterio")
        await s.commit()
        async def cuentas():
            return [await s.scalar(select(func.count()).select_from(t))
                    for t in (Genre, Tag, series_genres, series_tags)]
        antes = await cuentas()
        assert await _titulos(s, "Misterio") == ["La sombra U62"]
        assert await cuentas() == antes
