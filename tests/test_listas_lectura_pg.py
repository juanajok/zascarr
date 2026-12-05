# ruff: noqa: E501, F401, F811
"""#1080: listas de lectura curadas sobre PostgreSQL real."""
from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from tests.test_asociar_fuente_b_pg import url_bd  # noqa: F401
from tests.test_vinculacion_previa_pg import cliente, entorno  # noqa: F401
from zascarr.models import (
    File,
    FileFormat,
    Issue,
    ReadingList,
    ReadingListItem,
    ReadingProgress,
    ReadingStatus,
    Series,
)
from zascarr.services import listas_lectura as servicio

pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                                reason="requiere TEST_DATABASE_URL")


async def _numero(s, sid, numero, leido=False):
    iid = uuid4()
    s.add(Issue(id=iid, series_id=sid, issue_number=numero, volume=1))
    await s.flush()
    s.add(File(id=uuid4(), issue_id=iid, file_path=f"/tmp/{uuid4()}.cbz",
               file_name="x.cbz", file_format=FileFormat.CBZ, metadata_={}, is_missing=False))
    if leido:
        s.add(ReadingProgress(id=uuid4(), issue_id=iid, status=ReadingStatus.COMPLETED))
    await s.flush()
    return iid


@pytest.mark.asyncio
async def test_crud_orden_duplicados_y_progreso(entorno):
    sid = uuid4()
    async with entorno.banco.fabrica() as s:
        s.add(Series(id=sid, title="Lista"))
        await s.flush()
        a = await _numero(s, sid, "1", leido=True)
        b = await _numero(s, sid, "2")
        c = await _numero(s, sid, "3")
        lista = await servicio.crear(s, "  Verano  ", "  Lecturas  ")
        await s.commit()
        lid = lista.id
    async with entorno.banco.fabrica() as s:
        resumen = await servicio.listar(s)
        assert resumen[0].nombre == "Verano" and resumen[0].descripcion == "Lecturas"
        await servicio.anadir(s, lid, a)
        await servicio.anadir(s, lid, b)
        await servicio.anadir(s, lid, c)
        with pytest.raises(servicio.ListaInvalidaError):
            await servicio.anadir(s, lid, a)
        assert await servicio.mover(s, lid, b, "subir") is True
        await s.commit()
    async with entorno.banco.fabrica() as s:
        datos = await servicio.detalle(s, lid)
        assert [x.numero for x in datos["items"]] == ["2", "1", "3"]
        assert datos["total"] == 3 and datos["leidos"] == 1
        assert [x.position for x in datos["items"]] == [1, 2, 3]
    async with entorno.banco.fabrica() as s:
        await servicio.quitar(s, lid, b)
        await s.commit()
    async with entorno.banco.fabrica() as s:
        datos = await servicio.detalle(s, lid)
        assert [x.numero for x in datos["items"]] == ["1", "3"]
        assert [x.position for x in datos["items"]] == [1, 2]
        await servicio.renombrar(s, lid, "Invierno", "")
        await s.commit()
    async with entorno.banco.fabrica() as s:
        assert (await servicio.detalle(s, lid))["lista"].name == "Invierno"


@pytest.mark.asyncio
async def test_borrar_no_toca_numeros_y_cascada(entorno):
    sid = uuid4()
    async with entorno.banco.fabrica() as s:
        s.add(Series(id=sid, title="Cascada"))
        await s.flush()
        iid = await _numero(s, sid, "1")
        lista = await servicio.crear(s, "Temporal")
        await s.commit()
        lid = lista.id
        await servicio.anadir(s, lid, iid)
        await s.commit()
    async with entorno.banco.fabrica() as s:
        await servicio.borrar(s, lid)
        await s.commit()
        assert await s.get(Issue, iid) is not None
        assert (await s.execute(select(func.count()).select_from(ReadingListItem))).scalar_one() == 0


@pytest.mark.asyncio
async def test_http_index_detalle_y_mover(entorno):
    sid = uuid4()
    async with entorno.banco.fabrica() as s:
        s.add(Series(id=sid, title="HTTP"))
        await s.flush()
        iid = await _numero(s, sid, "1")
        lista = await servicio.crear(s, "HTTP lista")
        await s.commit()
        lid = lista.id
    async with cliente() as c:
        r = await c.get("/ui/listas")
        assert r.status_code == 200 and "HTTP lista" in r.text
        d = await c.get(f"/ui/listas/{lid}")
        assert d.status_code == 200 and "HTTP lista" in d.text
        opciones = await c.get(f"/ui/listas/opciones/{sid}/{iid}")
        assert opciones.status_code == 200 and "Añadir a una lista" in opciones.text
        assert (await c.post("/ui/listas/anadir", data={"lista_id": str(lid),
                                                        "issue_id": str(iid)})).status_code == 303
        assert "HTTP lista" in (await c.get(f"/ui/listas/{lid}")).text


@pytest.mark.asyncio
async def test_consultas_acotadas(entorno):
    sid = uuid4()
    async with entorno.banco.fabrica() as s:
        s.add(Series(id=sid, title="Cuenta"))
        await s.flush()
        iid = await _numero(s, sid, "1")
        lista = await servicio.crear(s, "Cuenta")
        await s.commit()
        lid = lista.id
        await servicio.anadir(s, lid, iid)
        await s.commit()
    async with entorno.banco.fabrica() as s:
        antes = len(entorno.banco.sentencias)
        await servicio.listar(s)
        assert len(entorno.banco.sentencias) - antes == 1
        antes = len(entorno.banco.sentencias)
        await servicio.detalle(s, lid)
        # BL-LEC9 §7: el detalle suma 3 (archivos por defecto por lotes para «Leer»).
        assert len(entorno.banco.sentencias) - antes <= 5


@pytest.mark.asyncio
async def test_lista_leer_y_sin_archivo_con_postgres(entorno):
    """BL-LEC9 CA-9, CA-10: «Leer» abre el archivo por defecto (preferido > progreso) con la
    lista; un número sin archivo dice «Sin archivo para leer»."""
    sid = uuid4()
    async with entorno.banco.fabrica() as s:
        s.add(Series(id=sid, title="Leer"))
        await s.flush()
        con = uuid4()
        s.add(Issue(id=con, series_id=sid, issue_number="1", volume=1))
        sin = uuid4()
        s.add(Issue(id=sin, series_id=sid, issue_number="2", volume=1))
        await s.flush()
        con_progreso, preferido = uuid4(), uuid4()
        s.add(File(id=con_progreso, issue_id=con, file_path=f"/tmp/{uuid4()}.cbz",
                   file_name="a.cbz", file_format=FileFormat.CBZ, metadata_={}, is_missing=False))
        s.add(File(id=preferido, issue_id=con, file_path=f"/tmp/{uuid4()}.cbz",
                   file_name="b.cbz", file_format=FileFormat.CBZ, metadata_={}, is_missing=False))
        await s.flush()
        (await s.get(Issue, con)).metadata_ = {"lector_archivo": str(preferido)}
        s.add(ReadingProgress(id=uuid4(), issue_id=con, file_id=con_progreso,
                              status=ReadingStatus.READING))
        lista = await servicio.crear(s, "Evento")
        await s.flush()
        await servicio.anadir(s, lista.id, con)
        await servicio.anadir(s, lista.id, sin)
        await s.commit()
        lid = lista.id
    async with cliente() as c:
        r = await c.get(f"/ui/listas/{lid}")
    assert r.status_code == 200
    assert f'href="/ui/leer/{preferido}?lista={lid}"' in r.text
    assert f'href="/ui/leer/{con_progreso}?lista={lid}"' not in r.text
    assert r.text.count("Sin archivo para leer") == 1


@pytest.mark.asyncio
async def test_siguiente_de_la_lista_consultas_acotadas(entorno):
    """BL-LEC9 CA-13: el siguiente de la lista y el detalle no crecen con el tamaño de la lista."""
    from zascarr.services import lector

    async def _medir(cuantos):
        sid = uuid4()
        async with entorno.banco.fabrica() as s:
            s.add(Series(id=sid, title=f"Cuenta {cuantos}"))
            await s.flush()
            ids = [await _numero(s, sid, str(n)) for n in range(1, cuantos + 1)]
            lista = await servicio.crear(s, f"Larga {cuantos}")
            await s.flush()
            for iid in ids:
                await servicio.anadir(s, lista.id, iid)
            await s.commit()
            lid = lista.id
            primero = (await s.execute(select(File.id).where(File.issue_id == ids[0]))).scalar_one()
        async with entorno.banco.fabrica() as s:
            antes = len(entorno.banco.sentencias)
            r = await lector.siguiente_de_la_lista(s, primero, lid)
            siguiente = len(entorno.banco.sentencias) - antes
            assert r.estado == lector.LEER and str(r.issue.id) == str(ids[1])
            antes = len(entorno.banco.sentencias)
            await servicio.detalle(s, lid)
            detalle = len(entorno.banco.sentencias) - antes
        return siguiente, detalle

    assert await _medir(3) == await _medir(200)


@pytest.mark.asyncio
async def test_casacion_hace_consultas_acotadas(entorno):
    """BL-BIB6 §2.3: como mucho 4 consultas, sea cual sea el número de entradas; la clave de
    número la calcula Postgres y los cinco niveles casan contra columnas reales."""
    from tests._cbl import cbl, libro
    from zascarr.core.cbl import leer_cbl
    from zascarr.services import listas_cbl

    ids = {}
    async with entorno.banco.fabrica() as s:
        aqua = Series(id=uuid4(), title="Aquaman", start_year=1986, comic_vine_id=2050)
        spider = Series(id=uuid4(), title="Spider-Man")
        s.add_all([aqua, spider])
        await s.flush()
        for clave, serie, numero, cv in (("a1", aqua, "7", 111), ("a2", aqua, "8", None),
                                         ("s1", spider, "1", None)):
            ids[clave] = uuid4()
            s.add(Issue(id=ids[clave], series_id=serie.id, issue_number=numero, volume=1,
                        comic_vine_id=cv))
        await s.commit()
    entradas = leer_cbl(cbl(
        libro("x", "1", cv_numero=111), libro("x", "008", cv_serie=2050),
        libro("Aquaman", "007", 1986), libro("Spiderman", "1", 1963),
        *[libro(f"Nada {n}", str(n), cv_numero=900000 + n) for n in range(200)])).entradas
    async with entorno.banco.fabrica() as s:
        antes = len(entorno.banco.sentencias)
        resultado = await listas_cbl.vista_previa(s, entradas)
        assert len(entorno.banco.sentencias) - antes <= 4
    assert [(c.nivel, c.candidatos[0].issue_id) for c in resultado[:4]] == [
        (1, str(ids["a1"])), (2, str(ids["a2"])), (3, str(ids["a1"])),
        (5, str(ids["s1"]))]

