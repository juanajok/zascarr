"""Aplicación sintética aislada para el ensayo de teclado BL-RD1; nunca es runtime."""

from __future__ import annotations

from copy import copy
from uuid import uuid4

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
_ids_scroll = [str(uuid4()) for _ in range(24)]


class _ServicioConError(_Servicio):
    async def previsualizar(self, *args, **kwargs):
        if "999" in (kwargs.get("numeros") or {}).values():
            raise web.GrupoNoEncontradoError("grupo eliminado en el ensayo")
        previa = await super().previsualizar(*args, **kwargs)
        if previa.clave != "Flash-scroll":
            return previa
        ejemplo = previa.archivos[0]
        marcados = kwargs.get("marcados") or set()
        previa.archivos = []
        for numero, fid in enumerate(_ids_scroll, 1):
            fila = copy(ejemplo)
            fila.id = fid
            fila.nombre = f"Flash {numero:02}.cbz"
            fila.numero = str(numero)
            fila.marcado = fid in marcados
            fila.incluido_en_token = fila.marcado
            previa.archivos.append(fila)
        previa.pagina.en_el_grupo = previa.pagina.tratados = previa.pagina.hasta = len(_ids_scroll)
        return previa


web.VistaPreviaDeVinculacion = _ServicioConError


@app.get("/_fixture")
async def fixture_ids():
    return {"file_id": _fid, "series_id": _serie}
