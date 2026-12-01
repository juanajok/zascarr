# ruff: noqa: E501
"""BL-SINOP1 (R1, R2): la sinopsis que viene de una fuente es texto, no HTML. Sin red ni base de datos."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from zascarr.core.consolidacion import normalizadores
from zascarr.models import Issue, Series
from zascarr.services.consolidacion.adaptadores_issue import AdaptadorComicVineIssue
from zascarr.services.enricher import SeriesMatch
from zascarr.services.enriquecimiento_plan import (
    ANADIR,
    CONSERVAR,
    construir_campos,
    construir_campos_issue,
)
from zascarr.services.relleno_huecos import aplicar_relleno
from zascarr.services.tokens_revision import MAX_DESCRIPCION, candidata_firmable

HTML = '<p>Primer <a href="https://example.test/x">párrafo</a> &amp; más.</p><p>Segundo.</p>'
LIMPIO = "Primer párrafo & más. Segundo."


def _limpiar(valor):
    from zascarr.utils.texto_html import sinopsis_de_fuente

    return sinopsis_de_fuente(valor)


def test_sinopsis_de_fuente_limpia_etiquetas_y_entidades():
    assert _limpiar(HTML) == LIMPIO
    assert _limpiar("Tom &amp; Jerry") == "Tom & Jerry"


@pytest.mark.parametrize("texto", ["Uno.\n\nDos.", "Si 3 < 4 y 5 > 2, bien.", "A <3 B"])
def test_sinopsis_de_fuente_no_toca_texto_plano(texto):
    assert _limpiar(texto) == texto
    assert _limpiar(f"  {texto}\n") == texto


@pytest.mark.parametrize("valor", [None, "", "   ", "<p> </p>", "<p><br/></p>&nbsp;"])
def test_sinopsis_de_fuente_sin_texto_es_none(valor):
    assert _limpiar(valor) is None


@pytest.mark.parametrize("normalizar, ficha", [
    ("normalizar_comic_vine_serie", SimpleNamespace(raw={"description": HTML})),
    ("normalizar_comic_vine_serie", SimpleNamespace(raw={"description": None, "deck": HTML})),
    ("normalizar_anilist_serie", SimpleNamespace(description=HTML)),
    ("normalizar_metron_serie", SimpleNamespace(descripcion=HTML)),
    ("normalizar_open_library_serie", SimpleNamespace(description=HTML)),
    ("normalizar_fandom_serie", SimpleNamespace(description=HTML)),
])
def test_consolidacion_propone_sinopsis_limpia(normalizar, ficha):
    assert getattr(normalizadores, normalizar)(ficha)["work_scope"]["description"] == LIMPIO


def _candidata(descripcion):
    return candidata_firmable("comic_vine", "1", "Nocturno", 2005, None, descripcion, None, None)


def test_candidata_firma_sinopsis_limpia():
    assert _candidata(HTML).descripcion == LIMPIO
    assert _candidata("<p> </p>").descripcion is None


def test_candidata_limpia_antes_de_recortar():
    enlace = f'<p><a href="https://example.test/{"a" * (MAX_DESCRIPCION + 100)}">texto visible</a></p>'
    assert _candidata(enlace).descripcion == "texto visible"


def test_relleno_guarda_sinopsis_limpia():
    serie = SimpleNamespace(locked_fields=[], metadata_={}, description=None, start_year=None, end_year=None)
    escritos = aplicar_relleno(serie, "open_library", SimpleNamespace(description=HTML, start_year=None, work_id="OL1W", site_url=None))
    assert escritos == ["description"] and serie.description == LIMPIO


def test_plan_compara_sinopsis_limpia():
    campos = construir_campos(Series(title="Nocturno", description=LIMPIO, locked_fields=[]),
                              SeriesMatch(source_id=1, description=HTML), "comic_vine_id", "comic_vine")
    sinopsis = next(c for c in campos if c.clave == "description")
    assert (sinopsis.accion, sinopsis.propuesto) == (CONSERVAR, LIMPIO)


@pytest.mark.parametrize("guardada, accion", [(LIMPIO, CONSERVAR), (None, ANADIR)])
def test_plan_de_numero_propone_sinopsis_limpia(guardada, accion):
    numero = Issue(issue_number="1", synopsis=guardada, locked_fields=[])
    ficha = SimpleNamespace(cv_id=7, description=HTML, image_url=None)
    sinopsis = next(c for c in construir_campos_issue(numero, ficha, "comic_vine")
                    if c.clave.endswith(":synopsis"))
    assert (sinopsis.accion, sinopsis.propuesto) == (accion, LIMPIO)


@pytest.mark.asyncio
async def test_consolidacion_de_numero_guarda_texto():
    class Cliente:
        async def get_issue_detail(self, cv_id):
            return {"id": cv_id, "description": HTML}

    resultado = await AdaptadorComicVineIssue(Cliente()).fetch_issue("7")
    assert resultado.ficha.normalizado["work_scope"]["synopsis"] == LIMPIO
