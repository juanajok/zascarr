"""BL-BIB6: casar un CBL con los números de la biblioteca y guardarlo como lista de lectura.

Solo ordena lo que ya hay: no crea series ni números, no busca, no descarga y no sale a la red.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import String, bindparam, func, or_, select, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.core.cbl import MAX_ENTRADAS, EntradaCbl, LibroCbl
from zascarr.core.matcher import normalize_title
from zascarr.core.volumen import volumen_explicito
from zascarr.models import Issue, ReadingList, ReadingListItem, Series
from zascarr.services import listas_lectura

ENCONTRADO = "encontrado"
CONFIRMAR = "confirmar"
FALTA = "falta"
REPETIDO = "repetido"

MAX_CANDIDATOS = 5
#: Un `Volume` de este rango es el año de inicio de la serie; fuera, un ordinal (supuesto, §2.0).
_ANIOS = range(1900, 2100)

NINGUNO_ELEGIDO = "No hay ningún número que añadir."


@dataclass(frozen=True)
class Fila:
    """Un número de la biblioteca con lo que hace falta para casarlo."""
    issue_id: str
    serie_id: str
    serie: str
    start_year: int | None
    volume: int | None
    numero: str
    clave: str | None
    titulo_norm: str
    cv_numero: int | None
    cv_serie: int | None


@dataclass(frozen=True)
class Casacion:
    entrada: EntradaCbl
    estado: str
    nivel: int | None = None
    candidatos: tuple[Fila, ...] = ()
    #: R3: casó por nombre, pero Comic Vine identifica ese número o esa serie como otros.
    contradice: bool = False


@dataclass(frozen=True)
class Importacion:
    lista_id: UUID
    anadidos: int
    saltados: int


def _compacto(titulo_norm: str) -> str:
    return titulo_norm.replace(" ", "")


def _admite_sin_anio(fila: Fila, volumen: int | None) -> bool:
    """Guarda R-6: por nombre no se casa una serie con año o volumen conocido y distinto."""
    if volumen is None or volumen in _ANIOS:
        return fila.start_year is None and fila.volume is None
    return volumen_explicito(fila.volume, fila.serie) in (None, volumen)


def _mismo_volumen(fila: Fila, volumen: int) -> bool:
    if volumen in _ANIOS:
        return fila.start_year == volumen
    return volumen_explicito(fila.volume, fila.serie) == volumen


def _contradice(e: EntradaCbl, fila: Fila) -> bool:
    """Un identificador presente en los dos lados y distinto (R3). Si falta, no contradice."""
    return any(del_fichero is not None and propio is not None and del_fichero != propio
               for del_fichero, propio in ((e.cv_numero, fila.cv_numero),
                                           (e.cv_serie, fila.cv_serie)))


def casar(entradas: list[EntradaCbl], filas: list[Fila],
          claves: dict[str, str]) -> list[Casacion]:
    """Niveles N1→N5: el primero que da algún número decide (R-4). `claves` es la clave de
    número (`f_number_key`) de cada `Number` del fichero."""
    por_cv: dict[int, list[Fila]] = defaultdict(list)
    por_serie_cv: dict[tuple, list[Fila]] = defaultdict(list)
    por_titulo: dict[tuple, list[Fila]] = defaultdict(list)
    por_compacto: dict[tuple, list[Fila]] = defaultdict(list)
    for f in filas:
        if f.cv_numero is not None:
            por_cv[f.cv_numero].append(f)
        if f.clave is None:
            continue
        if f.cv_serie is not None:
            por_serie_cv[(f.cv_serie, f.clave)].append(f)
        por_titulo[(f.titulo_norm, f.clave)].append(f)
        por_compacto[(_compacto(f.titulo_norm), f.clave)].append(f)

    def niveles(e: EntradaCbl):
        yield 1, por_cv.get(e.cv_numero, [])
        clave = claves.get(e.numero)
        if clave is None:
            return
        yield 2, por_serie_cv.get((e.cv_serie, clave), [])
        titulo = normalize_title(e.serie)
        if not titulo:
            return
        mismos = por_titulo.get((titulo, clave), [])
        if e.volumen is not None:
            yield 3, [f for f in mismos if _mismo_volumen(f, e.volumen)]
        yield 4, [f for f in mismos if _admite_sin_anio(f, e.volumen)]
        yield 5, [f for f in por_compacto.get((_compacto(titulo), clave), [])
                  if _admite_sin_anio(f, e.volumen)]

    resultado: list[Casacion] = []
    vistos: set[str] = set()
    for e in entradas:
        nivel, hallados = None, []
        if e.valida:
            nivel, hallados = next(((n, c) for n, c in niveles(e) if c), (None, []))
        unicos = sorted({f.issue_id: f for f in hallados}.values(),
                        key=lambda f: (f.start_year or 9999, f.serie.lower(), f.volume or 0,
                                       f.issue_id))
        # Solo los niveles por nombre (N3–N5) pueden contradecir a un identificador (R3).
        contradice = bool(unicos) and nivel >= 3 and all(_contradice(e, f) for f in unicos)
        if not unicos:
            resultado.append(Casacion(e, FALTA))
        elif len(unicos) > 1 or contradice:
            resultado.append(Casacion(e, CONFIRMAR, nivel, tuple(unicos[:MAX_CANDIDATOS]),
                                      contradice))
        else:
            estado = REPETIDO if unicos[0].issue_id in vistos else ENCONTRADO
            vistos.add(unicos[0].issue_id)
            resultado.append(Casacion(e, estado, nivel, tuple(unicos)))
    return resultado


_CLAVES = text(
    "SELECT v, public.f_number_key(v) FROM unnest(:numeros) AS v"
).bindparams(bindparam("numeros", type_=ARRAY(String)))


def _consulta_filas():
    return (select(Issue.id, Series.id, Series.title, Series.start_year, Series.volume,
                   Issue.issue_number, Issue.number_key, Series.title_norm,
                   Issue.comic_vine_id, Series.comic_vine_id)
            .join(Series, Series.id == Issue.series_id))


async def buscar_filas(db: AsyncSession,
                       entradas: list[EntradaCbl]) -> tuple[list[Fila], dict[str, str]]:
    """Candidatos de la biblioteca en un máximo de cuatro consultas, sin una por entrada."""
    validas = [e for e in entradas if e.valida]
    if not validas:
        return [], {}
    numeros = sorted({e.numero for e in validas})
    claves = {v: k for v, k in (await db.execute(_CLAVES, {"numeros": numeros})).all()
              if k is not None}
    las_claves = sorted(set(claves.values()))
    consultas = []
    ids = sorted({e.cv_numero for e in validas if e.cv_numero is not None})
    if ids:
        consultas.append(_consulta_filas().where(Issue.comic_vine_id.in_(ids)))
    series_cv = sorted({e.cv_serie for e in validas if e.cv_serie is not None})
    if series_cv and las_claves:
        consultas.append(_consulta_filas().where(
            Series.comic_vine_id.in_(series_cv), Issue.number_key.in_(las_claves)))
    titulos = sorted({t for e in validas if (t := normalize_title(e.serie))})
    if titulos and las_claves:
        compactos = sorted({_compacto(t) for t in titulos})
        consultas.append(_consulta_filas().where(
            or_(Series.title_norm.in_(titulos),
                func.replace(Series.title_norm, " ", "").in_(compactos)),
            Issue.number_key.in_(las_claves)))
    filas: dict[str, Fila] = {}
    for consulta in consultas:
        for (iid, sid, titulo, inicio, volumen, numero, clave, norm, cv_n,
             cv_s) in (await db.execute(consulta)).all():
            filas[str(iid)] = Fila(str(iid), str(sid), titulo, inicio, volumen, numero or "",
                                   clave, norm or "", cv_n, cv_s)
    return list(filas.values()), claves


async def vista_previa(db: AsyncSession, entradas: list[EntradaCbl]) -> list[Casacion]:
    """Solo lectura (R-1)."""
    filas, claves = await buscar_filas(db, entradas)
    return casar(entradas, filas, claves)


async def confirmar(db: AsyncSession, elegidos: list[str], *, destino: UUID | None,
                    nombre: str = "", descripcion: str = "") -> Importacion:
    """Guarda los números elegidos, en su orden. No confía en la vista previa: revalida todo.
    No hace `commit`. Lanza `ListaInvalidaError` con el texto visible."""
    if len(elegidos) > MAX_ENTRADAS:
        raise listas_lectura.ListaInvalidaError(
            "La lista tiene más de 2.000 números. Divídela en partes más pequeñas.")
    pedidos: list[UUID] = []
    ilegibles = 0
    for valor in elegidos:
        try:
            pedidos.append(UUID(valor))
        except ValueError:
            ilegibles += 1
    pedidos = list(dict.fromkeys(pedidos))
    existentes: set[UUID] = set()
    if pedidos:
        existentes = {UUID(str(i)) for i in (await db.execute(
            select(Issue.id).where(Issue.id.in_(pedidos)))).scalars().all()}
    validos = [i for i in pedidos if i in existentes]
    saltados = ilegibles + len(pedidos) - len(validos)
    if not validos:
        raise listas_lectura.ListaInvalidaError(NINGUNO_ELEGIDO)
    ya: set[UUID] = set()
    ultima = 0
    if destino is None:
        lista = await listas_lectura.crear(db, nombre, descripcion)
    else:
        lista = await db.get(ReadingList, destino)
        if lista is None:
            raise listas_lectura.ListaInvalidaError("La lista ya no existe.")
        for issue_id, posicion in (await db.execute(
                select(ReadingListItem.issue_id, ReadingListItem.position)
                .where(ReadingListItem.reading_list_id == destino))).all():
            ya.add(UUID(str(issue_id)))
            ultima = max(ultima, posicion)
    nuevos = [i for i in validos if i not in ya]
    for posicion, issue_id in enumerate(nuevos, ultima + 1):
        db.add(ReadingListItem(reading_list_id=lista.id, issue_id=issue_id, position=posicion))
    await db.flush()
    return Importacion(lista.id, len(nuevos), saltados)


async def libros_de_lista(db: AsyncSession,
                          lista_id: UUID) -> tuple[ReadingList, list[LibroCbl]] | None:
    """La lista en su orden, con solo lo que se exporta (§2.6)."""
    lista = await db.get(ReadingList, lista_id)
    if lista is None:
        return None
    filas = (await db.execute(
        select(Issue, Series)
        .join(ReadingListItem, ReadingListItem.issue_id == Issue.id)
        .join(Series, Series.id == Issue.series_id)
        .where(ReadingListItem.reading_list_id == lista_id)
        .order_by(ReadingListItem.position, Issue.issue_number)
    )).all()
    return lista, [LibroCbl(
        s.title, i.issue_number, s.start_year,
        i.release_date.year if i.release_date else None,
        s.comic_vine_id, i.comic_vine_id) for i, s in filas]
