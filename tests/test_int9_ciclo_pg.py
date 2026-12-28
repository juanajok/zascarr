# ruff: noqa: E501
"""BL-INT9 E4: del deseo al cierre, y qué queda si algo falla. Buscador y clientes simulados.

Especificación: `docs/design/especificacion-BL-INT9.md` §5 y §7."""
from __future__ import annotations

import os
from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import select, text

from tests._int9_pg import Taller, cbz
from tests.test_b23_flujo_pg import entorno, url_bd  # noqa: F401  (fixtures compartidas)
from zascarr.models import File, LegalAcknowledgment, Series, Wishlist, WishlistPolicy
from zascarr.services import importer as mod
from zascarr.services import orchestrator as orch_mod
from zascarr.services.importer import Importer
from zascarr.services.legal import current_legal_version
from zascarr.services.library_adopter import LibraryAdopter
from zascarr.services.orchestrator import Orchestrator
from zascarr.services.prowlarr import SearchResult

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [pytest.mark.asyncio,
              pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")]


@pytest.fixture
def t(entorno) -> Taller:  # noqa: F811
    return Taller(entorno)


class Buscador:
    """El ciclo de búsqueda con Prowlarr y Transmission simulados."""

    def __init__(self, t: Taller, monkeypatch):
        self.t, self.enviadas = t, []
        for campo, valor in {
            "prowlarr_enabled": True, "prowlarr_url": "http://prowlarr.test",
            "prowlarr_api_key": "clave", "prowlarr_indexer_ids": "", "transmission_enabled": True,
            "amule_enabled": False, "politica_busquedas_por_hora": 5,
            "orchestrator_politica_lote": 5, "orchestrator_retry_cooldown_hours": 0,
        }.items():
            setattr(t.ajustes, campo, valor)
        monkeypatch.setattr(orch_mod, "get_settings", lambda: t.ajustes)

    async def ciclo(self) -> int:
        async def enviar(url, *_a, **_k):
            self.enviadas.append(url)
            return {"hashString": uuid4().hex}

        async with self.t.fabrica() as s:
            o = Orchestrator(s)
            o._prowlarr, o._transmission = AsyncMock(), AsyncMock()
            o._prowlarr.search.return_value = [SearchResult(
                "Zorvak 011 (2012) (Digital).cbz", "prueba", "magnet:?xt=urn:btih:" + "a" * 40,
                1024, 10, "comics")]
            o._transmission.add_torrent.side_effect = enviar
            await o.sync_policy_items()
            await s.commit()
            enviados = await o.process_wishlist()
            await s.commit()
            await o.check_completions()
            await s.commit()
            return enviados


@pytest.mark.parametrize("origen", ["manual", "politica"])
async def test_del_deseo_al_cierre_sin_repetir_la_descarga(t, monkeypatch, origen):
    sid = await t.serie(lista=list(range(1, 12)), con_archivo=True)
    async with t.fabrica() as s:
        s.add(LegalAcknowledgment(accepted_at=datetime.now(UTC), legal_version=current_legal_version()))
        if origen == "manual":
            s.add(Wishlist(series_id=sid, numero=11))
        else:
            serie = await s.get(Series, sid)
            serie.wishlist_policy, serie.metadata_source = WishlistPolicy.MISSING, "comic_vine"
            serie.total_issues = 11
        await s.commit()
    buscador = Buscador(t, monkeypatch)

    assert await buscador.ciclo() == 1
    async with t.fabrica() as s:
        w = (await s.execute(select(Wishlist))).scalar_one()
    assert (w.numero, w.status.value, w.download_backend) == (11, "downloading", "transmission")

    cbz(t.transmission / "Zorvak 011 (2012) (Digital).cbz")
    await t.ciclo()
    await t.ha_entrado(sid, w.id)

    assert await buscador.ciclo() == 0
    assert len(buscador.enviadas) == 1
    assert await t.estado_de(w.id) == "imported"


async def test_fallo_al_mover(t, monkeypatch):
    sid = await t.serie()
    wid = await t.deseo(sid)
    origen = cbz(t.transmission / "Zorvak #11.cbz")
    with monkeypatch.context() as m:
        async def rompe(*_a, **_k):
            raise OSError("fallo inventado")

        m.setattr(mod, "safe_move_en_raiz_async", rompe)
        async with t.fabrica() as s:
            informe = await Importer(s).scan_and_import()
            await s.commit()
    assert len(informe.errors) == 1
    assert origen.exists() and await t.archivos() == [] and await t.numeros(sid) == []
    assert await t.estado_de(wid) == "downloading"

    await t.ciclo()                                             # se recupera solo
    await t.ha_entrado(sid, wid)


async def test_fallo_al_crear(t):
    """Postgres rechaza el número: el archivo va a «Por revisar» y el ciclo se guarda."""
    sid = await t.serie()
    wid = await t.deseo(sid)
    cbz(t.transmission / "Zorvak #11.cbz")
    async with t.fabrica() as s:
        await s.execute(text(
            "CREATE FUNCTION int9_rompe() RETURNS trigger LANGUAGE plpgsql AS "
            "$$ BEGIN RAISE EXCEPTION 'fallo inventado'; END $$"))
        await s.execute(text(
            "CREATE TRIGGER int9_rompe BEFORE INSERT ON issues FOR EACH ROW EXECUTE FUNCTION int9_rompe()"))
        await s.commit()
    try:
        await t.ciclo()
    finally:
        async with t.fabrica() as s:
            await s.execute(text("DROP FUNCTION int9_rompe() CASCADE"))
            await s.commit()
    await t.sigue_como_hoy(sid, wid)


async def test_fallo_al_guardar_no_es_peor_que_hoy(t):
    """D-8: el archivo ya está movido y no tiene fila. Pedido o no, se recupera igual (BL-REC1)."""
    finales = []
    for titulo, pedido in (("Zorvak", True), ("Mirdal", False)):
        sid = await t.serie(titulo)
        wid = await t.deseo(sid) if pedido else None
        nombre = f"{titulo} #11.cbz"
        contenido = cbz(t.transmission / nombre).read_bytes()
        async with t.fabrica() as s:
            assert (await Importer(s).scan_and_import()).errors == []
            await s.rollback()
        (en_disco,) = t.lib.rglob(f"{titulo}*.cbz")
        assert en_disco.read_bytes() == contenido               # intacto
        assert await t.numeros(sid) == []
        async with t.fabrica() as s:
            assert (await s.execute(select(File))).first() is None
        await t.ciclo()                                         # el siguiente ciclo no lo ve
        assert await t.archivos() == []

        async with t.fabrica() as s:
            await LibraryAdopter(s).rescanear()
            await s.commit()
        f = await t.unico()
        finales.append((f.en, f.estado, f.metadata.get("review_motivo")))
        assert await t.numeros(sid) == []
        if wid is not None:
            assert await t.estado_de(wid) == "downloading"
        async with t.fabrica() as s:
            await s.execute(text("DELETE FROM files"))
            await s.commit()
        en_disco.unlink()
    assert finales[0] == finales[1]
