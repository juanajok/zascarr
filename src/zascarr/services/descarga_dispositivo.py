"""Descargar un tebeo al dispositivo (BL-LEC11).

Decide si un archivo se puede entregar entero y con qué nombre. Solo lectura: no escribe en la
BD, no cambia el archivo y no depende de que el lector sepa abrirlo. No depende de `Request`.
"""
from __future__ import annotations

import asyncio
import io
import os
import re
import stat
import unicodedata
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.models import File

_EQUIPO_PROPIO = frozenset({"localhost", "127.0.0.1", "::1"})


class NoDescargableError(Exception):
    """El archivo no se puede entregar; el motivo no se distingue de cara a fuera."""


@dataclass(frozen=True)
class Descarga:
    """`archivo` es el que se comprobó, abierto: quien lo entrega lo cierra (#1588)."""
    archivo: io.FileIO
    nombre: str
    estado: os.stat_result


def explicar_aviso_de_http(host: str | None, base_url: str | None) -> bool:
    """¿Puede el navegador avisar de «descarga no segura» por entrar sin cifrar?

    El HTTPS se sabe por `base_url`, como en la cookie de sesión (`services/auth.py`): el esquema de
    la petición no vale detrás de un proxy. El propio equipo cuenta como seguro para el navegador.
    """
    if (base_url or "").strip().lower().startswith("https://"):
        return False
    return (host or "").lower() not in _EQUIPO_PROPIO


def limpiar_nombre(texto: str | None, si_vacio: str) -> str:
    """Un nombre sin carpetas ni caracteres de control o invisibles."""
    ultimo = re.split(r"[/\\]", texto or "")[-1]
    limpio = "".join(c for c in ultimo if not unicodedata.category(c).startswith("C")).strip()
    return si_vacio if limpio in ("", ".", "..") else limpio


def nombre_de_descarga(file: File) -> str:
    return limpiar_nombre(file.file_name, f"tebeo.{file.file_format.value}")


def abrir_archivo(ruta: str) -> int:
    """Descriptor de lectura; no sigue un enlace final ni se queda esperando en una tubería."""
    return os.open(ruta, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)


def abrir_comprobado(ruta: str) -> tuple[io.FileIO, os.stat_result]:
    """El archivo abierto y su `stat` si es normal, legible y no un enlace simbólico; si no,
    `OSError`.

    Una carpeta intermedia sí puede ser un enlace: la misma regla que el lector.
    """
    fd = abrir_archivo(ruta)
    try:
        estado = os.fstat(fd)
        if not stat.S_ISREG(estado.st_mode):
            raise OSError("no es un archivo normal")
        return io.FileIO(fd, "rb"), estado
    except BaseException:
        os.close(fd)
        raise


def comprobar_archivo(ruta: str) -> os.stat_result:
    """Solo el `stat` de `abrir_comprobado`: se abre de verdad (y no con `os.access`) para que
    valga lo que diga el disco."""
    archivo, estado = abrir_comprobado(ruta)
    archivo.close()
    return estado


async def preparar_descarga(db: AsyncSession, file_id: UUID) -> Descarga:
    file = await db.get(File, file_id)
    if file is None or file.issue_id is None or file.is_missing:
        raise NoDescargableError
    try:
        archivo, estado = await asyncio.to_thread(abrir_comprobado, file.file_path)
    except (OSError, ValueError) as exc:
        raise NoDescargableError from exc
    return Descarga(archivo, nombre_de_descarga(file), estado)
