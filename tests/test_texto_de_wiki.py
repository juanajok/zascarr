"""BL-SINOP2: el texto que llega de una wiki se guarda sin entidades HTML. Sin red ni base de datos."""
from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

from zascarr.models import StoryArc
from zascarr.services.arcos import crear_arco, editar_arco
from zascarr.services.consolidacion.adaptadores_issue import AdaptadorFandomIssue
from zascarr.services.enricher import EnrichmentService
from zascarr.services.fandom import FandomArc

SUCIO = "Tom &amp; Jerry&nbsp;&ndash; &quot;fin&quot;&hellip;"
LIMPIO = 'Tom & Jerry – "fin"…'


def _limpiar(valor):
    from zascarr.utils.texto_html import texto_de_wiki

    return texto_de_wiki(valor)


@pytest.mark.parametrize("sucio, limpio", [
    (SUCIO, LIMPIO),
    ("1990&ndash;1995", "1990–1995"),          # sin ninguna entidad de las de F4a
    ("L&#8217;été &#x2014; ya", "L’été — ya"),
    ("&amp;ndash;", "&ndash;"),                 # una sola pasada
])
def test_texto_de_wiki_traduce_entidades(sucio, limpio):
    assert _limpiar(sucio) == limpio


@pytest.mark.parametrize("texto", ["A <3 B", "Si 3 < 4 y 5 > 2, bien.", "Un <b> literal"])
def test_texto_de_wiki_no_quita_texto(texto):
    assert _limpiar(texto) == texto


@pytest.mark.parametrize("valor", [None, "", "   ", "&nbsp;", " &nbsp; &#32; "])
def test_texto_de_wiki_sin_texto_es_none(valor):
    assert _limpiar(valor) is None


class _Resultado:
    def __init__(self, filas):
        self._filas = filas

    def scalars(self):
        return self

    def first(self):
        return self._filas[0] if self._filas else None

    def all(self):
        return self._filas


class _Sesion:
    """La saga que ya es de ese artículo (si la hay) y ningún enlace con números."""

    def __init__(self, saga=None):
        self.saga = saga
        self.anadidas: list = []

    async def execute(self, statement):
        es_busqueda = "story_arcs.metadata ->>" in str(statement)
        return _Resultado([self.saga] if es_busqueda and self.saga is not None else [])

    async def get(self, modelo, clave):
        return self.saga

    def add(self, fila):
        self.anadidas.append(fila)

    async def flush(self):
        return None


async def _enriquecer(sesion, descripcion):
    arco = FandomArc(page_title="Saga inventada", title="Saga inventada", description=descripcion)
    await EnrichmentService(db=sesion)._upsert_arc(arco)


@pytest.mark.asyncio
@pytest.mark.parametrize("recibida, guardada", [(SUCIO, LIMPIO), ("&nbsp;", None), (None, None)])
async def test_saga_nueva_guarda_texto(recibida, guardada):
    sesion = _Sesion()
    await _enriquecer(sesion, recibida)
    (saga,) = sesion.anadidas
    assert saga.description == guardada


@pytest.mark.asyncio
@pytest.mark.parametrize("previa, guardada", [
    (None, LIMPIO), ("", LIMPIO), ("Escrita a mano &amp; así", "Escrita a mano &amp; así"),
])
async def test_saga_vacia_se_rellena_con_texto(previa, guardada):
    saga = StoryArc(id=uuid4(), title="Saga inventada", description=previa,
                    metadata_={"fandom_dc": "Saga inventada"})
    await _enriquecer(_Sesion(saga), SUCIO)
    assert saga.description == guardada


@pytest.mark.asyncio
async def test_edicion_manual_de_saga_no_limpia():
    alta = await crear_arco(_Sesion(), title="Saga", description=SUCIO, is_crossover=False)
    assert alta.arco.description == SUCIO
    saga = StoryArc(id=uuid4(), title="Saga", description="Antes")
    cambio = await editar_arco(_Sesion(saga), saga.id, title="Saga", description=SUCIO,
                               is_crossover=False)
    assert cambio.ok and saga.description == SUCIO


@pytest.mark.asyncio
@pytest.mark.parametrize("recibida, esperada", [(SUCIO, LIMPIO), ("&nbsp;", None)])
async def test_consolidacion_de_numero_fandom_guarda_texto(recibida, esperada):
    class Cliente:
        async def get_issue(self, titulo):
            return SimpleNamespace(page_title=titulo, synopsis=recibida,
                                   story_title=None, release_date=None)

    resultado = await AdaptadorFandomIssue(Cliente(), "fandom_dc").fetch_issue("Número 1")
    assert resultado.ficha.normalizado["work_scope"].get("synopsis") == esperada
