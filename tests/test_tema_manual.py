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
