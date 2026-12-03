"""Barrera M4 efectiva: la guarda debe estar en las condiciones que aplica systemd.

Especificación: docs/design/especificacion-ops4-barrera-efectiva.md.
Evidencia en systemd real: docs/design/ops4-evidencia-vm-barrera-2026-12-03.md.
"""
from __future__ import annotations

import json
import os
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from deploy.ops import guarda_ops4

M = guarda_ops4.MARCADOR
GUARDA = ("ConditionPathExists", False, True, M, 0)


def _consultar(tabla: dict[str, list]):
    llamadas: list[str] = []

    def consultar(unidad: str) -> list:
        llamadas.append(unidad)
        valor = tabla.get(unidad, [GUARDA])
        if isinstance(valor, Exception):
            raise valor
        return valor

    return consultar, llamadas


def _efectiva(consultar, directorios=()):
    return guarda_ops4.verificar_efectiva(consultar=consultar, directorios=directorios)


def test_guarda_efectiva_en_todas() -> None:  # BAR-1
    consultar, _ = _consultar({})
    assert _efectiva(consultar) == guarda_ops4.Informe(True, "ok")


@pytest.mark.parametrize("unidad", guarda_ops4.UNIDADES_EFECTIVAS)
def test_lista_vacia_es_guarda_anulada(unidad) -> None:  # BAR-2
    consultar, _ = _consultar({unidad: []})
    assert _efectiva(consultar) == guarda_ops4.Informe(False, "guarda_anulada")


@pytest.mark.parametrize("condicion", [
    ("ConditionPathExists", False, True, "/otro/marcador", 0),
    ("ConditionPathExists", False, False, M, 0),
    ("ConditionPathExists", True, True, M, 0),
    ("ConditionPathIsDirectory", False, True, M, 0),
])
def test_condicion_parecida_no_vale(condicion) -> None:  # BAR-3
    consultar, _ = _consultar({guarda_ops4.UNIDADES_EFECTIVAS[0]: [condicion]})
    assert _efectiva(consultar) == guarda_ops4.Informe(False, "guarda_anulada")


def test_condicion_adicional_no_debilita() -> None:  # BAR-4
    extra = ("ConditionPathExists", False, False, "/", 0)
    consultar, _ = _consultar({u: [extra, GUARDA] for u in guarda_ops4.UNIDADES_EFECTIVAS})
    assert _efectiva(consultar) == guarda_ops4.Informe(True, "ok")


@pytest.mark.parametrize("valor", [OSError("busctl"), ValueError("json")])
def test_consulta_fallida_es_ilegible(valor) -> None:  # BAR-5
    consultar, _ = _consultar({guarda_ops4.UNIDADES_EFECTIVAS[2]: valor})
    assert _efectiva(consultar) == guarda_ops4.Informe(False, "guarda_ilegible")


@pytest.mark.parametrize("nombre", [
    "zascarr-actualizar@0-1-2.service.d",
    "zascarr-actualizar-trabajo@" + "a" * 32 + ".service.d",
    "zascarr-actualizar@x.socket.d",
])
def test_dropin_de_instancia(tmp_path, nombre) -> None:  # BAR-6
    limpio = tmp_path / "etc"
    sucio = tmp_path / "run"
    limpio.mkdir()
    (limpio / "zascarr-actualizar@.service.d").mkdir()
    (limpio / "zascarr-actualizar-trabajo@.service.d").mkdir()
    (sucio / nombre).mkdir(parents=True)
    consultar, _ = _consultar({})
    assert _efectiva(consultar, (str(limpio),)) == guarda_ops4.Informe(True, "ok")
    assert _efectiva(consultar, (str(limpio), str(sucio), str(tmp_path / "no-existe"))) == \
        guarda_ops4.Informe(False, "dropin_de_instancia")


def test_consulta_las_cuatro_unidades() -> None:  # BAR-7
    consultar, llamadas = _consultar({})
    _efectiva(consultar)
    assert llamadas == list(guarda_ops4.UNIDADES_EFECTIVAS)
    assert guarda_ops4.UNIDADES_EFECTIVAS == (
        "zascarr-actualizar.service",
        "zascarr-actualizar.socket",
        "zascarr-actualizar@ops4-sonda.service",
        "zascarr-actualizar-trabajo@" + "0" * 32 + ".service",
    )


def _salida(stdout: str, rc: int = 0) -> SimpleNamespace:
    return SimpleNamespace(returncode=rc, stdout=stdout.encode())


def test_consultar_condiciones_analiza_busctl() -> None:  # BAR-8
    ruta = '/org/freedesktop/systemd1/unit/zascarr_2dactualizar_2eservice'
    datos = {"type": "a(sbbsi)", "data": [list(GUARDA)]}
    with patch("deploy.ops.guarda_ops4.subprocess.run", side_effect=[
        _salida(f'o "{ruta}"\n'), _salida(json.dumps(datos)),
    ]) as ejecutar:
        assert guarda_ops4.consultar_condiciones("zascarr-actualizar.service") == [GUARDA]
    primera, segunda = (c.args[0] for c in ejecutar.call_args_list)
    assert primera[:2] == ["busctl", "call"] and primera[-2:] == ["s", "zascarr-actualizar.service"]
    assert segunda[:3] == ["busctl", "--json=short", "get-property"] and ruta in segunda
    assert all(c.kwargs["env"]["PATH"] == "/usr/sbin:/usr/bin:/sbin:/bin"
               for c in ejecutar.call_args_list)
    for respuestas in (
        [_salida('o "/otra/ruta"\n')],
        [_salida(f'o "{ruta}"\n'), _salida(json.dumps({"type": "as", "data": []}))],
        [_salida(f'o "{ruta}"\n'), _salida(json.dumps({"type": "a(sbbsi)", "data": [[1, 2]]}))],
        [_salida(f'o "{ruta}"\n'), _salida("no es json")],
        [_salida("", rc=1)],
    ):
        with patch("deploy.ops.guarda_ops4.subprocess.run", side_effect=respuestas), \
                pytest.raises((ValueError, OSError)):
            guarda_ops4.consultar_condiciones("zascarr-actualizar.service")


def test_verificar_exige_efectiva(tmp_path) -> None:  # BAR-9
    base = str(tmp_path)
    assert guarda_ops4.instalar(
        base=base, marcador="/marcador.json", unidades=("uno.service",),
        uid=os.geteuid(), gid=os.getegid(),
    ) == guarda_ops4.Informe(True, "ok")
    ruta = os.path.join(base, "uno.service.d", guarda_ops4.NOMBRE)

    def ejecutar(_args):
        return 0, ruta + "\n"

    assert guarda_ops4.verificar(
        ejecutar, base=base, marcador="/marcador.json", unidades=("uno.service",),
        efectiva=lambda: guarda_ops4.Informe(True, "ok"),
    )
    assert not guarda_ops4.verificar(
        ejecutar, base=base, marcador="/marcador.json", unidades=("uno.service",),
        efectiva=lambda: guarda_ops4.Informe(False, "guarda_anulada"),
    )
