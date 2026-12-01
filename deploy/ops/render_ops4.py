"""Renderizado de plantillas de unidades OPS4, igual que el instalador."""
from __future__ import annotations

import os
import re

TOKENS = ("@ZASCARR_DATA_DIR@", "@GRUPO@", "@REPO@", "@BACKUP_DIR@")
_SOBRANTE = re.compile(r"@[A-Z_]+@")


def _validar(valores: dict[str, str]) -> None:
    faltan = set(TOKENS) - set(valores)
    if faltan:
        raise ValueError("faltan valores de renderizado")
    for clave in ("@ZASCARR_DATA_DIR@", "@REPO@", "@BACKUP_DIR@"):
        valor = valores[clave]
        if not os.path.isabs(valor) or "\n" in valor or "\0" in valor:
            raise ValueError("ruta de renderizado inválida")
    grupo = valores["@GRUPO@"]
    if not grupo or "\n" in grupo or "\0" in grupo or " " in grupo:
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
