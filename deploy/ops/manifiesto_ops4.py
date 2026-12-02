"""Manifiesto de artefactos OPS4 aprobado por un canal externo.

Fija SHA, origen auditado, perfil de render, forma y digest. La CLI lo exige
para `--si`, coteja origen/render/artefactos y lo publica en D5.
"""

from __future__ import annotations

import hashlib
import json
import re

try:  # importado como paquete (pruebas, `python -m`)
    from .catalogo_ops4 import CATALOGO, DestinoAcreditado
    from .render_ops4 import grupo_representable, ruta_representable
except ImportError:  # instalado como script suelto
    import os
    import sys

    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    from catalogo_ops4 import CATALOGO, DestinoAcreditado
    from render_ops4 import grupo_representable, ruta_representable

CLAVES = frozenset({"version", "sha", "origen", "render", "artefactos"})
CLAVES_ARTEFACTO = frozenset({"id", "modo", "sha256"})
CLAVES_RENDER = frozenset({"repo", "data_dir", "backup_dir", "grupo"})
_SHA40 = re.compile(r"[0-9a-f]{40}\Z")
_SHA64 = re.compile(r"[0-9a-f]{64}\Z")


def _sin_duplicados(pares: list[tuple[str, object]]) -> dict:
    datos: dict = {}
    for clave, valor in pares:
        if clave in datos:
            raise ValueError("clave duplicada")
        datos[clave] = valor
    return datos


def _canonico(manifiesto: dict) -> bytes:
    return json.dumps(
        manifiesto, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
    ).encode("ascii")


def digest_manifiesto(datos: bytes) -> str:
    """SHA-256 del manifiesto serializado; es el valor a publicar aparte."""
    return hashlib.sha256(datos).hexdigest()


def normalizar_render(render: dict[str, str]) -> dict[str, str]:
    """Perfil de render del manifiesto a partir de los valores del host."""
    if type(render) is not dict:
        raise ValueError("render inválido")
    perfil = {
        "repo": render.get("@REPO@"),
        "data_dir": render.get("@ZASCARR_DATA_DIR@"),
        "backup_dir": render.get("@BACKUP_DIR@"),
        "grupo": render.get("@GRUPO@"),
    }
    return validar_render(perfil)


def validar_render(perfil: object) -> dict[str, str]:
    if type(perfil) is not dict or set(perfil) != CLAVES_RENDER:
        raise ValueError("perfil de render inválido")
    for clave in ("repo", "data_dir", "backup_dir"):
        if not ruta_representable(perfil[clave]):
            raise ValueError("ruta de render inválida")
    if not grupo_representable(perfil["grupo"]):
        raise ValueError("grupo de render inválido")
    return dict(perfil)


def _validar_estructura(
    datos: object, catalogo: tuple[DestinoAcreditado, ...],
) -> tuple[tuple[str, int, str], ...]:
    if type(datos) is not dict or set(datos) != CLAVES:
        raise ValueError("esquema del manifiesto inválido")
    if type(datos["version"]) is not int or datos["version"] != 2:
        raise ValueError("versión del manifiesto inválida")
    if not isinstance(datos["sha"], str) or _SHA40.fullmatch(datos["sha"]) is None:
        raise ValueError("sha del manifiesto inválido")
    origen = datos["origen"]
    if not isinstance(origen, str) or _SHA64.fullmatch(origen) is None:
        raise ValueError("origen del manifiesto inválido")
    validar_render(datos["render"])
    if not isinstance(datos["artefactos"], list):
        raise ValueError("artefactos del manifiesto inválidos")
    por_id = {destino.identificador: destino for destino in catalogo}
    if len(por_id) != len(catalogo) or len(datos["artefactos"]) != len(catalogo):
        raise ValueError("catálogo del manifiesto incompleto")
    vistos: set[str] = set()
    entradas: list[tuple[str, int, str]] = []
    for entrada in datos["artefactos"]:
        if type(entrada) is not dict or set(entrada) != CLAVES_ARTEFACTO:
            raise ValueError("entrada del manifiesto inválida")
        clave = entrada["id"]
        if not isinstance(clave, str) or clave not in por_id or clave in vistos:
            raise ValueError("artefacto inesperado o repetido")
        vistos.add(clave)
        esperado = por_id[clave]
        digest = entrada["sha256"]
        if (
            type(entrada["modo"]) is not int or entrada["modo"] != esperado.modo
            or not isinstance(digest, str) or _SHA64.fullmatch(digest) is None
        ):
            raise ValueError("metadatos del manifiesto inválidos")
        entradas.append((clave, esperado.modo, digest))
    if vistos != set(por_id):
        raise ValueError("catálogo del manifiesto incompleto")
    return tuple(sorted(entradas))


def serializar_manifiesto(
    manifiesto: dict, catalogo: tuple[DestinoAcreditado, ...] = CATALOGO,
) -> bytes:
    """Serializa canónicamente; el digest se publica fuera del checkout."""
    _validar_estructura(manifiesto, catalogo)
    return _canonico(manifiesto)


def validar_manifiesto(
    datos: object,
    aprobado: str,
    catalogo: tuple[DestinoAcreditado, ...] = CATALOGO,
) -> tuple[tuple[str, int, str], ...]:
    """Exige estructura y digest aprobado sobre la forma canónica."""
    entradas = _validar_estructura(datos, catalogo)
    assert isinstance(datos, dict)
    if digest_manifiesto(_canonico(datos)) != aprobado:
        raise ValueError("manifiesto no aprobado")
    return entradas


def cargar_manifiesto(
    datos: bytes,
    aprobado: str,
    catalogo: tuple[DestinoAcreditado, ...] = CATALOGO,
) -> tuple[tuple[str, int, str], ...]:
    """Verifica el digest de los bytes exactos recibidos y luego su estructura."""
    return _validar_estructura(
        cargar_manifiesto_completo(datos, aprobado, catalogo), catalogo,
    )


def cargar_manifiesto_completo(
    datos: bytes,
    aprobado: str,
    catalogo: tuple[DestinoAcreditado, ...] = CATALOGO,
) -> dict:
    """Como `cargar_manifiesto`, pero devuelve también sha/origen/render."""
    if digest_manifiesto(datos) != aprobado:
        raise ValueError("manifiesto no aprobado")
    try:
        manifiesto = json.loads(
            datos.decode("utf-8"),
            object_pairs_hook=_sin_duplicados,
            parse_constant=lambda _valor: (_ for _ in ()).throw(ValueError()),
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("manifiesto ilegible") from exc
    if type(manifiesto) is not dict:
        raise ValueError("esquema del manifiesto inválido")
    _validar_estructura(manifiesto, catalogo)
    return manifiesto


def construir_manifiesto(
    *,
    sha: str,
    origen: str,
    hashes: dict[str, str],
    render: dict[str, str],
    catalogo: tuple[DestinoAcreditado, ...] = CATALOGO,
) -> dict:
    """Construye un manifiesto desde hashes por identificador del catálogo."""
    if not isinstance(sha, str) or _SHA40.fullmatch(sha) is None:
        raise ValueError("sha del manifiesto inválido")
    if not isinstance(origen, str) or _SHA64.fullmatch(origen) is None:
        raise ValueError("origen del manifiesto inválido")
    perfil = validar_render(render)
    ids = {destino.identificador for destino in catalogo}
    if set(hashes) != ids:
        raise ValueError("inventario del manifiesto incompleto")
    for digest in hashes.values():
        if not isinstance(digest, str) or _SHA64.fullmatch(digest) is None:
            raise ValueError("digest del manifiesto inválido")
    return {
        "version": 2,
        "sha": sha,
        "origen": origen,
        "render": perfil,
        "artefactos": [
            {
                "id": destino.identificador,
                "modo": destino.modo,
                "sha256": hashes[destino.identificador],
            }
            for destino in catalogo
        ],
    }
