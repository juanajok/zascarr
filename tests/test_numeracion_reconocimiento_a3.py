# ruff: noqa: E501
"""BL-INT7a.3 (H-11): «de M» sin primer número solo es un total entre paréntesis, y nunca si M es un año.

Contrato: `docs/design/especificacion-BL-INT7a3.md`, §4. Nombres sintéticos.
"""
from __future__ import annotations

import pytest

from zascarr.core.numeracion import observar_numeracion
from zascarr.core.numeracion_resuelta import resolver_numeracion
from zascarr.core.numeracion_sombra import clasificar_acuerdo


def vistas(nombre: str) -> list[tuple[str, str, str]]:
    return [(e.literal, e.funcion_candidata, e.regla) for e in observar_numeracion(nombre).expresiones if any(c.isdigit() for c in e.literal)]


def entrega(nombre: str):
    e = observar_numeracion(nombre).entrega
    return e and (e.literal, e.detalle["parte"], e.detalle["total"])


@pytest.mark.parametrize("nombre", ["Zorvak 70 The Spirit of 2000", "Zorvak 70 La sombra de 2000"])
def test_a3_de_anio_en_titulo_es_anio(nombre):  # C-A3-01
    assert entrega(nombre) is None
    assert vistas(nombre) == [("70", "descartado", "P-TITULO"), ("2000", "anio", "P1-SUELTO")]


@pytest.mark.parametrize("nombre, numero, esperada", [
    ("Zorvak 01 (de 05)", "01", ("de 05", None, 5)), ("Zorvak #1(de2)", "1", ("de2", None, 2)), ("Zorvak 01 [de 05]", "01", ("de 05", None, 5)),
    ("Zorvak 01 ( of 5)", "01", ("of 5", None, 5)), ("Zorvak (de 12)", None, ("de 12", None, 12))])
def test_a3_total_entre_parentesis_se_conserva(nombre, numero, esperada):  # C-A3-02
    assert entrega(nombre) == esperada and observar_numeracion(nombre).numero_escrito == numero


@pytest.mark.parametrize("nombre, esperada", [
    ("Zorvak 3 of 12", ("3 of 12", 3, 12)), ("Zorvak #606 (2de4)", ("2de4", 2, 4)), ("Zorvak Tomo 3 de 5", ("3 de 5", 3, 5)),
    ("Zorvak 3 de 2000", ("3 de 2000", 3, 2000))])
def test_a3_con_primer_numero_no_cambia(nombre, esperada):  # C-A3-03
    assert entrega(nombre) == esperada


@pytest.mark.parametrize("nombre, anio", [("Zorvak (de 2000)", "2000"), ("Zorvak #5 (de 1998)", "1998"), ("Zorvak [of 2099]", "2099")])
def test_a3_un_anio_nunca_es_total_sin_primer_numero(nombre, anio):  # C-A3-04
    assert entrega(nombre) is None and (anio, "anio", "P1-PAR") in vistas(nombre)


@pytest.mark.parametrize("nombre, cifra", [
    ("Zorvak de 6", "6"), ("Zorvak 70 La noche de 12", "12"), ("Zorvak #5 La noche de 12", "12"), ("Zorvak (La noche de 12)", "12"),
    ("Zorvak of 1899", "1899")])
def test_a3_cifra_que_no_es_anio_queda_sin_atribuir(nombre, cifra):  # C-A3-05, Q-16
    o = observar_numeracion(nombre)
    e, = [x for x in o.expresiones if x.literal == cifra]
    assert (e.funcion_candidata, e.estado, e.regla) == ("candidato", "sin_atribuir", "CAND-DE-M")
    assert o.entrega is None and o.numero_escrito in (None, "5")


@pytest.mark.parametrize("nombre", ["Zorvak La noche de 12 #5", "Zorvak La noche de 12 05"])
def test_a3_no_desplaza_al_numero_escrito(nombre):  # C-A3-06
    r = resolver_numeracion(nombre)
    assert observar_numeracion(nombre).base == 5 and r.resolucion == "unica" and r.principal.literal in ("5", "05")


def test_a3_anio_del_titulo_antes_del_numero():  # C-A3-07
    o = observar_numeracion("Zorvak La sombra de 2000 #5")
    assert o.base == 5 and [(e.literal, e.detalle["motivo"]) for e in o.descartados] == [("2000", "anio-en-titulo")]


def test_a3_7b_no_elige_el_anio_ni_pierde_numeros():  # C-A3-08
    r = resolver_numeracion("Zorvak 70 The Spirit of 2000")
    assert clasificar_acuerdo(r) == "C-anio" and r.principal is None and "70" in [x.literal for x in r.lecturas]
    s = resolver_numeracion("Zorvak de 6")
    assert s.principal is None and "6" in {x.literal for x in s.alternativas}
