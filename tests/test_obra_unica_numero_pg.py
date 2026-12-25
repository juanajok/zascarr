# ruff: noqa: E501
"""BL-ASIG1 §1 y §2: organizar en un tomo único no pierde el número (Postgres y ficheros reales).

Contrato: `docs/design/especificacion-BL-ASIG1.md`. El defecto: el número elegido se cambiaba por NULL al crear la
publicación, `_bd_apunta_al_destino` no volvía a cuadrar nunca y la operación quedaba abierta con el archivo repetido.
"""
from __future__ import annotations

import os

import httpx
import pytest
from sqlalchemy import select, text

from tests._pg import bd_efimera_sync, migrar_a_head
from tests._raices_pg import allowlist
from tests.test_asignacion_servicio_pg import Mundo
from zascarr.database import get_db
from zascarr.main import app
from zascarr.models import Issue, IssueFormat, Series, SeriesKind
from zascarr.services.asignacion import previsualizar_asignacion
from zascarr.services.review import ReviewService
from zascarr.web import pendientes

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")
HTMX = {"HX-Request": "true"}


@pytest.fixture(scope="module")
def url_bd():
    with bd_efimera_sync(URL) as url:
        migrar_a_head(url)
        yield url


@pytest.fixture
async def mundo(url_bd, tmp_path, monkeypatch):
    m = await Mundo(url_bd, tmp_path).sembrar()
    allowlist(monkeypatch, m.lib)
    await _tipo(m, "one_shot")
    yield m
    await m.cerrar()


@pytest.fixture
def cliente(mundo, monkeypatch):
    monkeypatch.setattr(pendientes, "servicio_por_defecto", mundo.servicio)

    async def _get_db():
        async with mundo.fabrica() as s:
            yield s
    app.dependency_overrides[get_db] = _get_db
    yield httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost",
                            headers={"Origin": "http://localhost"})
    app.dependency_overrides.pop(get_db, None)


async def _tipo(mundo, kind: str) -> None:
    async with mundo.fabrica() as s:
        await s.execute(text("UPDATE series SET kind = CAST(:k AS series_kind) WHERE id = :s"),
                        {"k": kind, "s": mundo.serie_id})
        await s.commit()


async def _serie(mundo) -> Series:
    async with mundo.fabrica() as s:
        return await s.get(Series, mundo.serie_id)


async def _numeros(mundo) -> list[tuple[str | None, IssueFormat]]:
    async with mundo.fabrica() as s:
        filas = (await s.execute(select(Issue.issue_number, Issue.format).where(
            Issue.series_id == mundo.serie_id).order_by(Issue.created_at))).all()
    return [(n, f) for n, f in filas]


async def test_numero_nuevo_en_tomo_unico_sin_confirmar_no_toca_nada(mundo):
    r = await mundo.servicio().asignar(mundo.file_id, mundo.serie_id, "672")
    e = await mundo.estado()
    assert r.estado == "obra_unica"
    assert e.ops == [] and e.issues == 0 and e.issue_id is None
    assert e.origen_existe and e.destinos == [] and e.partes == []
    assert (await _serie(mundo)).kind == SeriesKind.ONE_SHOT


async def test_confirmado_guarda_el_numero_pasa_a_serie_normal_y_cierra_la_operacion(mundo):
    r = await mundo.servicio().asignar(mundo.file_id, mundo.serie_id, "672", serie_normal=True)
    e = await mundo.estado()
    assert r.estado == "asignado", r.motivo
    assert await _numeros(mundo) == [("672", IssueFormat.SINGLE_ISSUE)]
    assert e.ops == ["limpiada"] and not e.origen_existe and len(e.destinos) == 1
    serie = await _serie(mundo)
    assert serie.kind == SeriesKind.REGULAR and serie.follow_new_issues is False


async def test_si_la_operacion_no_se_crea_la_serie_sigue_siendo_tomo_unico(mundo):
    mundo.origen.unlink()                            # `_preparar` se detiene: no hay nada que copiar
    r = await mundo.servicio().asignar(mundo.file_id, mundo.serie_id, "672", serie_normal=True)
    assert r.estado == "error"
    assert (await mundo.estado()).ops == []
    assert (await _serie(mundo)).kind == SeriesKind.ONE_SHOT


async def test_confirmar_en_una_serie_normal_no_cambia_nada_mas(mundo):
    await _tipo(mundo, "annual")
    r = await mundo.servicio().asignar(mundo.file_id, mundo.serie_id, "1", serie_normal=True)
    assert r.estado == "asignado"
    assert (await _serie(mundo)).kind == SeriesKind.ANNUAL


async def test_segunda_copia_de_un_numero_que_ya_existe_no_pide_nada(mundo):
    async with mundo.fabrica() as s:
        s.add(Issue(series_id=mundo.serie_id, issue_number="1", format=IssueFormat.SINGLE_ISSUE))
        await s.commit()
    r = await mundo.servicio().asignar(mundo.file_id, mundo.serie_id, "1")
    assert r.estado == "asignado", r.motivo
    assert len(await _numeros(mundo)) == 1
    assert (await _serie(mundo)).kind == SeriesKind.ONE_SHOT


async def test_el_numero_creado_es_siempre_el_de_la_operacion_aunque_la_serie_sea_tomo_unico(mundo):
    """Una operación que quedó `preparada` antes de actualizar: se termina con SU número y se cierra."""
    await _tipo(mundo, "regular")
    p = mundo.subproceso("tras_preparar")
    assert p.returncode == 137, p.stderr[-600:]
    await _tipo(mundo, "one_shot")
    r = (await mundo.servicio().reconciliar())[0]
    e = await mundo.estado()
    assert r.estado == "asignado", r.motivo
    assert await _numeros(mundo) == [("12", IssueFormat.SINGLE_ISSUE)]
    assert e.ops == ["limpiada"] and not e.origen_existe


async def test_el_camino_heredado_no_descarta_el_numero(mundo):
    async with mundo.fabrica() as s:
        with pytest.raises(ValueError, match="tomo único"):
            await ReviewService(s).assign_to_series(mundo.file_id, mundo.serie_id, "672")
        await s.rollback()
    assert mundo.origen.exists() and await _numeros(mundo) == []


async def test_la_previa_avisa_de_que_pasara_a_serie_normal(mundo, cliente):
    async with mundo.fabrica() as s:
        previa = await previsualizar_asignacion(s, mundo.lib, mundo.file_id, mundo.serie_id, "672")
    assert previa.estado == "ok" and previa.tomo_unico is True
    async with cliente as c:
        r = await c.get(f"/ui/pendientes/{mundo.file_id}/asignar/previa",
                        params={"series_id": str(mundo.serie_id), "issue_number": "672"})
    assert "«Saga del Faro» está marcada como tomo único" in r.text
    assert "Un tomo único no lleva números. Si organizas aquí el nº 672, pasará a ser una serie normal." in r.text
    assert "Lo que ya tiene no cambia." in r.text
    assert "Pasar a serie normal y organizar" in r.text and "Confirmar y organizar" not in r.text
    assert 'name="serie_normal" value="true"' in r.text
    assert (await mundo.estado()).ops == [] and (await _serie(mundo)).kind == SeriesKind.ONE_SHOT


async def test_la_ruta_sin_confirmar_da_409_y_con_la_confirmacion_organiza(mundo, cliente):
    datos = {"series_id": str(mundo.serie_id), "issue_number": "672"}
    url = f"/ui/pendientes/{mundo.file_id}/asignar"
    async with cliente as c:
        r1 = await c.post(url, data=datos, headers=HTMX)
        antes = await mundo.estado()
        r2 = await c.post(url, data={**datos, "serie_normal": "true"}, headers=HTMX)
    assert r1.status_code == 409 and antes.ops == [] and antes.origen_existe
    assert r2.status_code == 200 and "Organizado." in r2.text
    assert await _numeros(mundo) == [("672", IssueFormat.SINGLE_ISSUE)]
