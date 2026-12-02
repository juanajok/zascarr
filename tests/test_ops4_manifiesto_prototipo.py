"""Manifiesto v2: forma, origen/render, digest externo y rechazos."""

from __future__ import annotations

import hashlib
import json

import pytest

from deploy.ops.catalogo_ops4 import CATALOGO
from deploy.ops.manifiesto_ops4 import (
    cargar_manifiesto,
    cargar_manifiesto_completo,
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
ORIGEN = "b" * 64
RENDER = {
    "repo": "/srv/zascarr",
    "data_dir": "/var/lib/zascarr",
    "backup_dir": "/var/backups/zascarr/postgres",
    "grupo": "zascarr",
}


def crear(**cambios) -> dict:
    opciones = dict(sha=SHA, origen=ORIGEN, hashes=dict(HASHES), render=dict(RENDER))
    opciones.update(cambios)
    return construir_manifiesto(**opciones)


def aprobado(manifiesto: dict) -> tuple[bytes, str]:
    datos = serializar_manifiesto(manifiesto)
    return datos, digest_manifiesto(datos)


def test_manifiesto_valido_se_carga_con_digest_externo() -> None:
    datos, digest = aprobado(crear())
    entradas = cargar_manifiesto(datos, digest)
    completo = cargar_manifiesto_completo(datos, digest)
    assert len(entradas) == len(CATALOGO) == 14
    assert completo["version"] == 2
    assert completo["origen"] == ORIGEN
    assert completo["render"] == RENDER


@pytest.mark.parametrize("cambio", ["modo", "id", "falta", "sobra", "formato", "origen", "render"])
def test_construir_rechaza_alteraciones(cambio: str) -> None:
    manifiesto = crear()
    if cambio == "modo":
        manifiesto["artefactos"][0]["modo"] = 0o600
    elif cambio == "id":
        manifiesto["artefactos"][0]["id"] = "otro"
    elif cambio == "falta":
        manifiesto["artefactos"].pop()
    elif cambio == "sobra":
        manifiesto["artefactos"].append(dict(manifiesto["artefactos"][0]))
    elif cambio == "formato":
        manifiesto["artefactos"][0]["sha256"] = "zz"
    elif cambio == "origen":
        manifiesto["origen"] = "zz"
    else:
        manifiesto["render"]["grupo"] = ""
    with pytest.raises(ValueError):
        serializar_manifiesto(manifiesto)


@pytest.mark.parametrize("cambio", ["version", "origen", "render", "artefactos", "extra"])
def test_lector_completo_rechaza_estructura_invalida_con_digest_coincidente(
    cambio: str,
) -> None:
    manifiesto = crear()
    if cambio == "version":
        manifiesto["version"] = 1
    elif cambio == "origen":
        manifiesto["origen"] = "invalido"
    elif cambio == "render":
        manifiesto["render"]["repo"] = "/tmp/%n"
    elif cambio == "artefactos":
        manifiesto["artefactos"].pop()
    else:
        manifiesto["extra"] = True
    datos = json.dumps(manifiesto).encode("utf-8")
    with pytest.raises(ValueError):
        cargar_manifiesto_completo(datos, digest_manifiesto(datos))


@pytest.mark.parametrize("ruta", ["/tmp/%n", "/tmp/a b", "/tmp/a\rb", "/tmp/../b", "//tmp/b"])
def test_manifiesto_rechaza_rutas_no_representables(ruta: str) -> None:
    for clave in ("repo", "data_dir", "backup_dir"):
        perfil = {**RENDER, clave: ruta}
        with pytest.raises(ValueError, match="ruta de render"):
            crear(render=perfil)


def test_digest_aprobado_obliga_a_los_bytes_exactos() -> None:
    datos, digest = aprobado(crear())
    assert cargar_manifiesto(datos, digest)
    with pytest.raises(ValueError, match="no aprobado"):
        cargar_manifiesto(datos + b"\n", digest)
    with pytest.raises(ValueError, match="no aprobado"):
        cargar_manifiesto(datos, "0" * 64)


def test_cambiar_contenido_invalida_el_digest_aprobado() -> None:
    datos, digest = aprobado(crear())
    otro = json.loads(datos)
    otro["artefactos"][0]["sha256"] = "c" * 64
    otros_datos = serializar_manifiesto(otro)
    assert digest_manifiesto(otros_datos) != digest
    with pytest.raises(ValueError, match="no aprobado"):
        cargar_manifiesto(otros_datos, digest)


def test_json_duplicado_o_constante_no_estandar_se_rechaza() -> None:
    datos, _ = aprobado(crear())
    duplicado = datos.replace(b'"version":2', b'"version":2,"version":2')
    with pytest.raises(ValueError):
        cargar_manifiesto(duplicado, digest_manifiesto(duplicado))
    constante = datos.replace(b'"version":2', b'"version":Infinity')
    with pytest.raises(ValueError):
        cargar_manifiesto(constante, digest_manifiesto(constante))


def test_validar_manifiesto_acepta_la_forma_canonica() -> None:
    datos, digest = aprobado(crear())
    entradas = validar_manifiesto(json.loads(datos), digest)
    assert len(entradas) == 14
