"""BL-NUM1 contra Postgres real: todas las pantallas cuentan igual, también el filtro en SQL."""
from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import select

from tests.test_cuenta_numeros import CASOS
from tests.test_politica_d8_pg import (  # noqa: F401 (db es una fixture)
    aceptar_aviso,
    crear_issue,
    crear_item,
    crear_serie,
    db,
    estado_de,
    numeros_de_politica,
)
from zascarr.models import (
    File,
    FileFormat,
    Issue,
    IssueFormat,
    Series,
    WishlistOrigin,
    WishlistPolicy,
    WishlistStatus,
)
from zascarr.services.coleccion import (
    COMPLETA,
    FALTAN,
    NO_CALCULABLE,
    estado_de_coleccion,
    ids_por_estado,
)
from zascarr.services.orchestrator import Orchestrator
from zascarr.services.politica import querer_de_serie
from zascarr.services.resumen import resumen_biblioteca
from zascarr.services.series import condicion_estado_coleccion, huecos_de_serie

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"),
                       reason="requiere TEST_DATABASE_URL (Postgres real)")]


async def _con_lista(db, total, lista, tengo, *, volumen=None, locked=()):  # noqa: F811
    serie = await crear_serie(db, total_issues=total)
    serie.comic_vine_id = 900_000_000 + uuid4().int % 90_000_000
    serie.locked_fields = list(locked)
    if lista is not None:
        serie.metadata_ = {"numeros_fuente": {
            "volumen": volumen or serie.comic_vine_id, "numeros": sorted(lista), "otros": []}}
    await db.flush()
    for n in sorted(tengo):
        await crear_issue(db, serie, str(n))
    return serie


async def _filtros(db, serie) -> set[str]:  # noqa: F811
    """En qué filtros «Estado» de la Biblioteca (SQL) sale la serie."""
    salen = set()
    for tipo in (COMPLETA, FALTAN, NO_CALCULABLE):
        if (await db.execute(select(Series.id).where(
                condicion_estado_coleccion(tipo), Series.id == serie.id))).scalar_one_or_none():
            salen.add(tipo)
    return salen


@pytest.mark.parametrize(("total", "lista", "tengo", "estado"), [
    (*CASOS["Flashpoint"], COMPLETA), (6, None, set(range(6)), FALTAN),
    (*CASOS["Animal Man"], FALTAN), (*CASOS["Booster Gold"], FALTAN),
    (*CASOS["Green Lantern"], FALTAN), (*CASOS["Runaways"], NO_CALCULABLE),
    (1, None, set(range(1, 19)), COMPLETA), (3, [0, 1, 2], {0, 1, 2}, COMPLETA),
])
async def test_ficha_api_inicio_filtro_y_politica_dicen_lo_mismo(db, total, lista, tengo, estado):  # noqa: F811
    antes = await resumen_biblioteca(db)
    serie = await _con_lista(db, total, lista, tengo)
    huecos = await huecos_de_serie(db, serie)                       # ficha y API
    assert (await estado_de_coleccion(db, serie)).tipo == estado
    assert await _filtros(db, serie) == {estado}                     # Biblioteca
    for tipo in (COMPLETA, FALTAN, NO_CALCULABLE):
        assert (serie.id in await ids_por_estado(db, tipo)) is (tipo == estado)
    despues = await resumen_biblioteca(db)                           # Inicio
    assert despues.huecos_pendientes - antes.huecos_pendientes == len(huecos.faltantes)
    cuenta = 0 if estado == NO_CALCULABLE else 1
    assert despues.series_con_recuento - antes.series_con_recuento == cuenta
    if cuenta:
        previas = antes.completitud.de if antes.completitud else 0
        assert despues.completitud.de - previas == huecos.total
    querer = await querer_de_serie(db, serie, politica=WishlistPolicy.MISSING)   # Deseados
    assert querer.numeros == set(huecos.faltantes) and querer.computable is bool(cuenta)


async def test_la_lista_de_otra_serie_o_un_total_a_mano_no_cuentan_en_el_filtro(db):  # noqa: F811
    ajena = await _con_lista(db, 3, [1], {1}, volumen=5)
    a_mano = await _con_lista(db, 3, [1], {1}, locked=["total_issues"])
    otro_candado = await _con_lista(db, 3, [1], {1}, locked=["title"])
    assert await _filtros(db, ajena) == await _filtros(db, a_mano) == {FALTAN}
    assert await _filtros(db, otro_candado) == {COMPLETA}


async def test_el_filtro_cuenta_los_cubiertos_por_un_tomo(db):  # noqa: F811
    serie = await _con_lista(db, 2, None, {1})
    # BL-COMP1: cuenta lo que dice la lista de un tomo disponible de la misma serie.
    tomo, archivo = uuid4(), uuid4()
    db.add(Issue(id=tomo, series_id=serie.id, title="Integral", format=IssueFormat.TRADE_PAPERBACK))
    await db.flush()
    db.add(File(id=archivo, issue_id=tomo, file_path=f"/tmp/{archivo}.cbz", file_name="t.cbz",
                file_format=FileFormat.CBZ, metadata_={"numeros_cubiertos": ["2"]}))
    db.add(Issue(id=uuid4(), series_id=serie.id, issue_number="2",
                 format=IssueFormat.SINGLE_ISSUE, metadata_={"cubierto_por_tomo": str(archivo)}))
    await db.flush()
    assert (await estado_de_coleccion(db, serie)).tipo == COMPLETA
    assert await _filtros(db, serie) == {COMPLETA}


async def test_retira_el_deseado_inventado_y_respeta_el_manual(db):  # noqa: F811
    await aceptar_aviso(db)
    serie = await _con_lista(db, 6, None, {0, 1, 2, 3, 4})
    orquestador = Orchestrator(db)
    await orquestador.sync_policy_items()
    assert await numeros_de_politica(db, serie) == [5, 6]
    await crear_item(db, serie, origen=WishlistOrigin.MANUAL, numero=9)
    serie.metadata_ = {"numeros_fuente": {"volumen": serie.comic_vine_id,
                                          "numeros": [1, 2, 3, 4, 5]}}
    await db.flush()
    await orquestador.sync_policy_items()
    assert await estado_de(db, serie, 6) == WishlistStatus.RETIRADO
    assert await estado_de(db, serie, 5) == WishlistStatus.WANTED
    assert await estado_de(db, serie, 9) == WishlistStatus.WANTED
