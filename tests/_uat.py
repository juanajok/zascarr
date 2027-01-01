"""Apoyo de las pruebas de U44–U54: una serie con números, archivos y lectura en Postgres real."""
from __future__ import annotations

from uuid import UUID, uuid4

from zascarr.models import (
    File,
    FileFormat,
    Issue,
    ReadingProgress,
    ReadingStatus,
    Series,
)


async def serie(s, titulo: str, anio: int | None = None, **campos) -> UUID:
    sid = uuid4()
    s.add(Series(id=sid, title=titulo, start_year=anio, **campos))
    await s.flush()
    return sid


async def numero(s, sid: UUID, n: str, *, archivo: bool = True, falta: bool = False,
                 estado: ReadingStatus | None = None, pagina: int = 0,
                 ruta: str | None = None, **campos) -> UUID:
    iid = uuid4()
    s.add(Issue(id=iid, series_id=sid, issue_number=n, volume=1, **campos))
    await s.flush()
    if archivo:
        s.add(File(id=uuid4(), issue_id=iid, file_path=ruta or f"/tmp/{uuid4()}.cbz",
                   file_name=f"{n}.cbz", file_format=FileFormat.CBZ, metadata_={},
                   is_missing=falta))
    if estado is not None:
        s.add(ReadingProgress(id=uuid4(), issue_id=iid, status=estado, current_page=pagina))
    await s.flush()
    return iid
