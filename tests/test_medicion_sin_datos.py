"""El repositorio es público: `scripts/medicion` no versiona datos de la biblioteca de nadie.

Las muestras (`*.csv`) y las etiquetas escritas a mano (`etiquetas.py`) llevan rutas y títulos reales; se generan y se
quedan en la máquina de quien mide."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]


def test_medicion_no_versiona_muestras_ni_etiquetas():
    r = subprocess.run(["git", "ls-files", "scripts/medicion"], cwd=RAIZ, capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip("sin repositorio git")
    datos = [f for f in r.stdout.split() if f.endswith((".csv", ".tsv")) or f.endswith("/etiquetas.py")]
    assert not datos, datos
