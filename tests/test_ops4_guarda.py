"""Guarda M4: drop-in ligado a D3, instalación y verificación de carga."""

from __future__ import annotations

import os

import pytest

from deploy.ops import guarda_ops4


def test_instala_guarda_en_cada_unidad(tmp_path) -> None:
    base = str(tmp_path)
    informe = guarda_ops4.instalar(
        base=base, marcador="/marcador.json",
        unidades=("uno.service", "dos.socket"), uid=os.geteuid(), gid=os.getegid(),
    )
    assert informe == guarda_ops4.Informe(True, "ok")
    for unidad in ("uno.service", "dos.socket"):
        ruta = tmp_path / f"{unidad}.d" / guarda_ops4.NOMBRE
        assert ruta.read_bytes() == b"[Unit]\nConditionPathExists=!/marcador.json\n"
        assert os.stat(ruta).st_mode & 0o777 == 0o644


def test_verificar_plantilla_usa_cat(tmp_path) -> None:
    base = str(tmp_path)
    guarda_ops4.instalar(
        base=base, unidades=("plantilla@.service",),
        uid=os.geteuid(), gid=os.getegid(),
    )
    ruta = os.path.join(base, "plantilla@.service.d", guarda_ops4.NOMBRE)

    def ejecutar(args):
        assert args[:2] == ["cat", "plantilla@.service"]
        return 0, f"# {ruta}\n"

    assert guarda_ops4.verificar(
        ejecutar, base=base, unidades=("plantilla@.service",),
    )


def test_verificar_exige_drop_in_cargado(tmp_path) -> None:
    base = str(tmp_path)
    guarda_ops4.instalar(
        base=base, unidades=("uno.service",), uid=os.geteuid(), gid=os.getegid(),
    )
    ruta = os.path.join(base, "uno.service.d", guarda_ops4.NOMBRE)

    def ejecutar(args):
        assert args[:3] == ["show", "--value", "-p"]
        return 0, f"{ruta}\n"

    assert guarda_ops4.verificar(ejecutar, base=base, unidades=("uno.service",))
    assert not guarda_ops4.verificar(
        lambda _args: (0, "/otro\n"), base=base, unidades=("uno.service",),
    )
    assert not guarda_ops4.verificar(
        lambda _args: (1, ""), base=base, unidades=("uno.service",),
    )


@pytest.mark.parametrize("caso", ["directorio_ajeno", "sin_escritura"])
def test_instalacion_rechaza_directorio_no_acreditado(tmp_path, caso: str) -> None:
    base = tmp_path / "base"
    base.mkdir()
    if caso == "directorio_ajeno":
        (base / "uno.service.d").mkdir()
        os.chmod(base / "uno.service.d", 0o700)
        assert guarda_ops4.instalar(
            base=str(base), unidades=("uno.service",),
            uid=os.geteuid(), gid=os.getegid(),
        ) == guarda_ops4.Informe(False, "instalacion")
    else:
        os.chmod(base, 0o500)
        try:
            assert guarda_ops4.instalar(
                base=str(base), unidades=("uno.service",),
                uid=os.geteuid(), gid=os.getegid(),
            ) == guarda_ops4.Informe(False, "instalacion")
        finally:
            os.chmod(base, 0o700)
