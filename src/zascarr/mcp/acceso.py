"""Quién entra en `/mcp` (especificación BL-IA11 §3). Falla cerrado.

`AuthMiddleware` desvía aquí la ruta exacta `/mcp` y nada más: ni la cookie ni Basic valen, y la
clave de conexión no vale en ningún otro sitio. El estado vive en memoria (un solo proceso).
"""
from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager

import structlog
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from zascarr.config import Settings, get_settings
from zascarr.services import mcp_credenciales
from zascarr.services.auth import _host_no_permitido, _origen_permitido
from zascarr.services.mcp_credenciales import Conexion
from zascarr.services.seguridad import hay_contrasena

logger = structlog.get_logger()

RUTA = "/mcp"
#: Cabeceras que añade un proxy o un túnel. Su ausencia NO demuestra que no lo haya (§3.1).
CABECERAS_DE_PROXY = ("forwarded", "x-forwarded-for", "x-real-ip", "via", "cf-connecting-ip")

LLAMADAS_POR_MINUTO = 30
SIMULTANEAS_POR_CLAVE = 2
SIMULTANEAS_TOTAL = 3           # la BD admite 7 conexiones en total
FALLOS_MAX = 10
VENTANA_FALLOS_S = 15 * 60
ESPERANDO_MAX = 3
COMPROBACIONES_A_LA_VEZ = 2

_fallos: deque[float] = deque()
_bloqueado_hasta = 0.0
_esperando = 0
_en_curso: dict[str, int] = {}
_llamadas: dict[str, deque[float]] = {}
_comprobando = asyncio.Semaphore(COMPROBACIONES_A_LA_VEZ)

dormir = asyncio.sleep


def reiniciar_estado() -> None:
    """Estado de módulo a cero (lo usan los tests)."""
    global _bloqueado_hasta, _esperando, _comprobando
    _fallos.clear()
    _en_curso.clear()
    _llamadas.clear()
    _bloqueado_hasta, _esperando = 0.0, 0
    _comprobando = asyncio.Semaphore(COMPROBACIONES_A_LA_VEZ)


def rechazo(status: int, detalle: str, **cabeceras: str) -> Response:
    return JSONResponse({"detail": detalle}, status_code=status,
                        headers={"Cache-Control": "no-store", **cabeceras})


def _demasiados(espera_s: float) -> Response:
    return rechazo(429, "Demasiadas peticiones. Espera y vuelve a intentarlo.",
                   **{"Retry-After": str(max(1, int(espera_s)))})


def _sin_autorizar() -> Response:
    return rechazo(401, "Clave de conexión no válida.",
                   **{"WWW-Authenticate": 'Bearer realm="ZascArr MCP"'})


async def castigar_fallo() -> Response:
    """Retraso progresivo y bloqueo, con contador propio: no toca el de `/login` (§3.3)."""
    global _bloqueado_hasta, _esperando
    ahora = time.monotonic()
    if ahora < _bloqueado_hasta:
        return _demasiados(_bloqueado_hasta - ahora)
    if _esperando >= ESPERANDO_MAX:
        return _demasiados(8)
    while _fallos and ahora - _fallos[0] > VENTANA_FALLOS_S:
        _fallos.popleft()
    _fallos.append(ahora)
    if len(_fallos) >= FALLOS_MAX:
        _bloqueado_hasta = ahora + VENTANA_FALLOS_S
        _fallos.clear()
        retraso = 8.0
        logger.warning("mcp.acceso_bloqueado", segundos=VENTANA_FALLOS_S)
    else:
        retraso = min(0.5 * 2 ** (len(_fallos) - 1), 8.0)
    _esperando += 1
    try:
        await dormir(retraso)
    finally:
        _esperando -= 1
    return _sin_autorizar()


def _por_proxy(request: Request, settings: Settings) -> bool:
    return (settings.base_url or "").strip().lower().startswith("https://") or any(
        c in request.headers for c in CABECERAS_DE_PROXY)


def _bearer(request: Request) -> str | None:
    esquema, _, clave = request.headers.get("authorization", "").partition(" ")
    return clave.strip() if esquema.lower() == "bearer" and clave.strip() else None


async def comprobar(request: Request) -> Conexion | Response:
    """La conexión autenticada, o la respuesta con la que se rechaza."""
    settings = get_settings()
    if not settings.mcp_enabled or not hay_contrasena(settings):
        return rechazo(404, "No encontrado.")
    motivo = None
    origen = request.headers.get("origin")
    if _host_no_permitido(request, settings):
        motivo = "host"
    elif origen is not None and not _origen_permitido(origen, request, settings):
        motivo = "origen"
    elif _por_proxy(request, settings) and not settings.mcp_proxy_en_mi_red:
        motivo = "proxy"
    if motivo:
        logger.warning("mcp.acceso_rechazado", motivo=motivo)
        return rechazo(403, {
            "host": "Dirección no admitida. Usa la IP de ZascArr o añádela a ALLOWED_HOSTS.",
            "origen": "Origen no permitido.",
            "proxy": "ZascArr no atiende estas consultas a través de un proxy. Mira Ajustes.",
        }[motivo])
    clave = _bearer(request)
    if clave is None:
        return _sin_autorizar()         # no hay clave que adivinar: no cuenta como fallo
    try:
        async with _comprobando:
            conexion = await mcp_credenciales.comprobar(clave)
    except Exception as exc:  # noqa: BLE001 — sin poder comprobar la clave no entra nadie
        logger.warning("mcp.clave_sin_comprobar", error=type(exc).__name__)
        return rechazo(503, "Base de datos no disponible.")
    if conexion is None:
        logger.warning("mcp.acceso_rechazado", motivo="clave")
        return await castigar_fallo()
    return conexion


@contextmanager
def hueco(clave_id: str) -> Iterator[bool]:
    """`False` si ya hay demasiadas peticiones a la vez, de esta clave o en total."""
    if (_en_curso.get(clave_id, 0) >= SIMULTANEAS_POR_CLAVE
            or sum(_en_curso.values()) >= SIMULTANEAS_TOTAL):
        yield False
        return
    _en_curso[clave_id] = _en_curso.get(clave_id, 0) + 1
    try:
        yield True
    finally:
        _en_curso[clave_id] -= 1
        if not _en_curso[clave_id]:
            del _en_curso[clave_id]


class CuotaPorMinuto:
    """La `Cuota` de BL-IA10: ventana deslizante de un minuto por clave."""

    def permitir(self, principal_id: str) -> bool:
        ahora = time.monotonic()
        for ident in [i for i, c in _llamadas.items() if not c or ahora - c[-1] > 60]:
            del _llamadas[ident]
        cola = _llamadas.setdefault(principal_id, deque())
        while cola and ahora - cola[0] > 60:
            cola.popleft()
        if len(cola) >= LLAMADAS_POR_MINUTO:
            return False
        cola.append(ahora)
        return True
