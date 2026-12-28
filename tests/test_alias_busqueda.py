"""BL-ALIAS1: el orden y el tope de los alias que se consultan (puro, sin BD)."""
from __future__ import annotations

from zascarr.services.alias_busqueda import MAX_ALIAS_POR_SERIE, alias_para_consulta


def test_prioriza_locales_y_limita_a_tres():
    locales = ("patrulla x", "x-men patrulla")
    importados = ("uncanny x men", "all new all different x men")

    assert alias_para_consulta("X-Men", locales, importados) == (
        "patrulla x", "x men patrulla", "uncanny x men")


def test_no_consulta_el_titulo_ni_repite_patrones():
    assert alias_para_consulta(
        "X-Men", ("x-men", "patrulla x", "patrulla x"), ("patrulla x",)
    ) == ("patrulla x",)


def test_sin_locales_pasa_a_los_importados():
    assert alias_para_consulta("X-Men", (), ("uncanny x men",)) == (
        "uncanny x men",
    )
    assert MAX_ALIAS_POR_SERIE == 3
