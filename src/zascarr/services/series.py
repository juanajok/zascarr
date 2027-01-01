# ruff: noqa: E501
"""
SeriesService — listado/filtrado de series (C1).

Fuente única de verdad para la rejilla de biblioteca (`web/library.py`)
y la API JSON (`api/series.py`) — mismo motivo que `WishlistService`:
una sola query, no una copia en cada router. Los filtros por personaje y
saga usan JOIN explícito, no `.any()` anidado: `Issue` no tiene una
relationship inversa a `StoryArcIssue` (solo `StoryArc.arc_issues`), así
que el join hace falta de todos modos ahí, y se usa el mismo estilo
también para personaje por consistencia y para evitar dos EXISTS
correlacionados anidados.
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import (
    Integer,
    String,
    and_,
    case,
    cast,
    exists,
    func,
    literal,
    or_,
    select,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.core.generos import patrones_de_genero
from zascarr.models import (
    Character,
    Creator,
    File,
    Genre,
    Issue,
    IssueCreator,
    IssueFormat,
    MetadataSource,
    Publisher,
    ReadingProgress,
    ReadingStatus,
    Series,
    SeriesKind,
    StoryArc,
    StoryArcIssue,
    Tag,
    issue_characters,
    series_genres,
    series_tags,
)
from zascarr.services.busqueda_titulo import condicion_de_titulo
from zascarr.services.idiomas import condicion_idioma
from zascarr.services.numeros_fuente import CLAVE, Cuenta, contar, lista_vigente
from zascarr.services.tomos import cubierto_por_tomo, numeros_sin_ficha


def pagina_efectiva(page: int, total: int, page_size: int) -> int:
    """Página que de verdad se sirve: 1..última, o 1 si no hay resultados.

    Función pura para que la URL, la plantilla y el servicio usen el mismo
    cálculo. Permite corregir `page>pages` ANTES del `offset` (sin un segundo
    SELECT), que es el requisito de rendimiento de BL-IT01 (#283, AC-08).
    """
    if total <= 0:
        return 1
    paginas = (total + page_size - 1) // page_size
    return min(max(page, 1), paginas)


async def alternar_favorita(db: AsyncSession, series_id: UUID) -> bool | None:
    """Marca/desmarca una serie como favorita local; devuelve el valor o None."""
    serie = await db.get(Series, series_id)
    if serie is None:
        return None
    serie.favorite = not bool(serie.favorite)
    await db.flush()
    return serie.favorite


class SeriesService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def _list_series(
        self,
        page: int = 1,
        page_size: int = 20,
        tradition: str | None = None,
        status: str | None = None,
        search: str | None = None,
        publisher_id: UUID | None = None,
        genre: str | None = None,
        character_id: UUID | None = None,
        story_arc_id: UUID | None = None,
        author_id: UUID | None = None,
        solo_favoritas: bool = False,
        language: str | None = None,
        edition_kind: str | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
        etiquetas_positivas: tuple[str, ...] = (),
        etiquetas_negativas: tuple[str, ...] = (),
        leido: str | None = None,
        con_issues: bool = False,
        orden: str = "titulo",
        coleccion: str | None = None,
        coleccion_ids: set[UUID] | None = None,
        kind: str | None = None,
        format: str | None = None,
        puntuacion: str | None = None,
        *,
        corregir_pagina: bool = True,
    ) -> tuple[list[Series], int, int]:
        """Consulta común: `(items, total, página_efectiva)`.

        `corregir_pagina=False` conserva el contrato histórico de la API
        (`page` fuera de rango devuelve items vacíos y el llamador sigue
        informando la página pedida); la biblioteca usa True para no gastar
        un segundo SELECT.
        """
        query = select(Series)

        if tradition:
            query = query.where(Series.tradition == tradition)
        if kind:
            query = query.where(Series.kind == kind)
        if format:
            # EXISTS por id: una serie con varios formatos aparece UNA vez.
            query = query.where(Series.id.in_(
                select(Issue.series_id).where(Issue.format == format)))
        rating_max = (
            select(func.max(ReadingProgress.rating))
            .join(Issue, Issue.id == ReadingProgress.issue_id)
            .where(Issue.series_id == Series.id)
            .correlate(Series)
            .scalar_subquery()
        )
        if puntuacion == "con":
            query = query.where(rating_max.is_not(None))
        elif puntuacion == "sin":
            query = query.where(rating_max.is_(None))
        elif puntuacion == "4-5":
            query = query.where(rating_max >= 4)
        if status:
            query = query.where(Series.status == status)
        if coleccion:
            condicion = condicion_estado_coleccion(coleccion)
            if condicion is not None:
                query = query.where(condicion)
        if coleccion_ids is not None:
            # Compatibilidad con llamadores antiguos que ya resolvieron los IDs.
            query = query.where(Series.id.in_(coleccion_ids))
        if search:
            # #664: el full-text generaba `plainto_tsquery` con config english
            # (aunque el vector fuera spanish), así que «lobo»/«criminal» no
            # encontraban sus raíces. La búsqueda principal es subcadena sobre
            # la columna normalizada (`f_title_norm`, mismo criterio que
            # `normalize_title`), insensible a tildes/mayúsculas y con parciales.
            # U49: palabra a palabra, no el texto seguido.
            condicion_titulo = condicion_de_titulo(search)
            if condicion_titulo is not None:
                query = query.where(condicion_titulo)
        if publisher_id:
            query = query.where(Series.publisher_id == publisher_id)
        if genre:
            # U43: se busca el texto tal cual (U36) y las etiquetas/alias de los
            # géneros conocidos. La ficha y el filtro comparten
            # `core/generos.py`; no se reescriben filas ni se inventan géneros.
            patrones = patrones_de_genero(genre)
            if patrones:
                condiciones = []
                for patron in patrones:
                    like = f"%{patron}%"
                    condiciones.extend((
                        func.f_title_norm(Genre.name).like(like),
                        func.f_title_norm(func.coalesce(Genre.name_es, "")).like(like),
                    ))
                # U62: también la etiqueta visible que es ese género, comparada entera:
                # son texto libre y una coincidencia parcial traería series ajenas.
                query = query.where(or_(
                    Series.id.in_(
                        select(series_genres.c.series_id)
                        .join(Genre, Genre.id == series_genres.c.genre_id)
                        .where(or_(*condiciones))
                    ),
                    Series.id.in_(
                        select(series_tags.c.series_id)
                        .join(Tag, Tag.id == series_tags.c.tag_id)
                        .where(func.f_title_norm(Tag.name).in_(patrones),
                               series_tags.c.oculta.is_(False))
                    ),
                ))
        # #665: nunca JOIN + DISTINCT. El ORDER BY usa `coalesce(...)`, que no
        # está en el SELECT de `series`; PostgreSQL rechaza esa combinación con
        # DISTINCT. Subconsultas por id, como en las etiquetas (BL-ETQ1b).
        if character_id:
            query = query.where(Series.id.in_(
                select(Issue.series_id)
                .join(issue_characters, issue_characters.c.issue_id == Issue.id)
                .where(issue_characters.c.character_id == character_id)
            ))
        if story_arc_id:
            query = query.where(Series.id.in_(
                select(Issue.series_id)
                .join(StoryArcIssue, StoryArcIssue.issue_id == Issue.id)
                .where(StoryArcIssue.story_arc_id == story_arc_id)
            ))
        if author_id:
            query = query.where(Series.id.in_(
                select(Issue.series_id)
                .join(IssueCreator, IssueCreator.issue_id == Issue.id)
                .where(IssueCreator.creator_id == author_id)
            ))
        if solo_favoritas:
            query = query.where(Series.favorite.is_(True))
        if language:
            query = query.where(condicion_idioma(Series.language, language))
        if edition_kind:
            query = query.where(Series.edition_kind == edition_kind)
        if year_from is not None:
            query = query.where(Series.start_year >= year_from)
        if year_to is not None:
            query = query.where(Series.start_year <= year_to)

        # BL-ETQ1b: EXISTS/NOT EXISTS por token; nunca JOIN+DISTINCT.
        for normalizado in etiquetas_positivas:
            query = query.where(Series.id.in_(
                select(series_tags.c.series_id).join(Tag, Tag.id == series_tags.c.tag_id)
                .where(Tag.name_norm == normalizado, series_tags.c.oculta.is_(False))
            ))
        for normalizado in etiquetas_negativas:
            query = query.where(Series.id.not_in(
                select(series_tags.c.series_id).join(Tag, Tag.id == series_tags.c.tag_id)
                .where(Tag.name_norm == normalizado, series_tags.c.oculta.is_(False))
            ))

        if leido in ("si", "leyendo", "no"):
            leidos = select(Issue.series_id).join(ReadingProgress, ReadingProgress.issue_id == Issue.id).where(
                ReadingProgress.status == ReadingStatus.COMPLETED)
            if leido == "si":
                query = query.where(Series.id.in_(leidos))
            elif leido == "leyendo":
                query = query.where(Series.id.in_(select(Issue.series_id).join(
                    ReadingProgress, ReadingProgress.issue_id == Issue.id).where(
                    ReadingProgress.status == ReadingStatus.READING)))
            else:
                query = query.where(Series.id.in_(select(Issue.series_id)))
                query = query.where(Series.id.not_in(leidos))
        if con_issues:
            query = query.where(Series.id.in_(select(Issue.series_id)))
        total = (await self.db.execute(
            select(func.count()).select_from(query.subquery())
        )).scalar() or 0

        pagina = pagina_efectiva(page, total, page_size) if corregir_pagina else page
        # BL-INF10: progreso de lectura sin una consulta por tarjeta. Tres subconsultas correladas
        # en la misma SELECT de la página; se guardan como atributos transitorios de la serie.
        leidos_lectura = (
            select(func.count(ReadingProgress.id))
            .join(Issue, Issue.id == ReadingProgress.issue_id)
            .where(Issue.series_id == Series.id,
                   ReadingProgress.status == ReadingStatus.COMPLETED)
            .correlate(Series)
            .scalar_subquery()
        )
        # U30: el denominador de lectura y la columna «En tu biblioteca» cuentan
        # los números disponibles, con el mismo criterio que la ficha. Antes
        # contaban todas las filas de `issues`, incluidas las que aún no tienes.
        total_numeros = (
            select(func.count(Issue.id))
            .where(
                Issue.series_id == Series.id,
                or_(
                    exists().where(
                        File.issue_id == Issue.id, File.is_missing.is_(False)
                    ),
                    cubierto_por_tomo(),
                ),
            )
            .correlate(Series)
            .scalar_subquery()
        )
        # U27: una lectura en curso no es «0 % leído» sin más; la tarjeta la nombra.
        en_curso_lectura = (
            select(func.count(ReadingProgress.id))
            .join(Issue, Issue.id == ReadingProgress.issue_id)
            .where(Issue.series_id == Series.id,
                   ReadingProgress.status == ReadingStatus.READING)
            .correlate(Series)
            .scalar_subquery()
        )
        orden = (orden or "titulo").strip().lower()
        if orden not in ("titulo", "titulo_desc", "anio_desc", "anio_asc", "reciente",
                         "valoracion", "leido_ultimo"):
            orden = "titulo"
        # #664: `sort_title` puede ser NULL en toda la biblioteca; el título
        # alfabético cae entonces a `title_norm` (norma de `f_title_norm`).
        titulo = func.coalesce(Series.sort_title, Series.title_norm)
        if orden == "titulo":
            ordenes = (titulo.asc().nulls_last(),
                       Series.start_year.asc().nulls_last(), Series.id.asc())
        elif orden == "titulo_desc":
            ordenes = (titulo.desc().nulls_last(),
                       Series.start_year.desc().nulls_last(), Series.id.desc())
        elif orden == "anio_desc":
            ordenes = (Series.start_year.desc().nulls_last(),
                       titulo.asc().nulls_last(), Series.id.asc())
        elif orden == "anio_asc":
            ordenes = (Series.start_year.asc().nulls_last(),
                       titulo.asc().nulls_last(), Series.id.asc())
        elif orden == "valoracion":
            rating_orden = (
                select(func.max(ReadingProgress.rating))
                .join(Issue, Issue.id == ReadingProgress.issue_id)
                .where(Issue.series_id == Series.id)
                .correlate(Series)
                .scalar_subquery()
            )
            ordenes = (rating_orden.desc().nulls_last(), titulo.asc().nulls_last(),
                       Series.id.asc())
        elif orden == "leido_ultimo":
            ultima_lectura = (
                select(func.max(ReadingProgress.last_read_at))
                .join(Issue, Issue.id == ReadingProgress.issue_id)
                .where(Issue.series_id == Series.id)
                .correlate(Series)
                .scalar_subquery()
            )
            ordenes = (ultima_lectura.desc().nulls_last(),
                       titulo.asc().nulls_last(), Series.id.asc())
        else:
            ordenes = (Series.created_at.desc(), titulo.asc().nulls_last(),
                       Series.id.asc())
        query = query.order_by(*ordenes)
        query = query.add_columns(leidos_lectura.label("lectura_leidos"),
                                  total_numeros.label("lectura_total"),
                                  en_curso_lectura.label("lectura_en_curso"))
        query = query.offset((pagina - 1) * page_size).limit(page_size)
        resultado = await self.db.execute(query)
        # Los dobles de prueba antiguos solo implementan `.scalars()`.
        filas = (resultado.all() if hasattr(resultado, "all")
                 else list(resultado.scalars().all()))
        items = []
        for fila in filas:
            if isinstance(fila, Series):
                # Dobles de prueba que devuelven la serie suelta: sin agregado.
                serie, leidos_n, total_n, en_curso_n = fila, 0, 0, 0
            else:
                serie, leidos_n, total_n = fila[0], fila[1], fila[2]
                en_curso_n = fila[3] if len(fila) > 3 else 0
            serie.lectura_leidos = int(leidos_n or 0)
            serie.lectura_total = int(total_n or 0)
            serie.lectura_en_curso = bool(en_curso_n)
            items.append(serie)
        return items, total, pagina

    async def list_series(
        self,
        page: int = 1,
        page_size: int = 20,
        tradition: str | None = None,
        status: str | None = None,
        search: str | None = None,
        publisher_id: UUID | None = None,
        genre: str | None = None,
        character_id: UUID | None = None,
        story_arc_id: UUID | None = None,
        author_id: UUID | None = None,
        solo_favoritas: bool = False,
        language: str | None = None,
        edition_kind: str | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
        etiquetas_positivas: tuple[str, ...] = (),
        etiquetas_negativas: tuple[str, ...] = (),
        leido: str | None = None,
        con_issues: bool = False,
        orden: str = "titulo",
        coleccion: str | None = None,
        coleccion_ids: set[UUID] | None = None,
        kind: str | None = None,
        format: str | None = None,
        puntuacion: str | None = None,
    ) -> tuple[list[Series], int]:
        """Contrato histórico `(items, total)` para API y tests."""
        items, total, _ = await self._list_series(
            page=page, page_size=page_size, tradition=tradition, status=status,
            search=search, publisher_id=publisher_id, genre=genre,
            character_id=character_id,
            story_arc_id=story_arc_id,
            author_id=author_id,
            solo_favoritas=solo_favoritas,
            language=language,
            edition_kind=edition_kind,
            year_from=year_from,
            year_to=year_to,
            etiquetas_positivas=etiquetas_positivas,
            etiquetas_negativas=etiquetas_negativas, leido=leido, con_issues=con_issues,
            orden=orden, coleccion=coleccion, coleccion_ids=coleccion_ids,
            kind=kind, format=format, puntuacion=puntuacion, corregir_pagina=False,
        )
        return items, total

    async def list_series_paginado(
        self,
        page: int = 1,
        page_size: int = 20,
        tradition: str | None = None,
        status: str | None = None,
        search: str | None = None,
        publisher_id: UUID | None = None,
        genre: str | None = None,
        character_id: UUID | None = None,
        story_arc_id: UUID | None = None,
        author_id: UUID | None = None,
        solo_favoritas: bool = False,
        language: str | None = None,
        edition_kind: str | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
        etiquetas_positivas: tuple[str, ...] = (),
        etiquetas_negativas: tuple[str, ...] = (),
        leido: str | None = None,
        con_issues: bool = False,
        orden: str = "titulo",
        coleccion: str | None = None,
        coleccion_ids: set[UUID] | None = None,
        kind: str | None = None,
        format: str | None = None,
        puntuacion: str | None = None,
    ) -> tuple[list[Series], int, int]:
        """Como `list_series`, pero devuelve también la página efectiva.

        La biblioteca la necesita para construir la URL canónica sin volver a
        consultar (`page>pages` no cuesta un segundo SELECT).
        """
        return await self._list_series(
            page=page, page_size=page_size, tradition=tradition, status=status,
            search=search, publisher_id=publisher_id, genre=genre,
            character_id=character_id,
            story_arc_id=story_arc_id,
            author_id=author_id,
            solo_favoritas=solo_favoritas,
            language=language,
            edition_kind=edition_kind,
            year_from=year_from,
            year_to=year_to,
            etiquetas_positivas=etiquetas_positivas,
            etiquetas_negativas=etiquetas_negativas, leido=leido, con_issues=con_issues,
            orden=orden, coleccion=coleccion, coleccion_ids=coleccion_ids,
            kind=kind, format=format, puntuacion=puntuacion,
        )

    async def list_publishers_with_series(self) -> list[Publisher]:
        """Solo editoriales que de verdad tienen alguna serie — un
        dropdown con publishers vacíos no ayuda a filtrar nada."""
        return list((await self.db.execute(
            select(Publisher)
            .where(Publisher.id.in_(select(Series.publisher_id).where(Series.publisher_id.is_not(None))))
            .order_by(Publisher.name)
        )).scalars().all())

    async def nombres_de_filtros(
        self,
        publisher_id: UUID | None = None,
        character_id: UUID | None = None,
        story_arc_id: UUID | None = None,
        author_id: UUID | None = None,
    ) -> dict[str, str | None]:
        """Nombres legibles de los filtros activos, para sus chips.

        Una consulta por filtro presente (máximo tres) y ninguna si no hay
        filtros: el recuento de consultas de la biblioteca no depende del
        tamaño del catálogo (#283/BL-IT01).
        """
        nombres: dict[str, str | None] = {}
        if publisher_id is not None:
            nombres["publisher"] = (await self.db.execute(
                select(Publisher.name).where(Publisher.id == publisher_id)
            )).scalar()
        if character_id is not None:
            nombres["character"] = (await self.db.execute(
                select(Character.name).where(Character.id == character_id)
            )).scalar()
        if story_arc_id is not None:
            nombres["story_arc"] = (await self.db.execute(
                select(StoryArc.title).where(StoryArc.id == story_arc_id)
            )).scalar()
        if author_id is not None:
            nombres["author"] = (await self.db.execute(
                select(Creator.name).where(Creator.id == author_id)
            )).scalar()
        return nombres

    async def search_characters(self, query: str, limit: int = 20) -> list[Character]:
        query = (query or "").strip()
        if not query:
            return []
        return list((await self.db.execute(
            select(Character).where(Character.name.ilike(f"%{query}%")).order_by(Character.name).limit(limit)
        )).scalars().all())

    async def search_story_arcs(self, query: str, limit: int = 20) -> list[StoryArc]:
        query = (query or "").strip()
        if not query:
            return []
        return list((await self.db.execute(
            select(StoryArc).where(StoryArc.title.ilike(f"%{query}%")).order_by(StoryArc.title).limit(limit)
        )).scalars().all())

    async def search_creators(self, query: str, limit: int = 20) -> list[Creator]:
        """Autores cuyo nombre coincide; el filtro se aplica después por id."""
        texto = (query or "").strip()
        if not texto:
            return []
        return list((await self.db.execute(
            select(Creator).where(Creator.name.ilike(f"%{texto}%"))
            .order_by(Creator.name).limit(limit)
        )).scalars().all())


# Fuentes cuyo `total_issues` está ACREDITADO como recuento de GRAPAS, que es
# la unidad de esta vista (`SINGLE_ISSUE` con número entero).
#
# Se dejan fuera a propósito:
#   - AniList: cuenta CAPÍTULOS. `enricher.py::_find_anilist_match` mapea
#     `chosen.chapters` a `count_of_issues`, y los ficheros de manga son
#     TOMOS (`TRADE_PAPERBACK`). Restar tomos de capítulos daría una lista de
#     huecos enorme y falsa — el mismo error que este cambio viene a evitar,
#     solo que disfrazado de dato.
#   - Tebeosfera: da "números" de una colección que puede ser de tomos o de
#     álbumes; la unidad no está acreditada.
#   - GCD: fuente declarada pero sin implementar todavía.
# Acreditarlas exige reglas por tradición/fuente y datos que hoy no tenemos;
# mientras tanto, decir "no se puede calcular" es más honesto que inventarlo.

UNIDAD_DE_GRAPA = {MetadataSource.COMIC_VINE.value}

def condicion_estado_coleccion(tipo: str):
    """Condición SQL del estado derivado de #340, sin cargar la biblioteca.

    La posesión se cuenta en subconsultas correladas por serie, con la misma
    regla que `numeros_poseidos` (archivo disponible o cubierto por un tomo); la
    lista de la fuente, el total y la unidad salen de la propia fila. Así el
    filtro entra en la misma query paginada y en su COUNT. Es `contar` (BL-NUM1)
    escrito en SQL: `test_cuenta_numeros_pg` comprueba que dicen lo mismo.
    """
    decidida = (func.coalesce(
        Series.metadata_["coleccion"]["no_completar"].astext, "false") == "true")
    no_decidida = (func.coalesce(
        Series.metadata_["coleccion"]["no_completar"].astext, "false") != "true")
    def _tiene_publicacion():
        # SQL explícito y correlado: la subconsulta automática de SQLAlchemy se
        # corrompía al combinarse con la subconsulta de grapas de `faltan`
        # (incluía `series` dentro del EXISTS y daba falsos completos).
        return text(
            "EXISTS (SELECT 1 FROM issues i JOIN files f ON f.issue_id = i.id "
            "WHERE i.series_id = series.id AND f.is_missing = false)")

    def _sin_publicacion():
        return text(
            "NOT EXISTS (SELECT 1 FROM issues i JOIN files f ON f.issue_id = i.id "
            "WHERE i.series_id = series.id AND f.is_missing = false)")

    es_obra_unica = Series.kind == SeriesKind.ONE_SHOT
    regular_computable = and_(
        Series.total_issues.isnot(None), Series.total_issues > 0,
        Series.metadata_source.in_(UNIDAD_DE_GRAPA))
    regular_no_computable = or_(
        Series.total_issues.is_(None), Series.total_issues <= 0,
        Series.metadata_source.is_(None),
        Series.metadata_source.not_in(UNIDAD_DE_GRAPA))
    entrada = Series.metadata_[CLAVE]
    lista = entrada["numeros"]
    # Con `coalesce`: sin lista la comparación da NULL y ni ella ni su negación se cumplirían.
    con_lista = func.coalesce(and_(
        entrada["volumen"].astext == cast(Series.comic_vine_id, String),
        func.jsonb_typeof(lista) == "array",
        lista != cast([], JSONB),
        ~Series.locked_fields.contains(["total_issues"])), False)
    total = case((con_lista, func.jsonb_array_length(lista)), else_=Series.total_issues)
    numero = case((Issue.issue_number.op("~")("^[0-9]+$"), Issue.issue_number),
                  else_=None)
    numero_int = cast(numero, Integer)

    def _esperado(n):
        return case((con_lista, lista.bool_op("@>")(func.to_jsonb(n, type_=JSONB))),
                    else_=n.between(1, Series.total_issues))

    def _poseidos(es_esperado: bool):
        condicion = _esperado(numero_int) if es_esperado else ~_esperado(numero_int)
        sueltos, serie_del_tomo, n = numeros_sin_ficha()
        sin_ficha = (
            sueltos.with_only_columns(func.count(func.distinct(n)))
            .where(serie_del_tomo == Series.id, _esperado(n) if es_esperado else ~_esperado(n))
            .correlate(Series)
            .scalar_subquery()
        )
        return sin_ficha + (
            select(func.count(func.distinct(numero_int)))
            .select_from(Issue)
            .where(Issue.series_id == Series.id,
                   or_(exists().where(File.issue_id == Issue.id, File.is_missing.is_(False)),
                       cubierto_por_tomo()),
                   Issue.format == IssueFormat.SINGLE_ISSUE,
                   numero_int.isnot(None),
                   condicion)
            .correlate(Series)
            .scalar_subquery()
        )

    tienes = _poseidos(True)
    faltan = total - tienes
    otra_edicion = and_(con_lista, _poseidos(False) > tienes)
    computable = or_(and_(es_obra_unica, _tiene_publicacion()),
                     and_(~es_obra_unica, regular_computable, ~otra_edicion))
    no_computable = or_(and_(es_obra_unica, _sin_publicacion()),
                        and_(~es_obra_unica, or_(regular_no_computable, otra_edicion)))
    if tipo == "no_completar":
        return decidida
    if tipo == "no_calculable":
        return and_(no_decidida, no_computable)
    if tipo == "completa":
        # La obra única no resta grapas: con publicación está completa aunque
        # `total_issues` sea 1 y no haya ninguna grapa numerada.
        return and_(no_decidida, computable, or_(es_obra_unica, faltan <= 0))
    if tipo == "faltan":
        return and_(no_decidida, ~es_obra_unica, computable, faltan > 0)
    return None



@dataclass(frozen=True)
class Huecos:
    """Huecos de una serie y si el cálculo merece confianza.

    `computable=False` significa "no hay con qué calcularlo", NO "no falta
    nada": la UI debe decirlo en vez de enseñar una lista inventada.
    """
    faltantes: list[int]
    computable: bool
    motivo: str | None = None
    #: Valor interno de `metadata_source` (solo si es un `MetadataSource` válido y la causa es la UNIDAD de la fuente);
    #: nunca se imprime fuera del `<details>` «Ver el dato técnico» (C6, FR-11/FR-26).
    fuente: str | None = None
    #: BL-NUM1: números de la serie, cuántos de ellos tienes y los tuyos que no están entre ellos.
    #: `tienes + len(faltantes) == total` siempre que sea computable.
    total: int = 0
    tienes: int = 0
    fuera: tuple[int, ...] = ()
    #: `True` si se contó sobre la lista de la fuente; `False`, del 1 al total.
    con_lista: bool = False
    #: D2: la mayoría de tus números no están en la serie asignada.
    otra_edicion: bool = False


def cuenta_de_serie(series: Series, poseidos: set[int]) -> Cuenta:
    """La cuenta de una serie (`numeros_fuente.contar`) a partir de su fila.

    C2 (peer review): un Annual/especial no "cubre" el hueco de la grapa con
    el mismo número — eso lo garantiza `numero_de_grapa`, que exige
    `format=SINGLE_ISSUE` y un número entero, en vez de comparar floats.
    """
    return contar(series.total_issues, poseidos,
                  metadata=getattr(series, "metadata_", None),
                  comic_vine_id=getattr(series, "comic_vine_id", None),
                  protegidos=getattr(series, "locked_fields", None))


def lista_fiable(series: Series, poseidos: set[int]) -> frozenset[int] | None:
    """BL-INT9 (R5 y R14): los números de la serie según Comic Vine, o `None` si no hay de qué fiarse.

    Si la mayoría de los tuyos no están, la lista puede ser de otra serie. Que un número no figure
    no demuestra que no exista: la lista puede ser antigua (`lista_vigente` no mira su fecha)."""
    if cuenta_de_serie(series, poseidos).otra_edicion:
        return None
    return lista_vigente(series.metadata_, series.comic_vine_id, series.locked_fields)


def numeros_esperados(series: Series) -> frozenset[int]:
    """Qué números tiene la serie: la lista de su fuente o, si no la hay, del 1 al total."""
    return frozenset(cuenta_de_serie(series, set()).faltantes)


def numero_de_grapa(issue_number: str | None, formato) -> int | None:
    """Número entero si la fila ES una grapa numerada; `None` si no lo es.

    Solo una grapa (`SINGLE_ISSUE`) con número entero ocupa el hueco de la
    grapa de ese número. Un ómnibus/tomo #12 **no** es la grapa #12, y un
    `Annual 1` o un `1.5` tampoco tapan el hueco del nº 1 (regla de C2).
    """
    if formato != IssueFormat.SINGLE_ISSUE:
        return None
    if not issue_number or not issue_number.strip().isdigit():
        return None
    return int(issue_number.strip())


_GRAPA = literal(IssueFormat.SINGLE_ISSUE, Issue.format.type)


async def numeros_poseidos_por_serie(db: AsyncSession) -> dict[UUID, set[int]]:
    """Números de grapa poseídos, para TODAS las series, en una sola consulta.

    Versión agregada de `numeros_poseidos` para el dashboard (no N+1).
    """
    sueltos, serie_del_tomo, n = numeros_sin_ficha()
    filas = (await db.execute(
        select(Issue.series_id, Issue.issue_number, Issue.format,
               or_(
                   exists().where(File.issue_id == Issue.id,
                                  File.is_missing.is_(False)),
                   # Un tomo recopilatorio marca en el Issue que cubre ese número
                   # (2026-11-16): cuenta como poseído igual que un archivo real.
                   cubierto_por_tomo(),
               ).label("disponible"))
        .union_all(sueltos.with_only_columns(
            serie_del_tomo, cast(n, String), _GRAPA, true()))
    )).all()
    por_serie: dict[UUID, set[int]] = {}
    for series_id, numero, formato, disponible in filas:
        if not disponible:
            continue
        n = numero_de_grapa(numero, formato)
        if n is not None:
            por_serie.setdefault(series_id, set()).add(n)
    return por_serie


async def numeros_poseidos(db: AsyncSession, series_id: UUID) -> set[int]:
    """Números de grapa que la serie POSEE de verdad, mirando el DISCO.

    Por qué no `Issue.sort_order` (2026-09-27): **ningún código de `main`
    escribe ese campo** — la única derivación que existió (`_derive_sort_order`)
    se quedó en una rama abandonada. Medido con `scripts/medicion/censo_huecos.py`
    sobre una muestra: 0/18 issues con `sort_order` y **52 huecos inventados**
    en 5 series, porque con el conjunto vacío faltaban todos, `[1..N]`.

    Ahora la posesión sale de lo que hay en disco — un `File` con
    `is_missing=false`, el mismo criterio que ya usan los demás consumidores
    de "¿lo tengo?" (B7) — y del formato: solo una grapa cubre una grapa.
    """
    sueltos, serie_del_tomo, n = numeros_sin_ficha()
    filas = (await db.execute(
        select(Issue.issue_number, Issue.format,
               or_(
                   exists().where(File.issue_id == Issue.id,
                                  File.is_missing.is_(False)),
                   cubierto_por_tomo(),
               ).label("disponible"))
        .where(Issue.series_id == series_id)
        # Los que recopila un tomo y no tienen ficha donde poner la marca (BL-COMP1).
        .union_all(sueltos.with_only_columns(cast(n, String), _GRAPA, true())
                   .where(serie_del_tomo == series_id))
    )).all()
    poseidos: set[int] = set()
    for numero, formato, disponible in filas:
        if not disponible:
            continue
        n = numero_de_grapa(numero, formato)
        if n is not None:
            poseidos.add(n)
    return poseidos


#: C6 (V-B): cómo se nombra cada fuente en la frase del motivo (RESTRICCIÓN-4: el texto se construye AQUÍ y el valor
#: interno llega aparte). Es un tercer mapa a propósito (los de `web/` no cubren `comicinfo_xml`, `manual` ni «sin
#: fuente»); no se unifican en esta historia.
NOMBRE_PUBLICO_DE_FUENTE = {
    MetadataSource.COMIC_VINE.value: "viene de Comic Vine",
    MetadataSource.ANILIST.value: "viene de AniList",
    MetadataSource.TEBEOSFERA.value: "viene de Tebeosfera",
    MetadataSource.GCD.value: "viene de GCD",
    MetadataSource.COMICINFO_XML.value: "viene del propio archivo",
    MetadataSource.MANUAL.value: "alta a mano",
}
NOMBRE_SIN_FUENTE = "sin fuente"
MOTIVO_SIN_TOTAL = "la serie no tiene un total de números conocido"
MOTIVO_OTRA_EDICION = ("la mayoría de tus números no están en la serie de Comic Vine que tiene "
                       "asignada; puede ser otra edición")


def razon_de_no_calculable(series: Series) -> Huecos | None:
    """Puro (sin base de datos): `Huecos` no computable si la serie no se puede calcular por su total o por la unidad
    de su fuente; `None` si la comprobación previa no lo impide. La usa `huecos_de_serie` y la ficha, que necesita saber
    si es calculable también con política `ninguno` (donde el predicado sale antes de calcular huecos)."""
    # #1027: una obra autoconclusiva no se mide por grapas. `huecos_de_serie`
    # comprueba además que exista su publicación; aquí no hay BD para saberlo.
    if series.kind == SeriesKind.ONE_SHOT:
        return None
    if not series.total_issues:
        return Huecos([], False, MOTIVO_SIN_TOTAL)
    if series.metadata_source not in UNIDAD_DE_GRAPA:
        valida = series.metadata_source if series.metadata_source in NOMBRE_PUBLICO_DE_FUENTE else None
        nombre = NOMBRE_PUBLICO_DE_FUENTE.get(valida or "", NOMBRE_SIN_FUENTE)
        return Huecos(
            [], False,
            "el total de la serie no consta como número de grapas "
            f"({nombre}), así que no se puede comparar con los números que hay en disco",
            fuente=valida,
        )
    return None


async def huecos_de_serie(db: AsyncSession, series: Series,
                          poseidos: set[int] | None = None) -> Huecos:
    """Huecos de una serie, diciendo — explícitamente — si el cálculo es fiable.

    Antes de restar hay que comprobar que las dos cantidades hablan de lo
    MISMO: `total_issues` lo copia el enricher del catálogo y **no siempre
    cuenta grapas** (AniList cuenta capítulos y sus ficheros son tomos). Si la
    unidad no está acreditada, `computable=False` en vez de una resta inventada.

    `poseidos` permite reutilizar una consulta ya hecha (la ficha de serie
    necesita el conjunto igualmente, para pintar los números presentes).
    """
    if series.kind == SeriesKind.ONE_SHOT:
        publicacion = (await db.execute(
            select(Issue.id)
            .join(File, File.issue_id == Issue.id)
            .where(Issue.series_id == series.id, File.is_missing.is_(False))
            .limit(1)
        )).scalar_one_or_none()
        if publicacion is None:
            return Huecos([], False,
                          "sin publicación con archivo disponible: todavía no tiene "
                          "ningún tomo enlazado o el archivo está ausente")
        return Huecos([], True, None)
    no_calculable = razon_de_no_calculable(series)
    if no_calculable is not None:
        return no_calculable
    if poseidos is None:
        poseidos = await numeros_poseidos(db, series.id)
    cuenta = cuenta_de_serie(series, poseidos)
    otra = cuenta.otra_edicion
    return Huecos([] if otra else cuenta.faltantes, not otra, MOTIVO_OTRA_EDICION if otra else None,
                  total=cuenta.total, tienes=cuenta.tienes, fuera=cuenta.fuera,
                  con_lista=cuenta.con_lista, otra_edicion=otra)
