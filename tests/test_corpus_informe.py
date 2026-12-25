# ruff: noqa: E501
"""BL-INT5 §3.5 y §3.7: informe de cambios y métricas (C12–C16)."""
from __future__ import annotations

import json

from tests import _corpus_parser as cp

CASOS = cp.cargar_corpus()["casos"]
POR_ID = {c["id"]: c for c in CASOS}
PRIMER_NEGATIVO = next(c for c in CASOS if c["familia"] == "numero-en-titulo" and c["tipo"] == "negativo")


def _regla(arregla: bool = True, rompe: bool = False):
    """Regla simulada «protege el número del título»: no toca el parser real."""
    def ejecutor(caso):
        obs = cp.ejecutar(caso)
        if arregla and caso["id"] == "C-001":
            obs["parseo"].update(titulo="Jamás Quendel 20 años", numero=None)
        if rompe and caso["id"] == PRIMER_NEGATIVO["id"]:
            obs["parseo"].update(numero=None)
        return obs
    return ejecutor


def test_informe_de_hoy_no_tiene_arreglos_ni_regresiones():
    inf = cp.informe_de_cambios(CASOS)
    assert inf["arreglados"] == inf["regresiones"] == inf["cambiados_sin_arreglar"] == inf["sin_acreditar_cambiados"] == 0
    assert inf["protegidos"] + inf["defectos"] + inf["sin_acreditar"] == len(CASOS)


def test_informe_cuenta_regresion_de_una_regla_simulada_con_denominador():
    inf = cp.informe_de_cambios(CASOS, _regla(arregla=True, rompe=True))
    assert inf["arreglados"] == 1 and inf["regresiones"] == 1
    tasa = inf["tasa_de_regresion"]
    assert tasa["numerador"] == 1 and tasa["denominador"] == inf["protegidos"] > 1
    assert tasa["valor"] == 1 / inf["protegidos"]


def test_informe_cuenta_defecto_arreglado_sin_regresion():
    inf = cp.informe_de_cambios(CASOS, _regla(arregla=True, rompe=False))
    assert inf["arreglados"] == 1 and inf["regresiones"] == 0
    assert inf["tasa_de_regresion"]["valor"] == 0.0


def test_informe_separa_cambiados_sin_arreglar_y_sin_acreditar():
    def ejecutor(caso):
        obs = cp.ejecutar(caso)
        if caso["id"] == "C-001":
            obs["parseo"]["titulo"] = "otra cosa"            # cambia, pero sigue mal
        if caso["id"] == "C-005":
            obs["parseo"]["numero"] = "601"                  # sin_acreditar que cambia
        return obs
    inf = cp.informe_de_cambios(CASOS, ejecutor)
    assert inf["cambiados_sin_arreglar"] == 1 and inf["sin_acreditar_cambiados"] == 1
    assert inf["regresiones"] == 0 and inf["arreglados"] == 0


def test_medir_corpus_separa_procedencias_y_familias():
    r = cp.medir_corpus(CASOS)
    assert set(r) == {"global", "por_procedencia", "por_familia"}
    nombres = {"exactitud_numero", "precision_numero", "cobertura_numero", "falsos_positivos_numero",
               "cobertura_interpretaciones", "tasa_de_regresion", "exactitud_veredicto_editorial",
               "retenciones_injustificadas", "motivos_incorrectos"}
    assert set(r["global"]) == nombres
    assert set(r["por_procedencia"]) == set(cp.PROCEDENCIAS)
    assert {c["familia"] for c in CASOS} == set(r["por_familia"])
    g, real, sint = r["global"], r["por_procedencia"]["real-anonimizado"], r["por_procedencia"]["sintetico"]
    for k in nombres:
        assert g[k]["denominador"] == real[k]["denominador"] + sint[k]["denominador"]
        assert g[k]["numerador"] == real[k]["numerador"] + sint[k]["numerador"]
    # hoy: los dos números de C-001 y C-002 que no debían existir cuentan como falsos positivos del número
    assert g["falsos_positivos_numero"]["numerador"] >= 2
    assert g["retenciones_injustificadas"]["denominador"] > 0
    assert g["exactitud_veredicto_editorial"] == {
        "numerador": 5, "denominador": 5, "valor": 1.0, "sin_casos_evaluables": False}


def test_informe_sin_denominador_y_sin_nombres_ni_rutas():
    vacio = cp.medir_corpus([])
    assert all(m["denominador"] == 0 and m["valor"] is None and m["sin_casos_evaluables"]
               for m in vacio["global"].values())
    texto = json.dumps(cp.medir_corpus(CASOS), ensure_ascii=False) + json.dumps(cp.informe_de_cambios(CASOS))
    for c in CASOS:
        assert c["nombre"] not in texto
        assert (c.get("carpeta") or "\0") not in texto
    for palabra in ("Zorvak", "Quendel", "Catwoman", ".cbz", "/"):
        assert palabra not in texto
