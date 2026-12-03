"""Bloqueo transitorio de Git en la CLI privilegiada de OPS4."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
from unittest.mock import Mock, patch

import pytest

from deploy.ops import zascarr_migrar_ops4 as cli
from deploy.ops.identidad_ops4 import ARTEFACTOS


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


@pytest.mark.parametrize("mode", ["--seco", "--si", "--manifiesto", "--recuperar"])
def test_cli_no_inicia_transporte_promisor(mode: str, tmp_path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    for artefacto in ARTEFACTOS:
        ruta = repo / artefacto.origen
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(f"contenido {artefacto.origen}\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=test", "-c",
                    "user.email=test@example.invalid", "commit", "-qm", "fixture"], check=True)
    sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    oid = subprocess.check_output(["git", "-C", str(repo), "rev-parse",
                                   f"HEAD:{ARTEFACTOS[0].origen}"],
                                  text=True).strip()
    (repo / ".git" / "objects" / oid[:2] / oid[2:]).unlink()
    marker = tmp_path / "transporte"
    ssh = tmp_path / "ssh-test"
    ssh.write_text(f"#!/bin/sh\ntouch '{marker}'\nexit 1\n", encoding="utf-8")
    ssh.chmod(0o700)
    for key, value in (("remote.origin.promisor", "true"),
                       ("remote.origin.url", "ssh://example.invalid/repo"),
                       ("core.sshCommand", str(ssh)), ("protocol.ssh.allow", "always")):
        subprocess.run(["git", "-C", str(repo), "config", key, value], check=True)
    # Control positivo: el snapshot sin bloqueo encuentra un objeto ausente y
    # llama al transporte del repositorio, que solo crea un testigo local.
    with pytest.raises(OSError):
        cli._extraer_snapshot(str(repo), sha)
    assert marker.exists()
    marker.unlink()
    args = [mode, "0" * 32] if mode == "--recuperar" else [mode]
    entorno = {"ZASCARR_REPO": str(repo), "ZASCARR_OPS4_DIR": str(tmp_path / "ops4"),
               "ZASCARR_SHA_ORIGEN": sha}
    salida = io.StringIO()
    with contextlib.redirect_stdout(salida):
        codigo = cli.main(args, geteuid=lambda: 0, entorno=entorno)
    assert codigo == 70
    assert json.loads(salida.getvalue())["motivo"] == "git_no_acreditado"
    assert not marker.exists()
    assert not os.path.exists(entorno["ZASCARR_OPS4_DIR"])


def test_variables_retiradas_rechazan_antes_del_bloqueo(tmp_path) -> None:
    salida = io.StringIO()
    with contextlib.redirect_stdout(salida):
        codigo = cli.main(["--si"], geteuid=lambda: 0, entorno={
            "ZASCARR_REPO": str(tmp_path), "ZASCARR_OPS4_DIR": str(tmp_path / "ops4"),
            "ZASCARR_ORIGEN_ADMITIDO": "",
        })
    assert codigo == 64
    assert json.loads(salida.getvalue())["motivo"] == "entorno"


def test_reentrada_con_registro_existente_no_modifica_evidencia(tmp_path) -> None:
    ops4 = tmp_path / "ops4"
    ops4.mkdir()
    registro = ops4 / "migracion.json"
    datos = b'{"version":2,"fase":"migrada"}\n'
    registro.write_bytes(datos)
    before = registro.stat()
    salida = io.StringIO()
    with contextlib.redirect_stdout(salida):
        codigo = cli.main(["--si"], geteuid=lambda: 0, entorno={
            "ZASCARR_REPO": str(tmp_path), "ZASCARR_OPS4_DIR": str(ops4),
            "ZASCARR_SHA_ORIGEN": "a" * 40,
        })
    assert codigo == 70
    assert json.loads(salida.getvalue())["motivo"] == "git_no_acreditado"
    assert registro.read_bytes() == datos
    assert registro.stat().st_mtime_ns == before.st_mtime_ns
    assert list(ops4.iterdir()) == [registro]


def test_help_no_consulta_git() -> None:
    with (patch.object(cli, "_git", side_effect=AssertionError("Git invocado")),
          contextlib.redirect_stdout(io.StringIO())):
        assert cli.main(["--help"]) == 0
