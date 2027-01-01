"""GR-2 a GR-5 (#1420): `separar_grupo_ops.sh` con órdenes falsas; los permisos reales se prueban en una VM."""
from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
REAL_STAT, REAL_INSTALL = shutil.which("stat"), shutil.which("install")

#: El grupo de cada fichero se apunta por inodo, que se conserva al renombrar.
_FALSOS = {
    "chown": 'echo "chown $*" >> "$LOG"; d="$1"; shift; for f; do echo "${d#*:}" > "$GRUPOS/$(%s -c %%i "$f")"; done' % REAL_STAT,
    "chgrp": '[ "$1" = -h ] && shift; echo "chgrp $*" >> "$LOG"; d="$1"; shift; '
             'for f; do echo "$d" > "$GRUPOS/$(%s -c %%i "$f")"; done' % REAL_STAT,
    "stat": 'if [ "$1 $2" = "-c %%G" ]; then g="$GRUPOS/$(%s -c %%i "$3")"; [ -f "$g" ] && cat "$g" || echo media; '
            'else exec %s "$@"; fi' % (REAL_STAT, REAL_STAT),
    "install": 'a=(); while (($#)); do case "$1" in -o|-g) shift 2;; *) a+=("$1"); shift;; esac; done; exec %s "${a[@]}"' % REAL_INSTALL,
    "groupadd": 'echo "groupadd $*" >> "$LOG"; echo "zascarr-ops:x:990:" > "$GETENT"',
    "getent": 'case "$1 ${2:-}" in "group zascarr-ops") [ -s "$GETENT" ] && cat "$GETENT" || exit 2;; '
              '"group "*) echo "media:x:1000:";; "passwd "*) cat "$PASSWD";; esac',
    "systemctl": 'echo "systemctl $*" >> "$LOG"; case "$1" in is-active) grep -qx "${@: -1}" "$ACTIVOS";; '
                 'list-units) cat "$VIVAS";; list-jobs) :;; '
                 'stop) sed -i "/^$2$/d" "$ACTIVOS";; start) echo "$2" >> "$ACTIVOS";; esac',
    "systemd-tmpfiles": "exit 0",
    "docker": 'echo "docker $1" >> "$LOG"; case "$*" in '
              '*"{{.State.Running}}"*) cat "$APP";; *"{{.State.Health.Status}}"*) echo healthy;; '
              '"exec "*entrypoint.sh*) [ -f "$APP_NUEVA" ];; "exec "*) [ -f "$REINICIADA" ];; '
              'restart*) [ -f "$NO_REINICIA" ] && exit 1; touch "$REINICIADA";; esac',
}


@pytest.fixture()
def eq(tmp_path):
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for nombre, cuerpo in _FALSOS.items():
        (bin_ / nombre).write_text(f"#!/bin/bash\n{cuerpo}\n")
        (bin_ / nombre).chmod(0o755)
    grupos = tmp_path / "grupos"
    grupos.mkdir()
    datos = tmp_path / "datos"
    (datos / "ops").mkdir(parents=True)
    rutas = {n.upper(): str(tmp_path / n.lower()) for n in
             ("LOG", "GETENT", "PASSWD", "ACTIVOS", "VIVAS", "APP", "APP_NUEVA", "REINICIADA", "NO_REINICIA")}
    for n in ("LOG", "PASSWD", "ACTIVOS", "VIVAS", "APP_NUEVA"):
        Path(rutas[n]).touch()
    Path(rutas["APP"]).write_text("true\n")
    env = {**rutas, "GRUPOS": str(grupos), "PATH": f"{bin_}:{os.environ['PATH']}", "HOME": str(tmp_path),
           "ZASCARR_PRUEBAS": "1", "ZASCARR_DATA_DIR": str(datos), "ENV_FILE": str(tmp_path / "no.env"),
           "OPS_LOCK_FILE": str(tmp_path / "cerrojo"), "BACKUP_DIR": str(tmp_path / "copias"),
           "ZASCARR_BACKUP_DIR": str(tmp_path / "copias"),
           "OPS_DEST_AUXILIAR": str(tmp_path / "lib/zascarr-ops"), "OPS_DEST_UNIDADES": str(tmp_path / "units"),
           "OPS_DEST_TMPFILES": str(tmp_path / "tmpf/zascarr-ops.conf"),
           "OPS4_DEST_AUX": str(tmp_path / "lib/zascarr-actualizar-aux"), "OPS4_DEST_LIB": str(tmp_path / "lib"),
           "OPS4_DEST_SBIN": str(tmp_path / "sbin"), "OPS4_DEST_UNIDADES": str(tmp_path / "units"),
           "OPS4_DEST_TMPFILES": str(tmp_path / "tmpf")}
    e = {"env": env, "tmp": tmp_path, "ops": datos / "ops", "r": {k: Path(v) for k, v in rutas.items()}}
    for guion in ("instalar_ops.sh", "instalar_actualizacion_ops4.sh"):
        r = _correr(e, "--yes", guion=guion)
        assert r.returncode == 0, r.stderr
    (e["ops"] / "actualizar-status.json").write_text("{}")
    e["r"]["ACTIVOS"].write_text("zascarr-ops.socket\nzascarr-actualizar.socket\n")
    e["r"]["LOG"].write_text("")
    return e


def _correr(e, *args, guion="separar_grupo_ops.sh"):
    return subprocess.run(["bash", str(REPO / "scripts" / guion), *args], env=e["env"],
                          capture_output=True, text=True, timeout=60)


def _claves(e):
    return [(e["ops"] / n).read_text() for n in ("ops.key", "actualizar.key")]


def _grupo(e, ruta: Path) -> str:
    f = Path(e["env"]["GRUPOS"]) / str(ruta.stat().st_ino)
    return f.read_text().strip() if f.exists() else "media"


def _log(e) -> list[str]:
    return e["r"]["LOG"].read_text().splitlines()


def _unidades(e) -> str:
    return "\n".join(p.read_text() for p in sorted((e["tmp"] / "units").iterdir()))


def test_cambia_grupo_claves_y_unidades(eq):  # GR-3, GR-4
    antes = _claves(eq)
    r = _correr(eq, "--yes")
    assert r.returncode == 0, r.stdout + r.stderr
    ahora = _claves(eq)
    assert all(re.fullmatch(r"[0-9a-f]{64}\n", c) for c in ahora) and not set(antes) & set(ahora)
    for ruta in (eq["ops"], *(eq["ops"] / n for n in ("ops.key", "actualizar.key", "actualizar-status.json"))):
        assert _grupo(eq, ruta) == "zascarr-ops", ruta
    assert stat.S_IMODE((eq["ops"] / "ops.key").stat().st_mode) == 0o440
    texto = _unidades(eq)
    assert texto.count("SocketGroup=zascarr-ops") == 2 and "\nGroup=zascarr-ops" in texto
    assert "ZASCARR_OPS_GRUPO=zascarr-ops" in texto and "=media" not in texto
    assert not any(c.strip() in r.stdout + r.stderr for c in antes + ahora)
    assert sorted(set(eq["r"]["ACTIVOS"].read_text().split())) == ["zascarr-actualizar.socket", "zascarr-ops.socket"]
    assert [p.name for p in eq["ops"].iterdir() if p.name.startswith(".")] == []


def test_la_clave_nueva_nunca_es_del_grupo_anterior(eq):  # GR-4
    """El dueño se pone sobre el temporal, antes de darle el nombre definitivo."""
    assert _correr(eq, "--yes").returncode == 0
    duenos = [x for x in _log(eq) if x.startswith("chown") and ".key" in x]
    assert len(duenos) == 2 and all("root:zascarr-ops" in x and "/." in x for x in duenos)


def test_repetir_no_rota_ni_reinicia(eq):  # GR-5
    assert _correr(eq, "--yes").returncode == 0
    antes = _claves(eq)
    eq["r"]["LOG"].write_text("")
    r = _correr(eq, "--yes")
    assert r.returncode == 0 and "Sin cambios" in r.stdout, r.stderr
    assert _claves(eq) == antes
    assert not [x for x in _log(eq) if re.match(r"docker restart|systemctl (stop|start|restart)|chown|groupadd", x)]


def test_simular_no_cambia_nada(eq):  # GR-3
    antes, unidades = _claves(eq), _unidades(eq)
    r = _correr(eq, "--dry-run")
    assert r.returncode == 0 and "[dry-run]" in r.stdout
    assert _claves(eq) == antes and _unidades(eq) == unidades
    assert not [x for x in _log(eq) if re.match(r"docker restart|systemctl (stop|start)|ch(own|grp)|groupadd", x)]


def _con_miembros(e):
    e["r"]["GETENT"].write_text("zascarr-ops:x:990:plex\n")


def _principal_de_alguien(e):
    e["r"]["GETENT"].write_text("zascarr-ops:x:990:\n")
    e["r"]["PASSWD"].write_text("plex:x:997:990::/:/bin/false\n")


def _app_antigua(e):
    e["r"]["APP_NUEVA"].unlink()


def _app_parada(e):
    e["r"]["APP"].write_text("false\n")


@pytest.mark.parametrize(("preparar", "dice"), [
    (_con_miembros, "zascarr-ops"), (_principal_de_alguien, "zascarr-ops"),
    (_app_antigua, "update.sh"), (_app_parada, "marcha")])
def test_si_algo_no_cuadra_no_toca_nada(eq, preparar, dice):  # GR-3.1
    preparar(eq)
    antes, unidades = _claves(eq), _unidades(eq)
    r = _correr(eq, "--yes")
    assert r.returncode == 1 and dice in r.stderr, r.stderr
    assert _claves(eq) == antes and _unidades(eq) == unidades
    assert not [x for x in _log(eq) if re.match(r"docker restart|systemctl stop|ch(own|grp)|groupadd", x)]


def test_sin_nada_instalado_lo_dice(eq):
    shutil.rmtree(eq["tmp"] / "units")
    shutil.rmtree(eq["tmp"] / "lib")
    r = _correr(eq, "--yes")
    assert r.returncode == 0 and "No hay" in r.stdout and _log(eq) == []


def test_con_una_operacion_en_marcha_sale_con_75(eq):  # GR-3.2
    antes = _claves(eq)
    with open(eq["env"]["OPS_LOCK_FILE"], "w") as fh:
        import fcntl
        fcntl.flock(fh, fcntl.LOCK_EX)
        assert _correr(eq, "--yes").returncode == 75
    assert _claves(eq) == antes


def test_con_un_trabajo_vivo_vuelve_a_arrancar_los_sockets(eq):  # GR-3.3
    eq["r"]["VIVAS"].write_text("zascarr-actualizar.service loaded active running\n")
    antes = _claves(eq)
    r = _correr(eq, "--yes")
    assert r.returncode == 1 and _claves(eq) == antes
    assert sorted(eq["r"]["ACTIVOS"].read_text().split()) == ["zascarr-actualizar.socket", "zascarr-ops.socket"]


def test_no_arranca_un_socket_que_estaba_parado(eq):  # GR-3.7
    eq["r"]["ACTIVOS"].write_text("zascarr-ops.socket\n")
    assert _correr(eq, "--yes").returncode == 0
    assert "zascarr-actualizar.socket" not in eq["r"]["ACTIVOS"].read_text()


def test_si_la_app_no_reinicia_lo_dice_y_la_repeticion_termina(eq):  # GR-5
    eq["r"]["NO_REINICIA"].touch()
    r = _correr(eq, "--yes")
    assert r.returncode != 0 and "Vuelve a ejecutarlo" in r.stderr
    claves = _claves(eq)
    eq["r"]["NO_REINICIA"].unlink()
    r = _correr(eq, "--yes")
    assert r.returncode == 0, r.stderr
    assert _claves(eq) == claves and eq["r"]["REINICIADA"].exists()


@pytest.mark.parametrize("args", [("--refrescar",), ("--yes",)])
def test_los_instaladores_conservan_el_grupo(eq, args):  # GR-2
    assert _correr(eq, "--yes").returncode == 0
    eq["r"]["ACTIVOS"].write_text("")
    for guion in ("instalar_ops.sh", "instalar_actualizacion_ops4.sh"):
        r = _correr(eq, *args, guion=guion)
        assert r.returncode == 0, r.stderr
    assert "=media" not in _unidades(eq) and _unidades(eq).count("SocketGroup=zascarr-ops") == 2
    assert _grupo(eq, eq["ops"]) == "zascarr-ops"


def test_sin_root_pide_sudo(eq):
    if os.geteuid() == 0:
        pytest.skip("como root no aplica")
    eq["env"]["ZASCARR_PRUEBAS"] = ""
    r = _correr(eq, "--yes")
    assert r.returncode == 1 and "sudo" in r.stderr
