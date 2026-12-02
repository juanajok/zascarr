"""Manifiesto de artefactos: forma, digest externo y rechazos."""

from __future__ import annotations

import hashlib
import json

import pytest

from deploy.ops.catalogo_ops4 import CATALOGO
from deploy.ops.manifiesto_prototipo_ops4 import (
    cargar_manifiesto,
    construir_manifiesto,
    digest_manifiesto,
    serializar_manifiesto,
    validar_manifiesto,
)

HASHES = {
    destino.identificador: hashlib.sha256(destino.identificador.encode()).hexdigest()
    for destino in CATALOGO
}
SHA = "a" * 40


def aprobado(manifiesto: dict) -> tuple[bytes, str]:
    datos = serializar_manifiesto(manifiesto)
    return datos, digest_manifiesto(datos)


def test_manifiesto_valido_se_carga_con_digest_externo() -> None:
    datos, digest = aprobado(construir_manifiesto(sha=SHA, hashes=HASHES))
    entradas = cargar_manifiesto(datos, digest)
    assert len(entradas) == len(CATALOGO) == 14
    assert dict((clave, modo) for clave, modo, _ in entradas) == {
        destino.identificador: destino.modo for destino in CATALOGO
    }


@pytest.mark.parametrize("cambio", ["modo", "id", "falta", "sobra", "formato"])
def test_construir_y_validar_rechazan_alteraciones(cambio: str) -> None:
    manifiesto = construir_manifiesto(sha=SHA, hashes=dict(HASHES))
    if cambio == "modo":
        manifiesto["artefactos"][0]["modo"] = 0o600
    elif cambio == "id":
        manifiesto["artefactos"][0]["id"] = "otro"
    elif cambio == "falta":
        manifiesto["artefactos"].pop()
    elif cambio == "sobra":
        manifiesto["artefactos"].append(dict(manifiesto["artefactos"][0]))
    else:
        manifiesto["artefactos"][0]["sha256"] = "zz"
    with pytest.raises(ValueError):
        serializar_manifiesto(manifiesto)


def test_digest_aprobado_obliga_a_los_bytes_exactos() -> None:
    manifiesto = construir_manifiesto(sha=SHA, hashes=dict(HASHES))
    datos, digest = aprobado(manifiesto)
    assert cargar_manifiesto(datos, digest)
    with pytest.raises(ValueError, match="no aprobado"):
        cargar_manifiesto(datos + b"\n", digest)
    with pytest.raises(ValueError, match="no aprobado"):
        cargar_manifiesto(datos, "0" * 64)


def test_json_duplicado_o_constante_no_estandar_se_rechaza() -> None:
    datos, _ = aprobado(construir_manifiesto(sha=SHA, hashes=HASHES))
    duplicado = datos.replace(b'"version":1', b'"version":1,"version":1')
    with pytest.raises(ValueError):
        cargar_manifiesto(duplicado, digest_manifiesto(duplicado))
    constante = datos.replace(b'"version":1', b'"version":Infinity')
    with pytest.raises(ValueError):
        cargar_manifiesto(constante, digest_manifiesto(constante))


def test_validar_manifiesto_acepta_la_forma_canonica() -> None:
    manifiesto = construir_manifiesto(sha=SHA, hashes=dict(HASHES))
    datos, digest = aprobado(manifiesto)
    entradas = validar_manifiesto(json.loads(datos), digest)
    assert len(entradas) == 14


@pytest.mark.parametrize("cambio", ["hash", "sha"])
def test_cambiar_contenido_invalida_el_digest_aprobado(cambio: str) -> None:
    manifiesto = construir_manifiesto(sha=SHA, hashes=dict(HASHES))
    datos, digest = aprobado(manifiesto)
    otro = json.loads(datos)
    if cambio == "hash":
        otro["artefactos"][0]["sha256"] = "b" * 64
    else:
        otro["sha"] = "c" * 40
    otros_datos = serializar_manifiesto(otro)
    assert digest_manifiesto(otros_datos) != digest
    with pytest.raises(ValueError, match="no aprobado"):
        cargar_manifiesto(otros_datos, digest)
