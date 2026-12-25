"""Descargar una serie entera al dispositivo (BL-LEC13).

Reparte los archivos de una serie en partes y genera el ZIP de cada una al vuelo: sin copia
temporal, sin comprimir y con el tamaño conocido de antemano. Solo lectura.
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import time
import unicodedata
import zipfile
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass, replace
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.core.importer_triage import natural_key
from zascarr.models import File, FileFormat, Issue, Series
from zascarr.services.descarga_dispositivo import (
    abrir_archivo,
    comprobar_archivo,
    limpiar_nombre,
    nombre_de_descarga,
)
from zascarr.services.lector import archivos_por_defecto

logger = structlog.get_logger(__name__)

#: Lo que se pierde como mucho si se corta. Por debajo de 2 GiB no hace falta ZIP64.
LIMITE_PARTE = 1024**3
TRAMO = 64 * 1024

# Bytes fijos del formato ZIP: cabecera local, descriptor final con firma, entrada del
# directorio central y cierre. El nombre va dos veces.
_POR_ARCHIVO = 30 + 16 + 46
_CIERRE = 22


class ArchivoCambiadoError(Exception):
    """Un archivo no es el anunciado o ya no está. Sin rutas: puede acabar en un registro."""


class Hueco:
    """Una descarga de serie a la vez (D5). Solo se usa desde el bucle de eventos."""

    def __init__(self) -> None:
        self.ocupado = False

    def tomar(self) -> bool:
        if self.ocupado:
            return False
        self.ocupado = True
        return True

    def soltar(self) -> None:
        self.ocupado = False


HUECO = Hueco()


@dataclass(frozen=True)
class Elemento:
    file_id: str
    ruta: str
    nombre: str
    tamano: int | None
    numero: str | None


@dataclass(frozen=True)
class Parte:
    elementos: tuple[Elemento, ...]

    @property
    def tamano(self) -> int:
        return sum(e.tamano or 0 for e in self.elementos)

    @property
    def tamano_zip(self) -> int:
        return _CIERRE + self.tamano + sum(
            _POR_ARCHIVO + 2 * len(e.nombre.encode()) for e in self.elementos)

    @property
    def version(self) -> str:
        """Cambia si cambian los archivos, su orden, su nombre o su tamaño."""
        contenido = [(e.file_id, e.nombre, e.tamano) for e in self.elementos]
        return hashlib.sha256(json.dumps(contenido).encode()).hexdigest()[:16]

    @property
    def etiqueta(self) -> str:
        numeros = [e.numero for e in self.elementos if e.numero]
        if not numeros:
            n = len(self.elementos)
            return f"{n} publicación" if n == 1 else f"{n} publicaciones"
        if len(numeros) == 1:
            return f"número {numeros[0]}"
        return f"números {numeros[0]} a {numeros[-1]}"


@dataclass(frozen=True)
class PlanDeSerie:
    titulo: str
    partes: tuple[Parte, ...]
    #: Demasiado grandes para una parte o sin tamaño conocido: se bajan por su enlace.
    aparte: tuple[Elemento, ...]
    por_confirmar: int
    hay_cbr: bool

    @property
    def elementos(self) -> tuple[Elemento, ...]:
        return tuple(e for p in self.partes for e in p.elementos) + self.aparte

    @property
    def tamano(self) -> int:
        return sum(e.tamano or 0 for e in self.elementos)

    def nombre_zip(self, indice: int) -> str:
        base = limpiar_nombre(self.titulo.replace("/", "-").replace("\\", "-"), "serie")
        cuantas = len(self.partes)
        return f"{base}.zip" if cuantas == 1 else f"{base} ({indice} de {cuantas}).zip"


def _sin_repetir(elementos: list[Elemento]) -> Parte:
    """Nombres únicos sin distinguir mayúsculas ni cómo se codifican los acentos.

    El dispositivo puede no distinguirlos, y al descomprimir un archivo pisaría al otro.
    """
    def clave(nombre: str) -> str:
        return unicodedata.normalize("NFC", nombre).casefold()

    usados: set[str] = set()
    siguiente: dict[str, int] = {}  # sin él, muchos nombres iguales se recorren cada vez
    salida = []
    for e in elementos:
        base, extension = os.path.splitext(e.nombre)
        nombre, original = e.nombre, clave(e.nombre)
        n = siguiente.get(original, 2)
        while clave(nombre) in usados:
            nombre, n = f"{base} ({n}){extension}", n + 1
        siguiente[original] = n
        usados.add(clave(nombre))
        salida.append(replace(e, nombre=nombre))
    return Parte(tuple(salida))


def _repartir(elementos: list[Elemento]) -> tuple[Parte, ...]:
    grupos: list[list[Elemento]] = []
    suma = 0
    for e in elementos:
        tamano = e.tamano or 0
        if not grupos or suma + tamano > LIMITE_PARTE:
            grupos.append([])
            suma = 0
        grupos[-1].append(e)
        suma += tamano
    return tuple(_sin_repetir(g) for g in grupos)


async def planificar(db: AsyncSession, series_id: UUID) -> PlanDeSerie | None:
    """Qué se descarga y en cuántas partes, solo con la BD. `None` si la serie no existe."""
    serie = await db.get(Series, series_id)
    if serie is None:
        return None
    filas = (await db.execute(
        select(File, Issue).join(Issue, File.issue_id == Issue.id)
        .where(Issue.series_id == series_id))).all()
    numeros: dict[str, Issue] = {}
    archivos: dict[str, list[File]] = {}
    for f, issue in filas:
        numeros[str(issue.id)] = issue
        disponibles = archivos.setdefault(str(issue.id), [])
        if not f.is_missing:
            disponibles.append(f)
    # El que abriría «Leer»; si el lector no puede con ninguno (PDF, EPUB), el primero por nombre.
    de_leer = {str(i): a.id for i, a in (await archivos_por_defecto(db, list(numeros))).items()}

    def orden(clave: str) -> tuple:
        i = numeros[clave]
        return (i.sort_order is None, i.sort_order or 0.0, not i.issue_number,
                natural_key(i.issue_number or i.title or ""), clave)

    elegidos: list[File] = []
    for clave in sorted(numeros, key=orden):
        candidatos = sorted(archivos[clave], key=lambda f: f.file_name)
        if candidatos:
            elegidos.append(next((f for f in candidatos if str(f.id) == de_leer.get(clave)),
                                 candidatos[0]))
    elementos = [Elemento(str(f.id), f.file_path, nombre_de_descarga(f), f.file_size_bytes,
                          numeros[str(f.issue_id)].issue_number) for f in elegidos]

    def cabe(e: Elemento) -> bool:
        return e.tamano is not None and e.tamano <= LIMITE_PARTE

    return PlanDeSerie(
        titulo=serie.title,
        partes=_repartir([e for e in elementos if cabe(e)]),
        aparte=tuple(e for e in elementos if not cabe(e)),
        por_confirmar=len(numeros) - len(elegidos),
        hay_cbr=any(f.file_format is FileFormat.CBR for f in elegidos))


def _identidad(estado: os.stat_result) -> tuple[int, int, int, int]:
    return (estado.st_dev, estado.st_ino, estado.st_size, estado.st_mtime_ns)


def _comprobar_parte(parte: Parte) -> list[os.stat_result]:
    estados = []
    for e in parte.elementos:
        try:
            estado = comprobar_archivo(e.ruta)
        except (OSError, ValueError):
            raise ArchivoCambiadoError from None
        if estado.st_size != e.tamano:
            raise ArchivoCambiadoError
        estados.append(estado)
    return estados


async def comprobar_parte(parte: Parte) -> list[os.stat_result]:
    """El `stat` de cada archivo, o `ArchivoCambiadoError` si alguno no es el anunciado."""
    return await asyncio.to_thread(_comprobar_parte, parte)


class _Salida(io.RawIOBase):
    """Destino sin retroceso para `zipfile`: guarda solo lo que aún no se ha enviado."""

    def __init__(self) -> None:
        super().__init__()
        self._trozos: list[bytes] = []
        self._posicion = 0

    def writable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._posicion

    def write(self, datos) -> int:
        trozo = bytes(datos)
        self._trozos.append(trozo)
        self._posicion += len(trozo)
        return len(trozo)

    def sacar(self) -> bytes:
        junto = b"".join(self._trozos)
        self._trozos.clear()
        return junto


def _abrir(ruta: str) -> io.FileIO:
    fd = abrir_archivo(ruta)
    try:
        return io.FileIO(fd, "rb")
    except OSError:  # p. ej. ahora es una carpeta: Python no cierra un descriptor ajeno
        os.close(fd)
        raise


def _leer(f: io.FileIO, n: int) -> bytes:
    return f.read(n) or b""


def _fecha(estado: os.stat_result) -> tuple[int, int, int, int, int, int]:
    """La del archivo, dentro de lo que admite un ZIP (1980–2107)."""
    t = time.localtime(estado.st_mtime)
    if not 1980 <= t.tm_year <= 2107:
        return (1980, 1, 1, 0, 0, 0)
    return (t.tm_year, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec)


def _tramos(parte: Parte, estados: list[os.stat_result]) -> Iterator[bytes]:
    salida = _Salida()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_STORED) as z:
        for e, previsto in zip(parte.elementos, estados, strict=True):
            # Se abre una sola vez y se lee ESE descriptor: lo entregado es lo comprobado.
            with closing(_abrir(e.ruta)) as f:
                if _identidad(os.fstat(f.fileno())) != _identidad(previsto):
                    raise ArchivoCambiadoError
                info = zipfile.ZipInfo(e.nombre, _fecha(previsto))
                info.external_attr = 0o644 << 16
                info.file_size = falta = previsto.st_size
                with z.open(info, "w") as destino:
                    while falta:
                        datos = _leer(f, min(TRAMO, falta))
                        if not datos:
                            raise ArchivoCambiadoError
                        destino.write(datos)
                        falta -= len(datos)
                        yield salida.sacar()
                if _identidad(os.fstat(f.fileno())) != _identidad(previsto):
                    raise ArchivoCambiadoError
    yield salida.sacar()


def generar_zip(series_id: UUID, parte: Parte, estados: list[os.stat_result]) -> Iterator[bytes]:
    """El ZIP por tramos. Si algo cambia a mitad, falla: nunca rellena ni se salta un archivo."""
    try:
        yield from _tramos(parte, estados)
    except (ArchivoCambiadoError, OSError) as exc:
        logger.warning("descarga_serie.interrumpida", serie=str(series_id),
                       motivo=type(exc).__name__)
        # `from None`: el error original lleva la ruta y el servidor lo escribe en su registro.
        raise ArchivoCambiadoError("la descarga de la serie se ha interrumpido") from None
