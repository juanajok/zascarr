"""U32: el contador de selección de Deseados usa los deseos disponibles."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


def test_el_contador_usa_los_deseos_disponibles():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node no disponible")
    raiz = Path(__file__).resolve().parents[1]
    subprocess.run([node, "--test", "tests/test_wishlist_contador.cjs"], cwd=raiz, check=True)
