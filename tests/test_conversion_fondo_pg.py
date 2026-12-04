# ruff: noqa: F811
"""BL-CONV1 sobre PostgreSQL real: la conversión de la ficha en segundo plano, sin doble del
servicio. El `.cbr` es en realidad un ZIP (método `renombrar_zip`): no depende de `unar`."""
from __future__ import annotations

import hashlib
import io
import os
import zipfile
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import select

from tests.test_asociar_fuente_b_pg import entorno_base, url_bd  # noqa: F401
from tests.test_conversion_pg import _EntornoConversion
from tests.test_vinculacion_previa_pg import serie_de_prueba
from zascarr.config import get_settings
from zascarr.models import File, FileFormat, Issue
from zascarr.services import conversion as mod
from zascarr.web import series as web

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL")


async def _montar(entorno_base, tmp_path):
    sid = await serie_de_prueba(entorno_base, comic_vine_id=1)
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w") as zf:
        zf.writestr("001.jpg", b"pagina uno")
    contenido = memoria.getvalue()
    ruta = tmp_path / "Tebeo 01.cbr"
    ruta.write_bytes(contenido)
    async with entorno_base.banco.fabrica() as s:
        issue = Issue(id=uuid4(), series_id=sid, issue_number="1", volume=1)
        s.add(issue)
        await s.flush()
        f = File(id=uuid4(), issue_id=issue.id, file_path=str(ruta), file_name=ruta.name,
                 file_format=FileFormat.CBR, file_size_bytes=len(contenido),
                 file_mtime_ns=ruta.stat().st_mtime_ns,
                 sha256_hash=hashlib.sha256(contenido).hexdigest(), metadata_={},
                 metadata_source="manual")
        s.add(f)
        await s.commit()
    return sid, f.id, ruta


def _preparar(monkeypatch, entorno_base, tmp_path):
    entorno = _EntornoConversion(entorno_base.banco, tmp_path)
    monkeypatch.setattr(get_settings(), "secret_key", "c" * 32)
    monkeypatch.setattr(mod, "get_settings", lambda: entorno.settings)
    monkeypatch.setattr(web.database, "async_session_factory", entorno_base.banco.fabrica)
    web._CONVERSIONES.clear()
    web._CONVERSIONES["tid"] = {"error": None, "resultado": None}


async def _fila(entorno_base, fid):
    async with entorno_base.banco.fabrica() as s:
        return (await s.execute(select(File).where(File.id == fid))).scalar_one()


@pytest.mark.asyncio
async def test_pg_convertir_y_deshacer_en_segundo_plano(entorno_base, tmp_path, monkeypatch):
    sid, fid, ruta = await _montar(entorno_base, tmp_path)
    _preparar(monkeypatch, entorno_base, tmp_path)
    async with entorno_base.banco.fabrica() as s:
        vista = await web._servicio_conversion(s).previsualizar(sid, fid)
    await web._fondo_confirmar("tid", vista.token, fid, sid, False)
    datos = web._CONVERSIONES["tid"]
    assert datos["error"] is None and datos["resultado"].resultado == "convertida"
    f = await _fila(entorno_base, fid)
    assert f.file_format is FileFormat.CBZ and Path(f.file_path).exists() and not ruta.exists()

    async with entorno_base.banco.fabrica() as s:
        previa = await web._servicio_conversion(s).previsualizar_deshacer(sid, fid)
    web._CONVERSIONES["tid"] = {"error": None, "resultado": None}
    await web._fondo_deshacer("tid", previa.token, fid, sid, False)
    datos = web._CONVERSIONES["tid"]
    assert datos["error"] is None and datos["resultado"].resultado == "revertida"
    f = await _fila(entorno_base, fid)
    assert f.file_format is FileFormat.CBR and ruta.exists()
    web._CONVERSIONES.clear()


@pytest.mark.asyncio
async def test_pg_lote_en_segundo_plano(entorno_base, tmp_path, monkeypatch):
    sid, fid, ruta = await _montar(entorno_base, tmp_path)
    _preparar(monkeypatch, entorno_base, tmp_path)
    await web._fondo_lote("tid", sid)
    datos = web._CONVERSIONES["tid"]
    assert datos["error"] is None and datos["resultado"].convertidas == 1
    f = await _fila(entorno_base, fid)
    assert f.file_format is FileFormat.CBZ and not ruta.exists()
    web._CONVERSIONES.clear()
