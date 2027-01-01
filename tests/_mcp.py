"""Utilidades comunes de las pruebas del MCP (BL-IA11)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tests._tools import AMBITOS, FakeSession, sesiones
from zascarr.config import get_settings
from zascarr.main import app
from zascarr.mcp import acceso, rutas
from zascarr.services import mcp_credenciales

MODERNA = "2026-07-28"
META = "io.modelcontextprotocol/"
CLAVE = "zmcp_0123456789abcdef_" + "A" * 43
OTRA = "zmcp_fedcba9876543210_" + "B" * 43


def moderna(metodo, params=None, *, ident=1, cabeceras=None, version=MODERNA):
    """(cuerpo, cabeceras) de una petición 2026-07-28 correcta; `cabeceras` las pisa o las quita."""
    params = {**(params or {}), "_meta": {META + "protocolVersion": version,
                                          META + "clientCapabilities": {}}}
    cab = {"MCP-Protocol-Version": version, "Mcp-Method": metodo}
    if "name" in params:
        cab["Mcp-Name"] = params["name"]
    cab.update(cabeceras or {})
    return ({"jsonrpc": "2.0", "id": ident, "method": metodo, "params": params},
            {k: v for k, v in cab.items() if v is not None})


def antigua(metodo, params=None, *, ident=1):
    return {"jsonrpc": "2.0", "id": ident, "method": metodo, "params": params or {}}


@pytest.fixture
def mcp(monkeypatch):
    """MCP encendido, con contraseña y dos claves; sin base de datos. Devuelve el cliente."""
    s = get_settings()
    for campo, valor in {"mcp_enabled": True, "mcp_proxy_en_mi_red": False, "base_url": "",
                         "auth_mode": "password", "auth_password_hash": "pbkdf2_sha256$1$00$00",
                         "secret_key": "firma-de-prueba", "allowed_hosts": ""}.items():
        monkeypatch.setattr(s, campo, valor)
    claves = {CLAVE: mcp_credenciales.Conexion("c1", AMBITOS),
              OTRA: mcp_credenciales.Conexion("c2", frozenset({"library:read", "system:read"}))}

    async def comprobar(clave, **_kw):
        return claves.get(clave)

    esperas: list[float] = []

    async def dormir(segundos):
        esperas.append(segundos)

    monkeypatch.setattr(mcp_credenciales, "comprobar", comprobar)
    monkeypatch.setattr(acceso, "dormir", dormir)
    monkeypatch.setattr(rutas, "async_session_factory", sesiones(FakeSession()))
    cliente = TestClient(app, base_url="http://localhost", follow_redirects=False)
    cliente.headers.pop("origin", None)
    cliente.esperas = esperas
    return cliente


def pedir(cliente, cuerpo, cabeceras=None, *, clave=CLAVE):
    cab = dict(cabeceras or {})
    if clave is not None:
        cab["Authorization"] = f"Bearer {clave}"
    return cliente.post("/mcp", json=cuerpo, headers=cab)


def llamar(cliente, nombre="estado_sistema", argumentos=None, **kw):
    cuerpo, cab = moderna("tools/call", {"name": nombre, "arguments": argumentos or {}})
    return pedir(cliente, cuerpo, cab, **kw)
