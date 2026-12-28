# ruff: noqa: E501
"""BL-INT9 R9 y R20: dos sesiones de Postgres a la vez.

Especificación: `docs/design/especificacion-BL-INT9.md` §4, «Si lo cancelas mientras se importa»."""
from __future__ import annotations

import asyncio
import os
import time
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, select, text

from tests._int9_pg import Taller, cbz
from tests.test_b23_flujo_pg import entorno, url_bd  # noqa: F401  (fixtures compartidas)
from zascarr.models import File, FileFormat, Issue, Series, Wishlist
from zascarr.services.importer import Importer
from zascarr.services.tokens_revision import (
    ArchivoFirmado,
    VinculacionFirmada,
    crear_token_vinculacion,
)
from zascarr.services.vinculacion import ConflictoDeBloqueoError, VinculacionDeArchivos
from zascarr.services.wishlist import WishlistService

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [pytest.mark.asyncio,
              pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")]
SECRETO = "s" * 64
#: Lo que tarda en verse que alguien espera. El importador, sin esperas, acaba antes.
UN_RATO = 1.2


@pytest.fixture
def t(entorno) -> Taller:  # noqa: F811
    return Taller(entorno)


async def sigue_esperando(tarea: asyncio.Task) -> bool:
    return not (await asyncio.wait({tarea}, timeout=UN_RATO))[0]


@asynccontextmanager
async def ocupando(t: Taller, sentencia, **valores):
    """Otra sesión con algo bloqueado y sin confirmar."""
    async with t.fabrica() as s:
        await s.execute(sentencia, valores)
        yield s
        await s.rollback()


async def quitar(t: Taller, wid: UUID) -> None:
    async with t.fabrica() as s:
        await WishlistService(s).remove(wid)
        await s.commit()


# ── R20: cancelar mientras se importa ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("se_confirma", [True, False], ids=["se-confirma", "se-deshace"])
async def test_cancelacion_en_curso(t, se_confirma):
    """La cancelación llega antes: el importador la espera y hace caso a cómo acaba."""
    sid = await t.serie()
    wid = await t.deseo(sid)
    cbz(t.transmission / "Zorvak #11.cbz")
    async with ocupando(t, delete(Wishlist).where(Wishlist.id == wid)) as otra:
        ciclo = asyncio.create_task(t.ciclo())
        assert await sigue_esperando(ciclo)
        await (otra.commit() if se_confirma else otra.rollback())
        await asyncio.wait_for(ciclo, 15)
    if se_confirma:
        await t.sigue_como_hoy(sid)
        assert await t.estado_de(wid) is None
    else:
        await t.ha_entrado(sid, wid)


async def test_cancelar_despues_de_comprobar_espera_al_ciclo(t):
    sid = await t.serie()
    wid = await t.deseo(sid)
    cbz(t.transmission / "Zorvak #11.cbz")
    async with t.fabrica() as s:
        await Importer(s).scan_and_import()
        cancelacion = asyncio.create_task(quitar(t, wid))
        assert await sigue_esperando(cancelacion)
        await s.commit()
    await asyncio.wait_for(cancelacion, 10)
    await t.ha_entrado(sid)
    assert await t.estado_de(wid) is None


async def test_deseo_ocupado_demasiado_tiempo_va_a_por_revisar(t, monkeypatch):
    """El importador no se queda colgado, y el resto del ciclo sigue."""
    from zascarr.services import numero_pedido

    monkeypatch.setattr(numero_pedido, "ESPERA_MAXIMA_S", 0.5)
    sid, otra_serie = await t.serie(), await t.serie("Mirdal")
    wid = await t.deseo(sid)
    cbz(t.transmission / "Zorvak #11.cbz")
    cbz(t.transmission / "Mirdal 003.cbz")
    async with ocupando(t, select(Wishlist.id).where(Wishlist.id == wid).with_for_update()):
        await asyncio.wait_for(t.ciclo(), 15)
    revisar, colocado = sorted(await t.archivos(), key=lambda f: f.en is not None)
    assert revisar.por_revisar and colocado.en == ("Mirdal", 2011, "3")
    assert await t.numeros(sid) == [] and len(await t.numeros(otra_serie, "3")) == 1
    assert await t.estado_de(wid) == "downloading"


@pytest.mark.parametrize("primero", ["la-retirada", "el-importador"])
async def test_retirar_la_serie_a_la_vez_no_se_interbloquea(t, primero):
    """El orden de `retirada_serie`: serie, números y deseos. Ninguno de los dos cae."""
    sid = await t.serie()
    wid = await t.deseo(sid)
    cbz(t.transmission / "Zorvak #11.cbz")

    async def bloquear_serie(s):
        await s.execute(select(Series.id).where(Series.id == sid).with_for_update())

    async def retirar(s):
        await s.execute(select(Issue.id).where(Issue.series_id == sid).with_for_update())
        await s.execute(select(Wishlist.id).where(Wishlist.series_id == sid).with_for_update())
        await s.execute(delete(Series).where(Series.id == sid))
        await s.commit()

    if primero == "la-retirada":
        async with t.fabrica() as s:
            await bloquear_serie(s)
            ciclo = asyncio.create_task(t.ciclo())
            assert await sigue_esperando(ciclo)
            await asyncio.wait_for(retirar(s), 5)
        await asyncio.wait_for(ciclo, 15)
        f = await t.unico()
        assert f.en is None and "_Unsorted" in f.ruta.parts
    else:
        async def entera():
            async with t.fabrica() as s:
                await bloquear_serie(s)
                await retirar(s)

        async with t.fabrica() as s:
            await Importer(s).scan_and_import()
            retirada = asyncio.create_task(entera())
            assert await sigue_esperando(retirada)
            await s.commit()
        await asyncio.wait_for(retirada, 10)
        assert (await t.unico()).en is None         # sin serie: el archivo sigue en el disco
    assert await t.estado_de(wid) is None


# ── R9: el asistente y el importador, con el mismo número ───────────────────────────────────────

async def en_la_biblioteca(t: Taller, nombre: str, *, ausente: bool = False) -> tuple[UUID, os.stat_result]:
    """Un archivo registrado sin número y lo que firmaría el asistente para vincularlo al 11."""
    ruta = cbz(t.lib / "Comics" / nombre)
    fid, st = uuid4(), ruta.stat()
    async with t.fabrica() as s:
        s.add(File(id=fid, file_path=str(ruta), file_name=nombre, file_format=FileFormat.CBZ,
                   is_missing=ausente, metadata_={"match_status": "unsorted"}))
        await s.commit()
    return fid, st


def firmar(sid: UUID, fid: UUID, st, numero: str = "11") -> str:
    return crear_token_vinculacion(VinculacionFirmada(
        clave="grupo", series_id=str(sid), operacion=str(uuid4()),
        archivos=(ArchivoFirmado(str(fid), numero, "single_issue", st.st_size, st.st_mtime_ns),)),
        SECRETO)


async def vincular(t: Taller, token: str, servicio=VinculacionDeArchivos):
    async with t.fabrica() as s:
        return await servicio(s, secret=SECRETO, biblioteca=t.lib).confirmar(token)


async def test_asistente_e_importador_a_la_vez_no_duplican(t):
    """El importador tiene el número sin confirmar: el asistente lo espera y no crea otro."""
    sid = await t.serie()
    await t.deseo(sid)
    fid, st = await en_la_biblioteca(t, "Zorvak 011 (Copia).cbz")
    cbz(t.transmission / "Zorvak #11.cbz")
    async with t.fabrica() as s:
        await Importer(s).scan_and_import()
        asistente = asyncio.create_task(vincular(t, firmar(sid, fid, st)))
        assert await sigue_esperando(asistente)
        await s.commit()
    r = await asyncio.wait_for(asistente, 15)
    assert [a.motivo for a in r.resultado.archivos] == ["numero_ya_existe"]
    assert len(await t.numeros(sid)) == 1


async def test_importador_espera_al_asistente_y_usa_su_numero(t):
    sid = await t.serie()
    wid = await t.deseo(sid)
    fid, st = await en_la_biblioteca(t, "Zorvak 011 (Copia).cbz")
    seguir, dentro = asyncio.Event(), asyncio.Event()

    class ConPausa(VinculacionDeArchivos):
        async def _purgar(self):            # con el número ya creado y sin confirmar
            dentro.set()
            await seguir.wait()

    asistente = asyncio.create_task(vincular(t, firmar(sid, fid, st), ConPausa))
    await asyncio.wait_for(dentro.wait(), 10)
    cbz(t.transmission / "Zorvak #11.cbz")
    ciclo = asyncio.create_task(t.ciclo())
    assert await sigue_esperando(ciclo)
    seguir.set()
    await asyncio.wait_for(asyncio.gather(asistente, ciclo), 15)
    assert [f.en for f in await t.archivos()] == [("Zorvak", 2011, "11")] * 2
    assert len(await t.numeros(sid)) == 1
    assert await t.estado_de(wid) == "imported"


async def test_asistente_e_importador_no_se_interbloquean(t, monkeypatch):
    """El asistente tiene el archivo y quiere el número; el importador, al revés. Un
    interbloqueo desharía el ciclo entero con los archivos ya movidos."""
    from zascarr.services import vinculacion

    monkeypatch.setattr(vinculacion, "ESPERA_POR_EL_NUMERO_S", 2.5)
    sid = await t.serie()
    wid = await t.deseo(sid)
    # Consta como desaparecido y está: la comprobación del ciclo tiene que escribir en su fila.
    fid, st = await en_la_biblioteca(t, "Zorvak 011 (Copia).cbz", ausente=True)
    cbz(t.transmission / "Zorvak #11.cbz")
    con_numero, con_archivo = asyncio.Event(), asyncio.Event()

    class Asistente(VinculacionDeArchivos):
        async def _gancho_con_filas_bloqueadas(self):
            con_archivo.set()

    original = Importer._comprobar_biblioteca

    async def comprobar(self):
        con_numero.set()
        await con_archivo.wait()
        await asyncio.sleep(0.4)            # el asistente ya está pidiendo el número
        return await original(self)

    monkeypatch.setattr(Importer, "_comprobar_biblioteca", comprobar)
    ciclo = asyncio.create_task(t.ciclo())
    await asyncio.wait_for(con_numero.wait(), 10)
    asistente = asyncio.create_task(vincular(t, firmar(sid, fid, st), Asistente))
    informe, _ = await asyncio.wait_for(asyncio.gather(ciclo, asistente, return_exceptions=True), 20)
    assert not isinstance(informe, BaseException), informe
    assert informe.reappeared == ["Zorvak 011 (Copia).cbz"]
    assert len(await t.numeros(sid)) == 1
    assert await t.estado_de(wid) == "imported"


@pytest.mark.parametrize("escrito", ["11", "011"])
async def test_el_asistente_no_espera_sin_limite_por_el_numero(t, monkeypatch, escrito):
    from zascarr.services import vinculacion

    monkeypatch.setattr(vinculacion, "ESPERA_POR_EL_NUMERO_S", 0.5)
    sid = await t.serie()
    fid, st = await en_la_biblioteca(t, "Zorvak 011.cbz")
    cerrojo = text("SELECT pg_advisory_xact_lock(hashtextextended('vinc_num:' || :s || ':' || :n, 0))")
    async with ocupando(t, cerrojo, s=str(sid), n="11"):
        antes = time.monotonic()
        with pytest.raises(ConflictoDeBloqueoError):
            await asyncio.wait_for(vincular(t, firmar(sid, fid, st, escrito)), 8)
        assert time.monotonic() - antes < 5
    assert await t.numeros(sid) == []
