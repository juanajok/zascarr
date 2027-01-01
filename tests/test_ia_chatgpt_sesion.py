"""BL-IA04, pieza A: sesión de «Sign in with ChatGPT» (especificación §4.2, §4.3, §4.6, S1–S6, S9).

Sin red: `httpx.MockTransport` hace de `auth.openai.com`. Las firmas son reales, con `openssl`.
"""
from __future__ import annotations

import asyncio
import base64
import json
import stat
import subprocess
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import structlog

from zascarr.services import ia_chatgpt as chatgpt

CODIGO, ACCESO, RENOVACION = "codigo-SECRETO", "acceso-SECRETO", "renovacion-SECRETO"
CORREO = "persona@SECRETO.test"
PLAN = "chatgpt.tokens.use.direct"
PERMISOS = f"openid offline_access resource.invoke {PLAN}"


def _b64(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).rstrip(b"=").decode()


class Clave:
    def __init__(self, carpeta: Path, bits: int):
        self.pem = carpeta / f"k{bits}.pem"
        subprocess.run(["openssl", "genrsa", "-out", str(self.pem), str(bits)],
                       check=True, capture_output=True)
        salida = subprocess.run(["openssl", "rsa", "-in", str(self.pem), "-noout", "-modulus"],
                                check=True, capture_output=True, text=True).stdout
        self.n = bytes.fromhex(salida.strip().split("=")[1])

    def jwk(self, kid: str = "k1") -> dict:
        return {"kty": "RSA", "kid": kid, "n": _b64(self.n), "e": "AQAB", "alg": "RS256"}

    def firmar(self, claims: dict, *, alg: str = "RS256", kid: str = "k1") -> str:
        cuerpo = (_b64(json.dumps({"alg": alg, "kid": kid}).encode()) + "."
                  + _b64(json.dumps(claims).encode()))
        firma = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(self.pem)],
                               input=cuerpo.encode(), check=True, capture_output=True).stdout
        return cuerpo + "." + _b64(firma)


@pytest.fixture(scope="module")
def clave(tmp_path_factory):
    return Clave(tmp_path_factory.mktemp("rsa"), 2048)


@pytest.fixture(scope="module")
def clave_corta(tmp_path_factory):
    return Clave(tmp_path_factory.mktemp("rsa_corta"), 1024)


class OpenAI:
    """El doble de `auth.openai.com`."""

    def __init__(self, clave: Clave):
        self.clave = clave
        self.pedidas: list[httpx.Request] = []
        self.nonce = ""
        self.claims: dict = {}
        self.cabecera: dict = {}
        self.permisos = PERMISOS
        self.jwk: dict | None = None
        self.renovar: tuple[int, dict] | None = None
        self.antes_de_renovar = None
        self.revocar = 200
        self.renovaciones = 0

    def __call__(self, peticion: httpx.Request) -> httpx.Response:
        self.pedidas.append(peticion)
        ruta = peticion.url.path
        if ruta.endswith("jwks.json"):
            return httpx.Response(200, json={"keys": [self.jwk or self.clave.jwk()]})
        if ruta.endswith("/revoke"):
            if self.revocar == 0:
                raise httpx.ConnectError("sin red")
            return httpx.Response(self.revocar)
        formulario = parse_qs(peticion.content.decode())
        if formulario["grant_type"] == ["authorization_code"]:
            claims = {"iss": "https://auth.openai.com", "aud": formulario["client_id"][0],
                      "sub": "usuario-1", "exp": int(time.time()) + 3600, "nonce": self.nonce,
                      "email": CORREO, **self.claims}
            return httpx.Response(200, json={
                "access_token": ACCESO, "refresh_token": RENOVACION,
                "id_token": self.clave.firmar(claims, **self.cabecera),
                "scope": self.permisos, "expires_in": 3600})
        self.renovaciones += 1
        if self.antes_de_renovar:
            self.antes_de_renovar()
        if self.renovar:
            return httpx.Response(self.renovar[0], json=self.renovar[1])
        return httpx.Response(200, json={
            "access_token": f"{ACCESO}-{self.renovaciones}",
            "refresh_token": f"{RENOVACION}-{self.renovaciones}", "expires_in": 3600})

    def cliente(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self))


@pytest.fixture
def openai(clave):
    return OpenAI(clave)


@pytest.fixture
def almacen(tmp_path):
    return chatgpt.Almacen(tmp_path / "ia")


def _q(enlace: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(enlace).query).items()}


def _pegada(enlace: str, **cambios) -> str:
    p = {"code": CODIGO, "state": _q(enlace)["state"], "client_id": "oaiapp_1", **cambios}
    cola = "&".join(f"{k}={v}" for k, v in p.items() if v is not None)
    return f"http://127.0.0.1:1455/auth/callback?{cola}"


async def _iniciar(altas, openai, almacen) -> str:
    enlace = await altas.iniciar(almacen)
    openai.nonce = _q(enlace)["nonce"]
    return enlace


async def _conectar(openai, almacen):
    altas = chatgpt.Altas()
    enlace = await _iniciar(altas, openai, almacen)
    async with openai.cliente() as http:
        return await altas.completar(_pegada(enlace), almacen=almacen, http=http)


async def _fallo_de_alta(openai, almacen, **cambios) -> str:
    altas = chatgpt.Altas()
    enlace = await _iniciar(altas, openai, almacen)
    async with openai.cliente() as http:
        with pytest.raises(chatgpt.ErrorSesion) as e:
            await altas.completar(_pegada(enlace, **cambios), almacen=almacen, http=http)
    return e.value.codigo


async def _vigente(openai, almacen, *, dentro_de: float = 3500):
    async with openai.cliente() as http:
        return await chatgpt.sesion_vigente(almacen=almacen, http=http,
                                            ahora=lambda: time.time() + dentro_de)


# --- Alta ---------------------------------------------------------------------------------------


async def test_alta_envia_los_parametros_del_contrato(openai, almacen):
    enlace = await chatgpt.Altas().iniciar(almacen)
    q = _q(enlace)
    assert enlace.startswith("https://auth.openai.com/api/accounts/authorize?")
    assert q["client_id"] == "dynamic_agent_client" and q["agent_name_hint"] == "ZascArr"
    assert q["redirect_uri"] == "http://127.0.0.1:1455/auth/callback"
    assert q["scope"] == PERMISOS and q["resource"] == "https://api.openai.com/v1"
    assert q["response_type"] == "code" and q["code_challenge_method"] == "S256"
    assert q["ext_agent_host_id"].startswith("urn:uuid:")
    assert _q(await chatgpt.Altas().iniciar(almacen))["ext_agent_host_id"] == q["ext_agent_host_id"]


async def test_alta_correcta_guarda_la_sesion_minima(openai, almacen):
    sesion = await _conectar(openai, almacen)
    assert (sesion.client_id, sesion.sub, sesion.conectada) == ("oaiapp_1", "usuario-1", True)
    canje = parse_qs(openai.pedidas[0].content.decode())
    assert canje["code"] == [CODIGO] and canje["code_verifier"][0]
    assert canje["client_id"] == ["oaiapp_1"]


@pytest.mark.parametrize("mala", [
    lambda p: p.replace("127.0.0.1", "evil.test"), lambda p: p.replace("http://", "https://"),
    lambda p: p.replace(":1455", ":1456"), lambda p: p.replace("/auth/callback", "/otra"),
    lambda p: p.replace("127.0.0.1", "u@127.0.0.1"), lambda p: p.replace("?", "#"),
    lambda p: p + "&state=otro", lambda p: p + "&x=" + "y" * 4096,
])
async def test_direccion_pegada_no_valida_se_rechaza(openai, almacen, mala):
    altas = chatgpt.Altas()
    enlace = await _iniciar(altas, openai, almacen)
    async with openai.cliente() as http:
        with pytest.raises(chatgpt.ErrorSesion) as e:
            await altas.completar(mala(_pegada(enlace)), almacen=almacen, http=http)
        assert e.value.codigo == "direccion" and openai.pedidas == []
        # No consume el alta: la persona puede volver a pegar.
        assert (await altas.completar(_pegada(enlace), almacen=almacen, http=http)).conectada


async def test_state_de_un_solo_uso(openai, almacen):
    altas = chatgpt.Altas()
    enlace = await _iniciar(altas, openai, almacen)
    async with openai.cliente() as http:
        await altas.completar(_pegada(enlace), almacen=almacen, http=http)
        with pytest.raises(chatgpt.ErrorSesion) as e:
            await altas.completar(_pegada(enlace), almacen=almacen, http=http)
    assert e.value.codigo == "caducada"


async def test_alta_caducada_se_rechaza(openai, almacen):
    reloj = [1000.0]
    altas = chatgpt.Altas(reloj=lambda: reloj[0])
    enlace = await _iniciar(altas, openai, almacen)
    reloj[0] += 601
    async with openai.cliente() as http:
        with pytest.raises(chatgpt.ErrorSesion) as e:
            await altas.completar(_pegada(enlace), almacen=almacen, http=http)
    assert e.value.codigo == "caducada" and openai.pedidas == []


async def test_iss_de_la_respuesta_distinto_se_rechaza(openai, almacen):
    assert await _fallo_de_alta(openai, almacen, iss="https://evil.test") == "direccion"


async def test_rechazo_del_usuario_no_canjea(openai, almacen):
    assert await _fallo_de_alta(openai, almacen, error="access_denied", code=None) == "rechazada"
    assert openai.pedidas == []


@pytest.mark.parametrize("claims", [
    {"iss": "https://evil.test"}, {"aud": "otra-app"}, {"exp": 1}, {"nonce": "otro"}, {"sub": ""},
])
async def test_id_token_con_emisor_audiencia_caducidad_o_nonce_malos_se_rechaza(
        openai, almacen, claims):
    openai.claims = claims
    assert await _fallo_de_alta(openai, almacen) == "identificador"
    assert almacen.leer() is None


@pytest.mark.parametrize("alg", ["none", "HS256"])
async def test_id_token_con_alg_none_o_hs256_se_rechaza(openai, almacen, alg):
    openai.cabecera = {"alg": alg}
    assert await _fallo_de_alta(openai, almacen) == "identificador"


async def test_id_token_con_kid_desconocido_o_clave_corta_se_rechaza(openai, almacen, clave_corta):
    openai.cabecera = {"kid": "otro"}
    assert await _fallo_de_alta(openai, almacen) == "identificador"
    openai.cabecera, openai.clave, openai.jwk = {}, clave_corta, clave_corta.jwk()
    assert await _fallo_de_alta(openai, almacen) == "identificador"


async def test_id_token_con_firma_de_otra_clave_se_rechaza(openai, almacen, tmp_path):
    openai.jwk = Clave(tmp_path, 2048).jwk()
    assert await _fallo_de_alta(openai, almacen) == "identificador"


async def test_sin_permiso_de_plan_no_se_guarda_nada(openai, almacen):
    openai.permisos = "openid offline_access"
    assert await _fallo_de_alta(openai, almacen) == "sin_permiso"
    assert almacen.leer() is None


async def test_otra_identidad_exige_desconectar(openai, almacen):
    await _conectar(openai, almacen)
    openai.claims = {"sub": "usuario-2"}
    assert await _fallo_de_alta(openai, almacen, client_id=None) == "otra_cuenta"
    assert almacen.leer().sub == "usuario-1"


async def test_reconectar_envia_el_client_id_guardado(openai, almacen):
    await _conectar(openai, almacen)
    q = _q(await chatgpt.Altas().iniciar(almacen))
    assert q["client_id"] == "oaiapp_1" and "agent_name_hint" not in q


# --- Fichero (S3) -------------------------------------------------------------------------------


async def test_fichero_de_sesion_0600_y_escritura_atomica(openai, almacen):
    await _conectar(openai, almacen)
    assert stat.S_IMODE(almacen.carpeta.stat().st_mode) == 0o700
    assert stat.S_IMODE((almacen.carpeta / "sesion.json").stat().st_mode) == 0o600
    assert not list(almacen.carpeta.glob("*.tmp"))


async def test_fichero_de_sesion_sin_id_token_ni_correo(openai, almacen):
    await _conectar(openai, almacen)
    texto = (almacen.carpeta / "sesion.json").read_text()
    assert set(json.loads(texto)) == {"client_id", "sub", "acceso", "renovacion", "expira"}
    assert CORREO not in texto


# --- Renovación (§4.3, S5) ----------------------------------------------------------------------


async def test_con_margen_no_se_renueva(openai, almacen):
    await _conectar(openai, almacen)
    assert (await _vigente(openai, almacen, dentro_de=0)).acceso == ACCESO
    assert openai.renovaciones == 0


async def test_a_menos_de_cinco_minutos_se_renueva_con_relevo(openai, almacen):
    await _conectar(openai, almacen)
    sesion = await _vigente(openai, almacen)
    assert (sesion.acceso, sesion.renovacion) == (f"{ACCESO}-1", f"{RENOVACION}-1")
    assert almacen.leer().renovacion == f"{RENOVACION}-1"
    envio = parse_qs(openai.pedidas[-1].content.decode())
    assert envio["grant_type"] == ["refresh_token"] and "scope" not in envio


async def test_dos_procesos_renuevan_una_sola_vez(openai, almacen):
    await _conectar(openai, almacen)
    otro = chatgpt.Almacen(almacen.carpeta)  # su propio cerrojo en memoria: manda el `flock`
    primera, segunda = await asyncio.gather(
        _vigente(openai, almacen, dentro_de=3500), _vigente(openai, otro, dentro_de=3500))
    assert openai.renovaciones == 1 and primera.acceso == segunda.acceso


async def test_renovacion_hecha_por_otro_proceso_no_se_repite(openai, almacen):
    await _conectar(openai, almacen)
    vieja = almacen.leer()
    async with almacen.cerrojo():
        tarea = asyncio.create_task(_vigente(openai, chatgpt.Almacen(almacen.carpeta)))
        await asyncio.sleep(0.2)  # espera el cerrojo sin bloquear el bucle
        assert not tarea.done()
        almacen.escribir(chatgpt.Sesion(vieja.client_id, vieja.sub, "de-otro", "r-otro",
                                        time.time() + 9000))
    assert (await tarea).acceso == "de-otro" and openai.renovaciones == 0


@pytest.mark.parametrize("codigo", ["invalid_grant", "refresh_token_reused", "token_expired"])
async def test_rechazo_definitivo_borra_los_tokens(openai, almacen, codigo):
    await _conectar(openai, almacen)
    openai.renovar = (400, {"error": codigo})
    with pytest.raises(chatgpt.ErrorSesion) as e:
        await _vigente(openai, almacen)
    guardada = almacen.leer()
    assert e.value.codigo == "reconectar" and not guardada.conectada
    assert (guardada.client_id, guardada.sub) == ("oaiapp_1", "usuario-1")


async def test_rechazo_tras_relevo_de_otro_proceso_no_borra(openai, almacen):
    await _conectar(openai, almacen)
    vieja = almacen.leer()
    openai.renovar = (400, {"error": {"code": "refresh_token_reused"}})
    openai.antes_de_renovar = lambda: almacen.escribir(chatgpt.Sesion(
        vieja.client_id, vieja.sub, "de-otro", "r-otro", time.time() + 9000))
    assert (await _vigente(openai, almacen)).acceso == "de-otro"
    assert almacen.leer().renovacion == "r-otro"


@pytest.mark.parametrize("respuesta", [(503, {}), (429, {"error": "slow_down"}), (200, {})])
async def test_fallo_temporal_de_renovacion_no_borra(openai, almacen, respuesta):
    await _conectar(openai, almacen)
    openai.renovar = respuesta
    with pytest.raises(chatgpt.ErrorSesion) as e:
        await _vigente(openai, almacen)
    assert e.value.codigo == "no_disponible" and almacen.leer().renovacion == RENOVACION


async def test_sin_sesion_pide_conectar(openai, almacen):
    with pytest.raises(chatgpt.ErrorSesion) as e:
        await _vigente(openai, almacen)
    assert e.value.codigo == "reconectar" and openai.pedidas == []


# --- Desconectar (§4.6) -------------------------------------------------------------------------


@pytest.mark.parametrize(("estado", "revocada", "intentos"), [
    (200, True, 1), (503, False, 3), (0, False, 3), (400, False, 1)])
async def test_desconectar_revoca_y_borra_aunque_falle(openai, almacen, estado, revocada,
                                                       intentos):
    await _conectar(openai, almacen)
    openai.revocar = estado

    async def sin_espera(_):
        return None

    async with openai.cliente() as http:
        assert await chatgpt.desconectar(almacen=almacen, http=http,
                                         dormir=sin_espera) is revocada
    revocaciones = [p for p in openai.pedidas if p.url.path.endswith("/revoke")]
    assert len(revocaciones) == intentos and almacen.leer() is None
    assert str(revocaciones[0].url) == "https://auth.openai.com/api/accounts/oauth/revoke"


# --- Destinos y registros (S6, S9) --------------------------------------------------------------


async def test_destinos_constantes_sin_proxy_ni_redirecciones(openai, almacen):
    await _conectar(openai, almacen)
    assert {p.url.host for p in openai.pedidas} == {"auth.openai.com"}
    assert {p.url.scheme for p in openai.pedidas} == {"https"}
    async with chatgpt.cliente_http() as http:
        assert http.follow_redirects is False and http.trust_env is False


async def test_logs_y_errores_sin_tokens_codigo_ni_direccion(openai, almacen):
    with structlog.testing.capture_logs() as registros:
        await _conectar(openai, almacen)
        openai.renovar = (400, {"error": "invalid_grant", "error_description": "PRIVADO"})
        with pytest.raises(chatgpt.ErrorSesion) as e:
            await _vigente(openai, almacen)
    todo = f"{registros}{e.value!r}{e.value}{await _fallo_de_alta(openai, almacen, state='x')}"
    for secreto in (CODIGO, ACCESO, RENOVACION, CORREO, "PRIVADO", "auth/callback"):
        assert secreto not in todo
    assert CODIGO not in repr(almacen.leer()) and ACCESO not in repr(
        chatgpt.Sesion("c", "s", ACCESO, RENOVACION, 0))
