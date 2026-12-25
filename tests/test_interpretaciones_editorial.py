# ruff: noqa: E501
"""BL-INT2 (fase test:, rojo): reconocimiento de la editorial por prefijo de palabras.

Especificación: `docs/design/especificacion-BL-INT2.md`. Todos los nombres son SINTÉTICOS.
"""
from __future__ import annotations

from uuid import UUID

from tests._banco_interpretaciones import (
    N_TRAMPAS,
    generar_banco_editorial,
    medir_editorial,
)
from zascarr.core.interpretaciones import Origen, Rol, V, evaluar, interpretar
from zascarr.core.matcher import MatchResult, MatchStatus

CAT = frozenset({"Panini Comics", "Planeta DeAgostini", "Zaltec Comics", "Norvak Ediciones", "Norvak Italia",
                 "DC Comics", "Marvel", "Marvel Comics", "Grupo Norte", "2005 Press"})
SERIE, ISSUE = UUID(int=1), UUID(int=2)


def mejor(nombre="Titulo Ficticio 03.cbz", carpeta=None, editoriales=CAT):
    return interpretar(nombre, carpeta=carpeta, editoriales=editoriales)[0]


def edicion(carpeta, nombre="Titulo Ficticio 03.cbz", editoriales=CAT):
    return mejor(nombre, carpeta, editoriales).edicion


def test_editorial_exacta_sin_cambios():  # C1
    assert edicion("Titulo Ficticio (DC Comics)") == "DC Comics"
    assert edicion("Titulo Ficticio (Planeta DeAgostini)") == "Planeta DeAgostini"


def test_editorial_prefijo_de_palabras():  # C2
    assert edicion("Titulo Ficticio (Panini)") == "Panini Comics"
    assert edicion("Titulo Ficticio (Planeta)") == "Planeta DeAgostini"


def test_editorial_palabra_incompleta_no_casa():  # C3
    assert edicion("Titulo Ficticio (Plan)") is None
    assert edicion("Titulo Ficticio (Pani)") is None


def test_editorial_no_prefijo_no_casa():  # C4
    assert edicion("Titulo Ficticio (Comics)") is None
    assert edicion("Titulo Ficticio (DeAgostini)") is None


def test_editorial_prefijo_ambiguo_deja_el_parentesis_sin_resolver():  # C5
    assert edicion("Titulo Ficticio (Norvak)") is None
    assert edicion("Titulo Ficticio (Zaltec) (Norvak)") == "Zaltec Comics"  # sigue con el anterior (R3/R6)
    assert edicion("Titulo Ficticio (Norvak) (Zaltec)") == "Zaltec Comics"


def test_editorial_exacta_gana_al_prefijo():  # C6
    assert edicion("Titulo Ficticio (Marvel)") == "Marvel"  # hay «Marvel» y «Marvel Comics»
    assert edicion("Titulo Ficticio (Marvel Comics)") == "Marvel Comics"


def test_editorial_anio_no_es_editorial():  # C7
    assert edicion("Titulo Ficticio (2005)") is None  # «2005 Press» existe: un año no es editorial
    assert edicion("Titulo Ficticio (1)") is None


def test_editorial_sigla_corta():  # C8
    assert edicion("Titulo Ficticio (DC)") == "DC Comics"


def test_editorial_fragmento_guarda_nombre_canonico():  # C9
    i = mejor(carpeta="Titulo Ficticio (Panini)")
    fr = [f for f in i.fragmentos if f.rol is Rol.EDICION]
    assert len(fr) == 1 and fr[0].texto == "Panini Comics" and fr[0].origen is Origen.CARPETA
    assert i.edicion == "Panini Comics"
    assert edicion("Titulo Ficticio (planeta deagostini)") == "Planeta DeAgostini"  # exacta, otra capitalización


def _ev(carpeta, publisher):
    return evaluar(["Titulo Ficticio 03.cbz"], carpeta=carpeta,
                   decidir=lambda _n, _i: MatchResult(MatchStatus.DIRECT, SERIE, ISSUE, 1.0),
                   publisher_de=lambda _sid: publisher, editoriales=CAT)[0]


def test_editorial_corta_misma_casa_no_frena():  # C10
    assert _ev("Titulo Ficticio (Panini)", "Panini Comics").veredicto is V.CANDIDATA


def test_editorial_corta_otra_casa_frena():  # C11
    v = _ev("Titulo Ficticio (Panini)", "Editorial Original")
    assert v.veredicto is V.EDICION_SIN_SERIE_PROPIA and v.destino is None


def test_editorial_mas_larga_no_casa():  # C12
    assert edicion("Titulo Ficticio (Panini Comics España)") is None


def test_editorial_orden_de_fuentes():  # C13
    i = mejor("Titulo Ficticio 03 (Panini).cbz", "Titulo Ficticio (Zaltec)")
    assert i.edicion == "Zaltec Comics"  # la carpeta inmediata gana al nombre
    i = mejor("Titulo Ficticio 03 (Marvel).cbz", "Titulo Ficticio (Zaltec)")
    assert i.edicion == "Zaltec Comics"  # una exacta posterior no gana a un prefijo anterior


def test_editorial_ambigua_sigue_con_la_siguiente_fuente():  # C13
    i = mejor("Titulo Ficticio 03.cbz", "Raiz (Planeta)/Titulo Ficticio (Norvak)")
    assert i.edicion == "Planeta DeAgostini"
    assert [f.origen for f in i.fragmentos if f.rol is Rol.EDICION] == [Origen.CARPETA_SUPERIOR]
    i = mejor("Titulo Ficticio 03 (Panini).cbz", "Titulo Ficticio (Norvak)")
    assert i.edicion == "Panini Comics"
    assert [f.origen for f in i.fragmentos if f.rol is Rol.EDICION] == [Origen.NOMBRE]


def test_banco_editorial_corta_cero_candidatas_equivocadas():  # C14a
    assert medir_editorial(generar_banco_editorial(semilla=7))["candidata_equivocada"] == 0


def test_banco_editorial_corta_falsos_frenos_aparte():  # C14b
    m = medir_editorial(generar_banco_editorial(semilla=7))
    assert m["falsos_frenos"] == m["falsos_frenos_trampa"] == N_TRAMPAS  # solo las trampas declaradas
    assert m["veredicto_exacto"] == m["total"] - N_TRAMPAS


def test_editorial_colision_tras_normalizar_no_depende_del_orden():  # C15
    for cat in (("Edición Sur", "Edicion Sur"), ("Edicion Sur", "Edición Sur")):
        assert edicion("Titulo Ficticio (Edicion Sur)", editoriales=cat) is None
        assert edicion("Titulo Ficticio (Edicion Sur) (Panini)", editoriales=(*cat, "Panini Comics")) == "Panini Comics"
    assert edicion("Titulo Ficticio (Edicion Sur)", editoriales=("Edición Sur",)) == "Edición Sur"
    assert edicion("Titulo Ficticio (Panini)", editoriales=("Panini Comics", "Panini Comics")) == "Panini Comics"
