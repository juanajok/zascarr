"""Firma SSH del PO que aprueba un manifiesto OPS4.

El canal independiente del manifiesto es una firma `ssh-keygen -Y sign` hecha
por el PO con una clave que no está en el equipo. Aquí solo viven las claves
públicas, fijadas en el código y revisadas con el SHA que las cambia
(docs/design/especificacion-ops4-firma-manifiesto.md).
"""
from __future__ import annotations

import base64
import binascii
import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterable

#: La modificación de esta lista exige el dictamen de SecOps del SHA final.
CLAVES_PO: tuple[str, ...] = (
    "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIMpzr1xpZolkSk13BLhrH/WX1ioAQ4ICPM8kNUoFd58i zascarr-po",
)

ESPACIO = "zascarr-ops4-manifiesto"
IDENTIDAD = "zascarr-po"
_TIPO = "ssh-ed25519"
_PATH = "/usr/sbin:/usr/bin:/sbin:/bin"
_PLAZO_S = 10


def validar_claves(claves: Iterable[str]) -> None:
    """Eleva `ValueError` ante una clave que no sea ed25519 válida o repetida."""
    vistas: set[str] = set()
    for clave in claves:
        if not isinstance(clave, str) or "\n" in clave or "\r" in clave or "\0" in clave:
            raise ValueError("clave inválida")
        partes = clave.split()
        if len(partes) < 2 or partes[0] != _TIPO:
            raise ValueError("solo se admiten claves ssh-ed25519")
        try:
            bruto = base64.b64decode(partes[1], validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("clave en base64 inválida") from exc
        # El blob empieza por la cadena SSH con el tipo de clave.
        if not bruto.startswith(len(_TIPO).to_bytes(4, "big") + _TIPO.encode("ascii")):
            raise ValueError("el contenido no es una clave ssh-ed25519")
        if partes[1] in vistas:
            raise ValueError("clave repetida")
        vistas.add(partes[1])


def _escribir(ruta: str, datos: bytes) -> None:
    fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        visto = 0
        while visto < len(datos):
            visto += os.write(fd, datos[visto:])
    finally:
        os.close(fd)


def verificar(datos: bytes, firma: bytes, *, claves: tuple[str, ...] = CLAVES_PO) -> bool:
    """`True` solo si una clave de `claves` firmó `datos` en el namespace OPS4."""
    if not claves:
        return False
    try:
        validar_claves(claves)
    except ValueError:
        return False
    directorio = tempfile.mkdtemp(prefix="ops4-firma-")
    try:
        permitidas = os.path.join(directorio, "allowed_signers")
        ruta_firma = os.path.join(directorio, "manifiesto.sig")
        lineas = "".join(
            f'{IDENTIDAD} namespaces="{ESPACIO}" {" ".join(clave.split()[:2])}\n'
            for clave in claves
        )
        _escribir(permitidas, lineas.encode("ascii"))
        _escribir(ruta_firma, firma)
        proceso = subprocess.run(
            [
                "ssh-keygen", "-Y", "verify", "-f", permitidas,
                "-I", IDENTIDAD, "-n", ESPACIO, "-s", ruta_firma,
            ],
            input=datos,
            env={"PATH": _PATH, "LC_ALL": "C", "HOME": "/nonexistent"},
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=_PLAZO_S, check=False,
        )
        return proceso.returncode == 0
    except (OSError, ValueError, UnicodeError, subprocess.SubprocessError):
        return False
    finally:
        shutil.rmtree(directorio, ignore_errors=True)
