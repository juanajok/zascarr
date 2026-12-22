# ruff: noqa: E501
"""BL-INT1 (fase test:, rojo): criterios puros de `core/interpretaciones.py`.

Especificación: `docs/design/especificacion-BL-INT1.md`. Todos los nombres son SINTÉTICOS.
"""
from __future__ import annotations

import pytest

from zascarr.core.interpretaciones import (
    K_MAXIMO,
    Copia,
    Tipo,
    huecos_de_carpeta,
    interpretar,
)

EDITORIALES = frozenset({"Panini"})  # nombre del catálogo (BL-INT2 R5: se devuelve tal cual)


def mejor(nombre: str, carpeta: str | None = None, editoriales=frozenset()):
    return interpretar(nombre, carpeta=carpeta, editoriales=editoriales)[0]


def test_etiqueta_entre_corchetes_se_conserva_y_se_clasifica():  # C1
    assert mejor("Titulo Ficticio #05 [Grupo Escaneo].cbz").copia is Copia.ESCANEO
    assert mejor("Titulo Ficticio #05 [Traducción Aficionados].cbz").copia is Copia.TRADUCCION_AFICIONADOS
    assert mejor("Titulo Ficticio #05.cbz").copia is Copia.SIN_ETIQUETA
    assert mejor("Titulo Ficticio #05 [Grupo Escaneo].cbz").numero == "5"


def test_tomo_con_rango_es_recopilatorio_sin_numero():  # C6
    i = mejor("Obra Inventada Volumen 1 (01-07).cbz")
    assert i.tipo is Tipo.RECOPILATORIO
    assert i.numero is None and i.rango == (1, 7) and i.volumen == 1
    assert i.titulo == "Obra Inventada"


@pytest.mark.parametrize("rango", ["(07-01)", "(01-150)", "(03-03)"])
def test_rango_invalido_es_ilegible(rango):  # C7
    assert mejor(f"Obra Inventada Volumen 1 {rango}.cbz").tipo is Tipo.ILEGIBLE


def test_sin_numero_se_distingue_de_ilegible():  # C9
    assert mejor("Novela Grafica Inventada.cbz").tipo is Tipo.SIN_NUMERO


def test_empate_de_lecturas_numericas_es_ilegible():  # C10
    assert mejor("Obra Rara 12 34.cbz").tipo is Tipo.ILEGIBLE


def test_carpeta_no_crea_numero():  # C11
    i = mejor("Obra Unica Inventada.cbz", carpeta="Obra Unica Inventada 07 (Panini)",
              editoriales=EDITORIALES)
    assert i.numero is None
    assert i.edicion == "Panini"


def test_hueco_se_informa_y_no_se_rellena():  # C12
    nombres = [f"Serie Falsa #{n:02d}.cbz" for n in range(1, 16) if n != 11]
    interps = [mejor(n, carpeta="Serie Falsa") for n in nombres]
    assert huecos_de_carpeta(interps) == [11]
    assert len(interps) == 14  # nada se añade


def test_hueco_no_se_informa_en_carpeta_pequena_o_dispersa():  # R4
    poco = [mejor(f"Serie Falsa #{n:02d}.cbz") for n in (1, 2, 4)]
    assert huecos_de_carpeta(poco) == []
    dispersa = [mejor(f"Serie Falsa #{n:02d}.cbz") for n in (1, 10, 20, 30, 40)]
    assert huecos_de_carpeta(dispersa) == []


def test_maximo_k_interpretaciones_orden_determinista():  # C14
    r1 = interpretar("Obra Rara 12 34 56 78.cbz")
    r2 = interpretar("Obra Rara 12 34 56 78.cbz")
    assert 1 <= len(r1) <= K_MAXIMO == 3
    assert r1 == r2
    assert [i.puntuacion for i in r1] == sorted((i.puntuacion for i in r1), reverse=True)


def test_orden_no_acepta_aplicar():  # C16
    from zascarr.cli.interpretar import construir_parser
    with pytest.raises(SystemExit):
        construir_parser().parse_args(["--banco", "x.json", "--aplicar"])


def test_detalle_una_linea_por_archivo_sin_nombres():  # --detalle (aprobado por el PO, sin cambiar la spec)
    from types import SimpleNamespace
    from uuid import uuid4

    from zascarr.cli.interpretar import construir_parser, lineas_de_detalle
    from zascarr.core.interpretaciones import V, Veredicto

    i = mejor("Titulo Ficticio #05.cbz")
    res = SimpleNamespace(series_id=uuid4())
    lineas = lineas_de_detalle([Veredicto("Titulo Ficticio #05.cbz", V.CANDIDATA, i, resultado=res)])
    assert len(lineas) == 1 and lineas[0].startswith("  1 candidata")
    assert "Titulo" not in lineas[0] and ".cbz" not in lineas[0]
    assert construir_parser().parse_args(["--banco", "x.json", "--detalle"]).detalle is True
