"""GR-1 (#1420): la app adopta al arrancar el grupo de la carpeta de mantenimiento."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

ENTRYPOINT = Path(__file__).resolve().parent.parent / "docker-entrypoint.sh"


def _arrancar(tmp_path: Path, *, uid: int = 0, gid: int = 990, existe: bool = False, falla: int = 0,
              carpeta: str = "real") -> tuple[list[str], str]:
    ordenes, anotado, ops = tmp_path / "ordenes", tmp_path / "anotado", tmp_path / "ops"
    ordenes.mkdir()
    anotado.touch()
    if carpeta == "real":
        ops.mkdir()
    elif carpeta == "enlace":
        (tmp_path / "otra").mkdir()
        ops.symlink_to(tmp_path / "otra")
    cuerpos = {
        "python3": "exit 0", "id": "echo 1000", "chown": "exit 0", "chmod": "exit 0",
        "stat": f'case "$2" in %u) echo {uid};; %g) echo {gid};; esac',
        "getent": f"exit {0 if existe else 2}",
        "setpriv": 'echo "setpriv $*" >> "$ANOTADO"',
    }
    for orden in ("groupadd", "groupmod", "usermod"):
        cuerpos[orden] = f'echo "{orden} $*" >> "$ANOTADO"; exit {falla}'
    for nombre, cuerpo in cuerpos.items():
        (ordenes / nombre).write_text(f"#!/bin/sh\n{cuerpo}\n", encoding="utf-8")
        (ordenes / nombre).chmod(0o755)
    r = subprocess.run(
        ["/bin/sh", str(ENTRYPOINT), "app"], capture_output=True, text=True, timeout=20,
        env={"PATH": f"{ordenes}:{os.environ['PATH']}", "LOG_DIR": str(tmp_path / "no"),
             "EXPORT_PATH": str(tmp_path / "no"), "OPS_DIR_MONTADO": str(ops),
             "PUID": "1000", "PGID": "1000", "ANOTADO": str(anotado)})
    assert r.returncode == 0, r.stderr
    lineas = anotado.read_text(encoding="utf-8").splitlines()
    assert lineas[-1].startswith("setpriv ") and lineas[-1].endswith("-- app")
    return lineas[:-1], r.stderr


def test_adopta_el_grupo_de_la_carpeta(tmp_path):
    lineas, _ = _arrancar(tmp_path)
    assert lineas == ["groupadd -o -g 990 zascarr-ops", "usermod -aG zascarr-ops zascarr"]


def test_al_reiniciar_el_grupo_ya_existe(tmp_path):
    lineas, _ = _arrancar(tmp_path, existe=True)
    assert lineas == ["groupmod -o -g 990 zascarr-ops", "usermod -aG zascarr-ops zascarr"]


@pytest.mark.parametrize("caso", [
    {"gid": 0}, {"gid": 1000}, {"uid": 1000}, {"carpeta": "enlace"}, {"carpeta": "ausente"}])
def test_en_otro_caso_no_cambia_nada(tmp_path, caso):
    assert _arrancar(tmp_path, **caso) == ([], "")


def test_si_no_puede_avisa_y_arranca(tmp_path):
    _, error = _arrancar(tmp_path, falla=1)
    assert "mantenimiento" in error and str(tmp_path) not in error
