"""D5 v2: validador, constructor y serialización, sin escribir en disco."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from deploy.ops.d5_prototipo_ops4 import (
    ESQUEMA_IDENTIDAD,
    construir_v2,
    serializar_v2,
    validar_v2,
)
from deploy.ops.reentrada_prototipo_ops4 import _leer_v2

CAMPOS = dict(
    identificador="a" * 32,
    fase="migrada",
    epoch=1,
    sha_origen="b" * 40,
    identidad="c" * 64,
    sha256_manifiesto="d" * 64,
)


def test_serializacion_canonica_y_vuelta_por_el_lector(tmp_path: Path) -> None:
    registro = construir_v2(**CAMPOS)
    datos = serializar_v2(registro)
    assert datos == serializar_v2(construir_v2(**dict(CAMPOS, fase="migrada")))
    assert datos.isascii() and b" " not in datos
    (tmp_path / "migracion.json").write_bytes(datos)
    (tmp_path / "migracion.json").chmod(0o600)
    assert _leer_v2(tmp_path, uid=os.geteuid(), gid=os.getegid()) == registro


@pytest.mark.parametrize(
    "cambio",
    [
        {"identificador": "A" * 32},
        {"fase": "desconocida"},
        {"epoch": -1},
        {"sha_origen": "b" * 39},
        {"identidad": "c" * 63},
        {"sha256_manifiesto": "d" * 63},
        {"motivo": "no ascii: ñ"},
        {"motivo": ""},
    ],
)
def test_construir_rechaza_campos_invalidos(cambio: dict) -> None:
    with pytest.raises(ValueError):
        construir_v2(**dict(CAMPOS, **cambio))


def test_validar_rechaza_esquema_version_y_claves(tmp_path: Path) -> None:
    registro = construir_v2(**CAMPOS)
    for cambio in (
        {"version": 1},
        {"version": 3},
        {"esquema_identidad": "otro"},
        {"extra": 1},
    ):
        with pytest.raises(ValueError):
            validar_v2(dict(registro, **cambio))
    incompleto = dict(registro)
    del incompleto["sha256_manifiesto"]
    with pytest.raises(ValueError):
        validar_v2(incompleto)
    (tmp_path / "migracion.json").write_text(
        json.dumps(dict(registro, fase="migrada")), encoding="utf-8",
    )
    (tmp_path / "migracion.json").chmod(0o600)
    leido = _leer_v2(tmp_path, uid=os.geteuid(), gid=os.getegid())
    assert leido["esquema_identidad"] == ESQUEMA_IDENTIDAD
