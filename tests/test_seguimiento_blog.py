"""BL-RSS1: el blog/RSS entra en el seguimiento con ventana y candidato."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from zascarr.models import ComicTradition, SeguimientoVisto, Series
from zascarr.services.blog_feed import EntradaFeed
from zascarr.services.seguimiento import (
    InformeSeguimiento,
    _huella_release,
    _procesar_blog,
)


class _Res:
    def __init__(self, rows):
        self._rows = list(rows)

    def all(self):
        return self._rows

    def scalars(self):
        return self

    def scalar_one_or_none(self):
        return self._rows[0] if self._rows else None


class _Db:
    def __init__(self, queue=None):
        self.queue = list(queue or [])
        self.added = []

    async def execute(self, _statement):
        return self.queue.pop(0)

    def add(self, obj):
        self.added.append(obj)


def _serie(since=None):
    return Series(id=uuid4(), title="Batman", tradition=ComicTradition.AMERICAN,
                  follow_new_issues=True,
                  follow_new_issues_since=since or datetime(2026, 1, 1, tzinfo=UTC))


def _entrada(titulo: str, fecha: datetime | None, url: str = "magnet:?xt=urn:btih:x"):
    return EntradaFeed(titulo, "https://blog.example/post", fecha.isoformat() if fecha else None,
                       url, "magnet")


def _cursor(procesado: datetime):
    return SeguimientoVisto(fuente="blog", clave="feed:blog.example",
                            visto_en=procesado, procesado_en=procesado)


@pytest.mark.asyncio
async def test_el_blog_cruza_el_feed_y_conserva_el_candidato():
    ahora = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)
    db = _Db(queue=[_Res([]), _Res([])])

    async def feed(url, consulta):
        assert url == "https://blog.example/feed" and consulta == ""
        return [_entrada("Batman 012.cbz", ahora)]

    hallazgos = await _procesar_blog(
        db, feed, "https://blog.example/feed", [_serie()], {}, ahora,
        InformeSeguimiento(), limite_deseos=10, ventana_dias=2)

    assert [(h.numero, h.candidate.title) for h in hallazgos] == [(12, "Batman 012.cbz")]
    assert hallazgos[0].candidate.indexer == "blog:blog.example"


@pytest.mark.asyncio
async def test_el_blog_respeta_la_ventana_las_series_y_el_dedupe():
    ahora = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)
    serie = _serie(since=ahora - timedelta(days=10))
    cursor = _cursor(ahora - timedelta(days=1))
    entrada = _entrada("Batman 013.cbz", ahora - timedelta(days=2))
    clave = f"release:{_huella_release('blog:blog.example', 'Batman 013.cbz', 0)}"
    visto = SeguimientoVisto(fuente="blog", clave=clave, visto_en=ahora)
    db = _Db(queue=[_Res([cursor]), _Res([visto])])

    async def feed(_url, _consulta):
        return [_entrada("Batman 012.cbz", ahora - timedelta(days=5)), entrada]

    hallazgos = await _procesar_blog(
        db, feed, "https://blog.example/feed", [serie], {}, ahora,
        InformeSeguimiento(), limite_deseos=10, ventana_dias=2)

    assert hallazgos == []
    assert cursor.visto_en == ahora and cursor.procesado_en == ahora


@pytest.mark.asyncio
async def test_sin_fecha_no_es_novedad():
    ahora = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)
    db = _Db(queue=[_Res([])])

    async def feed(_url, _consulta):
        return [_entrada("Batman 012.cbz", None)]

    hallazgos = await _procesar_blog(
        db, feed, "https://blog.example/feed", [_serie()], {}, ahora,
        InformeSeguimiento(), limite_deseos=10, ventana_dias=2)

    assert hallazgos == []
