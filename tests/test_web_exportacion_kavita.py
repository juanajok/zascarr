"""B20: API y UI de exportación (servicio sustituido)."""
from __future__ import annotations

import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from zascarr.database import get_db
from zascarr.main import app
from zascarr.services.exportacion_kavita import (
    ResumenExportacion,
)


def _cliente():
    async def _db():
        yield SimpleNamespace(
            commit=AsyncMock(), rollback=AsyncMock(), get=AsyncMock(return_value=None))
    app.dependency_overrides[get_db] = _db
    return TestClient(app)


def _cerrar():
    app.dependency_overrides.pop(get_db, None)


def test_api_exporta_y_devuelve_run():
    resumen = ResumenExportacion("run1", "c1", "/media/export/Grapas", 2, 0, 0, 0, 0, 0)
    c = _cliente()
    try:
        with patch("zascarr.api.exportacion.exportar_coleccion", AsyncMock(return_value=resumen)):
            r = c.post(f"/api/export/collections/{uuid4()}", json={"patch_comicinfo": False})
    finally:
        _cerrar()
    assert r.status_code == 200
    assert r.json()["run_id"] == "run1" and r.json()["resumen"]["materializados"] == 2


def test_api_acepta_el_parche_en_copia_privada():
    resumen = ResumenExportacion("run1", "c1", "/media/export/Grapas", 1, 0, 0, 0, 0, 0,
                                 parcheados=1, patch_no_escribible=0)
    c = _cliente()
    llamada = AsyncMock(return_value=resumen)
    try:
        with patch("zascarr.api.exportacion.exportar_coleccion", llamada):
            r = c.post(f"/api/export/collections/{uuid4()}", json={"patch_comicinfo": True})
    finally:
        _cerrar()
    assert r.status_code == 200 and r.json()["resumen"]["parcheados"] == 1
    assert llamada.await_args.kwargs["patch_comicinfo"] is True


def test_ui_muestra_boton_y_resultado():
    from zascarr.services.colecciones import DetalleColeccion
    from zascarr.web import colecciones

    cid = uuid4()
    detalle = DetalleColeccion(str(cid), "Grapas", None, "heredar", [])
    resumen = ResumenExportacion("run1", str(cid), "/media/export/Grapas", 1, 0, 0, 0, 0, 0)
    c = _cliente()
    try:
        with patch("zascarr.web.colecciones.detalle_coleccion", AsyncMock(return_value=detalle)), \
             patch("zascarr.web.colecciones.historial_exportaciones", AsyncMock(return_value=[])), \
             patch("zascarr.web.colecciones.exportar_coleccion", AsyncMock(return_value=resumen)):
            r = c.post(f"/ui/colecciones/{cid}/exportar",
                       data={"patch_comicinfo": "0", "confirmo": "1"})
    finally:
        _cerrar()
    assert r.status_code == 200 and "Exportación terminada" in r.text
    assert colecciones.POLITICAS


def test_ui_exige_confirmacion_antes_de_exportar():
    from zascarr.services.colecciones import DetalleColeccion

    cid = uuid4()
    detalle = DetalleColeccion(str(cid), "Grapas", None, "heredar", [])
    c = _cliente()
    llamada = AsyncMock()
    try:
        with patch("zascarr.web.colecciones.detalle_coleccion", AsyncMock(return_value=detalle)), \
             patch("zascarr.web.colecciones.historial_exportaciones", AsyncMock(return_value=[])), \
             patch("zascarr.web.colecciones.exportar_coleccion", llamada):
            r = c.post(f"/ui/colecciones/{cid}/exportar", data={"patch_comicinfo": "0"})
    finally:
        _cerrar()
    assert r.status_code == 200 and "Marca la confirmación" in r.text
    llamada.assert_not_awaited()


@pytest.fixture
def exportacion_cerrada(tmp_path, monkeypatch):
    """La carpeta de exportación como la deja Docker: existe, pero ZascArr no puede escribir."""
    if os.geteuid() == 0:
        pytest.skip("root escribe en cualquier carpeta")
    raiz = tmp_path / "export"
    raiz.mkdir()
    raiz.chmod(0o555)
    ajustes = SimpleNamespace(export_path=raiz, host_export_dir="/media/disco/export")
    monkeypatch.setattr("zascarr.services.exportacion_kavita.get_settings", lambda: ajustes)
    coleccion = SimpleNamespace(id=uuid4(), name="Grapas", auto_search="heredar")
    vacio = SimpleNamespace(all=list, scalars=lambda: SimpleNamespace(all=list))
    db = SimpleNamespace(commit=AsyncMock(), rollback=AsyncMock(), flush=AsyncMock(), add=Mock(),
                         get=AsyncMock(return_value=coleccion),
                         execute=AsyncMock(return_value=vacio))

    async def _db():
        yield db
    app.dependency_overrides[get_db] = _db
    try:
        yield SimpleNamespace(cliente=TestClient(app), id=coleccion.id, db=db)
    finally:
        _cerrar()
        raiz.chmod(0o755)


def test_ui_explica_que_no_puede_escribir_en_la_carpeta_de_exportacion(exportacion_cerrada):
    """Regresión (BL-EXP1): salía la página de error general, sin causa ni solución."""
    from zascarr.services.colecciones import DetalleColeccion

    e = exportacion_cerrada
    detalle = DetalleColeccion(str(e.id), "Grapas", None, "heredar", [])
    with patch("zascarr.web.colecciones.detalle_coleccion", AsyncMock(return_value=detalle)), \
         patch("zascarr.web.colecciones.historial_exportaciones", AsyncMock(return_value=[])):
        r = e.cliente.post(f"/ui/colecciones/{e.id}/exportar", data={"confirmo": "1"})
    assert r.status_code == 200
    assert "ZascArr no puede escribir en la carpeta de exportación (/media/disco/export)" in r.text
    assert "Tu biblioteca no ha cambiado" in r.text
    assert "Exportación terminada" not in r.text
    e.db.add.assert_not_called()


def test_api_devuelve_409_si_no_puede_escribir_en_la_carpeta_de_exportacion(exportacion_cerrada):
    e = exportacion_cerrada
    r = e.cliente.post(f"/api/export/collections/{e.id}")
    assert r.status_code == 409
    assert "no puede escribir en la carpeta de exportación" in r.json()["detail"]
    e.db.commit.assert_not_awaited()
