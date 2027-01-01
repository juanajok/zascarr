# ruff: noqa: E501
"""BL-CICLO1: reglas puras del ciclo de Deseados (R3 y R4). Especificación: `docs/design/especificacion-BL-CICLO1.md`."""
from __future__ import annotations

from pathlib import Path

import pytest

SEGUROS = ["Batman 012 (2012) (Digital).cbz", "Batman 012 - El origen.cbz"]
DUDOSOS = [
    "Superman Batman 12.cbz", "Batman Beyond 012.cbz", "Batman Annual 01.cbz", "Batman Especial 1.cbz",
    "Batman 01-12.cbz", "Batman Omnibus 1.cbz", "Batman Tomo 1.cbz", "Batman Vol 2 012.cbz",
    "Batman - Hush 01.cbz", "Batman.cbz", "Batman 1.5.cbz",
]


def _seguro(nombre: str, titulo: str = "Batman", **campos) -> bool:
    from zascarr.core.identidad_descarga import ObjetivoDeDeseo, es_seguro
    return es_seguro(nombre, ObjetivoDeDeseo(titulo=titulo, **campos))


@pytest.mark.parametrize("numero", [None, 12])
@pytest.mark.parametrize("nombre", SEGUROS)
def test_candidato_seguro(nombre, numero):
    assert _seguro(nombre, numero=numero, volumen=1)


@pytest.mark.parametrize("numero", [None, 12, 1])
@pytest.mark.parametrize("nombre", DUDOSOS)
def test_candidato_dudoso(nombre, numero):
    assert not _seguro(nombre, numero=numero, volumen=1)


def test_el_numero_tiene_que_ser_el_pedido():
    assert not _seguro("Batman 013.cbz", numero=12)


def test_un_volumen_desconocido_no_descarta_y_uno_igual_vale():
    assert _seguro("Batman Vol 2 012.cbz", numero=12)
    assert _seguro("Batman Vol 2 012.cbz", numero=12, volumen=2)
    assert _seguro("Batman v2016 012.cbz", numero=12, volumen=1)      # un año no es un volumen


def test_alias_confirmado_es_seguro():
    from zascarr.core.matcher import normalize_title
    alias = frozenset({normalize_title("La Patrulla-X")})
    assert _seguro("La Patrulla-X 012.cbz", titulo="X-Men", alias=alias, numero=12)
    assert not _seguro("La Patrulla-X 012.cbz", titulo="X-Men", numero=12)


def test_anual_vale_para_la_serie_de_anuales():
    assert _seguro("Batman Annual 01.cbz", titulo="Batman Annual", numero=1)


@pytest.mark.parametrize(("nombre", "esperado"), [
    ("Watchmen (2019).cbz", True), ("Watchmen Integral.cbz", True), ("Watchmen 01.cbz", True),
    ("Watchmen 05.cbz", False), ("Before Watchmen.cbz", False),
])
def test_obra_autoconclusiva(nombre, esperado):
    assert _seguro(nombre, titulo="Watchmen", unica=True) is esperado


def test_un_numero_no_entero_lo_elige_la_persona():
    assert not _seguro("Batman 012.cbz", elige_persona=True)


def test_sin_serie_no_hay_nada_seguro():
    assert not _seguro("004", titulo="")


def test_causa_y_accion_de_los_motivos_nuevos():
    from zascarr.services import orchestrator as o
    from zascarr.services.causa_deseo import causa_de_motivo
    elegir = causa_de_motivo(o.MOTIVO_ELIGE_TU)
    assert o.MOTIVO_ELIGE_TU == "Hay opciones, pero ninguna coincide sin duda con lo que pediste"
    assert (elegir.tipo, elegir.etiqueta) == ("elegir", "Necesita que elijas")
    assert elegir.accion == "No se ha descargado nada. Pulsa «Buscar ahora» y elige la que quieres."
    otro = causa_de_motivo(o.MOTIVO_OTRO_NOMBRE)
    assert o.MOTIVO_OTRO_NOMBRE == "Se encontraron resultados, pero con otro nombre de serie"
    assert otro == causa_de_motivo(o.MOTIVO_NUMERO_DISTINTO)


@pytest.mark.parametrize(("titulo", "alias", "nombre", "vale"), [
    ("Zorvak", (), "Zorvak 011.cbz", True),
    ("Zorvak", ("zorvak annual",), "Zorvak Annual 011.cbz", False),      # lo dice el archivo
    ("Zorvak Annual", ("zorvak",), "Zorvak 011.cbz", False),             # lo dice la serie
])
def test_un_anual_se_descarga_pero_no_crea_el_numero(titulo, alias, nombre, vale):
    """BL-INT9 (R3): `es_seguro` los admite; para crear el número hace falta más."""
    from zascarr.core.identidad_descarga import ObjetivoDeDeseo, acredita_el_numero, es_seguro
    objetivo = ObjetivoDeDeseo(titulo=titulo, alias=frozenset(alias), numero=11)
    assert es_seguro(nombre, objetivo)
    assert acredita_el_numero(Path("/descargas") / nombre, objetivo, 2011, None) is vale
