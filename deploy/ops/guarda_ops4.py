"""M4: guarda persistente de systemd ligada al cierre durable D3.

Instala un `drop-in` por unidad que impide arrancarla mientras exista el
marcador `admision-cerrada.json`. La guarda es independiente de `/run`, se
recarga systemd y se verifica que está cargada. No sustituye artefactos.
"""

from __future__ import annotations

import contextlib
import os
import re
import stat

try:  # importado como paquete (pruebas, `python -m`)
    from .sustitucion_ops4 import Resultado, sustituir_fichero
except ImportError:  # instalado como script suelto
    import sys

    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    from sustitucion_ops4 import Resultado, sustituir_fichero

BASE = "/etc/systemd/system"
MARCADOR = "/var/lib/zascarr/ops4/admision-cerrada.json"
UNIDADES = (
    "zascarr-actualizar.service",
    "zascarr-actualizar.socket",
    "zascarr-actualizar@.service",
    "zascarr-actualizar-trabajo@.service",
)
NOMBRE = "zz-ops4-guarda.conf"


class Informe:
    def __init__(self, ok: bool, motivo: str) -> None:
        self.ok = ok
        self.motivo = motivo

    def __eq__(self, otro: object) -> bool:
        return (
            isinstance(otro, Informe)
            and (self.ok, self.motivo) == (otro.ok, otro.motivo)
        )


def contenido(marcador: str = MARCADOR) -> bytes:
    """Drop-in que condiciona el arranque a que no exista el marcador."""
    if (
        not isinstance(marcador, str)
        or re.fullmatch(r"/[A-Za-z0-9_./-]+", marcador) is None
        or marcador.startswith("//")
        or os.path.normpath(marcador) != marcador
    ):
        raise ValueError("ruta de marcador no representable en systemd")
    return f"[Unit]\nConditionPathExists=!{marcador}\n".encode("ascii")


def _directorio(base: str, unidad: str, uid: int) -> str:
    ruta = os.path.join(base, f"{unidad}.d")
    with contextlib.suppress(FileExistsError):
        os.mkdir(ruta, 0o755)
    info = os.stat(ruta, follow_symlinks=False)
    if (
        not stat.S_ISDIR(info.st_mode) or info.st_uid != uid
        or stat.S_IMODE(info.st_mode) != 0o755
    ):
        raise ValueError("directorio de guarda no acreditado")
    return ruta


def instalar(
    *, base: str = BASE, marcador: str = MARCADOR,
    unidades: tuple[str, ...] = UNIDADES, uid: int = 0, gid: int = 0,
) -> Informe:
    """Crea el drop-in en cada unidad y comprueba bytes, modo y dueño."""
    try:
        datos = contenido(marcador)
        for unidad in unidades:
            directorio = _directorio(base, unidad, uid)
            resultado = sustituir_fichero(
                directorio, NOMBRE, datos, modo=0o644, uid=uid, gid=gid,
            )
            if resultado is not Resultado.OK:
                return Informe(False, "escritura")
            ruta = os.path.join(directorio, NOMBRE)
            info = os.stat(ruta, follow_symlinks=False)
            if (
                not stat.S_ISREG(info.st_mode) or info.st_uid != uid
                or info.st_gid != gid or stat.S_IMODE(info.st_mode) != 0o644
                or info.st_nlink != 1
            ):
                return Informe(False, "metadatos")
            with open(ruta, "rb") as stream:
                if stream.read() != datos:
                    return Informe(False, "contenido")
    except (OSError, ValueError):
        return Informe(False, "instalacion")
    return Informe(True, "ok")


def verificar(
    ejecutar, *, base: str = BASE, marcador: str = MARCADOR,
    unidades: tuple[str, ...] = UNIDADES,
) -> bool:
    """Exige el drop-in cargado y con el contenido de la guarda."""
    for unidad in unidades:
        ruta = os.path.join(base, f"{unidad}.d", NOMBRE)
        try:
            with open(ruta, "rb") as stream:
                if stream.read() != contenido(marcador):
                    return False
        except (OSError, ValueError):
            return False
        try:
            if "@" in unidad:
                codigo, salida = ejecutar(["cat", unidad])
            else:
                codigo, salida = ejecutar(
                    ["show", "--value", "-p", "DropInPaths", unidad],
                )
        except Exception:  # noqa: BLE001
            return False
        if codigo != 0 or not isinstance(salida, str):
            return False
        encontrada = (
            f"# {ruta}" in salida.splitlines() if "@" in unidad else ruta in salida.split()
        )
        if not encontrada:
            return False
    return True
