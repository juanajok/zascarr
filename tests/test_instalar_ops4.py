"""Instalador OPS4 en directorios temporales; no toca systemd ni la Pi."""
from __future__ import annotations

import hashlib
import os
import socket
import stat
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SCRIPT = RAIZ / "scripts" / "instalar_actualizacion_ops4.sh"


def ejecutar(tmp_path: Path, *args: str, extra_env: dict | None = None,
             sin_grupo: bool = False):
    entorno = os.environ.copy()
    entorno.update({
        "ZASCARR_PRUEBAS": "1",
        "OPS4_DATA_DIR": str(tmp_path / "data"),
        "OPS4_DEST_AUX": str(tmp_path / "bin" / "actualizar-aux"),
        "OPS4_DEST_LIB": str(tmp_path / "lib"),
        "OPS4_DEST_SBIN": str(tmp_path / "sbin"),
        "OPS4_DEST_UNIDADES": str(tmp_path / "units"),
        "OPS4_DEST_TMPFILES": str(tmp_path / "tmpfiles"),
        "ZASCARR_BACKUP_DIR": str(tmp_path / "backups"),
        "OPS4_GROUP": subprocess.check_output(["id", "-gn"], text=True).strip(),
    })
    if sin_grupo:
        entorno.pop("OPS4_GROUP", None)
    if extra_env:
        entorno.update(extra_env)
    return subprocess.run(
        ["bash", str(SCRIPT), *args], env=entorno, capture_output=True,
        text=True, timeout=60,
    )


def test_instala_clave_dirs_modulos_y_unidades_sin_activar(tmp_path: Path) -> None:
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode == 0, r.stderr
    key = tmp_path / "data" / "ops" / "actualizar.key"
    assert key.exists() and key.stat().st_size == 65
    assert key.stat().st_mode & 0o777 == 0o440
    assert (tmp_path / "data" / "ops4" / "consumidos").is_dir()
    assert (tmp_path / "data" / "ops4" / "intentos").is_dir()
    assert (tmp_path / "data" / "update-home").is_dir()
    assert (tmp_path / "data" / "update-docker").is_dir()
    gitconfig = tmp_path / "data" / "update-home" / ".gitconfig"
    assert gitconfig.is_file()
    assert stat.S_IMODE(gitconfig.stat().st_mode) == 0o600
    assert (tmp_path / "backups").is_dir()
    assert stat.S_IMODE((tmp_path / "data" / "ops4" / "intentos").stat().st_mode) == 0o700
    assert (tmp_path / "bin" / "actualizar-aux").is_file()
    assert (tmp_path / "lib" / "zascarr-estado-actualizar-ops4").is_file()
    assert (tmp_path / "lib" / "zascarr-actualizar-entrada").is_file()
    assert (tmp_path / "lib" / "zascarr-reconciliar-reserva-ops4").is_file()
    comando = tmp_path / "sbin" / "zascarr-reconciliar-reserva-ops4"
    assert comando.is_symlink()
    assert comando.resolve() == (tmp_path / "lib" / "zascarr-reconciliar-reserva-ops4")
    assert stat.S_IMODE(comando.stat().st_mode) & 0o111
    assert not list((tmp_path / "units").glob("*reconciliar*"))
    for modulo in ("protocolo_actualizar_v4_ops4.py",
                   "verificador_autorizacion_ops4.py",
                   "registro_repeticiones_ops4.py",
                   "admision_ops4.py"):
        assert (tmp_path / "lib" / modulo).is_file()
    assert (tmp_path / "tmpfiles" / "zascarr-ops.conf").is_file()
    for unidad in ("zascarr-actualizar.socket", "zascarr-actualizar@.service",
                   "zascarr-actualizar.service",
                   "zascarr-actualizar-trabajo@.service"):
        destino = tmp_path / "units" / unidad
        assert destino.is_file()
        texto = destino.read_text(encoding="utf-8")
        if unidad not in ("zascarr-actualizar.service",
                         "zascarr-actualizar-trabajo@.service"):
            assert str(tmp_path / "data") in texto
    unit_actualizar = (
        tmp_path / "units" / "zascarr-actualizar.service"
    ).read_text(encoding="utf-8")
    assert str(RAIZ) in unit_actualizar
    assert "@REPO@" not in unit_actualizar
    plantilla = (tmp_path / "units" / "zascarr-actualizar-trabajo@.service").read_text(
        encoding="utf-8",
    )
    assert "ExecStart=/usr/local/lib/zascarr/zascarr-actualizar-entrada %i" in plantilla
    assert "@REPO@" not in plantilla
    assert "systemd omitido" in r.stdout
    assert "OPS4_ACTUALIZACION_HABILITADA (por defecto false)" in r.stdout


def test_comando_reconciliador_instalado_arranca_sin_systemd(tmp_path: Path) -> None:
    """El comando de `sbin` encuentra sus módulos y no necesita una unidad."""
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode == 0, r.stderr
    comando = tmp_path / "sbin" / "zascarr-reconciliar-reserva-ops4"
    proceso = subprocess.run(
        [sys.executable, str(comando), "--help"], capture_output=True,
        text=True, timeout=30,
    )
    assert proceso.returncode == 0, proceso.stderr
    assert "--id" in proceso.stdout
    assert "--si" in proceso.stdout
    assert "--seco" in proceso.stdout


def test_unidad_instalada_sustituye_grupo_sin_activar(tmp_path: Path) -> None:
    resultado = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert resultado.returncode == 0, resultado.stderr
    grupo = subprocess.check_output(["id", "-gn"], text=True).strip()
    unidad = (tmp_path / "units" / "zascarr-actualizar@.service").read_text(
        encoding="utf-8"
    )
    assert "User=root\n" in unidad
    assert f"Group={grupo}\n" in unidad
    assert "@GRUPO@" not in unidad
    assert "CapabilityBoundingSet=\n" in unidad
    assert "[Install]" not in unidad


def test_idempotente_conserva_la_clave(tmp_path: Path) -> None:
    assert ejecutar(tmp_path, "--yes", "--sin-systemd").returncode == 0
    key = tmp_path / "data" / "ops" / "actualizar.key"
    antes = hashlib.sha256(key.read_bytes()).hexdigest()
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode == 0
    assert hashlib.sha256(key.read_bytes()).hexdigest() == antes
    assert "Clave existente" in r.stdout


def test_dry_run_no_escribe(tmp_path: Path) -> None:
    r = ejecutar(tmp_path, "--dry-run")
    assert r.returncode == 0
    assert not (tmp_path / "data").exists()
    assert not (tmp_path / "units").exists()
    assert not (tmp_path / "sbin").exists()
    assert "dry-run" in r.stdout


def test_quitar_conserva_clave_y_borrar_clave_la_elimina(tmp_path: Path) -> None:
    assert ejecutar(tmp_path, "--yes", "--sin-systemd").returncode == 0
    key = tmp_path / "data" / "ops" / "actualizar.key"
    assert ejecutar(tmp_path, "--quitar", "--sin-systemd").returncode == 0
    assert key.exists()
    assert not (tmp_path / "units" / "zascarr-actualizar.socket").exists()
    assert not (tmp_path / "units" / "zascarr-actualizar-trabajo@.service").exists()
    assert not (tmp_path / "lib" / "zascarr-reconciliar-reserva-ops4").exists()
    assert not (tmp_path / "sbin" / "zascarr-reconciliar-reserva-ops4").exists()
    assert ejecutar(
        tmp_path, "--quitar", "--sin-systemd", "--borrar-clave",
    ).returncode == 0
    assert not key.exists()


@pytest.mark.parametrize("args", [("--opcion-mala",), ("--borrar-clave",)])
def test_argumentos_invalidos(tmp_path: Path, args) -> None:
    assert ejecutar(tmp_path, *args).returncode == 2


def test_grupo_por_defecto_desde_env_pgid(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    (root / ".env").write_text(
        f"PGID={subprocess.check_output(['id', '-g'], text=True).strip()}\n",
        encoding="utf-8",
    )
    grupo = subprocess.check_output(["id", "-gn"], text=True).strip()
    r = ejecutar(
        tmp_path, "--yes", "--sin-systemd", sin_grupo=True,
        extra_env={"ENV_FILE": str(root / ".env"), "ZASCARR_ROOT": str(root)},
    )
    assert r.returncode == 0, r.stderr
    unit = tmp_path / "units" / "zascarr-actualizar.socket"
    assert f"SocketGroup={grupo}" in unit.read_text(encoding="utf-8")


def test_ruta_con_espacios_aborta_sin_instalar(tmp_path: Path) -> None:
    r = ejecutar(
        tmp_path, "--yes", "--sin-systemd",
        extra_env={"OPS4_DATA_DIR": str(tmp_path / "con espacio")},
    )
    assert r.returncode == 1
    assert "no pueden contener espacios" in r.stderr
    assert not (tmp_path / "con espacio").exists()


def test_grupo_no_resuelto_aborta(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    (root / ".env").write_text("PGID=424242\n", encoding="utf-8")
    r = ejecutar(
        tmp_path, "--yes", "--sin-systemd", sin_grupo=True,
        extra_env={"ENV_FILE": str(root / ".env"), "ZASCARR_ROOT": str(root)},
    )
    assert r.returncode == 1
    assert "No se pudo resolver el grupo" in r.stderr
    assert not (tmp_path / "data").exists()


def test_directorio_del_estado_queda_0750_para_el_grupo(tmp_path: Path) -> None:
    """H-5: la app corre con PUID:PGID; `ops` debe ser 0750 root:<grupo>."""
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode == 0, r.stderr
    ops = tmp_path / "data" / "ops"
    assert stat.S_IMODE(ops.stat().st_mode) == 0o750


def test_instalador_prepara_permisos_sin_habilitar() -> None:
    script = SCRIPT.read_text(encoding="utf-8")
    assert 'install -d -m 0750 "${OPS_DIR}"' in script
    assert 'chown "root:${GRUPO}" "${OPS_DIR}"' in script
    # Provisionar no es habilitar: solo --activar hace `systemctl start`.
    assert "systemctl enable" not in script.replace("systemctl disable", "")
    assert "systemctl start zascarr-actualizar.socket" in script
    assert "systemctl enable --now" not in script


def test_unidad_instalada_cierra_estado_sin_execstartpost(tmp_path: Path) -> None:
    r = ejecutar(tmp_path, "--yes", "--sin-systemd")
    assert r.returncode == 0, r.stderr
    texto = (tmp_path / "units" / "zascarr-actualizar.service").read_text(encoding="utf-8")
    assert "ExecStartPost=" not in texto
    stops = [linea for linea in texto.splitlines() if linea.startswith("ExecStopPost=")]
    assert len(stops) == 1
    assert stops[0].startswith("ExecStopPost=-")
    assert "-/run/zascarr-ops.lock" in texto
    assert str(tmp_path / "data") in texto
    assert "@ZASCARR_DATA_DIR@" not in texto


def _fake_systemctl(tmp_path: Path, caso: str) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "systemctl"
    unidades = (
        'echo "zascarr-actualizar.service loaded active running"'
        if caso == "activa" else "true"
    )
    trabajos = (
        'echo "123 zascarr-actualizar.service start running"'
        if caso == "job" else "true"
    )
    script.write_text(
        "#!/bin/bash\n"
        "case \"$1\" in\n"
        "  list-units)\n"
        f"    {unidades}\n"
        "    ;;\n"
        "  list-jobs)\n"
        f"    {trabajos}\n"
        "    ;;\n"
        "  *) exit 0 ;;\n"
        "esac\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    return bin_dir

@pytest.mark.parametrize("caso,mensaje", [
    ("activa", "unidad OPS4 viva"),
    ("job", "trabajos OPS4 encolados"),
])
def test_no_instala_con_unidad_o_job_ops4_vivo(tmp_path, caso, mensaje) -> None:
    bin_dir = _fake_systemctl(tmp_path, caso)
    entorno = {"PATH": f"{bin_dir}:{os.environ['PATH']}"}
    r = ejecutar(tmp_path, "--yes", extra_env=entorno)
    assert r.returncode == 1
    assert mensaje in r.stderr
    assert not (tmp_path / "data").exists()
    assert not (tmp_path / "units").exists()
    retirada = ejecutar(tmp_path, "--quitar", extra_env=entorno)
    assert retirada.returncode == 1
    assert mensaje in retirada.stderr


def _systemctl_con_socket(tmp_path: Path, *, otra_viva: bool) -> tuple[Path, Path]:
    """systemctl falso con estado: el socket deja de listarse al pararlo."""
    bin_dir = tmp_path / "fake"
    bin_dir.mkdir()
    registro = tmp_path / "systemctl.log"
    parado = tmp_path / "socket-parado"
    otra = 'echo "zascarr-actualizar-trabajo@abc.service loaded active running"' \
        if otra_viva else "true"
    script = bin_dir / "systemctl"
    script.write_text(
        "#!/bin/bash\n"
        f'echo "$*" >> "{registro}"\n'
        "case \"$1\" in\n"
        f'  stop) touch "{parado}" ;;\n'
        f'  start) rm -f "{parado}" ;;\n'
        f'  is-active) [[ ! -e "{parado}" ]] ;;\n'
        "  list-units)\n"
        f'    [[ -e "{parado}" ]] || '
        'echo "zascarr-actualizar.socket loaded active listening"\n'
        f"    {otra} ;;\n"
        "  *) exit 0 ;;\n"
        "esac\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    return bin_dir, registro


def test_quitar_con_solo_el_socket_activo_lo_para_y_retira(tmp_path) -> None:  # RT-1
    assert ejecutar(tmp_path, "--yes", "--sin-systemd").returncode == 0
    (tmp_path / "lib" / "ops4-sincronizacion-pendiente").write_text("", encoding="utf-8")
    bin_dir, registro = _systemctl_con_socket(tmp_path, otra_viva=False)
    r = ejecutar(tmp_path, "--quitar", extra_env={"PATH": f"{bin_dir}:{os.environ['PATH']}"})
    assert r.returncode == 0, r.stderr
    llamadas = registro.read_text(encoding="utf-8").splitlines()
    assert "stop zascarr-actualizar.socket" in llamadas
    primera_consulta = next(i for i, c in enumerate(llamadas) if c.startswith("list-units"))
    assert llamadas.index("stop zascarr-actualizar.socket") < primera_consulta
    assert not (tmp_path / "bin" / "actualizar-aux").exists()
    assert not (tmp_path / "units" / "zascarr-actualizar.socket").exists()
    assert not (tmp_path / "lib" / "ops4-sincronizacion-pendiente").exists()


def test_quitar_con_otra_unidad_viva_no_toca_nada_y_rearranca_el_socket(tmp_path) -> None:  # RT-2
    assert ejecutar(tmp_path, "--yes", "--sin-systemd").returncode == 0
    bin_dir, registro = _systemctl_con_socket(tmp_path, otra_viva=True)
    r = ejecutar(tmp_path, "--quitar", extra_env={"PATH": f"{bin_dir}:{os.environ['PATH']}"})
    assert r.returncode == 1
    assert "unidad OPS4 viva" in r.stderr
    llamadas = registro.read_text(encoding="utf-8").splitlines()
    assert "start zascarr-actualizar.socket" in llamadas
    assert llamadas.index("start zascarr-actualizar.socket") > \
        llamadas.index("stop zascarr-actualizar.socket")
    assert (tmp_path / "bin" / "actualizar-aux").exists()
    assert (tmp_path / "units" / "zascarr-actualizar.socket").exists()


def test_quitar_avisa_si_el_socket_no_rearranca(tmp_path) -> None:  # RT-2, N2
    assert ejecutar(tmp_path, "--yes", "--sin-systemd").returncode == 0
    bin_dir, _ = _systemctl_con_socket(tmp_path, otra_viva=True)
    script = bin_dir / "systemctl"
    texto = script.read_text(encoding="utf-8")
    script.write_text(
        "\n".join("  start) exit 1 ;;" if linea.startswith("  start)") else linea
                  for linea in texto.splitlines()) + "\n",
        encoding="utf-8",
    )
    r = ejecutar(tmp_path, "--quitar", extra_env={"PATH": f"{bin_dir}:{os.environ['PATH']}"})
    assert r.returncode == 1
    assert "unidad OPS4 viva" in r.stderr
    assert "No se pudo volver a arrancar el socket de OPS4" in r.stderr
    assert "sudo systemctl start zascarr-actualizar.socket" in r.stderr
    assert (tmp_path / "bin" / "actualizar-aux").exists()


def _crear_socket(ruta: Path) -> None:
    """Crea un fichero de socket Unix (ruta relativa: evita el límite de 108 bytes)."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    antes = os.getcwd()
    os.chdir(ruta.parent)
    try:
        s = socket.socket(socket.AF_UNIX)
        s.bind(ruta.name)
        s.close()
    finally:
        os.chdir(antes)
    assert stat.S_ISSOCK(ruta.lstat().st_mode)


def test_unidad_socket_borra_el_fichero_al_parar() -> None:  # RT-4
    texto = (RAIZ / "deploy" / "systemd" / "zascarr-actualizar.socket").read_text(encoding="utf-8")
    seccion = texto.split("[Socket]", 1)[1].split("\n[", 1)[0]
    assert "RemoveOnStop=yes" in seccion.splitlines()


def test_quitar_borra_el_fichero_de_socket(tmp_path) -> None:  # RT-4
    assert ejecutar(tmp_path, "--yes", "--sin-systemd").returncode == 0
    sock = tmp_path / "data" / "ops" / "actualizar.sock"
    _crear_socket(sock)
    r = ejecutar(tmp_path, "--quitar", "--sin-systemd")
    assert r.returncode == 0, r.stderr
    assert not os.path.lexists(sock)
    assert (tmp_path / "data" / "ops" / "actualizar.key").exists()


@pytest.mark.parametrize("tipo", ["fichero", "directorio", "enlace"])
def test_quitar_no_borra_lo_que_no_es_un_socket(tmp_path, tipo) -> None:  # RT-4
    assert ejecutar(tmp_path, "--yes", "--sin-systemd").returncode == 0
    ruta = tmp_path / "data" / "ops" / "actualizar.sock"
    if tipo == "fichero":
        ruta.write_text("no soy un socket\n", encoding="utf-8")
    elif tipo == "directorio":
        ruta.mkdir()
    else:
        otro = tmp_path / "otro" / "real.sock"
        _crear_socket(otro)
        ruta.symlink_to(otro)
    r = ejecutar(tmp_path, "--quitar", "--sin-systemd")
    assert r.returncode == 0, r.stderr
    assert os.path.lexists(ruta)
