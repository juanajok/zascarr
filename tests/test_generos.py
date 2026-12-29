"""U43: etiquetas y alias de género para la ficha y el filtro."""
from __future__ import annotations

from types import SimpleNamespace

from zascarr.core.generos import (
    etiqueta_genero,
    etiquetas_de_generos,
    patrones_de_genero,
)


def test_etiqueta_prioriza_name_es_y_traduce_alias_conocidos():
    assert etiqueta_genero("sci_fi", "Ciencia ficción") == "Ciencia ficción"
    assert etiqueta_genero("Sci-Fi") == "Ciencia ficción"
    assert etiqueta_genero("sci_fi") == "Ciencia ficción"
    assert etiqueta_genero("horror", "Terror") == "Terror"
    assert etiqueta_genero("horror") == "Terror"
    assert etiqueta_genero("Action") == "Acción"
    assert etiqueta_genero("Psychological") == "Psicológico"
    assert etiqueta_genero("Mystery") == "Misterio"


def test_un_nombre_desconocido_no_se_inventa():
    assert etiqueta_genero("CVDB45955") == "CVDB45955"
    assert etiqueta_genero("  ") == ""
    assert etiqueta_genero(None) == ""


def test_las_etiquetas_de_una_serie_se_deduplican_sin_cambiar_el_orden():
    generos = [
        SimpleNamespace(name="Sci-Fi", name_es=None),
        SimpleNamespace(name="sci_fi", name_es="Ciencia ficción"),
        SimpleNamespace(name="horror", name_es="Terror"),
        SimpleNamespace(name="Action", name_es=None),
    ]
    assert etiquetas_de_generos(generos) == "Ciencia ficción, Terror, Acción"


def test_los_patrones_incluyen_la_etiqueta_espaniola_y_los_alias_de_la_fuente():
    ciencia = set(patrones_de_genero("Ciencia ficción"))
    assert "ciencia ficcion" in ciencia
    assert "sci fi" in ciencia
    assert "science fiction" in ciencia

    terror = set(patrones_de_genero("Terror"))
    assert {"terror", "horror"} <= terror

    assert "mystery" in set(patrones_de_genero("Misterio"))
    assert set(patrones_de_genero("CVDB45955")) == {"cvdb45955"}
    assert patrones_de_genero("") == ()
