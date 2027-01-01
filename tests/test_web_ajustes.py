# ruff: noqa: E501
"""
tests/test_web_ajustes.py

Suite de /ui/ajustes (D11): contrato HTTP de guardar y probar conexión.
Las rutas de "probar" nunca hablan con servicios reales en un test —
httpx se mockea para no depender de red.
"""
from __future__ import annotations

import re
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.main import app
from zascarr.services.auth import hash_password


class FakeSession:
    def __init__(self):
        self._row = MagicMock(values={})
        self.added: list = [self._row]

    async def execute(self, _statement):
        result = MagicMock()
        result.scalar_one_or_none = MagicMock(return_value=self._row)
        return result

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        return None


def _override_get_db(session):
    async def _get_db():
        yield session
    return _get_db


@pytest.fixture
def restaurar_settings():
    from zascarr.services.runtime_settings import _ALL_FIELDS
    s = get_settings()
    originales = {campo: getattr(s, campo) for campo in _ALL_FIELDS}
    yield
    for campo, valor in originales.items():
        setattr(s, campo, valor)


class TestIndex:

    def test_incluye_carpeta_de_descargas_de_transmission(self):
        client = TestClient(app)
        r = client.get("/ui/ajustes")
        assert 'name="transmission_download_dir"' in r.text
        assert "La ruta tal como la ve Transmission en la Pi" in r.text

    def test_pagina_responde_200_con_las_cuatro_integraciones(self):
        client = TestClient(app)
        r = client.get("/ui/ajustes")
        assert r.status_code == 200
        for nombre in ("Comic Vine", "Prowlarr", "Transmission", "aMule"):
            assert nombre in r.text

    def test_incluye_la_tarjeta_de_discos_de_biblioteca(self):
        r = TestClient(app).get("/ui/ajustes")
        assert r.status_code == 200
        assert "Discos de la biblioteca" in r.text
        assert "Tradición → disco" in r.text

    def test_incluye_la_seccion_de_seguridad_a6(self):
        client = TestClient(app)
        r = client.get("/ui/ajustes")
        assert "Seguridad" in r.text

    def test_lo_visible_va_en_llano_y_lo_tecnico_plegado(self):
        """Revisión visual (2026-10-20): Ajustes hablaba de .env, API, enricher, eD2k/Kad, nginx,
        403 y «entrega de mejor esfuerzo». Lo técnico sigue disponible, dentro de un <details>."""
        import re
        r = TestClient(app).get("/ui/ajustes")
        main = r.text[r.text.index("<h1>Ajustes</h1>"):r.text.index("</main>")]
        visible = re.sub(r"<details.*?</details>", "", main, flags=re.S)
        visible = re.sub(r"<[^>]+>", " ", visible)
        for jerga in (".env", "API", "enricher", "eD2k", "nginx", "403", "proxy", "mejor esfuerzo",
                      "URL"):
            assert jerga not in visible, jerga
        assert "BASE_URL" in main and "127.0.0.1" in main          # plegado, no perdido

    def test_dice_cuantas_fuentes_de_metadatos_estan_activas(self):
        r = TestClient(app).get("/ui/ajustes")
        assert re.search(r"\b\d+ de 11 fuentes de metadatos activas\.", r.text)

    def test_dice_una_vez_que_cada_tarjeta_se_guarda_por_separado(self):
        r = TestClient(app).get("/ui/ajustes")
        assert "Cada tarjeta se guarda por separado" in r.text
        assert "«Guardar» aplica solo los cambios de esta tarjeta" not in r.text

    def test_avisa_de_la_credencial_que_falta_en_una_fuente_activa(self, restaurar_settings, monkeypatch):
        s = get_settings()
        monkeypatch.setattr(s, "comicvine_enabled", True)
        monkeypatch.setattr(s, "comicvine_api_key", "")
        monkeypatch.setattr(s, "metron_enabled", True)
        monkeypatch.setattr(s, "metron_token", "")
        r = TestClient(app).get("/ui/ajustes")
        assert "Comic Vine está activa, pero le falta la clave" in r.text
        assert "Metron está activo, pero le falta el token" in r.text

    def test_el_indice_de_secciones_es_un_objetivo_tactil_comodo(self):
        from pathlib import Path

        css = (Path(__file__).resolve().parents[1] / "src" / "zascarr" / "static" / "web.css").read_text(encoding="utf-8")
        assert ".ajustes-indice a { display: inline-flex; align-items: center; min-height: 44px; }" in css

    def test_cada_casilla_va_junto_a_su_texto(self):
        from zascarr.main import STATIC_DIR
        css = (STATIC_DIR / "web.css").read_text(encoding="utf-8")
        assert ".ajustes-card label.legal-checkbox { flex-direction: row;" in css


class TestGuardar:

    def test_guardar_prowlarr_aplica_al_instante(self, restaurar_settings):
        app.dependency_overrides[get_db] = _override_get_db(FakeSession())
        try:
            client = TestClient(app)
            r = client.post("/ui/ajustes/guardar/prowlarr", data={
                "prowlarr_url": "http://prowlarr-test:9696",
                "prowlarr_api_key": "clave-test",
                "prowlarr_enabled": "true",
            })
        finally:
            app.dependency_overrides.pop(get_db, None)

        assert r.status_code == 200
        assert "guardado" in r.text.lower()
        assert get_settings().prowlarr_url == "http://prowlarr-test:9696"
        assert get_settings().prowlarr_enabled is True


class TestGuardarSeguridad:
    """A6: nunca dejar la app en un modo que nadie pueda desbloquear."""

    def test_guardar_transmission_carpeta_valida_aplica(self, restaurar_settings):
        """B-1 (SecOps): el campo está en la whitelist y Guardar no da 500."""
        app.dependency_overrides[get_db] = _override_get_db(FakeSession())
        try:
            r = TestClient(app).post("/ui/ajustes/guardar/transmission", data={
                "transmission_url": "http://transmission-test:9091",
                "transmission_download_dir": "/media/Descargas/torrents/completos",
                "transmission_enabled": "true",
            })
        finally:
            app.dependency_overrides.pop(get_db, None)
        assert r.status_code == 200
        assert get_settings().transmission_download_dir == "/media/Descargas/torrents/completos"

    def test_activar_password_sin_ninguna_contrasena_no_guarda(self, restaurar_settings):
        app.dependency_overrides[get_db] = _override_get_db(FakeSession())
        try:
            client = TestClient(app)
            r = client.post("/ui/ajustes/guardar/seguridad", data={
                "auth_mode": "password", "auth_password": "", "base_url": "",
            })
        finally:
            app.dependency_overrides.pop(get_db, None)

        assert r.status_code == 200
        assert "contraseña" in r.text.lower()
        assert get_settings().auth_mode == "none"  # no se llegó a aplicar

    def test_activar_user_password_sin_usuario_no_guarda(self, restaurar_settings):
        app.dependency_overrides[get_db] = _override_get_db(FakeSession())
        try:
            client = TestClient(app)
            r = client.post("/ui/ajustes/guardar/seguridad", data={
                "auth_mode": "user_password", "auth_username": "", "auth_password": "contrasena-larga", "base_url": "",
            })
        finally:
            app.dependency_overrides.pop(get_db, None)

        assert r.status_code == 200
        assert "usuario" in r.text.lower()
        assert get_settings().auth_mode == "none"

    def test_activar_password_con_contrasena_la_guarda_hasheada(self, restaurar_settings):
        app.dependency_overrides[get_db] = _override_get_db(FakeSession())
        try:
            client = TestClient(app)
            r = client.post("/ui/ajustes/guardar/seguridad", data={
                "auth_mode": "password", "auth_password": "contrasena-larga",
                "auth_password_repetida": "contrasena-larga", "base_url": "",
            })
        finally:
            app.dependency_overrides.pop(get_db, None)

        assert r.status_code == 200
        assert "guardado" in r.text.lower()
        assert get_settings().auth_mode == "password"
        assert get_settings().auth_password_hash  # nunca la contraseña en claro
        assert "contrasena-larga" not in get_settings().auth_password_hash

    def test_modo_desconocido_da_400(self, restaurar_settings):
        client = TestClient(app)
        r = client.post("/ui/ajustes/guardar/seguridad", data={"auth_mode": "lo-que-sea"})
        assert r.status_code == 400

    # ── auth_session_version (ficha de seguridad) ─────────────────────
    def _post_seguridad(self, **campos):
        app.dependency_overrides[get_db] = _override_get_db(FakeSession())
        try:
            client = TestClient(app)
            datos = {"auth_mode": "password", "auth_username": "", "auth_password": "",
                     "base_url": "", **campos}
            # BL-OPS3 (Q-11): el formulario pide repetir la contraseña nueva; las pruebas la repiten
            datos.setdefault("auth_password_repetida", datos["auth_password"])
            return client.post("/ui/ajustes/guardar/seguridad", data=datos)
        finally:
            app.dependency_overrides.pop(get_db, None)

    def _estado_previo(self, *, auth_mode="none", auth_username="", version=3):
        # `auth_mode="none"` para que el middleware deje pasar el POST (con
        # contraseña activa redirige a /login y el TestClient seguiría el 303).
        get_settings().auth_mode = auth_mode
        get_settings().auth_username = auth_username
        get_settings().auth_password_hash = hash_password("contrasena-vieja")
        get_settings().auth_session_version = version

    def test_cambiar_la_contrasena_sube_la_version_de_sesion(self, restaurar_settings):
        """Antes, cambiar la contraseña no cerraba las sesiones abiertas."""
        self._estado_previo(auth_mode="none")

        r = self._post_seguridad(auth_mode="none", auth_password="contrasena-nueva")

        assert r.status_code == 200
        assert get_settings().auth_session_version == 4

    def test_cambiar_el_usuario_sube_la_version(self, restaurar_settings):
        self._estado_previo(auth_mode="none")

        r = self._post_seguridad(auth_mode="none", auth_username="juanjo")

        assert r.status_code == 200
        assert get_settings().auth_session_version == 4

    def test_cambiar_el_modo_sube_la_version(self, restaurar_settings):
        self._estado_previo(auth_mode="none")

        r = self._post_seguridad(auth_mode="password", auth_password="contrasena-nueva")

        assert r.status_code == 200
        assert get_settings().auth_session_version == 4

    def test_guardar_sin_cambios_no_sube_la_version(self, restaurar_settings):
        self._estado_previo(auth_mode="none")

        r = self._post_seguridad(auth_mode="none")

        assert r.status_code == 200
        assert get_settings().auth_session_version == 3

    def test_cambiar_la_contrasena_reemite_la_cookie_con_la_version_nueva(self, restaurar_settings):
        """Quien cambia la contraseña conserva SU sesión; sin re-emitir la cookie,
        su siguiente clic le llevaría a /login sin explicación."""
        from zascarr.services.auth import COOKIE_NAME, sesion_valida
        self._estado_previo(auth_mode="none")
        get_settings().secret_key = "clave-de-prueba"

        r = self._post_seguridad(auth_mode="none", auth_password="contrasena-nueva")

        assert r.status_code == 200
        assert get_settings().auth_session_version == 4
        cookie = r.cookies[COOKIE_NAME]
        assert sesion_valida(cookie, "clave-de-prueba", 4) is True

    def test_guardar_sin_cambios_no_reemite_cookie(self, restaurar_settings):
        from zascarr.services.auth import COOKIE_NAME
        self._estado_previo(auth_mode="none")
        get_settings().secret_key = "clave-de-prueba"

        r = self._post_seguridad(auth_mode="none")

        assert r.status_code == 200
        assert COOKIE_NAME not in r.cookies

    # ── Longitud mínima de contraseña (OWASP) ─────────────────────────
    def test_contrasena_corta_no_se_guarda(self, restaurar_settings):
        self._estado_previo(auth_mode="none")

        r = self._post_seguridad(auth_mode="password", auth_password="corta")

        assert r.status_code == 200
        assert "12 caracteres" in r.text
        assert get_settings().auth_mode == "none"   # no se llegó a aplicar

    def test_contrasena_de_12_a_14_se_guarda_con_aviso(self, restaurar_settings):
        self._estado_previo(auth_mode="none")

        r = self._post_seguridad(auth_mode="password", auth_password="docecaracter")

        assert r.status_code == 200
        assert "guardado" in r.text.lower()
        assert "15 caracteres" in r.text            # aviso de contraseña corta


class TestProbar:

    @staticmethod
    def _cliente_falso(monkeypatch, responder):
        """Sustituye el cliente HTTP por uno con transporte simulado (streaming de RES-3)."""
        import httpx
        from httpx import AsyncClient as ClienteReal

        def fabrica(**kw):
            kw["transport"] = httpx.MockTransport(responder)
            return ClienteReal(**kw)

        monkeypatch.setattr("zascarr.web.ajustes.httpx.AsyncClient", fabrica)

    def test_comic_vine_sin_clave_falla_sin_llamar_a_la_red(self):
        client = TestClient(app)
        r = client.post("/ui/ajustes/probar/comic-vine", data={"comicvine_api_key": ""})
        assert "✗" in r.text
        assert "Falta la clave" in r.text

    def test_transmission_respuesta_no_json_no_revienta(self, monkeypatch):
        """m-1 de SecOps: 200 que no es JSON no puede dar 500."""
        import httpx

        self._cliente_falso(monkeypatch, lambda _r: httpx.Response(200, text="<html>no json</html>"))
        r = TestClient(app).post("/ui/ajustes/probar/transmission", data={
            "transmission_url": "http://transmission-test:9091",
            "transmission_download_dir": "/media/Descargas/torrents/completos",
        })
        assert r.status_code == 200
        assert "no es JSON" in r.text

    def test_transmission_arguments_o_download_dir_anomalos_no_revientan(self, monkeypatch):
        """m-1 residual de SecOps: JSON objeto con arguments/ download-dir de tipo raro."""
        import httpx

        for anomala in (
            {"result": "success", "arguments": "x"},
            {"result": "success", "arguments": {"download-dir": 123}},
        ):
            self._cliente_falso(monkeypatch, lambda _r, datos=anomala: httpx.Response(200, json=datos))
            r = TestClient(app).post("/ui/ajustes/probar/transmission", data={
                "transmission_url": "http://transmission-test:9091",
                "transmission_download_dir": "/media/Comics",
            })
            assert r.status_code == 200
            assert "respuesta inesperada" in r.text

    def test_transmission_carpeta_raiz_no_es_valida(self):
        r = TestClient(app).post("/ui/ajustes/probar/transmission", data={
            "transmission_url": "http://transmission-test:9091",
            "transmission_download_dir": "/",
        })
        assert r.status_code == 200
        assert "no la raíz" in r.text

    def test_comic_vine_conexion_correcta(self, monkeypatch):
        import httpx

        self._cliente_falso(monkeypatch, lambda _r: httpx.Response(200, json={"error": "OK"}))
        client = TestClient(app)
        r = client.post("/ui/ajustes/probar/comic-vine",
                        data={"comicvine_api_key": "clave-valida"})
        assert "✓" in r.text
        assert "Conexión correcta" in r.text

    def test_la_prueba_de_comic_vine_manda_el_user_agent_de_zascarr(self, monkeypatch):
        """Bug real (2026-11-09): GameSpot bloquea con 403 el User-Agent genérico de httpx
        (`python-httpx/…`). Debe mandar el MISMO User-Agent que el cliente real."""
        import httpx

        capturado: dict = {}

        def responder(request: httpx.Request) -> httpx.Response:
            capturado["ua"] = request.headers.get("user-agent")
            return httpx.Response(200, json={"error": "OK"})

        self._cliente_falso(monkeypatch, responder)
        client = TestClient(app)
        r = client.post(
            "/ui/ajustes/probar/comic-vine", data={"comicvine_api_key": "clave-valida"})
        assert "Conexión correcta" in r.text
        assert capturado["ua"] == "ZascArr/0.1"

    def test_comic_vine_401_lo_dice_como_clave_rechazada(self, monkeypatch):
        import httpx

        self._cliente_falso(monkeypatch, lambda _r: httpx.Response(401))
        client = TestClient(app)
        r = client.post(
            "/ui/ajustes/probar/comic-vine", data={"comicvine_api_key": "clave-mala"})
        assert "✗" in r.text
        assert "rechazó la clave (HTTP 401)" in r.text

    def test_comic_vine_403_habla_del_bloqueo_anti_bots_y_de_la_vpn(self, monkeypatch):
        """El 403 de GameSpot no significa «clave mala»: es su protección contra programas o la
        red. El mensaje no debe hacer pensar que la clave está mal y debe decir qué probar."""
        import httpx

        self._cliente_falso(monkeypatch, lambda _r: httpx.Response(403))
        client = TestClient(app)
        r = client.post("/ui/ajustes/probar/comic-vine",
                        data={"comicvine_api_key": "clave-valida"})
        assert "✗" in r.text
        assert "bloqueó la conexión (HTTP 403)" in r.text
        assert "protección contra programas" in r.text and "VPN" in r.text

    def test_prowlarr_clave_rechazada(self):
        respuesta = MagicMock(status_code=401)
        with patch("httpx.AsyncClient.get", AsyncMock(return_value=respuesta)):
            client = TestClient(app)
            r = client.post("/ui/ajustes/probar/prowlarr", data={
                "prowlarr_url": "http://x:9696", "prowlarr_api_key": "mala",
            })
        assert "✗" in r.text
        assert "rechazada" in r.text

    def test_conexion_rechazada_sugiere_ufw_y_bind_del_servicio(self):
        """Bug real, reportado: Prowlarr/Transmission/aMule fallaban con
        "no se pudo conectar" sin pista, mientras Comic Vine (host externo)
        funcionaba. Primera hipótesis (bind en 127.0.0.1) descartada con
        datos reales del usuario (ss -tlnp mostraba 0.0.0.0); causa real
        confirmada: ufw con reglas "solo LAN" que no incluyen la subred
        del puente de Docker. La pista cubre ambas causas."""
        import httpx as httpx_module
        with patch("httpx.AsyncClient.get", AsyncMock(side_effect=httpx_module.ConnectError("refused"))):
            client = TestClient(app)
            r = client.post("/ui/ajustes/probar/prowlarr", data={
                "prowlarr_url": "http://host.docker.internal:9696", "prowlarr_api_key": "clave",
            })
        assert "✗" in r.text
        assert "ufw" in r.text
        assert "0.0.0.0" in r.text
        assert "ss -tlnp" in r.text
        # A10: la subred no se adivina desde el contenedor — se manda al
        # diagnóstico, que la lee del propio Docker en el host.
        assert "diagnostico-red.sh" in r.text
        assert "172.16.0.0/12" not in r.text

    def test_error_http_normal_no_lleva_la_pista_de_bind(self):
        """Un 401/500 real significa que SÍ se llegó al servicio — la
        pista de "revisa el bind" solo confundiría ahí."""
        respuesta = MagicMock(status_code=500)
        with patch("httpx.AsyncClient.get", AsyncMock(return_value=respuesta)):
            client = TestClient(app)
            r = client.post("/ui/ajustes/probar/prowlarr", data={
                "prowlarr_url": "http://x:9696", "prowlarr_api_key": "clave",
            })
        assert "✗" in r.text
        assert "0.0.0.0" not in r.text


class TestAvisos:
    """E4: validación al guardar, botón de prueba con la causa y sin secretos."""

    def _post_guardar(self, **campos):
        app.dependency_overrides[get_db] = _override_get_db(FakeSession())
        try:
            client = TestClient(app)
            return client.post("/ui/ajustes/guardar/avisos", data={
                "webhook_type": "generic", "webhook_url": "https://ntfy.sh/mi-tema",
                "webhook_enabled": "true", **campos,
            })
        finally:
            app.dependency_overrides.pop(get_db, None)

    def test_tipo_desconocido_se_rechaza_al_guardar(self, restaurar_settings):
        r = self._post_guardar(webhook_type="ntfyy")
        assert r.status_code == 200
        assert "no reconocido" in r.text
        assert "ntfyy" in r.text

    def test_url_no_http_se_rechaza(self, restaurar_settings):
        r = self._post_guardar(webhook_url="file:///etc/passwd")
        assert "http://" in r.text

    def test_url_sin_host_se_rechaza(self, restaurar_settings):
        r = self._post_guardar(webhook_url="https://")
        assert "http://" in r.text

    def test_guardar_valido_aplica_y_guarda_el_recuento(self, restaurar_settings):
        r = self._post_guardar(webhook_incluir_nombres="true")
        assert "guardado" in r.text.lower()
        assert get_settings().webhook_url == "https://ntfy.sh/mi-tema"
        assert get_settings().webhook_incluir_nombres is True

    def test_sin_marcar_no_incluye_nombres(self, restaurar_settings):
        r = self._post_guardar()
        assert "guardado" in r.text.lower()
        assert get_settings().webhook_incluir_nombres is False

    def test_probar_avisos_muestra_la_causa_sin_el_token(self, restaurar_settings, monkeypatch):
        import httpx as _httpx
        token = "123456789:AA-token-distintivo-de-prueba"
        get_settings().webhook_type = "telegram"
        get_settings().webhook_url = ""
        get_settings().webhook_token = token
        get_settings().webhook_chat_id = "42"

        async def _falla(self, titulo, cuerpo):
            # En crudo, el error llevaría la URL con el token dentro.
            raise _httpx.ConnectError(f"https://api.telegram.org/bot{token}/sendMessage")

        monkeypatch.setattr("zascarr.services.notifier.Notifier._post", _falla)
        r = TestClient(app).post("/ui/ajustes/probar/avisos", data={
            "webhook_type": "telegram", "webhook_url": "", "webhook_chat_id": "42",
        })

        assert r.status_code == 200
        assert "ConnectError" in r.text
        assert token not in r.text
        assert "AA-token-distintivo" not in r.text

    def test_probar_avisos_usa_la_url_del_formulario(self, restaurar_settings, monkeypatch):
        """Si no, quien cambia la URL y prueba sin guardar probaría la vieja."""
        import httpx as _httpx
        get_settings().webhook_type = "generic"
        get_settings().webhook_url = "https://guardada.test/vieja"
        capturadas = []

        def handler(peticion):
            capturadas.append(peticion)
            return _httpx.Response(200)

        real = _httpx.AsyncClient
        monkeypatch.setattr(
            "zascarr.services.notifier.httpx.AsyncClient",
            lambda *a, **k: real(transport=_httpx.MockTransport(handler)),
        )
        r = TestClient(app).post("/ui/ajustes/probar/avisos", data={
            "webhook_type": "generic", "webhook_url": "https://formulario.test/nueva",
        })

        assert r.status_code == 200
        assert "enviado" in r.text.lower()
        assert [str(c.url) for c in capturadas] == ["https://formulario.test/nueva"]

    def test_probar_avisos_usa_el_secreto_guardado_si_el_campo_llega_vacio(
            self, restaurar_settings, monkeypatch):
        """Convención D11: la UI nunca rellena el secreto, así que el guardado
        hace de reserva."""
        import httpx as _httpx
        get_settings().webhook_type = "ntfy"
        get_settings().webhook_url = "https://ntfy.test/tema"
        get_settings().webhook_token = "token-guardado"
        cabeceras = []

        def handler(peticion):
            cabeceras.append(peticion.headers.get("authorization"))
            return _httpx.Response(200)

        real = _httpx.AsyncClient
        monkeypatch.setattr(
            "zascarr.services.notifier.httpx.AsyncClient",
            lambda *a, **k: real(transport=_httpx.MockTransport(handler)),
        )
        TestClient(app).post("/ui/ajustes/probar/avisos", data={
            "webhook_type": "ntfy", "webhook_url": "https://ntfy.test/tema",
            "webhook_token": "",
        })

        assert cabeceras == ["Bearer token-guardado"]

    def test_probar_avisos_rechaza_tipo_desconocido(self, restaurar_settings):
        r = TestClient(app).post("/ui/ajustes/probar/avisos", data={
            "webhook_type": "ntfyy", "webhook_url": "https://x.test/y",
        })
        assert r.status_code == 200
        assert "no reconocido" in r.text

    def test_probar_avisos_rechaza_url_no_http(self, restaurar_settings):
        r = TestClient(app).post("/ui/ajustes/probar/avisos", data={
            "webhook_type": "generic", "webhook_url": "file:///etc/passwd",
        })
        assert r.status_code == 200
        assert "http://" in r.text

    def test_probar_avisos_exito(self, restaurar_settings, monkeypatch):
        from zascarr.services.notifier import ResultadoEnvio

        async def _ok(self):
            return ResultadoEnvio(ok=True)

        monkeypatch.setattr("zascarr.services.notifier.Notifier.aviso_de_prueba", _ok)
        r = TestClient(app).post("/ui/ajustes/probar/avisos", data={
            "webhook_type": "generic", "webhook_url": "https://x.test/y",
        })

        assert r.status_code == 200
        assert "enviado" in r.text.lower()

    @pytest.mark.sin_origen
    def test_probar_avisos_cross_site_se_rechaza(self, restaurar_settings, monkeypatch):
        """La ruta de prueba es un POST a /ui/*: se rechaza como los demás."""
        settings = get_settings().model_copy(update={"auth_mode": "none", "secret_key": "s"})
        monkeypatch.setattr("zascarr.services.auth.get_settings", lambda: settings)
        client = TestClient(app, base_url="http://127.0.0.1:8000")

        r = client.post("/ui/ajustes/probar/avisos", headers={"Origin": "https://mal.example"})

        assert r.status_code == 403


class TestCarpetasCompartidas:
    def test_la_pagina_muestra_la_seccion_y_las_raices_conocidas(self):
        s = get_settings()
        r = TestClient(app).get("/ui/ajustes")
        assert r.status_code == 200
        assert "Archivos compartidos" in r.text
        assert 'name="carpetas_compartidas"' in r.text
        assert str(s.library_path) in r.text
        assert str(s.downloads_path) in r.text
        assert "no puede saber si un archivo se comparte" in r.text

    def test_guardar_solo_acepta_raices_conocidas_y_aplica(self, restaurar_settings):
        s = get_settings()
        app.dependency_overrides[get_db] = _override_get_db(FakeSession())
        try:
            r = TestClient(app).post("/ui/ajustes/guardar/compartidos", data={
                "carpetas_compartidas": [
                    str(s.library_path), str(s.downloads_path), "/etc/passwd", "../fuera",
                ],
            })
        finally:
            app.dependency_overrides.pop(get_db, None)
        assert r.status_code == 200 and "guardado" in r.text.lower()
        assert r.headers.get("cache-control") == "no-store"
        assert s.carpetas_compartidas == [str(s.library_path), str(s.downloads_path)]

    def test_guardar_sin_ninguna_raiz_deja_lista_vacia(self, restaurar_settings):
        s = get_settings()
        s.carpetas_compartidas = [str(s.library_path)]
        app.dependency_overrides[get_db] = _override_get_db(FakeSession())
        try:
            r = TestClient(app).post("/ui/ajustes/guardar/compartidos", data={})
        finally:
            app.dependency_overrides.pop(get_db, None)
        assert r.status_code == 200
        assert s.carpetas_compartidas == []


class TestPresupuestoDeTextoYAcessibilidad:
    """U21: la frase de entrada y cada descripción de tarjeta caben en 20 palabras; el aviso de
    fuentes heredadas es un aviso (no un párrafo suelto), el enlace de la clave existe y las
    tarjetas están agrupadas en tres secciones."""

    @staticmethod
    def _texto(fragmento: str) -> str:
        return re.sub(r"<[^>]+>", " ", fragmento)

    def test_la_frase_de_entrada_y_las_descripciones_caben_en_20_palabras(self):
        r = TestClient(app).get("/ui/ajustes")
        entrada = re.search(r'<p class="subtitle">(.*?)</p>', r.text, re.S).group(1)
        assert len(self._texto(entrada).split()) <= 20
        descripciones = re.findall(r'<p class="ajustes-desc">(.*?)</p>', r.text, re.S)
        assert len(descripciones) >= 6
        for desc in descripciones:
            assert len(self._texto(desc).split()) <= 20, desc

    def test_el_enlace_para_conseguir_la_clave_de_comic_vine(self):
        r = TestClient(app).get("/ui/ajustes")
        assert 'href="https://comicvine.gamespot.com/api/"' in r.text
        assert 'rel="noopener noreferrer"' in r.text

    def test_las_tarjetas_estan_agrupadas_en_tres_secciones(self):
        r = TestClient(app).get("/ui/ajustes")
        for ancla in ('id="ajustes-fuentes"', 'id="ajustes-descargas"', 'id="ajustes-propio"'):
            assert ancla in r.text

    def test_el_aviso_de_fuentes_heredadas_es_un_aviso(self):
        """El aviso de compatibilidad ya no es un párrafo de texto plano: es un aviso ámbar."""
        r = TestClient(app).get("/ui/ajustes")
        assert 'id="aviso-fuentes-heredadas"' not in r.text      # sin heredadas, no hay aviso
        # (el caso con heredadas se prueba en test_fuentes_apagadas_por_defecto.py)


class TestNombresDeArchivo:
    def test_la_pagina_muestra_seccion_preset_y_ejemplo(self):
        r = TestClient(app).get("/ui/ajustes")
        assert r.status_code == 200
        assert "Nombres de archivo" in r.text
        assert 'name="naming_preset"' in r.text
        assert "archivos que organices a partir de ahora" in r.text
        for ejemplo in ("La Patrulla #003", "La Patrulla #03", "Akira v01",
                        "Thorgal T01", "Mortadelo nº 01",
                        "La Patrulla #003 - Corte de los búhos"):
            assert ejemplo in r.text
        assert "no se renombra" in r.text

    def test_guardar_aplica_al_instante_y_no_pisa_padding(self, restaurar_settings):
        s = get_settings()
        s.naming_padding = 7
        app.dependency_overrides[get_db] = _override_get_db(FakeSession())
        try:
            r = TestClient(app).post("/ui/ajustes/guardar/nombres", data={
                "naming_enabled": "true", "naming_preset": "compacto",
                "naming_padding": "2",
            })
        finally:
            app.dependency_overrides.pop(get_db, None)
        assert r.status_code == 200 and "guardado" in r.text.lower()
        assert s.naming_enabled is True
        assert s.naming_preset == "compacto"
        assert s.naming_padding == 7

    def test_preset_invalido_no_guarda(self, restaurar_settings):
        s = get_settings()
        antes = s.naming_preset
        app.dependency_overrides[get_db] = _override_get_db(FakeSession())
        try:
            r = TestClient(app).post("/ui/ajustes/guardar/nombres", data={
                "naming_enabled": "true", "naming_preset": "inventado",
            })
        finally:
            app.dependency_overrides.pop(get_db, None)
        assert r.status_code == 200 and "no existe" in r.text
        assert s.naming_preset == antes


class TestBlogRss:
    def test_pagina_muestra_seccion_sin_url_por_defecto(self):
        r = TestClient(app).get("/ui/ajustes")
        assert r.status_code == 200
        assert "Blog o RSS" in r.text
        assert 'name="blog_feed_url"' in r.text
        assert "Solo se aceptan enlaces" in r.text

    def test_guardar_url_valida_y_activar(self, restaurar_settings):
        app.dependency_overrides[get_db] = _override_get_db(FakeSession())
        try:
            r = TestClient(app).post("/ui/ajustes/guardar/blog", data={
                "blog_feed_enabled": "true",
                "blog_feed_name": "Mi blog",
                "blog_feed_url": "https://blog.example/feed.xml",
            })
        finally:
            app.dependency_overrides.pop(get_db, None)
        assert r.status_code == 200 and "guardado" in r.text.lower()
        s = get_settings()
        assert s.blog_feed_enabled is True
        assert s.blog_feed_url == "https://blog.example/feed.xml"
        assert s.blog_feed_name == "Mi blog"

    def test_url_invalida_no_guarda(self, restaurar_settings):
        s = get_settings()
        antes = s.blog_feed_url
        app.dependency_overrides[get_db] = _override_get_db(FakeSession())
        try:
            r = TestClient(app).post("/ui/ajustes/guardar/blog", data={
                "blog_feed_enabled": "true", "blog_feed_url": "javascript:alert(1)"})
        finally:
            app.dependency_overrides.pop(get_db, None)
        assert r.status_code == 200 and "http://" in r.text
        assert s.blog_feed_url == antes

    def test_activo_sin_url_no_guarda(self, restaurar_settings):
        s = get_settings()
        s.blog_feed_enabled = False
        app.dependency_overrides[get_db] = _override_get_db(FakeSession())
        try:
            r = TestClient(app).post("/ui/ajustes/guardar/blog", data={
                "blog_feed_enabled": "true", "blog_feed_url": ""})
        finally:
            app.dependency_overrides.pop(get_db, None)
        assert r.status_code == 200 and "dirección" in r.text.lower()
        assert s.blog_feed_enabled is False


    def test_url_privada_o_puerto_no_estandar_no_guarda(self, restaurar_settings):
        s = get_settings()
        antes = s.blog_feed_url
        for mala in ("http://127.0.0.1/feed.xml", "https://blog.example:8080/feed.xml",
                     "http://localhost/feed.xml"):
            app.dependency_overrides[get_db] = _override_get_db(FakeSession())
            try:
                r = TestClient(app).post("/ui/ajustes/guardar/blog", data={
                    "blog_feed_enabled": "true", "blog_feed_url": mala})
            finally:
                app.dependency_overrides.pop(get_db, None)
            assert r.status_code == 200 and "no es válida" in r.text
            assert s.blog_feed_url == antes


    def test_importacion_guarda_los_dos_interruptores(self, restaurar_settings):
        app.dependency_overrides[get_db] = _override_get_db(FakeSession())
        try:
            r = TestClient(app).post("/ui/ajustes/guardar/importacion", data={
                "import_create_missing_issue": "true",
                "import_convert_cbr": "true",
            })
        finally:
            app.dependency_overrides.pop(get_db, None)
        assert r.status_code == 200 and "guardado" in r.text.lower()
        s = get_settings()
        assert s.import_create_missing_issue is True
        assert s.import_convert_cbr is True


class TestUxa14bErroresJuntoAlCampo:
    """UXA-14b (#1257): el error de validación vive junto a su campo, con el resumen A1 si hay
    más de uno; el bloque de campos se repinta fuera de banda (OOB) sin sustituir el formulario
    ni perder el foco del botón. Los valores válidos se conservan y los secretos no vuelven."""

    def _post(self, ruta: str, data: dict):
        app.dependency_overrides[get_db] = _override_get_db(FakeSession())
        try:
            return TestClient(app).post(ruta, data=data)
        finally:
            app.dependency_overrides.pop(get_db, None)

    def test_las_cinco_tarjetas_tienen_su_bloque_de_campos(self):
        r = TestClient(app).get("/ui/ajustes")
        assert r.status_code == 200
        for tarjeta in ("avisos", "blog", "nombres", "transmission", "foro"):
            assert f'id="campos-{tarjeta}"' in r.text, tarjeta

    def test_avisos_dos_errores_van_al_campo_y_al_resumen(self, restaurar_settings):
        r = self._post("/ui/ajustes/guardar/avisos", {
            "webhook_type": "ntfyy", "webhook_url": "file:///etc/passwd",
            "webhook_chat_id": "123", "webhook_enabled": "true",
        })
        assert 'id="campos-avisos"' in r.text and 'hx-swap-oob="true"' in r.text
        assert 'id="campo-webhook_type"' in r.text and 'aria-invalid="true"' in r.text
        assert 'id="error-webhook_type"' in r.text
        assert 'id="campo-webhook_url"' in r.text and 'id="error-webhook_url"' in r.text
        assert 'id="resumen-errores-avisos"' in r.text
        assert 'href="#campo-webhook_type"' in r.text
        assert 'href="#campo-webhook_url"' in r.text
        assert 'autofocus' in r.text
        # Valores válidos enviados: el chat ID sigue en el bloque repintado.
        assert 'value="123"' in r.text

    def test_avisos_un_solo_error_enfoca_el_campo_sin_resumen(self, restaurar_settings):
        r = self._post("/ui/ajustes/guardar/avisos", {
            "webhook_type": "ntfyy", "webhook_url": "https://ntfy.sh/mi-tema",
        })
        assert 'id="campo-webhook_type"' in r.text
        assert 'resumen-errores-avisos' not in r.text
        assert 'aria-invalid="true"' in r.text
        assert 'autofocus' in r.text

    def test_avisos_no_devuelve_el_token(self, restaurar_settings):
        r = self._post("/ui/ajustes/guardar/avisos", {
            "webhook_type": "ntfyy", "webhook_url": "https://ntfy.sh/mi-tema",
            "webhook_token": "TOKEN-QUE-NO-DEBE-VOLVER",
        })
        assert "TOKEN-QUE-NO-DEBE-VOLVER" not in r.text
        bloque = r.text.split('id="campos-avisos"', 1)[1]
        assert 'name="webhook_token"' in bloque
        assert 'value="TOKEN-QUE-NO-DEBE-VOLVER"' not in bloque

    def test_blog_error_junto_a_la_direccion_y_conserva_lo_valido(self, restaurar_settings):
        r = self._post("/ui/ajustes/guardar/blog", {
            "blog_feed_enabled": "true", "blog_feed_name": "Mi blog",
            "blog_feed_url": "javascript:alert(1)",
        })
        assert 'id="campos-blog"' in r.text and 'hx-swap-oob="true"' in r.text
        assert 'id="campo-blog_feed_url"' in r.text and 'aria-invalid="true"' in r.text
        assert 'id="error-blog_feed_url"' in r.text
        assert 'value="Mi blog"' in r.text
        assert 'name="blog_feed_enabled" value="true" checked' in r.text

    def test_nombres_error_en_el_selector(self, restaurar_settings):
        r = self._post("/ui/ajustes/guardar/nombres", {
            "naming_enabled": "true", "naming_preset": "inventado",
        })
        assert 'id="campos-nombres"' in r.text and 'hx-swap-oob="true"' in r.text
        assert 'id="campo-naming_preset"' in r.text and 'aria-invalid="true"' in r.text
        assert 'id="error-naming_preset"' in r.text
        assert 'name="naming_enabled" value="true" checked' in r.text

    def test_transmission_error_en_la_carpeta(self, restaurar_settings):
        r = self._post("/ui/ajustes/guardar/transmission", {
            "transmission_url": "http://transmission-test:9091",
            "transmission_username": "usuario",
            "transmission_download_dir": "media/Descargas",
            "transmission_enabled": "true",
        })
        assert 'id="campos-transmission"' in r.text and 'hx-swap-oob="true"' in r.text
        assert 'id="campo-transmission_download_dir"' in r.text
        assert 'id="error-transmission_download_dir"' in r.text
        assert 'value="http://transmission-test:9091"' in r.text
        assert 'value="usuario"' in r.text

    def test_foro_error_no_devuelve_credenciales_de_la_url(self, restaurar_settings):
        r = self._post("/ui/ajustes/guardar/foro", {
            "forum_url": "http://usuario:secreto@foro.example/forum?s=sesion",
            "forum_username": "lector", "forum_enabled": "true",
        })
        assert 'id="campos-foro"' in r.text and 'hx-swap-oob="true"' in r.text
        assert 'id="campo-forum_url"' in r.text
        assert 'id="error-forum_url"' in r.text
        assert "secreto" not in r.text and "sesion" not in r.text
        assert 'value="lector"' in r.text

    def test_un_guardado_valido_repinta_los_campos_sin_errores(self, restaurar_settings):
        r = self._post("/ui/ajustes/guardar/avisos", {
            "webhook_type": "ntfy", "webhook_url": "https://ntfy.sh/mi-tema",
            "webhook_enabled": "true",
        })
        assert "guardado" in r.text.lower()
        assert 'id="campos-avisos"' in r.text and 'hx-swap-oob="true"' in r.text
        assert "aria-invalid" not in r.text
        assert "resumen-errores-avisos" not in r.text
