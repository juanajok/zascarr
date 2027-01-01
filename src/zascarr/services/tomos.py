"""BL-COMP1: qué números recopila un tomo, dicho por la persona. Sin IA, sin red y sin mover nada.

La lista del archivo (`File.metadata_["numeros_cubiertos"]`) manda. La marca `cubierto_por_tomo`
de cada número se recalcula a partir de ella y solo vale si el archivo sigue disponible y vinculado
a una publicación de la misma serie: la regla de `lector.lecturas_por_numero`.
"""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import Integer, String, case, cast, func, literal, select, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from zascarr.models import File, Issue, IssueFormat, Series

LISTA = "numeros_cubiertos"
MARCA = "cubierto_por_tomo"
FORMA_DE_UUID = "^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$"


def marca_de_tomo():
    """La marca como id. La que no tiene forma de id no casa con ninguno, en vez de romper."""
    texto = Issue.metadata_[MARCA].astext
    return case((texto.op("~*")(FORMA_DE_UUID), cast(texto, PG_UUID(as_uuid=True))), else_=None)


def cubierto_por_tomo():
    """Condición SQL sobre `Issue`: lo recopila un tomo disponible de su misma serie."""
    archivo, tomo = aliased(File), aliased(Issue)
    return (
        select(literal(1)).select_from(archivo).join(tomo, tomo.id == archivo.issue_id)
        .where(archivo.id == marca_de_tomo(), archivo.is_missing.is_(False),
               tomo.series_id == Issue.series_id)
        .correlate(Issue).exists()
    )


def numeros_sin_ficha():
    """(series_id, numero) recopilados que no tienen grapa en el catálogo donde poner la marca.

    Pasa con un «Tomo 1»: ocupa el #1 de la serie y la grapa #1 no se puede crear.
    """
    archivo, tomo, grapa = aliased(File), aliased(Issue), aliased(Issue)
    lista = case((func.jsonb_typeof(archivo.metadata_[LISTA]) == "array", archivo.metadata_[LISTA]),
                 else_=cast([], JSONB))
    dichos = func.jsonb_array_elements_text(lista).table_valued("value", name="dichos")
    valor = dichos.c.value
    numero = cast(case((cast(valor, String).op("~")("^[0-9]{1,9}$"), cast(valor, String)),
                       else_=None), Integer)
    return (
        select(tomo.series_id.label("series_id"), numero.label("numero"))
        .select_from(archivo).join(tomo, tomo.id == archivo.issue_id).join(dichos, true())
        .where(archivo.metadata_.has_key(LISTA), archivo.is_missing.is_(False), numero.is_not(None),
               ~select(literal(1)).where(
                   grapa.series_id == tomo.series_id, grapa.format == IssueFormat.SINGLE_ISSUE,
                   grapa.issue_number == cast(numero, grapa.issue_number.type),
               ).correlate(tomo, dichos).exists())
    ), tomo.series_id, numero


def en_rangos(numeros) -> str:
    """['1','2','3','7'] → «1-3, 7», el mismo formato que se escribe."""
    tramos: list[list[int]] = []
    for n in sorted({int(x) for x in numeros if str(x).isdigit()}):
        if tramos and n == tramos[-1][1] + 1:
            tramos[-1][1] = n
        else:
            tramos.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in tramos)


def numeros_de(archivo_metadata) -> list[str]:
    lista = (archivo_metadata or {}).get(LISTA)
    return [str(n) for n in lista if str(n).isdigit()] if isinstance(lista, list) else []


def de_la_publicacion(issue: Issue) -> str:
    """Lo que dicen sus archivos ya cargados, sin consultar."""
    return en_rangos({n for f in getattr(issue, "files", None) or []
                      for n in numeros_de(getattr(f, "metadata_", None))})


def admite_lista(issue: Issue) -> bool:
    """Una grapa no recopila números; un tomo o un especial, con o sin número, sí."""
    formato = getattr(issue, "format", None) or IssueFormat.SINGLE_ISSUE
    return formato != IssueFormat.SINGLE_ISSUE or not issue.issue_number


async def recalcular(db: AsyncSession, series_id) -> None:
    """Deja las marcas de la serie como dicen las listas de sus archivos. Solo hace flush."""
    archivos = (await db.execute(
        select(File.id, File.metadata_).join(Issue, Issue.id == File.issue_id)
        .where(Issue.series_id == series_id, File.metadata_.has_key(LISTA))
        .order_by(File.is_missing, File.id))).all()
    tomo_de: dict[int, str] = {}
    for file_id, meta in archivos:      # los disponibles primero
        for n in numeros_de(meta):
            tomo_de.setdefault(int(n), str(file_id))
    ocupados: set[str] = set()
    for issue in (await db.execute(
            select(Issue).where(Issue.series_id == series_id))).scalars():
        texto = (issue.issue_number or "").strip()
        if issue.volume in (None, 1):
            ocupados.add(texto)
        if issue.format != IssueFormat.SINGLE_ISSUE or not texto.isdigit():
            marca = None
        else:
            ocupados.add(str(int(texto)))
            marca = tomo_de.get(int(texto))
        meta = issue.metadata_ or {}
        if meta.get(MARCA) != marca:
            issue.metadata_ = {**{k: v for k, v in meta.items() if k != MARCA},
                               **({MARCA: marca} if marca else {})}
    for n, file_id in sorted(tomo_de.items()):
        if str(n) not in ocupados:
            db.add(Issue(series_id=series_id, issue_number=str(n), format=IssueFormat.SINGLE_ISSUE,
                         metadata_={"origen": "tomo", MARCA: file_id}, locked_fields=["series_id"]))
    await db.flush()


async def declarar(db: AsyncSession, series_id: UUID, issue_id: UUID, texto: str) -> bool:
    """Guarda qué números recopila esa publicación; vacío, ninguno. `False` si no existe.

    El commit es de quien llama. La serie se bloquea: dos cambios a la vez no se pisan.
    """
    from zascarr.services.especiales import EspecialSinNumeroError, parsear_rango_de_numeros

    await db.execute(select(Series.id).where(Series.id == series_id).with_for_update())
    issue = await db.get(Issue, issue_id)
    if issue is None or issue.series_id != series_id:
        return False
    if not admite_lista(issue):
        raise EspecialSinNumeroError("Un número suelto no recopila otros")
    archivos = (await db.execute(select(File).where(File.issue_id == issue_id))).scalars().all()
    if not archivos:
        raise EspecialSinNumeroError("Esta publicación no tiene ningún archivo")
    numeros = parsear_rango_de_numeros(texto)
    for archivo in archivos:        # las copias de un tomo recopilan lo mismo
        archivo.metadata_ = {**{k: v for k, v in (archivo.metadata_ or {}).items() if k != LISTA},
                             **({LISTA: numeros} if numeros else {})}
    await db.flush()
    await recalcular(db, series_id)
    return True
