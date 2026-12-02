"""GEN-04 y GEN-05: decisión local, sin acceso al host."""

from __future__ import annotations

import fcntl
import json
import os
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import pytest

from deploy.ops import cerrojo_ops4
from deploy.ops.paquete_prototipo_ops4 import DestinoAcreditado, generation_identity
from deploy.ops.reentrada_prototipo_ops4 import (
    TerminalObservation,
    assess_reentry,
    assess_revalidated_reentry,
    check_existing_installation,
    check_terminal_reentry,
    hold_existing_locks,
    observe_terminal,
    verify_catalogue_installation,
    verify_effective_installation,
    verify_full_state,
    verify_loaded_unit,
)


def _execute_estado_ok(unit: str, fragment: str):
    def execute(args: list[str]) -> tuple[int, str]:
        if args[0] == "show":
            return 0, (
                f"Id={unit}\nFragmentPath={fragment}\nLoadState=loaded\n"
                f"ActiveState=inactive\nDropInPaths=/etc/systemd/system/{unit}.d/"
                "zz-ops4-guarda.conf\nNeedDaemonReload=no\n"
            )
        if args[0] == "is-active":
            return 3, ""
        if args[0] == "is-enabled":
            return 0, "static"
        return 0, ""
    return execute


@pytest.mark.parametrize("caso", ["ok", "deriva", "fragmento"])
def test_catalogo_y_estado_se_componen(tmp_path: Path, caso: str) -> None:
    catalogo = (
        DestinoAcreditado("uno", str(tmp_path / "uno.service"), 0o644),
        DestinoAcreditado("dos", str(tmp_path / "dos.conf"), 0o755),
    )
    verified = (("uno", 0o644, b"a"), ("dos", 0o755, b"b"))
    for clave, modo, payload in verified:
        destino = next(d for d in catalogo if d.identificador == clave)
        path = Path(destino.ruta)
        path.write_bytes(b"c" if caso == "deriva" and clave == "dos" else payload)
        path.chmod(modo)
    fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        destinations = {clave: (fd, os.path.basename(ruta)) for clave, ruta in (
            ("uno", catalogo[0].ruta), ("dos", catalogo[1].ruta),
        )}
        fragment = catalogo[0].ruta if caso != "fragmento" else str(tmp_path / "otro")
        if caso == "fragmento":
            with pytest.raises(ValueError, match="Fragmento"):
                verify_catalogue_installation(
                    verified, destinations,
                    _execute_estado_ok("zascarr-actualizar.service", catalogo[0].ruta),
                    catalogo=catalogo, fragment=fragment, owner=os.geteuid(),
                )
            return
        resultado = verify_catalogue_installation(
            verified, destinations,
            _execute_estado_ok("zascarr-actualizar.service", catalogo[0].ruta),
            catalogo=catalogo, fragment=fragment, owner=os.geteuid(),
        )
        if caso == "fragmento":
            pytest.fail("El fragmento fuera del catálogo debe elevar")
        esperado = ((generation_identity(verified), True) if caso == "ok"
                    else (None, False))
        assert resultado == esperado
    finally:
        os.close(fd)


@pytest.mark.parametrize(
    "job", ["", "No jobs running.", "481 zascarr-actualizar.service start running"],
)
def test_full_state_includes_jobs_enabled_and_socket(job: str) -> None:
    unit = "zascarr-actualizar.service"
    fragment = f"/etc/systemd/system/{unit}"

    def execute(args: list[str]) -> tuple[int, str]:
        if args[0] == "show":
            return 0, (
                f"Id={unit}\nFragmentPath={fragment}\nLoadState=loaded\n"
                f"ActiveState=inactive\nDropInPaths=/etc/systemd/system/{unit}.d/"
                "zz-ops4-guarda.conf\nNeedDaemonReload=no\n"
            )
        if args[0] == "is-active":
            return 3, ""
        if args[0] == "is-enabled":
            return 0, "static"
        if args[0] == "list-jobs":
            return 0, job
        if args[0] == "list-units":
            return 0, ""
        raise AssertionError(args)

    assert verify_full_state(execute, unit=unit) is (job in {"", "No jobs running."})


@pytest.mark.parametrize("socket_code", [0, 1, 2])
def test_full_state_exige_socket_inactivo(socket_code: int) -> None:
    unit = "zascarr-actualizar.service"
    fragment = f"/etc/systemd/system/{unit}"

    def execute(args: list[str]) -> tuple[int, str]:
        if args[0] == "show":
            return 0, (
                f"Id={unit}\nFragmentPath={fragment}\nLoadState=loaded\n"
                f"ActiveState=inactive\nDropInPaths=/etc/systemd/system/{unit}.d/"
                "zz-ops4-guarda.conf\nNeedDaemonReload=no\n"
            )
        if args[0] == "is-active":
            return (3, "") if unit in args else (socket_code, "")
        if args[0] == "is-enabled":
            return 0, "static"
        return 0, ""

    assert verify_full_state(execute, unit=unit) is False


def test_full_state_rejects_enabled_unit() -> None:
    unit = "zascarr-actualizar.service"
    fragment = f"/etc/systemd/system/{unit}"

    def execute(args: list[str]) -> tuple[int, str]:
        if args[0] == "show":
            return 0, (
                f"Id={unit}\nFragmentPath={fragment}\nLoadState=loaded\n"
                f"ActiveState=inactive\nDropInPaths=/etc/systemd/system/{unit}.d/"
                "zz-ops4-guarda.conf\nNeedDaemonReload=no\n"
            )
        if args[0] == "is-active":
            return 3, ""
        if args[0] == "is-enabled":
            return 0, "enabled"
        if args[0] == "list-jobs":
            return 0, ""
        return 0, ""

    assert verify_full_state(execute, unit=unit) is False


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("", ""),
        ("Id", "otra.service"),
        ("DropInPaths", "/override"),
        ("NeedDaemonReload", "yes"),
        ("ActiveState", "activating"),
        ("LoadState", "masked"),
        ("FragmentPath", None),
        ("duplicate", "Id=zascarr-actualizar.service"),
    ],
)
def test_loaded_unit_rejects_each_inconsistent_property(key: str, value: str | None) -> None:
    unit = "zascarr-actualizar.service"
    fragment = f"/etc/systemd/system/{unit}"

    def execute(args: list[str]) -> tuple[int, str]:
        assert args[0] == "show"
        properties = {
            "Id": unit, "FragmentPath": fragment, "LoadState": "loaded",
            "ActiveState": "inactive", "DropInPaths": "", "NeedDaemonReload": "no",
        }
        if key in properties:
            if value is None:
                del properties[key]
            else:
                properties[key] = value
        lines = [f"{name}={item}" for name, item in properties.items()]
        if key == "duplicate":
            lines.append(str(value))
        return 0, "\n".join(lines)

    assert verify_loaded_unit(execute, unit, fragment) is (key == "")


def registro_v2(**extra):
    base = {
        "version": 2, "id": "a" * 32, "fase": "migrada", "epoch": 1,
        "sha_origen": "b" * 40, "identidad": IDENTITY, "motivo": "ok",
        "esquema_identidad": "ops4-generation-v1", "sha256_manifiesto": "d" * 64,
    }
    base.update(extra)
    return base


def test_terminal_observation_rejects_v1_and_unknown_scheme(tmp_path: Path) -> None:
    record = tmp_path / "migracion.json"
    historical = {
        "version": 1, "id": "a" * 32, "fase": "migrada", "epoch": 1,
        "sha_origen": "b" * 40, "identidad": IDENTITY, "motivo": "ok",
    }
    for datos in (historical, registro_v2(esquema_identidad="otro-esquema")):
        with pytest.raises(ValueError):
            record.write_text(json.dumps(datos), encoding="utf-8")
            record.chmod(0o600)
            observe_terminal(
                tmp_path, lambda: (IDENTITY, True),
                uid=os.geteuid(), gid=os.getegid(),
            )


@pytest.mark.parametrize("case", ["ok", "marker", "missing", "invalid", "nonterminal"])
def test_terminal_observation_reads_real_record_and_marker(tmp_path: Path, case: str) -> None:
    record = tmp_path / "migracion.json"
    if case != "missing":
        extra = {"invalid": {"identidad": []}, "nonterminal": {"fase": "incierta"}}.get(case, {})
        record.write_text(json.dumps(registro_v2(**extra)), encoding="utf-8")
        record.chmod(0o600)
    if case == "marker":
        (tmp_path / "admision-cerrada.json").symlink_to("ausente")

    def verify() -> tuple[str | None, bool]:
        assert case == "ok"
        return IDENTITY, True

    def observe() -> TerminalObservation:
        return observe_terminal(tmp_path, verify, uid=os.geteuid(), gid=os.getegid())

    if case in {"ok", "marker"}:
        result = observe()
        assert result.marker_absent is (case == "ok")
        assert result.effective_verified is (case == "ok")
    else:
        with pytest.raises(ValueError):
            observe()


@pytest.mark.parametrize("caso", ["claves_incompletas", "duplicadas", "modo", "motivo"])
def test_lector_v2_estricto(tmp_path: Path, caso: str) -> None:
    record = tmp_path / "migracion.json"
    if caso == "claves_incompletas":
        datos = {clave: valor for clave, valor in registro_v2().items()
                 if clave not in {"esquema_identidad", "sha256_manifiesto"}}
        record.write_text(json.dumps(datos), encoding="utf-8")
    elif caso == "duplicadas":
        texto = json.dumps(registro_v2())
        record.write_text(texto[:-1] + ', "id": "' + "a" * 32 + '"}', encoding="utf-8")
    elif caso == "modo":
        record.write_text(json.dumps(registro_v2()), encoding="utf-8")
        record.chmod(0o644)
    else:
        record.write_text(json.dumps(registro_v2(motivo=[])), encoding="utf-8")
    record.chmod(0o600) if caso != "modo" else None
    with pytest.raises(ValueError):
        observe_terminal(
            tmp_path, lambda: (IDENTITY, True),
            uid=os.geteuid(), gid=os.getegid(),
        )


def test_excepcion_inesperada_se_cierra_como_reentrada(tmp_path: Path) -> None:
    def observe() -> TerminalObservation:
        raise RuntimeError("fallo no previsto")

    @contextmanager
    def hold_locks():
        yield

    assert check_terminal_reentry(IDENTITY, observe, hold_locks) == (70, "reentrada")


def test_marcador_regular_bloquea_sin_verificar_ni_escribir(tmp_path: Path) -> None:
    record = tmp_path / "migracion.json"
    payload = json.dumps(registro_v2()).encode()
    record.write_bytes(payload)
    record.chmod(0o600)
    (tmp_path / "admision-cerrada.json").write_text("{}", encoding="utf-8")
    llamado = []
    result = check_terminal_reentry(
        IDENTITY,
        lambda: observe_terminal(
            tmp_path, lambda: llamado.append(True) or (IDENTITY, True),
            uid=os.geteuid(), gid=os.getegid(),
        ),
        lambda: _nulo(),
    )
    assert result == (70, "reentrada") and llamado == []
    assert record.read_bytes() == payload


@contextmanager
def _nulo():
    yield


@pytest.mark.parametrize("drift", ["none", "disk", "systemd", "record"])
def test_terminal_reentry_combines_disk_and_both_locks(tmp_path: Path, drift: str) -> None:
    artifact = tmp_path / "shim.service"
    artifact.write_bytes(b"old")
    artifact.chmod(0o644)
    verified = (("shim", 0o644, b"old"),)
    identity = generation_identity(verified)
    record = tmp_path / "migracion.json"
    payload = json.dumps({
        "version": 2, "id": "a" * 32, "fase": "migrada", "epoch": 1,
        "sha_origen": "b" * 40, "identidad": identity, "motivo": "ok",
        "esquema_identidad": "ops4-generation-v1", "sha256_manifiesto": "d" * 64,
    }).encode()
    record.write_bytes(payload)
    record.chmod(0o600)
    before = record.stat()
    operations, admission = tmp_path / "ops", tmp_path / "adm"
    for path in (operations, admission):
        path.touch(mode=0o600)
    reads = 0

    def verify() -> tuple[str | None, bool]:
        nonlocal reads, before, payload
        reads += 1
        if reads == 1 and drift == "record":
            record_data = json.loads(payload)
            record_data["epoch"] += 1
            payload = json.dumps(record_data).encode()
            record.write_bytes(payload)
            before = record.stat()
        if reads == 2:
            for path in (operations, admission):
                with path.open("rb") as probe, pytest.raises(BlockingIOError):
                    fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if drift == "disk":
                artifact.write_bytes(b"new")

        def execute(args: list[str]) -> tuple[int, str]:
            assert args[0] == "show"
            reload = "yes" if drift == "systemd" and reads == 2 else "no"
            return 0, (
                f"Id={artifact.name}\nFragmentPath={artifact}\n"
                "LoadState=loaded\nActiveState=inactive\n"
                f"DropInPaths=\nNeedDaemonReload={reload}\n"
            )

        fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            return verify_effective_installation(
                verified,
                {"shim": (fd, artifact.name)},
                lambda: verify_loaded_unit(execute, artifact.name, str(artifact)),
                owner=os.geteuid(),
            )
        finally:
            os.close(fd)

    result = check_existing_installation(
        tmp_path, operations, admission, identity, verify, uid=os.geteuid(), gid=os.getegid(),
    )
    assert result == ((70, "reentrada") if drift != "none" else (0, "sin_cambios"))
    assert reads == 2
    after = record.stat()
    assert (after.st_ino, after.st_mtime_ns, after.st_ctime_ns) == (
        before.st_ino, before.st_mtime_ns, before.st_ctime_ns,
    )
    assert record.read_bytes() == payload
    assert set(tmp_path.iterdir()) == {record, operations, admission, artifact}


def test_reentry_respects_existing_operations_lock(tmp_path: Path) -> None:
    operations = tmp_path / "ops"
    admission = tmp_path / "adm"
    admission.touch(mode=0o600)
    fd = cerrojo_ops4.tomar(str(operations))
    assert fd is not None
    try:
        with pytest.raises(BlockingIOError), hold_existing_locks(
            str(operations), str(admission), owner=os.geteuid(),
        ):
            pytest.fail("No debe entrar mientras el migrador tiene el cerrojo")
    finally:
        cerrojo_ops4.liberar(fd)

    with hold_existing_locks(str(operations), str(admission), owner=os.geteuid()):
        assert cerrojo_ops4.tomar(str(operations)) is None


@pytest.mark.parametrize("case", ["ok", "missing", "busy", "replaced"])
def test_existing_locks_fail_closed_and_release_operations(tmp_path: Path, case: str) -> None:
    operations, admission = tmp_path / "ops", tmp_path / "adm"
    for path in (operations, admission):
        if case != "missing" or path == operations:
            path.touch(mode=0o600)
    with operations.open("rb") as probe:
        if case in {"ok", "replaced"}:
            def run() -> None:
                with hold_existing_locks(str(operations), str(admission), owner=os.geteuid()):
                    with pytest.raises(BlockingIOError):
                        fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    if case == "replaced":
                        admission.rename(tmp_path / "old-adm")
                        admission.touch(mode=0o600)

            if case == "replaced":
                with pytest.raises(ValueError, match="inodo"):
                    run()
            else:
                run()
        elif case == "busy":
            with admission.open("rb") as held:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
                with pytest.raises(BlockingIOError), hold_existing_locks(
                    str(operations), str(admission), owner=os.geteuid(),
                ):
                    pytest.fail("No debe entrar con admisión ocupada")
        else:
            with pytest.raises(FileNotFoundError), hold_existing_locks(
                str(operations), str(admission), owner=os.geteuid(),
            ):
                pytest.fail("No debe crear un cerrojo ausente")
            assert not admission.exists()
        fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)

IDENTITY = "a" * 64


@pytest.mark.parametrize("fail", [False, True])
def test_observes_again_inside_lock_and_releases_on_error(fail: bool) -> None:
    events: list[str] = []

    @contextmanager
    def hold_locks():
        events.append("lock")
        try:
            yield
        finally:
            events.append("unlock")

    def observe() -> TerminalObservation:
        events.append("read")
        if fail and "lock" in events:
            raise OSError("lectura no disponible")
        return TerminalObservation("a" * 32, IDENTITY, True, IDENTITY, True)

    expected = (70, "reentrada") if fail else (0, "sin_cambios")
    assert check_terminal_reentry(IDENTITY, observe, hold_locks) == expected
    assert events == ["read", "lock", "read", "unlock"]


@pytest.mark.parametrize("changes", [{}, {"record_id": "b" * 32}, {"marker_absent": False},
                                     {"effective_identity": "c" * 64},
                                     {"record_revision": (2, "b" * 40, "ok")}])
def test_reentry_detects_changes_under_locks(changes: dict) -> None:
    initial = TerminalObservation("a" * 32, IDENTITY, True, IDENTITY, True)
    expected = (70, "reentrada") if changes else (0, "sin_cambios")
    assert assess_revalidated_reentry(IDENTITY, initial, replace(initial, **changes)) == expected


@pytest.mark.parametrize(
    ("requested", "marker_absent", "effective_verified", "expected"),
    [
        (IDENTITY, True, True, (0, "sin_cambios")),
        ("b" * 64, True, True, (65, "generacion_distinta")),
        (IDENTITY, True, False, (70, "reentrada")),
        (IDENTITY, False, True, (70, "reentrada")),
        ("b" * 64, False, True, (70, "reentrada")),
        (None, True, True, (70, "reentrada")),
    ],
)
def test_reentry_requires_coherent_evidence(
    requested, marker_absent, effective_verified, expected
):
    assert assess_reentry(
        requested_identity=requested,
        recorded_identity=IDENTITY,
        marker_absent=marker_absent,
        effective_identity=IDENTITY,
        effective_verified=effective_verified,
    ) == expected


@pytest.mark.parametrize("effective", [None, "b" * 64])
def test_reentry_rejects_missing_or_different_effective_identity(effective: str | None) -> None:
    assert assess_reentry(
        requested_identity=IDENTITY,
        recorded_identity=IDENTITY,
        marker_absent=True,
        effective_identity=effective,
        effective_verified=True,
    ) == (70, "reentrada")
