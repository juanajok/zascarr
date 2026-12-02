"""Renderizado de plantillas de unidades OPS4, igual que el instalador."""
from __future__ import annotations

import os
import re

TOKENS = ("@ZASCARR_DATA_DIR@", "@GRUPO@", "@REPO@", "@BACKUP_DIR@")
_SOBRANTE = re.compile(r"@[A-Z_]+@")
_RUTA = re.compile(r"/[A-Za-z0-9_./-]+\Z")
_GRUPO = re.compile(r"[a-z_][a-z0-9_-]{0,31}\Z")


def ruta_representable(valor: object) -> bool:
    """Rechaza rutas ambiguas o con sintaxis especial de systemd."""
    return (
        isinstance(valor, str)
        and _RUTA.fullmatch(valor) is not None
        and not valor.startswith("//")
        and os.path.normpath(valor) == valor
    )


def grupo_representable(valor: object) -> bool:
    """Comprueba la forma conservadora admitida para el grupo de servicio."""
    return isinstance(valor, str) and _GRUPO.fullmatch(valor) is not None


def _validar(valores: dict[str, str]) -> None:
    faltan = set(TOKENS) - set(valores)
    if faltan:
        raise ValueError("faltan valores de renderizado")
    for clave in ("@ZASCARR_DATA_DIR@", "@REPO@", "@BACKUP_DIR@"):
        valor = valores[clave]
        if not ruta_representable(valor):
            raise ValueError("ruta de renderizado inválida")
    if not grupo_representable(valores["@GRUPO@"]):
        raise ValueError("grupo de renderizado inválido")


def renderizar(texto: bytes, valores: dict[str, str]) -> bytes:
    """Sustituye los cuatro marcadores y rechaza cualquier sobrante."""
    _validar(valores)
    try:
        salida = texto.decode("utf-8")
    except UnicodeError as exc:
        raise ValueError("plantilla no UTF-8") from exc
    for token in TOKENS:
        salida = salida.replace(token, valores[token])
    if _SOBRANTE.search(salida):
        raise ValueError("marcadores sin sustituir")
    return salida.encode("utf-8")
