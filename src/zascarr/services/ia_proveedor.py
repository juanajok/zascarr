# ruff: noqa: E501
"""BL-IA03, pieza B: el cliente del proveedor de IA (una petición `chat/completions`).

Contrato: `docs/design/especificacion-BL-IA03.md` §5 y §5.1; marco: punto 3 del ADR 0031 (C2, C6, C8).

La dirección la fija el operador en Ajustes y puede ser de su LAN, así que no pasa por
`utils/url_portada.py` (que rechaza las privadas). En su lugar, en **cada** petición: sintaxis,
resolución con todas las direcciones de la misma clase, la clase igual a la guardada (contra el
*DNS rebinding*), conexión a la IP validada con el nombre en `Host` y en la SNI (el certificado se
verifica frente al nombre), sin redirecciones, sin proxies del entorno, con plazo y tope de bytes.
Sin reintentos (R5): cada petición es una llamada.
"""
from __future__ import annotations

import asyncio
import dataclasses
import ipaddress
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx
import structlog

from zascarr.utils.url_portada import USER_AGENT, es_publica, resolver_dns

logger = structlog.get_logger()

TIEMPO_TOTAL_S = 45.0
MAX_BYTES_RESPUESTA = 64 * 1024
LONGITUD_MAXIMA_URL = 500
CLASES = ("publica", "privada")
_PUERTO_POR_DEFECTO = {"http": 80, "https": 443}
#: Las únicas direcciones «de la LAN» admitidas: RFC 1918 y las locales únicas de IPv6.
_PRIVADAS = tuple(ipaddress.ip_network(n) for n in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7",
))
_SEMAFORO = asyncio.Semaphore(1)

Resolutor = Callable[[str, int], Awaitable[list[str]]]
CreadorDeCliente = Callable[[], httpx.AsyncClient]


class DireccionNoPermitidaError(ValueError):
    """La dirección del proveedor incumple C2. El mensaje es un código corto, nunca la URL."""


class ErrorProveedor(Exception):  # noqa: N818 — nombre fijado en la especificación §5.1
    """Fallo de una llamada. Solo lleva un código y, si lo hubo, el estado HTTP (C6)."""

    def __init__(self, codigo: str, estado: int | None = None) -> None:
        super().__init__(codigo)
        self.codigo = codigo
        self.estado = estado


#: Códigos que garantizan que la petición no salió (validación local, antes de `_pedir`).
#: El gasto puede devolver la reserva solo con estos; un error de red o de respuesta la mantiene.
ERRORES_SIN_ENVIO = frozenset({
    "cuerpo_no_valido", "no_configurada", "sin_clave", "ajustes_cambiados", "clase_cambiada",
    "longitud", "caracteres_de_control", "url_mal_formada", "esquema",
    "credenciales_en_la_url", "query_o_fragmento", "host", "puerto", "no_resuelve",
    "direccion_no_permitida", "clase_mixta", "http_publico",
})


@dataclass(frozen=True)
class Direccion:
    esquema: str
    host: str
    puerto: int
    ruta: str

    @property
    def origen(self) -> tuple[str, str, int]:
        return self.esquema, self.host, self.puerto


@dataclass(frozen=True)
class RespuestaModelo:
    texto: str
    tokens_entrada: int | None
    tokens_salida: int | None
    # BL-IA06 C2: solo para el registro local; nunca salen del proceso ni cambian lo que se envía.
    motivo_fin: str | None = None
    tokens_razonamiento: int | None = None
    caracteres_contenido: int | None = None
    duracion_ms: int | None = None        # BL-IA07: de la llamada entera, solo para medir


def analizar_direccion(url: str) -> Direccion:
    """Sintaxis de C2: lanza `DireccionNoPermitidaError` con un código corto."""
    if not isinstance(url, str) or not url or len(url) > LONGITUD_MAXIMA_URL:
        raise DireccionNoPermitidaError("longitud")
    if any(c <= " " or c == "\x7f" for c in url):
        raise DireccionNoPermitidaError("caracteres_de_control")
    try:
        partes = urlsplit(url)
        puerto = partes.port
    except ValueError:
        raise DireccionNoPermitidaError("url_mal_formada") from None
    esquema = partes.scheme.lower()
    if esquema not in _PUERTO_POR_DEFECTO:
        raise DireccionNoPermitidaError("esquema")
    if "@" in partes.netloc or partes.username is not None or partes.password is not None:
        raise DireccionNoPermitidaError("credenciales_en_la_url")
    if "?" in url or "#" in url:
        raise DireccionNoPermitidaError("query_o_fragmento")
    host = (partes.hostname or "").rstrip(".").lower()
    if not host or not host.isascii():
        raise DireccionNoPermitidaError("host")
    if puerto is not None and not 1 <= puerto <= 65535:
        raise DireccionNoPermitidaError("puerto")
    return Direccion(esquema, host, puerto or _PUERTO_POR_DEFECTO[esquema], partes.path.rstrip("/"))


def clase_de(ip: str) -> str | None:
    """`publica`, `privada` (solo la LAN de RFC 1918 o ULA) o `None` (cualquier otra)."""
    try:
        direccion = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return None
    if es_publica(str(direccion)):
        return "publica"
    if any(direccion.version == red.version and direccion in red for red in _PRIVADAS):
        return "privada"
    return None


async def _resolver_validadas(direccion: Direccion, resolutor: Resolutor) -> tuple[str, str]:
    """(clase, IP a la que se conecta). Todas las direcciones del nombre, de la misma clase."""
    try:
        ips = await resolutor(direccion.host, direccion.puerto)
    except OSError:
        raise DireccionNoPermitidaError("no_resuelve") from None
    if not ips:
        raise DireccionNoPermitidaError("no_resuelve")
    clases = {clase_de(ip) for ip in ips}
    if None in clases:
        raise DireccionNoPermitidaError("direccion_no_permitida")
    if len(clases) > 1:
        raise DireccionNoPermitidaError("clase_mixta")
    clase = clases.pop()
    if direccion.esquema == "http" and clase == "publica":
        raise DireccionNoPermitidaError("http_publico")
    return clase, ips[0]


async def clasificar(direccion: Direccion, resolutor: Resolutor | None = None) -> str:
    """La clase de la dirección al guardarla en Ajustes."""
    clase, _ = await _resolver_validadas(direccion, resolutor or resolver_dns)
    return clase


def _cliente_por_defecto() -> httpx.AsyncClient:
    # `trust_env=False`: un proxy del entorno resolvería el nombre por su cuenta.
    # Sin `retries` en el transporte: la petición se hace una sola vez (R5).
    return httpx.AsyncClient(timeout=TIEMPO_TOTAL_S, follow_redirects=False, trust_env=False)


def _literal(ip: str) -> str:
    return f"[{ip}]" if ":" in ip else ip


def _tokens(valor: Any) -> int | None:
    return valor if type(valor) is int and valor >= 0 else None


_MOTIVOS_FIN = frozenset({"stop", "length", "content_filter", "tool_calls",
                          "insufficient_system_resource"})


def _leer_respuesta(cuerpo: bytes) -> RespuestaModelo:
    try:
        datos = json.loads(cuerpo)
        eleccion = datos["choices"][0]
        texto = eleccion["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise ErrorProveedor("respuesta_no_valida") from None
    fin = eleccion.get("finish_reason") if isinstance(eleccion, dict) else None
    fin = fin if isinstance(fin, str) and fin in _MOTIVOS_FIN else None
    if texto is None and fin == "length":
        texto = ""          # un corte por límite de tokens puede llegar sin contenido (BL-IA06 C3)
    if not isinstance(texto, str):
        raise ErrorProveedor("respuesta_no_valida")
    uso = datos.get("usage") if isinstance(datos, dict) else None
    uso = uso if isinstance(uso, dict) else {}
    detalle = uso.get("completion_tokens_details")
    detalle = detalle if isinstance(detalle, dict) else {}
    return RespuestaModelo(texto, _tokens(uso.get("prompt_tokens")),
                           _tokens(uso.get("completion_tokens")), motivo_fin=fin,
                           tokens_razonamiento=_tokens(detalle.get("reasoning_tokens")),
                           caracteres_contenido=len(texto))


async def _pedir(cliente: httpx.AsyncClient, direccion: Direccion, ip: str, clave: str,
                 contenido: bytes) -> RespuestaModelo:
    defecto = _PUERTO_POR_DEFECTO[direccion.esquema]
    sufijo = "" if direccion.puerto == defecto else f":{direccion.puerto}"
    try:
        ipaddress.ip_address(direccion.host)
        host_es_ip = True
    except ValueError:
        host_es_ip = False
    cabeceras = {
        "Host": _literal(direccion.host) + sufijo,
        "Authorization": f"Bearer {clave}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    # Con un nombre, la SNI y el certificado van contra el nombre; con una IP escrita, contra esa IP.
    extensiones = ({"sni_hostname": direccion.host}
                   if direccion.esquema == "https" and not host_es_ip else {})
    url = f"{direccion.esquema}://{_literal(ip)}{sufijo}{direccion.ruta}/chat/completions"
    async with cliente.stream("POST", url, headers=cabeceras, content=contenido,
                              extensions=extensiones) as r:
        if 300 <= r.status_code < 400:
            raise ErrorProveedor("redireccion", r.status_code)
        if not 200 <= r.status_code < 300:
            raise ErrorProveedor("http", r.status_code)
        largo = r.headers.get("content-length", "")
        if largo.isdigit() and int(largo) > MAX_BYTES_RESPUESTA:
            raise ErrorProveedor("demasiado_grande", r.status_code)
        cuerpo = bytearray()
        async for trozo in r.aiter_bytes():
            cuerpo += trozo
            if len(cuerpo) > MAX_BYTES_RESPUESTA:
                raise ErrorProveedor("demasiado_grande", r.status_code)
    return _leer_respuesta(bytes(cuerpo))


#: Lo que identifica al proveedor: si cambia entre la instantánea y el envío, no se envía (§6.7.3).
_IDENTIDAD_PROVEEDOR = ("ia_base_url", "ia_base_url_clase", "ia_api_key", "ia_modelo")


async def llamar(cuerpo: bytes, *, settings: Any, resolutor: Resolutor | None = None,
                 crear_cliente: CreadorDeCliente | None = None,
                 funcion: str = "investigar_pendiente", vigentes: Any = None,
                 permitido: Callable[[], bool] | None = None) -> RespuestaModelo:
    """Una llamada al proveedor configurado en Ajustes. Todo fallo es `ErrorProveedor`.

    `cuerpo` son los bytes de `ia_mensaje.Mensaje.cuerpo` y se envían tal cual (K1). Con
    `vigentes` (los ajustes de ahora, no la instantánea de la investigación), justo antes de enviar
    se exige que la IA siga activada y configurada y que el proveedor sea el mismo (§6.7.3)."""
    from zascarr.services.ia_ajustes import ia_configurada
    from zascarr.services.ia_mensaje import TOPE_BYTES
    resolutor = resolutor or resolver_dns
    crear_cliente = crear_cliente or _cliente_por_defecto
    host = "?"
    inicio = time.monotonic()
    resultado = "ok"
    respuesta: RespuestaModelo | None = None
    try:
        if not isinstance(cuerpo, bytes) or len(cuerpo) > TOPE_BYTES:
            raise ErrorProveedor("cuerpo_no_valido")
        async with _SEMAFORO:
            try:
                # K2 y K6: instantánea de los ajustes, de una vez y ANTES de cualquier `await`;
                # la petición usa solo estos valores aunque Ajustes cambie mientras se resuelve.
                configurada = ia_configurada(settings)
                url = getattr(settings, "ia_base_url", "") or ""
                clase_guardada = getattr(settings, "ia_base_url_clase", "") or ""
                clave = getattr(settings, "ia_api_key", "") or ""
                if not configurada:
                    raise ErrorProveedor("no_configurada")
                # El permiso propio de una función se mira ya con el turno cogido.
                if permitido is not None and not permitido():
                    raise ErrorProveedor("no_configurada")
                if vigentes is not None:
                    if not ia_configurada(vigentes):
                        raise ErrorProveedor("no_configurada")
                    if any((getattr(vigentes, k, "") or "") != (getattr(settings, k, "") or "")
                           for k in _IDENTIDAD_PROVEEDOR):
                        raise ErrorProveedor("ajustes_cambiados")
                direccion = analizar_direccion(url)
                host = direccion.host
                if not clave:
                    raise ErrorProveedor("sin_clave")
                async with asyncio.timeout(TIEMPO_TOTAL_S):
                    clase, ip = await _resolver_validadas(direccion, resolutor)
                    if clase != clase_guardada:
                        raise ErrorProveedor("clase_cambiada")
                    async with crear_cliente() as cliente:
                        respuesta = await _pedir(cliente, direccion, ip, clave, cuerpo)
                        respuesta = dataclasses.replace(
                            respuesta, duracion_ms=int((time.monotonic() - inicio) * 1000))
            except DireccionNoPermitidaError as e:
                raise ErrorProveedor(str(e)) from None
            except TimeoutError:
                raise ErrorProveedor("plazo") from None
            except httpx.TimeoutException:
                raise ErrorProveedor("plazo") from None
            except httpx.HTTPError:
                raise ErrorProveedor("red") from None
            except ErrorProveedor:
                raise
            except Exception:  # noqa: BLE001 — K3: nada sale con su texto
                raise ErrorProveedor("red") from None
        return respuesta
    except ErrorProveedor as e:
        resultado = e.codigo
        raise
    finally:
        logger.info(
            "ia.llamada", funcion=funcion, host=host[:100],
            duracion_ms=int((time.monotonic() - inicio) * 1000),
            tokens_entrada=respuesta.tokens_entrada if respuesta else None,
            tokens_salida=respuesta.tokens_salida if respuesta else None,
            motivo_fin=respuesta.motivo_fin if respuesta else None,
            tokens_razonamiento=respuesta.tokens_razonamiento if respuesta else None,
            caracteres_contenido=respuesta.caracteres_contenido if respuesta else None,
            resultado=resultado,
        )
