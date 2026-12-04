"""bootstrap.sh instala lo que exigen los scripts de operación (docs/design/especificacion-requisitos-host.md).

Bug real (VM Debian 13 limpia, 2026-12-04): una instalación hecha con bootstrap.sh no podía actualizarse porque
`update.sh` → `comprobar_requisitos` exige `jq` y nada lo instalaba.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
BOOTSTRAP = RAIZ / "bootstrap.sh"
COMUN = RAIZ / "scripts" / "_comun.sh"
BASH = shutil.which("bash") or "/bin/bash"

# Comandos de paquetes esenciales de Debian (Essential: yes): siempre están.
ESENCIALES = {"gzip", "df"}


def _funcion(texto: str, nombre: str) -> str:
    """Devuelve la definición completa de una función bash de primer nivel."""
    inicio = texto.index(f"{nombre}() {{")
    fin = texto.index("\n}\n", inicio) + 3
    return texto[inicio:fin]


def _ejecutar(tmp_path: Path, presentes: set[str], apt_rc: int = 0) -> tuple[subprocess.CompletedProcess, str]:
    """Ejecuta `instalar_requisitos_si_faltan` con un PATH que solo tiene `apt-get` falso y `presentes`."""
    binario = tmp_path / "bin"
    binario.mkdir()
    registro = tmp_path / "apt.log"
    (binario / "apt-get").write_text(f'#!{BASH}\necho "$*" >> "{registro}"\nexit {apt_rc}\n')
    (binario / "apt-get").chmod(0o755)
    for comando in presentes:
        (binario / comando).write_text(f"#!{BASH}\nexit 0\n")
        (binario / comando).chmod(0o755)
    texto = BOOTSTRAP.read_text(encoding="utf-8")
    guion = "\n".join(
        [
            "set -euo pipefail",
            'info() { echo "INFO $*"; }',
            'success() { echo "OK $*"; }',
            'die() { echo "DIE $*" >&2; exit 1; }',
            re.search(r"^PAQUETES_REQUERIDOS=.*$", texto, re.M).group(0),
            _funcion(texto, "instalar_requisitos_si_faltan"),
            "instalar_requisitos_si_faltan",
        ]
    )
    proceso = subprocess.run(
        [BASH, "-c", guion], env={"PATH": str(binario)}, capture_output=True, text=True, timeout=30
    )
    return proceso, registro.read_text() if registro.exists() else ""


def test_instala_solo_los_paquetes_que_faltan(tmp_path):
    proceso, apt = _ejecutar(tmp_path, presentes={"curl"})
    assert proceso.returncode == 0, proceso.stderr
    lineas = apt.splitlines()
    assert lineas[0].startswith("update")
    instalar = [linea for linea in lineas if linea.startswith("install")]
    assert len(instalar) == 1
    assert instalar[0].split()[-1] == "jq"
    assert "curl" not in instalar[0]


def test_instala_todos_en_una_sola_llamada(tmp_path):
    proceso, apt = _ejecutar(tmp_path, presentes=set())
    assert proceso.returncode == 0, proceso.stderr
    instalar = [linea for linea in apt.splitlines() if linea.startswith("install")]
    assert len(instalar) == 1
    assert {"curl", "jq"} <= set(instalar[0].split())
    assert sum(linea.startswith("update") for linea in apt.splitlines()) == 1


def test_no_llama_a_apt_si_no_falta_nada(tmp_path):
    proceso, apt = _ejecutar(tmp_path, presentes={"curl", "jq"})
    assert proceso.returncode == 0, proceso.stderr
    assert apt == ""


def test_fallo_de_apt_explica_que_instalar(tmp_path):
    proceso, _ = _ejecutar(tmp_path, presentes=set(), apt_rc=100)
    assert proceso.returncode != 0
    assert "sudo apt-get install -y curl jq" in proceso.stderr
    assert "exit code" not in proceso.stderr


def test_requisitos_antes_de_docker_en_los_dos_modos():
    texto = BOOTSTRAP.read_text(encoding="utf-8")
    cuerpo = texto[texto.index("\n}\n", texto.index("instalar_requisitos_si_faltan() {")) :]
    llamadas_req = [m.start() for m in re.finditer(r"^\s*instalar_requisitos_si_faltan\s*$", cuerpo, re.M)]
    llamadas_docker = [m.start() for m in re.finditer(r"^\s*instalar_docker_si_falta\s*$", cuerpo, re.M)]
    # Modo suelto y modo clon: dos llamadas a Docker, cada una precedida de la de requisitos.
    assert len(llamadas_docker) == 2
    assert len(llamadas_req) == 2
    for req, docker in zip(sorted(llamadas_req), sorted(llamadas_docker)):
        assert req < docker


def test_cada_requisito_de_update_se_instala_o_es_esencial():
    comun = COMUN.read_text(encoding="utf-8")
    exigidos = set(re.findall(r"command -v (\S+) >/dev/null", _funcion(comun, "comprobar_requisitos")))
    assert {"jq", "curl", "git", "docker"} <= exigidos  # la lectura de la función funciona
    texto = BOOTSTRAP.read_text(encoding="utf-8")
    paquetes = set(re.search(r"^PAQUETES_REQUERIDOS=\((.*)\)$", texto, re.M).group(1).split())
    instalados_aparte = {"docker", "git"}  # instalar_docker_si_falta / instalar_git_si_falta
    sin_instalar = exigidos - paquetes - instalados_aparte - ESENCIALES
    assert not sin_instalar, f"comprobar_requisitos exige {sorted(sin_instalar)} y bootstrap.sh no los instala"
