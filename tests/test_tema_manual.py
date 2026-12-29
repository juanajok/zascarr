"""Comportamiento del selector de tema en un DOM aislado de Node."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


def test_selector_tema_con_node():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node no disponible")
    raiz = Path(__file__).resolve().parents[1]
    subprocess.run([node, "--test", "tests/test_tema_manual.cjs"], cwd=raiz, check=True)


def test_el_selector_de_tema_tiene_etiqueta_visible():
    """U42: «Tema» se ve; no basta con que exista para lectores de pantalla."""
    raiz = Path(__file__).resolve().parents[1]
    html = (raiz / "src" / "zascarr" / "web" / "templates" / "_selector_tema.html").read_text(
        encoding="utf-8")
    assert '<label for="tema-{{ tema_id }}">Tema</label>' in html
    assert '<label class="sr" for="tema-{{ tema_id }}">Tema</label>' not in html
