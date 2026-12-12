# ruff: noqa: E501
"""BL-INT3, enmienda de la línea resumen de la consola (fase test:, rojo). Datos SINTÉTICOS.

Especificación: `docs/design/especificacion-BL-INT3.md` §3b.
"""
from __future__ import annotations

from uuid import UUID

from zascarr.cli.interpretar import lineas_de_detalle, lineas_de_resumen
from zascarr.core.interpretaciones import evaluar, informe_agregado, texto_de
from zascarr.core.matcher import MatchResult, MatchStatus

CAT = frozenset({"Panini Comics", "Editorial Original"})
SERIE, ISSUE = UUID(int=1), UUID(int=2)


def _por_confirmar(n=3):
    return evaluar([f"Titulo Ficticio {i:02d}.cbz" for i in range(1, n + 1)], carpeta="Raiz (Panini)/Titulo Ficticio",
                   decidir=lambda _n, _i: MatchResult(MatchStatus.DIRECT, SERIE, ISSUE, 1.0),
                   publisher_de=lambda _sid: "Editorial Original", editoriales=CAT)


def test_resumen_edicion_por_confirmar_linea_completa():  # C17
    agg = informe_agregado(_por_confirmar(3))
    assert lineas_de_resumen(agg) == ["     3  La carpeta superior menciona una editorial. Falta confirmar la edición."]


def test_resumen_de_los_demas_veredictos_sin_cambios():  # C18
    agg = {"total": 5, "candidata": 2, "edicion_sin_serie_propia": 1, "recopilatorio": 2}
    assert lineas_de_resumen(agg) == [
        "     2  Se puede organizar como el número",
        "     1  Esta edición",
        "     2  Tomo que reúne los números",
    ]


def test_texto_por_archivo_con_editorial_escrita_y_detalle_sin_nombres():  # C19
    vs = _por_confirmar(2)
    assert texto_de(vs[0]) == "La carpeta superior menciona Panini. Falta confirmar la edición de este archivo."
    detalle = " ".join(lineas_de_detalle(vs)).lower()
    for ajeno in ("panini", "titulo", ".cbz", "carpeta superior", "falta confirmar"):
        assert ajeno not in detalle
