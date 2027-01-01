"""BL-COMP1: qué números recopila un tomo, dicho por la persona. Sin IA, sin red y sin mover nada.

La lista del archivo (`File.metadata_["numeros_cubiertos"]`) es lo único que se guarda (#1729). Vale
mientras el archivo esté disponible y vinculado a una publicación de la serie que no sea una grapa.
"""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import Integer, String, and_, case, cast, delete, func, or_, select, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from zascarr.models import Base, File, Issue, IssueFormat, Series

LISTA = "numeros_cubiertos"
#: La escribían versiones anteriores en cada número. Ya no se lee; se limpia al pasar.
MARCA_ANTIGUA = "cubierto_por_tomo"
CREADA_POR_TOMO = {"origen": "tomo"}
#: Lo que no es un dato de la ficha: identidad, orden y apuntes internos de las tareas.
_SIN_DATOS_PROPIOS = {"id", "series_id", "issue_number", "number_key", "volume", "format",
                      "metadata", "locked_fields", "sort_order", "enrichment_attempted_at",
                      "upgrade_scanned_at", "created_at", "updated_at"}


def _enteros(lista):
    """(elementos de la lista, el valor como entero). Lo que no es un número queda a NULL."""
    dichos = func.jsonb_array_elements_text(lista).table_valued("value", name="dichos")
    texto = cast(dichos.c.value, String)
    return dichos, _entero(texto)


def _entero(texto):
    return cast(case((texto.op("~")("^[0-9]{1,9}$"), texto), else_=None), Integer)


def numeros_en_tomos():
    """(issue_id, file_id, tomo_id): cada número suelto y los tomos válidos que lo recopilan.

    Parte de los pocos archivos con lista, no de cada número: se resuelve en una pasada.
    """
    archivo, tomo, numero = aliased(File), aliased(Issue), aliased(Issue)
    lista = archivo.metadata_[LISTA]
    dichos, valor = _enteros(case((func.jsonb_typeof(lista) == "array", lista),
                                  else_=cast([], JSONB)))
    return (
        select(numero.id.label("issue_id"), archivo.id.label("file_id"), tomo.id.label("tomo_id"))
        .select_from(archivo).join(tomo, tomo.id == archivo.issue_id).join(dichos, true())
        .join(numero, and_(numero.series_id == tomo.series_id,
                           numero.format == IssueFormat.SINGLE_ISSUE,
                           _entero(func.trim(numero.issue_number)) == valor))
        .where(archivo.is_missing.is_(False), archivo.metadata_.has_key(LISTA),
               or_(tomo.format != IssueFormat.SINGLE_ISSUE, tomo.issue_number.is_(None)))
    )


def recopilado_en_un_tomo():
    """Condición SQL sobre `Issue`. No depende de la fila: PostgreSQL la calcula una vez."""
    return Issue.id.in_(select(numeros_en_tomos().subquery().c.issue_id))


def numeros_disponibles():
    """(series_id, numero) de cada archivo disponible: el de la grapa, o los que recopila el tomo.

    No pide que el número tenga ficha: un «Tomo 1» ocupa el #1 de la serie y la grapa #1 no puede
    tener la suya. Es una sola pasada, sin repetir nada por serie: contado
    serie a serie, el coste estimado activaba el JIT de PostgreSQL y el filtro de la Biblioteca
    pasaba de 0,3 a 7,5 s.
    """
    archivo, publicacion = aliased(File), aliased(Issue)
    lista = archivo.metadata_[LISTA]
    dichos, numero = _enteros(case(
        (and_(publicacion.format == IssueFormat.SINGLE_ISSUE,
              publicacion.issue_number.is_not(None)),
         func.jsonb_build_array(func.trim(publicacion.issue_number))),
        (func.jsonb_typeof(lista) == "array", lista),
        else_=cast([], JSONB)))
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


async def crear_fichas(db: AsyncSession, series_id) -> set[str]:
    """Da ficha a cada número recopilado que no la tenga. Devuelve los recopilados. Solo flush."""
    listas = (await db.execute(
        select(File.metadata_).join(Issue, Issue.id == File.issue_id)
        .where(Issue.series_id == series_id, File.metadata_.has_key(LISTA)))).scalars().all()
    recopilados = {int(n) for meta in listas for n in numeros_de(meta)}
    ocupados: set[str] = set()
    for issue in (await db.execute(
            select(Issue).where(Issue.series_id == series_id))).scalars():
        texto = (issue.issue_number or "").strip()
        if issue.volume in (None, 1):
            ocupados.add(texto)
        if issue.format == IssueFormat.SINGLE_ISSUE and texto.isdigit():
            ocupados.add(str(int(texto)))
        if MARCA_ANTIGUA in (issue.metadata_ or {}):
            issue.metadata_ = {k: v for k, v in issue.metadata_.items() if k != MARCA_ANTIGUA}
    for n in sorted(recopilados):
        if str(n) not in ocupados:
            db.add(Issue(series_id=series_id, issue_number=str(n), format=IssueFormat.SINGLE_ISSUE,
                         metadata_=dict(CREADA_POR_TOMO), locked_fields=["series_id"]))
    await db.flush()
    return {str(n) for n in recopilados}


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
    quitados -= await crear_fichas(db, series_id)
    if quitados:
        await _retirar_sin_uso(db, series_id, quitados)
    return True
