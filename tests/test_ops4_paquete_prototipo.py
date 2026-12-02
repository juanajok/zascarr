"""GEN-06: verificación local de bytes, sin tocar el host."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

from deploy.ops import catalogo_ops4
from deploy.ops.identidad_ops4 import ARTEFACTOS
from deploy.ops.paquete_prototipo_ops4 import (
    CATALOGO,
    DestinoAcreditado,
    generation_identity,
    open_package_directory,
    read_package,
    verify_installed_artifact,
    verify_installed_catalogue,
    verify_installed_generation,
    verify_package,
)


@pytest.mark.parametrize("case", ["ok", "content", "mode", "symlink", "longer", "missing"])
def test_installed_artifact_detects_drift(tmp_path: Path, case: str) -> None:
    artifact = tmp_path / "shim"
    if case == "symlink":
        artifact.symlink_to("missing")
    elif case == "longer":
        artifact.write_bytes(b"old-longer")
    elif case != "missing":
        artifact.write_bytes(b"new" if case == "content" else b"old")
    if case in {"ok", "content"}:
        artifact.chmod(0o644)
    elif case in {"mode", "longer"}:
        artifact.chmod(0o755 if case == "mode" else 0o644)
    fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        assert verify_installed_artifact(
            fd, "shim", b"old", 0o644, owner=os.geteuid(),
        ) is (case == "ok")
    finally:
        os.close(fd)


@pytest.mark.parametrize("case", ["ok", "drift", "partial"])
def test_installed_generation_requires_all_destinations(tmp_path: Path, case: str) -> None:
    verified = (("shim", 0o644, b"a"), ("aux", 0o755, b"b"))
    fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        destinations = {}
        for key, mode, payload in verified:
            path = tmp_path / key
            path.write_bytes(b"c" if case == "drift" and key == "aux" else payload)
            path.chmod(mode)
            if case != "partial" or key != "aux":
                destinations[key] = (fd, key)
        if case == "partial":
            with pytest.raises(ValueError, match="Catálogo"):
                verify_installed_generation(verified, destinations, owner=os.geteuid())
        else:
            expected = generation_identity(verified) if case == "ok" else None
            actual = verify_installed_generation(verified, destinations, owner=os.geteuid())
            assert actual == expected
    finally:
        os.close(fd)


def test_generation_rejects_same_destination_through_two_descriptors(tmp_path: Path) -> None:
    path = tmp_path / "shim"
    path.write_bytes(b"same")
    path.chmod(0o644)
    verified = (("shim", 0o644, b"same"), ("aux", 0o644, b"same"))
    first = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        second = os.dup(first)
        try:
            with pytest.raises(ValueError, match="repetido"):
                verify_installed_generation(
                    verified, {"shim": (first, path.name), "aux": (second, path.name)},
                    owner=os.geteuid(),
                )
        finally:
            os.close(second)
    finally:
        os.close(first)


def test_catalogo_real_cubre_todos_los_artefactos() -> None:
    assert len(CATALOGO) == len(ARTEFACTOS) == 14
    assert len({destino.identificador for destino in CATALOGO}) == 14
    assert {(destino.ruta, destino.modo) for destino in CATALOGO} == {
        (artefacto.destino, artefacto.modo) for artefacto in ARTEFACTOS
    }


@pytest.mark.parametrize("caso", ["ok", "falta", "sobra", "modo", "nombre", "repetido"])
def test_catalogo_exacto_rechaza_completitud_o_destino(tmp_path: Path, caso: str) -> None:
    catalogo = (
        DestinoAcreditado("uno", str(tmp_path / "uno.conf"), 0o644),
        DestinoAcreditado("dos", str(tmp_path / "dos.conf"), 0o755),
    )
    verified = (("uno", 0o644, b"a"), ("dos", 0o755, b"b"))
    for clave, modo, payload in verified:
        (tmp_path / f"{clave}.conf").write_bytes(payload)
        (tmp_path / f"{clave}.conf").chmod(modo)
    fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        destinations = {"uno": (fd, "uno.conf"), "dos": (fd, "dos.conf")}
        if caso == "falta":
            destinations.pop("dos")
        elif caso == "sobra":
            destinations["tres"] = (fd, "uno.conf")
        elif caso == "modo":
            verified = (("uno", 0o755, b"a"), verified[1])
        elif caso == "nombre":
            destinations["uno"] = (fd, "dos.conf")
        elif caso == "repetido":
            destinations["dos"] = (fd, "uno.conf")
        if caso == "ok":
            assert verify_installed_catalogue(
                verified, destinations, catalogo=catalogo, owner=os.geteuid(),
            ) == generation_identity(verified)
        else:
            with pytest.raises(ValueError):
                verify_installed_catalogue(
                    verified, destinations, catalogo=catalogo, owner=os.geteuid(),
                )
    finally:
        os.close(fd)


def test_generation_identity_binds_bytes_modes_and_ids_not_order() -> None:
    first = ("shim", 0o644, b"a")
    second = ("aux", 0o755, b"b")
    baseline = generation_identity((first, second))
    assert baseline == generation_identity((second, first))
    for changed in (("shim", 0o644, b"c"), ("shim", 0o755, b"a"), ("other", 0o644, b"a")):
        assert baseline != generation_identity((changed, second))


@pytest.mark.parametrize("path", ["relative", "/", "/usr/../var", "/usr//lib"])
def test_rejects_noncanonical_package_paths(path: str) -> None:
    with pytest.raises(ValueError, match="Ruta"):
        open_package_directory(path)


def test_checks_ancestors_before_opening_package(tmp_path: Path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    tmp_path.chmod(0o777)
    with pytest.raises((ValueError, OSError)):
        open_package_directory(str(package))


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize("case", ["ok", "manifest", "bytes", "mode", "extra", "duplicate"])
def test_package_requires_exact_approved_bytes(case: str) -> None:
    payload = b"fixture"
    entry = {"id": "shim", "size": len(payload), "mode": 420, "sha256": digest(payload)}
    manifest = json.dumps({"version": 1, "sha": "a" * 40, "source": "b" * 64,
                           "artifacts": [entry]}).encode()
    if case == "duplicate":
        manifest = manifest.replace(b'"version": 1', b'"version": 1, "version": 1')
    approved = digest(manifest)
    files = {"shim": payload}
    catalog = {"shim": 420}
    if case == "manifest":
        manifest += b" "
    elif case == "bytes":
        files["shim"] = b"changed"
    elif case == "extra":
        files["extra"] = b"extra"
    elif case == "mode":
        catalog["shim"] = 493
    if case == "ok":
        assert verify_package(manifest, approved, catalog, files) == (("shim", 420, payload),)
    else:
        with pytest.raises(ValueError):
            verify_package(manifest, approved, catalog, files)


@pytest.mark.parametrize("case", ["ok", "symlink", "fifo", "writable", "extra"])
def test_read_package_checks_disk_entries(tmp_path: Path, case: str) -> None:
    payload = b"fixture"
    entry = {"id": "shim", "size": len(payload), "mode": 420, "sha256": digest(payload)}
    manifest = json.dumps({"version": 1, "sha": "a" * 40, "source": "b" * 64,
                           "artifacts": [entry]}).encode()
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_bytes(manifest)
    manifest_path.chmod(0o600)
    artifact = tmp_path / "shim"
    if case == "symlink":
        artifact.symlink_to("manifest.json")
    elif case == "fifo":
        os.mkfifo(artifact)
    else:
        artifact.write_bytes(payload)
        artifact.chmod(0o600)
    if case == "writable":
        artifact.chmod(0o666)
    if case == "extra":
        (tmp_path / "extra").touch()
    fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        args = (fd, digest(manifest), {"shim": 420})
        if case == "ok":
            assert read_package(*args, owner=os.geteuid()) == (("shim", 420, payload),)
        else:
            with pytest.raises((OSError, ValueError)):
                read_package(*args, owner=os.geteuid())
    finally:
        os.close(fd)


def test_identidad_instalada_lee_el_catalogo(tmp_path, monkeypatch) -> None:
    fake = (
        catalogo_ops4.DestinoAcreditado("a", str(tmp_path / "a"), 0o644),
        catalogo_ops4.DestinoAcreditado("b", str(tmp_path / "b"), 0o755),
    )
    monkeypatch.setattr(catalogo_ops4, "CATALOGO", fake)
    for destino in fake:
        path = Path(destino.ruta)
        path.write_bytes(destino.identificador.encode())
        path.chmod(destino.modo)
    fd = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        destinos = {d.identificador: (fd, os.path.basename(d.ruta)) for d in fake}
        assert catalogo_ops4.identidad_instalada(
            destinos, owner=os.geteuid(),
        ) == catalogo_ops4.generation_identity(
            (("a", 0o644, b"a"), ("b", 0o755, b"b")),
        )
    finally:
        os.close(fd)
