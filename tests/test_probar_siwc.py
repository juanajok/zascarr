"""BL-IA04 §3 (puerta V0): el script de prueba manual de «Sign in with ChatGPT». Sin red."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

_RUTA = Path(__file__).resolve().parents[1] / "scripts" / "medicion" / "probar_siwc.py"
_spec = importlib.util.spec_from_file_location("probar_siwc", _RUTA)
siwc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(siwc)

CODIGO, ACCESO, RENOVACION = "codigo-SECRETO", "acceso-SECRETO", "renovacion-SECRETO"
ID_TOKEN = "eyJhbGciOiJSUzI1NiIsImtpZCI6ImsxIn0.e30.firma-SECRETA"
PLAN = "chatgpt.tokens.use.direct"


def _sse(texto: str, final: str = "response.completed") -> list[bytes]:
    eventos = [{"type": "response.output_text.delta", "delta": texto}, {"type": final}]
    return [f"data: {json.dumps(e)}\n".encode() for e in eventos]


class Doble:
    """Hace de auth.openai.com y api.openai.com; apunta lo que se le pide."""

    def __init__(self, *, permisos: str = PLAN, sse=None, estado_respuesta: int = 200):
        self.pedidas: list[tuple[str, str, bytes]] = []
        self.permisos = permisos
        self.sse = sse if sse is not None else _sse('{"tipo":"abstencion"}')
        self.estado_respuesta = estado_respuesta

    def __call__(self, metodo, url, cabeceras, cuerpo):
        self.pedidas.append((metodo, url, cuerpo or b""))
        ruta = urlsplit(url).path
        if ruta.endswith("openid-configuration"):
            return 200, [json.dumps({
                "revocation_endpoint": "https://auth.openai.com/oauth/revoke",
                "jwks_uri": "https://auth.openai.com/jwks"}).encode()]
        if ruta.endswith("/oauth/token"):
            return 200, [json.dumps({"access_token": ACCESO, "refresh_token": RENOVACION,
                                     "id_token": ID_TOKEN, "scope": self.permisos,
                                     "expires_in": 3600}).encode()]
        if ruta == "/v1/models":
            return 200, [json.dumps({"models": [
                {"slug": "oculto", "visibility": "hide", "display_name": "O"},
                {"slug": "modelo-a", "visibility": "list", "display_name": "A"}]}).encode()]
        if ruta == "/v1/responses":
            return self.estado_respuesta, self.sse
        return 200, [b""]

    def rutas(self):
        return [urlsplit(u).path for _, u, _ in self.pedidas]


def _pegar(enlace: str, **cambios) -> str:
    estado = parse_qs(urlsplit(enlace).query)["state"][0]
    p = {"code": CODIGO, "state": estado, "client_id": "oaiapp_1", **cambios}
    return "http://127.0.0.1:1455/auth/callback?" + "&".join(f"{k}={v}" for k, v in p.items())


def _correr(doble, pegar=_pegar, **kw):
    lineas: list[str] = []
    enlaces: list[str] = []

    def escribir(texto):
        lineas.append(texto)
        if texto.startswith("https://auth.openai.com/"):
            enlaces.append(texto)

    codigo = siwc.probar(pedir=doble, escribir=escribir, leer=lambda _: pegar(enlaces[0]), **kw)
    return codigo, "\n".join(lineas), enlaces


def test_el_enlace_lleva_los_parametros_del_contrato():
    _, _, (enlace,) = _correr(Doble())
    q = {k: v[0] for k, v in parse_qs(urlsplit(enlace).query).items()}
    assert enlace.startswith("https://auth.openai.com/api/accounts/authorize?")
    assert q["client_id"] == "dynamic_agent_client" and q["agent_name_hint"] == "ZascArr"
    assert q["redirect_uri"] == "http://127.0.0.1:1455/auth/callback"
    assert q["response_type"] == "code" and q["code_challenge_method"] == "S256"
    assert q["resource"] == "https://api.openai.com/v1"
    assert q["ext_agent_host_id"].startswith("urn:uuid:")
    assert q["state"] and q["nonce"] and q["code_challenge"]
    assert q["scope"].split() == ["openid", "offline_access", "resource.invoke", PLAN]


def test_con_perfil_anade_profile_y_email():
    _, _, (enlace,) = _correr(Doble(), con_perfil=True)
    assert {"profile", "email"} <= set(parse_qs(urlsplit(enlace).query)["scope"][0].split())


@pytest.mark.parametrize("mala", [
    lambda e: _pegar(e).replace("127.0.0.1", "evil.test"),
    lambda e: _pegar(e).replace("http://", "https://"),
    lambda e: _pegar(e).replace(":1455", ":1456"),
    lambda e: _pegar(e).replace("/auth/callback", "/otra"),
    lambda e: _pegar(e, state="otro"),
    lambda e: _pegar(e, iss="https://evil.test"),
    lambda e: _pegar(e) + "&relleno=" + "x" * 4096,
])
def test_direccion_pegada_no_valida_no_canjea(mala):
    doble = Doble()
    codigo, salida, _ = _correr(doble, pegar=mala)
    assert codigo == 1 and "/api/accounts/oauth/token" not in doble.rutas()
    assert CODIGO not in salida


def test_prueba_completa_pasa_revoca_y_no_imprime_secretos():
    doble = Doble()
    codigo, salida, _ = _correr(doble)
    assert codigo == 0 and "RESULTADO: PASA" in salida
    for secreto in (CODIGO, ACCESO, RENOVACION, ID_TOKEN):
        assert secreto not in salida
    assert doble.rutas()[-1] == "/oauth/revoke"
    cuerpo = json.loads(next(c for _, u, c in doble.pedidas if u.endswith("/v1/responses")))
    assert set(cuerpo) == {"model", "instructions", "input", "store", "stream"}
    assert cuerpo["model"] == "modelo-a" and cuerpo["store"] is False and cuerpo["stream"] is True
    assert "A" in salida and "RS256" in salida


def test_sin_permiso_de_plan_no_pasa_ni_llama_pero_revoca():
    doble = Doble(permisos="openid")
    codigo, salida, _ = _correr(doble)
    assert codigo == 1 and "RESULTADO: NO PASA" in salida
    assert "/v1/responses" not in doble.rutas() and doble.rutas()[-1] == "/oauth/revoke"


@pytest.mark.parametrize("sse", [
    _sse('{"a":1}', "response.incomplete"),
    _sse("esto no es JSON"),
    [b'data: {"type":"response.output_text.delta","delta":"{}"}\n'],
])
def test_sin_completed_o_sin_json_no_pasa(sse):
    doble = Doble(sse=sse)
    codigo, salida, _ = _correr(doble)
    assert codigo == 1 and "RESULTADO: NO PASA" in salida and doble.rutas()[-1] == "/oauth/revoke"


def test_json_en_un_bloque_se_admite():
    codigo, _, _ = _correr(Doble(sse=_sse('```json\n{"tipo":"abstencion"}\n```')))
    assert codigo == 0


def test_un_rechazo_muestra_solo_el_codigo():
    cuerpo = json.dumps({"error": {"code": "subscription_sharing_user_not_eligible",
                                   "message": "DETALLE-PRIVADO"}}).encode()
    codigo, salida, _ = _correr(Doble(sse=[cuerpo], estado_respuesta=403))
    assert codigo == 1 and "subscription_sharing_user_not_eligible" in salida
    assert "DETALLE-PRIVADO" not in salida


def test_un_fallo_inesperado_no_imprime_su_texto():
    class Roto(Doble):
        def __call__(self, metodo, url, cabeceras, cuerpo):
            if url.endswith("/v1/models"):
                raise OSError(f"fallo con {ACCESO}")
            return super().__call__(metodo, url, cabeceras, cuerpo)

    doble = Roto()
    codigo, salida, _ = _correr(doble)
    assert codigo == 1 and ACCESO not in salida and "OSError" in salida
    assert doble.rutas()[-1] == "/oauth/revoke"


def test_la_revocacion_solo_va_a_auth_openai_com():
    class Desviado(Doble):
        def __call__(self, metodo, url, cabeceras, cuerpo):
            estado, trozos = super().__call__(metodo, url, cabeceras, cuerpo)
            if url.endswith("openid-configuration"):
                trozos = [b'{"revocation_endpoint": "https://evil.test/revoke"}']
            return estado, trozos

    doble = Desviado()
    codigo, salida, _ = _correr(doble)
    assert all(urlsplit(u).hostname in ("auth.openai.com", "api.openai.com")
               for _, u, _ in doble.pedidas)
    assert "quita el permiso" in salida.lower()


def test_los_nombres_de_modelo_no_llevan_secuencias_de_terminal():
    class Malo(Doble):
        def __call__(self, metodo, url, cabeceras, cuerpo):
            estado, trozos = super().__call__(metodo, url, cabeceras, cuerpo)
            if url.endswith("/v1/models"):
                trozos = [json.dumps({"models": [{"slug": "m", "visibility": "list",
                                                  "display_name": "\x1b[2JA"}]}).encode()]
            return estado, trozos

    _, salida, _ = _correr(Malo())
    assert "\x1b" not in salida and "Nombres: [2JA" in salida


def test_el_prompt_es_el_de_zascarr():
    from zascarr.services.ia_mensaje import PROMPT_SISTEMA

    assert siwc.PROMPT_SISTEMA == PROMPT_SISTEMA
