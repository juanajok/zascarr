"""U61: el código `CVDB…` del ComicInfo no se guarda como género ni etiqueta.

Especificación: `docs/design/especificacion-U61-codigo-como-genero.md`.
"""
from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests._pg import alembic, bd_efimera, url_asyncpg
from zascarr.core.importer_triage import parse_comic_info
from zascarr.models import Genre, Series, series_genres
from zascarr.services.etiquetas_comicinfo import aplicar_comicinfo

URL = os.environ.get("TEST_DATABASE_URL")
pg = pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")


def _leer(campo: str, valor: str):
    return parse_comic_info(f"<ComicInfo><{campo}>{valor}</{campo}></ComicInfo>".encode())


@pytest.mark.parametrize("codigo", ["CVDB45955", "cvdb45955", "[CVDB45955]"])
def test_c01_el_codigo_no_es_un_genero_y_se_avisa(codigo):
    info = _leer("Genre", f"Terror, {codigo}, Drama")
    assert info.genres == ["Terror", "Drama"]
    assert any("<Genre>" in aviso and "Comic Vine" in aviso for aviso in info.warnings)


def test_c02_el_codigo_no_es_una_etiqueta_y_se_avisa():
    info = _leer("Tags", "oscuro, CVDB45955")
    assert info.tags == ["oscuro"]
    assert any("<Tags>" in aviso and "Comic Vine" in aviso for aviso in info.warnings)


@pytest.mark.parametrize("valor", ["CVDB", "CVDB45955 Terror", "XCVDB45955", "1984"])
def test_c03_solo_se_descarta_el_codigo_entero(valor):
    info = _leer("Genre", valor)
    assert info.genres == [valor]
    assert info.warnings == []


@pg
@pytest.mark.asyncio
async def test_c04_c05_actualizar_quita_los_codigos_guardados_y_deja_lo_demas():
    async with bd_efimera(URL) as url:
        alembic(url, "upgrade", "0058")
        motor = create_async_engine(url_asyncpg(url), poolclass=NullPool)
        fab = async_sessionmaker(motor, expire_on_commit=False)
        try:
            async with fab() as s:
                jsa, otra = Series(id=uuid4(), title="JSA"), Series(id=uuid4(), title="Otra")
                generos = {n: Genre(id=uuid4(), name=n) for n in (
                    "CVDB45955", "[cvdb7]", "CVDB", "CVDB45955 Terror", "Prueba U61")}
                s.add_all([jsa, otra, *generos.values()])
                await s.flush()
                await s.execute(series_genres.insert().values([
                    {"series_id": jsa.id, "genre_id": generos["CVDB45955"].id},
                    {"series_id": otra.id, "genre_id": generos["[cvdb7]"].id},
                    {"series_id": otra.id, "genre_id": generos["Prueba U61"].id},
                ]))
                await s.commit()
                antes = set((await s.scalars(select(Genre.name))).all())

            alembic(url, "upgrade", "0059")

            async with fab() as s:
                assert set((await s.scalars(select(Genre.name))).all()) == (
                    antes - {"CVDB45955", "[cvdb7]"})
                vinculos = (await s.execute(
                    select(Series.title, Genre.name)
                    .join(series_genres, series_genres.c.series_id == Series.id)
                    .join(Genre, Genre.id == series_genres.c.genre_id))).all()
                assert [tuple(v) for v in vinculos] == [("Otra", "Prueba U61")]
                assert await s.scalar(text("SELECT count(*) FROM series")) == 2

                # C05: sin el código, «JSA» vuelve a aceptar géneros.
                r = await aplicar_comicinfo(s, jsa.id, tags=[], genres=["Prueba U61"])
                assert r.generos == 1
        finally:
            await motor.dispose()
