"""BL-PURGA1: ningún borrado con tope vuelve a escribirse como `IN (SELECT … SKIP LOCKED)`.

Lee el código, sin base de datos: con `IN`, Postgres puede repetir la subconsulta y saltarse el LIMIT.
"""
from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path

FUENTES = Path(__file__).resolve().parents[1] / "src" / "zascarr"


def _escrituras_con_skip_locked() -> Iterator[tuple[str, str]]:
    for ruta in FUENTES.rglob("*.py"):
        for nodo in ast.walk(ast.parse(ruta.read_text(encoding="utf-8"))):
            if (isinstance(nodo, ast.Constant) and isinstance(nodo.value, str) and "SKIP LOCKED" in nodo.value
                    and re.match(r"\s*(DELETE|UPDATE)\b", nodo.value)):
                yield ruta.name, nodo.value


def test_ningun_borrado_con_skip_locked_usa_in_select():
    encontradas = list(_escrituras_con_skip_locked())
    assert len(encontradas) >= 6, "la prueba ya no encuentra las purgas: está mirando donde no es"
    malas = sorted(fichero for fichero, sql in encontradas
                   if re.search(r"\bIN\s*\(\s*SELECT\b", sql) or "= ANY(ARRAY(" not in sql)
    assert malas == []
