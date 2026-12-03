"""M4: guarda persistente de systemd ligada al cierre durable D3.

Instala un `drop-in` por unidad que impide arrancarla mientras exista el
marcador `admision-cerrada.json`. La guarda es independiente de `/run`, se
recarga systemd y se verifica que está cargada. No sustituye artefactos.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import stat
import subprocess
from collections.abc import Callable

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

#: Unidades cuya lista efectiva de condiciones debe contener la guarda. Las dos
#: sondas de plantilla ven los drop-ins de plantilla, prefijo y tipo que
#: heredaría cualquier instancia (especificacion-ops4-barrera-efectiva.md).
UNIDADES_EFECTIVAS = (
    "zascarr-actualizar.service",
    "zascarr-actualizar.socket",
    "zascarr-actualizar@ops4-sonda.service",
    "zascarr-actualizar-trabajo@" + "0" * 32 + ".service",
)
#: Directorios de unidades de systemd donde puede vivir un drop-in.
DIRECTORIOS_UNIDADES = (
    "/etc/systemd/system.control", "/run/systemd/system.control",
    "/run/systemd/transient", "/run/systemd/generator.early",
    "/etc/systemd/system", "/etc/systemd/system.attached",
    "/run/systemd/system", "/run/systemd/generator",
    "/usr/local/lib/systemd/system", "/usr/lib/systemd/system",
    "/run/systemd/generator.late",
)
_DROPIN_INSTANCIA = re.compile(r"zascarr-actualizar[A-Za-z0-9_-]*@[^.].*\.(service|socket)\.d\Z")
_PREFIJO_OBJETO = "/org/freedesktop/systemd1/unit/"
_ENTORNO = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"}
_PLAZO_S = 10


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


def _busctl(argumentos: list[str]) -> str:
    proceso = subprocess.run(
        ["busctl", *argumentos], env=dict(_ENTORNO), stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=_PLAZO_S,
        check=False,
    )
    if proceso.returncode != 0:
        raise OSError("busctl falló")
    return proceso.stdout.decode("utf-8", errors="strict")


def consultar_condiciones(unidad: str) -> list[tuple]:
    """Condiciones efectivas de `unidad` según systemd (propiedad D-Bus)."""
    salida = _busctl([
        "call", "org.freedesktop.systemd1", "/org/freedesktop/systemd1",
        "org.freedesktop.systemd1.Manager", "LoadUnit", "s", unidad,
    ]).split()
    if len(salida) != 2 or salida[0] != "o":
        raise ValueError("respuesta de LoadUnit inesperada")
    ruta = salida[1].strip('"')
    if not ruta.startswith(_PREFIJO_OBJETO) or re.fullmatch(r"[A-Za-z0-9_/]+", ruta) is None:
        raise ValueError("ruta de objeto inesperada")
    datos = json.loads(_busctl([
        "--json=short", "get-property", "org.freedesktop.systemd1", ruta,
        "org.freedesktop.systemd1.Unit", "Conditions",
    ]))
    if not isinstance(datos, dict) or datos.get("type") != "a(sbbsi)":
        raise ValueError("tipo de Conditions inesperado")
    condiciones = []
    for elemento in datos.get("data", ()):
        if (
            not isinstance(elemento, list) or len(elemento) != 5
            or not isinstance(elemento[0], str) or type(elemento[1]) is not bool
            or type(elemento[2]) is not bool or not isinstance(elemento[3], str)
            or type(elemento[4]) is not int
        ):
            raise ValueError("condición inesperada")
        condiciones.append(tuple(elemento))
    return condiciones


def _hay_dropin_de_instancia(directorios: tuple[str, ...]) -> bool:
    for directorio in directorios:
        try:
            nombres = os.listdir(directorio)
        except FileNotFoundError:
            continue
        if any(_DROPIN_INSTANCIA.fullmatch(nombre) for nombre in nombres):
            return True
    return False


def verificar_efectiva(
    *, marcador: str = MARCADOR,
    consultar: Callable[[str], list] = consultar_condiciones,
    unidades: tuple[str, ...] = UNIDADES_EFECTIVAS,
    directorios: tuple[str, ...] = DIRECTORIOS_UNIDADES,
) -> Informe:
    """La guarda está en la lista efectiva de condiciones de cada unidad."""
    guarda = ("ConditionPathExists", False, True, marcador)
    for unidad in unidades:
        try:
            condiciones = consultar(unidad)
        except Exception:  # noqa: BLE001 — sin lectura fiable no hay barrera
            return Informe(False, "guarda_ilegible")
        if not any(tuple(c[:4]) == guarda for c in condiciones):
            return Informe(False, "guarda_anulada")
    try:
        if _hay_dropin_de_instancia(directorios):
            return Informe(False, "dropin_de_instancia")
    except OSError:
        return Informe(False, "guarda_ilegible")
    return Informe(True, "ok")


def verificar(
    ejecutar, *, base: str = BASE, marcador: str = MARCADOR,
    unidades: tuple[str, ...] = UNIDADES,
    efectiva: Callable[[], Informe] | None = None,
) -> bool:
    """Exige el drop-in cargado, con el contenido de la guarda y efectivo."""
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
    try:
        informe = efectiva() if efectiva is not None else verificar_efectiva(marcador=marcador)
    except Exception:  # noqa: BLE001
        return False
    return getattr(informe, "ok", False) is True
