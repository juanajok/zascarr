"""BL-IA11 §3.2 con Postgres real: la clave, su caducidad y su relación con la contraseña."""
from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from tests._pg import url_asyncpg
from zascarr.config import get_settings
from zascarr.services import mcp_credenciales as cred
from zascarr.services import seguridad
from zascarr.services.runtime_settings import _ALL_FIELDS, RuntimeSettingsService

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="necesita Postgres (TEST_DATABASE_URL)")


@pytest.fixture
async def fabrica(monkeypatch):
    s = get_settings()
    originales = {c: getattr(s, c) for c in _ALL_FIELDS}
    motor = create_async_engine(url_asyncpg(URL))
    f = async_sessionmaker(motor, expire_on_commit=False)
    async with f() as db:
        previos = await RuntimeSettingsService(db).get_overrides()
        await RuntimeSettingsService(db).save({
            "auth_mode": "password", "auth_username": "", "auth_password_hash": "hash",
            "auth_session_version": 3, "mcp_enabled": True})
        await db.execute(text("DELETE FROM mcp_credentials"))
        await db.commit()

    async def _hash(_p):
        return "hash-nuevo"
    monkeypatch.setattr(seguridad, "hash_password_async", _hash)
    try:
        yield f
    finally:
        async with f() as db:
            await db.execute(text("DELETE FROM mcp_credentials"))
            row = await RuntimeSettingsService(db)._row()
            row.values = previos
            await db.commit()
        await motor.dispose()
        for c, v in originales.items():
            setattr(s, c, v)


async def _nueva(f, **kw):
    async with f() as db:
        clave = await cred.crear(db, **({"label": "pc", "incluir_pendientes": False} | kw))
        await db.commit()
    return clave


async def _sql(f, sentencia, **params):
    async with f() as db:
        r = await db.execute(text(sentencia), params)
        filas = r.mappings().all() if r.returns_rows else []
        await db.commit()
    return filas


async def test_clave_valida_con_sus_ambitos(fabrica):
    a = await cred.comprobar(await _nueva(fabrica), sesiones=fabrica)
    b = await cred.comprobar(await _nueva(fabrica, incluir_pendientes=True), sesiones=fabrica)
    assert a.scopes == {"library:read", "system:read"}
    assert b.scopes == {"library:read", "system:read", "pending:read"} and a.id != b.id


async def test_clave_mal_formada_o_con_otro_secreto_no_vale(fabrica):
    clave = await _nueva(fabrica)
    for mala in ("", "zmcp_", clave[:-1], clave + "A", clave[:-43] + "A" * 43,
                 "zmcp_0000000000000000_" + clave[-43:], clave.upper(), clave + "\n"):
        assert await cred.comprobar(mala, sesiones=fabrica) is None


async def test_clave_revocada_y_caducada(fabrica):
    clave = await _nueva(fabrica)
    async with fabrica() as db:
        (fila,) = await cred.listar(db)
        assert fila.expires_at - fila.created_at == timedelta(days=365)
        await cred.revocar(db, fila.id)
        await db.commit()
        assert await cred.listar(db) == []
    assert await cred.comprobar(clave, sesiones=fabrica) is None
    otra = await _nueva(fabrica)
    await _sql(fabrica, "UPDATE mcp_credentials SET expires_at = now() - interval '1 second'")
    assert await cred.comprobar(otra, sesiones=fabrica) is None


async def test_la_clave_no_esta_en_la_bd(fabrica):
    clave = await _nueva(fabrica)
    volcado = repr(await _sql(fabrica, "SELECT * FROM mcp_credentials"))
    assert clave not in volcado and clave[-43:] not in volcado


async def test_cambiar_contrasena_invalida_las_claves(fabrica):
    clave = await _nueva(fabrica)
    async with fabrica() as db:
        await seguridad.fijar_seguridad_desde_el_equipo(
            db, modo="password", usuario="", password="una-contrasena-nueva", base_url=None)
        await db.commit()
        assert await cred.listar(db) == []
    assert await cred.comprobar(clave, sesiones=fabrica) is None
    assert await cred.comprobar(await _nueva(fabrica), sesiones=fabrica) is not None


async def test_restablecer_por_consola_es_inmediato(fabrica):
    """Otro proceso cambia la fila: la memoria de la app sigue con la versión 3."""
    clave = await _nueva(fabrica)
    await _sql(fabrica, """UPDATE runtime_settings
                           SET "values" = jsonb_set("values", '{auth_session_version}', '4')""")
    assert get_settings().auth_session_version == 3
    assert await cred.comprobar(clave, sesiones=fabrica) is None


async def test_quitar_la_contrasena_desde_otro_proceso_es_inmediato(fabrica):
    clave = await _nueva(fabrica)
    await _sql(fabrica, """UPDATE runtime_settings
                           SET "values" = jsonb_set("values", '{auth_mode}', '"none"')""")
    assert await cred.comprobar(clave, sesiones=fabrica) is None


async def test_quitar_contrasena_apaga_y_revoca(fabrica):
    await _nueva(fabrica)
    async with fabrica() as db:
        await seguridad.fijar_seguridad_desde_el_equipo(
            db, modo="none", usuario="", password="", base_url=None)
        await db.commit()
        assert (await RuntimeSettingsService(db).get_overrides())["mcp_enabled"] is False
    assert get_settings().mcp_enabled is False
    (fila,) = await _sql(fabrica, "SELECT revoked_at FROM mcp_credentials")
    assert fila["revoked_at"] is not None


async def test_ultimo_uso_cada_cinco_minutos(fabrica):
    clave = await _nueva(fabrica)
    await cred.comprobar(clave, sesiones=fabrica)
    (uno,) = await _sql(fabrica, "SELECT last_used_at FROM mcp_credentials")
    assert uno["last_used_at"] is not None
    await cred.comprobar(clave, sesiones=fabrica)
    (dos,) = await _sql(fabrica, "SELECT last_used_at FROM mcp_credentials")
    assert dos == uno
    viejo = datetime.now(UTC) - timedelta(minutes=6)
    await _sql(fabrica, "UPDATE mcp_credentials SET last_used_at = :v", v=viejo)
    await cred.comprobar(clave, sesiones=fabrica)
    (tres,) = await _sql(fabrica, "SELECT last_used_at FROM mcp_credentials")
    assert tres["last_used_at"] > viejo


async def test_maximo_de_diez_claves_activas(fabrica):
    for _ in range(10):
        assert await _nueva(fabrica)
    assert await _nueva(fabrica) is None
    async with fabrica() as db:
        await cred.revocar(db, (await cred.listar(db))[0].id)
        await db.commit()
    assert await _nueva(fabrica)
