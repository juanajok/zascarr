"""Aplicación sintética aislada para el ensayo de teclado BL-RD1; nunca es runtime."""

from __future__ import annotations

from fastapi.staticfiles import StaticFiles
from pytest import MonkeyPatch

from tests.test_bl_rd1_web import contexto
from zascarr.web import asistente_vinculacion as web

_parches = MonkeyPatch()
_fixture = contexto.__wrapped__(_parches)
_cliente, _fid, _serie, _llamadas, _opciones = next(_fixture)
app = _cliente.app
app.mount("/static", StaticFiles(directory="src/zascarr/static"), name="static")

_Servicio = web.VistaPreviaDeVinculacion


class _ServicioConError(_Servicio):
    async def previsualizar(self, *args, **kwargs):
        if "999" in (kwargs.get("numeros") or {}).values():
            raise web.GrupoNoEncontradoError("grupo eliminado en el ensayo")
        return await super().previsualizar(*args, **kwargs)


web.VistaPreviaDeVinculacion = _ServicioConError


@app.get("/_fixture")
async def fixture_ids():
    return {"file_id": _fid, "series_id": _serie}
