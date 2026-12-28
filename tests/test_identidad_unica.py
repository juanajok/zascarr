"""BL-IDENT1: una sola identidad para la descarga (pura; sin red ni BD)."""
from __future__ import annotations

import pytest

from zascarr.core.identidad_descarga import (
    MotivoIdentidad,
    ObjetivoDeDeseo,
    dictaminar,
    es_seguro,
)
from zascarr.core.matcher import normalize_title
from zascarr.models import ComicTradition, SeriesKind
from zascarr.services.orchestrator import Orchestrator, SearchResult

VISION_FORO = (
    "La.Vision.-.King.&.Walta.&.Bellaire.[jbabylon5][18.Aniversario.CRG].cbr"
)


def _objetivo(titulo: str = "Batman", numero: int | None = 12, **campos) -> ObjetivoDeDeseo:
    return ObjetivoDeDeseo(titulo=titulo, numero=numero, **campos)


def _candidato(nombre: str) -> SearchResult:
    return SearchResult(title=nombre, indexer="test", download_url="magnet:?xt=urn:btih:x",
                        size_bytes=1, seeders=5, category="comics")


def _casos():
    return [
        ("Absolute Batman T01 - 2025 [CBR] [FR]",
         _objetivo("Absolute Batman", 1), False, MotivoIdentidad.TOMO),
        ("Asterix T01 - Asterix el Galo.cbz",
         _objetivo("Astérix", 1, tradition=ComicTradition.FRANCO_BELGIAN), True, None),
        ("Asterix T01 - Asterix el Galo.cbz",
         _objetivo("Astérix", 1, tradition=None), False, MotivoIdentidad.TOMO),
        ("One Piece 01 - Edición 3 en 1 (Planeta).cbr",
         _objetivo("One Piece", 1), False, MotivoIdentidad.RECOPILATORIO),
        ("One Piece v05.cbz",
         _objetivo("One Piece", 5, tradition=ComicTradition.MANGA), False,
         MotivoIdentidad.TOMO),
        ("Batman 01-12.cbz", _objetivo("Batman", 12), False, MotivoIdentidad.PAQUETE),
        ("Batman Vol 2 012.cbz", _objetivo("Batman", 12, volumen=1), False,
         MotivoIdentidad.VOLUMEN),
        ("Batman - Hush 01.cbz", _objetivo("Batman", 1), False, MotivoIdentidad.SUBTITULO),
        ("Batman 012 - El origen.cbz", _objetivo("Batman", 12), True, None),
        ("Batman Annual 01.cbz", _objetivo("Batman", 1), False, MotivoIdentidad.ANUAL),
        ("Batman Annual 01.cbz",
         _objetivo("Batman Annual", 1, kind=SeriesKind.ANNUAL), True, None),
        ("Absolute Batman 17 [HenryKabuto CRG].cbz",
         _objetivo("Absolute Batman", 17), True, None),
        ("Batman The New 52.cbz", _objetivo("Batman", 52), False, MotivoIdentidad.OTRA_SERIE),
        (VISION_FORO, _objetivo("Vision", 1), False, MotivoIdentidad.SIN_NUMERO),
    ]


@pytest.mark.parametrize(("nombre", "objetivo", "coincide", "motivo"), _casos())
def test_identidad_del_archivo(nombre, objetivo, coincide, motivo):
    veredicto = dictaminar(nombre, objetivo)

    assert veredicto.coincide is coincide
    assert veredicto.motivo is motivo
    assert es_seguro(nombre, objetivo) is coincide


def test_la_obra_unica_conserva_su_trato():
    saga = _objetivo("Saga", None, kind=SeriesKind.ONE_SHOT, unica=True)
    watchmen = _objetivo("Watchmen", None, kind=SeriesKind.ONE_SHOT, unica=True)

    assert dictaminar("Saga (2012).cbz", saga).coincide
    assert dictaminar("Saga 2 (2012).cbz", saga).motivo is MotivoIdentidad.OTRO_NUMERO
    assert dictaminar("Watchmen Integral.cbz", watchmen).coincide
    assert dictaminar("Watchmen 05.cbz", watchmen).motivo is MotivoIdentidad.OTRO_NUMERO


def test_el_alias_activo_sigue_valiendo_en_la_identidad():
    alias = frozenset({normalize_title("La Patrulla-X")})
    objetivo = _objetivo("X-Men", 12, alias=alias)

    assert dictaminar("La Patrulla-X 012.cbz", objetivo).coincide
    assert not dictaminar("La Patrulla-X 012.cbz", _objetivo("X-Men", 12)).coincide


def test_el_numero_no_entero_no_es_grapa():
    assert dictaminar("Batman 12a.cbz", _objetivo("Batman", 12)).motivo is MotivoIdentidad.NO_ENTERO
    assert not dictaminar("Batman 1.5.cbz", _objetivo("Batman", 1)).coincide


def test_el_deseo_de_un_numero_no_entero_elige_la_persona():
    veredicto = dictaminar("Batman 012.cbz", _objetivo("Batman", 12, elige_persona=True))

    assert veredicto.coincide is False
    assert veredicto.motivo is MotivoIdentidad.ELIGE_PERSONA


def test_la_vista_no_tiene_candidatos_normales_que_el_ciclo_rechace():
    """«Buscar ahora» y el envío automático usan la misma identidad."""
    casos = [
        ("Batman Vol 2 012.cbz", _objetivo("Batman", 12, volumen=1)),
        ("Batman - Hush 01.cbz", _objetivo("Batman", 1)),
        ("Saga 2 (2012).cbz", _objetivo("Saga", None, kind=SeriesKind.ONE_SHOT, unica=True)),
        ("One Piece 01 - Edición 3 en 1 (Planeta).cbr", _objetivo("One Piece", 1)),
        ("Batman The New 52.cbz", _objetivo("Batman", 52)),
        (VISION_FORO, _objetivo("Vision", 1)),
    ]
    for nombre, objetivo in casos:
        motivo = Orchestrator._motivo_de_apartado(_candidato(nombre), objetivo.titulo, objetivo)
        assert es_seguro(nombre, objetivo) is (motivo is None)


def test_vision_no_se_envia_como_grapa():
    veredicto = dictaminar(VISION_FORO, _objetivo("Vision", 1))

    assert veredicto.coincide is False
    assert veredicto.motivo is MotivoIdentidad.SIN_NUMERO


def test_absolute_batman_17_es_seguro():
    assert dictaminar("Absolute Batman 17 [HenryKabuto CRG].cbz",
                      _objetivo("Absolute Batman", 17)).coincide
