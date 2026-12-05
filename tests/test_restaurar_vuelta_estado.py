# ruff: noqa: E501
"""Después de restaurar, no acabar en «Algo ha fallado» (BL-OPS2, #443).

Especificación: docs/design/especificacion-BL-OPS2-tras-restaurar.md (TR-1…TR-4).
"""
from __future__ import annotations

import re
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

from zascarr.config import get_settings
from zascarr.main import app
from zascarr.services import auth as servicio_auth
from zascarr.services.ops_host import CodigoOps
from zascarr.web import copias as web_copias


def _con_password(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "auth_mode", "password")
    monkeypatch.setattr(s, "auth_password_hash", "pbkdf2_sha256$10000$00$" + "11" * 32)
    monkeypatch.setattr(s, "auth_session_version", 1)
    monkeypatch.setattr(s, "secret_key", "secreto-de-prueba-" + "x" * 32)
    return s


def _resultado(monkeypatch, codigo: CodigoOps, mensaje: str) -> str:
    monkeypatch.setattr(web_copias.restauracion, "solicitar", AsyncMock(return_value=(codigo, mensaje)))
    r = TestClient(app).post("/ui/copias/restaurar", data={
        "copia": "backup-20261205_165810", "contrasena": "x", "entiendo": "si"})
    assert r.status_code == 200
    return r.text


def test_resultado_aceptada_enlaza_a_estado(monkeypatch) -> None:  # TR-1
    html = _resultado(monkeypatch, CodigoOps.ACEPTADA, "Restauración en marcha.")
    assert "Cuando vuelva, entra: el resumen te espera." in html
    assert re.search(r'<a[^>]*href="/estado#copias"[^>]*>Ir a Estado</a>', html)
    otro = _resultado(monkeypatch, CodigoOps.PRUEBA_INVALIDA, "La contraseña no es correcta.")
    assert "Volver a Estado" in otro and "Ir a Estado" not in otro


def test_get_restaurar_sin_copia_vuelve_a_estado_sin_pedir_nada(monkeypatch) -> None:  # TR-2
    solicitar = AsyncMock(side_effect=AssertionError("no debe restaurar"))
    monkeypatch.setattr(web_copias.restauracion, "solicitar", solicitar)
    monkeypatch.setattr(web_copias.ops_host, "pedir_restaurar", MagicMock(side_effect=AssertionError("no debe pedir")))
    r = TestClient(app).get("/ui/copias/restaurar?copia=backup-20261205_165810&contrasena=x&entiendo=si",
                            follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/estado#copias"
    assert r.headers["cache-control"] == "no-store"
    assert not solicitar.called


def test_post_sin_sesion_no_deja_next_a_la_ruta_del_formulario(monkeypatch) -> None:  # TR-3
    _con_password(monkeypatch)
    cliente = TestClient(app)
    for ruta in ("/ui/copias/restaurar", "/ui/actualizar", "/ui/copias/pedir"):
        r = cliente.post(ruta, data={"x": "1"}, follow_redirects=False)
        assert r.status_code == 303, ruta
        assert r.headers["location"] == "/login?next=%2F", ruta


def test_get_sin_sesion_conserva_next(monkeypatch) -> None:  # TR-3
    _con_password(monkeypatch)
    r = TestClient(app).get("/ui/biblioteca?orden=titulo&vista=lista", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login?next=%2Fui%2Fbiblioteca%3Forden%3Dtitulo%26vista%3Dlista"


def test_htmx_sin_sesion_no_cambia(monkeypatch) -> None:  # TR-3
    _con_password(monkeypatch)
    r = TestClient(app).post("/ui/copias/pedir", headers={"HX-Request": "true", "HX-Current-URL": "/estado"})
    assert r.status_code == 200
    assert r.headers["hx-redirect"] == "/login?next=%2Festado"


def test_secuencia_tras_restaurar_no_acaba_en_405(monkeypatch) -> None:  # regresión
    s = _con_password(monkeypatch)
    cliente = TestClient(app)
    r = cliente.get("/ui/copias/restaurar", follow_redirects=False)
    assert r.status_code == 303
    destino = r.headers["location"]
    assert destino == "/login?next=%2Fui%2Fcopias%2Frestaurar"
    # Tras entrar, el navegador va a `next`: con sesión válida debe acabar en Estado, no en 405.
    cliente.cookies.set(servicio_auth.COOKIE_NAME, servicio_auth.crear_cookie_sesion(s.secret_key, 1))
    tras_entrar = cliente.get("/ui/copias/restaurar", follow_redirects=False)
    assert tras_entrar.status_code == 303
    assert tras_entrar.headers["location"] == "/estado#copias"
