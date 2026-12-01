# ruff: noqa: E501, F811
"""BL-SINOP1 sobre Postgres real: alta, edición a mano y limpieza de lo guardado. Se salta sin `TEST_DATABASE_URL`."""
from __future__ import annotations

import json
import os
from uuid import uuid4

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests._pg import bd_efimera_sync, migrar_a_head, url_asyncpg
from tests.test_alta_serie_pg import (  # noqa: F401  (fixtures y ayudas compartidas)
    desde_fuente,
    entorno,
    previsualizar_y_confirmar,
    serie_en_bd,
)
from zascarr.cli import limpiar_sinopsis as cli
from zascarr.models import Issue, MetadataSource, Series
from zascarr.services.edicion_manual import guardar_serie

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [pytest.mark.asyncio, pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")]

HTML = "<p>Hola &amp; adiós</p>"
LIMPIO = "Hola & adiós"
HTML_NUMERO = "<p>Del número</p>"


@pytest.fixture(scope="module")
def url_bd():
    with bd_efimera_sync(URL) as url:
        migrar_a_head(url)
        yield url


@pytest.fixture
async def fabrica(url_bd):
    engine = create_async_engine(url_asyncpg(url_bd), poolclass=NullPool)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


@pytest.fixture
async def ids(fabrica):
    datos = {
        "html": (HTML, {"otra": "clave"}, "comic_vine", []),
        "html2": ("<p>Segunda &amp; más</p>", {}, None, []),
        "original": ("<p>Otra</p>", {"sinopsis_original": "<p>Antes</p>"}, None, []),
        "bloqueada": ("<p>Bloqueada</p>", {}, "comic_vine", ["description"]),
        "fuente_manual": ("<p>Fuente manual</p>", {}, MetadataSource.MANUAL.value, []),
        "marca_manual": ("<p>Marcada</p>", {"manual": {"description": {"fecha": "2026-01-01"}}}, "comic_vine", []),
        "limpia": ("Uno.\n\nDos <3", {}, "comic_vine", []),
    }
    async with fabrica() as s:
        await s.execute(text("TRUNCATE issues, series RESTART IDENTITY CASCADE"))
        ids = {}
        for clave, (sinopsis, meta, fuente, locks) in datos.items():
            serie = Series(id=uuid4(), title=f"Serie {clave}", description=sinopsis, metadata_=meta,
                           metadata_source=fuente, locked_fields=locks, volume=3)
            s.add(serie)
            ids[clave] = serie.id
        await s.flush()
        s.add(Issue(id=uuid4(), series_id=ids["limpia"], issue_number="1", synopsis=HTML_NUMERO))
        await s.commit()
        return ids


async def _leer(fabrica, serie_id) -> Series:
    async with fabrica() as s:
        return (await s.execute(select(Series).where(Series.id == serie_id))).scalar_one()


async def _todas(fabrica, ids):
    filas = {c: await _leer(fabrica, i) for c, i in ids.items()}
    return {c: (f.description, f.metadata_, f.locked_fields, f.metadata_source, f.volume) for c, f in filas.items()}


def _servicio(sesion):
    from zascarr.services.limpiar_sinopsis import LimpiadorSinopsisSeries

    return LimpiadorSinopsisSeries(sesion)


async def _aplicar(fabrica, limite=100):
    async with fabrica() as s:
        r = await _servicio(s).aplicar(limite=limite)
        await s.commit()
        return r


async def _comando(fabrica, monkeypatch, *argv):
    monkeypatch.setattr(cli, "async_session_factory", fabrica)
    res, codigo = await cli._ejecutar(cli._parser().parse_args(list(argv)))
    assert codigo == 0
    return res


# ── Alta y edición a mano ──────────────────────────────────────────────────────


async def test_alta_con_permiso_antiguo_guarda_texto(entorno):
    r = await previsualizar_y_confirmar(desde_fuente(descripcion=HTML))
    assert r.status_code == 200, r.text
    [serie] = await serie_en_bd(entorno.banco)
    assert serie.description == LIMPIO


async def test_edicion_manual_no_limpia(fabrica, ids):
    escrito = "<p>Lo pego <b>yo</b></p>"
    async with fabrica() as s:
        r = await guardar_serie(s, ids["limpia"], title="Serie limpia", start_year="", end_year="", publisher="",
                                description=escrito, total_issues="", volume="3")
        await s.commit()
    assert r.ok, r.errores
    assert (await _leer(fabrica, ids["limpia"])).description == escrito


# ── Limpieza de lo guardado ────────────────────────────────────────────────────


async def test_series_vista_previa_no_escribe(fabrica, ids, monkeypatch):
    antes = await _todas(fabrica, ids)
    res = await _comando(fabrica, monkeypatch, "--series")
    assert (res["modo"], res["pendientes"], res["protegidas"], res["manuales"]) == ("vista_previa", 3, 1, 2)
    assert {m["series_id"] for m in res["muestra"]} == {str(ids[c]) for c in ("html", "html2", "original")}
    texto = cli._texto(res)
    assert "Sinopsis de series con HTML pendientes: 3. Protegidas: 1; manuales: 2." in texto
    json.dumps(res)
    assert await _todas(fabrica, ids) == antes


async def test_series_aplicar_guarda_original(fabrica, ids, monkeypatch):
    res = await _comando(fabrica, monkeypatch, "--series", "--apply")
    assert (res["pendientes_antes"], res["limpiadas"], res["pendientes_despues"]) == (3, 3, 0)
    serie = await _leer(fabrica, ids["html"])
    assert serie.description == LIMPIO
    assert serie.metadata_ == {"otra": "clave", "sinopsis_original": HTML}
    assert (serie.volume, serie.locked_fields, serie.metadata_source) == (3, [], "comic_vine")


async def test_series_respeta_protegidas_y_manuales(fabrica, ids):
    antes = await _todas(fabrica, ids)
    await _aplicar(fabrica)
    despues = await _todas(fabrica, ids)
    for clave in ("bloqueada", "fuente_manual", "marca_manual", "limpia"):
        assert despues[clave] == antes[clave], clave


async def test_series_es_idempotente(fabrica, ids):
    await _aplicar(fabrica)
    tras_la_primera = await _todas(fabrica, ids)
    segunda = await _aplicar(fabrica)
    assert (segunda.pendientes_antes, segunda.limpiadas) == (0, 0)
    assert await _todas(fabrica, ids) == tras_la_primera
    assert tras_la_primera["original"][1]["sinopsis_original"] == "<p>Antes</p>"


@pytest.mark.parametrize("cambio", [
    {"description": "Otra cosa"},
    {"locked_fields": ["description"]},
    {"metadata_source": MetadataSource.MANUAL.value},
    {"metadata_": {"manual": {"description": {"fecha": "2026-01-01"}}}},
])
async def test_series_no_pisa_cambio_concurrente(fabrica, ids, cambio):
    async with fabrica() as s:
        original = s.execute

        async def intercalar(sentencia, *a, **kw):
            resultado = await original(sentencia, *a, **kw)
            if getattr(sentencia, "is_select", False) and "random()" in str(sentencia):
                async with fabrica() as otra:
                    await otra.execute(update(Series).where(Series.id == ids["html"]).values(**cambio))
                    await otra.commit()
            return resultado

        s.execute = intercalar
        r = await _servicio(s).aplicar(limite=100)
        await s.commit()
    assert (r.limpiadas, r.cambiadas) == (2, 1)
    serie = await _leer(fabrica, ids["html"])
    assert serie.description == cambio.get("description", HTML)
    assert "sinopsis_original" not in (serie.metadata_ or {})


async def test_series_respeta_limite(fabrica, ids):
    r = await _aplicar(fabrica, limite=2)
    assert (r.limpiadas, r.pendientes_despues) == (2, 1)


async def test_sin_series_solo_numeros(fabrica, ids, monkeypatch):
    antes = await _todas(fabrica, ids)
    res = await _comando(fabrica, monkeypatch, "--apply")
    assert res["limpiadas"] == 1
    assert await _todas(fabrica, ids) == antes
    async with fabrica() as s:
        assert (await s.execute(select(Issue.synopsis))).scalar_one() == "Del número"
