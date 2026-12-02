"""Decisión local de reentrada terminal; sin efectos ni integración con la CLI."""

from __future__ import annotations

import fcntl
import json
import os
import re
import stat
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager, ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path

from deploy.ops.admision_ops4 import NOMBRE_MARCADOR
from deploy.ops.paquete_prototipo_ops4 import verify_installed_generation
from deploy.ops.verificacion_ops4 import verificar_estado

_DIGEST = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class TerminalObservation:
    """Resultado de una lectura estricta de D5, D3 y la instalación efectiva."""

    record_id: str
    recorded_identity: str
    marker_absent: bool
    effective_identity: str | None
    effective_verified: bool
    record_revision: tuple[int, str, str] | None = None


def verify_loaded_unit(
    execute: Callable[[list[str]], tuple[int, str]], unit: str, fragment: str,
) -> bool:
    """Exige un fragmento cargado e inactivo sin overrides ni recarga pendiente."""
    expected = {
        "Id": unit,
        "LoadState": "loaded",
        "ActiveState": "inactive",
        "FragmentPath": fragment,
        "DropInPaths": "",
        "NeedDaemonReload": "no",
    }
    code, output = execute([
        "show", "--all", "--no-pager", f"--property={','.join(expected)}", "--", unit,
    ])
    if code != 0:
        return False
    observed: dict[str, str] = {}
    for line in output.splitlines():
        key, separator, value = line.partition("=")
        if not separator or key in observed or key not in expected:
            return False
        observed[key] = value
    return observed == expected


UNIDAD_FIJA = "zascarr-actualizar.service"


def verify_full_state(
    execute: Callable[[list[str]], tuple[int, str]],
    *,
    unit: str = UNIDAD_FIJA,
    fragment: str = f"/etc/systemd/system/{UNIDAD_FIJA}",
) -> bool:
    """Compone unidad cargada con el estado OPS4: trabajos, enabled y socket."""
    return verify_loaded_unit(execute, unit, fragment) and verificar_estado(
        ejecutar=execute, unidad_fija=unit,
    ).ok


def verify_effective_installation(
    verified: tuple[tuple[str, int, bytes], ...],
    destinations: Mapping[str, tuple[int, str]],
    verify_unit_state: Callable[[], bool],
    *,
    owner: int = 0,
) -> tuple[str | None, bool]:
    """Exige tanto el catálogo instalado como la comprobación de unidades."""
    identity = verify_installed_generation(verified, destinations, owner=owner)
    return identity, identity is not None and verify_unit_state() is True


_V2_KEYS = frozenset({
    "version", "id", "fase", "epoch", "sha_origen", "identidad", "motivo",
    "esquema_identidad", "sha256_manifiesto",
})
_NOMBRE_REGISTRO = "migracion.json"
_MAX_REGISTRO = 4096


def _sin_duplicados(pairs: list[tuple[str, object]]) -> dict:
    datos: dict = {}
    for clave, valor in pairs:
        if clave in datos:
            raise ValueError("clave duplicada")
        datos[clave] = valor
    return datos


def _abrir_directorio(directory: Path, owner: int) -> int:
    """Abre y acredita el directorio de estado: root y 0700, sin enlaces."""
    fd = os.open(
        os.fspath(directory),
        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
    )
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISDIR(info.st_mode) or info.st_uid != owner
            or stat.S_IMODE(info.st_mode) != 0o700
        ):
            raise ValueError("directorio de estado no acreditado")
        return fd
    except BaseException:
        os.close(fd)
        raise


def _leer_v2_fd(dir_fd: int, *, uid: int = 0, gid: int = 0) -> dict:
    """Lector estricto v2 sobre un directorio ya anclado y acreditado."""
    fd = os.open(
        _NOMBRE_REGISTRO, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
        dir_fd=dir_fd,
    )
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode) or info.st_uid != uid
            or info.st_gid != gid or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_nlink != 1 or info.st_size > _MAX_REGISTRO
        ):
            raise ValueError("metadatos del registro v2 inválidos")
        datos = os.read(fd, _MAX_REGISTRO + 1)
        if len(datos) > _MAX_REGISTRO:
            raise ValueError("registro v2 demasiado grande")
        despues = os.fstat(fd)
        if (
            (despues.st_size, despues.st_mtime_ns, despues.st_ctime_ns)
            != (info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        ):
            raise ValueError("el registro v2 cambió durante la lectura")
    finally:
        os.close(fd)
    try:
        registro = json.loads(
            datos.decode("utf-8"),
            object_pairs_hook=_sin_duplicados,
            parse_constant=lambda _valor: (_ for _ in ()).throw(ValueError()),
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("registro v2 ilegible") from exc
    if type(registro) is not dict or set(registro) != _V2_KEYS:
        raise ValueError("esquema del registro v2 inválido")
    if type(registro["version"]) is not int or registro["version"] != 2:
        raise ValueError("versión del registro v2 inválida")
    if registro["esquema_identidad"] != "ops4-generation-v1":
        raise ValueError("esquema de identidad no acreditable")
    if registro["fase"] != "migrada":
        raise ValueError("No hay un registro terminal de migración")
    if not isinstance(registro["id"], str) or not re.fullmatch(r"[0-9a-f]{32}", registro["id"]):
        raise ValueError("id del registro v2 inválido")
    for clave in ("identidad", "sha256_manifiesto"):
        valor = registro[clave]
        if not isinstance(valor, str) or not re.fullmatch(r"[0-9a-f]{64}", valor):
            raise ValueError("digest del registro v2 inválido")
    sha_origen = registro["sha_origen"]
    if not isinstance(sha_origen, str) or not re.fullmatch(r"[0-9a-f]{40}", sha_origen):
        raise ValueError("sha de origen del registro v2 inválido")
    if type(registro["epoch"]) is not int or not 0 <= registro["epoch"] < 2**63:
        raise ValueError("epoch del registro v2 inválido")
    motivo = registro["motivo"]
    if (
        not isinstance(motivo, str) or not 1 <= len(motivo) <= 64
        or not motivo.isascii()
    ):
        raise ValueError("motivo del registro v2 inválido")
    return registro


def _leer_v2(directory: Path, *, uid: int = 0, gid: int = 0) -> dict:
    """Abre el directorio acreditado y delega en el lector estricto v2."""
    dir_fd = _abrir_directorio(directory, uid)
    try:
        return _leer_v2_fd(dir_fd, uid=uid, gid=gid)
    finally:
        os.close(dir_fd)


def observe_terminal(
    directory: Path,
    verify_effective: Callable[[], tuple[str | None, bool]],
    *,
    uid: int = 0,
    gid: int = 0,
) -> TerminalObservation:
    """Lee D5 v2 y D3 desde el mismo descriptor de directorio acreditado."""
    dir_fd = _abrir_directorio(directory, uid)
    try:
        try:
            registro = _leer_v2_fd(dir_fd, uid=uid, gid=gid)
        except FileNotFoundError as exc:
            raise ValueError("No hay un registro terminal de migración") from exc
        revision = (registro["epoch"], registro["sha_origen"], registro["motivo"])
        try:
            os.stat(NOMBRE_MARCADOR, dir_fd=dir_fd, follow_symlinks=False)
        except FileNotFoundError:
            identity, verified = verify_effective()
            return TerminalObservation(
                registro["id"], registro["identidad"], True, identity, verified,
                revision,
            )
        return TerminalObservation(
            registro["id"], registro["identidad"], False, None, False, revision,
        )
    finally:
        os.close(dir_fd)


def assess_revalidated_reentry(
    requested_identity: str,
    initial: TerminalObservation,
    locked: TerminalObservation,
) -> tuple[int, str]:
    """Rechaza cambios entre observaciones; el llamador debe tomar ambos cerrojos."""
    if initial != locked or not re.fullmatch(r"[0-9a-f]{32}", locked.record_id):
        return 70, "reentrada"
    return assess_reentry(
        requested_identity=requested_identity,
        recorded_identity=locked.recorded_identity,
        marker_absent=locked.marker_absent,
        effective_identity=locked.effective_identity,
        effective_verified=locked.effective_verified,
    )


@contextmanager
def hold_existing_locks(
    operations: str, admission: str, *, owner: int = 0,
) -> Iterator[None]:
    """Toma cerrojos existentes en orden, sin crearlos ni cambiar sus permisos.

    El llamador debe acreditar previamente los directorios de ambas rutas.
    """
    with ExitStack() as stack:
        locks = []
        for path in (operations, admission):
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            stack.callback(os.close, fd)
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode) or info.st_uid != owner
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1
            ):
                raise ValueError("Cerrojo no acreditado")
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            locks.append((path, info.st_dev, info.st_ino))

        def revalidate() -> None:
            for path, dev, ino in locks:
                current = os.stat(path, follow_symlinks=False)
                if (current.st_dev, current.st_ino) != (dev, ino):
                    raise ValueError("El inodo del cerrojo cambió")

        revalidate()
        yield
        revalidate()


def check_terminal_reentry(
    requested_identity: str,
    observe: Callable[[], TerminalObservation],
    hold_locks: Callable[[], AbstractContextManager[None]],
) -> tuple[int, str]:
    """Reobserva con ambos cerrojos; no ofrece operaciones de escritura."""
    decision = (70, "reentrada")
    try:
        initial = observe()
        with hold_locks():
            decision = assess_revalidated_reentry(requested_identity, initial, observe())
    except Exception:  # noqa: BLE001 — cualquier duda debe quedar cerrada
        return 70, "reentrada"
    return decision


def check_existing_installation(
    directory: Path,
    operations: Path,
    admission: Path,
    requested_identity: str,
    verify_effective: Callable[[], tuple[str | None, bool]],
    *,
    uid: int = 0,
    gid: int = 0,
) -> tuple[int, str]:
    """Compone la reentrada de solo lectura sobre rutas ya acreditadas."""
    return check_terminal_reentry(
        requested_identity,
        lambda: observe_terminal(directory, verify_effective, uid=uid, gid=gid),
        lambda: hold_existing_locks(str(operations), str(admission), owner=uid),
    )


def assess_reentry(
    *,
    requested_identity: str | None,
    recorded_identity: str | None,
    marker_absent: bool,
    effective_identity: str | None,
    effective_verified: bool,
) -> tuple[int, str]:
    """Clasifica evidencia terminal ya leída; no acredita el host por sí sola."""
    if marker_absent is not True or not all(
        isinstance(value, str) and _DIGEST.fullmatch(value)
        for value in (requested_identity, recorded_identity)
    ):
        return 70, "reentrada"
    if requested_identity != recorded_identity:
        return 65, "generacion_distinta"
    if effective_verified is not True or effective_identity != recorded_identity:
        return 70, "reentrada"
    return 0, "sin_cambios"
