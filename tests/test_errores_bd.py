# ruff: noqa: E501
"""OCTA-C1: con la base de datos caída, la UI responde 503, no 500."""
from __future__ import annotations

import asyncio
import socket

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from structlog.testing import capture_logs

from zascarr import database
from zascarr.web.errores import manejar_bd_no_disponible


def _app():
    app = FastAPI()
    app.add_exception_handler(OperationalError, manejar_bd_no_disponible)
    app.add_exception_handler(InterfaceError, manejar_bd_no_disponible)

    @app.get("/ui/fallo")
    async def ui_fallo():
        raise OperationalError("SELECT 1", {}, OSError("connection refused"))

    @app.get("/api/fallo")
    async def api_fallo():
        raise InterfaceError("SELECT 1", {}, OSError("connection refused"))

    @app.get("/ui/htmx")
    async def ui_htmx():
        raise OperationalError("SELECT 1", {}, OSError("connection refused"))

    return app


def test_ui_devuelve_503_con_pagina_propia():
    with TestClient(_app()) as client:
        r = client.get("/ui/fallo")
    assert r.status_code == 503
    assert "no puede conectar" in r.text
    assert "Ver el estado" in r.text or "Estado" in r.text


def test_api_devuelve_503_json():
    with TestClient(_app()) as client:
        r = client.get("/api/fallo")
    assert r.status_code == 503
    assert "base de datos" in r.json()["detail"]


def test_htmx_devuelve_503_sin_pagina_completa():
    with TestClient(_app()) as client:
        r = client.get("/ui/htmx", headers={"HX-Request": "true"})
    assert r.status_code == 503
    assert r.text == "No se puede conectar con la base de datos."


# ── BL-BD1: PostgreSQL parado con la app en marcha ──
# `asyncpg` lanza el error de red tal cual al abrir la conexión y SQLAlchemy no lo convierte: salía un 500.


def _motor_sin_servidor(anfitrion: str = "127.0.0.1"):
    with socket.socket() as s:  # un puerto libre, donde no escucha nadie
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    motor = create_async_engine(f"postgresql+asyncpg://u:c@{anfitrion}:{puerto}/b", poolclass=NullPool)
    database.traducir_fallos_de_conexion(motor)
    return motor


@pytest.fixture
def cliente_sin_base(monkeypatch):
    """La app entera, con su `get_db` de verdad y un PostgreSQL que no está."""
    from zascarr.main import app
    fabrica = async_sessionmaker(_motor_sin_servidor(), expire_on_commit=False)
    monkeypatch.setattr(database, "async_session_factory", fabrica)
    return TestClient(app, raise_server_exceptions=False)


def test_con_la_base_parada_la_biblioteca_dice_que_no_conecta(cliente_sin_base):
    r = cliente_sin_base.get("/ui/biblioteca")
    assert r.status_code == 503
    assert "no puede conectar con su base de datos" in r.text


def test_con_la_base_parada_la_api_da_503(cliente_sin_base):
    r = cliente_sin_base.get("/api/series")
    assert r.status_code == 503
    assert r.json() == {"detail": "No se puede conectar con la base de datos."}


def test_con_la_base_parada_htmx_recibe_texto(cliente_sin_base):
    r = cliente_sin_base.get("/ui/biblioteca", headers={"HX-Request": "true"})
    assert (r.status_code, r.text) == (503, "No se puede conectar con la base de datos.")


def test_el_registro_dice_la_causa_sin_la_direccion(cliente_sin_base):
    with capture_logs() as eventos:
        cliente_sin_base.get("/ui/biblioteca")
    aviso = next(e for e in eventos if e["event"] == "bd_no_disponible")
    assert aviso["causa"] == "ConnectionRefusedError" and "127.0.0.1" not in str(aviso)


def test_el_motor_de_la_app_traduce_los_fallos_de_conexion():
    assert event.contains(database.engine.sync_engine, "do_connect", database._conectar)


@pytest.mark.parametrize("fallo", [ConnectionRefusedError(), socket.gaierror(-2, "x"), TimeoutError()])
def test_cada_fallo_de_red_es_un_error_de_conexion(fallo, monkeypatch):
    motor = _motor_sin_servidor()

    def conectar(*_a, **_k):
        raise fallo

    monkeypatch.setattr(motor.sync_engine.dialect, "connect", conectar)

    async def abrir():
        async with motor.connect():
            pass

    with pytest.raises(OperationalError) as info:
        asyncio.run(abrir())
    assert info.value.orig.__cause__ is fallo


def test_un_fallo_de_disco_no_se_confunde_con_la_base():
    """Sin esto, capturar `OSError` en la web mandaría a mirar la base por un archivo que no se puede leer."""
    from zascarr.main import create_app
    app = create_app()

    @app.get("/ui/prueba-disco")
    async def disco():
        raise OSError("no se puede leer")

    assert TestClient(app, raise_server_exceptions=False).get("/ui/prueba-disco").status_code == 500


def test_la_lista_filtrada_conserva_su_aviso(cliente_sin_base):
    """htmx no pinta un 5xx: el fragmento lleva su propio mensaje (#283)."""
    r = cliente_sin_base.get("/ui/biblioteca/resultados")
    assert r.status_code == 200 and "No se pudo cargar la biblioteca" in r.text


@pytest.mark.parametrize("url", ["buscar-personaje?personaje=x", "buscar-saga?saga=x",
                                 "buscar-autor?autor=x"])
def test_un_buscador_sin_base_no_dice_que_no_hay_resultados(cliente_sin_base, url):
    r = cliente_sin_base.get(f"/ui/biblioteca/{url}", headers={"HX-Request": "true"})
    assert r.status_code == 503
