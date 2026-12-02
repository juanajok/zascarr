"""Prototipo del registro D5 v2: validación, construcción y serialización.

No escribe archivos ni sustituye a `migracion_ops4`; solo fija la forma que
deberá aprobarse antes de unificar v1 y v2 en producción.
"""

from __future__ import annotations

import json
import re

ESQUEMA_IDENTIDAD = "ops4-generation-v1"
CLAVES = frozenset({
    "version", "id", "fase", "epoch", "sha_origen", "identidad", "motivo",
    "esquema_identidad", "sha256_manifiesto",
})
FASES = frozenset({
    "preparada", "cerrando", "neutralizando", "sustituyendo",
    "verificando", "migrada", "fallida", "incierta",
})
_ID = re.compile(r"[0-9a-f]{32}\Z")
_SHA40 = re.compile(r"[0-9a-f]{40}\Z")
_SHA64 = re.compile(r"[0-9a-f]{64}\Z")


def validar_v2(datos: object) -> dict:
    """Valida un registro v2 completo; eleva `ValueError` si algo no cuadra."""
    if type(datos) is not dict or set(datos) != CLAVES:
        raise ValueError("esquema del registro v2 inválido")
    if type(datos["version"]) is not int or datos["version"] != 2:
        raise ValueError("versión del registro v2 inválida")
    if datos["esquema_identidad"] != ESQUEMA_IDENTIDAD:
        raise ValueError("esquema de identidad no acreditable")
    if not isinstance(datos["fase"], str) or datos["fase"] not in FASES:
        raise ValueError("fase del registro v2 inválida")
    if not isinstance(datos["id"], str) or _ID.fullmatch(datos["id"]) is None:
        raise ValueError("id del registro v2 inválido")
    for clave in ("identidad", "sha256_manifiesto"):
        valor = datos[clave]
        if not isinstance(valor, str) or _SHA64.fullmatch(valor) is None:
            raise ValueError("digest del registro v2 inválido")
    sha_origen = datos["sha_origen"]
    if not isinstance(sha_origen, str) or _SHA40.fullmatch(sha_origen) is None:
        raise ValueError("sha de origen del registro v2 inválido")
    if type(datos["epoch"]) is not int or not 0 <= datos["epoch"] < 2**63:
        raise ValueError("epoch del registro v2 inválido")
    motivo = datos["motivo"]
    if (
        not isinstance(motivo, str) or not 1 <= len(motivo) <= 64
        or not motivo.isascii()
    ):
        raise ValueError("motivo del registro v2 inválido")
    return datos


def construir_v2(
    *,
    identificador: str,
    fase: str,
    epoch: int,
    sha_origen: str,
    identidad: str,
    sha256_manifiesto: str,
    motivo: str = "ok",
) -> dict:
    """Construye y valida un registro v2; no lo escribe."""
    return validar_v2({
        "version": 2,
        "id": identificador,
        "fase": fase,
        "epoch": epoch,
        "sha_origen": sha_origen,
        "identidad": identidad,
        "motivo": motivo,
        "esquema_identidad": ESQUEMA_IDENTIDAD,
        "sha256_manifiesto": sha256_manifiesto,
    })


def serializar_v2(registro: dict) -> bytes:
    """Serializa de forma canónica y ASCII; el lector debe aceptar el resultado."""
    validar_v2(registro)
    return json.dumps(
        registro, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
    ).encode("ascii")
