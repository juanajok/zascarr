"""BL-LEC11-D2: ZascArr se cierra bien aunque haya una descarga en curso.

Aquí se comprueba la configuración; el apagado de verdad, con la imagen, en
`scripts/ci_arranque_imagen.sh` (P4–P6 de la especificación).
"""
from __future__ import annotations

import re
import shlex
from pathlib import Path

from tests.test_log_acceso import _cmd_del_dockerfile

RAIZ = Path(__file__).resolve().parent.parent


def _ordenes_del_entrypoint() -> list[str]:
    lineas = (RAIZ / "docker-entrypoint.sh").read_text(encoding="utf-8").splitlines()
    return [ln.strip() for ln in lineas if ln.strip() and not ln.strip().startswith("#")]


def test_apagado_la_app_no_queda_bajo_un_padre_que_la_mate():
    """Regresión: `runuser` se quedaba como padre y mataba la app a los 2 s de pedirle parar."""
    ordenes = _ordenes_del_entrypoint()
    assert not [o for o in ordenes if "runuser" in o]
    assert shlex.split(ordenes[-1]) == [
        "exec", "setpriv", "--reuid", "zascarr", "--regid", "zascarr", "--init-groups", "--", "$@"]


def test_apagado_conserva_el_entorno_del_usuario():
    """`setpriv` no fija HOME, USER ni LOGNAME: sin esto HOME sería /root."""
    ordenes = _ordenes_del_entrypoint()
    exportado = dict(v.split("=", 1) for o in ordenes if o.startswith("export ")
                     for v in shlex.split(o)[1:])
    assert exportado == {"HOME": "/home/zascarr", "USER": "zascarr", "LOGNAME": "zascarr"}
    # Borraría también la configuración que pasa Compose.
    assert "--reset-env" not in " ".join(ordenes)


def test_apagado_limita_los_archivos_abiertos_como_antes():
    """H1 (SecOps): `setpriv` hereda el `nofile` de Docker; `runuser` lo dejaba en 1.024."""
    ordenes = _ordenes_del_entrypoint()
    # `|| true`: con `set -e`, un máximo de Docker menor que 1.024 impediría arrancar.
    assert "ulimit -Sn 1024 2>/dev/null || true" in ordenes[:-1]


def test_conexion_parada_el_arranque_usa_el_bucle_con_limite():
    """#1703: sin este argumento, el límite de las conexiones paradas no se aplica."""
    cmd = _cmd_del_dockerfile()
    assert cmd[cmd.index("--loop") + 1] == "zascarr.bucle:crear"


def test_apagado_uvicorn_corta_antes_que_docker():
    """Si Docker no espera bastante más que uvicorn, mata la app a mitad del cierre."""
    cmd = _cmd_del_dockerfile()
    uvicorn = int(cmd[cmd.index("--timeout-graceful-shutdown") + 1])
    compose = (RAIZ / "docker-compose.yml").read_text(encoding="utf-8")
    servicio = compose[compose.index("\n  zascarr:\n"):]
    plazo = re.search(r"^    stop_grace_period: (\d+)s$", servicio, re.M)
    assert plazo, "el servicio zascarr no fija stop_grace_period"
    assert uvicorn == 5
    assert int(plazo[1]) == 20
    assert int(plazo[1]) - uvicorn >= 10
