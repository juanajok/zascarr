"""Decisión local de reentrada terminal OPS4 (solo lectura).

Compone D5 v2, D3, el catálogo exacto, el estado real de systemd y los dos
cerrojos. No escribe ni retira D3/D5.
"""

from __future__ import annotations

import fcntl
import os
import re
import stat
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager, ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path

try:  # importado como paquete (pruebas, `python -m`)
    from .admision_ops4 import NOMBRE_MARCADOR
    from .catalogo_ops4 import (
        CATALOGO,
        DestinoAcreditado,
        verify_installed_catalogue,
        verify_installed_generation,
    )
    from .migracion_ops4 import ESQUEMA_IDENTIDAD, leer_fd
    from .verificacion_ops4 import UNIDAD_FIJA, UNIDAD_SOCKET, verificar_estado
except ImportError:  # instalado como script suelto
    import sys

    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    from admision_ops4 import NOMBRE_MARCADOR
    from catalogo_ops4 import (
        CATALOGO,
        DestinoAcreditado,
        verify_installed_catalogue,
        verify_installed_generation,
    )
    from migracion_ops4 import ESQUEMA_IDENTIDAD, leer_fd
    from verificacion_ops4 import UNIDAD_FIJA, UNIDAD_SOCKET, verificar_estado

_DIGEST = re.compile(r"[0-9a-f]{64}")
_FRAGMENTO_FIJO = f"/etc/systemd/system/{UNIDAD_FIJA}"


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
    *, dropin_permitido: str | None = None,
) -> bool:
    """Exige fragmento cargado e inactivo; admite solo la guarda conocida."""
    dropins = "" if dropin_permitido is None else dropin_permitido
    expected = {
        "Id": unit,
        "LoadState": "loaded",
        "ActiveState": "inactive",
        "FragmentPath": fragment,
        "DropInPaths": dropins,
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


def verify_full_state(
    execute: Callable[[list[str]], tuple[int, str]],
    *,
    unit: str = UNIDAD_FIJA,
    fragment: str = _FRAGMENTO_FIJO,
) -> bool:
    """Compone unidad cargada con el estado terminal: trabajos, enabled y socket."""
    guarda = f"/etc/systemd/system/{UNIDAD_FIJA}.d/zz-ops4-guarda.conf"
    if not verify_loaded_unit(execute, unit, fragment, dropin_permitido=guarda):
        return False
    if not verificar_estado(ejecutar=execute, unidad_fija=unit).ok:
        return False
    codigo, _ = execute(["is-active", "--quiet", UNIDAD_SOCKET])
    return codigo == 3


def verify_catalogue_installation(
    verified: tuple[tuple[str, int, bytes], ...],
    destinations: Mapping[str, tuple[int, str]],
    execute: Callable[[list[str]], tuple[int, str]],
    *,
    catalogo: tuple[DestinoAcreditado, ...] = CATALOGO,
    unit: str = UNIDAD_FIJA,
    fragment: str = f"/etc/systemd/system/{UNIDAD_FIJA}",
    owner: int = 0,
) -> tuple[str | None, bool]:
    """Catálogo exacto + estado completo; el fragmento debe ser del catálogo."""
    if fragment not in {destino.ruta for destino in catalogo}:
        raise ValueError("Fragmento fuera del catálogo")
    identity = verify_installed_catalogue(
        verified, destinations, catalogo=catalogo, owner=owner,
    )
    return identity, identity is not None and verify_full_state(
        execute, unit=unit, fragment=fragment,
    )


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


_NOMBRE_REGISTRO = "migracion.json"
_MAX_REGISTRO = 4096


def _sin_duplicados(pairs: list[tuple[str, object]]) -> dict:
    datos: dict = {}
    for clave, valor in pairs:
        if clave in datos:
            raise ValueError("clave duplicada")
        datos[clave] = valor
    return datos


def _abrir_directorio(directory: os.PathLike[str], owner: int) -> int:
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


def _leer_terminal(dir_fd: int, *, uid: int = 0, gid: int = 0) -> dict:
    """Lee D5 v2 terminal con el lector unificado; v1 no acredita B."""
    registro = leer_fd(dir_fd, uid=uid, gid=gid)
    if registro is None:
        raise ValueError("No hay un registro terminal de migración")
    if registro["version"] != 2 or registro["esquema_identidad"] != ESQUEMA_IDENTIDAD:
        raise ValueError("El registro no acredita una generación")
    if registro["fase"] != "migrada":
        raise ValueError("No hay un registro terminal de migración")
    return registro


def obtiene_directorio(directory: os.PathLike[str], *, uid: int = 0) -> int:
    """Expone la apertura acreditada para que el llamador la cierre."""
    return _abrir_directorio(directory, uid)


def observe_terminal(
    directory: os.PathLike[str],
    verify_effective: Callable[[], tuple[str | None, bool]],
    *,
    uid: int = 0,
    gid: int = 0,
) -> TerminalObservation:
    """Lee D5 v2 y D3 desde el mismo descriptor de directorio acreditado."""
    dir_fd = _abrir_directorio(directory, uid)
    try:
        registro = _leer_terminal(dir_fd, uid=uid, gid=gid)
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


def check_existing_installation_detailed(
    directory: Path,
    operations: Path,
    admission: Path,
    requested_identity: str,
    verify_effective: Callable[[], tuple[str | None, bool]],
    *,
    uid: int = 0,
    gid: int = 0,
) -> tuple[int, str, TerminalObservation | None]:
    """Como `check_existing_installation`, pero devuelve la observación final."""
    observaciones: list[TerminalObservation] = []

    def observe() -> TerminalObservation:
        observacion = observe_terminal(directory, verify_effective, uid=uid, gid=gid)
        observaciones.append(observacion)
        return observacion

    decision = check_terminal_reentry(
        requested_identity, observe,
        lambda: hold_existing_locks(str(operations), str(admission), owner=uid),
    )
    return decision[0], decision[1], (observaciones[-1] if observaciones else None)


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
