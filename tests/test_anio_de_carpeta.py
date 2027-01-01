"""BL-MATCH3: una serie no puede haber publicado un número antes de empezar.

Contrato: `docs/design/especificacion-BL-MATCH3.md`. Parser y matcher reales; solo se sustituyen las
consultas. Los casos contra la base real están en `test_anio_de_carpeta_pg.py`. Nombres inventados.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from zascarr.core.anio_de_carpeta import anio_de_carpeta
from zascarr.core.identificacion_sombra import CAUSA_DE_NOTA
from zascarr.core.interpretaciones import (
    _NOTAS,
    MotivoAbstencion,
    motivo_de_abstencion,
    nota_conocida,
)
from zascarr.core.matcher import (
    IssueConArchivos,
    MatchResult,
    MatchStatus,
    SeriesHit,
    SeriesMatcher,
)
from zascarr.services.importer import decidir_por_nombre
from zascarr.utils.naming import parse_comic_filename

MOTIVO = ("La carpeta dice 1998 y «Zorvak Vol. 2» empieza en 2011. Puede ser otra edición: "
          "comprueba la serie antes de organizar.")


def _serie(titulo="Zorvak Vol. 2", anio: int | None = 2011, score=1.0) -> SeriesHit:
    return SeriesHit(uuid4(), titulo, anio, score, None)


async def _decidir(nombre: str, carpeta: str, *series: SeriesHit, alias: SeriesHit | None = None,
                   ci_anio: int | None = None):
    m = SeriesMatcher(session=object())
    m.find_alias = AsyncMock(return_value=alias)
    m.find_series = AsyncMock(return_value=list(series))
    m.find_issue_con_archivos = AsyncMock(
        return_value=(IssueConArchivos(uuid4(), "single_issue"), False))
    m.series_con_numero = AsyncMock(return_value=set())
    ruta = Path("/biblioteca") / carpeta / nombre
    ci = SimpleNamespace(series=None, number=None, year=ci_anio, volume=None) if ci_anio else None
    tr = SimpleNamespace(path=ruta, strong_candidate=False, comic_info=ci)
    return await decidir_por_nombre(m, tr, parse_comic_filename(nombre))


def _frenada(r) -> bool:
    return (r.status is MatchStatus.UNSORTED and r.series_id is None and r.issue_id is None
            and r.anio_incompatible and r.notes[0].startswith("año incompatible:"))


def _aceptada(r, serie: SeriesHit) -> bool:
    return r.series_id == serie.series_id and not r.anio_incompatible and r.motivo_revision is None


@pytest.mark.asyncio
@pytest.mark.parametrize(("carpeta", "comienzo", "frena"), [
    ("1998", 2011, True), ("2010", 2011, False), ("2011", 2011, False), ("2020", 2011, False),
    ("1998", None, False),
])
async def test_tabla_asimetrica_del_anio(carpeta, comienzo, frena):  # P1
    serie = _serie(anio=comienzo)
    r = await _decidir("01 - Zorvak #701.cbz", f"Saga/{carpeta}", serie)
    assert _frenada(r) if frena else _aceptada(r, serie)


@pytest.mark.parametrize(("nombre", "anio"), [
    ("1998", 1998), (" 1998 ", 1998), ("1987-1990", 1990), ("1987-90", 1990), ("1999 - 02", 2002),
    ("Zorvak 1998", None), ("Año 1998", None), ("(1998)", None), ("1998 (CRG)", None),
    ("1850", None), ("2100", None), ("19980", None), ("1990-1987", None), ("", None),
])
def test_carpeta_de_anio_exacta_e_intervalo(nombre, anio):  # P2
    assert anio_de_carpeta(nombre) == anio


@pytest.mark.asyncio
async def test_carpeta_superior_de_anio_no_cuenta():  # P3
    serie = _serie()
    assert _aceptada(await _decidir("Zorvak #701.cbz", "Saga/1998/Zorvak", serie), serie)


@pytest.mark.asyncio
@pytest.mark.parametrize("carpeta", ["Zorvak (1998)", "Mirlena (1998)", "Zorvak 1998"])
async def test_anio_entre_parentesis_no_descarta(carpeta):  # P4
    serie = _serie()
    assert _aceptada(await _decidir("Zorvak #701.cbz", carpeta, serie), serie)


@pytest.mark.asyncio
@pytest.mark.parametrize("score", [1.0, 0.8])
async def test_incompatible_va_a_por_revisar_con_motivo_y_candidata(score):  # P5
    serie = _serie(score=score)
    r = await _decidir("01 - Zorvak #701.cbz", "Saga/1998", serie)
    assert _frenada(r) and [c.series_id for c in r.candidates] == [serie.series_id]
    assert r.motivo_revision == MOTIVO
    assert r.notes == [
        "año incompatible: la carpeta dice 1998 y «Zorvak Vol. 2» empieza en 2011; no se enlaza"]


@pytest.mark.asyncio
async def test_no_elige_la_otra_edicion_aunque_sea_la_unica_compatible():  # P6
    antigua, nueva = _serie("Zorvak Vol. 1", 1938), _serie()
    r = await _decidir("01 - Zorvak #701.cbz", "Saga/1998", antigua, nueva)
    assert r.status is MatchStatus.UNSORTED and r.series_id is None
    assert {c.series_id for c in r.candidates} == {antigua.series_id, nueva.series_id}
    # Con la nueva por delante en parecido, tampoco se pasa a la antigua.
    r = await _decidir("01 - Zorvak #701.cbz", "Saga/1998", nueva, _serie("Zorvako", 1938, 0.7))
    assert _frenada(r)


@pytest.mark.asyncio
async def test_nombre_aprendido_tambien_se_frena():  # P7
    assert _frenada(await _decidir("Zorvak #701.cbz", "Saga/1998", alias=_serie()))


@pytest.mark.asyncio
@pytest.mark.parametrize(("nombre", "titulo"), [
    ("Zorvak - Integral 1.cbz", "Zorvak Integral"),
    ("Zorvak 01.cbz", "Zorvak Integral"),                   # solo lo dice la serie
    ("Zorvak Omnibus 1.cbz", "Zorvak"),
])
async def test_recopilatorio_en_carpeta_de_anio_antiguo_no_se_descarta(nombre, titulo):  # P8
    """1987/ puede guardar una recopilación de 2020 con historias de 1987."""
    r = await _decidir(nombre, "Saga/1987", _serie(titulo, 2020))
    assert not r.anio_incompatible


@pytest.mark.asyncio
@pytest.mark.parametrize("nombre", [
    "Zorvak #1 [Facsímil].cbz", "Zorvak #1 Facsimil.cbz", "Zorvak #1 (Reedición).cbz",
    "Zorvak #1 (Remasterizado).cbz", "Zorvak #1 (2011).cbz", "Biblioteca Zorvak #1.cbz",
])
async def test_facsimil_reedicion_y_anio_propio_no_se_descartan(nombre):  # P9
    r = await _decidir(nombre, "Saga/1987", _serie())
    assert not r.anio_incompatible


@pytest.mark.asyncio
async def test_el_anio_de_comicinfo_manda_sobre_la_carpeta():  # P9
    serie = _serie()
    assert _aceptada(await _decidir("Zorvak #1.cbz", "Saga/1987", serie, ci_anio=2011), serie)


@pytest.mark.asyncio
async def test_nota_nueva_reconocida_como_contradiccion():  # P19
    r = await _decidir("Zorvak #701.cbz", "Saga/1998", _serie())
    assert nota_conocida(r.notes[0])
    solo_nota = MatchResult(MatchStatus.UNSORTED, notes=r.notes)
    assert motivo_de_abstencion(solo_nota) is MotivoAbstencion.CONTRADICCION
    assert {p.pattern for p, _m in _NOTAS} == set(CAUSA_DE_NOTA)
