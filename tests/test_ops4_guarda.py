"""Guarda M4: drop-in ligado a D3, instalación y verificación de carga."""

from __future__ import annotations

import os

import pytest

from deploy.ops import guarda_ops4


def _EFECTIVA_OK() -> guarda_ops4.Informe:  # noqa: N802 — constante invocable
    return guarda_ops4.Informe(True, "ok")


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


@pytest.mark.parametrize("marcador", [
    "relativo", "/ruta con espacios/marcador", "/ruta/%n/marcador",
    "/ruta/\nConditionPathExists=/otro", "/ruta/../otro", "/ruta//otro",
    "//ruta/marcador", "/ruta/\\\\escape", "/ruta/ñ", "/",
])
def test_rechaza_ruta_no_representable_sin_crear_drop_in(tmp_path, marcador) -> None:
    informe = guarda_ops4.instalar(
        base=str(tmp_path), marcador=marcador, unidades=("uno.service",),
        uid=os.geteuid(), gid=os.getegid(),
    )
    assert informe == guarda_ops4.Informe(False, "instalacion")
    assert not (tmp_path / "uno.service.d").exists()
    assert not guarda_ops4.verificar(
        lambda _args: (0, ""), base=str(tmp_path), marcador=marcador,
        unidades=("uno.service",),
    )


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
        ejecutar, base=base, unidades=("plantilla@.service",), efectiva=_EFECTIVA_OK,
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

    assert guarda_ops4.verificar(
        ejecutar, base=base, unidades=("uno.service",), efectiva=_EFECTIVA_OK,
    )
    assert not guarda_ops4.verificar(
        lambda _args: (0, "/otro\n"), base=base, unidades=("uno.service",),
    )
    assert not guarda_ops4.verificar(
        lambda _args: (1, ""), base=base, unidades=("uno.service",),
    )


@pytest.mark.parametrize("unidad", ["uno.service", "plantilla@.service"])
def test_verificar_rechaza_ruta_que_solo_contiene_la_esperada(tmp_path, unidad) -> None:
    assert guarda_ops4.instalar(
        base=str(tmp_path), unidades=(unidad,), uid=os.geteuid(), gid=os.getegid(),
    ).ok
    ruta = tmp_path / f"{unidad}.d" / guarda_ops4.NOMBRE
    prefijo = "# " if "@" in unidad else ""
    for salida in (f"{prefijo}{ruta}.otro\n", f"{prefijo}/otro{ruta}\n"):
        assert not guarda_ops4.verificar(
            lambda _args, salida=salida: (0, salida), base=str(tmp_path), unidades=(unidad,),
        )


@pytest.mark.parametrize("unidad", ["uno.service", "plantilla@.service"])
def test_verificar_rechaza_contenido_alterado_aunque_systemd_indique_la_ruta(
    tmp_path, unidad: str,
) -> None:
    marcador = "/datos/admision-cerrada.json"
    assert guarda_ops4.instalar(
        base=str(tmp_path), marcador=marcador, unidades=(unidad,),
        uid=os.geteuid(), gid=os.getegid(),
    ).ok
    ruta = tmp_path / f"{unidad}.d" / guarda_ops4.NOMBRE
    prefijo = "# " if "@" in unidad else ""
    ejecutar = lambda _args: (0, f"{prefijo}{ruta}\n")  # noqa: E731
    assert guarda_ops4.verificar(
        ejecutar, base=str(tmp_path), marcador=marcador, unidades=(unidad,),
        efectiva=_EFECTIVA_OK,
    )
    for contenido in (b"", b"[Unit]\nConditionPathExists=!/otro\n"):
        ruta.write_bytes(contenido)
        assert not guarda_ops4.verificar(
            ejecutar, base=str(tmp_path), marcador=marcador, unidades=(unidad,),
        )
    ruta.unlink()
    assert not guarda_ops4.verificar(
        ejecutar, base=str(tmp_path), marcador=marcador, unidades=(unidad,),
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
