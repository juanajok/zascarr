"""Archivo seguro del registro D5 tras una migración intermedia.

No borra: renombra `migracion.json` a `migracion-<id>.json` solo si el id
coincide, no hay marcador D3 y el estado no tiene unidades activas. No toca
unidades ni la admisión.
"""
from __future__ import annotations

import os
import re
import stat
from dataclasses import dataclass

try:  # importado como paquete (pruebas, `python -m`)
    from . import admision_ops4, migracion_ops4
except ImportError:  # instalado como script suelto
    import sys

    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    import admision_ops4
    import migracion_ops4

_ID = re.compile(r"[0-9a-f]{32}\Z")
_FASES = {
    "cerrando", "neutralizando", "sustituyendo", "verificando",
    "incierta", "fallida",
}


@dataclass(frozen=True)
class Informe:
    ok: bool
    motivo: str


def archivar(
    *,
    ops4_dir: str,
    id_esperado: str,
    uid: int = 0,
    gid: int = 0,
    verificar_estado=None,
) -> Informe:
    """Archiva el registro si es seguro; `verificar_estado` es inyectable."""
    if _ID.fullmatch(id_esperado) is None:
        raise ValueError("id inválido")
    if not callable(verificar_estado):
        return Informe(False, "estado")
    dir_fd = os.open(
        ops4_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    try:
        info = os.fstat(dir_fd)
        if (
            info.st_uid != uid or info.st_gid != gid
            or stat.S_IMODE(info.st_mode) != 0o700
        ):
            return Informe(False, "directorio")
        try:
            registro = migracion_ops4.leer_fd(dir_fd, uid, gid)
        except (OSError, ValueError):
            return Informe(False, "registro")
        if registro is None:
            return Informe(False, "ausente")
        if registro["id"] != id_esperado:
            return Informe(False, "id")
        archivable = registro["fase"] in _FASES or (
            registro.get("version") == 1 and registro["fase"] == "migrada"
        )
        if not archivable:
            return Informe(False, "fase")
        try:
            if admision_ops4.leer_cierre_durable(dir_fd, uid, gid) is not None:
                return Informe(False, "marcador")
        except (OSError, ValueError):
            return Informe(False, "marcador")
        try:
            estado = verificar_estado()
        except Exception:  # noqa: BLE001 — no archivar sin evidencia
            return Informe(False, "estado")
        if getattr(estado, "ok", False) is not True:
            return Informe(False, "estado")
        destino = f"migracion-{id_esperado}.json"
        try:
            os.stat(destino, dir_fd=dir_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            return Informe(False, "existe")
        try:
            os.rename(
                migracion_ops4.NOMBRE, destino,
                src_dir_fd=dir_fd, dst_dir_fd=dir_fd,
            )
        except OSError:
            return Informe(False, "rename")
        try:
            os.fsync(dir_fd)
        except OSError:
            return Informe(False, "fsync")
        return Informe(True, "ok")
    finally:
        os.close(dir_fd)
