# ruff: noqa: E501
"""BL-UX3 R2: cuándo una tradición está «clara» y puede llegar preseleccionada. Contrato: `docs/design/especificacion-BL-UX3.md`."""
from __future__ import annotations

import pytest

from zascarr.services.tradicion_clara import tradicion_clara

EXPLICITA, TRANSFORMADA, POR_DEFECTO, DESCONOCIDA = "explicita", "transformada", "por_defecto", "desconocida"


@pytest.mark.parametrize(("sugerida", "procedencia", "carpeta", "esperado"), [
    ("american", EXPLICITA, ["american", "british"], ("american", "fuente")),   # fuente explícita, carpeta ambigua pero la incluye
    ("american", EXPLICITA, ["american"], ("american", "ambas")),
    ("american", EXPLICITA, [], ("american", "fuente")),
    (None, None, ["manga"], ("manga", "carpeta")),
    ("american", POR_DEFECTO, ["manga"], ("manga", "carpeta")),
    ("manga", TRANSFORMADA, ["manga"], ("manga", "carpeta")),
])
def test_tradicion_clara_se_aplica_y_dice_por_que(sugerida, procedencia, carpeta, esperado):
    clara = tradicion_clara(sugerida, procedencia, carpeta)
    assert clara is not None and (clara.valor, clara.motivo) == esperado


@pytest.mark.parametrize(("sugerida", "procedencia", "carpeta"), [
    ("manga", EXPLICITA, ["american"]),            # la carpeta contradice a la fuente
    ("american", POR_DEFECTO, ["american", "british"]),   # carpeta ambigua y fuente no explícita
    ("american", POR_DEFECTO, []),
    ("american", TRANSFORMADA, []),
    ("american", DESCONOCIDA, []),
    (None, None, []),
    (None, None, ["american", "british"]),
])
def test_tradicion_no_clara_se_sigue_eligiendo(sugerida, procedencia, carpeta):
    assert tradicion_clara(sugerida, procedencia, carpeta) is None
