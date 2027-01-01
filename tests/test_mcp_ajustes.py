"""BL-IA11 §6: la tarjeta «Consultar desde otra aplicación» de Ajustes."""
from __future__ import annotations

import re
import shutil
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from tests.test_web_ajustes import FakeSession, _override_get_db
from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.main import app
from zascarr.services import mcp_ajustes, mcp_credenciales
from zascarr.services.auth import COOKIE_NAME, crear_cookie_sesion
from zascarr.services.reautenticacion import Reauth, ResultadoReauth
from zascarr.services.runtime_settings import _ALL_FIELDS
from zascarr.services.seguridad import MENSAJE_ACTUAL_INCORRECTA, MENSAJE_FALTA_ACTUAL

CLAVE = "zmcp_0123456789abcdef_" + "A" * 43


@pytest.fixture
def web(monkeypatch):
    s = get_settings()
    originales = {c: getattr(s, c) for c in _ALL_FIELDS}
    s.auth_mode, s.auth_username, s.auth_password_hash = "password", "", "hash"
    s.secret_key, s.auth_session_version, s.base_url = "s" * 64, 1, ""
    s.mcp_enabled = s.mcp_proxy_en_mi_red = False
    e = SimpleNamespace(creadas=[], revocadas=[], claves=[], reauth=Reauth.OK, comprobaciones=0)

    async def _reauth(_password, _settings):
        e.comprobaciones += 1
        return ResultadoReauth(e.reauth)

    async def _crear(_db, *, label, incluir_pendientes):
        e.creadas.append((label, incluir_pendientes))
        return CLAVE

    async def _listar(_db):
        return e.claves

    async def _revocar(_db, ident):
        e.revocadas.append(ident)

    monkeypatch.setattr(mcp_ajustes, "comprobar_contrasena_actual", _reauth)
    monkeypatch.setattr(mcp_credenciales, "crear", _crear)
    monkeypatch.setattr(mcp_credenciales, "listar", _listar)
    monkeypatch.setattr(mcp_credenciales, "revocar", _revocar)
    app.dependency_overrides[get_db] = _override_get_db(FakeSession())
    e.cliente = TestClient(app)
    e.cliente.cookies.set(COOKIE_NAME, crear_cookie_sesion(s.secret_key, s.auth_session_version))
    yield e
    app.dependency_overrides.pop(get_db, None)
    for c, v in originales.items():
        setattr(s, c, v)


def _post(web, ruta, **datos):
    return web.cliente.post(f"/ui/ajustes/mcp/{ruta}", data=datos)


def test_la_tarjeta_explica_que_sale_y_sus_limites(web):
    html = web.cliente.get("/ui/ajustes").text
    for texto in ("Consultar desde otra aplicación", "No puede cambiar nada",
                  "Si usa un servicio de Internet, puede enviárselos", "no puede garantizarlo",
                  "Úsalo solo en tu red", "http://localhost/mcp"):
        assert texto in html, texto
    casilla = re.search(r'<input[^>]*name="incluir_pendientes"[^>]*>', html).group()
    assert "checked" not in casilla


def test_encender_pide_la_contrasena_actual(web):
    r = _post(web, "guardar", enabled="true")
    assert MENSAJE_FALTA_ACTUAL in r.text and get_settings().mcp_enabled is False
    web.reauth = Reauth.INCORRECTA
    r = _post(web, "guardar", enabled="true", contrasena_actual="mal")
    assert MENSAJE_ACTUAL_INCORRECTA in r.text and get_settings().mcp_enabled is False
    web.reauth = Reauth.OK
    r = _post(web, "guardar", enabled="true", contrasena_actual="bien")
    assert r.status_code == 200 and get_settings().mcp_enabled is True
    assert "bien" not in r.text and r.headers["cache-control"] == "no-store"


def test_marcar_el_proxy_pide_la_contrasena_y_apagar_no(web):
    get_settings().mcp_enabled = True
    r = _post(web, "guardar", enabled="true", proxy="true")
    assert MENSAJE_FALTA_ACTUAL in r.text and get_settings().mcp_proxy_en_mi_red is False
    antes = web.comprobaciones
    _post(web, "guardar")
    assert get_settings().mcp_enabled is False and web.comprobaciones == antes


def test_sin_contrasena_no_se_puede_encender_ni_crear(web):
    get_settings().auth_mode = "none"
    for ruta, datos in (("guardar", {"enabled": "true"}), ("claves", {"label": "pc"})):
        r = _post(web, ruta, contrasena_actual="x", **datos)
        assert "Primero ponle una contraseña a ZascArr" in r.text
    assert get_settings().mcp_enabled is False and web.creadas == []


def test_crear_clave_pide_la_contrasena_actual(web):
    r = _post(web, "claves", label="Portátil")
    assert MENSAJE_FALTA_ACTUAL in r.text and web.creadas == [] and CLAVE not in r.text
    r = _post(web, "claves", label=" Portátil ", contrasena_actual="bien")
    assert web.creadas == [("Portátil", False)]
    assert r.text.count(CLAVE) == 1 and r.headers["cache-control"] == "no-store"
    assert "no se volverá a mostrar" in r.text
    assert CLAVE not in web.cliente.get("/ui/ajustes").text
    _post(web, "claves", label="Otro", incluir_pendientes="true", contrasena_actual="bien")
    assert web.creadas[-1] == ("Otro", True)


@pytest.mark.parametrize("label", ["", "   ", "x" * 61])
def test_el_nombre_de_la_clave_es_obligatorio_y_corto(web, label):
    r = _post(web, "claves", label=label, contrasena_actual="bien")
    assert "Escribe un nombre" in r.text and web.creadas == [] and web.comprobaciones == 0


def test_maximo_de_claves(web, monkeypatch):
    async def _lleno(_db, **_kw):
        return None
    monkeypatch.setattr(mcp_credenciales, "crear", _lleno)
    r = _post(web, "claves", label="pc", contrasena_actual="bien")
    assert "Ya tienes 10 claves" in r.text


def test_lista_escapada_y_revocar_sin_contrasena(web):
    ahora, ident = datetime.now(UTC), uuid4()
    web.claves = [SimpleNamespace(id=ident, label="<b>pc</b>", created_at=ahora, last_used_at=None,
                                  expires_at=ahora + timedelta(days=365), con_pendientes=True)]
    html = web.cliente.get("/ui/ajustes").text
    assert "&lt;b&gt;pc&lt;/b&gt;" in html and "<b>pc</b>" not in html and "nunca" in html
    r = _post(web, f"claves/{ident}/revocar")
    assert r.status_code == 200 and web.revocadas == [ident] and web.comprobaciones == 0


@pytest.mark.skipif(shutil.which("jq") is None, reason="requiere jq")
def test_restaurar_conserva_los_ajustes_de_mcp(tmp_path):
    from tests._restaurar_produccion import ejecutar, preparar
    base = {"auth_mode": "password", "auth_username": "ana", "auth_password_hash": "h",
            "secret_key": "sk", "base_url": "", "auth_session_version": 7}
    ctx = preparar(tmp_path,
                   seguridad_actual=base | {"mcp_enabled": False, "mcp_proxy_en_mi_red": False},
                   seguridad_copia=base | {"mcp_enabled": True, "mcp_proxy_en_mi_red": True})
    r = ejecutar(ctx, extra_env={"FAKE_ENFORCE_STOP": "1"})
    assert r.returncode == 0, r.stdout + r.stderr
    log = ctx["restore"].read_text(encoding="utf-8")
    assert '"mcp_enabled":false' in log and '"mcp_proxy_en_mi_red":false' in log
    assert '"mcp_proxy_en_mi_red":true' not in log


def test_el_ejemplo_de_proxy_bloquea_mcp():
    from pathlib import Path
    guion = (Path(__file__).resolve().parents[1] / "scripts" / "_exposicion.sh").read_text("utf-8")
    bloque = guion[guion.index("Ejemplo con Caddy"):guion.index("reverse_proxy 127.0.0.1:8000")]
    assert "respond /mcp 403" in bloque


def test_tras_revocar_el_foco_va_al_mensaje(web):
    """El botón pulsado desaparece con la tarjeta: sin esto el foco vuelve al principio de la página."""
    r = _post(web, f"claves/{uuid4()}/revocar")
    assert re.search(r'<p[^>]*tabindex="-1" autofocus[^>]*>Clave revocada', r.text)
    assert "autofocus" not in web.cliente.get("/ui/ajustes").text
