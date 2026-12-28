# ruff: noqa: E501
"""BL-REC1: qué queda cuando falla algo y ZascArr sigue en marcha.

Especificación: `docs/design/especificacion-BL-REC1.md` §4, §5 y §7."""
from __future__ import annotations

import asyncio
import errno
import os
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from sqlalchemy import event, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from tests import _rec1_pg as r
from tests._int9_pg import Taller, cbz
from tests.test_b23_flujo_pg import entorno, url_bd  # noqa: F401  (fixtures compartidas)
from zascarr.models import File, ImportRun, Series, Wishlist
from zascarr.services import importer as mod
from zascarr.services import tareas

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [pytest.mark.asyncio,
              pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")]

DISCOS = pytest.mark.parametrize("otro_disco", [False, True], ids=["un-disco", "dos-discos"])
NO_GUARDADO = "no se ha podido guardar. Sigue en descargas y se volverá a intentar."
NO_COLOCADO = "no se ha podido colocar en la biblioteca. Sigue en descargas y se volverá a intentar."
NO_BORRADO = "ya está en la biblioteca, pero no se ha podido borrar de descargas. Puedes borrarlo tú."


@pytest.fixture
def t(entorno) -> Taller:  # noqa: F811
    return Taller(entorno)


def recuentos(informe) -> tuple[int, int]:
    """Archivos registrados y ausentes según «Tu biblioteca en disco», en total y en su carpeta."""
    c = informe.comprobacion
    (raiz,) = c.raices
    assert (raiz["archivos"], raiz["ausentes"]) == (c.archivos_registrados, c.ausentes)
    return c.archivos_registrados, c.ausentes


async def pedido(t, numero: int = 11):
    sid = await t.serie()
    return sid, await t.deseo(sid, numero), cbz(t.transmission / f"Zorvak #{numero}.cbz")


@asynccontextmanager
async def rechazo(t, tabla: str, cuando: str = "true", *, al_confirmar: bool = False):
    """Postgres rechaza las filas de `tabla` que cumplan `cuando`, al insertar o en el propio `commit`."""
    tipo, momento = (("CONSTRAINT TRIGGER", "DEFERRABLE INITIALLY DEFERRED") if al_confirmar
                     else ("TRIGGER", ""))
    async with t.fabrica() as s:
        await s.execute(text(
            "CREATE FUNCTION rec1_rechaza() RETURNS trigger LANGUAGE plpgsql AS "
            f"$$ BEGIN IF {cuando} THEN RAISE EXCEPTION 'secreto de la base'; END IF; RETURN NEW; END $$"))
        await s.execute(text(
            f"CREATE {tipo} rec1_rechaza {'AFTER' if al_confirmar else 'BEFORE'} INSERT ON {tabla} "
            f"{momento} FOR EACH ROW EXECUTE FUNCTION rec1_rechaza()"))
        await s.commit()
    try:
        yield
    finally:
        async with t.fabrica() as s:
            await s.execute(text("DROP FUNCTION rec1_rechaza() CASCADE"))
            await s.commit()


# ── Un archivo que no se puede guardar ──────────────────────────────────────────────────────────

async def test_un_fallo_no_para_a_los_demas(t):
    await t.serie()
    llegan = [cbz(t.general / f"{letra} suelto.cbz") for letra in "abcd"]

    async with rechazo(t, "files", "NEW.file_name LIKE 'b %'"):
        informe = await r.ciclo(t)

    assert [p.name for p in llegan if p.exists()] == ["b suelto.cbz"]
    assert len(informe.unsorted) == 3
    assert informe.errors == [f"b suelto.cbz: {NO_GUARDADO}"]
    await r.cuadra(t, 3)
    await r.ciclo(t)
    await r.cuadra(t, 4)


@DISCOS
@pytest.mark.parametrize("al_confirmar", [False, True], ids=["al-insertar", "al-confirmar"])
async def test_falla_el_guardado(t, monkeypatch, al_confirmar, otro_disco):
    sid, wid, origen = await pedido(t)
    if otro_disco:
        r.separar_discos(monkeypatch.setattr, t.lib)

    async with rechazo(t, "files", al_confirmar=al_confirmar):
        informe = await r.ciclo(t)

    assert informe.errors == [f"Zorvak #11.cbz: {NO_GUARDADO}"] and informe.imported == []
    assert origen.exists() and r.visibles(t) == [] and r.ocultos(t) == []
    assert await r.fichas(t) == {} and await t.numeros(sid) == []
    assert await t.estado_de(wid) == "downloading"
    await r.ciclo(t)
    await t.ha_entrado(sid, wid)


@DISCOS
@pytest.mark.parametrize("llego", [True, False], ids=["llego", "no-llego"])
async def test_guardado_de_resultado_desconocido(t, monkeypatch, llego, otro_disco):
    """R5: se corta la conexión en pleno `commit` y no se sabe si llegó."""
    sid, wid, origen = await pedido(t)
    if otro_disco:
        r.separar_discos(monkeypatch.setattr, t.lib)
    real = AsyncSession.commit

    async def commit(self):
        if not self.sync_session.info.pop("ficha", False):
            return await real(self)
        if llego:
            await real(self)
        raise DBAPIError("COMMIT", None, ConnectionError("se cortó"))

    event.listen(Session, "after_flush", r.marcar_fichas)
    try:
        with monkeypatch.context() as m:
            m.setattr(AsyncSession, "commit", commit)
            async with t.fabrica() as s:
                informe = await mod.Importer(s).scan_and_import()
    finally:
        event.remove(Session, "after_flush", r.marcar_fichas)
    assert informe.errors == [f"Zorvak #11.cbz: {NO_GUARDADO}"]
    assert origen.exists() and r.visibles(t) == [] and r.ocultos(t) == []
    assert len(await r.fichas(t)) == int(llego)

    await r.ciclo(t)
    await t.ha_entrado(sid, wid)
    await r.cuadra(t, 1)


async def test_ruta_de_una_ficha_ausente(t):
    """R8: falta un tebeo registrado y llega otra copia distinta del mismo número. La ruta es de la primera."""
    await t.serie()
    cbz(t.general / "Zorvak 003 (2011).cbz")
    await r.ciclo(t)
    (primera,) = await r.fichas(t)
    Path(primera).unlink()
    cbz(t.general / "Zorvak 003 (2011).cbz")

    informe = await r.ciclo(t)

    assert informe.errors == []
    assert r.visibles(t) == ["Comics/Zorvak (2011)/Zorvak #003 (1).cbz"]
    assert len(await r.fichas(t)) == 2


async def test_falla_el_informe(t):
    sid, wid, _ = await pedido(t)
    async with rechazo(t, "import_runs"):
        with pytest.raises(DBAPIError):
            await r.ciclo(t)
    await r.cerrar_deseos(t)
    await t.ha_entrado(sid, wid)
    assert await r.total(t, ImportRun) == 0


# ── Colocar y borrar ────────────────────────────────────────────────────────────────────────────

@DISCOS
async def test_nunca_hay_archivo_sin_ficha(t, monkeypatch, otro_disco):
    """R2: cuando el archivo aparece, cualquiera puede ver ya su ficha."""
    await pedido(t)
    cbz(t.general / "Cosa sin serie.cbz")
    if otro_disco:
        r.separar_discos(monkeypatch.setattr, t.lib)
    bucle, faltan = asyncio.get_running_loop(), []

    def antes(nombre):
        rutas = asyncio.run_coroutine_threadsafe(r.fichas(t), bucle).result(10)
        if nombre not in {Path(x).name for x in rutas}:
            faltan.append(nombre)

    enlaces = r.Enlaces(monkeypatch, antes=antes)
    await r.ciclo(t)
    assert len(enlaces.nombres) == 2 and faltan == []


@DISCOS
async def test_nombre_ocupado_al_colocar(t, monkeypatch, otro_disco):
    sid, wid, _ = await pedido(t)
    if otro_disco:
        r.separar_discos(monkeypatch.setattr, t.lib)
    ajeno = t.lib / "Comics" / "Zorvak (2011)" / "Zorvak #011.cbz"
    bucle, rutas = asyncio.get_running_loop(), []

    def antes(_nombre):
        if not ajeno.exists():
            ajeno.write_bytes(b"lo ha dejado otra persona")
        rutas.extend(asyncio.run_coroutine_threadsafe(r.fichas(t), bucle).result(10))

    enlaces = r.Enlaces(monkeypatch, antes=antes)
    informe = await r.ciclo(t)

    assert informe.errors == [] and ajeno.read_bytes() == b"lo ha dejado otra persona"
    assert enlaces.nombres == ["Zorvak #011.cbz", "Zorvak #011 (1).cbz"]
    assert [Path(x).name for x in rutas] == enlaces.nombres     # primero la ficha, luego el archivo
    f = await t.unico()
    assert f.ruta.name == "Zorvak #011 (1).cbz" and f.en[2] == "11"
    assert await t.estado_de(wid) == "imported" and r.ocultos(t) == []


@DISCOS
async def test_no_se_puede_colocar(t, monkeypatch, otro_disco):
    sid, wid, origen = await pedido(t)
    if otro_disco:
        r.separar_discos(monkeypatch.setattr, t.lib)

    def antes(_nombre):
        raise OSError(errno.EIO, "fallo del disco")

    with monkeypatch.context() as m:
        r.Enlaces(m, antes=antes)
        informe = await r.ciclo(t)
    assert informe.errors == [f"Zorvak #11.cbz: {NO_COLOCADO}"] and informe.imported == []
    assert origen.exists() and r.visibles(t) == [] and r.ocultos(t) == []
    async with t.fabrica() as s:
        ficha = (await s.execute(select(File))).scalar_one()
    assert ficha.is_missing and ficha.missing_since is not None
    assert recuentos(informe) == (1, 1)
    assert await t.estado_de(wid) == "downloading"

    informe = await r.ciclo(t)
    await t.ha_entrado(sid, wid)
    await r.cuadra(t, 1)
    assert recuentos(informe) == (1, 0)


@DISCOS
async def test_original_que_no_se_puede_borrar(t, monkeypatch, otro_disco):
    sid, wid, origen = await pedido(t)
    if otro_disco:
        r.separar_discos(monkeypatch.setattr, t.lib)
    borrar = os.unlink

    def unlink(ruta, **k):
        if Path(str(ruta)).name == origen.name:
            raise PermissionError(errno.EACCES, "Permission denied", str(ruta))
        borrar(ruta, **k)

    monkeypatch.setattr(os, "unlink", unlink)
    informes = [await r.ciclo(t) for _ in range(3)]

    assert [i.errors for i in informes] == [[f"Zorvak #11.cbz: {NO_BORRADO}"], [], []]
    assert [len(i.imported) for i in informes] == [1, 0, 0]
    assert [len(i.duplicates) for i in informes] == [0, 1, 1]
    assert origen.exists()
    await t.ha_entrado(sid, wid)
    await r.cuadra(t, 1)


@DISCOS
async def test_numero_que_no_se_puede_crear(t, monkeypatch, otro_disco):
    """R13: se sabe antes de colocarlo, así que aparece una sola vez y ya en `_Unsorted`."""
    sid, wid, _ = await pedido(t)
    if otro_disco:
        r.separar_discos(monkeypatch.setattr, t.lib)
    enlaces = r.Enlaces(monkeypatch)
    async with rechazo(t, "issues"):
        informe = await r.ciclo(t)
    assert informe.errors == [] and len(informe.unsorted) == 1
    assert enlaces.nombres == ["Zorvak #11.cbz"]
    await t.sigue_como_hoy(sid, wid)
    await r.cuadra(t, 1)


# ── Bloqueos y avisos ───────────────────────────────────────────────────────────────────────────

async def test_sin_bloqueos_al_copiar(t, monkeypatch):
    """R14: con dos números pedidos de la misma serie, el primero no deja nada bloqueado para el segundo."""
    sid = await t.serie()
    for n in (11, 12):
        await t.deseo(sid, n)
        cbz(t.transmission / f"Zorvak #{n}.cbz")
    r.separar_discos(monkeypatch.setattr, t.lib)
    bucle, ocupados, leer = asyncio.get_running_loop(), [], mod._triage_sin_bloquear

    async def editar():
        async with t.fabrica() as s:
            try:
                await s.execute(select(Series.id).where(Series.id == sid).with_for_update(nowait=True))
                await s.execute(select(Wishlist.id).with_for_update(nowait=True))
            except DBAPIError as exc:
                ocupados.append(type(exc.orig).__name__)

    async def leer_y_mirar(path):
        async with t.fabrica() as s:
            if not (await s.execute(text("SELECT pg_try_advisory_xact_lock(326, 1)"))).scalar():
                ocupados.append(f"contenido, al leer {path.name}")
        return await leer(path)

    asegurar = os.fsync

    def fsync(fd):
        asyncio.run_coroutine_threadsafe(editar(), bucle).result(10)
        asegurar(fd)

    monkeypatch.setattr(mod, "_triage_sin_bloquear", leer_y_mirar)
    monkeypatch.setattr(os, "fsync", fsync)
    informe = await r.ciclo(t)

    assert informe.errors == [] and len(informe.imported) == 2
    assert ocupados == []


@pytest.mark.parametrize(("letras", "resumen"), [
    ("a", "Descargas revisadas"),
    ("ab", "Descargas revisadas. 1 archivo no se ha podido importar."),
    ("abc", "Descargas revisadas. 2 archivos no se han podido importar."),
])
async def test_textos_de_fallo(t, letras, resumen):
    """§5. El aviso de tareas lo dice, y ningún texto lleva mensajes de la base de datos ni rutas."""
    tareas._reset_para_pruebas()
    for letra in letras:
        cbz(t.general / f"{letra} suelto.cbz")
    async with rechazo(t, "files", "NEW.file_name NOT LIKE 'a %'"):
        informe = await r.ciclo(t)
    (tarea,) = [x for x in tareas._tareas.values() if x.tipo.value == "importar"]
    assert tarea.detalle == resumen
    async with t.fabrica() as s:
        guardado = (await s.execute(select(ImportRun.details))).scalar_one()
    for linea in [*informe.errors, *guardado["errors"]]:
        assert "secreto" not in linea and "SQL" not in linea and str(t.general) not in linea
        assert linea.endswith(NO_GUARDADO)
    assert len(informe.errors) == len(letras) - 1
    assert await r.total(t, File) == 1
