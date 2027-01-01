"""Claves de conexión del MCP (especificación BL-IA11 §3.2).

La clave se muestra una vez; aquí solo queda su SHA-256, que basta porque son 256 bits al azar y no
una contraseña. Vale mientras no cambie la versión de sesión con la que se creó, y eso se lee
SIEMPRE de la BD: `cli/seguridad.py` es otro proceso y no actualiza la memoria de la app.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import structlog
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.models import McpCredential, RuntimeSetting

logger = structlog.get_logger()

CADUCIDAD = timedelta(days=365)
MAX_ACTIVAS = 10
ANOTAR_USO_CADA = timedelta(minutes=5)
AMBITOS_BASE = ("library:read", "system:read")
AMBITO_PENDIENTES = "pending:read"
_CLAVE = re.compile(r"zmcp_([0-9a-f]{16})_[A-Za-z0-9_-]{43}")


@dataclass(frozen=True)
class Conexion:
    """Una clave ya comprobada."""
    id: str
    scopes: frozenset[str]


@dataclass(frozen=True)
class ClaveVisible:
    """Lo que enseña Ajustes: nunca la clave ni su huella."""
    id: UUID
    label: str
    created_at: datetime
    expires_at: datetime
    last_used_at: datetime | None
    con_pendientes: bool


def _huella(clave: str) -> str:
    return hashlib.sha256(clave.encode("ascii")).hexdigest()


def _entero(valor: Any) -> int:
    return valor if isinstance(valor, int) and not isinstance(valor, bool) else 0


async def _seguridad_vigente(db: AsyncSession) -> tuple[int, str]:
    """(versión de sesión, modo) guardados. Sin guardar, el modo es el del `.env`."""
    fila = (await db.execute(
        select(RuntimeSetting.values["auth_session_version"], RuntimeSetting.values["auth_mode"])
        .where(RuntimeSetting.id == 1))).first()
    version, modo = fila if fila else (None, None)
    return _entero(version), modo or get_settings().auth_mode


def _activas(version: int, ahora: datetime):
    return (McpCredential.revoked_at.is_(None), McpCredential.expires_at > ahora,
            McpCredential.session_version == version)


async def comprobar(clave: str, *, sesiones=None) -> Conexion | None:
    """La conexión de esta clave, o `None`. Las excepciones de la BD suben a quien llama."""
    partes = _CLAVE.fullmatch(clave)
    if partes is None:
        return None
    if sesiones is None:
        from zascarr.database import async_session_factory
        sesiones = async_session_factory
    async with sesiones() as db:
        fila = (await db.execute(
            select(McpCredential, RuntimeSetting.values["auth_session_version"],
                   RuntimeSetting.values["auth_mode"])
            .outerjoin(RuntimeSetting, RuntimeSetting.id == 1)
            .where(McpCredential.public_id == partes[1]))).first()
        if fila is None:
            return None
        c, version, modo = fila
        ahora = datetime.now(UTC)
        if (not hmac.compare_digest(c.secret_sha256, _huella(clave))
                or c.revoked_at is not None or c.expires_at <= ahora
                or c.session_version != _entero(version)
                or (modo or get_settings().auth_mode) == "none"):
            return None
        conexion = Conexion(str(c.id), frozenset(c.scopes))
        if c.last_used_at is None or ahora - c.last_used_at > ANOTAR_USO_CADA:
            try:
                await db.execute(update(McpCredential).where(McpCredential.id == c.id)
                                 .values(last_used_at=ahora))
                await db.commit()
            except Exception as exc:  # noqa: BLE001 — es informativo: la consulta sigue
                logger.warning("mcp.ultimo_uso_sin_anotar", error=type(exc).__name__)
        return conexion


async def crear(db: AsyncSession, *, label: str, incluir_pendientes: bool) -> str | None:
    """La clave nueva, que no se puede volver a obtener; `None` si ya hay `MAX_ACTIVAS`."""
    ahora = datetime.now(UTC)
    version, _ = await _seguridad_vigente(db)
    activas = (await db.execute(select(func.count()).select_from(McpCredential)
                                .where(*_activas(version, ahora)))).scalar_one()
    if activas >= MAX_ACTIVAS:
        return None
    public_id = secrets.token_hex(8)
    clave = f"zmcp_{public_id}_{secrets.token_urlsafe(32)}"
    ambitos = [*AMBITOS_BASE, *([AMBITO_PENDIENTES] if incluir_pendientes else [])]
    db.add(McpCredential(id=uuid4(), public_id=public_id, label=label, secret_sha256=_huella(clave),
                         scopes=ambitos, session_version=version, created_at=ahora,
                         expires_at=ahora + CADUCIDAD))
    await db.flush()
    return clave


async def listar(db: AsyncSession) -> list[ClaveVisible]:
    version, _ = await _seguridad_vigente(db)
    filas = (await db.execute(select(McpCredential).where(*_activas(version, datetime.now(UTC)))
                              .order_by(McpCredential.created_at, McpCredential.id))).scalars()
    return [ClaveVisible(c.id, c.label, c.created_at, c.expires_at, c.last_used_at,
                         AMBITO_PENDIENTES in c.scopes) for c in filas]


async def revocar(db: AsyncSession, ident: UUID) -> None:
    await db.execute(update(McpCredential)
                     .where(McpCredential.id == ident, McpCredential.revoked_at.is_(None))
                     .values(revoked_at=datetime.now(UTC)))


async def revocar_todas(db: AsyncSession) -> None:
    await db.execute(update(McpCredential).where(McpCredential.revoked_at.is_(None))
                     .values(revoked_at=datetime.now(UTC)))
