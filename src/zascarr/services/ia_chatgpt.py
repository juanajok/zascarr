"""BL-IA04, pieza A: la sesión de «Sign in with ChatGPT» (alta, validación, guardado, renovación).

Contrato: `docs/design/especificacion-BL-IA04.md` §4.2, §4.3, §4.6 y §5 (S1–S6, S9). Los destinos
son constantes de este módulo. Ningún error ni registro lleva códigos, tokens, la dirección pegada
ni texto de una respuesta: solo un código propio.

La sesión vive en un fichero `0600` fuera de la base de datos y de las copias (D3). La app y
`scripts/medicion/g0b.py` la comparten: renovar toma un `asyncio.Lock` y un `flock` sobre
`sesion.lock`, y vuelve a leer antes de actuar.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import fcntl
import hashlib
import hmac
import json
import os
import re
import secrets
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import structlog

logger = structlog.get_logger()

EMISOR = "https://auth.openai.com"
AUTORIZAR = EMISOR + "/api/accounts/authorize"
TOKEN = EMISOR + "/api/accounts/oauth/token"
REVOCAR = EMISOR + "/api/accounts/oauth/revoke"
JWKS = EMISOR + "/.well-known/jwks.json"
RECURSO = "https://api.openai.com/v1"
REDIRECCION = "http://127.0.0.1:1455/auth/callback"
PERMISO_PLAN = "chatgpt.tokens.use.direct"
PERMISOS = f"openid offline_access resource.invoke {PERMISO_PLAN}"

DURACION_ALTA_S = 600
MARGEN_RENOVACION_S = 300
ESPERA_CERROJO_S = 60
TIEMPO_PETICION_S = 20
TOPE_DIRECCION = 4096
TOPE_RESPUESTA = 64 * 1024
INTENTOS_REVOCACION = 3
BITS_MINIMOS = 2048
#: Rechazos que dan por muerta la sesión (§4.3). Cualquier otro fallo es temporal.
_DEFINITIVOS = frozenset({
    "invalid_grant", "invalid_refresh_token", "token_expired", "refresh_token_expired",
    "refresh_token_invalidated", "refresh_token_reused",
})
#: Prefijo DER de un `DigestInfo` SHA-256 (PKCS#1 v1.5).
_DIGEST_SHA256 = bytes.fromhex("3031300d060960864801650304020105000420")
_CLIENT_ID = re.compile(r"^[A-Za-z0-9._:-]{1,200}$")


class ErrorSesion(Exception):  # noqa: N818 — mismo criterio que `ErrorProveedor`
    """`codigo`: direccion, caducada, rechazada, identificador, sin_permiso, otra_cuenta,
    reconectar o no_disponible. Nunca lleva datos de la petición ni de la respuesta."""

    def __init__(self, codigo: str) -> None:
        super().__init__(codigo)
        self.codigo = codigo


@dataclass(frozen=True)
class Sesion:
    """Lo único que se guarda (S3). Sin `id_token` ni correo."""

    client_id: str
    sub: str
    acceso: str = field(default="", repr=False)
    renovacion: str = field(default="", repr=False)
    expira: float = 0.0

    @property
    def conectada(self) -> bool:
        return bool(self.acceso and self.renovacion)

    def sin_tokens(self) -> Sesion:
        return replace(self, acceso="", renovacion="", expira=0.0)


# --- Fichero -------------------------------------------------------------------------------------


class Almacen:
    def __init__(self, carpeta: Path) -> None:
        self.carpeta = Path(carpeta)
        self._ruta = self.carpeta / "sesion.json"
        self._en_proceso = asyncio.Lock()

    def _preparar(self) -> None:
        self.carpeta.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self.carpeta, 0o700)

    def _escribir_fichero(self, ruta: Path, texto: str) -> None:
        """Atómico: temporal creado `0600` y en exclusiva, `fsync` y `rename`."""
        self._preparar()
        temporal = self.carpeta / f".{ruta.name}.{secrets.token_hex(8)}.tmp"
        fd = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(texto)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporal, ruta)
        finally:
            temporal.unlink(missing_ok=True)
        carpeta = os.open(self.carpeta, os.O_RDONLY)
        try:
            os.fsync(carpeta)
        finally:
            os.close(carpeta)

    def leer(self) -> Sesion | None:
        try:
            return Sesion(**json.loads(self._ruta.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            return None

    def escribir(self, sesion: Sesion) -> None:
        self._escribir_fichero(self._ruta, json.dumps(asdict(sesion)))

    def borrar(self) -> None:
        self._ruta.unlink(missing_ok=True)

    def equipo(self) -> str:
        """`ext_agent_host_id`: un UUIDv4 al azar, generado una vez. No es un secreto."""
        ruta = self.carpeta / "equipo"
        with contextlib.suppress(OSError, ValueError):
            return f"urn:uuid:{uuid.UUID(ruta.read_text(encoding='utf-8').strip())}"
        nuevo = uuid.uuid4()
        self._escribir_fichero(ruta, str(nuevo))
        return f"urn:uuid:{nuevo}"

    @contextlib.asynccontextmanager
    async def cerrojo(self) -> AsyncIterator[None]:
        """Uno a la vez, dentro y fuera del proceso, sin bloquear el bucle de eventos."""
        async with self._en_proceso:
            self._preparar()
            fd = os.open(self.carpeta / "sesion.lock", os.O_RDWR | os.O_CREAT, 0o600)
            try:
                limite = time.monotonic() + ESPERA_CERROJO_S
                while True:
                    try:
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except BlockingIOError:
                        if time.monotonic() > limite:
                            raise ErrorSesion("no_disponible") from None
                        await asyncio.sleep(0.05)
                yield
            finally:
                os.close(fd)  # cerrar suelta el `flock`


# --- Red -----------------------------------------------------------------------------------------


def cliente_http() -> httpx.AsyncClient:
    return httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=TIEMPO_PETICION_S)


async def _pedir(http: httpx.AsyncClient, metodo: str, url: str,
                 formulario: dict[str, str] | None = None) -> tuple[int, dict]:
    """`(estado, objeto JSON)`; `(0, {})` si falla la red. Respuesta con tope de bytes."""
    try:
        async with asyncio.timeout(TIEMPO_PETICION_S):
            async with http.stream(metodo, url, data=formulario) as r:
                cuerpo = bytearray()
                async for trozo in r.aiter_bytes():
                    cuerpo += trozo
                    if len(cuerpo) > TOPE_RESPUESTA:
                        return r.status_code, {}
    except (httpx.HTTPError, TimeoutError):
        return 0, {}
    try:
        datos = json.loads(bytes(cuerpo))
    except ValueError:
        datos = {}
    return r.status_code, datos if isinstance(datos, dict) else {}


def _codigo_de(datos: dict) -> str:
    error = datos.get("error")
    codigo = error.get("code") if isinstance(error, dict) else error
    return codigo if isinstance(codigo, str) and re.fullmatch(r"[a-z0-9_]{1,80}", codigo) else ""


# --- Identificador firmado (S4) ------------------------------------------------------------------


def _desde_b64(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def _firma_valida(firmado: bytes, firma: bytes, n: int, e: int) -> bool:
    """RSASSA-PKCS1-v1_5 con SHA-256: se construye el bloque entero y se compara entero."""
    largo = (n.bit_length() + 7) // 8
    if len(firma) != largo or n.bit_length() < BITS_MINIMOS or e < 3 or e % 2 == 0:
        return False
    s = int.from_bytes(firma, "big")
    if s >= n:
        return False
    resumen = _DIGEST_SHA256 + hashlib.sha256(firmado).digest()
    esperado = b"\x00\x01" + b"\xff" * (largo - len(resumen) - 3) + b"\x00" + resumen
    return hmac.compare_digest(pow(s, e, n).to_bytes(largo, "big"), esperado)


async def _identidad(http: httpx.AsyncClient, token: object, client_id: str, nonce: str,
                     ahora: float) -> str:
    """El `sub` de un identificador válido, o `ErrorSesion("identificador")`."""
    mal = ErrorSesion("identificador")
    try:
        cabecera_b64, claims_b64, firma_b64 = str(token).split(".")
        cabecera = json.loads(_desde_b64(cabecera_b64))
        claims = json.loads(_desde_b64(claims_b64))
        firma = _desde_b64(firma_b64)
        if cabecera["alg"] != "RS256" or not isinstance(cabecera["kid"], str):
            raise mal
        estado, jwks = await _pedir(http, "GET", JWKS)
        if estado != 200:
            raise ErrorSesion("no_disponible")
        clave = next(k for k in jwks["keys"]
                     if k.get("kid") == cabecera["kid"] and k.get("kty") == "RSA")
        n = int.from_bytes(_desde_b64(clave["n"]), "big")
        e = int.from_bytes(_desde_b64(clave["e"]), "big")
        if not _firma_valida(f"{cabecera_b64}.{claims_b64}".encode("ascii"), firma, n, e):
            raise mal
        aud = claims["aud"]
        if (claims["iss"] != EMISOR
                or client_id not in (aud if isinstance(aud, list) else [aud])
                or not claims["exp"] > ahora
                or not hmac.compare_digest(str(claims["nonce"]).encode(), nonce.encode())
                or not isinstance(claims["sub"], str) or not claims["sub"]):
            raise mal
        return claims["sub"]
    except ErrorSesion:
        raise
    except (ValueError, KeyError, TypeError, AttributeError, StopIteration, UnicodeError):
        raise mal from None


# --- Alta (§4.2) ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Alta:
    estado: str = field(repr=False)
    nonce: str = field(repr=False)
    verificador: str = field(repr=False)
    client_id: str | None
    hasta: float


class Altas:
    """El alta en curso (una a la vez), solo en memoria y de un solo uso."""

    def __init__(self, reloj: Callable[[], float] = time.monotonic) -> None:
        self._reloj = reloj
        self._pendiente: _Alta | None = None

    async def iniciar(self, almacen: Almacen) -> str:
        guardada = await asyncio.to_thread(almacen.leer)
        equipo = await asyncio.to_thread(almacen.equipo)
        alta = _Alta(secrets.token_urlsafe(32), secrets.token_urlsafe(32),
                     secrets.token_urlsafe(64), guardada.client_id if guardada else None,
                     self._reloj() + DURACION_ALTA_S)
        self._pendiente = alta
        reto = base64.urlsafe_b64encode(hashlib.sha256(alta.verificador.encode()).digest())
        parametros = {"client_id": alta.client_id or "dynamic_agent_client"}
        if not alta.client_id:
            parametros["agent_name_hint"] = "ZascArr"
        parametros |= {
            "ext_agent_host_id": equipo, "response_type": "code", "redirect_uri": REDIRECCION,
            "scope": PERMISOS, "resource": RECURSO, "state": alta.estado, "nonce": alta.nonce,
            "code_challenge_method": "S256", "code_challenge": reto.rstrip(b"=").decode(),
        }
        return AUTORIZAR + "?" + urlencode(parametros)

    def _leer_direccion(self, pegada: str) -> tuple[_Alta, str, str]:
        """S1: a mano y sin repetir nada. Solo consume el alta si `state` coincide."""
        alta = self._pendiente
        if alta is None or self._reloj() > alta.hasta:
            self._pendiente = None
            raise ErrorSesion("caducada")
        pegada = (pegada or "").strip()
        if len(pegada) >= TOPE_DIRECCION:
            raise ErrorSesion("direccion")
        try:
            partes = urlsplit(pegada)
            q = parse_qs(partes.query, max_num_fields=20)
        except ValueError:
            raise ErrorSesion("direccion") from None
        esperada = urlsplit(REDIRECCION)
        if (partes.scheme, partes.netloc, partes.path, partes.fragment) != (
                esperada.scheme, esperada.netloc, esperada.path, ""):
            raise ErrorSesion("direccion")
        if any(len(v) != 1 for v in q.values()):
            raise ErrorSesion("direccion")
        uno = {k: v[0] for k, v in q.items()}
        if not hmac.compare_digest(uno.get("state", "").encode(), alta.estado.encode()):
            raise ErrorSesion("direccion")
        if "iss" in uno and uno["iss"] != EMISOR:
            raise ErrorSesion("direccion")
        self._pendiente = None
        if "error" in uno:
            raise ErrorSesion("rechazada")
        client_id = uno.get("client_id") or alta.client_id or ""
        if not uno.get("code") or not _CLIENT_ID.match(client_id):
            raise ErrorSesion("direccion")
        if alta.client_id and client_id != alta.client_id:
            raise ErrorSesion("direccion")
        return alta, uno["code"], client_id

    async def completar(self, pegada: str, *, almacen: Almacen, http: httpx.AsyncClient,
                        ahora: Callable[[], float] = time.time) -> Sesion:
        alta, codigo, client_id = self._leer_direccion(pegada)
        estado, datos = await _pedir(http, "POST", TOKEN, {
            "grant_type": "authorization_code", "client_id": client_id, "code": codigo,
            "code_verifier": alta.verificador, "redirect_uri": REDIRECCION, "resource": RECURSO})
        if estado != 200:
            logger.warning("ia.chatgpt.alta", resultado=_codigo_de(datos) or "sin_codigo",
                           estado=estado)
            raise ErrorSesion("rechazada" if 400 <= estado < 500 else "no_disponible")
        sesion = _sesion_de(datos, client_id, "", ahora())
        sub = await _identidad(http, datos.get("id_token"), client_id, alta.nonce, ahora())
        if PERMISO_PLAN not in str(datos.get("scope", "")).split():
            raise ErrorSesion("sin_permiso")
        async with almacen.cerrojo():
            previa = await asyncio.to_thread(almacen.leer)
            if previa and previa.sub != sub:
                raise ErrorSesion("otra_cuenta")
            sesion = replace(sesion, sub=sub)
            await asyncio.to_thread(almacen.escribir, sesion)
        logger.info("ia.chatgpt.alta", resultado="ok")
        return sesion


def _sesion_de(datos: dict, client_id: str, sub: str, ahora: float) -> Sesion:
    acceso, renovacion = datos.get("access_token"), datos.get("refresh_token")
    dura = datos.get("expires_in")
    if not (isinstance(acceso, str) and acceso and isinstance(renovacion, str) and renovacion
            and type(dura) is int and dura > 0):
        raise ErrorSesion("no_disponible")
    return Sesion(client_id, sub, acceso, renovacion, ahora + dura)


# --- Renovación (§4.3, S5) -----------------------------------------------------------------------


def _fresca(sesion: Sesion, ahora: float) -> bool:
    return sesion.expira - ahora >= MARGEN_RENOVACION_S


async def sesion_vigente(*, almacen: Almacen, http: httpx.AsyncClient,
                         ahora: Callable[[], float] = time.time) -> Sesion:
    """La sesión con un token de acceso utilizable, renovándolo si le quedan menos de 5 minutos."""
    sesion = await asyncio.to_thread(almacen.leer)
    if sesion is None or not sesion.conectada:
        raise ErrorSesion("reconectar")
    if _fresca(sesion, ahora()):
        return sesion
    async with almacen.cerrojo():
        sesion = await asyncio.to_thread(almacen.leer)
        if sesion is None or not sesion.conectada:
            raise ErrorSesion("reconectar")
        if _fresca(sesion, ahora()):
            return sesion  # otro proceso ya la renovó
        estado, datos = await _pedir(http, "POST", TOKEN, {
            "grant_type": "refresh_token", "client_id": sesion.client_id,
            "refresh_token": sesion.renovacion, "resource": RECURSO})
        if estado == 200:
            nueva = _sesion_de(datos, sesion.client_id, sesion.sub, ahora())
            if "scope" not in datos or PERMISO_PLAN in str(datos["scope"]).split():
                await asyncio.to_thread(almacen.escribir, nueva)
                logger.info("ia.chatgpt.renovacion", resultado="ok")
                return nueva
        elif not (400 <= estado < 500 and _codigo_de(datos) in _DEFINITIVOS):
            logger.warning("ia.chatgpt.renovacion", resultado="temporal", estado=estado)
            raise ErrorSesion("no_disponible")
        # Definitivo: se borra solo si el fichero sigue teniendo el token rechazado.
        actual = await asyncio.to_thread(almacen.leer)
        if actual and actual.conectada and actual.renovacion != sesion.renovacion:
            return actual
        await asyncio.to_thread(almacen.escribir, sesion.sin_tokens())
        logger.warning("ia.chatgpt.renovacion", resultado="reconectar", estado=estado)
        raise ErrorSesion("reconectar")


# --- Desconectar (§4.6) --------------------------------------------------------------------------


async def desconectar(*, almacen: Almacen, http: httpx.AsyncClient,
                      dormir: Callable[[float], Awaitable[None]] = asyncio.sleep) -> bool:
    """Revoca y borra. `False` si no se pudo revocar (hay que quitar el permiso en ChatGPT)."""
    async with almacen.cerrojo():
        sesion = await asyncio.to_thread(almacen.leer)
        revocada = True
        try:
            if sesion and sesion.renovacion:
                revocada = False
                for intento in range(INTENTOS_REVOCACION):
                    estado, _ = await _pedir(http, "POST", REVOCAR, {
                        "token": sesion.renovacion, "token_type_hint": "refresh_token",
                        "client_id": sesion.client_id})
                    if estado == 200:
                        revocada = True
                        break
                    if estado and estado < 500:
                        break
                    if intento + 1 < INTENTOS_REVOCACION:
                        await dormir(2 ** intento)
        finally:
            await asyncio.to_thread(almacen.borrar)
    logger.info("ia.chatgpt.desconexion", revocada=revocada)
    return revocada
