"""BL-C4 (#151): arcos en orden de lectura, incluso entre series (PG real)."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import date
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests._pg import alembic, bd_efimera, url_asyncpg
from zascarr.models import (
    File,
    FileFormat,
    Issue,
    IssueFormat,
    ReadingProgress,
    ReadingStatus,
    Series,
    StoryArc,
    StoryArcIssue,
    Wishlist,
    WishlistOrigin,
    WishlistStatus,
)
from zascarr.services.arcos import (
    detalle_arco,
    listar_arcos,
    pedir_arco,
    primera_portada_de_arco,
    sagas_de_serie,
)

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason="requiere TEST_DATABASE_URL (Postgres real)")


@pytest.mark.asyncio
async def test_arco_cruza_series_y_respeta_reading_order():
    async with bd_efimera(TEST_DATABASE_URL) as url:
        alembic(url, "upgrade", "head")
        motor = create_async_engine(url_asyncpg(url), poolclass=NullPool)
        fab = async_sessionmaker(motor, expire_on_commit=False)
        try:
            async with fab() as s:
                a = Series(id=uuid4(), title="Batman")
                b = Series(id=uuid4(), title="Nightwing")
                s.add_all([a, b])
                await s.flush()
                i1 = Issue(id=uuid4(), series_id=a.id, issue_number="1", volume=1,
                           release_date=date(2011, 1, 1))
                i2 = Issue(id=uuid4(), series_id=b.id, issue_number="2", volume=1)
                s.add_all([i1, i2])
                await s.flush()
                s.add(File(id=uuid4(), file_path="/lib/b1.cbz", file_name="b1.cbz",
                           file_format=FileFormat.CBZ, issue_id=i1.id,
                           is_missing=False))
                arco = StoryArc(id=uuid4(), title="Court of Owls", is_crossover=True,
                                description="Orden cruzado")
                s.add(arco)
                await s.flush()
                s.add_all([
                    StoryArcIssue(story_arc_id=arco.id, issue_id=i2.id, reading_order=2),
                    StoryArcIssue(story_arc_id=arco.id, issue_id=i1.id, reading_order=1),
                ])
                s.add(ReadingProgress(issue_id=i1.id, status=ReadingStatus.COMPLETED))
                await s.commit()
                pagina = await listar_arcos(s)
                assert pagina.total == 1 and pagina.filas[0].numeros == 2
                assert pagina.filas[0].series == 2 and pagina.filas[0].is_crossover
                assert pagina.filas[0].leidos == 1
                detalle = await detalle_arco(s, arco.id)
                assert [f.series for f in detalle.filas] == ["Batman", "Nightwing"]
                assert [f.orden for f in detalle.filas] == [1, 2]
                assert detalle.filas[0].disponible is True
                assert detalle.leidos == 1 and detalle.filas[0].leido is True
                assert detalle.filas[1].leido is False
                sagas = await sagas_de_serie(s, a.id)
                assert len(sagas) == 1
                assert sagas[0].title == "Court of Owls"
                assert (sagas[0].desde, sagas[0].hasta, sagas[0].total) == (1, 1, 2)
                assert sagas[0].is_crossover is True
                assert await sagas_de_serie(s, uuid4()) == []
        finally:
            await motor.dispose()


@pytest.mark.asyncio
async def test_primera_portada_elige_miembro_disponible_y_cae_al_primero():
    async with bd_efimera(TEST_DATABASE_URL) as url:
        alembic(url, "upgrade", "head")
        motor = create_async_engine(url_asyncpg(url), poolclass=NullPool)
        fab = async_sessionmaker(motor, expire_on_commit=False)
        try:
            async with fab() as s:
                serie = Series(id=uuid4(), title="Batman")
                s.add(serie)
                await s.flush()
                i1 = Issue(id=uuid4(), series_id=serie.id, issue_number="1", volume=1)
                i2 = Issue(id=uuid4(), series_id=serie.id, issue_number="2", volume=1)
                s.add_all([i1, i2])
                await s.flush()
                arco = StoryArc(id=uuid4(), title="Saga con portada")
                s.add(arco)
                await s.flush()
                s.add_all([
                    StoryArcIssue(story_arc_id=arco.id, issue_id=i1.id, reading_order=1),
                    StoryArcIssue(story_arc_id=arco.id, issue_id=i2.id, reading_order=2),
                ])
                s.add(File(id=uuid4(), file_path="/lib/b2.cbz", file_name="b2.cbz",
                           file_format=FileFormat.CBZ, issue_id=i2.id, is_missing=False))
                await s.commit()
                # i2 es el único disponible: gana al orden de lectura de i1.
                assert await primera_portada_de_arco(s, arco.id) == (str(serie.id), str(i2.id))
                s.add(File(id=uuid4(), file_path="/lib/b1.cbz", file_name="b1.cbz",
                           file_format=FileFormat.CBZ, issue_id=i1.id, is_missing=False))
                await s.commit()
                # Ambos disponibles: manda el orden de lectura.
                assert await primera_portada_de_arco(s, arco.id) == (str(serie.id), str(i1.id))
                # Sin archivo disponible, cae al primer miembro; no devuelve None.
                for f in (await s.execute(select(File))).scalars().all():
                    f.is_missing = True
                await s.commit()
                assert await primera_portada_de_arco(s, arco.id) == (str(serie.id), str(i1.id))
                # Una saga sin miembros no tiene portada.
                vacia = StoryArc(id=uuid4(), title="Saga vacía")
                s.add(vacia)
                await s.commit()
                assert await primera_portada_de_arco(s, vacia.id) is None
        finally:
            await motor.dispose()


@pytest.mark.asyncio
async def test_crud_manual_de_una_saga():
    from zascarr.models import StoryArcIssue
    from zascarr.services.arcos import (
        agregar_numero,
        crear_arco,
        editar_arco,
        eliminar_arco,
        mover_numero,
        quitar_numero,
    )
    async with bd_efimera(TEST_DATABASE_URL) as url:
        alembic(url, "upgrade", "head")
        motor = create_async_engine(url_asyncpg(url), poolclass=NullPool)
        fab = async_sessionmaker(motor, expire_on_commit=False)
        try:
            async with fab() as s:
                a = Series(id=uuid4(), title="Batman")
                b = Series(id=uuid4(), title="Nightwing")
                s.add_all([a, b])
                await s.flush()
                i1 = Issue(id=uuid4(), series_id=a.id, issue_number="1", volume=1)
                i2 = Issue(id=uuid4(), series_id=b.id, issue_number="2", volume=1)
                s.add_all([i1, i2])
                await s.commit()
                r = await crear_arco(s, title="Saga nueva", description="", is_crossover=True)
                assert r.ok and r.arco.title == "Saga nueva"
                arc_id = r.arco.id
                r = await editar_arco(s, arc_id, title="Saga editada", description="D",
                                      is_crossover=False)
                assert r.ok and r.arco.title == "Saga editada"
                assert (await agregar_numero(s, arc_id, serie="Batman", numero="1")).ok
                assert (await agregar_numero(s, arc_id, serie="Nightwing", numero="2")).ok
                dup = await agregar_numero(s, arc_id, serie="Batman", numero="1")
                assert not dup.ok and "ya está" in dup.errores["numero"]
                await mover_numero(s, arc_id, i2.id, subir=True)
                filas = (await s.execute(select(StoryArcIssue).where(
                    StoryArcIssue.story_arc_id == arc_id)
                    .order_by(StoryArcIssue.reading_order))).scalars().all()
                assert [f.issue_id for f in filas] == [i2.id, i1.id]
                assert await quitar_numero(s, arc_id, i2.id)
                assert await eliminar_arco(s, arc_id)
                await s.commit()
                assert (await s.get(Issue, i1.id)) is not None
                assert (await s.get(Issue, i2.id)) is not None
                assert (await s.get(StoryArcIssue, (arc_id, i1.id))) is None
        finally:
            await motor.dispose()


@pytest.mark.asyncio
async def test_pedir_saga_anade_solo_lo_que_falta_y_respeta_orden():
    """BL-D7: un solo clic pide los números ausentes; no toca los ya pedidos."""
    async with bd_efimera(TEST_DATABASE_URL) as url:
        alembic(url, "upgrade", "head")
        motor = create_async_engine(url_asyncpg(url), poolclass=NullPool)
        fab = async_sessionmaker(motor, expire_on_commit=False)
        try:
            async with fab() as s:
                a = Series(id=uuid4(), title="Batman")
                b = Series(id=uuid4(), title="Nightwing")
                s.add_all([a, b])
                await s.flush()
                i1 = Issue(id=uuid4(), series_id=a.id, issue_number="1", volume=1)
                i2 = Issue(id=uuid4(), series_id=b.id, issue_number="2", volume=1)
                i3 = Issue(id=uuid4(), series_id=b.id, issue_number="3", volume=1)
                i4 = Issue(id=uuid4(), series_id=b.id, issue_number="4", volume=1)
                i5 = Issue(id=uuid4(), series_id=b.id, issue_number="5", volume=1)
                s.add_all([i1, i2, i3, i4, i5])
                await s.flush()
                s.add(File(id=uuid4(), file_path="/lib/b1.cbz", file_name="b1.cbz",
                           file_format=FileFormat.CBZ, issue_id=i1.id, is_missing=False))
                s.add(Wishlist(id=uuid4(), issue_id=i2.id, origen=WishlistOrigin.MANUAL,
                               priority=5))
                s.add(Wishlist(id=uuid4(), issue_id=i4.id, origen=WishlistOrigin.MANUAL,
                               priority=6, status=WishlistStatus.RETIRADO))
                # D8: un deseo de política se guarda por (serie, número), sin issue_id.
                s.add(Wishlist(id=uuid4(), series_id=b.id, numero=5,
                               origen=WishlistOrigin.POLICY, priority=5))
                arco = StoryArc(id=uuid4(), title="Court of Owls", is_crossover=True)
                s.add(arco)
                await s.flush()
                for pos, issue in enumerate((i1, i2, i3, i4, i5), start=1):
                    s.add(StoryArcIssue(story_arc_id=arco.id, issue_id=issue.id,
                                        reading_order=pos))
                await s.commit()
                r = await pedir_arco(s, arco.id)
                assert r.ok and r.anadidos == 1 and r.ya_pedidos == 3
                assert r.en_biblioteca == 1 and r.total == 5
                await s.commit()
                pedidos = (await s.execute(
                    select(Wishlist).where(Wishlist.issue_id == i3.id))).scalars().all()
                assert len(pedidos) == 1
                assert pedidos[0].origen == WishlistOrigin.MANUAL
                assert pedidos[0].priority == 3
                assert pedidos[0].notes == "Saga: Court of Owls"
                retirado = (await s.execute(
                    select(Wishlist).where(Wishlist.issue_id == i4.id))).scalars().all()
                assert len(retirado) == 1 and retirado[0].status == WishlistStatus.RETIRADO
                politica = (await s.execute(
                    select(Wishlist).where(Wishlist.series_id == b.id,
                                           Wishlist.numero == 5))).scalars().all()
                assert len(politica) == 1 and politica[0].issue_id is None
        finally:
            await motor.dispose()


# ── BL-SAGA1: leer una saga, también desde un tomo ───────────────────────────────────────────

@asynccontextmanager
async def _sesion():
    async with bd_efimera(TEST_DATABASE_URL) as url:
        alembic(url, "upgrade", "head")
        motor = create_async_engine(url_asyncpg(url), poolclass=NullPool)
        try:
            async with async_sessionmaker(motor, expire_on_commit=False)() as s:
                yield s, motor
        finally:
            await motor.dispose()


def _cbz(issue, nombre):
    return File(id=uuid4(), file_path=f"/lib/{nombre}.cbz", file_name=f"{nombre}.cbz",
                file_format=FileFormat.CBZ, issue_id=issue.id, is_missing=False)


async def _mundo_con_tomo(s, propios=(), total=3, prefijo=""):
    """Saga con Batman #1..#total; un tomo de la misma serie cubre #1 y #2."""
    serie = Series(id=uuid4(), title="Batman")
    s.add(serie)
    await s.flush()
    tomo = Issue(id=uuid4(), series_id=serie.id, issue_number=None, title="Año uno", volume=1,
                 format=IssueFormat.TRADE_PAPERBACK)
    s.add(tomo)
    await s.flush()
    archivo = _cbz(tomo, f"{prefijo}tomo")
    archivo.metadata_ = {"numeros_cubiertos": ["1", "2"]}
    numeros = [Issue(id=uuid4(), series_id=serie.id, issue_number=str(n), volume=1)
               for n in range(1, total + 1)]
    arco = StoryArc(id=uuid4(), title="Crisis")
    s.add_all([archivo, arco, *numeros])
    await s.flush()
    s.add_all([StoryArcIssue(story_arc_id=arco.id, issue_id=i.id, reading_order=p)
               for p, i in enumerate(numeros, 1)])
    s.add_all([_cbz(numeros[n - 1], f"b{n}") for n in propios])
    await s.commit()
    return SimpleNamespace(serie=serie, tomo=tomo, archivo=archivo, numeros=numeros, arco=arco)


async def test_saga_reconoce_un_numero_en_un_tomo_pg():
    """CA-11."""
    async with _sesion() as (s, _):
        m = await _mundo_con_tomo(s)
        d = await detalle_arco(s, m.arco.id)
        assert [(f.disponible, f.en_tomo, f.archivo_id) for f in d.filas] == [
            (True, True, str(m.archivo.id)), (True, True, str(m.archivo.id)), (False, False, None)]
        assert d.destino.tipo == "empezar" and d.destino.en_tomo is True
        assert d.destino.archivo_id == str(m.archivo.id)


@pytest.mark.parametrize("caso", ["marca_antigua", "lista_rota", "desaparecido", "desvinculado",
                                  "otra_serie"])
async def test_un_tomo_que_ya_no_vale_no_cuenta_pg(caso):
    """CA-12: se ignora, sin error y sin escribir nada."""
    async with _sesion() as (s, _):
        m = await _mundo_con_tomo(s)
        if caso == "marca_antigua":      # #1729: solo vale la lista del archivo
            m.archivo.metadata_ = {}
            for i in m.numeros[:2]:
                i.metadata_ = {"cubierto_por_tomo": str(m.archivo.id)}
        elif caso == "lista_rota":
            m.archivo.metadata_ = {"numeros_cubiertos": {"1": "2"}}
        elif caso == "desaparecido":
            m.archivo.is_missing = True
        elif caso == "desvinculado":
            m.archivo.issue_id = None
        else:
            otra = Series(id=uuid4(), title="Superman")
            s.add(otra)
            await s.flush()
            m.tomo.series_id = otra.id
        await s.commit()
        marcas = [dict(i.metadata_) for i in m.numeros]
        d = await detalle_arco(s, m.arco.id)
        assert not any(f.disponible or f.archivo_id for f in d.filas)
        assert d.destino is None
        assert [i.metadata_ for i in m.numeros] == marcas and not s.dirty


async def test_el_archivo_propio_gana_al_tomo_pg():
    """CA-13."""
    async with _sesion() as (s, _):
        m = await _mundo_con_tomo(s, propios=(1,))
        f1, f2, _f3 = (await detalle_arco(s, m.arco.id)).filas
        assert f1.archivo_id not in (None, str(m.archivo.id)) and f1.en_tomo is False
        assert f2.archivo_id == str(m.archivo.id) and f2.en_tomo is True


async def test_tomo_leido_cuenta_en_la_saga_sin_escribir_pg():
    """CA-14: ficha y listado dan la misma cifra; no se marca ningún número."""
    async with _sesion() as (s, _):
        m = await _mundo_con_tomo(s, propios=(3,))
        s.add(ReadingProgress(issue_id=m.tomo.id, status=ReadingStatus.COMPLETED))
        # También leído por su cuenta: no se cuenta dos veces.
        s.add(ReadingProgress(issue_id=m.numeros[0].id, status=ReadingStatus.COMPLETED))
        await s.commit()
        d = await detalle_arco(s, m.arco.id)
        assert d.leidos == 2 and d.destino.tipo == "continuar" and d.destino.nombre == "Batman #3"
        assert (await listar_arcos(s)).filas[0].leidos == 2
        assert len((await s.execute(select(ReadingProgress))).scalars().all()) == 2


async def test_destino_de_saga_retoma_el_tomo_a_medias_y_relee_pg():
    """§2.3: a medias gana; con todo leído, vuelve al primero; lo ilegible previo se cuenta."""
    async with _sesion() as (s, _):
        m = await _mundo_con_tomo(s, propios=(3,))
        p = ReadingProgress(issue_id=m.tomo.id, status=ReadingStatus.READING, current_page=40)
        s.add(p)
        await s.commit()
        d = (await detalle_arco(s, m.arco.id)).destino
        assert (d.tipo, d.nombre, d.pagina, d.en_tomo) == ("continuar", "Batman #1", 40, True)
        p.status = ReadingStatus.COMPLETED
        s.add(ReadingProgress(issue_id=m.numeros[2].id, status=ReadingStatus.COMPLETED))
        await s.commit()
        d = (await detalle_arco(s, m.arco.id)).destino
        assert (d.tipo, d.nombre, d.pagina) == ("releer", "Batman #1", 0)
        m.archivo.is_missing = True
        for fila in (await s.execute(select(ReadingProgress))).scalars().all():
            await s.delete(fila)
        await s.commit()
        d = (await detalle_arco(s, m.arco.id)).destino
        assert (d.tipo, d.nombre, d.previos) == ("empezar", "Batman #3", 2)


async def test_pedir_saga_no_pide_lo_que_esta_en_un_tomo_pg():
    """CA-15."""
    async with _sesion() as (s, _):
        m = await _mundo_con_tomo(s)
        r = await pedir_arco(s, m.arco.id)
        await s.commit()
        assert (r.anadidos, r.en_biblioteca) == (1, 2)
        assert (await s.execute(select(Wishlist.issue_id))).scalars().all() == [m.numeros[2].id]


async def test_saga_consultas_constantes_pg():
    """CA-19 y CA-20: ni más consultas con más números, ni escrituras."""
    from zascarr.services.lector import siguiente_de_la_saga

    async with _sesion() as (s, motor):
        chica = await _mundo_con_tomo(s, total=5)
        grande = await _mundo_con_tomo(s, total=200, prefijo="g")
        sentencias: list[str] = []
        event.listen(motor.sync_engine, "before_cursor_execute",
                     lambda _c, _cur, sql, *_a: sentencias.append(sql))
        cuentas = []
        for m in (chica, grande):
            s.expunge_all()
            sentencias.clear()
            await detalle_arco(s, m.arco.id)
            ficha = len(sentencias)
            s.expunge_all()
            sentencias.clear()
            r = await siguiente_de_la_saga(s, m.archivo.id, m.arco.id, m.numeros[0].id)
            assert r is not None
            cuentas.append((ficha, len(sentencias)))
            assert all(x.lstrip().upper().startswith("SELECT") for x in sentencias)
        assert cuentas[0] == cuentas[1]
        assert not s.dirty and not s.new


async def test_contexto_de_saga_no_escribe_pg():
    """CA-20: la ficha y el siguiente no dejan nada pendiente de guardar."""
    from zascarr.services.lector import siguiente_de_la_saga

    async with _sesion() as (s, _):
        m = await _mundo_con_tomo(s, propios=(3,))
        await detalle_arco(s, m.arco.id)
        r = await siguiente_de_la_saga(s, m.archivo.id, m.arco.id, m.numeros[0].id)
        assert r.issue.id == m.numeros[2].id
        assert not s.dirty and not s.new and not s.deleted


async def _tomo_intercalado(s):
    """Batman #1 (tomo) → Batman #3 (propio) → Batman #2 (el mismo tomo)."""
    m = await _mundo_con_tomo(s, propios=(3,))
    filas = {f.issue_id: f for f in (await s.execute(select(StoryArcIssue))).scalars().all()}
    for posicion, n in enumerate((0, 2, 1), 1):
        filas[m.numeros[n].id].reading_order = posicion
    await s.commit()
    return m


async def test_continuar_no_retrocede_a_la_primera_aparicion_del_tomo_pg():
    """R-2: el tomo tiene un solo progreso; lo leído en medio dice por dónde se iba."""
    async with _sesion() as (s, _):
        m = await _tomo_intercalado(s)
        s.add(ReadingProgress(issue_id=m.tomo.id, status=ReadingStatus.READING, current_page=5))
        await s.commit()
        d = (await detalle_arco(s, m.arco.id)).destino
        assert (d.tipo, d.nombre, d.pagina) == ("continuar", "Batman #1", 5)
        medio = ReadingProgress(issue_id=m.numeros[2].id, status=ReadingStatus.COMPLETED)
        s.add(medio)
        await s.commit()
        d = (await detalle_arco(s, m.arco.id)).destino
        assert (d.tipo, d.nombre, d.pagina) == ("continuar", "Batman #2", 5)
        assert d.issue_id == str(m.numeros[1].id) and d.archivo_id == str(m.archivo.id)
        medio.status = ReadingStatus.DROPPED
        await s.commit()
        assert (await detalle_arco(s, m.arco.id)).destino.nombre == "Batman #2"


async def test_un_numero_abandonado_no_empieza_la_saga_pg():
    """R-4."""
    async with _sesion() as (s, _):
        m = await _mundo_con_tomo(s, propios=(3,))
        p = ReadingProgress(issue_id=m.numeros[2].id, status=ReadingStatus.DROPPED)
        s.add(p)
        await s.commit()
        assert (await detalle_arco(s, m.arco.id)).destino.tipo == "empezar"
        p.status = ReadingStatus.ON_HOLD
        await s.commit()
        assert (await detalle_arco(s, m.arco.id)).destino.tipo == "continuar"


@pytest.mark.parametrize("queda", ["primero", "segundo"])
async def test_si_desaparece_un_tomo_vale_el_otro_que_lo_recopila_pg(queda):
    """#1729: antes la marca nombraba un solo tomo y el número se daba por perdido."""
    async with _sesion() as (s, _):
        m = await _mundo_con_tomo(s)
        tomo = Issue(id=uuid4(), series_id=m.serie.id, issue_number=None, title="Integral",
                     volume=1, format=IssueFormat.OMNIBUS)
        s.add(tomo)
        await s.flush()
        otro = _cbz(tomo, "integral")
        otro.metadata_ = {"numeros_cubiertos": ["1", "x", "2"]}      # lo que no es número no rompe
        s.add_all([otro, ReadingProgress(issue_id=tomo.id, status=ReadingStatus.COMPLETED)])
        await s.commit()
        # Leído en cualquiera de los dos, y cada número una sola vez.
        assert (await listar_arcos(s)).filas[0].leidos == 2
        assert [f.leido for f in (await detalle_arco(s, m.arco.id)).filas] == [True, True, False]
        vale, falta = (m.archivo, otro) if queda == "primero" else (otro, m.archivo)
        falta.is_missing = True
        await s.commit()
        d = await detalle_arco(s, m.arco.id)
        assert [f.archivo_id for f in d.filas] == [str(vale.id), str(vale.id), None]
        assert (await listar_arcos(s)).filas[0].leidos == (0 if queda == "primero" else 2)
