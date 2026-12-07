"""BL-IA03, pieza C: el saneado saliente único hacia el proveedor de IA.

Contrato: `docs/design/especificacion-BL-IA03.md` §4.4; marco: punto 4 del ADR 0031 (C5, F1–F4).
Falla cerrado: ante cualquier duda o error, el campo se omite (`None`), nunca sale crudo.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import unicodedata
from collections.abc import Iterable
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import urlsplit

from zascarr.utils import saneado_logs

#: Campos de `config.py` con raíces o rutas del almacenamiento.
_CAMPOS_RUTA = ("library_path", "library_roots", "host_library_roots", "host_library_dir",
                "downloads_path", "host_downloads_dir", "transmission_download_dir",
                "amule_incoming_dir", "host_amule_incoming_dir", "export_path", "host_export_dir",
                "covers_cache_path", "lector_cache_path", "log_dir", "disk_paths")
#: Campos con URL cuyo host es de la instalación (las fuentes integradas tienen URL fijas y no entran).
_CAMPOS_URL = ("transmission_url", "amule_url", "prowlarr_url", "forum_url", "base_url",
               "webhook_url", "blog_feed_url", "ia_base_url")
_CAMPOS_USUARIO = ("transmission_username", "forum_username", "auth_username", "amule_username")
#: Componentes de ruta demasiado genéricos para tratarlos como dato de la instalación.
_GENERICOS = frozenset({
    "media", "mnt", "home", "config", "srv", "data", "opt", "var", "tmp", "library", "biblioteca",
    "downloads", "descargas", "comics", "tebeos", "export", "incoming", "covers", "logs", "lector",
    "volumes", "users", "app", "root", "storage",
})
_MIN_COMPONENTE = 4
_MIN_VALOR = 3

_BIDI_Y_FORMATO = re.compile(r"[؜​-‏‪-‮⁠-⁩﻿]")
_URL = re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://\S*|\bwww\.\S+")
_IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
_IPV6 = re.compile(r"(?i)(?<![\w:])(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{0,4}(?:%\w+)?(?![\w:])")
_ESPACIOS = re.compile(r"\s+")
_SALTOS = re.compile(r"[\n\r\v\f\x85  ]")
_UNIDAD = re.compile(r"^[A-Za-z]:[\\/]")


def _valores_de_ruta(valor: Any) -> Iterable[str]:
    for parte in str(valor).replace(";", ",").split(","):
        parte = parte.strip()
        if not parte:
            continue
        yield parte
        for componente in PurePosixPath(parte.replace("\\", "/")).parts:
            componente = componente.strip("/")
            if len(componente) >= _MIN_COMPONENTE and componente.casefold() not in _GENERICOS:
                yield componente


def valores_de_la_instalacion(settings: Any = None) -> frozenset[str]:
    """Valores exactos que identifican esta instalación y nunca deben salir hacia el proveedor."""
    if settings is None:
        from zascarr.config import get_settings
        settings = get_settings()
    from zascarr.services.runtime_settings import SECRET_FIELDS

    valores: set[str] = set()
    for campo in _CAMPOS_RUTA:
        valor = getattr(settings, campo, None)
        if valor:
            valores.update(_valores_de_ruta(valor))
    for campo in _CAMPOS_URL:
        valor = getattr(settings, campo, None)
        if valor:
            try:
                host = urlsplit(str(valor)).hostname
            except ValueError:
                host = None
            if host:
                valores.add(host)
    for campo in (*_CAMPOS_USUARIO, *sorted(SECRET_FIELDS)):
        valor = getattr(settings, campo, None)
        if valor:
            valores.add(str(valor))
    try:
        valores.add(socket.gethostname())
    except OSError:
        pass
    return frozenset(v.strip() for v in valores if len(v.strip()) >= _MIN_VALOR)


def _patron_valor(valor: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![\w]){re.escape(valor)}(?![\w])", re.IGNORECASE)


def contiene_valor_de_la_instalacion(texto: str, valores: frozenset[str]) -> bool:
    """¿Contiene el texto (por palabra completa, sin distinguir mayúsculas) un valor de la instalación?"""
    return any(_patron_valor(v).search(texto) for v in valores)


def parece_ruta(texto: str) -> bool:
    """Una ruta o un fragmento de ruta (§4.4). «Batman/Superman» no lo es."""
    t = texto.strip()
    if not t:
        return False
    if t[0] in "/~\\" or _UNIDAD.match(t):
        return True
    if t.count("/") + t.count("\\") >= 2:
        return True
    for patron in (saneado_logs._ABS_COMIC, saneado_logs._RUTA_RELATIVA, saneado_logs._FILE_URL):
        if patron.search(t):
            return True
    return False


def _limpiar(texto: str, valores: frozenset[str]) -> str:
    texto = unicodedata.normalize("NFC", texto)
    # Saltos de línea → espacio; el resto de controles y los bidireccionales se quitan sin más.
    texto = _SALTOS.sub(" ", texto)
    texto = _BIDI_Y_FORMATO.sub("", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) not in {"Cc", "Cf"})
    texto = _URL.sub(" ", texto)
    texto = _IPV4.sub(" ", texto)
    texto = _IPV6.sub(lambda m: m.group(0) if _no_es_ipv6(m.group(0)) else " ", texto)
    for valor in sorted(valores, key=len, reverse=True):
        texto = _patron_valor(valor).sub(" ", texto)
    return _ESPACIOS.sub(" ", texto).strip()


def _no_es_ipv6(candidato: str) -> bool:
    try:
        ipaddress.IPv6Address(candidato.split("%", 1)[0])
    except ValueError:
        return True
    return False


def sanear_campo(texto: Any, tope: int, valores: frozenset[str]) -> str | None:
    """Un campo de texto listo para salir, o `None` si no se puede sanear con seguridad."""
    try:
        if not isinstance(texto, str):
            return None
        limpio = _limpiar(texto, valores)
        if not limpio or parece_ruta(limpio):
            return None
        limpio = limpio[:tope].strip()
        return limpio or None
    except Exception:  # noqa: BLE001 — falla cerrado
        return None


def nombre_final(nombre: Any, valores: frozenset[str]) -> str | None:
    """F1–F4: solo el último componente (también tras `\\`), saneado y de ≤ 200 caracteres."""
    try:
        if not isinstance(nombre, str):
            return None
        ultimo = nombre.replace("\\", "/").rsplit("/", 1)[-1]
        return sanear_campo(ultimo, 200, valores)
    except Exception:  # noqa: BLE001 — falla cerrado
        return None
