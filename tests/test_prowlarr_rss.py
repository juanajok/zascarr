"""BL-RSS1: el feed RSS de Prowlarr por indexador."""
from __future__ import annotations

from types import SimpleNamespace

import httpx
import pytest

from zascarr.services import prowlarr as modulo
from zascarr.services.prowlarr import ProwlarrClient, _resultados_de_rss

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:torznab="http://torznab.com/schemas/2015/feed">
<channel>
  <item>
    <title>Batman 012.cbz</title>
    <guid>magnet:?xt=urn:btih:abc</guid>
    <pubDate>Tue, 29 Dec 2026 09:53:29 +0100</pubDate>
    <size>123</size>
    <link>http://prowlarr:9696/7/download?apikey=clave</link>
    <category>7030</category>
    <prowlarrindexer id="7">Indexer Test</prowlarrindexer>
    <torznab:attr name="seeders" value="3"/>
  </item>
  <item><title>Sin enlace</title><pubDate>Wed, 30 Dec 2026 09:53:29 +0100</pubDate></item>
</channel>
</rss>
"""


def test_lee_el_rss_torznab_y_descarta_lo_que_no_tiene_enlace():
    resultados = _resultados_de_rss(RSS)

    assert len(resultados) == 1
    r = resultados[0]
    assert (r.title, r.indexer, r.size_bytes, r.seeders, r.category) == (
        "Batman 012.cbz", "Indexer Test", 123, 3, "7030")
    assert r.download_url == "http://prowlarr:9696/7/download?apikey=clave"
    assert r.publish_date.startswith("Tue, 29 Dec 2026")


@pytest.mark.asyncio
async def test_recent_pide_el_rss_sin_query(monkeypatch):
    cfg = SimpleNamespace(prowlarr_url="http://prowlarr:9696", prowlarr_api_key="clave")
    monkeypatch.setattr(modulo, "get_settings", lambda: cfg)
    visto = {}

    def responder(request: httpx.Request) -> httpx.Response:
        visto["url"] = request.url
        return httpx.Response(200, content=RSS, headers={"content-type": "application/rss+xml"})

    resultados = await ProwlarrClient(transporte=httpx.MockTransport(responder)).recent(7)

    assert [r.title for r in resultados] == ["Batman 012.cbz"]
    assert visto["url"].path == "/7/api"
    assert visto["url"].params["t"] == "search" and "query" not in visto["url"].params
    assert visto["url"].params["apikey"] == "clave"
