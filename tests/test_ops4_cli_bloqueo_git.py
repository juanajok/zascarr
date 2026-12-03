"""Bloqueo transitorio de Git en la CLI privilegiada de OPS4."""

from __future__ import annotations

import contextlib
import io
import json
from unittest.mock import Mock, patch

import pytest

from deploy.ops import zascarr_migrar_ops4 as cli


@pytest.mark.parametrize("args", [["--seco"], ["--si"], ["--manifiesto"],
                                  ["--recuperar", "id-invalido"]])
@pytest.mark.parametrize("sha", ["", "a" * 40])
def test_modos_git_rechazan_antes_de_cualquier_efecto(args: list[str], sha: str, tmp_path) -> None:
    prohibidas = Mock(side_effect=AssertionError("se invocó una operación bloqueada"))
    salida = io.StringIO()
    entorno = {"ZASCARR_REPO": str(tmp_path), "ZASCARR_OPS4_DIR": str(tmp_path / "ops4"),
               "ZASCARR_SHA_ORIGEN": sha}
    with contextlib.redirect_stdout(salida):
        codigo = cli.main(
            args, geteuid=lambda: 0, entorno=entorno, sha_fn=prohibidas,
            limpio_fn=prohibidas, snapshot_fn=prohibidas, admitir_fn=prohibidas,
            preparar_fn=prohibidas, ejecutar_fn=prohibidas, origen_fn=prohibidas,
            tomar_ops_fn=prohibidas, marcador_fn=prohibidas,
        )
    assert codigo == 70
    assert json.loads(salida.getvalue()) == {
        "version": 1, "codigo": 70, "resultado": "rechazado",
        "motivo": "git_no_acreditado", "fase": None, "id": None, "identidad": None,
    }
    prohibidas.assert_not_called()
    assert list(tmp_path.iterdir()) == []


def test_origen_y_archivar_no_invocan_git(tmp_path) -> None:
    entorno = {"ZASCARR_REPO": str(tmp_path), "ZASCARR_OPS4_DIR": str(tmp_path / "ops4")}
    with patch.object(cli, "_git", side_effect=AssertionError("Git invocado")):
        for args, esperado in ((["--origen"], 0), (["--archivar", "--id", "a" * 32], 70)):
            salida = io.StringIO()
            with contextlib.redirect_stdout(salida):
                codigo = cli.main(args, geteuid=lambda: 0, entorno=entorno,
                                  origen_fn=lambda: "f" * 64)
            assert codigo == esperado
