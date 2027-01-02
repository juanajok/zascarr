# ruff: noqa: F401, F811
"""#1729: «Jose Ortiz» y «José Ortiz» son el mismo autor también al enriquecer.

`creators.name_norm` es única. Buscar por el nombre exacto no encontraba al que ya estaba con otra
grafía, y al crearlo la base lo rechazaba.
"""
from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import select

from tests.test_asociar_fuente_b_pg import url_bd
from tests.test_vinculacion_previa_pg import entorno
from zascarr.models import Creator, Issue, IssueCreator, Series
from zascarr.services.comic_vine import CVCredit
from zascarr.services.enricher import EnrichmentService

pytestmark = pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"), reason="requiere TEST_DATABASE_URL")


@pytest.mark.asyncio
@pytest.mark.parametrize("fuente", ["comic_vine", "fandom"])
@pytest.mark.parametrize("escrito", ["Jose  Ortiz", "JOSÉ ORTIZ", " José Ortiz "])
async def test_reutiliza_al_autor_con_otra_grafia(entorno, fuente, escrito):
    async with entorno.banco.fabrica() as s:
        sid, iid, autor = uuid4(), uuid4(), uuid4()
        s.add_all([Series(id=sid, title="Hombre"), Creator(id=autor, name="José Ortiz")])
        await s.flush()
        issue = Issue(id=iid, series_id=sid, issue_number="1")
        s.add(issue)
        await s.flush()
        servicio = EnrichmentService(s)
        if fuente == "comic_vine":
            await servicio._apply_credits(
                issue, [CVCredit(cv_id=77, name=escrito, roles=["writer"])])
        else:
            await servicio._apply_credits_fandom(issue, {"writer": [escrito]}, "fandom_dc")
        await s.flush()
        autores = (await s.execute(select(Creator))).scalars().all()
        assert [(a.id, a.name) for a in autores] == [(autor, "José Ortiz")]
        # Comic Vine aporta su identidad al que no la tenía; Fandom no toca nada.
        assert autores[0].comic_vine_id == (77 if fuente == "comic_vine" else None)
        assert (await s.execute(select(IssueCreator.creator_id))).scalars().all() == [autor]
