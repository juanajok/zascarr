"""BL-UX2: vincular, sin moverlo, un archivo cuyo nombre no trae número.

Contrato: `docs/design/especificacion-BL-UX2.md`. Dos casos: la obra entera (ADR
0022: la serie queda como tomo único) y un especial o tomo suelto (ADR 0016). En
ambos la publicación lleva `issue_number=NULL` y no se toca el disco. El
llamador hace el commit.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.core.numero_para_revisar import numero_para_revisar
from zascarr.models import (
    ASIGNACION_ESTADOS_VIVOS,
    AsignacionOperacion,
    File,
    Issue,
    IssueFormat,
    Series,
    SeriesKind,
)
from zascarr.services.especiales import FORMATOS_ESPECIAL
from zascarr.services.obras_autoconclusivas import FORMATOS_OBRA
from zascarr.utils.naming import parse_comic_filename

ETIQUETAS_DE_FORMATO = {
    IssueFormat.GRAPHIC_NOVEL: "Novela gráfica",
    IssueFormat.TRADE_PAPERBACK: "Tomo en rústica",
    IssueFormat.HARDCOVER: "Tapa dura",
    IssueFormat.ALBUM: "Álbum",
    IssueFormat.MANGA_TANKOBON: "Tomo de manga",
    IssueFormat.OMNIBUS: "Ómnibus",
}
FORMATOS = {
    "obra": tuple(f for f in FORMATOS_OBRA if f in ETIQUETAS_DE_FORMATO),
    "suelto": FORMATOS_ESPECIAL,
}
NADA = "No se ha vinculado nada."
# BL-UX8: formatos de la vista previa de una serie nueva (valen para las dos opciones).
FORMATOS_EN_EL_ALTA = tuple(
    (f.value, ETIQUETAS_DE_FORMATO[f])
    for f in FORMATOS["obra"] if f in FORMATOS["suelto"])


@dataclass(frozen=True)
class Opciones:
    titulo: str
    obra: bool
    suelto: bool

    @property
    def formatos(self) -> dict[str, list[tuple[str, str]]]:
        return {que: [(f.value, ETIQUETAS_DE_FORMATO[f]) for f in fs]
                for que, fs in FORMATOS.items()}


class SinNumeroError(ValueError):
    """No se puede vincular; el mensaje es para la persona."""


def sin_numero_en_el_nombre(nombre: str) -> bool:
    p = parse_comic_filename(nombre)
    return not numero_para_revisar(nombre, p).numero and not p.is_pack


async def _publicaciones(db: AsyncSession, serie_id: UUID) -> list[tuple[Issue, int]]:
    """Cada publicación de la serie con su número de archivos."""
    filas = await db.execute(
        select(Issue, func.count(File.id)).outerjoin(File, File.issue_id == Issue.id)
        .where(Issue.series_id == serie_id).group_by(Issue.id))
    return [(i, n) for i, n in filas.all()]


def _libre(issue: Issue, archivos: int) -> bool:
    return issue.issue_number is None and not archivos


def _admite_obra(serie: Series, publicaciones: list[tuple[Issue, int]]) -> bool:
    if serie.kind not in (SeriesKind.REGULAR, SeriesKind.ONE_SHOT):
        return False
    return not publicaciones or (len(publicaciones) == 1 and _libre(*publicaciones[0]))


async def opciones_sin_numero(db: AsyncSession, archivo_id: str, serie_id: UUID) -> Opciones | None:
    """Qué se ofrece para este archivo y esta serie; `None` si no es el caso. Solo lee."""
    archivo = await db.get(File, UUID(archivo_id))
    serie = await db.get(Series, serie_id)
    if (archivo is None or serie is None or archivo.issue_id is not None
            or archivo.review_dismissed or not sin_numero_en_el_nombre(archivo.file_name)):
        return None
    publicaciones = await _publicaciones(db, serie.id)
    return Opciones(titulo=serie.title, obra=_admite_obra(serie, publicaciones),
                    suelto=serie.kind != SeriesKind.ONE_SHOT)


async def vincular_sin_numero(
    db: AsyncSession, *, file_id: UUID, series_id: UUID, que: str, titulo: str, formato: str,
) -> None:
    """Comprueba todo otra vez, con la serie y el archivo bloqueados, y vincula."""
    titulo = titulo.strip()
    if que not in FORMATOS:
        raise SinNumeroError(f"Elige qué es este archivo. {NADA}")
    if not titulo or len(titulo) > 500:
        raise SinNumeroError(f"Escribe un título de hasta 500 caracteres. {NADA}")
    elegido = next((f for f in FORMATOS[que] if f.value == formato), None)
    if elegido is None:
        raise SinNumeroError(f"Ese formato no vale aquí. {NADA}")

    serie = await db.get(Series, series_id, with_for_update=True)
    if serie is None:
        raise SinNumeroError(f"La serie ya no está en tu biblioteca. {NADA}")
    archivo = await db.get(File, file_id, with_for_update=True)
    if archivo is None or archivo.issue_id is not None or archivo.review_dismissed:
        raise SinNumeroError(f"Ese archivo ya no está pendiente. {NADA}")
    if not sin_numero_en_el_nombre(archivo.file_name):
        raise SinNumeroError(f"El nombre del archivo trae número. {NADA}")
    en_curso = await db.execute(select(AsignacionOperacion.id).where(
        AsignacionOperacion.file_id == file_id,
        AsignacionOperacion.estado.in_(ASIGNACION_ESTADOS_VIVOS)).limit(1))
    if en_curso.first() is not None:
        raise SinNumeroError(f"ZascArr está trabajando con este archivo. {NADA}")
    if not await asyncio.to_thread(Path(archivo.file_path).is_file):
        raise SinNumeroError(f"El archivo no está en su carpeta. {NADA}")

    publicaciones = await _publicaciones(db, serie.id)
    if que == "obra":
        if not _admite_obra(serie, publicaciones):
            raise SinNumeroError(f"Esta serie ya tiene otras publicaciones. {NADA}")
        issue = publicaciones[0][0] if publicaciones else None
    else:
        if serie.kind == SeriesKind.ONE_SHOT:
            raise SinNumeroError(f"Esta serie es de tomo único. {NADA}")
        issue = next((i for i, n in publicaciones
                      if _libre(i, n) and (i.title or "").casefold() == titulo.casefold()), None)

    creado = issue is None
    if issue is None:
        issue = Issue(series_id=serie.id, issue_number=None, locked_fields=["series_id"],
                      metadata_={"sin_numero": True, "origen": "manual"},
                      metadata_source="manual")
        db.add(issue)
    issue.title, issue.format = titulo, elegido
    await db.flush()
    if que == "obra":
        serie.kind = SeriesKind.ONE_SHOT
        serie.follow_new_issues = False

    previo = archivo.metadata_source
    archivo.issue_id = issue.id
    archivo.metadata_source = "manual"
    archivo.metadata_ = {
        **(archivo.metadata_ or {}),
        "sin_numero": True,
        "match_status": "manual_one_shot" if que == "obra" else "manual_especial",
        # La misma forma que las demás vinculaciones: «Desvincular» la lee.
        "vinculo": {
            "version": 1, "tipo": "sin_numero", "operacion_id": str(uuid4()),
            "fecha": datetime.now(UTC).isoformat(), "serie_id": str(serie.id),
            "numero": None, "formato": elegido.value, "issue_creado": creado,
            "previo": {"metadata_source": previo},
        },
    }
    await db.flush()
