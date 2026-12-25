# ruff: noqa: E501
"""BL-INT5 §3.4: ningún nombre real entra en el corpus (C4, C5, C25)."""
from __future__ import annotations

import ast
from pathlib import Path

from tests import _corpus_parser as cp

VOCAB = cp.cargar_vocabulario()
CASOS = cp.cargar_corpus()["casos"]
RAIZ_TESTS = Path(__file__).parent


def _sucio(**cambios) -> dict:
    caso = {"id": "C-901", "procedencia": "sintetico", "familia": "f", "tipo": "negativo",
            "nombre": "Zorvak Quendel #3.cbz", "nota": "negativo-habitual", "correcto": {"parseo": {"numero": "3"}}}
    caso.update(cambios)
    return caso


def test_corpus_sin_nombres_reales():
    problemas = [p for c in CASOS for p in cp.palabras_fuera_de_vocabulario(c, VOCAB)]
    assert problemas == []


def test_la_prueba_estatica_detecta_nombre_real_y_ruta():
    assert cp.palabras_fuera_de_vocabulario(_sucio(), VOCAB) == []
    fuera = cp.palabras_fuera_de_vocabulario(_sucio(nombre="Batman Dostaki #3.cbz"), VOCAB)
    assert fuera == ["C-901: palabra fuera de lista «batman» en nombre"]      # nombra id y palabra, no el texto
    assert "Dostaki" not in " ".join(fuera)
    assert any("separador de ruta" in p for p in cp.palabras_fuera_de_vocabulario(_sucio(nombre="a/b #3.cbz"), VOCAB))
    assert any("raíz absoluta" in p for p in cp.palabras_fuera_de_vocabulario(_sucio(carpeta="/media/Zorvak"), VOCAB))
    assert any("raíz prohibida" in p for p in cp.palabras_fuera_de_vocabulario(_sucio(carpeta="Datos/Zorvak"), VOCAB))
    # lo permitido: títulos públicos nominales, la x pegada y los sufijos de una letra
    for nombre in ("X-Men #38b.cbr", "Catwoman #7.cbz", "2002-15-XXX601xZorvak Quendel.cbz", "Serie 5 [Grupo].cbz"):
        assert cp.palabras_fuera_de_vocabulario(_sucio(nombre=nombre), VOCAB) == []


def test_el_vocabulario_no_contiene_raices_de_la_biblioteca_real():
    todas = set(VOCAB["estructurales"]) | set(VOCAB["titulos_publicos"])
    assert not (todas & cp.RAICES_PROHIBIDAS)


def test_corpus_no_depende_de_matcher_ni_de_bd():
    prohibidos = ("zascarr.core.matcher", "zascarr.services", "zascarr.db", "sqlalchemy")
    for fichero in ("_corpus_parser.py", "test_corpus_parser.py", "test_corpus_anonimizado.py",
                    "test_corpus_informe.py", "test_corpus_metamorficas.py"):
        arbol = ast.parse((RAIZ_TESTS / fichero).read_text(encoding="utf-8"))
        for nodo in ast.walk(arbol):
            modulos = ([a.name for a in nodo.names] if isinstance(nodo, ast.Import)
                       else [nodo.module or ""] if isinstance(nodo, ast.ImportFrom) else [])
            for m in modulos:
                assert not m.startswith(prohibidos), f"{fichero} importa {m}"
