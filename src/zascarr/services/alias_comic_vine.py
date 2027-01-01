"""BL-ALIAS1: propuestas de alias desde la ficha de Comic Vine.

El alta es local y sin red: el enricher ya trae la ficha. Nunca activa nada:
crea filas `propuesto` en `alias_importado` para que la persona las apruebe.
No toca `LocalAlias` ni sustituye una decisión existente.
"""
from __future__ import annotations

from collections.abc import Iterable
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.core.matcher import normalize_title
from zascarr.models import (
    AliasImportado,
    EstadoAlias,
    LocalAlias,
    OrigenAlias,
    Series,
)


async def importar_propuestas(db: AsyncSession, serie: Series,
                              aliases: Iterable[str]) -> list[AliasImportado]:
    """Crea propuestas para los alias que no existen ya (en ningún estado/origen).

    Se conserva el primer alias original de cada patrón en `procedencia`; el
    `patron_norm` es el que usará la búsqueda. Se salta el título de la serie.
    """
    titulo = normalize_title(serie.title or "")
    patrones: list[str] = []
    originales: dict[str, str] = {}
    for alias in aliases or ():
        original = (alias or "").strip()
        patron = normalize_title(original)
        if not patron or patron in titulo or patron in originales:
            # Un alias que ya está dentro del título canónico no añade una búsqueda nueva.
            continue
        patrones.append(patron)
        originales[patron] = original
    if not patrones:
        return []

    locales = set((await db.execute(
        select(LocalAlias.pattern_norm).where(LocalAlias.pattern_norm.in_(patrones))
    )).scalars().all())
    importados = set((await db.execute(
        select(AliasImportado.patron_norm).where(AliasImportado.patron_norm.in_(patrones))
    )).scalars().all())
    existentes = locales | importados

    creados: list[AliasImportado] = []
    for patron in patrones:
        if patron in existentes:
            continue
        nuevo = AliasImportado(
            id=uuid4(), alias_id=uuid4(), version=1, patron_norm=patron,
            series_id=serie.id, origen=OrigenAlias.IMPORTADO,
            estado=EstadoAlias.PROPUESTO, scope_path=None,
            procedencia={
                "fuente": "comic_vine",
                "comic_vine_id": getattr(serie, "comic_vine_id", None),
                "alias": originales[patron],
            })
        db.add(nuevo)
        creados.append(nuevo)
    if creados:
        await db.flush()
    return creados
