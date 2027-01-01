# ruff: noqa: E501
"""BL-IA03, pieza F, sobre PostgreSQL real: el cerrojo de instalación (I6, I30) y la entrada desde
«Por revisar» con la carpeta inmediata (I36, observación (c) de SecOps).
"""
from __future__ import annotations

import asyncio
import contextlib
import os
import sys
from pathlib import Path
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from tests._pg import url_asyncpg
from zascarr.models import ComicTradition, File, FileFormat, Issue, Series
from zascarr.services import investigar_pendiente as ip
from zascarr.services.ia_mensaje import entrada_desde_foto

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL")
RAIZ = Path(__file__).resolve().parents[1]


async def _bloqueado(motor) -> bool:
    async with motor.connect() as c:
        libre = (await c.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": ip.CLAVE_CERROJO})).scalar_one()
        if libre:
            await c.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": ip.CLAVE_CERROJO})
        return not libre


@pytest_asyncio.fixture
async def motor():
    m = create_async_engine(url_asyncpg(URL))
    try:
        yield m
    finally:
        await m.dispose()


@pytest.mark.asyncio
async def test_cerrojo_impide_dos_investigaciones_tambien_entre_procesos(motor):
    uno, otro = ip.CerrojoPostgres(url_asyncpg(URL)), ip.CerrojoPostgres(url_asyncpg(URL))
    assert await uno.tomar() is True
    try:
        assert await otro.tomar() is False
        # Otro proceso de verdad, con su propia conexión, tampoco lo consigue.
        codigo = (
            "import asyncio,sys\n"
            "from zascarr.services import investigar_pendiente as ip\n"
            "async def main():\n"
            "    c = ip.CerrojoPostgres(sys.argv[1])\n"
            "    ok = await c.tomar()\n"
            "    if ok: await c.soltar()\n"
            "    sys.exit(0 if not ok else 3)\n"
            "asyncio.run(main())\n")
        proc = await asyncio.create_subprocess_exec(sys.executable, "-c", codigo, url_asyncpg(URL),
                                                    cwd=str(RAIZ))
        assert await proc.wait() == 0
    finally:
        await uno.soltar()
    assert await otro.tomar() is True
    await otro.soltar()
    assert await _bloqueado(motor) is False


@pytest.mark.asyncio
async def test_cerrojo_se_libera_tras_cancelacion_plazo_y_excepcion_y_se_invalida_la_conexion_si_falla_el_unlock(motor):
    from tests.test_investigar_pendiente import _contexto, _entrada, _Proveedor

    # Cancelación y plazo vencido: el `finally` suelta el cerrojo.
    for modo in ("cancelar", "plazo"):
        cerrojo = ip.CerrojoPostgres(url_asyncpg(URL))
        prov = _Proveedor(bloquear=True)
        ident = ip.nuevo_investigacion_id()
        tarea = asyncio.create_task(ip.investigar(_entrada(), contexto=_contexto(cerrojo=cerrojo, llamar=prov),
                                                  investigacion_id=ident))
        await prov.empezada.wait()
        assert await _bloqueado(motor) is True
        if modo == "cancelar":
            ip.cancelar(ident)
        else:
            tarea.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await tarea
        assert await _bloqueado(motor) is False

    # Una excepción inesperada en el recorrido también lo suelta.
    cerrojo = ip.CerrojoPostgres(url_asyncpg(URL))

    class _Rara(BaseException):
        """No la captura el recorrido (no es `Exception`)."""

    async def rota(fuente, texto):
        raise _Rara

    with pytest.raises(_Rara):
        await ip.investigar(_entrada(), contexto=_contexto(cerrojo=cerrojo, buscar=rota))
    assert await _bloqueado(motor) is False

    # Si el `unlock` falla, la conexión se invalida y se cierra: Postgres suelta el cerrojo igual.
    cerrojo = ip.CerrojoPostgres(url_asyncpg(URL))
    assert await cerrojo.tomar() is True
    conexion = cerrojo._conexion

    async def falla(*a, **k):
        raise OSError("unlock roto")

    from sqlalchemy.ext.asyncio import AsyncConnection
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(AsyncConnection, "execute", falla)
        await cerrojo.soltar()
    assert conexion.invalidated or conexion.closed
    assert await _bloqueado(motor) is False


# --- I36: la entrada desde «Por revisar» ---------------------------------------------------------


@pytest_asyncio.fixture
async def sembrado(motor):
    fab = async_sessionmaker(motor, expire_on_commit=False)
    sid, otra, fid, fid_asignado = uuid4(), uuid4(), uuid4(), uuid4()
    ruta = "/biblio/raiz/Marvel/Spider-Man Saga/Spider-Man 012 (2011).cbz"
    async with fab() as s:
        s.add_all([
            Series(id=sid, title="Spider-Man", start_year=2011, volume=None, tradition=ComicTradition.AMERICAN,
                   comic_vine_id=990001, tebeosfera_slug=f"spider-{sid.hex[:6]}"),
            Series(id=otra, title="Hulk", start_year=1999, tradition=ComicTradition.AMERICAN),
        ])
        await s.flush()
        s.add_all([Issue(series_id=sid, issue_number="12"), Issue(series_id=sid, issue_number="13")])
        s.add(File(id=fid, file_path=ruta, file_name="Spider-Man 012 (2011).cbz", file_format=FileFormat.CBZ,
                   metadata_={"match_status": "unsorted", "notes": "NOTA-NO-SALE", "match_score": 0.4,
                              "candidates": [{"series_id": str(otra), "score": 0.3}]}))
        issue = Issue(series_id=otra, issue_number="1")
        s.add(issue)
        await s.flush()
        s.add(File(id=fid_asignado, file_path="/biblio/raiz/x/y.cbz", file_name="y.cbz", file_format=FileFormat.CBZ,
                   issue_id=issue.id, metadata_={"match_status": "unsorted"}))
        await s.commit()
    try:
        yield fab, sid, otra, fid, fid_asignado, ruta
    finally:
        async with fab() as s:
            await s.execute(text("DELETE FROM files WHERE id IN (:a, :b)"), {"a": fid, "b": fid_asignado})
            await s.execute(text("DELETE FROM series WHERE id IN (:a, :b)"), {"a": sid, "b": otra})
            await s.commit()


@pytest.mark.asyncio
async def test_entrada_desde_pendiente_da_la_carpeta_inmediata_igual_que_la_foto_de_g0b(sembrado):
    fab, sid, otra, fid, fid_asignado, ruta = sembrado
    async with fab() as s:
        entrada = await ip.entrada_desde_pendiente(s, fid, "elegir_edicion")
    assert entrada.carpeta == "Spider-Man Saga"
    assert entrada.nombre == "Spider-Man 012 (2011).cbz"
    assert "/" not in entrada.carpeta and "Marvel" not in repr(entrada) and "NOTA-NO-SALE" not in repr(entrada)
    ediciones = [c.edicion for c in entrada.catalogo]
    assert f"catalogo:{sid}" in ediciones and f"catalogo:{otra}" in ediciones
    spider = next(c for c in entrada.catalogo if c.edicion == f"catalogo:{sid}")
    assert set(spider.numeros) == {"12", "13"} and spider.ids_externos["comic_vine"] == "990001"
    assert ediciones == sorted(ediciones)

    # Misma entrada por la vía de G0-b (foto congelada con el mismo pendiente y el mismo catálogo).
    sys.path.insert(0, str(RAIZ / "scripts" / "medicion"))
    try:
        import g0b
    finally:
        sys.path.pop(0)
    from zascarr.core.matcher import normalize_title
    catalogo = [{"series_id": str(c.edicion.split(":", 1)[1]), "title": c.titulo, "start_year": c.anio,
                 "volume": c.volumen, "publisher": c.editorial, "numeros": list(c.numeros),
                 "ids_externos": dict(c.ids_externos)} for c in entrada.catalogo]
    por_id = {c["series_id"]: c for c in catalogo}
    por_titulo: dict = {}
    for c in catalogo:
        por_titulo.setdefault(normalize_title(c["title"] or ""), []).append(c)
    async with fab() as s:
        meta = (await s.execute(text("SELECT metadata FROM files WHERE id = :i"), {"i": fid})).scalar_one()
    foto = g0b._foto_de_caso({"ruta": ruta, "nombre": "Spider-Man 012 (2011).cbz", "meta": meta}, por_id, por_titulo)
    assert entrada_desde_foto(foto, "elegir_edicion") == entrada

    async with fab() as s:
        with pytest.raises(ip.PendienteNoDisponibleError):
            await ip.entrada_desde_pendiente(s, fid_asignado, "elegir_edicion")
        with pytest.raises(ip.PendienteNoDisponibleError):
            await ip.entrada_desde_pendiente(s, uuid4(), "elegir_edicion")
        from zascarr.services.ia_mensaje import TareaNoValidaError
        with pytest.raises(TareaNoValidaError):
            await ip.entrada_desde_pendiente(s, fid, "otra")
