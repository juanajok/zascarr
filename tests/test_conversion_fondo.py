"""BL-CONV1: el segundo plano de la ficha usa el constructor REAL del servicio.

Regresión: `_fondo_confirmar`, `_fondo_deshacer` y `_fondo_lote` creaban
`ConversionDeArchivo(sesion)` sin `secret` y fallaban con `TypeError`. Las pruebas
anteriores sustituían la clase entera; estas solo sustituyen métodos.
"""
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest

from zascarr.config import get_settings
from zascarr.web import series as web


class _SesionCtx:
    async def __aenter__(self):
        return SimpleNamespace()

    async def __aexit__(self, *a):
        return False


@pytest.fixture
def fondo(monkeypatch):
    monkeypatch.setattr(get_settings(), "secret_key", "c" * 32)
    web._CONVERSIONES.clear()
    web._CONVERSIONES["tid"] = {"tipo": "individual", "series": None,
                                "file_id": None, "resultado": None, "error": None}
    monkeypatch.setattr(web.database, "async_session_factory", lambda: _SesionCtx())
    yield web._CONVERSIONES["tid"]
    web._CONVERSIONES.clear()


def _metodo(claves: list):
    async def _falso(self, *_a, **_k):
        claves.append(self._secret)
        return "hecho"
    return _falso


def _correr(operacion: str):
    if operacion == "lote":
        return web._fondo_lote("tid", uuid4())
    funcion = web._fondo_confirmar if operacion == "convertir" else web._fondo_deshacer
    return funcion("tid", "token", uuid4(), uuid4(), False)


@pytest.mark.parametrize(("operacion", "metodos"), [
    ("convertir", ("confirmar",)),
    ("deshacer", ("deshacer",)),
    ("lote", ("convertir_lote", "previsualizar_lote")),
], ids=["confirmar", "deshacer", "lote"])
def test_fondo_construye_el_servicio_con_la_clave(monkeypatch, fondo, operacion, metodos):
    claves: list = []
    for nombre in metodos:
        monkeypatch.setattr(web.ConversionDeArchivo, nombre, _metodo(claves))
    asyncio.run(_correr(operacion))
    assert fondo["error"] is None
    assert fondo["resultado"] == "hecho"
    assert claves == [get_settings().secret_key] * len(metodos)


@pytest.mark.parametrize(("operacion", "metodo"), [
    ("convertir", "confirmar"),
    ("deshacer", "deshacer"),
    ("lote", "convertir_lote"),
])
def test_fondo_error_se_registra_sin_datos(monkeypatch, fondo, operacion, metodo):
    async def _rompe(self, *_a, **_k):
        raise RuntimeError("/media/library/secreto.cbr token-privado")

    lineas: list = []

    class _Registro:
        def __getattr__(self, nivel):
            return lambda evento, **campos: lineas.append((nivel, evento, campos))

    monkeypatch.setattr(web.ConversionDeArchivo, metodo, _rompe)
    monkeypatch.setattr(web, "logger", _Registro())
    asyncio.run(_correr(operacion))
    assert fondo["error"] == "RuntimeError"
    assert lineas == [("error", "conversion.fondo_error",
                       {"operacion": operacion, "tipo": "RuntimeError"})]
