"""BL-COMP1: qué números recopila un tomo, dicho por la persona. Sin IA, sin red y sin mover nada.

La lista del archivo (`File.metadata_["numeros_cubiertos"]`) manda. La marca `cubierto_por_tomo`
de cada número se recalcula a partir de ella y solo vale si el archivo sigue disponible y vinculado
a una publicación de la misma serie: la regla de `lector.lecturas_por_numero`.
"""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import Integer, String, and_, case, cast, delete, func, select, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from zascarr.models import Base, File, Issue, IssueFormat, Series

LISTA = "numeros_cubiertos"
MARCA = "cubierto_por_tomo"
CREADA_POR_TOMO = {"origen": "tomo"}
#: Lo que no es un dato de la ficha: identidad, orden y apuntes internos de las tareas.
_SIN_DATOS_PROPIOS = {"id", "series_id", "issue_number", "number_key", "volume", "format",
                      "metadata", "locked_fields", "sort_order", "enrichment_attempted_at",
                      "upgrade_scanned_at", "created_at", "updated_at"}
FORMA_DE_UUID = "^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$"


def marca_de_tomo():
    """La marca como id. La que no tiene forma de id no casa con ninguno, en vez de romper."""
    texto = Issue.metadata_[MARCA].astext
    return case((texto.op("~*")(FORMA_DE_UUID), cast(texto, PG_UUID(as_uuid=True))), else_=None)


def cubierto_por_tomo():
    """Condición SQL sobre `Issue`: lo recopila un tomo disponible de su misma serie."""
    archivo, tomo = aliased(File), aliased(Issue)
    return (
        select(tomo.series_id).select_from(archivo).join(tomo, tomo.id == archivo.issue_id)
        .where(archivo.id == marca_de_tomo(), archivo.is_missing.is_(False))
        .correlate(Issue).scalar_subquery() == Issue.series_id
    )


def numeros_disponibles():
    """(series_id, numero) de cada archivo disponible: el de la grapa, o los que recopila el tomo.

    Sale de la lista del tomo y no de las marcas: un «Tomo 1» ocupa el #1 de la serie y la grapa #1
    no tiene ficha donde poner la marca. Es una sola pasada, sin repetir nada por serie: contado
    serie a serie, el coste estimado activaba el JIT de PostgreSQL y el filtro de la Biblioteca
    pasaba de 0,3 a 7,5 s.
    """
    archivo, publicacion = aliased(File), aliased(Issue)
    lista = archivo.metadata_[LISTA]
    dichos = func.jsonb_array_elements_text(case(
        (and_(publicacion.format == IssueFormat.SINGLE_ISSUE,
              publicacion.issue_number.is_not(None)),
         func.jsonb_build_array(func.trim(publicacion.issue_number))),
        (func.jsonb_typeof(lista) == "array", lista),
        else_=cast([], JSONB))).table_valued("value", name="dichos")
    texto = cast(dichos.c.value, String)
    numero = cast(case((texto.op("~")("^[0-9]{1,9}$"), texto), else_=None), Integer)
    return (
        select(publicacion.series_id.label("series_id"), numero.label("numero"))
        .select_from(archivo).join(publicacion, publicacion.id == archivo.issue_id)
        .join(dichos, true())
        .where(archivo.is_missing.is_(False), numero.is_not(None))
    ), publicacion.series_id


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
                         metadata_={**CREADA_POR_TOMO, MARCA: file_id},
                         locked_fields=["series_id"]))
    await db.flush()


def referencias_a_numeros() -> list:
    """Cada columna de la base que nombra un número. Sale del modelo: una tabla nueva ya cuenta."""
    return [fk.parent for tabla in Base.metadata.sorted_tables for fk in tabla.foreign_keys
            if fk.column is Issue.__table__.c.id]


async def _retirar_sin_uso(db: AsyncSession, series_id, numeros: set[str]) -> None:
    """Quita las fichas vacías que creó un tomo y que nadie ha usado (D-5).

    RISK: borra filas del catálogo. Solo las que creó un tomo, sin ningún dato y sin que otra tabla
    las nombre. Se bloquean antes de mirar: si alguien las estaba usando, el DELETE ya lo ve.
    """
    tabla = Issue.__table__
    vacias = [tabla.c[col.name].is_(None) for col in tabla.c if col.name not in _SIN_DATOS_PROPIOS]
    ids = (await db.execute(
        select(Issue.id).where(Issue.series_id == series_id, Issue.issue_number.in_(numeros),
                               Issue.metadata_ == CREADA_POR_TOMO, *vacias)
        .with_for_update())).scalars().all()
    if ids:
        await db.execute(delete(Issue).where(
            Issue.id.in_(ids), Issue.metadata_ == CREADA_POR_TOMO, *vacias,
            *(~select(col).where(col == Issue.id).correlate(Issue).exists()
              for col in referencias_a_numeros())))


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
    quitados = {n for a in archivos for n in numeros_de(a.metadata_)} - set(map(str, numeros))
    for archivo in archivos:        # las copias de un tomo recopilan lo mismo
        archivo.metadata_ = {**{k: v for k, v in (archivo.metadata_ or {}).items() if k != LISTA},
                             **({LISTA: numeros} if numeros else {})}
    await db.flush()
    await recalcular(db, series_id)
    if quitados:
        await _retirar_sin_uso(db, series_id, quitados)
    return True
