"""F1 (#636/#272): la vista previa de organizar no escribe (Postgres real)."""
from __future__ import annotations

import hashlib
import os
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests._pg import alembic, bd_efimera, url_asyncpg
from tests._raices_pg import allowlist, sembrar_raiz
from zascarr.models import ComicTradition, File, FileFormat, Issue, Series
from zascarr.services.asignacion import previsualizar_asignacion

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="requiere TEST_DATABASE_URL (Postgres real) — ver docstring",
)


@pytest.mark.asyncio
async def test_previa_calcula_destino_y_no_escribe(tmp_path, monkeypatch):
    async with bd_efimera(TEST_DATABASE_URL) as url:
        alembic(url, "upgrade", "head")
        motor = create_async_engine(url_asyncpg(url), poolclass=NullPool)
        fab = async_sessionmaker(motor, expire_on_commit=False)
        try:
            allowlist(monkeypatch, tmp_path / "library")
            await sembrar_raiz(fab, tmp_path / "library")
            origen = tmp_path / "x.cbz"
            origen.write_bytes(b"contenido")
            async with fab() as s:
                serie = Series(id=uuid4(), title="Batman", start_year=2011,
                               tradition=ComicTradition.AMERICAN)
                f = File(id=uuid4(), file_path=str(origen), file_name="x.cbz",
                         file_format=FileFormat.CBZ)
                s.add_all([serie, f])
                await s.commit()
                previa = await previsualizar_asignacion(
                    s, tmp_path / "library", f.id, serie.id, "12")
                assert previa.estado == "ok"
                assert previa.serie == "Batman" and previa.numero == "12"
                assert previa.carpeta == "Batman (2011)"
                assert previa.nombre == "Batman #012.cbz"
                assert previa.aviso_duplicado == ""
                # No se ha creado operación ni se ha tocado el archivo.
                assert (await s.execute(
                    select(func.count()).select_from(File))).scalar_one() == 1
                from zascarr.models import AsignacionOperacion
                assert (await s.execute(
                    select(func.count()).select_from(AsignacionOperacion))).scalar_one() == 0
                assert origen.exists()
        finally:
            await motor.dispose()


@pytest.mark.asyncio
async def test_previa_avisa_si_el_archivo_es_una_copia_identica(tmp_path, monkeypatch):
    async with bd_efimera(TEST_DATABASE_URL) as url:
        alembic(url, "upgrade", "head")
        motor = create_async_engine(url_asyncpg(url), poolclass=NullPool)
        fab = async_sessionmaker(motor, expire_on_commit=False)
        try:
            allowlist(monkeypatch, tmp_path / "library")
            await sembrar_raiz(fab, tmp_path / "library")
            origen = tmp_path / "x.cbz"
            copia = tmp_path / "copia.cbz"
            contenido = b"contenido identico"
            origen.write_bytes(contenido)
            copia.write_bytes(contenido)
            sha = hashlib.sha256(contenido).hexdigest()
            async with fab() as s:
                serie = Series(id=uuid4(), title="Batman", start_year=2011,
                               tradition=ComicTradition.AMERICAN)
                otra = Series(id=uuid4(), title="Otra", start_year=2020,
                              tradition=ComicTradition.AMERICAN)
                issue_otra = Issue(id=uuid4(), series_id=otra.id, issue_number="1", volume=1)
                f = File(id=uuid4(), file_path=str(origen), file_name="x.cbz",
                         file_format=FileFormat.CBZ, sha256_hash=sha)
                doble = File(id=uuid4(), issue_id=issue_otra.id, file_path=str(copia),
                             file_name="copia.cbz", file_format=FileFormat.CBZ,
                             sha256_hash=sha, is_missing=False)
                s.add_all([serie, otra, issue_otra, f, doble])
                await s.commit()
                previa = await previsualizar_asignacion(
                    s, tmp_path / "library", f.id, serie.id, "12")
                assert previa.estado == "ok"
                assert "copia.cbz" in previa.aviso_duplicado
                assert "Otra" in previa.aviso_duplicado
                assert "#1" in previa.aviso_duplicado
                assert (await s.execute(
                    select(func.count()).select_from(File))).scalar_one() == 2
                from zascarr.models import AsignacionOperacion
                assert (await s.execute(
                    select(func.count()).select_from(AsignacionOperacion))).scalar_one() == 0
                assert origen.exists() and copia.exists()
        finally:
            await motor.dispose()


@pytest.mark.asyncio
async def test_previa_de_archivo_ya_asignado_no_avisa(tmp_path, monkeypatch):
    async with bd_efimera(TEST_DATABASE_URL) as url:
        alembic(url, "upgrade", "head")
        motor = create_async_engine(url_asyncpg(url), poolclass=NullPool)
        fab = async_sessionmaker(motor, expire_on_commit=False)
        try:
            allowlist(monkeypatch, tmp_path / "library")
            await sembrar_raiz(fab, tmp_path / "library")
            origen = tmp_path / "x.cbz"
            origen.write_bytes(b"contenido")
            async with fab() as s:
                serie = Series(id=uuid4(), title="Batman", start_year=2011,
                               tradition=ComicTradition.AMERICAN)
                issue = Issue(id=uuid4(), series_id=serie.id, issue_number="12", volume=1)
                f = File(id=uuid4(), issue_id=issue.id, file_path=str(origen),
                         file_name="x.cbz", file_format=FileFormat.CBZ)
                s.add_all([serie, issue, f])
                await s.commit()
                previa = await previsualizar_asignacion(
                    s, tmp_path / "library", f.id, serie.id, "12")
                assert previa.estado == "ya_asignado"
                assert previa.aviso_duplicado == ""
        finally:
            await motor.dispose()


@pytest.mark.asyncio
async def test_previa_con_numero_vacio_no_consulta_ni_escribe(tmp_path):
    async with bd_efimera(TEST_DATABASE_URL) as url:
        alembic(url, "upgrade", "head")
        motor = create_async_engine(url_asyncpg(url), poolclass=NullPool)
        fab = async_sessionmaker(motor, expire_on_commit=False)
        try:
            async with fab() as s:
                previa = await previsualizar_asignacion(
                    s, tmp_path / "library", uuid4(), uuid4(), "  ")
                assert previa.estado == "datos_no_validos"
                assert "Escribe el número" in previa.motivo
        finally:
            await motor.dispose()
