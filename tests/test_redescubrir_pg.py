# ruff: noqa: F401, F811
"""BL-BIB7: qué propone «Redescubre tu estantería» y por qué, sobre PostgreSQL real."""
from __future__ import annotations

import os
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest

from tests.test_asociar_fuente_b_pg import url_bd
from tests.test_vinculacion_previa_pg import cliente, entorno
from zascarr.models import (
    File,
    FileFormat,
    Issue,
    ReadingProgress,
    ReadingStatus,
    Series,
    SeriesKind,
)
from zascarr.services import actividad

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL")

AHORA = datetime(2026, 12, 24, 12, tzinfo=UTC)
HOY = date(2026, 12, 24)


async def _serie(s, titulo, numeros=("1",), *, leido_hace=None, formato=FileFormat.CBZ,
                 falta_archivo=False, **campos):
    """Serie con un archivo por número; `leido_hace` marca leído el primero hace esos días."""
    sid = uuid4()
    s.add(Series(id=sid, title=titulo, **campos))
    await s.flush()
    for i, numero in enumerate(numeros):
        iid = uuid4()
        s.add(Issue(id=iid, series_id=sid, issue_number=numero, sort_order=float(i)))
        await s.flush()
        s.add(File(id=uuid4(), issue_id=iid, file_path=f"/tmp/{uuid4()}.x", file_name="x",
                   file_format=formato, metadata_={}, is_missing=falta_archivo))
        if leido_hace is not None and i == 0:
            s.add(ReadingProgress(issue_id=iid, status=ReadingStatus.COMPLETED,
                                  last_read_at=AHORA - timedelta(days=leido_hace)))
    await s.flush()


async def _propuestas(entorno, **kw):
    async with entorno.banco.fabrica() as s:
        r = await actividad.redescubre(s, dia=kw.pop("dia", HOY), ahora=AHORA, **kw)
    return r


async def _seis_recientes(s):
    """Ocupan «Continuar leyendo», para que lo antiguo quede fuera de él."""
    for n in range(6):
        await _serie(s, f"Reciente {n}", ("1", "2"), leido_hace=1)


@pytest.mark.asyncio
async def test_cada_grupo_con_su_motivo(entorno):
    async with entorno.banco.fabrica() as s:
        await _seis_recientes(s)
        await _serie(s, "Olvidada", ("1", "2"), leido_hace=35)
        await _serie(s, "Suelta", (None,))
        await _serie(s, "Entera", ("001", "2", "3"))
        await _serie(s, "Querida", ("1",), favorite=True)
        await s.commit()
    r = await _propuestas(entorno)
    assert {x.series_title: x.motivo for x in r.lista} == {
        "Olvidada": "La dejaste hace 5 semanas",
        "Suelta": "Un solo tebeo",
        "Entera": "Sin empezar · 3 números",
        "Querida": "Favorita · Un solo tebeo",
    }


@pytest.mark.asyncio
async def test_lo_que_no_se_propone(entorno):
    async with entorno.banco.fabrica() as s:
        await _seis_recientes(s)
        await _serie(s, "Leída hace poco", ("1", "2"), leido_hace=29)
        await _serie(s, "Terminada", ("1",), leido_hace=90)
        await _serie(s, "Anual", ("1",), kind=SeriesKind.ANNUAL)
        await _serie(s, "Sin principio", ("7", "8"))
        await _serie(s, "Tomo suelto sin principio", ("3",))
        await _serie(s, "Especial de una serie a medias", (None, "7"))
        await _serie(s, "Ausente", ("1",), falta_archivo=True)
        await _serie(s, "En PDF", ("1",), formato=FileFormat.PDF)
        await s.commit()
    r = await _propuestas(entorno)
    assert (r.lista, r.total) == ([], 0)


@pytest.mark.asyncio
async def test_lo_que_ya_esta_en_continuar_leyendo_no_se_repite(entorno):
    async with entorno.banco.fabrica() as s:
        await _serie(s, "La única empezada", ("1", "2"), leido_hace=90)
        await s.commit()
    assert (await _propuestas(entorno)).lista == []


@pytest.mark.asyncio
async def test_casi_completa_no_es_un_motivo_para_leer(entorno):
    async with entorno.banco.fabrica() as s:
        await _serie(s, "Casi", ("1", "2"), total_issues=3)
        await s.commit()
    assert [x.motivo for x in (await _propuestas(entorno)).lista] == ["Sin empezar · 2 números"]


@pytest.mark.asyncio
async def test_cambia_cada_dia_y_no_al_recargar(entorno):
    async with entorno.banco.fabrica() as s:
        for n in range(20):
            await _serie(s, f"Serie {n:02}", ("1", "2"))
        await s.commit()
    dias = [[x.series_id for x in (await _propuestas(entorno, dia=HOY + timedelta(d))).lista]
            for d in (0, 0, 1, 2)]
    assert dias[0] == dias[1]
    assert dias[0] != dias[2] != dias[3]


@pytest.mark.asyncio
async def test_cambiar_sugerencias_da_la_vuelta(entorno):
    async with entorno.banco.fabrica() as s:
        for n in range(6):
            await _serie(s, f"Serie {n}", ("1", "2"))
        await s.commit()
    vistas = []
    for offset in (0, 4, 8):
        r = await _propuestas(entorno, offset=offset)
        assert len(r.lista) == 4 and r.total == 6
        vistas += [x.series_id for x in r.lista]
    assert len(set(vistas[:6])) == 6      # antes de repetir, han salido todas
    assert vistas[6:] == vistas[:6]


@pytest.mark.asyncio
async def test_boton_solo_si_hay_mas(entorno):
    async with entorno.banco.fabrica() as s:
        for n in range(4):
            await _serie(s, f"Serie {n}")
        await s.commit()
    async with cliente() as c:
        cuatro = (await c.get("/ui/biblioteca?modo=escaparate")).text
    async with entorno.banco.fabrica() as s:
        await _serie(s, "Quinta")
        await s.commit()
    async with cliente() as c:
        cinco = (await c.get("/ui/biblioteca?modo=escaparate")).text
    assert "Cambian cada día, según lo que has leído en ZascArr." in cuatro
    assert "Un solo tebeo" in cuatro and "Cambiar sugerencias" not in cuatro
    assert "Cambiar sugerencias" in cinco


def test_reparto_y_relleno():
    """Cuatro por página: 1 por retomar, 1 suelto y 2 desde el principio; lo agotado se rellena."""
    def grupo(letra, n):
        return [actividad.Sugerencia(f"{letra}{i}", letra, "") for i in range(n)]

    def letras(a, b, c):
        return "".join(x.series_title for x in actividad.repartir(
            grupo("a", a), grupo("b", b), grupo("c", c), HOY))

    assert letras(2, 2, 4) == "abccabcc"
    assert letras(0, 1, 5) == "bccccc"
    assert letras(1, 6, 0) == "abbbbbb"
    assert letras(0, 0, 0) == ""
