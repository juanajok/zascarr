"""BL-MATCH1: la guarda de volumen del matcher (`docs/design/especificacion-BL-MATCH1.md`).

Parser y matcher reales; solo se sustituyen las consultas. Los casos contra la base real están en
`test_guarda_volumen_pg.py`.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from zascarr.core.matcher import IssueConArchivos, MatchStatus, SeriesHit, SeriesMatcher
from zascarr.services.importer import decidir_por_nombre
from zascarr.utils.naming import parse_comic_filename


def _serie(titulo="Nocturno", volumen=1, score=1.0) -> SeriesHit:
    return SeriesHit(uuid4(), titulo, None, score, volumen)


def _matcher(*series: SeriesHit, alias: SeriesHit | None = None, con_numero=True):
    m = SeriesMatcher(session=object())
    m.find_alias = AsyncMock(return_value=alias)
    m.find_series = AsyncMock(return_value=list(series))
    issue = IssueConArchivos(uuid4(), "single_issue") if con_numero else None
    m.find_issue_con_archivos = AsyncMock(return_value=(issue, False))
    return m


async def _decidir(matcher, nombre: str, carpeta: str = "Descargas", ci_volumen=None):
    ruta = Path("/biblioteca") / carpeta / nombre
    parsed = parse_comic_filename(nombre, carpeta=carpeta)
    tr = SimpleNamespace(path=ruta, strong_candidate=False, comic_info=None)
    if ci_volumen is not None:
        tr.strong_candidate = True
        tr.comic_info = SimpleNamespace(
            series=parsed.series, number=parsed.issue_number, year=None, volume=ci_volumen)
    return await decidir_por_nombre(matcher, tr, parsed)


def _frenada(r) -> bool:
    return (r.status is MatchStatus.UNSORTED and r.series_id is None and r.issue_id is None
            and any(n.startswith("volumen distinto:") for n in r.notes))


def _enlazada(r, serie: SeriesHit) -> bool:
    return r.status is MatchStatus.DIRECT and r.series_id == serie.series_id


@pytest.mark.asyncio
async def test_c1_carpeta_de_otro_volumen_frena_con_candidatas_y_motivo():
    serie = _serie(volumen=1)
    r = await _decidir(_matcher(serie), "Nocturno 05.cbz", "Nocturno vol. 2")
    assert _frenada(r)
    assert [c.series_id for c in r.candidates] == [serie.series_id]
    assert r.motivo_revision == ("El archivo dice vol. 2; «Nocturno» es vol. 1. "
                                 "Comprueba la serie antes de organizar.")
    assert r.notes == [
        "volumen distinto: el archivo dice vol. 2 y «Nocturno» es vol. 1; no se enlaza"]


@pytest.mark.asyncio
async def test_c2_el_volumen_del_titulo_vale_sin_columna():
    serie = _serie("Nocturno Vol 1", volumen=None)
    assert _frenada(await _decidir(_matcher(serie), "Nocturno 05.cbz", "Nocturno vol. 2"))


@pytest.mark.asyncio
async def test_c3_volumen_del_nombre_distinto_frena_e_igual_enlaza():
    serie = _serie(volumen=1)
    assert _frenada(await _decidir(_matcher(serie), "Nocturno Vol 2 05.cbz"))
    r = await _decidir(_matcher(serie), "Nocturno Vol 1 05.cbz")
    assert _enlazada(r, serie) and r.motivo_revision is None


@pytest.mark.asyncio
async def test_c4_el_nombre_manda_sobre_la_carpeta():
    serie = _serie(volumen=1)
    assert _enlazada(
        await _decidir(_matcher(serie), "Nocturno Vol 1 05.cbz", "Nocturno vol. 2"), serie)


@pytest.mark.asyncio
async def test_c5_un_tomo_que_es_el_numero_no_es_el_volumen():
    serie = _serie(volumen=1)
    assert _enlazada(await _decidir(_matcher(serie), "Nocturno Tomo 2.cbz"), serie)


@pytest.mark.asyncio
async def test_c6_la_carpeta_de_otra_serie_no_frena():
    serie = _serie(volumen=1)
    r = await _decidir(_matcher(serie), "Nocturno 05.cbz", "Otro evento vol. 2")
    assert _enlazada(r, serie)


@pytest.mark.asyncio
@pytest.mark.parametrize("volumen_ficha, carpeta", [(None, "Nocturno vol. 2"), (1, "Nocturno")])
async def test_c7_sin_uno_de_los_dos_datos_no_cambia_nada(volumen_ficha, carpeta):
    serie = _serie(volumen=volumen_ficha)
    r = await _decidir(_matcher(serie), "Nocturno 05.cbz", carpeta)
    assert _enlazada(r, serie) and r.motivo_revision is None


@pytest.mark.asyncio
async def test_c8_la_columna_manda_sobre_el_titulo():
    serie = _serie("Nocturno Vol 1", volumen=2)
    assert _enlazada(
        await _decidir(_matcher(serie), "Nocturno 05.cbz", "Nocturno vol. 2"), serie)


@pytest.mark.asyncio
async def test_c9_frena_un_alias_aprendido():
    serie = _serie(volumen=1)
    m = _matcher(serie, alias=serie)
    assert _frenada(await _decidir(m, "Nocturno 05.cbz", "Nocturno vol. 2"))


@pytest.mark.asyncio
async def test_c9_frena_la_serie_alternativa_exacta():
    larga = _serie("Nocturno - Origen", volumen=1)
    m = _matcher()
    m.find_series = AsyncMock(
        side_effect=lambda titulo, *_: [larga] if "Origen" in titulo else [])
    r = await _decidir(m, "Nocturno - Origen 05.cbz", "Nocturno vol. 2")
    assert _frenada(r)


@pytest.mark.asyncio
async def test_c9_y_c10_frena_tras_desempatar_y_no_pasa_a_otra_candidata():
    con_volumen = _serie(volumen=1)
    sin_volumen = _serie(volumen=None)
    m = _matcher(con_volumen, sin_volumen)
    m.series_con_numero = AsyncMock(return_value={con_volumen.series_id})
    r = await _decidir(m, "Nocturno 05.cbz", "Nocturno vol. 2")
    assert _frenada(r)
    m.find_issue_con_archivos.assert_not_awaited()


@pytest.mark.asyncio
async def test_c11_frena_antes_de_mirar_el_numero():
    m = _matcher(_serie(volumen=1), con_numero=False)
    assert _frenada(await _decidir(m, "Nocturno 05.cbz", "Nocturno vol. 2"))
    m.find_issue_con_archivos.assert_not_awaited()


@pytest.mark.asyncio
async def test_c12_el_volumen_de_comicinfo_no_activa_la_guarda():
    serie = _serie(volumen=1)
    r = await _decidir(_matcher(serie), "Nocturno 05.cbz", "Nocturno", ci_volumen=2)
    assert _enlazada(r, serie)


@pytest.mark.asyncio
@pytest.mark.parametrize("nombre, carpeta", [
    ("Nocturno v2016 05.cbz", "Descargas"),
    ("Nocturno 05.cbz", "Nocturno Vol 2016"),
    ("Nocturno v2016 05.cbz", "Nocturno vol. 3"),  # el nombre ya habló: no se pasa a la carpeta
])
async def test_c18_un_volumen_de_cuatro_cifras_es_un_anio(nombre, carpeta):
    serie = _serie(volumen=2)
    assert _enlazada(await _decidir(_matcher(serie), nombre, carpeta), serie)


@pytest.mark.asyncio
async def test_c19_el_tomo_de_la_carpeta_no_es_el_volumen():
    serie = _serie(volumen=1)
    assert _enlazada(
        await _decidir(_matcher(serie), "Nocturno 05.cbz", "Nocturno Tomo 2"), serie)


def test_c15_vinculos_dudosos_usa_las_funciones_comunes():
    from zascarr.core import volumen
    from zascarr.services import vinculos_dudosos

    assert vinculos_dudosos.habla_de is volumen.habla_de
    assert vinculos_dudosos.base_titulo is volumen.base_titulo


# ── El motivo guardado (§4) ──

def test_c13_el_motivo_no_pisa_el_de_la_persona_y_solo_se_quita_el_propio():
    from zascarr.services.importer import anotar_motivo_de_guarda

    nuevo = anotar_motivo_de_guarda({}, "dice vol. 2")
    assert nuevo == {"review_motivo": "dice vol. 2", "review_motivo_guarda": "dice vol. 2"}
    assert anotar_motivo_de_guarda(nuevo, None) == {}
    assert anotar_motivo_de_guarda(nuevo, "dice vol. 3")["review_motivo"] == "dice vol. 3"
    de_persona = {"review_motivo": "colisión de edición"}
    assert anotar_motivo_de_guarda(de_persona, "dice vol. 2") == de_persona
    assert anotar_motivo_de_guarda(de_persona, None) == de_persona
    pisado = {"review_motivo": "colisión de edición", "review_motivo_guarda": "dice vol. 2"}
    assert anotar_motivo_de_guarda(pisado, None) == de_persona


def test_c14_la_asignacion_a_mano_no_pasa_por_el_matcher():
    raiz = Path(__file__).resolve().parents[1] / "src/zascarr/services"
    for modulo in ("asignacion.py", "vinculacion.py", "vinculacion_previa.py"):
        assert "SeriesMatcher(" not in (raiz / modulo).read_text(encoding="utf-8")


# ── El campo «Volumen» en la API (R4) ──

def test_c16_la_api_valida_el_volumen():
    from pydantic import ValidationError

    from zascarr.api.series import SeriesUpdate

    assert SeriesUpdate(volume=999).volume == 999
    assert SeriesUpdate(volume=None).model_dump(exclude_unset=True) == {"volume": None}
    for malo in (0, 1000):
        with pytest.raises(ValidationError):
            SeriesUpdate(volume=malo)


def test_c17_el_volumen_no_es_identidad_de_la_serie():
    from zascarr.services.edicion_serie import CAMPOS_DE_IDENTIDAD

    assert "volume" not in CAMPOS_DE_IDENTIDAD
