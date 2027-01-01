# ruff: noqa: E501
"""BL-IA08b E4-1: comprobador puro de compatibilidad numérica (especificación §10–§11)."""
from __future__ import annotations

import ast
import dataclasses
import itertools
from pathlib import Path

import pytest

from zascarr.core.compatibilidad_numerica import (
    Compatibilidad,
    Evidencia,
    FuncionNumero,
    NumeroDeArchivo,
    Sistema,
    TipoEvidencia,
    comprobar,
    comprobar_numeros,
)

C = Compatibilidad
E = FuncionNumero.ENTREGA
AMB = "gcd:1"
P = Sistema.PORTADA          # §13.3: la tabla §10.2 y las pruebas de E4-1 se leen «para el mismo sistema conocido»


def ev(tipo, fuente="gcd", ambito=AMB, sistema=P, **kw):
    return Evidencia(tipo=tipo, fuente=fuente, ambito=ambito, sistema=sistema, **kw)


def cantidad(n, **kw):
    return ev(TipoEvidencia.CANTIDAD, cantidad=n, **kw)


def parcial(nums, **kw):
    return ev(TipoEvidencia.PARCIAL, numeros=tuple(nums), **kw)


def exhaustiva(nums, **kw):
    return ev(TipoEvidencia.EXHAUSTIVA, numeros=tuple(nums), **kw)


def extremos(a, b, limites=False, **kw):
    return ev(TipoEvidencia.EXTREMOS, minimo=a, maximo=b, limites_editoriales=limites, **kw)


def r(numero, evidencias, funcion=E, sistema=P):
    return comprobar(numero, funcion, evidencias, ambito=AMB, sistema=sistema)


def n(valor, funcion=E):
    return NumeroDeArchivo(valor, funcion, P)


DOCE = [str(i) for i in range(1, 13)]

# ── §10.2: las diez filas de la tabla de decisión ─────────────────────────────────────────────

FILAS = [
    ("cantidad_12_n7", [cantidad(12)], "7", E, C.INDETERMINADA),
    ("cantidad_12_n21", [cantidad(12)], "21", E, C.INDETERMINADA),
    ("parcial_presente", [parcial(["1", "2", "4", "7"])], "7", E, C.COMPATIBLE),
    ("parcial_ausente", [parcial(["1", "2", "4", "7"])], "3", E, C.INDETERMINADA),
    ("exhaustiva_presente", [exhaustiva(DOCE)], "7", E, C.COMPATIBLE),
    ("exhaustiva_ausente", [exhaustiva(DOCE)], "21", E, C.INCOMPATIBLE),
    ("extremos_sin_limites_n7", [extremos("1", "12")], "7", E, C.INDETERMINADA),
    ("limites_editoriales_n21", [extremos("1", "12", limites=True)], "21", E, C.INCOMPATIBLE),
    ("orden_de_lectura", [exhaustiva(DOCE)], "21", FuncionNumero.POSICION_LECTURA, C.INDETERMINADA),
    ("funcion_desconocida", [exhaustiva(DOCE)], "21", FuncionNumero.DESCONOCIDA, C.INDETERMINADA),
]


@pytest.mark.parametrize(("caso", "evidencias", "numero", "funcion", "esperado"), FILAS, ids=[f[0] for f in FILAS])
def test_tabla_de_decision(caso, evidencias, numero, funcion, esperado):
    assert r(numero, evidencias, funcion).compatibilidad is esperado


def test_la_incompatibilidad_por_lista_exhaustiva_lleva_su_fundamento_y_cobertura():
    res = r("21", [exhaustiva(DOCE)])
    assert (res.fundamento, res.cobertura_completa, res.fuentes) == ("enumeracion_exhaustiva", True, ("gcd",))
    assert (res.numero, res.funcion) == ("21", E)


def test_los_limites_editoriales_dan_su_fundamento_sin_cobertura_completa():
    res = r("21", [extremos("1", "12", limites=True)])
    assert (res.fundamento, res.cobertura_completa) == ("limites_editoriales", False)


def test_extremos_dentro_del_rango_con_limites_acreditados_siguen_indeterminados():
    assert r("7", [extremos("1", "12", limites=True)]).compatibilidad is C.INDETERMINADA


# ── E4-C1…E4-C6 ──────────────────────────────────────────────────────────────────────────────

def test_presencia_en_lista_parcial_es_compatible():                               # E4-C1
    res = r("7", [parcial(["1", "2", "4", "7"])])
    assert (res.compatibilidad, res.fundamento, res.cobertura_completa) == (C.COMPATIBLE, "presencia_en_lista", False)


def test_ausencia_en_lista_parcial_es_indeterminada():                             # E4-C2
    res = r("3", [parcial(["1", "2", "4", "7"])])
    assert (res.compatibilidad, res.fundamento) == (C.INDETERMINADA, "sin_evidencia_suficiente")


def test_contradiccion_entre_fuentes_es_indeterminada_con_diagnostico():           # E4-C3
    res = r("21", [exhaustiva(DOCE, fuente="gcd"), parcial(["21"], fuente="comic_vine")])
    assert (res.compatibilidad, res.fundamento) == (C.INDETERMINADA, "evidencias_contradictorias")
    assert any(d.startswith("contradiccion:") and "gcd" in d and "comic_vine" in d for d in res.diagnostico)


def test_cantidad_igual_a_longitud_no_acredita_exhaustividad():                    # E4-C4
    res = r("21", [cantidad(6), parcial(["1", "2", "3", "4", "5", "6"])])
    assert res.compatibilidad is C.INDETERMINADA and res.cobertura_completa is False


def test_evidencia_de_otra_edicion_nunca_descarta():                               # E4-C5
    otra = exhaustiva(DOCE, ambito="gcd:99")
    res = r("21", [otra])
    assert res.compatibilidad is C.INDETERMINADA
    assert "evidencia_de_otro_ambito:1" in res.diagnostico
    assert r("7", [otra]).compatibilidad is C.INDETERMINADA                         # tampoco confirma


def test_posicion_de_lectura_y_entrega_independientes():                           # E4-C6
    res = comprobar_numeros([n("21", FuncionNumero.POSICION_LECTURA), n("7")],
                            [exhaustiva(DOCE)], ambito=AMB)
    assert [x.compatibilidad for x in res] == [C.INDETERMINADA, C.COMPATIBLE]
    assert [x.numero for x in res] == ["21", "7"] and res[0].fundamento == "funcion_no_confirmada"
    inverso = comprobar_numeros([n("21"), n("21", FuncionNumero.POSICION_LECTURA)],
                                [exhaustiva(DOCE)], ambito=AMB)
    assert [x.compatibilidad for x in inverso] == [C.INCOMPATIBLE, C.INDETERMINADA]


# ── Reglas 1–3 ────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("raro", ["0", "10.5", "12a", "12-bis", "1-3", "", "  ", "uno", "1000000", "-4"])
def test_numeros_no_canonicos_son_indeterminados(raro):
    res = r(raro, [exhaustiva(DOCE)])
    assert (res.compatibilidad, res.fundamento) == (C.INDETERMINADA, "numero_no_canonico")


def test_ceros_a_la_izquierda_y_espacios_se_normalizan():
    assert r(" 007 ", [parcial(["7"])]).compatibilidad is C.COMPATIBLE
    assert r("7", [parcial(["007"])]).compatibilidad is C.COMPATIBLE


def test_lista_exhaustiva_con_elementos_no_canonicos_no_puede_descartar():
    sucia = exhaustiva([*DOCE, "12a", "0"])
    assert r("21", [sucia]).compatibilidad is C.INDETERMINADA
    assert r("7", [sucia]).compatibilidad is C.COMPATIBLE       # la presencia sigue valiendo


def test_extremos_no_canonicos_no_descartan():
    assert r("21", [extremos("0", "12a", limites=True)]).compatibilidad is C.INDETERMINADA


def test_sin_evidencias_es_indeterminada():
    res = r("7", [])
    assert (res.compatibilidad, res.fundamento, res.fuentes) == (C.INDETERMINADA, "sin_evidencia_suficiente", ())


def test_el_resultado_solo_lleva_vocabulario_cerrado_y_valores_normalizados():
    res = r("21", [exhaustiva(DOCE, fuente="gcd")])
    assert dataclasses.is_dataclass(res)
    assert res.fundamento in {"presencia_en_lista", "enumeracion_exhaustiva", "limites_editoriales",
                              "evidencias_contradictorias", "funcion_no_confirmada", "numero_no_canonico",
                              "sin_evidencia_suficiente", "ambito_no_identificado", "sistema_no_identificado"}
    with pytest.raises(dataclasses.FrozenInstanceError):
        res.numero = "1"  # type: ignore[misc]


def test_comprobador_puro():
    fuente = Path(__file__).resolve().parents[1] / "src/zascarr/core/compatibilidad_numerica.py"
    importados = set()
    for nodo in ast.walk(ast.parse(fuente.read_text("utf-8"))):
        if isinstance(nodo, ast.Import):
            importados |= {a.name.split(".")[0] for a in nodo.names}
        elif isinstance(nodo, ast.ImportFrom):
            importados.add((nodo.module or "").split(".")[0])
    assert importados <= {"__future__", "dataclasses", "enum", "re", "collections"}


# ── E4-C7…E4-C11 (revisión de #1533) ─────────────────────────────────────────────────────────

def test_enumeracion_exhaustiva_vacia_nunca_descarta():                            # E4-C7
    vacia = r("3", [exhaustiva([])])
    assert (vacia.compatibilidad, vacia.fundamento, vacia.cobertura_completa) == (C.INDETERMINADA, "sin_evidencia_suficiente", False)
    assert r("3", [exhaustiva(["1", "2"])]).compatibilidad is C.INCOMPATIBLE
    assert r("3", [parcial([])]).compatibilidad is C.INDETERMINADA
    assert r("3", [exhaustiva([]), extremos("1", "12", limites=True)]).compatibilidad is C.INDETERMINADA


ESCENARIOS = {
    "descarte_doble": ("21", [exhaustiva(DOCE, fuente="gcd"), extremos("1", "12", limites=True, fuente="comic_vine")]),
    "compatible_doble": ("7", [exhaustiva(DOCE, fuente="gcd"), parcial(["7"], fuente="tebeosfera"), extremos("1", "12", limites=True, fuente="comic_vine")]),
    "contradiccion": ("21", [exhaustiva(DOCE, fuente="gcd"), parcial(["21"], fuente="comic_vine"), extremos("1", "12", limites=True, fuente="tebeosfera")]),
    "con_ajenas": ("7", [parcial(["7"], fuente="gcd"), exhaustiva(DOCE, ambito="otro", fuente="x"), cantidad(12, fuente="y")]),
}


@pytest.mark.parametrize("nombre", list(ESCENARIOS))
def test_permutar_las_evidencias_conserva_el_resultado(nombre):                    # E4-C8
    numero, evidencias = ESCENARIOS[nombre]
    resultados = {r(numero, list(p)) for p in itertools.permutations(evidencias)}
    assert len(resultados) == 1


def test_fuentes_coincidentes_registradas_de_forma_estable():                      # E4-C9
    res = r("21", [extremos("1", "12", limites=True, fuente="comic_vine"), exhaustiva(DOCE, fuente="gcd")])
    assert (res.fundamento, res.cobertura_completa, res.fuentes) == ("enumeracion_exhaustiva", True, ("comic_vine", "gcd"))
    sola = r("21", [extremos("1", "12", limites=True, fuente="comic_vine")])
    assert (sola.fundamento, sola.cobertura_completa, sola.fuentes) == ("limites_editoriales", False, ("comic_vine",))
    a_favor = r("7", [parcial(["7"], fuente="tebeosfera"), exhaustiva(DOCE, fuente="gcd"), parcial(["7"], fuente="gcd")])
    assert (a_favor.fundamento, a_favor.fuentes) == ("enumeracion_exhaustiva", ("gcd", "tebeosfera"))
    contra = r("21", [exhaustiva(DOCE, fuente="gcd"), parcial(["21"], fuente="tebeosfera"), parcial(["21"], fuente="comic_vine")])
    assert contra.diagnostico == ("contradiccion:gcd|comic_vine,tebeosfera",) and contra.fuentes == ()


def test_cadena_numerica_excesivamente_larga_no_provoca_excepciones():            # E4-C10
    for largo in ("9" * 5000, "1" * 5000, "1" + "0" * 5000, "1000000"):
        res = r(largo, [exhaustiva(DOCE)])
        assert (res.compatibilidad, res.fundamento) == (C.INDETERMINADA, "numero_no_canonico")
    con_ceros = r("0" * 5000 + "7", [parcial(["7"])])
    assert con_ceros.compatibilidad is C.COMPATIBLE
    assert r("999999", [parcial(["999999"])]).compatibilidad is C.COMPATIBLE
    sucia = exhaustiva([*DOCE, "9" * 5000])
    assert r("21", [sucia]).compatibilidad is C.INDETERMINADA and r("7", [sucia]).compatibilidad is C.COMPATIBLE
    assert r("21", [extremos("1", "9" * 5000, limites=True)]).compatibilidad is C.INDETERMINADA


@pytest.mark.parametrize("vacio", ["", "   ", "\t"])
def test_ambito_vacio_no_confirma_ni_descarta(vacio):                              # E4-C11
    for numero in ("7", "21"):
        res = comprobar(numero, E, [exhaustiva(DOCE, ambito=vacio)], ambito=vacio, sistema=P)
        assert (res.compatibilidad, res.fundamento) == (C.INDETERMINADA, "ambito_no_identificado")
    assert r("21", [exhaustiva(DOCE, ambito=vacio)]).compatibilidad is C.INDETERMINADA


# ── E4-C12…E4-C18: sistema de numeración (integración §13) ───────────────────────────────────

D, A = Sistema.DESCONOCIDO, Sistema.ACUMULADA


@pytest.mark.parametrize("raro", [D, None, "", "Portada", "otro", 7, ["portada"]])
def test_numero_sin_sistema_no_confirma_ni_descarta(raro):                          # E4-C12 (regla 1, S2)
    for numero in ("7", "21"):
        res = r(numero, [exhaustiva(DOCE)], sistema=raro)
        assert (res.compatibilidad, res.fundamento, res.fuentes) == (C.INDETERMINADA, "sistema_no_identificado", ())
        assert r(numero, [exhaustiva(DOCE, sistema=raro)]).fundamento == "sistema_no_identificado"     # también en la evidencia
    por_defecto = comprobar("7", E, [exhaustiva(DOCE)], ambito=AMB)
    assert por_defecto.fundamento == "sistema_no_identificado"


def test_evidencia_sin_sistema_no_cuenta():                                         # E4-C13 (reglas 2 y 4)
    for evidencia in (exhaustiva(DOCE, sistema=D), extremos("1", "12", limites=True, sistema=D), parcial(["7"], sistema=D)):
        res = r("21", [evidencia])
        assert (res.compatibilidad, res.fundamento) == (C.INDETERMINADA, "sistema_no_identificado")
    assert r("7", [parcial(["7"], sistema=D)]).compatibilidad is C.INDETERMINADA
    assert r("7", []).fundamento == "sin_evidencia_suficiente"


def test_otro_sistema_conocido_no_cuenta_y_deja_diagnostico():                      # E4-C14 (reglas 3 y 4)
    for numero in ("7", "21"):
        res = r(numero, [exhaustiva(DOCE, sistema=A)])
        assert (res.compatibilidad, res.fundamento) == (C.INDETERMINADA, "sin_evidencia_suficiente")
        assert res.diagnostico == ("evidencia_de_otro_sistema:1",)
    mezcla = r("7", [exhaustiva(DOCE), parcial(["99"], sistema=A, fuente="x")])
    assert (mezcla.compatibilidad, mezcla.fuentes, mezcla.diagnostico) == (C.COMPATIBLE, ("gcd",), ("evidencia_de_otro_sistema:1",))


@pytest.mark.parametrize("sistema", [Sistema.PORTADA, Sistema.ACUMULADA, Sistema.DE_ETAPA])
def test_mismo_sistema_conocido_conserva_la_tabla_10_2(sistema):                    # E4-C15
    assert r("7", [exhaustiva(DOCE, sistema=sistema)], sistema=sistema).compatibilidad is C.COMPATIBLE
    assert r("21", [exhaustiva(DOCE, sistema=sistema)], sistema=sistema).compatibilidad is C.INCOMPATIBLE
    varios = comprobar_numeros([NumeroDeArchivo("7", E, sistema), NumeroDeArchivo("7", E)],
                               [exhaustiva(DOCE, sistema=sistema)], ambito=AMB)
    assert [x.compatibilidad for x in varios] == [C.COMPATIBLE, C.INDETERMINADA]     # cada número usa el suyo


def test_contradiccion_solo_entre_sistemas_comparables():                           # E4-C16 (regla 5)
    res = r("21", [exhaustiva(DOCE), parcial(["21"], sistema=A, fuente="x")])
    assert (res.compatibilidad, res.fundamento) == (C.INCOMPATIBLE, "enumeracion_exhaustiva")
    assert r("21", [exhaustiva(DOCE), parcial(["21"], fuente="x")]).fundamento == "evidencias_contradictorias"


@pytest.mark.parametrize("descarta", [exhaustiva(DOCE), extremos("1", "12", limites=True)], ids=["exhaustiva", "limites"])
def test_presencia_en_evidencia_sin_sistema_impide_descartar(descarta):             # E4-C18 (regla 6, S1)
    frenado = r("21", [descarta, parcial(["021"], sistema=D, fuente="x")])
    assert (frenado.compatibilidad, frenado.fundamento, frenado.fuentes) == (C.INDETERMINADA, "sistema_no_identificado", ())
    assert r("21", [descarta, parcial(["21"], sistema=A, fuente="x")]).compatibilidad is C.INCOMPATIBLE   # otro sistema conocido
    assert r("21", [descarta, parcial(["22"], sistema=D, fuente="x")]).compatibilidad is C.INCOMPATIBLE   # no contiene el número
    assert r("21", [descarta, parcial(["21"], sistema=D, ambito="otro")]).compatibilidad is C.INCOMPATIBLE
