"""BL-C4 (#151): arcos/sagas en orden de lectura, aunque crucen series.

Solo lectura sobre `story_arcs` y `story_arc_issues.reading_order`. No crea ni
modifica arcos, no consulta fuentes y no toca archivos.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import and_, case, cast, exists, func, or_, select
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from zascarr.core.matcher import normalize_title
from zascarr.models import (
    File,
    Issue,
    ReadingProgress,
    ReadingStatus,
    Series,
    StoryArc,
    StoryArcIssue,
    Wishlist,
    WishlistOrigin,
)
from zascarr.services.ficha_numero import fecha_larga
from zascarr.services.lector import (
    CONTINUAR,
    RELEER,
    CandidatoDeLectura,
    LecturaDeNumero,
    elegir_destino_de_serie,
    lecturas_por_numero,
    orden_de_saga,
    terminado_para_seguir,
)

POR_PAGINA = 50
SIN_NUMERO = "Sin número"
_FORMA_DE_UUID = "^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$"


@dataclass(frozen=True)
class ArcoResumen:
    id: str
    title: str
    is_crossover: bool
    numeros: int
    series: int
    leidos: int = 0
    #: `metadata_["origen"]` del arco (`fandom_dc`, `reading_orders`, `continuity_guide`…);
    #: None en un arco manual. Solo se usa para la atribución del listado (SCR2 m-2).
    origen: str | None = None


@dataclass(frozen=True)
class FilaArco:
    orden: int
    issue_id: str
    series_id: str
    series: str
    numero: str
    titulo: str | None
    fecha: str | None
    disponible: bool
    leido: bool = False
    #: BL-OBJ1: «Leído» o en su última página (`terminado_para_seguir`).
    terminado: bool = False
    #: BL-SAGA1: archivo que abre «Leer»; None si ninguno es legible.
    archivo_id: str | None = None
    #: BL-SAGA1: no hay archivo propio, pero sí un tomo que lo recopila.
    en_tomo: bool = False

    @property
    def nombre(self) -> str:
        """Como `services.lector.nombre_de_numero`: sin número, el título."""
        if self.numerado:
            return f"{self.series} #{self.numero}"
        return self.titulo or SIN_NUMERO

    @property
    def numerado(self) -> bool:
        return self.numero != SIN_NUMERO

    @property
    def nombre_en_fila(self) -> str:
        """En la ficha siempre se ve la serie, también si el número no está numerado."""
        return self.nombre if self.numerado else f"{self.series} · {self.nombre}"


@dataclass(frozen=True)
class PaginaArcos:
    filas: list[ArcoResumen]
    total: int
    pagina: int
    paginas: int
    desde: int
    hasta: int
    #: ¿Hay en la página algún arco de Fandom? El listado pinta el aviso CC-BY-SA una vez.
    hay_fandom: bool = False
    #: ¿Hay algún arco reconciliado de una guía? El listado enlaza su fuente original.
    hay_guia: bool = False


@dataclass(frozen=True)
class SagaDeSerie:
    id: str
    title: str
    is_crossover: bool
    desde: int
    hasta: int
    total: int


@dataclass(frozen=True)
class DestinoDeSaga:
    """BL-SAGA1: por dónde empezar o seguir. `tipo`: empezar, continuar o releer."""
    tipo: str
    issue_id: str
    archivo_id: str
    nombre: str
    pagina: int = 0
    en_tomo: bool = False
    #: Números sin leer que van antes y no se pueden leer aquí.
    previos: int = 0


@dataclass(frozen=True)
class DetalleArco:
    id: str
    title: str
    description: str | None
    is_crossover: bool
    filas: list[FilaArco]
    series: int
    #: None si ningún número de la saga se puede leer.
    destino: DestinoDeSaga | None = None

    @property
    def leidos(self) -> int:
        return sum(1 for f in self.filas if f.leido)


def _leidos_en_un_tomo(arco_ids: list):
    """Por saga, números sin «Leído» propio recopilados en un tomo válido ya leído (BL-SAGA1).

    Misma validez que `lecturas_por_numero`. Solo se convierte la marca que tiene forma de id:
    otra no casa con ninguno, en vez de romper la consulta, y `files.id` conserva su índice.
    """
    texto = Issue.metadata_["cubierto_por_tomo"].astext
    marca = case((texto.op("~*")(_FORMA_DE_UUID), cast(texto, PG_UUID(as_uuid=True))), else_=None)
    tomo, propio, del_tomo = aliased(Issue), aliased(ReadingProgress), aliased(ReadingProgress)
    return (
        select(StoryArcIssue.story_arc_id, func.count(func.distinct(Issue.id)))
        .join(Issue, Issue.id == StoryArcIssue.issue_id)
        .join(File, File.id == marca)
        .join(tomo, and_(tomo.id == File.issue_id, tomo.series_id == Issue.series_id))
        .join(del_tomo, and_(del_tomo.issue_id == tomo.id,
                             del_tomo.status == ReadingStatus.COMPLETED))
        .outerjoin(propio, propio.issue_id == Issue.id)
        .where(StoryArcIssue.story_arc_id.in_(arco_ids), File.is_missing.is_(False),
               or_(propio.id.is_(None), propio.status != ReadingStatus.COMPLETED))
        .group_by(StoryArcIssue.story_arc_id)
    )


def _aparicion_actual(candidatos: list[CandidatoDeLectura], elegido: str) -> str:
    """Por qué número se iba en un tomo a medias que sale en varios puntos de la saga.

    Su progreso es uno solo. Se parte de `elegido`, la primera aparición, y se pasa a la siguiente
    mientras lo que hay en medio, de otros archivos, esté terminado o abandonado: así no se
    retrocede ni se salta nada sin leer.
    """
    inicio = next(n for n, c in enumerate(candidatos) if c.issue_id == elegido)
    archivo, hay_otro = candidatos[inicio].archivos[0].id, False
    for c in candidatos[inicio + 1:]:
        if c.archivos[0].id == archivo:
            if hay_otro:
                elegido, hay_otro = c.issue_id, False
        elif c.estado is ReadingStatus.DROPPED or terminado_para_seguir(
                c.estado, c.pagina, c.total_paginas, c.origen_total):
            hay_otro = True
        else:
            break
    return elegido


def _destino(filas: list[FilaArco], lecturas: list[LecturaDeNumero]) -> DestinoDeSaga | None:
    """La regla de «Continuar» de la ficha de serie, con el orden de la saga."""
    candidatos = [
        CandidatoDeLectura(
            issue_id=f.issue_id, numero=f.numero, orden=float(n), archivos=[x.archivo],
            preferido=None, estado=ReadingStatus.COMPLETED if x.leido else x.estado,
            pagina=x.pagina, file_id_progreso=None, ultima_lectura=x.ultima_lectura,
            total_paginas=x.total_paginas, origen_total=x.origen_total)
        for n, (f, x) in enumerate(zip(filas, lecturas, strict=True)) if x.archivo is not None]
    elegido = elegir_destino_de_serie(candidatos)
    if elegido is None or elegido.archivo_id is None:
        return None
    issue_id = (_aparicion_actual(candidatos, elegido.issue_id) if elegido.tipo == CONTINUAR
                else elegido.issue_id)
    indice = next(n for n, f in enumerate(filas) if f.issue_id == issue_id)
    empezada = any(x.leido or x.estado not in (ReadingStatus.UNREAD, ReadingStatus.DROPPED)
                   for x in lecturas)
    tipo = ("releer" if elegido.tipo == RELEER
            else "continuar" if elegido.tipo == CONTINUAR or empezada else "empezar")
    return DestinoDeSaga(
        tipo, issue_id, elegido.archivo_id, filas[indice].nombre, elegido.pagina,
        lecturas[indice].por_tomo,
        sum(1 for x in lecturas[:indice] if x.archivo is None and not x.leido))


async def listar_arcos(db: AsyncSession, pagina: int = 1) -> PaginaArcos:
    total = (await db.execute(
        select(func.count()).select_from(StoryArc))).scalar_one()
    paginas = max(1, (total + POR_PAGINA - 1) // POR_PAGINA)
    pagina = min(max(1, pagina), paginas)
    desde = (pagina - 1) * POR_PAGINA
    filas = (await db.execute(
        select(
            StoryArc.id, StoryArc.title, StoryArc.is_crossover,
            StoryArc.metadata_["origen"].astext.label("origen"),
            StoryArc.metadata_["fandom_dc"].astext.label("fandom_dc"),
            func.count(StoryArcIssue.issue_id).label("numeros"),
            func.count(func.distinct(Issue.series_id)).label("series"),
        )
        .outerjoin(StoryArcIssue, StoryArcIssue.story_arc_id == StoryArc.id)
        .outerjoin(Issue, Issue.id == StoryArcIssue.issue_id)
        .group_by(StoryArc.id, StoryArc.title, StoryArc.is_crossover,
                  StoryArc.metadata_["origen"].astext,
                  StoryArc.metadata_["fandom_dc"].astext)
        .order_by(StoryArc.title, StoryArc.id)
        .offset(desde).limit(POR_PAGINA))).all()
    ids = [f.id for f in filas]
    leidos: dict = {}
    if ids:
        leidos = dict((await db.execute(
            select(StoryArcIssue.story_arc_id, func.count(ReadingProgress.id))
            .join(ReadingProgress, ReadingProgress.issue_id == StoryArcIssue.issue_id)
            .where(StoryArcIssue.story_arc_id.in_(ids),
                   ReadingProgress.status == ReadingStatus.COMPLETED)
            .group_by(StoryArcIssue.story_arc_id)
        )).all())
        for arco_id, extra in (await db.execute(_leidos_en_un_tomo(ids))).all():
            leidos[arco_id] = leidos.get(arco_id, 0) + extra
    resumenes = [
        ArcoResumen(str(f.id), f.title, bool(f.is_crossover),
                    int(f.numeros or 0), int(f.series or 0),
                    int(leidos.get(f.id, 0)),
                    origen=f.origen or ("fandom_dc" if f.fandom_dc else None))
        for f in filas
    ]
    return PaginaArcos(
        filas=resumenes,
        total=total, pagina=pagina, paginas=paginas, desde=desde,
        hasta=min(desde + POR_PAGINA, total),
        hay_fandom=any(fila.origen == "fandom_dc" for fila in resumenes),
        hay_guia=any(fila.origen in ("reading_orders", "continuity_guide")
                     for fila in resumenes))


async def primera_portada_de_arco(db: AsyncSession, arco_id: UUID) -> tuple[str, str] | None:
    """Serie y número del primer miembro con archivo disponible (o el primero, si no hay)."""
    disponible = exists().where(File.issue_id == Issue.id, File.is_missing.is_(False))
    fila = (await db.execute(
        select(Issue.series_id, Issue.id)
        .join(StoryArcIssue, StoryArcIssue.issue_id == Issue.id)
        .where(StoryArcIssue.story_arc_id == arco_id)
        .order_by(disponible.desc(), StoryArcIssue.reading_order)
        .limit(1)
    )).first()
    return None if fila is None else (str(fila[0]), str(fila[1]))


async def detalle_arco(db: AsyncSession, arco_id: UUID) -> DetalleArco | None:
    arco = (await db.execute(
        select(StoryArc).where(StoryArc.id == arco_id))).scalar_one_or_none()
    if arco is None:
        return None
    filas = (await db.execute(
        select(
            StoryArcIssue.reading_order, Issue.id.label("issue_id"),
            Issue.issue_number, Issue.title.label("issue_title"),
            Issue.release_date, Series.id.label("series_id"),
            Series.title.label("series_title"),
        )
        .join(Issue, Issue.id == StoryArcIssue.issue_id)
        .join(Series, Series.id == Issue.series_id)
        .where(StoryArcIssue.story_arc_id == arco_id)
        .order_by(*orden_de_saga())
    )).all()
    por_numero = await lecturas_por_numero(db, [f.issue_id for f in filas])
    lecturas = [por_numero.get(f.issue_id, LecturaDeNumero()) for f in filas]
    detalle = [
        FilaArco(
            orden=int(f.reading_order), issue_id=str(f.issue_id),
            series_id=str(f.series_id), series=f.series_title,
            numero=f.issue_number or SIN_NUMERO, titulo=f.issue_title,
            fecha=fecha_larga(f.release_date),
            disponible=x.disponible, leido=x.leido,
            terminado=x.leido or terminado_para_seguir(
                x.estado, x.pagina, x.total_paginas, x.origen_total),
            archivo_id=x.archivo.id if x.archivo is not None else None,
            en_tomo=x.disponible and not x.propio)
        for f, x in zip(filas, lecturas, strict=True)
    ]
    return DetalleArco(
        id=str(arco.id), title=arco.title, description=arco.description,
        is_crossover=bool(arco.is_crossover), filas=detalle,
        series=len({f.series_id for f in detalle}), destino=_destino(detalle, lecturas))


@dataclass
class ResultadoPedidoArco:
    """BL-D7: resultado de pedir de una vez los números de una saga."""
    ok: bool
    errores: dict[str, str] = field(default_factory=dict)
    anadidos: int = 0
    ya_pedidos: int = 0
    en_biblioteca: int = 0
    total: int = 0


async def pedir_arco(db: AsyncSession, arco_id: UUID) -> ResultadoPedidoArco:
    """BL-D7: añade al wishlist los números de la saga que falten.

    No crea una tabla nueva: un deseo por `issue` es suficiente y el orden se
    conserva en `StoryArcIssue.reading_order` y en la prioridad del deseo. Los
    deseos son manuales: la retirada automática de la política de una serie no
    los toca. Los que ya están pedidos (incluidos los retirados) se omiten.
    """
    arco = await db.get(StoryArc, arco_id)
    if arco is None:
        return ResultadoPedidoArco(False, {"general": "La saga ya no existe."})
    filas = (await db.execute(
        select(StoryArcIssue.issue_id, StoryArcIssue.reading_order,
               Issue.series_id, Issue.issue_number)
        .join(Issue, Issue.id == StoryArcIssue.issue_id)
        .where(StoryArcIssue.story_arc_id == arco_id)
        .order_by(StoryArcIssue.reading_order, StoryArcIssue.issue_id)
    )).all()
    if not filas:
        return ResultadoPedidoArco(False, {"general": "La saga no tiene números."})
    # Cualquier deseo previo cuenta: un `retirado` no debe resucitar en un
    # pedido masivo; el coleccionista lo quitó a propósito. Los deseos de
    # política se guardan por (serie, número) con issue_id nulo (D8), así que
    # también hay que mirar esa clave para no duplicarlos.
    pedidos_issue = set()
    pedidos_politica = set()
    for issue_id, series_id, numero in (await db.execute(
            select(Wishlist.issue_id, Wishlist.series_id, Wishlist.numero)
            .where(Wishlist.issue_id.is_not(None) | Wishlist.series_id.is_not(None)))).all():
        if issue_id is not None:
            pedidos_issue.add(issue_id)
        if series_id is not None and numero is not None:
            pedidos_politica.add((series_id, int(numero)))
    # BL-SAGA1: lo que está en un tomo válido ya se tiene; pedirlo sería duplicarlo.
    en_biblioteca = {i for i, x in (await lecturas_por_numero(
        db, [f.issue_id for f in filas])).items() if x.disponible}
    anadidos = ya = biblioteca = 0
    for fila in filas:
        numero = None
        if fila.issue_number is not None and str(fila.issue_number).strip().isdigit():
            numero = int(str(fila.issue_number).strip())
        if fila.issue_id in en_biblioteca:
            biblioteca += 1
        elif (fila.issue_id in pedidos_issue
              or (fila.series_id, numero) in pedidos_politica):
            ya += 1
        else:
            db.add(Wishlist(
                issue_id=fila.issue_id, origen=WishlistOrigin.MANUAL,
                priority=int(fila.reading_order) or 1,
                notes=f"Saga: {arco.title}"))
            anadidos += 1
    await db.flush()
    return ResultadoPedidoArco(True, anadidos=anadidos, ya_pedidos=ya,
                               en_biblioteca=biblioteca, total=len(filas))


async def sagas_de_serie(db: AsyncSession, series_id: UUID) -> list[SagaDeSerie]:
    """Sagas en las que participa una serie, con su primera/última posición.

    Solo lee: no crea arcos ni modifica `reading_order`. Si la serie tiene varios
    números en una saga, ``desde``/``hasta`` acotan su tramo dentro del orden.
    """
    total_sq = (
        select(func.count(StoryArcIssue.issue_id))
        .where(StoryArcIssue.story_arc_id == StoryArc.id)
        .correlate(StoryArc)
        .scalar_subquery()
    )
    filas = (await db.execute(
        select(
            StoryArc.id, StoryArc.title, StoryArc.is_crossover,
            func.min(StoryArcIssue.reading_order).label("desde"),
            func.max(StoryArcIssue.reading_order).label("hasta"),
            total_sq.label("total"),
        )
        .join(StoryArcIssue, StoryArcIssue.story_arc_id == StoryArc.id)
        .join(Issue, Issue.id == StoryArcIssue.issue_id)
        .where(Issue.series_id == series_id)
        .group_by(StoryArc.id, StoryArc.title, StoryArc.is_crossover)
        .order_by(func.lower(StoryArc.title), StoryArc.id)
    )).all()
    return [
        SagaDeSerie(
            id=str(f.id), title=f.title, is_crossover=bool(f.is_crossover),
            desde=int(f.desde), hasta=int(f.hasta), total=int(f.total))
        for f in filas
    ]


@dataclass
class ResultadoArco:
    ok: bool
    errores: dict[str, str] = field(default_factory=dict)
    arco: StoryArc | None = None


def _titulo(valor: str) -> tuple[str, str | None]:
    titulo = (valor or "").strip()
    if not titulo:
        return "", "Escribe el título."
    if len(titulo) > 500:
        return "", "El título tiene que tener como mucho 500 caracteres."
    return titulo, None


async def crear_arco(db: AsyncSession, *, title: str, description: str,
                     is_crossover: bool) -> ResultadoArco:
    titulo, error = _titulo(title)
    errores = {}
    if error:
        errores["title"] = error
    descripcion = (description or "").strip()
    if len(descripcion) > 10_000:
        errores["description"] = "La descripción tiene que tener como mucho 10.000 caracteres."
    if errores:
        return ResultadoArco(False, errores)
    arco = StoryArc(title=titulo, description=descripcion or None,
                    is_crossover=bool(is_crossover))
    db.add(arco)
    await db.flush()
    return ResultadoArco(True, arco=arco)


async def editar_arco(db: AsyncSession, arco_id: UUID, *, title: str,
                      description: str, is_crossover: bool) -> ResultadoArco:
    arco = await db.get(StoryArc, arco_id)
    if arco is None:
        return ResultadoArco(False, {"general": "La saga ya no existe."})
    titulo, error = _titulo(title)
    errores = {}
    if error:
        errores["title"] = error
    descripcion = (description or "").strip()
    if len(descripcion) > 10_000:
        errores["description"] = "La descripción tiene que tener como mucho 10.000 caracteres."
    if errores:
        return ResultadoArco(False, errores, arco)
    arco.title = titulo
    arco.description = descripcion or None
    arco.is_crossover = bool(is_crossover)
    await db.flush()
    return ResultadoArco(True, arco=arco)


async def eliminar_arco(db: AsyncSession, arco_id: UUID) -> bool:
    arco = await db.get(StoryArc, arco_id)
    if arco is None:
        return False
    await db.delete(arco)      # cascade de story_arc_issues; no toca issues/files
    await db.flush()
    return True


_ANIO_AL_FINAL = re.compile(r"\s*\((\d{4})\)\s*$")


def _con_anio(serie: Series) -> str:
    return f"{serie.title} ({serie.start_year})" if serie.start_year else serie.title


async def _serie_por_texto(db: AsyncSession, texto: str) -> tuple[Series | None, str]:
    """Una serie por id (UUID) o por título, con su año si hace falta; si no, el motivo (U52).

    Sin tildes ni mayúsculas. Nunca elige por su cuenta entre dos series que se llaman igual.
    """
    texto = (texto or "").strip()
    if not texto:
        return None, "Escribe la serie."
    try:
        serie = await db.get(Series, UUID(texto))
        return serie, "" if serie is not None else "Esa serie ya no existe."
    except (ValueError, TypeError):
        pass
    filas = await _series_con_titulo(db, texto)
    if not filas and (anio := _ANIO_AL_FINAL.search(texto)):
        filas = [s for s in await _series_con_titulo(db, texto[:anio.start()])
                 if s.start_year == int(anio.group(1))]
    if len(filas) == 1:
        return filas[0], ""
    if not filas:
        return None, f"No hay ninguna serie llamada «{texto}» en tu biblioteca."
    nombres = ", ".join(f"«{_con_anio(s)}»" for s in filas[:5])
    return None, f"Hay {len(filas)} series con ese título. Escribe una de estas: {nombres}."


async def _series_con_titulo(db: AsyncSession, titulo: str) -> list[Series]:
    normalizado = normalize_title(titulo)
    if not normalizado:
        return []
    return list((await db.execute(
        select(Series).where(Series.title_norm == normalizado)
        .order_by(Series.start_year, Series.id))).scalars().all())


async def agregar_numero(db: AsyncSession, arco_id: UUID, *, serie: str,
                         numero: str, orden: int | None = None) -> ResultadoArco:
    arco = await db.get(StoryArc, arco_id)
    if arco is None:
        return ResultadoArco(False, {"general": "La saga ya no existe."})
    numero = (numero or "").strip()
    if not numero:
        return ResultadoArco(False, {"numero": "Escribe el número."})
    serie_obj, motivo = await _serie_por_texto(db, serie)
    if serie_obj is None:
        return ResultadoArco(False, {"serie": motivo})
    issue = (await db.execute(select(Issue).where(
        Issue.series_id == serie_obj.id, Issue.issue_number == numero))).scalar_one_or_none()
    if issue is None:
        return ResultadoArco(False, {
            "numero": f"No existe el nº {numero} en «{serie_obj.title}»."})
    existente = (await db.execute(select(StoryArcIssue).where(
        StoryArcIssue.story_arc_id == arco_id,
        StoryArcIssue.issue_id == issue.id))).scalar_one_or_none()
    if existente is not None:
        return ResultadoArco(False, {"numero": "Ese número ya está en la saga."})
    maximo = (await db.execute(
        select(func.max(StoryArcIssue.reading_order)).where(
            StoryArcIssue.story_arc_id == arco_id))).scalar_one() or 0
    posicion = max(1, min(int(orden) if orden is not None else maximo + 1, maximo + 1))
    if posicion <= maximo:
        await db.execute(
            StoryArcIssue.__table__.update()
            .where(StoryArcIssue.story_arc_id == arco_id,
                   StoryArcIssue.reading_order >= posicion)
            .values(reading_order=StoryArcIssue.reading_order + 1))
    db.add(StoryArcIssue(story_arc_id=arco_id, issue_id=issue.id, reading_order=posicion))
    await db.flush()
    return ResultadoArco(True, arco=arco)


async def quitar_numero(db: AsyncSession, arco_id: UUID, issue_id: UUID) -> bool:
    vinculo = await db.get(StoryArcIssue, (arco_id, issue_id))
    if vinculo is None:
        return False
    await db.delete(vinculo)
    await db.flush()
    filas = (await db.execute(
        select(StoryArcIssue).where(StoryArcIssue.story_arc_id == arco_id)
        .order_by(StoryArcIssue.reading_order))).scalars().all()
    for posicion, fila in enumerate(filas, start=1):
        fila.reading_order = posicion
    await db.flush()
    return True


async def mover_numero(db: AsyncSession, arco_id: UUID, issue_id: UUID, *, subir: bool) -> bool:
    filas = (await db.execute(
        select(StoryArcIssue).where(StoryArcIssue.story_arc_id == arco_id)
        .order_by(StoryArcIssue.reading_order))).scalars().all()
    indice = next((i for i, f in enumerate(filas) if f.issue_id == issue_id), None)
    if indice is None:
        return False
    destino = indice - 1 if subir else indice + 1
    if destino < 0 or destino >= len(filas):
        return True
    filas[indice].reading_order, filas[destino].reading_order = (
        filas[destino].reading_order, filas[indice].reading_order)
    await db.flush()
    return True
