"""BL-SINOP3: el texto de Fandom no pierde texto ni deja entidades en las series. Sin red."""
from __future__ import annotations

import time
from uuid import uuid4

import pytest

from tests.test_fandom import CDN, WIKITEXT_DC_VOL, _cliente
from zascarr.models import Issue, MetadataSource, Series
from zascarr.services.enricher import EnrichmentReport, EnrichmentService
from zascarr.services.fandom import FandomIssue, limpiar_markup
from zascarr.utils.texto_html import sinopsis_de_fuente


@pytest.mark.parametrize("texto", [
    "Si 3 < 4 y 5 > 2, bien",
    "Vale 2 <5 y 4> 1",
    "A <3 B",
    "1 << 2 >> 1",
    "<> vacío",
])
def test_limpiar_markup_conserva_el_menor_que(texto):
    assert limpiar_markup(texto) == texto


@pytest.mark.parametrize("texto, esperado", [
    ("Hola <b>negrita</b> fin", "Hola negrita fin"),
    ("Dato<ref name=a>fuente</ref> sigue", "Dato sigue"),
    ("Uno <small>dos</small> tres", "Uno dos tres"),
    ("a <!-- nota --> b", "a b"),
    ("x <br/> y", "x y"),
    ("3 < 4 y <i>cursiva</i> y 5 > 2", "3 < 4 y cursiva y 5 > 2"),
])
def test_limpiar_markup_sigue_quitando_etiquetas(texto, esperado):
    assert limpiar_markup(texto) == esperado


def test_limpiar_markup_es_lineal_con_menores():
    """M-1: rachas de `<` que no abren etiqueta tampoco pueden colgar el parser."""
    for entrada in ("< " * 100_000, "<3" * 100_000, "< " * 100_000 + ">", "<a" * 100_000):
        inicio = time.perf_counter()
        limpiar_markup(entrada)
        assert time.perf_counter() - inicio < 1.0, entrada[:6]


WIKITEXT_CON_ENTIDADES = WIKITEXT_DC_VOL + "\n\nSerie de 1990&ndash;1995 y m&aacute;s.\n"


async def _volumen(monkeypatch):
    cliente = _cliente(monkeypatch, {"wikitext:Serie Vol 1": WIKITEXT_CON_ENTIDADES, "image": CDN})
    try:
        return await cliente.get_volume("Serie Vol 1")
    finally:
        await cliente.__aexit__()


@pytest.mark.asyncio
async def test_get_volume_traduce_entidades(monkeypatch):
    volumen = await _volumen(monkeypatch)
    assert volumen.description == "Serie de 1990–1995 y más."


@pytest.mark.asyncio
async def test_serie_de_fandom_guarda_texto(monkeypatch):
    volumen = await _volumen(monkeypatch)
    assert sinopsis_de_fuente(volumen.description) == "Serie de 1990–1995 y más."


class _Filas:
    def __init__(self, filas):
        self._filas = filas

    def all(self):
        return self._filas


class _Sesion:
    def __init__(self, filas):
        self._filas = filas

    async def execute(self, statement):
        return _Filas(self._filas)

    async def flush(self):
        return None


class _ClienteNumeros:
    def __init__(self, sinopsis):
        self._sinopsis = sinopsis

    async def get_issue(self, page_title):
        return FandomIssue(page_title=page_title, synopsis=self._sinopsis)


async def _enriquecer_numero(monkeypatch, sinopsis):
    serie = Series(id=uuid4(), title="Serie inventada", fandom_dc_slug="Serie inventada Vol 1")
    numero = Issue(id=uuid4(), series_id=serie.id, issue_number="1", synopsis=None,
                   locked_fields=[])
    servicio = EnrichmentService(db=_Sesion([(numero, serie)]))

    async def sin_creditos(*args, **kwargs):
        return None

    monkeypatch.setattr(servicio, "_apply_credits_fandom", sin_creditos)
    await servicio._enrich_issues_fandom(
        _ClienteNumeros(sinopsis), None, 5, EnrichmentReport())
    assert numero.metadata_source == MetadataSource.FANDOM_DC.value
    return numero.synopsis


@pytest.mark.asyncio
@pytest.mark.parametrize("recibida, guardada", [
    ("A <3 B", "A <3 B"),
    ("Tom &amp; Jerry&nbsp;&ndash; fin", "Tom & Jerry – fin"),
    ("Si 3 < 4 y 5 > 2", "Si 3 < 4 y 5 > 2"),
])
async def test_sinopsis_de_numero_de_fandom_conserva_texto(monkeypatch, recibida, guardada):
    assert await _enriquecer_numero(monkeypatch, recibida) == guardada

