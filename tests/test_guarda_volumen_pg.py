# ruff: noqa: E501, F811
"""BL-MATCH1 sobre Postgres real: matcher, importador, registro y edición. Se salta sin `TEST_DATABASE_URL`."""
from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text

from tests.test_importer_recorrido_de_descargas_pg import (  # noqa: F401  (fixtures y ayudas compartidas)
    ent,
    filas,
    un_zip,
    url_bd,
)
from zascarr.models import ComicTradition, File, FileFormat, Issue, IssueFormat, Series
from zascarr.services import importer as mod
from zascarr.services.edicion_manual import guardar_serie
from zascarr.services.importer import Importer, decidir_por_nombre, parsear_nombre
from zascarr.services.library_adopter import AdoptionReport, LibraryAdopter

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [pytest.mark.asyncio, pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")]

MOTIVO = "El archivo dice vol. 2; «{}» es vol. 1. Comprueba la serie antes de organizar."


async def _serie(ent, titulo="Nocturno", *, volumen=1, numeros=("5",)):
    async with ent.banco.fabrica() as s:
        serie = Series(id=uuid4(), title=titulo, volume=volumen, tradition=ComicTradition.AMERICAN)
        s.add(serie)
        await s.flush()
        for n in numeros:
            s.add(Issue(series_id=serie.id, issue_number=n, format=IssueFormat.SINGLE_ISSUE))
        await s.commit()
        return serie.id


async def _decidir(ent, ruta: str):
    from zascarr.core.matcher import SeriesMatcher

    parsed, _ = parsear_nombre(Path(ruta), None)
    async with ent.banco.fabrica() as s:
        return await decidir_por_nombre(
            SeriesMatcher(s), SimpleNamespace(path=Path(ruta), strong_candidate=False, comic_info=None), parsed)


@pytest.mark.parametrize("titulo, volumen", [("Nocturno", 1), ("Nocturno Vol 1", None)])
async def test_c1_c2_con_la_consulta_real(ent, titulo, volumen):
    sid = await _serie(ent, titulo, volumen=volumen)
    r = await _decidir(ent, "/b/Nocturno vol. 2/Nocturno 05.cbz")
    assert r.series_id is None and r.issue_id is None
    assert [c.series_id for c in r.candidates] == [sid]
    assert r.motivo_revision == MOTIVO.format(titulo)


async def test_c9_frena_el_alias_real(ent):
    sid = await _serie(ent, "Nocturno Eterno")
    async with ent.banco.fabrica() as s:
        await s.execute(text("INSERT INTO local_aliases (id, pattern_norm, series_id, estado) VALUES (gen_random_uuid(), 'nocturno', :s, 'activo')"), {"s": sid})
        await s.commit()
    r = await _decidir(ent, "/b/Nocturno vol. 2/Nocturno 05.cbz")
    assert r.series_id is None and r.motivo_revision == MOTIVO.format("Nocturno Eterno")


async def test_c11_y_c13_el_importador_no_crea_el_numero_y_guarda_el_motivo(ent, monkeypatch):
    await _serie(ent, numeros=())
    ajustes = mod.get_settings()
    monkeypatch.setattr(mod, "get_settings", lambda: SimpleNamespace(**vars(ajustes), import_create_missing_issue=True))
    un_zip(ent.descargas / "Nocturno Vol 2 05.cbz")
    async with ent.banco.fabrica() as s:
        await Importer(s).scan_and_import()
        await s.commit()
    [fila] = await filas(ent)
    assert fila.issue_id is None
    assert Path(fila.file_path).parent.name == "_Unsorted"
    assert fila.metadata_["review_motivo"] == MOTIVO.format("Nocturno")
    assert fila.metadata_["review_motivo_guarda"] == MOTIVO.format("Nocturno")
    async with ent.banco.fabrica() as s:
        assert (await s.execute(select(func.count(Issue.id)))).scalar() == 0


async def test_c13_el_registro_guarda_el_motivo_sin_mover(ent):
    await _serie(ent)
    ruta = un_zip(ent.lib / "Nocturno vol. 2" / "Nocturno 05.cbz")
    async with ent.banco.fabrica() as s:
        await LibraryAdopter(s)._adopt_file(ruta, AdoptionReport(started_at=datetime.now(UTC)))
        await s.commit()
    [fila] = await filas(ent)
    assert fila.issue_id is None and fila.file_path == str(ruta) and ruta.exists()
    assert fila.metadata_["review_motivo"] == MOTIVO.format("Nocturno")


async def _guardar(s, sid, volume):
    return await guardar_serie(s, sid, title="Nocturno", start_year="", end_year="", publisher="",
                               description="", total_issues="", volume=volume)


async def test_c16_la_edicion_guarda_vacia_y_valida(ent):
    sid = await _serie(ent, volumen=None)
    async with ent.banco.fabrica() as s:
        r = await _guardar(s, sid, "2")
        await s.commit()
        assert r.ok and r.cambios == {"volume": 2}
    async with ent.banco.fabrica() as s:
        serie = await s.get(Series, sid)
        assert serie.volume == 2 and "volume" in serie.locked_fields
    for malo in ("0", "1000", "dos", "-1"):
        async with ent.banco.fabrica() as s:
            r = await _guardar(s, sid, malo)
            assert r.errores == {"volume": "El volumen es un número entre 1 y 999."}
    async with ent.banco.fabrica() as s:
        assert (await _guardar(s, sid, "")).cambios == {"volume": None}
        await s.commit()
    async with ent.banco.fabrica() as s:
        assert (await s.get(Series, sid)).volume is None


async def test_c17_cambiar_el_volumen_no_toca_vinculos_y_afecta_a_lo_siguiente(ent):
    sid = await _serie(ent, volumen=None)
    async with ent.banco.fabrica() as s:
        iid = (await s.execute(select(Issue.id).where(Issue.series_id == sid))).scalar_one()
        s.add(File(id=uuid4(), file_path="/b/Nocturno vol. 2/Nocturno 05.cbz", file_name="Nocturno 05.cbz",
                   file_format=FileFormat.CBZ, issue_id=iid))
        await s.commit()
    assert (await _decidir(ent, "/b/Nocturno vol. 2/Nocturno 05.cbz")).series_id == sid
    async with ent.banco.fabrica() as s:
        assert (await _guardar(s, sid, "1")).ok
        await s.commit()
    [fila] = await filas(ent)
    assert fila.issue_id == iid
    assert (await _decidir(ent, "/b/Nocturno vol. 2/Nocturno 05.cbz")).series_id is None


# ── R4b: una sinopsis sin tocar no impide guardar (la ficha real tenía 13.083 caracteres) ──

async def _con_sinopsis(ent, sinopsis: str):
    sid = await _serie(ent, volumen=None)
    async with ent.banco.fabrica() as s:
        (await s.get(Series, sid)).description = sinopsis
        await s.commit()
    return sid


async def _editar(ent, sid, *, description: str, volume: str = "4"):
    async with ent.banco.fabrica() as s:
        r = await guardar_serie(s, sid, title="Nocturno", start_year="", end_year="", publisher="",
                                description=description, total_issues="", volume=volume)
        await s.commit()
    async with ent.banco.fabrica() as s:
        return r, await s.get(Series, sid)


async def test_c20_una_sinopsis_larga_sin_tocar_deja_guardar_el_volumen(ent):
    larga = "Texto de la fuente. " * 700
    sid = await _con_sinopsis(ent, larga)
    r, serie = await _editar(ent, sid, description=larga)
    assert r.ok, r.errores
    assert r.cambios == {"volume": 4} and serie.volume == 4
    assert serie.description == larga
    assert serie.locked_fields == ["volume"] and list(serie.metadata_["manual"]) == ["volume"]


@pytest.mark.parametrize("guardada, enviada", [
    ("Primer párrafo.\n\nSegundo.", "Primer párrafo.\r\n\r\nSegundo."),
    ("Primer párrafo.\r\nSegundo.", "Primer párrafo.\r\nSegundo."),
    ("  Con espacios en los extremos.\n", "  Con espacios en los extremos.\r\n"),
    ("Párrafo largo.\n" * 900, "Párrafo largo.\r\n" * 900),
])
async def test_c21_los_saltos_de_linea_y_los_extremos_no_cuentan_como_cambio(ent, guardada, enviada):
    sid = await _con_sinopsis(ent, guardada)
    r, serie = await _editar(ent, sid, description=enviada)
    assert r.ok, r.errores
    assert r.cambios == {"volume": 4}
    assert serie.description == guardada and serie.locked_fields == ["volume"]


async def test_c22_una_sinopsis_cambiada_sigue_con_su_limite(ent):
    larga = "a" * 13_000
    sid = await _con_sinopsis(ent, larga)
    r, serie = await _editar(ent, sid, description="b" * 10_001)
    assert r.errores == {"description": "La sinopsis tiene que tener como mucho 10000 caracteres."}
    assert serie.description == larga and serie.volume is None
    r, serie = await _editar(ent, sid, description="a" * 12_999)
    assert "description" in r.errores
    r, serie = await _editar(ent, sid, description="Resumen corto.")
    assert r.ok and serie.description == "Resumen corto."
    assert set(r.cambios) == {"description", "volume"}
