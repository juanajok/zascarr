"""Admisión de OPS4: cerrojo entre auxiliares y cierre durable de migración.

El `flock` de este módulo serializa auxiliares, pero no sobrevive a un reinicio
ni a la muerte del proceso. Desde D3 se añade un marcador durable
(`admision-cerrada.json`) que el auxiliar lee **con el `flock` de admisión ya
tomado**; si existe, rechaza la petición. El marcador lo escribe y retira solo
la migración, bajo los cerrojos de admisión y operaciones; no es un cerrojo por
sí mismo ni sustituye al de operaciones.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import secrets
import stat
from enum import StrEnum

NOMBRE_MARCADOR = "admision-cerrada.json"
MAX_MARCADOR = 4096
_ID = re.compile(r"[0-9a-f]{32}\Z")
_CLAVES = frozenset({"version", "id", "fase", "epoch", "motivo"})


class ResultadoCierre(StrEnum):
    """Resultado cerrado de una escritura o retirada del marcador."""

    OK = "ok"
    INCIERTO = "incierto"
    INVALIDO = "invalido"


class AdmisionCerradaError(Exception):
    """Hay un cierre durable válido y la admisión está prohibida."""

    def __init__(self, datos: dict) -> None:
        super().__init__("admisión cerrada por una migración")
        self.datos = datos


def _sin_duplicados(pares: list[tuple[str, object]]) -> dict:
    obj: dict = {}
    for clave, valor in pares:
        if clave in obj:
            raise ValueError("clave duplicada")
        obj[clave] = valor
    return obj


def _validar(datos: object) -> dict:
    if type(datos) is not dict or set(datos) != _CLAVES:
        raise ValueError("esquema del marcador inválido")
    if type(datos["version"]) is not int or datos["version"] != 1:
        raise ValueError("versión del marcador inválida")
    if not isinstance(datos["id"], str) or _ID.fullmatch(datos["id"]) is None:
        raise ValueError("id del marcador inválido")
    if datos["fase"] != "cerrada" or datos["motivo"] != "migracion":
        raise ValueError("fase o motivo del marcador inválidos")
    epoch = datos["epoch"]
    if type(epoch) is not int or not 0 <= epoch < 2**63:
        raise ValueError("epoch del marcador inválido")
    return datos


def _validar_id_epoch(id_: object, epoch: object) -> None:
    if not isinstance(id_, str) or _ID.fullmatch(id_) is None:
        raise ValueError("id inválido")
    if type(epoch) is not int or not 0 <= epoch < 2**63:
        raise ValueError("epoch inválido")


def _abrir_marcador(
    dir_fd: int,
    uid_esperado: int,
    gid_esperado: int,
    modo_esperado: int,
) -> tuple[int, dict] | None:
    """Abre y valida el marcador; `None` si no existe. Anomalías se elevan."""
    try:
        fd = os.open(
            NOMBRE_MARCADOR,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
            dir_fd=dir_fd,
        )
    except FileNotFoundError:
        return None
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != uid_esperado
            or info.st_gid != gid_esperado
            or stat.S_IMODE(info.st_mode) != modo_esperado
        ):
            raise ValueError("metadatos del marcador inválidos")
        trozos: list[bytes] = []
        total = 0
        while total <= MAX_MARCADOR:
            trozo = os.read(fd, MAX_MARCADOR + 1 - total)
            if not trozo:
                break
            trozos.append(trozo)
            total += len(trozo)
        if total > MAX_MARCADOR:
            raise ValueError("marcador demasiado grande")
        despues = os.fstat(fd)
        if (
            despues.st_size != info.st_size
            or despues.st_mtime_ns != info.st_mtime_ns
            or despues.st_ctime_ns != info.st_ctime_ns
        ):
            raise ValueError("marcador cambiado durante la lectura")
        texto = b"".join(trozos).decode("utf-8")
        datos = json.loads(
            texto,
            object_pairs_hook=_sin_duplicados,
            parse_constant=lambda _valor: (_ for _ in ()).throw(ValueError()),
        )
        return fd, _validar(datos)
    except BaseException:
        os.close(fd)
        raise


def leer_cierre_durable(
    dir_fd: int,
    uid_esperado: int = 0,
    gid_esperado: int = 0,
    modo_esperado: int = 0o600,
) -> dict | None:
    """Devuelve el cierre válido o `None`; cualquier anomalía se eleva."""
    abierto = _abrir_marcador(dir_fd, uid_esperado, gid_esperado, modo_esperado)
    if abierto is None:
        return None
    fd, datos = abierto
    os.close(fd)
    return datos


def _escribir_todo(fd: int, datos: bytes) -> None:
    visto = 0
    while visto < len(datos):
        escrito = os.write(fd, datos[visto:])
        if escrito <= 0:
            raise OSError("escritura incompleta")
        visto += escrito


def escribir_cierre_durable(
    dir_fd: int,
    id_: str,
    epoch: int,
    *,
    uid: int = 0,
    gid: int = 0,
    fsync=os.fsync,
    replace=os.replace,
) -> ResultadoCierre:
    """Publica el marcador de forma atómica; no sobrescribe uno existente."""
    _validar_id_epoch(id_, epoch)
    try:
        os.stat(NOMBRE_MARCADOR, dir_fd=dir_fd, follow_symlinks=False)
    except FileNotFoundError:
        pass
    except OSError:
        return ResultadoCierre.INVALIDO
    else:
        return ResultadoCierre.INVALIDO
    temporal = f".{NOMBRE_MARCADOR}.{secrets.token_hex(8)}"
    fd = -1
    try:
        fd = os.open(
            temporal,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=dir_fd,
        )
        datos = json.dumps(
            {
                "version": 1,
                "id": id_,
                "fase": "cerrada",
                "epoch": epoch,
                "motivo": "migracion",
            },
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        _escribir_todo(fd, datos)
        os.fchmod(fd, 0o600)
        if (uid, gid) != (os.geteuid(), os.getegid()):
            os.fchown(fd, uid, gid)
        fsync(fd)
    except BaseException:
        if fd >= 0:
            os.close(fd)
        with contextlib.suppress(OSError):
            os.unlink(temporal, dir_fd=dir_fd)
        return ResultadoCierre.INVALIDO
    os.close(fd)
    try:
        replace(temporal, NOMBRE_MARCADOR, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporal, dir_fd=dir_fd)
        return ResultadoCierre.INVALIDO
    try:
        fsync(dir_fd)
    except BaseException:
        return ResultadoCierre.INCIERTO
    return ResultadoCierre.OK


def retirar_cierre_durable(
    dir_fd: int,
    id_esperado: str,
    *,
    uid_esperado: int = 0,
    gid_esperado: int = 0,
    modo_esperado: int = 0o600,
    fsync=os.fsync,
) -> ResultadoCierre:
    """Retira el marcador si el id coincide, bajo los cerrojos del llamador."""
    if not isinstance(id_esperado, str) or _ID.fullmatch(id_esperado) is None:
        raise ValueError("id esperado inválido")
    try:
        abierto = _abrir_marcador(dir_fd, uid_esperado, gid_esperado, modo_esperado)
    except (ValueError, OSError):
        return ResultadoCierre.INVALIDO
    if abierto is None:
        return ResultadoCierre.INVALIDO
    fd, datos = abierto
    try:
        if datos["id"] != id_esperado:
            return ResultadoCierre.INVALIDO
        info = os.fstat(fd)
        try:
            actual = os.stat(NOMBRE_MARCADOR, dir_fd=dir_fd, follow_symlinks=False)
        except OSError:
            return ResultadoCierre.INVALIDO
        if (actual.st_dev, actual.st_ino) != (info.st_dev, info.st_ino):
            return ResultadoCierre.INVALIDO
        try:
            os.unlink(NOMBRE_MARCADOR, dir_fd=dir_fd)
        except OSError:
            return ResultadoCierre.INVALIDO
    finally:
        os.close(fd)
    try:
        fsync(dir_fd)
    except BaseException:
        return ResultadoCierre.INCIERTO
    return ResultadoCierre.OK


def tomar_admision(
    ruta: object,
    *,
    permitir_cierre: bool = False,
    uid_esperado: int = 0,
    gid_esperado: int = 0,
    modo_esperado: int = 0o600,
) -> int | None:
    """Toma el `flock` y comprueba el cierre durable con el cerrojo tomado.

    `None` solo significa que otro auxiliar tiene el `flock`. Un cierre válido
    lanza `AdmisionCerradaError` (liberando el `flock`); un marcador inválido eleva.
    `permitir_cierre=True` es solo para el reconciliador de recuperación.
    """
    texto = os.fsdecode(ruta) if isinstance(ruta, (bytes, bytearray)) else os.fspath(ruta)
    directorio = os.path.dirname(texto) or "."
    nombre = os.path.basename(texto)
    if not os.path.isabs(directorio) or nombre != "admision.lock":
        raise ValueError("ruta de admisión inválida")
    dir_fd = os.open(
        directorio, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    try:
        fd = os.open(
            nombre,
            os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=dir_fd,
        )
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise OSError("la admisión no es un fichero regular")
            os.fchmod(fd, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                os.close(fd)
                return None
            if not permitir_cierre:
                cierre = leer_cierre_durable(
                    dir_fd, uid_esperado, gid_esperado, modo_esperado
                )
                if cierre is not None:
                    raise AdmisionCerradaError(cierre)
        except BaseException:
            os.close(fd)
            raise
    finally:
        os.close(dir_fd)
    return fd


def liberar_admision(fd: int) -> None:
    """Cierra el descriptor; el cerrojo se libera con él."""
    os.close(fd)
