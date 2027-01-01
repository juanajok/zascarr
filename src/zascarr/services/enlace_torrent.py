"""BL-ENVIO1: abre el enlace de descarga de Prowlarr antes de enviarlo a Transmission.

Prowlarr construye sus enlaces con el nombre por el que se le llama. ZascArr lo llama con un nombre
que puede existir solo dentro de su contenedor (`host.docker.internal`), así que Transmission no
siempre puede abrirlos. ZascArr sí: pide el `.torrent` y envía el contenido.

SEGURIDAD: solo se pide el origen de Prowlarr configurado, sin seguir redirecciones y con tope de
tamaño. Los errores llevan un código, nunca la dirección (contiene la clave de Prowlarr).
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx
import structlog

from zascarr.config import get_settings

logger = structlog.get_logger()

#: Un `.torrent` de tebeos pesa unos KB; el tope solo evita leer algo que no lo es.
MAX_BYTES = 10 * 1024 * 1024
ESPERA_S = 45.0


class EnvioFallidoError(Exception):
    """El envío no ha llegado al cliente de descarga. El texto es un código, sin la dirección."""


class EnlaceNoSirveError(EnvioFallidoError):
    """El enlace está muerto o no es un torrent: repetirlo no lo arregla; otro, quizá sí."""


class FuenteSinRespuestaError(EnvioFallidoError):
    """Prowlarr no ha contestado al abrir el enlace: el enlace puede seguir siendo bueno."""


@dataclass(frozen=True)
class EnlaceAbierto:
    """Lo que se envía: el contenido del torrent en base64 o una dirección (magnet o web)."""
    url: str = ""
    metainfo: str = ""


def _origen(url: str) -> tuple[str, str, int] | None:
    try:
        partes = urlsplit(url)
        puerto = partes.port
    except ValueError:
        return None
    if partes.scheme not in ("http", "https") or not partes.hostname:
        return None
    por_defecto = 443 if partes.scheme == "https" else 80
    return partes.scheme, partes.hostname.lower(), puerto or por_defecto


def _es_torrent(contenido: bytes) -> bool:
    return contenido.startswith(b"d") and contenido.endswith(b"e") and b"4:infod" in contenido


def _no_sirve(codigo: str) -> EnlaceNoSirveError:
    logger.warning("enlace_torrent.no_sirve", motivo=codigo)
    return EnlaceNoSirveError(codigo)


async def abrir_enlace(
        url: str, *, transporte: httpx.AsyncBaseTransport | None = None) -> EnlaceAbierto:
    """El contenido si el enlace es de Prowlarr; si no, la misma dirección sin visitarla."""
    origen = _origen(url)
    if origen is None or origen != _origen(get_settings().prowlarr_url or ""):
        return EnlaceAbierto(url=url)
    contenido = bytearray()
    try:
        async with (httpx.AsyncClient(timeout=ESPERA_S, follow_redirects=False,
                                      transport=transporte) as cliente,
                    cliente.stream("GET", url) as respuesta):
            if respuesta.is_redirect or "location" in respuesta.headers:
                destino = respuesta.headers.get("location", "").strip()
                if destino.startswith("magnet:?") or _origen(destino) is not None:
                    return EnlaceAbierto(url=destino)
                raise _no_sirve("redireccion")
            if respuesta.status_code != httpx.codes.OK:
                raise _no_sirve(f"http_{respuesta.status_code}")
            async for trozo in respuesta.aiter_bytes():
                contenido += trozo
                if len(contenido) > MAX_BYTES:
                    raise _no_sirve("demasiado_grande")
    except httpx.HTTPError as exc:
        logger.warning("enlace_torrent.sin_respuesta", error=type(exc).__name__)
        # `from None`: la excepción de httpx puede llevar la dirección con la clave.
        raise FuenteSinRespuestaError(type(exc).__name__) from None
    if not _es_torrent(bytes(contenido)):
        raise _no_sirve("no_es_torrent")
    return EnlaceAbierto(metainfo=base64.b64encode(bytes(contenido)).decode("ascii"))
