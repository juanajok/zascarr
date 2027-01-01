"""BL-IA11 §3: quién entra en `/mcp` y quién no, y los topes. Sin base de datos."""
from __future__ import annotations

import ast
import asyncio
import base64
import socket
from pathlib import Path

import pytest
from structlog.testing import capture_logs

from tests._mcp import CLAVE, OTRA, llamar, mcp, moderna, pedir  # noqa: F401
from zascarr.config import Settings, get_settings
from zascarr.services.auth import COOKIE_NAME, crear_cookie_sesion

SRC = Path(__file__).resolve().parents[1] / "src" / "zascarr"
MALA = "zmcp_0123456789abcdef_" + "Z" * 43


# ── Interruptor ─────────────────────────────────────────────────────

def test_apagado_por_defecto_es_404(mcp, monkeypatch):  # noqa: F811
    assert Settings.model_fields["mcp_enabled"].default is False
    assert Settings.model_fields["mcp_proxy_en_mi_red"].default is False
    monkeypatch.setattr(get_settings(), "mcp_enabled", False)
    assert llamar(mcp).status_code == 404
    assert llamar(mcp, clave=None).status_code == 404


def test_el_env_no_enciende_mcp(monkeypatch):
    monkeypatch.setenv("MCP_ENABLED", "true")
    monkeypatch.setenv("MCP_PROXY_EN_MI_RED", "true")
    s = Settings()
    assert s.mcp_enabled is False and s.mcp_proxy_en_mi_red is False


def test_apagar_surte_efecto_sin_reiniciar(mcp, monkeypatch):  # noqa: F811
    assert llamar(mcp).status_code == 200
    monkeypatch.setattr(get_settings(), "mcp_enabled", False)
    assert llamar(mcp).status_code == 404


def test_mcp_no_redirige(mcp):  # noqa: F811
    r = llamar(mcp, clave=None)
    assert r.status_code == 401 and r.headers["www-authenticate"].startswith("Bearer")
    assert r.headers["cache-control"] == "no-store" and "location" not in r.headers


def test_sin_contrasena_no_hay_mcp(mcp, monkeypatch):  # noqa: F811
    monkeypatch.setattr(get_settings(), "auth_mode", "none")
    assert llamar(mcp).status_code == 404


def test_base_de_datos_no_lista_es_503(mcp):  # noqa: F811
    from zascarr.main import app
    app.state.db_degraded = True
    try:
        assert llamar(mcp).status_code == 503
    finally:
        app.state.db_degraded = False


# ── Acceso ──────────────────────────────────────────────────────────

def _con(cliente, **cabeceras):
    cuerpo, cab = moderna("tools/list")
    return pedir(cliente, cuerpo, cab | {k.replace("_", "-"): v for k, v in cabeceras.items()})


def test_host_hostil(mcp):  # noqa: F811
    assert _con(mcp, Host="malo.example").status_code == 403
    assert _con(mcp, Host="192.168.1.20:8000").status_code == 200


def test_origin_hostil_y_null(mcp):  # noqa: F811
    for origen in ("https://malo.example", "null", "http://localhost.malo.example", "basura"):
        assert _con(mcp, Origin=origen).status_code == 403, origen
    assert _con(mcp, Origin="http://localhost").status_code == 200


def test_rutas_parecidas_no_entran(mcp):  # noqa: F811
    for ruta in ("/mcpx", "/mcp/", "/mcp/x", "/MCP", "/mcp/../ui/", "/%2e/mcp", "//mcp"):
        cuerpo, cab = moderna("tools/list")
        r = mcp.post(f"http://localhost{ruta}", json=cuerpo,
                     headers={**cab, "Authorization": f"Bearer {CLAVE}", "Origin": "http://localhost"})
        assert r.status_code != 200, ruta
        assert b"buscar_series" not in r.content, ruta


def test_cookie_y_basic_no_valen_en_mcp(mcp):  # noqa: F811
    cuerpo, cab = moderna("tools/list")
    s = get_settings()
    cookie = crear_cookie_sesion(s.secret_key, s.auth_session_version)
    r = mcp.post("/mcp", json=cuerpo, headers={**cab, "Cookie": f"{COOKIE_NAME}={cookie}"})
    assert r.status_code == 401
    basic = base64.b64encode(b"ana:contrasena").decode()
    r = mcp.post("/mcp", json=cuerpo, headers={**cab, "Authorization": f"Basic {basic}"})
    assert r.status_code == 401
    assert mcp.post(f"/mcp?token={CLAVE}", json=cuerpo, headers=cab).status_code == 401


def test_la_clave_no_vale_en_la_ui_ni_en_la_api(mcp):  # noqa: F811
    cab = {"Authorization": f"Bearer {CLAVE}"}
    assert mcp.get("/ui/ajustes", headers=cab).status_code == 303
    assert mcp.get("/api/series", headers=cab).status_code == 401


@pytest.mark.parametrize("cabecera", [
    "Forwarded", "X-Forwarded-For", "X-Real-IP", "Via", "CF-Connecting-IP"])
def test_proxy_rechazado_salvo_declaracion(mcp, monkeypatch, cabecera):  # noqa: F811
    s = get_settings()
    cuerpo, cab = moderna("tools/list")
    assert pedir(mcp, cuerpo, {**cab, cabecera: "1.2.3.4"}).status_code == 403
    monkeypatch.setattr(s, "base_url", "https://tebeos.example")
    assert pedir(mcp, cuerpo, cab).status_code == 403
    monkeypatch.setattr(s, "mcp_proxy_en_mi_red", True)
    assert pedir(mcp, cuerpo, {**cab, cabecera: "1.2.3.4"}).status_code == 200


def test_la_clave_no_sale_en_logs(mcp):  # noqa: F811
    with capture_logs() as eventos:
        llamar(mcp)
        llamar(mcp, clave=MALA)
        llamar(mcp, "buscar_series", {"q": "secreto de ana", "limit": 99})
    texto = repr(eventos)
    assert eventos
    for prohibido in (CLAVE, MALA, "A" * 43, "Z" * 43, "secreto de ana"):
        assert prohibido not in texto


# ── Abuso ───────────────────────────────────────────────────────────

def test_fallos_con_retraso_y_429(mcp):  # noqa: F811
    estados = [llamar(mcp, clave=MALA).status_code for _ in range(12)]
    assert estados == [401] * 10 + [429] * 2
    assert mcp.esperas == [0.5, 1, 2, 4, 8, 8, 8, 8, 8, 8]
    assert int(llamar(mcp, clave=MALA).headers["retry-after"]) > 0


def test_una_clave_valida_entra_durante_el_bloqueo(mcp):  # noqa: F811
    for _ in range(11):
        llamar(mcp, clave=MALA)
    assert llamar(mcp).status_code == 200
    assert llamar(mcp, clave=MALA).status_code == 429      # y no levanta el bloqueo


def test_los_fallos_no_bloquean_login(mcp):  # noqa: F811
    from zascarr.services import auth, reautenticacion
    for _ in range(11):
        llamar(mcp, clave=MALA)
    assert auth._retraso_actual() == 0
    assert reautenticacion._bloqueada_hasta == 0


async def test_con_tres_fallos_esperando_el_siguiente_es_429(mcp, monkeypatch):  # noqa: F811
    from zascarr.mcp import acceso
    puerta = asyncio.Event()

    async def dormir(_s):
        await puerta.wait()

    monkeypatch.setattr(acceso, "dormir", dormir)
    tareas = [asyncio.create_task(acceso.castigar_fallo()) for _ in range(3)]
    await asyncio.sleep(0)
    assert (await acceso.castigar_fallo()).status_code == 429
    puerta.set()
    assert [r.status_code for r in await asyncio.gather(*tareas)] == [401] * 3


def test_cuota_y_simultaneas(mcp):  # noqa: F811
    from zascarr.mcp import acceso
    estados = [llamar(mcp).json()["result"]["structuredContent"]["status"] for _ in range(31)]
    assert estados == ["ok"] * 30 + ["rate_limited"]
    assert llamar(mcp, clave=OTRA).json()["result"]["structuredContent"]["status"] == "ok"
    with acceso.hueco("c1") as a, acceso.hueco("c1") as b:
        assert a and b
        assert llamar(mcp).status_code == 429             # dos a la vez por clave
        with acceso.hueco("c2") as c:
            assert c
            assert llamar(mcp, clave=OTRA).status_code == 429     # tres en total
    assert llamar(mcp).status_code == 200                  # se sueltan al acabar


def test_cuerpo_y_respuesta_con_tope(mcp, monkeypatch):  # noqa: F811
    from zascarr.mcp import rutas
    cab = {"Authorization": f"Bearer {CLAVE}"}
    grande = b'{"x":"' + b"a" * (128 * 1024) + b'"}'
    r = mcp.post("/mcp", content=grande, headers={**cab, "Content-Type": "application/json"})
    assert r.status_code == 413
    r = mcp.post("/mcp", content=b"{}", headers={**cab, "Content-Type": "text/plain"})
    assert r.status_code == 415
    monkeypatch.setattr(rutas, "MAX_RESPUESTA", 50)
    c = llamar(mcp).json()["result"]
    assert c["isError"] is True and c["structuredContent"]["status"] == "internal_error"
    assert c["structuredContent"]["data"] is None


# ── Sin inferencia ──────────────────────────────────────────────────

def test_ninguna_herramienta_abre_red(mcp, monkeypatch):  # noqa: F811
    import httpx
    monkeypatch.setattr(get_settings(), "ia_enabled", True)
    salidas = []

    async def _http(*a, **_k):
        salidas.append(a)
        raise AssertionError("petición saliente")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", _http)
    monkeypatch.setattr(socket, "create_connection", lambda *a, **_k: salidas.append(a))
    from zascarr.tools.ejecutor import REGISTRO
    for nombre in REGISTRO:
        assert llamar(mcp, nombre).status_code == 200
    assert salidas == []


def test_mcp_no_importa_ia():
    ficheros = [*(SRC / "mcp").glob("*.py"), SRC / "services" / "mcp_credenciales.py",
                SRC / "services" / "mcp_ajustes.py"]
    assert len(ficheros) >= 6
    for fichero in ficheros:
        for nodo in ast.walk(ast.parse(fichero.read_text(encoding="utf-8"))):
            nombres = []
            if isinstance(nodo, ast.ImportFrom):
                nombres = [nodo.module or "", *(f"{nodo.module}.{a.name}" for a in nodo.names)]
            elif isinstance(nodo, ast.Import):
                nombres = [a.name for a in nodo.names]
            for n in nombres:
                assert ".ia_" not in n and "investigar_pendiente" not in n, (fichero.name, n)
