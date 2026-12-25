# ruff: noqa: E501
"""BL-INT5 §3.6: propiedades metamórficas (C17–C24)."""
from __future__ import annotations

import pytest

from tests import _corpus_parser as cp

DEFECTO = pytest.mark.xfail(strict=True, raises=AssertionError, reason="BL-INT5 defecto conocido")
BASES_NUMERADAS = ["Zorvak Quendel #7.cbz", "Catwoman #3.cbz", "X-Men #38.cbr", "Serie #5.cbz"]


def _identidad(nombre: str, carpeta: str | None = None) -> dict:
    o = cp.ejecutar({"nombre": nombre, "carpeta": carpeta})
    p = o["parseo"]
    return {"titulo": p["titulo"], "numero": p["numero"], "volumen": p["volumen"],
            "tipo": o["piloto"]["tipo"], "numero_piloto": o["piloto"]["numero"]}


@pytest.mark.parametrize("base", BASES_NUMERADAS)
def test_metamorfica_ceros_a_la_izquierda(base):
    nuevo, _ = cp.m1_ceros(base)
    assert nuevo != base
    assert _identidad(nuevo) == _identidad(base)


@pytest.mark.parametrize("base", BASES_NUMERADAS)
@pytest.mark.parametrize("ext", [".cbz", ".cbr", ".pdf", ".epub"])
def test_metamorfica_extension(base, ext):
    nuevo, _ = cp.m2_extension(base, ext=ext) if base.endswith((".cbz", ".cbr")) else (base, None)
    assert _identidad(nuevo) == _identidad(base)


@DEFECTO
def test_metamorfica_orden_de_etiquetas_defecto_conocido():
    base = "Serie 5 [Traducción aficionados] [Grupo].cbz"
    nuevo, _ = cp.m3_orden_de_etiquetas(base)
    assert nuevo == "Serie 5 [Grupo] [Traducción aficionados].cbz"
    assert cp.ejecutar({"nombre": nuevo})["piloto"]["copia"] == cp.ejecutar({"nombre": base})["piloto"]["copia"]


@pytest.mark.parametrize("base", BASES_NUMERADAS)
def test_metamorfica_digital(base):
    nuevo, _ = cp.m4_digital(base)
    assert "(Digital)" in nuevo
    assert _identidad(nuevo) == _identidad(base)


@DEFECTO
def test_metamorfica_de_of_defecto_conocido():
    base = "Serie 3 de 12.cbz"
    nuevo, _ = cp.m6_de_of(base)
    a, b = cp.ejecutar({"nombre": base}), cp.ejecutar({"nombre": nuevo})
    assert (a["parseo"]["numero"], a["parseo"]["total"]) == (b["parseo"]["numero"], b["parseo"]["total"])


def test_metamorfica_orden_de_procesamiento():
    catalogo = {"series": [{"titulo": "Zorvak Quendel", "editorial": None}], "editoriales": []}
    nombres = [f"Zorvak Quendel #{n:02d}.cbz" for n in range(1, 7)] + [
        "Zorvak Quendel #05 [Grupo Escaneo].cbz", "Zorvak Quendel #05 [Otro Grupo].cbz",
        "Zorvak Quendel #03 [Traducción aficionados].cbz", "Zorvak Quendel Vol 1 (01-07).cbz"]
    decidir, publisher_de = cp._decidir_con(catalogo)
    from zascarr.core.interpretaciones import evaluar

    def veredictos(orden):
        return {v.nombre: v.veredicto for v in evaluar(orden, carpeta="Zorvak Quendel", decidir=decidir,
                                                       publisher_de=publisher_de)}
    esperado = veredictos(nombres)
    for orden in cp.permutaciones_de_carpeta(nombres):
        assert veredictos(orden) == esperado


def test_metamorfica_carpeta_superior_con_editorial():
    catalogo = {"series": [{"titulo": "Zorvak Quendel", "editorial": "Editorial Original"}],
                "editoriales": ["Panini Comics", "Editorial Original"]}
    base = {"nombre": "Zorvak Quendel 03.cbz", "carpeta": "Zorvak Quendel", "catalogo": catalogo}
    assert cp.ejecutar(base)["piloto"]["veredicto"] == "candidata"
    nombre, carpeta = cp.m8_carpeta_superior(base["nombre"], base["carpeta"])
    nuevo = {**base, "nombre": nombre, "carpeta": carpeta}
    assert carpeta == "Raiz (Panini)/Zorvak Quendel"
    assert cp.ejecutar(nuevo)["piloto"]["veredicto"] == "edicion_por_confirmar"


def test_metamorficas_pendientes_estan_declaradas_y_sin_ejecutar():
    assert set(cp.PENDIENTES) == {"M5", "M9"}
    assert not set(cp.PENDIENTES) & set(cp.TRANSFORMACIONES)
    assert set(cp.TRANSFORMACIONES) == {"M1", "M2", "M3", "M4", "M6", "M8"}
