# ruff: noqa: E501
"""BL-IA08b E4-1: comprobador puro de compatibilidad numérica (especificación §10–§11)."""
from __future__ import annotations

import ast
import dataclasses
from pathlib import Path

import pytest

from zascarr.core.compatibilidad_numerica import (
    Compatibilidad as C,
)
from zascarr.core.compatibilidad_numerica import (
    Evidencia,
    FuncionNumero,
    NumeroDeArchivo,
    TipoEvidencia,
    comprobar,
    comprobar_numeros,
)

E = FuncionNumero.ENTREGA
AMB = "gcd:1"


def ev(tipo, fuente="gcd", ambito=AMB, **kw):
    return Evidencia(tipo=tipo, fuente=fuente, ambito=ambito, **kw)


def cantidad(n, **kw):
    return ev(TipoEvidencia.CANTIDAD, cantidad=n, **kw)


def parcial(nums, **kw):
    return ev(TipoEvidencia.PARCIAL, numeros=tuple(nums), **kw)


def exhaustiva(nums, **kw):
    return ev(TipoEvidencia.EXHAUSTIVA, numeros=tuple(nums), **kw)


def extremos(a, b, limites=False, **kw):
    return ev(TipoEvidencia.EXTREMOS, minimo=a, maximo=b, limites_editoriales=limites, **kw)


def r(numero, evidencias, funcion=E):
    return comprobar(numero, funcion, evidencias, ambito=AMB)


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
    res = comprobar_numeros([NumeroDeArchivo("21", FuncionNumero.POSICION_LECTURA), NumeroDeArchivo("7", E)],
                            [exhaustiva(DOCE)], ambito=AMB)
    assert [x.compatibilidad for x in res] == [C.INDETERMINADA, C.COMPATIBLE]
    assert [x.numero for x in res] == ["21", "7"] and res[0].fundamento == "funcion_no_confirmada"
    inverso = comprobar_numeros([NumeroDeArchivo("21", E), NumeroDeArchivo("21", FuncionNumero.POSICION_LECTURA)],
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
                              "sin_evidencia_suficiente"}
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
