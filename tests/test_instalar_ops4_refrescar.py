"""Refresco de OPS4 desde update.sh (ADR 0029, #443).

Especificación: docs/design/especificacion-ops4-refresco.md. Destinos temporales
(`ZASCARR_PRUEBAS=1`) y un `systemctl` falso que registra las llamadas.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SCRIPT = RAIZ / "scripts" / "instalar_actualizacion_ops4.sh"


def _systemctl(tmp_path: Path, *, unidad_viva: bool = False) -> tuple[Path, Path]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    registro = tmp_path / "systemctl.log"
    viva = 'echo "zascarr-actualizar-trabajo@abc.service loaded active running"' \
        if unidad_viva else "true"
    script = bin_dir / "systemctl"
    script.write_text(
        "#!/bin/bash\n"
        f'echo "$*" >> "{registro}"\n'
        "case \"$1\" in\n"
        f"  list-units) {viva} ;;\n"
        "  *) exit 0 ;;\n"
        "esac\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    tmpfiles = bin_dir / "systemd-tmpfiles"
    tmpfiles.write_text(f'#!/bin/bash\necho "tmpfiles $*" >> "{registro}"\n', encoding="utf-8")
    tmpfiles.chmod(0o755)
    return bin_dir, registro


def _ejecutar(tmp_path: Path, *args: str, bin_dir: Path):
    entorno = os.environ.copy()
    entorno.update({
        "ZASCARR_PRUEBAS": "1",
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "OPS4_DATA_DIR": str(tmp_path / "data"),
        "OPS4_DEST_AUX": str(tmp_path / "lib" / "zascarr-actualizar-aux"),
        "OPS4_DEST_LIB": str(tmp_path / "lib"),
        "OPS4_DEST_SBIN": str(tmp_path / "sbin"),
        "OPS4_DEST_UNIDADES": str(tmp_path / "units"),
        "OPS4_DEST_TMPFILES": str(tmp_path / "tmpfiles"),
        "ZASCARR_BACKUP_DIR": str(tmp_path / "backups"),
        "OPS4_GROUP": subprocess.check_output(["id", "-gn"], text=True).strip(),
    })
    return subprocess.run(
        ["bash", str(SCRIPT), *args], env=entorno, capture_output=True, text=True, timeout=60,
    )


def _llamadas(registro: Path) -> list[str]:
    return registro.read_text(encoding="utf-8").splitlines() if registro.exists() else []


def _instalar(tmp_path: Path, bin_dir: Path, registro: Path) -> None:
    r = _ejecutar(tmp_path, "--yes", bin_dir=bin_dir)
    assert r.returncode == 0, r.stderr
    registro.unlink(missing_ok=True)


def _inodos(tmp_path: Path) -> dict[str, int]:
    return {
        str(p.relative_to(tmp_path)): p.stat().st_ino
        for raiz in ("lib", "units", "tmpfiles") for p in (tmp_path / raiz).rglob("*")
        if p.is_file() and not p.is_symlink()
    }


def test_refrescar_sin_instalar_solo_informa(tmp_path) -> None:  # RF-1
    bin_dir, registro = _systemctl(tmp_path)
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir)
    assert r.returncode == 0, r.stderr
    assert "sudo bash scripts/instalar_actualizacion_ops4.sh" in r.stdout
    for nombre in ("data", "lib", "units", "tmpfiles", "sbin"):
        assert not (tmp_path / nombre).exists(), nombre
    assert _llamadas(registro) == []


def test_refrescar_copia_solo_lo_que_cambia(tmp_path) -> None:  # RF-2
    bin_dir, registro = _systemctl(tmp_path)
    _instalar(tmp_path, bin_dir, registro)
    antes = _inodos(tmp_path)
    modulo = tmp_path / "lib" / "admision_ops4.py"
    modulo.write_text("viejo\n", encoding="utf-8")
    tocado = str(modulo.relative_to(tmp_path))
    antes[tocado] = modulo.stat().st_ino
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir)
    assert r.returncode == 0, r.stderr
    despues = _inodos(tmp_path)
    assert modulo.read_bytes() == (RAIZ / "deploy/ops/admision_ops4.py").read_bytes()
    cambiados = {k for k in antes if antes[k] != despues.get(k)}
    assert cambiados == {tocado}


def test_refrescar_no_se_detiene_con_unidad_viva(tmp_path) -> None:  # RF-3
    bin_dir, registro = _systemctl(tmp_path)
    _instalar(tmp_path, bin_dir, registro)
    (tmp_path / "lib" / "zascarr-actualizar-entrada").write_text("viejo\n", encoding="utf-8")
    bin_vivo, _ = _systemctl(tmp_path, unidad_viva=True)
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_vivo)
    assert r.returncode == 0, r.stderr
    assert "viva" not in r.stderr
    assert (tmp_path / "lib" / "zascarr-actualizar-entrada").read_bytes() == \
        (RAIZ / "deploy/ops/zascarr_actualizar_entrada.py").read_bytes()


def test_refrescar_no_toca_clave_ni_activa(tmp_path) -> None:  # RF-4
    bin_dir, registro = _systemctl(tmp_path)
    _instalar(tmp_path, bin_dir, registro)
    clave = tmp_path / "data" / "ops" / "actualizar.key"
    contenido, inodo = clave.read_bytes(), clave.stat().st_ino
    (tmp_path / "units" / "zascarr-actualizar.socket").write_text("viejo\n", encoding="utf-8")
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir)
    assert r.returncode == 0, r.stderr
    assert clave.read_bytes() == contenido and clave.stat().st_ino == inodo
    llamadas = " | ".join(_llamadas(registro))
    for prohibida in ("enable", "start zascarr", "restart zascarr"):
        assert prohibida not in llamadas.replace("try-restart", "try_restart"), llamadas


def test_refrescar_recarga_y_reinicia_solo_si_cambia(tmp_path) -> None:  # RF-5
    bin_dir, registro = _systemctl(tmp_path)
    _instalar(tmp_path, bin_dir, registro)
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir)
    assert r.returncode == 0 and "Sin cambios" in r.stdout
    assert _llamadas(registro) == []
    (tmp_path / "lib" / "zascarr-actualizar-aux").write_text("viejo\n", encoding="utf-8")
    r = _ejecutar(tmp_path, "--refrescar", bin_dir=bin_dir)
    assert r.returncode == 0 and "OPS4 actualizado" in r.stdout
    llamadas = _llamadas(registro)
    assert "daemon-reload" in llamadas
    assert "try-restart zascarr-actualizar.socket" in llamadas


@pytest.mark.parametrize("otra", ["--quitar", "--activar", "--borrar-clave", "--dry-run"])
def test_refrescar_no_se_combina(tmp_path, otra) -> None:  # RF-6
    bin_dir, registro = _systemctl(tmp_path)
    r = _ejecutar(tmp_path, "--refrescar", otra, bin_dir=bin_dir)
    assert r.returncode == 2
    assert not (tmp_path / "data").exists() and _llamadas(registro) == []


def test_update_refresca_ops4_sin_tumbar_la_actualizacion() -> None:  # UP-1
    texto = (RAIZ / "scripts" / "update.sh").read_text(encoding="utf-8")
    ops1 = texto.index('instalar_ops.sh" --refrescar')
    linea = next(
        fila for fila in texto.splitlines() if 'instalar_actualizacion_ops4.sh" --refrescar' in fila
    )
    assert texto.index(linea) > ops1
    assert "|| warn" in linea and "la actualización sigue válida" in linea
