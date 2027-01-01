# ruff: noqa: F811
"""U53: textos que no se contradicen y vueltas iguales."""
from __future__ import annotations

import os

import pytest

from tests._uat import numero, serie
from tests.test_vinculacion_previa_pg import cliente, entorno, url_bd  # noqa: F401

import re
from pathlib import Path

from zascarr.models import Collection, CollectionAutoSearch, collection_series

pytestmark = [
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL"),
    pytest.mark.asyncio,
]


WEB = Path(__file__).resolve().parents[1] / "src" / "zascarr"
PLANTILLAS = WEB / "web" / "templates"


async def _datos(entorno, **campos):
    async with entorno.banco.fabrica() as s:
        sid = await serie(s, "Faro", 1999, **campos)
        await s.commit()
    async with cliente() as c:
        return (await c.get(f"/ui/series/{sid}/datos")).text


async def test_u53_c01_sin_identificadores_no_dice_que_los_hay(entorno):
    html = await _datos(entorno)
    assert "Hay identificadores" not in html and "Buscar fichas en las fuentes" not in html
    assert "no tiene ningún identificador externo" in html


async def test_u53_c01_con_identificador_ofrece_buscar(entorno):
    assert "Buscar fichas en las fuentes" in await _datos(entorno, comic_vine_id=42)


async def test_u53_c02_los_paneles_tienen_margen():
    css = (WEB / "static" / "web.css").read_text(encoding="utf-8")
    assert re.search(r"section\.pending-card \{[^}]*padding:", css)


async def test_u53_c03_estado_en_singular():
    t = (PLANTILLAS / "estado.html").read_text(encoding="utf-8")
    assert "Ver el archivo no disponible" in t


async def test_u53_c04_la_coleccion_dice_una_sola_politica(entorno):
    async def ver(auto):
        async with entorno.banco.fabrica() as s:
            sid = await serie(s, f"Faro {auto.value}", 1999)
            col = Collection(name=f"Col {auto.value}", auto_search=auto)
            s.add(col)
            await s.flush()
            await s.execute(collection_series.insert().values(
                collection_id=col.id, series_id=sid))
            await s.commit()
            cid = col.id
        async with cliente() as c:
            return (await c.get(f"/ui/colecciones/{cid}")).text

    neutra = await ver(CollectionAutoSearch.HEREDAR)
    assert "Guardada:" not in neutra and "Efectiva:" not in neutra
    assert "1999 · No buscar automáticamente" in neutra and "Ahora:" not in neutra
    assert "Ahora: Buscar los números que faltan (por la colección)" in await ver(
        CollectionAutoSearch.INCLUIR)


async def test_u53_c05_todas_las_vueltas_llevan_flecha():
    malas = []
    for f in PLANTILLAS.glob("*.html"):
        for texto in re.findall(r'class="back-link"[^>]*>(.*?)</a>',
                                f.read_text(encoding="utf-8"), re.S):
            if not texto.strip().startswith(("←", "{{")):
                malas.append((f.name, texto.strip()))
    assert malas == []
