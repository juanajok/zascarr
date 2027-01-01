# ruff: noqa: F401, F811
"""BL-GRAF1: otras series tuyas relacionadas con una, y por qué, sobre PostgreSQL real."""
from __future__ import annotations

import os
from uuid import uuid4

import pytest

from tests.test_asociar_fuente_b_pg import url_bd
from tests.test_vinculacion_previa_pg import cliente, entorno
from zascarr.models import (
    Character,
    Creator,
    CreatorRole,
    File,
    FileFormat,
    Genre,
    Issue,
    IssueCreator,
    Series,
    StoryArc,
    StoryArcIssue,
    issue_characters,
    series_genres,
)
from zascarr.services.relacionadas import relacionadas

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL")

GUION, DIBUJO, ROTULO = CreatorRole.WRITER, CreatorRole.PENCILER, CreatorRole.LETTERER


async def _alta(s, modelo, **campos):
    i = uuid4()
    s.add(modelo(id=i, **campos))
    await s.flush()
    return i


async def _serie(s, titulo, *, autores=(), personajes=(), sagas=(), generos=(), archivo=True,
                 desaparecido=False):
    sid = await _alta(s, Series, title=titulo)
    iid = await _alta(s, Issue, series_id=sid, issue_number="1")
    if archivo:
        await _alta(s, File, issue_id=iid, file_path=f"/tmp/{iid}.cbz", file_name="x",
                    file_format=FileFormat.CBZ, is_missing=desaparecido)
    for autor, rol in autores:
        s.add(IssueCreator(issue_id=iid, creator_id=autor, role=rol))
    for p in personajes:
        await s.execute(issue_characters.insert().values(issue_id=iid, character_id=p))
    for n, saga in enumerate(sagas):
        s.add(StoryArcIssue(story_arc_id=saga, issue_id=iid, reading_order=hash(titulo) % 9999 + n))
    for g in generos:
        await s.execute(series_genres.insert().values(series_id=sid, genre_id=g))
    await s.flush()
    return sid


async def _de(entorno, sid):
    async with entorno.banco.fabrica() as s:
        antes = len(entorno.banco.sentencias)
        r = await relacionadas(s, sid)
        assert len(entorno.banco.sentencias) - antes == 1
        return r


@pytest.mark.asyncio
async def test_p1_orden_y_razones(entorno):
    async with entorno.banco.fabrica() as s:
        miller = await _alta(s, Creator, name="Ana Molina")
        janson = await _alta(s, Creator, name="Blas Janer")
        faro = await _alta(s, Character, name="El Farero")
        niebla = await _alta(s, Character, name="Niebla")
        saga = await _alta(s, StoryArc, title="La noche larga")
        sid = await _serie(s, "Origen", autores=[(miller, GUION), (janson, DIBUJO)],
                           personajes=[faro, niebla], sagas=[saga])
        await _serie(s, "Solo personaje", personajes=[faro])
        await _serie(s, "Dos personajes", personajes=[faro, niebla])
        await _serie(s, "Un autor", autores=[(miller, DIBUJO)])
        await _serie(s, "Dos autores y personaje",
                     autores=[(miller, GUION), (miller, DIBUJO), (janson, GUION)],
                     personajes=[faro])
        await _serie(s, "De la saga", sagas=[saga])
        await s.commit()
    r = await _de(entorno, sid)
    assert [(x.titulo, x.razones) for x in r.series] == [
        ("De la saga", ("Saga: La noche larga",)),
        ("Dos autores y personaje", ("Autores: Ana Molina, Blas Janer", "Personaje: El Farero")),
        ("Un autor", ("Autor: Ana Molina",)),
        ("Dos personajes", ("Personajes: El Farero, Niebla",)),
        ("Solo personaje", ("Personaje: El Farero",)),
    ]


@pytest.mark.asyncio
async def test_p2_lo_que_no_sale(entorno):
    async with entorno.banco.fabrica() as s:
        a, rotulista = await _alta(s, Creator, name="A"), await _alta(s, Creator, name="R")
        sid = await _serie(s, "Origen", autores=[(a, GUION), (rotulista, ROTULO)])
        await _serie(s, "Sin archivo", autores=[(a, GUION)], archivo=False)
        await _serie(s, "Desaparecida", autores=[(a, GUION)], desaparecido=True)
        await _serie(s, "Rotulista común", autores=[(rotulista, ROTULO)])
        await _serie(s, "Ajena")
        await s.commit()
    r = await _de(entorno, sid)
    assert r.series == () and r.hilos == ()
    async with cliente() as c:
        vacia = await c.get(f"/ui/series/{sid}/relacionadas")
        assert vacia.status_code == 200 and vacia.text.strip() == ""


@pytest.mark.asyncio
async def test_p3_el_genero_solo_rellena(entorno):
    async with entorno.banco.fabrica() as s:
        g = await _alta(s, Genre, name="Horror", name_es="Terror")
        a = await _alta(s, Creator, name="A")
        sid = await _serie(s, "Origen", autores=[(a, GUION)], generos=[g])
        for n in range(2):
            await _serie(s, f"Autor {n}", autores=[(a, GUION)], generos=[g])
        for n in range(5):
            await _serie(s, f"Género {n}", generos=[g])
        await s.commit()
    r = await _de(entorno, sid)
    assert [x.titulo for x in r.series] == ["Autor 0", "Autor 1", "Género 0", "Género 1"]
    # Si ya hay una razón concreta, el género no añade nada.
    assert r.series[0].razones == ("Autor: A",) and r.series[2].razones == ("Género: Terror",)


@pytest.mark.asyncio
async def test_p4_tirar_del_hilo(entorno):
    async with entorno.banco.fabrica() as s:
        a, b = await _alta(s, Creator, name="Ana Molina"), await _alta(s, Creator, name="Una vez")
        p = await _alta(s, Character, name="El Farero")
        sid = await _serie(s, "Origen", autores=[(a, GUION), (b, GUION)], personajes=[p])
        await _serie(s, "Uno", autores=[(a, GUION), (b, GUION)], personajes=[p])
        await _serie(s, "Dos", autores=[(a, GUION)], personajes=[p])
        await _serie(s, "Ajena")
        await s.commit()
    r = await _de(entorno, sid)
    assert [h.nombre for h in r.hilos] == ["Ana Molina", "El Farero"]
    async with cliente() as c:
        ficha = (await c.get(f"/ui/series/{sid}/relacionadas")).text
        for h in r.hilos:
            assert f'href="{h.enlace.replace("&", "&amp;")}"' in ficha
            html = (await c.get(h.enlace)).text
            assert "Uno" in html and "Dos" in html and "Ajena" not in html


@pytest.mark.asyncio
async def test_p5_topes(entorno):
    async with entorno.banco.fabrica() as s:
        autores = [await _alta(s, Creator, name=f"Autor {n}") for n in range(8)]
        firmas = [(a, GUION) for a in autores]
        sid = await _serie(s, "Origen", autores=firmas)
        for n in range(10):
            await _serie(s, f"Serie {n}", autores=firmas)
        await s.commit()
    r = await _de(entorno, sid)
    assert len(r.series) == 8 and len(r.hilos) == 6
    assert r.series[0].razones == ("Autores: Autor 0, Autor 1 y 6 más",)


@pytest.mark.asyncio
async def test_p6_la_ficha_lo_ensena(entorno):
    async with entorno.banco.fabrica() as s:
        a = await _alta(s, Creator, name="<Ana> Molina")
        sid = await _serie(s, "Origen", autores=[(a, GUION)])
        otra = await _serie(s, "Los faros", autores=[(a, GUION)])
        await s.commit()
    async with cliente() as c:
        ficha = (await c.get(f"/ui/series/{sid}")).text
        # La ficha no lo calcula: lo pide aparte.
        assert f'hx-get="/ui/series/{sid}/relacionadas"' in ficha and "Los faros" not in ficha
        html = (await c.get(f"/ui/series/{sid}/relacionadas")).text
        assert (await c.get(f"/ui/series/{uuid4()}/relacionadas")).status_code == 404
    bloque = html.split('aria-labelledby="relacionadas-titulo"', 1)[1].split("</section>", 1)[0]
    assert "Relacionadas en tu biblioteca" in bloque and f'href="/ui/series/{otra}"' in bloque
    assert "Autor: &lt;Ana&gt; Molina" in bloque and "Todo lo de" not in bloque
