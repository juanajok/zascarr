"""#1696: la carpeta de registros es de ZascArr, no de root, y los registros llegan al disco."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
ENTRYPOINT = RAIZ / "docker-entrypoint.sh"
BOOTSTRAP = RAIZ / "bootstrap.sh"

#: Sustitutos de las órdenes que exigen root. `stat` da el dueño que pida la prueba; el resto
#: se anota.
_ORDENES = {
    "python3": "exit 0",                       # sin puerta de enlace: no se toca /etc/hosts
    "id": 'echo "1000"',
    "stat": 'echo "$DUENO"',
    "chown": 'echo "chown $*" >> "$ANOTADO"; exit "$FALLA"',
    "chmod": 'echo "chmod $*" >> "$ANOTADO"; exit "$FALLA"',
    "setpriv": 'echo "arranca" >> "$ANOTADO"',
}


def _arrancar(tmp_path: Path, carpeta: Path, *, dueno: int = 0,
              falla: int = 0) -> tuple[list[str], str]:
    """Ejecuta el entrypoint con `carpeta` como registros. Devuelve lo anotado y su salida."""
    ordenes = tmp_path / "ordenes"
    ordenes.mkdir()
    for nombre, cuerpo in _ORDENES.items():
        (ordenes / nombre).write_text(f"#!/bin/sh\n{cuerpo}\n", encoding="utf-8")
        (ordenes / nombre).chmod(0o755)
    anotado = tmp_path / "anotado"
    r = subprocess.run(
        ["/bin/sh", str(ENTRYPOINT), "app"], capture_output=True, text=True, timeout=20,
        env={"PATH": f"{ordenes}:{os.environ['PATH']}", "LOG_DIR": str(carpeta),
             "EXPORT_PATH": str(tmp_path / "sin-exportacion"), "PUID": "1000", "PGID": "1000",
             "DUENO": str(dueno), "FALLA": str(falla), "ANOTADO": str(anotado)})
    assert r.returncode == 0, r.stderr
    return anotado.read_text(encoding="utf-8").splitlines(), r.stdout + r.stderr


def test_cede_la_carpeta_de_registros_creada_por_docker(tmp_path):
    """Regresión: quedaba de root, la app no podía escribir y los registros no se guardaban.

    Cubre las instalaciones que ya existen: se corrige al arrancar la versión nueva."""
    carpeta = tmp_path / "registros con espacios"
    carpeta.mkdir()
    ordenes, _ = _arrancar(tmp_path, carpeta)
    assert ordenes == [f"chown zascarr:zascarr {carpeta}", f"chmod 700 {carpeta}", "arranca"]


@pytest.mark.parametrize("caso", ["con contenido", "de otro usuario", "enlace", "inexistente"])
def test_no_toca_una_carpeta_de_registros_que_no_dejo_docker(tmp_path, caso):
    carpeta = tmp_path / "logs"
    if caso == "enlace":
        (tmp_path / "otra").mkdir()
        carpeta.symlink_to(tmp_path / "otra")
    elif caso != "inexistente":
        carpeta.mkdir()
    if caso == "con contenido":
        (carpeta / ".oculto").write_text("de alguien", encoding="utf-8")
    ordenes, _ = _arrancar(tmp_path, carpeta, dueno=1234 if caso == "de otro usuario" else 0)
    assert ordenes == ["arranca"]


def test_arranca_aunque_no_se_pueda_ceder_la_carpeta_de_registros(tmp_path):
    """Sin registros en disco ZascArr funciona igual: arranca y lo deja dicho, sin la ruta."""
    carpeta = tmp_path / "logs"
    carpeta.mkdir()
    ordenes, salida = _arrancar(tmp_path, carpeta, falla=1)
    assert ordenes[-1] == "arranca"
    assert "carpeta de registros" in salida
    assert str(carpeta) not in salida


def test_el_instalador_crea_la_carpeta_de_registros_y_la_cede():
    """Regresión: no la creaba y la creaba Docker, como root."""
    texto = BOOTSTRAP.read_text(encoding="utf-8")
    creadas = next(li for li in texto.splitlines()
                   if li.startswith('mkdir -p "${ZASCARR_DATA_DIR}/"{'))
    assert "logs" in creadas.partition("{postgres")[2].partition("}")[0].split(",")
    cesion = 'chown -R "${RESOLVED_UID}:${RESOLVED_GID}" "${ZASCARR_DATA_DIR}/logs"'
    assert texto.index(creadas) < texto.index(cesion)
