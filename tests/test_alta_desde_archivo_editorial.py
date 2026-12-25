# ruff: noqa: E501
"""BL-ALTA1 (R3): la editorial de las candidatas de Comic Vine. Contrato: `docs/design/especificacion-BL-ALTA1.md`.

Sin base de datos ni red: el cliente de Comic Vine responde lo que le damos."""
from __future__ import annotations

from types import SimpleNamespace

from zascarr.services import discovery
from zascarr.services.comic_vine import ComicVineClient
from zascarr.services.discovery import DiscoveryService


async def test_comic_vine_pide_y_entrega_la_editorial_al_buscar(monkeypatch):
    pedidas: list[dict] = []

    async def _get(_self, _ruta, params):
        pedidas.append(params)
        return {"error": "OK", "results": [
            {"id": 1, "name": "Flash", "publisher": {"id": 10, "name": "DC Comics"}},
            {"id": 2, "name": "Flash", "publisher": None},
            {"id": 3, "name": "Flash"},
        ]}

    monkeypatch.setattr(ComicVineClient, "_get", _get)
    monkeypatch.setattr(discovery, "get_settings", lambda: SimpleNamespace(comicvine_api_key="clave-de-prueba"))
    resultados = await DiscoveryService._search_comic_vine(None, "flash", 10)
    assert "publisher" in pedidas[0]["field_list"].split(",") and len(pedidas) == 1
    assert [r.editorial for r in resultados] == ["DC Comics", None, None]
