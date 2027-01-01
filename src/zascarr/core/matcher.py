"""
matcher.py — El corazón del Comic Intelligence Engine.

Recibe un TriageResult de capa 0 y decide una única cosa: a qué (series_id,
issue_id) canónicos pertenece este archivo. Tres salidas posibles:

  direct    — match inequívoco. El importer mueve el archivo y punto.
  fuzzy     — match probabilístico >= umbral. El importer mueve el archivo y
              registra el score; revisión manual opcional via wishlist.
  unsorted  — sin match fiable o EMPATE AMBIGUO. El archivo va a _Unsorted/
              con los candidatos adjuntos para decisión humana. La ambigüedad
              NUNCA se resuelve eligiendo el primero: es la fuente principal
              de bibliotecas corrompidas silenciosamente.

Estrategia de tres capas:

  Capa 0 — si TriageResult.strong_candidate, el título y número vienen del
           ComicInfo.xml: aquí solo se VALIDA contra la DB, no se adivina.
  Capa 1 — naming.py extrae (título, número, año) del filename sucio.
           En este módulo es un inyectable (extractor) para que los
           tests lo sustituyan por fixtures.
  Capa 2 — normalización + pg_trgm contra series. El fuzzy vive en
           PostgreSQL, no en Python: un índice GIN trgm hace la query en
           milisegundos incluso sobre miles de series.

Desambiguación por año y volumen:
  - "Batman" existe como (1940), (2011), (2016). Año = discriminador canónico.
  - Si el ComicInfo trae Volume, se usa como segundo discriminador cuando el
    año no resuelve el empate (e.g., Batman Vol.1 1940 vs Batman Vol.2 2011).
  - Sin año ni volumen y con varios candidatos => unsorted. Punto.

Correcciones respecto al diseño original:
  - normalize_title elimina puntos de abreviaciones antes de la limpieza
    general: "S.H.I.E.L.D." → "shield" en lugar de "s h i e l d".
  - decide() usa el campo Volume del ComicInfo como segundo discriminador
    cuando year no resuelve el empate entre candidatos.

Requisito de esquema:
  CREATE EXTENSION IF NOT EXISTS pg_trgm;
  CREATE INDEX ix_series_title_trgm ON series USING gin (title gin_trgm_ops);
  (Ya incluido en la migración Alembic 0001.)
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.core.anio_de_carpeta import empieza_despues
from zascarr.core.volumen import base_titulo, volumen_explicito, volumen_para_la_guarda
from zascarr.utils.naming import clave_de_coleccion, es_titulo_de_anual

# Umbral de similarity() de pg_trgm.
# 0.35: discrimina bien títulos cortos con tokens distintivos ("Sandman").
# Bajarlo genera cruces tipo "Thor" ~ "Thorgal".
# Ajustar SOLO con la suite de tests de naming en verde.
SIMILARITY_THRESHOLD = 0.35
FUZZY_THRESHOLD = 0.60      # por debajo: ruido, aunque supere el WHERE

# Alias de catálogo SEGUROS: mismo espacio de numeración,distinto título de
# release (traducción, prefijo editorial o forma abreviada). La clave es
# normalize_title() del título que sale del archivo; el valor es el título
# exacto de la serie en BD. No se meten aquí series con numeración propia
# ausente del catálogo (Emerald Warriors, ARGUS, Injustice Año N...).
CATALOG_ALIASES: dict[str, str] = {
    "100 balas": "100 Bullets",
    "shadow of the bat": "Batman: Shadow of the Bat",
    "shadow of the bat annual": "Batman: Shadow of the Bat Annual",
    "smallville temporada 11": "Smallville: Season Eleven",
    "wildcats": "WildC.A.T.s: Covert Action Teams",
    # «Horizontes Lejanos» es un volumen de la serie de Torrezno; la carpeta
    # y la etiqueta humana confirman el título canónico.
    "horizontes lejanos": "Las aventuras del Capitán Torrezno",
    "forever evil a r g u s": "Forever Evil: A.R.G.U.S",
    # Subtítulos que el catálogo guarda con dos puntos y que llegan como
    # alternativa de un nombre «Serie - Subtítulo». Son alias de título, no
    # una regla de identidad.
    "supergirl woman of tomorrow": "Supergirl: Woman of Tomorrow",
    "lazarus x 66": "Lazarus: X+66",
}

# B15: valor con el que se persiste una grapa suelta (models.IssueFormat.
# SINGLE_ISSUE). Se repite como literal a propósito: core/ no importa models/
# en ningún sitio y no es el momento de romper esa frontera. Un test
# (`test_formato_grapa_coincide_con_el_enum`) comprueba que siguen coincidiendo.
FORMATO_GRAPA = "single_issue"


def _seleccionar_issue(filas, formato_esperado: str | None) -> tuple[UUID | None, bool]:
    """La misma regla de `find_issue`, separada para compartirla con `find_issue_con_archivos`."""
    if not filas:
        return None, False
    if formato_esperado is None:
        if len(filas) == 1 and filas[0].format == FORMATO_GRAPA:
            return UUID(str(filas[0].id)), False
        return None, True
    coinciden = [f for f in filas if f.format == formato_esperado]
    if len(coinciden) == 1:
        return UUID(str(coinciden[0].id)), False
    return None, True

_ARTICLE_WORDS = r"the|el|la|los|las|le|les|il|lo|die|der|das"
# Artículo inicial: "The Sandman" → "Sandman". El (?:\s+|$) en vez de \s+
# a secas cubre el caso patológico de un título que ES solo el artículo
# ("The" a secas), que antes no matcheaba por no tener nada detrás.
_ARTICLE_LEADING = re.compile(rf"^(?:{_ARTICLE_WORDS})(?:\s+|$)", re.IGNORECASE)
# Artículo pospuesto tras coma: "Sandman, The" → "Sandman".
_ARTICLE_TRAILING = re.compile(rf",\s*(?:{_ARTICLE_WORDS})\s*$", re.IGNORECASE)
_ABBREV = re.compile(r"(?<=\w)\.(?=\w)")   # punto entre letras → eliminar
_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)
_WS = re.compile(r"\s+")

#: Sufijo de edición/volumen al final del título ya normalizado: «batman vol 1»,
#: «batman volume 2», «batman v3», «daredevil tomo 1». El parser extrae el
#: título limpio («Batman») porque el marcador de volumen no es parte del nombre
#: de la obra; el catálogo, en cambio, suele distinguir tomos como «Batman Vol 1»
#: y «Batman Vol 2». Sin esta equivalencia, «Batman #25» se quedaba en 0,54 de
#: similitud y no enlazaba aunque la serie y el número existieran.
_VOLUME_SUFFIX = re.compile(
    r"\s+(?:vol(?:umen)?\.?\s*\d+|v\s*\d+|tomo\s*\d+)$", re.IGNORECASE)


def _base_title(title: str) -> str:
    """Título sin el sufijo de volumen/edición final, ya normalizado."""
    return _VOLUME_SUFFIX.sub("", normalize_title(title)).strip()


_VOLUME_IN_NAME = re.compile(
    r"\b(?:vol(?:umen)?\.?|v|tomo)\s*(\d+)\b", re.IGNORECASE)
_YEAR_IN_NAME = re.compile(r"\((?:19|20)\d{2}\)")


def _desempatar_por_carpeta(tied: list[SeriesHit], carpeta: str) -> SeriesHit | None:
    """Desempata por el nombre de la carpeta, solo si hay evidencia única.

    Es una pista de contexto, nunca una identidad: la carpeta puede ser
    genérica («Comics», «Descargas») o contener otra cosa. Solo se usa cuando
    el matcher ya tiene varios candidatos empatados y la carpeta identifica a
    uno —y solo a uno— por título base, volumen o año. Si no, se devuelve None
    y el archivo sigue en `unsorted`.
    """
    if not carpeta:
        return None
    # El año entre paréntesis no forma parte del título base; el volumen sí
    # se puede usar como discriminador.
    sin_anio = _YEAR_IN_NAME.sub(" ", carpeta)
    base = _base_title(sin_anio)
    if not base:
        return None
    candidatos = [h for h in tied if _base_title(h.title) == base]
    if not candidatos:
        return None

    # Si la carpeta afirma un volumen/año, el candidato tiene que cuadrar con
    # esa afirmación. No se usa la base como permiso para ignorar una
    # contradicción explícita («Batman Vol 3/» con un único «Batman Vol 1»).
    volumen = _VOLUME_IN_NAME.search(carpeta)
    if volumen:
        por_volumen = [h for h in candidatos if _volume_matches(h, int(volumen.group(1)))]
        if len(por_volumen) == 1:
            return por_volumen[0]
        return None

    anio = re.search(r"\((19|20)(\d{2})\)", carpeta)
    if anio:
        year = int(anio.group(1) + anio.group(2))
        por_anio = [
            h for h in candidatos
            if h.start_year is not None and abs(h.start_year - year) <= 1
        ]
        if len(por_anio) == 1:
            return por_anio[0]
        return None

    return candidatos[0] if len(candidatos) == 1 else None


def normalize_title(title: str) -> str:
    """Normalización para matching: minúsculas, sin acentos, sin artículo
    inicial o pospuesto, sin puntuación.

    Decisiones documentadas:
    - Acentos eliminados (NFKD): los filenames de la escena son ASCII-seguros
      incluso para tebeos españoles ('Nausicaa' sin tilde por compatibilidad
      SMB). La DB puede tener tildes, pero la normalización las quita a ambos.
      **Precio aceptado a sabiendas:** plegar `ñ` a `n` une palabras distintas
      («año» y «ano», «caña» y «cana»). Para COMPARAR títulos compensa —un
      release sin tildes tiene que encontrar «Astérix» o «Doña Urraca»— y la
      colisión está acotada: el filtro sigue exigiendo el mismo número y, si hay
      alias, el mismo patrón.
    - Abreviaciones: "S.H.I.E.L.D." → "shield" (no "s h i e l d").
      El paso _ABBREV elimina puntos entre letras antes de la limpieza general.
    - 'The Sandman' y 'Sandman, The' colapsan al mismo valor: el artículo
      pospuesto tras coma se quita ANTES que el inicial, porque tras quitar
      la coma "Sandman The" ya no tiene el artículo al principio.
    """
    nfkd = unicodedata.normalize("NFKD", title)
    asciiish = "".join(c for c in nfkd if not unicodedata.combining(c))
    no_abbrev = _ABBREV.sub("", asciiish)           # S.H.I.E.L.D. → SHIELD
    no_trailing_article = _ARTICLE_TRAILING.sub("", no_abbrev.strip())
    no_article = _ARTICLE_LEADING.sub("", no_trailing_article.strip())
    no_punct = _PUNCT.sub(" ", no_article)
    return _WS.sub(" ", no_punct).strip().lower()


def es_articulo(palabra: str) -> bool:
    """¿Es uno de los artículos que `normalize_title` quita del principio o del final?"""
    return re.fullmatch(_ARTICLE_WORDS, palabra, re.IGNORECASE) is not None


class MatchStatus(StrEnum):
    DIRECT = "direct"
    FUZZY = "fuzzy"
    UNSORTED = "unsorted"


class AliasAmbiguoError(Exception):
    """El mismo patrón activo apunta a más de una serie: no se elige sola."""


@dataclass
class SeriesHit:
    series_id: UUID
    title: str
    start_year: int | None
    score: float         # 1.0 si exacto tras normalizar; similarity() si trgm
    #: Volumen/edición declarado en la serie, para desempatar por carpeta.
    volume: int | None = None


@dataclass(frozen=True)
class IssueConArchivos:
    """El Issue que corresponde a un número y los nombres de archivo que ya tiene."""
    issue_id: UUID
    format: str
    archivos: tuple[str, ...] = ()


@dataclass
class MatchResult:
    status: MatchStatus
    series_id: UUID | None = None
    issue_id: UUID | None = None
    score: float = 0.0
    candidates: list[SeriesHit] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    #: BL-MATCH1: por qué se frenó el enlace, en texto para «Por revisar».
    motivo_revision: str | None = None
    #: BL-MATCH3: se frenó porque la serie empezó después del año de la carpeta.
    anio_incompatible: bool = False
    #: BL-INT9 (R21): las series que empataban, si SOLO el número del archivo decidió entre ellas.
    empatadas_por_numero: tuple[SeriesHit, ...] = ()


@dataclass(frozen=True)
class _Declarado:
    """Lo que las guardas de volumen y de año necesitan saber del archivo."""

    ruta: Path
    volumen_del_nombre: int | None = None
    es_el_numero: bool = False
    anio_de_carpeta: int | None = None


def _guarda_de_volumen(
    hit: SeriesHit, declarado: _Declarado, candidates: list[SeriesHit],
) -> MatchResult | None:
    """BL-MATCH1 R3: si el archivo y la serie declaran volúmenes distintos, no se enlaza solo."""
    de_la_serie = volumen_explicito(hit.volume, hit.title)
    if de_la_serie is None:
        return None
    del_archivo = volumen_para_la_guarda(
        declarado.ruta, hit.title, declarado.volumen_del_nombre, declarado.es_el_numero)
    if del_archivo is None or del_archivo == de_la_serie:
        return None
    return MatchResult(
        MatchStatus.UNSORTED,
        candidates=candidates,
        notes=[f"volumen distinto: el archivo dice vol. {del_archivo} y «{hit.title}» es "
               f"vol. {de_la_serie}; no se enlaza"],
        motivo_revision=(f"El archivo dice vol. {del_archivo}; «{hit.title}» es "
                         f"vol. {de_la_serie}. Comprueba la serie antes de organizar."),
    )


def _guarda_de_anio(
    hit: SeriesHit, declarado: _Declarado, candidates: list[SeriesHit],
) -> MatchResult | None:
    """BL-MATCH3 R4: una serie que empezó después del año de la carpeta no se acepta.

    No busca otra edición: la elige una persona."""
    anio = declarado.anio_de_carpeta
    if not empieza_despues(hit.title, hit.start_year, anio):
        return None
    return MatchResult(
        MatchStatus.UNSORTED,
        candidates=candidates,
        notes=[f"año incompatible: la carpeta dice {anio} y «{hit.title}» empieza en "
               f"{hit.start_year}; no se enlaza"],
        motivo_revision=(f"La carpeta dice {anio} y «{hit.title}» empieza en {hit.start_year}. "
                         "Puede ser otra edición: comprueba la serie antes de organizar."),
        anio_incompatible=True,
    )


class SeriesMatcher:
    """Decisión de pertenencia. Stateless salvo la sesión; una instancia por
    ciclo de importación."""

    def __init__(self, session: AsyncSession) -> None:
        self.db = session

    # ── Capa 2: búsqueda en series ───────────────────────────────────────────

    async def find_series(
        self,
        raw_title: str,
        year: int | None = None,
        volume: int | None = None,
        volumen_ajeno: bool = False,
    ) -> list[SeriesHit]:
        """Exacto normalizado primero; trgm después.

        `volumen_ajeno` (BL-MATCH3 R14): el volumen sale de la carpeta de otra serie, así que no
        elige entre una coincidencia exacta y sus hermanas.

        Desambiguación por año (±1) y, si el empate persiste, por volumen.
        Orden de prioridad: exacto → por año → por volumen → fuzzy completo.
        """
        norm = normalize_title(raw_title)
        # Alias de catálogo: si el release usa una traducción/prefijo conocido,
        # se busca la serie canónica por su título exacto. No es fuzzy.
        if norm in CATALOG_ALIASES:
            norm = normalize_title(CATALOG_ALIASES[norm])

        # ── Exacto normalizado ───────────────────────────────────────────────
        # title_norm es una columna generada por Postgres (f_title_norm(title),
        # migración 0006) que espeja normalize_title(): antes se comparaba
        # contra lower(title) crudo y un título acentuado en la BD ("Nausicaä")
        # nunca hacía exact-match con un archivo sin tilde ("Nausicaa") — H1
        # del peer review v2.
        exact = await self.db.execute(sa.text("""
            SELECT id, title, start_year, volume, 1.0::float AS score
            FROM series
            WHERE title_norm = :norm
               OR f_title_norm(COALESCE(sort_title, '')) = :norm
        """), {"norm": norm})
        hits = [SeriesHit(UUID(str(r.id)), r.title, r.start_year, r.score, r.volume)
                for r in exact]

        # ── Fuzzy si no hay exacto ───────────────────────────────────────────
        exacto = bool(hits)

        if not hits:
            fuzzy = await self.db.execute(sa.text("""
                SELECT id, title, start_year, volume,
                       similarity(title_norm, :norm) AS score
                FROM series
                WHERE title_norm % :norm
                ORDER BY score DESC
                LIMIT 5
            """), {"norm": norm})
            hits = [
                SeriesHit(UUID(str(r.id)), r.title, r.start_year, r.score, r.volume)
                for r in fuzzy
                if r.score >= SIMILARITY_THRESHOLD
            ]

        # Un título con volumen en el catálogo («Batman Vol 1») es la misma
        # serie que el título limpio del archivo («Batman»). No se baja el
        # umbral fuzzy —eso cruzaría «Thor» con «Thorgal»—: se busca el sufijo
        # de edición y se promueve a coincidencia exacta.
        # BL-MATCH3 R13: también si hay una exacta («Batman» y «Batman Vol 2» son dos ediciones);
        # si no, dar de alta una se llevaría los archivos de la otra. Un título buscado que ya
        # dice su volumen no compite con las demás.
        base = _base_title(raw_title)
        if base and (not exacto or norm == base):
            por_id = {str(h.series_id): h for h in hits}
            base_rows = await self.db.execute(sa.text("""
                SELECT id, title, start_year, volume
                FROM series
                WHERE title_norm LIKE :prefijo
            """), {"prefijo": base + " %"})
            for r in base_rows:
                if _base_title(r.title) == base:
                    por_id[str(r.id)] = SeriesHit(
                        UUID(str(r.id)), r.title, r.start_year, 1.0, r.volume)
            hits = sorted(por_id.values(), key=lambda h: (-h.score, h.title))

        if len(hits) <= 1:
            return hits

        # ── Desambiguación por año (±1) ──────────────────────────────────────
        if year is not None:
            by_year = [
                h for h in hits
                if h.start_year is not None
                and abs(h.start_year - year) <= 1
            ]
            if by_year:
                hits = by_year
                if len(hits) == 1:
                    return hits

        # ── Desambiguación por volumen si el empate persiste ─────────────────
        # Útil cuando el ComicInfo trae <Volume>2</Volume>:
        # Batman (1940) Vol.1 vs Batman (2011) Vol.2 pueden tener años distintos,
        # pero si el año no resuelve (ej. reedición), el volumen puede hacerlo.
        if volume is not None and len(hits) > 1 and not (exacto and volumen_ajeno):
            # El volumen en series se infiere del start_year o del título.
            # Estrategia conservadora: no filtramos si no tenemos certeza.
            # Solo aplicamos si hay series con vol explícito en metadata JSONB.
            by_vol = [
                h for h in hits
                if _volume_matches(h, volume)
            ]
            if by_vol:
                return by_vol

        return hits

    async def find_alias(self, raw_title: str) -> SeriesHit | None:
        """B13/BL-ALIAS1: alias activo, aprendido o importado, antes del fuzzy.

        Si el mismo patrón activo apunta a dos series distintas, no se elige sola:
        levanta `AliasAmbiguoError`; `decide` lo convierte en revisión. Los alias
        importados se usan solo activos, vigentes y globales.
        """
        pattern = normalize_title(raw_title)
        if not pattern:
            return None
        filas = (await self.db.execute(sa.text("""
            SELECT s.id, s.title, s.start_year, s.volume
            FROM local_aliases la
            JOIN series s ON s.id = la.series_id
            WHERE la.pattern_norm = :pattern AND la.estado = 'activo'
            UNION ALL
            SELECT s.id, s.title, s.start_year, s.volume
            FROM alias_importado ai
            JOIN series s ON s.id = ai.series_id
            WHERE ai.patron_norm = :pattern AND ai.estado = 'activo'
              AND ai.vigente_hasta IS NULL AND ai.scope_path IS NULL
        """), {"pattern": pattern})).fetchall()
        series: dict[str, object] = {}
        for fila in filas:
            series.setdefault(str(fila.id), fila)
        if len(series) > 1:
            raise AliasAmbiguoError(pattern)
        if not series:
            return None
        row = next(iter(series.values()))
        return SeriesHit(UUID(str(row.id)), row.title, row.start_year, 1.0, row.volume)

    async def find_issue(self, series_id: UUID, number: str,
                          formato_esperado: str | None = None) -> tuple[UUID | None, bool]:
        """Issue de esa serie con ese número, y si hubo conflicto de ediciones.

        issue_number es VARCHAR por los '1.5' y 'Annual 3': match textual
        exacto tras recortar ceros a la izquierda ('007' ~ '7').

        B15: un mismo número puede estar ocupado por ediciones distintas (la
        grapa #12 y el Omnigold 12). Antes se cogía la primera fila a ciegas
        (LIMIT 1); ahora se exige que el format COINCIDA con el esperado. Si
        hay varias candidatas, o ninguna coincide con el formato esperado, se
        devuelve (None, True) y el archivo va a revisión: es preferible
        preguntar a enlazarlo a la edición equivocada.

        Devuelve (issue_id, conflicto):
          (id, False)   — exactamente una candidata con el formato esperado.
          (None, False) — no hay ningún issue registrado para ese número.
          (None, True)  — hay issues pero el formato no permite decidir.
        """
        # `issue_number <> ''` cierra el caso degenerado de una fila sin número.
        res = await self.db.execute(sa.text("""
            SELECT id, format FROM issues
            WHERE series_id = :sid
              AND issue_number <> ''
              AND ltrim(issue_number, '0') = ltrim(:num, '0')
        """), {"sid": str(series_id), "num": number})
        return _seleccionar_issue(res.fetchall(), formato_esperado)

    async def find_issue_con_archivos(
        self, series_id: UUID, number: str, formato_esperado: str | None = None,
    ) -> tuple[IssueConArchivos | None, bool]:
        """Como `find_issue`, pero con los nombres de archivo que ya cuelgan del número.

        Una sola consulta (LEFT JOIN + array_agg): la usa `_resolve` para no reutilizar un
        número con archivos de otra colección. Misma semántica de selección que `find_issue`."""
        res = await self.db.execute(sa.text("""
            SELECT i.id, i.format,
                   array_agg(f.file_name) FILTER (WHERE f.file_name IS NOT NULL) AS archivos
            FROM issues i
            LEFT JOIN files f ON f.issue_id = i.id
            WHERE i.series_id = :sid
              AND i.issue_number <> ''
              AND ltrim(i.issue_number, '0') = ltrim(:num, '0')
            GROUP BY i.id, i.format
        """), {"sid": str(series_id), "num": number})
        filas = res.fetchall()
        issue_id, conflicto = _seleccionar_issue(filas, formato_esperado)
        if issue_id is None:
            return None, conflicto
        fila = next(f for f in filas if UUID(str(f.id)) == issue_id)
        return IssueConArchivos(issue_id, fila.format, tuple(fila.archivos or ())), False

    # ── Decisión ─────────────────────────────────────────────────────────────

    async def decide(self, triage, extractor=None,
                     formato_esperado: str | None = None,
                     annual: bool = False,
                     series_alternativa: str | None = None,
                     especial: bool = False,
                     volumen_del_nombre: int | None = None,
                     volumen_es_el_numero: bool = False,
                     anio_de_carpeta: int | None = None) -> MatchResult:
        """Punto de entrada.

        `extractor` es la inyección de naming.py:
        callable(filename) -> tuple[title, number, year] | None.
        Es un parámetro para que los tests lo sustituyan por fixtures.

        `annual=True` significa que el nombre identifica un anual. En ese
        caso solo se aceptan series de título anual («Batman Annual»,
        «Titans 2025 Annual»): la serie madre no es candidata y, si no hay
        serie anual en el catálogo, el archivo va a Pendientes. Nunca se
        busca el nº N de la madre a partir de un anual.

        `especial=True` (BL-PARSE1 R4, D1): el nombre es un «Especial N». Se busca el
        número «E{N}» de la serie; si no existe, el archivo va a revisión. Nunca se enlaza
        con la grapa #N.

        `anio_de_carpeta` (BL-MATCH3): el año de una carpeta que es solo un año, si vale como
        evidencia de este archivo (`core/anio_de_carpeta.py::anio_del_archivo`).
        """
        title = number = year = None
        volume = None
        # BL-MATCH1: la guarda usa el volumen del nombre y la carpeta, no el de ComicInfo.
        declarado = _Declarado(
            triage.path, volumen_del_nombre, volumen_es_el_numero, anio_de_carpeta)

        if triage.strong_candidate:     # Capa 0: validar, no adivinar
            ci = triage.comic_info
            title, number = ci.series, ci.number
            year = ci.year
            volume = ci.volume          # Segundo discriminador si hay empate
        elif extractor is not None:     # Capa 1: regex del filename
            extracted = extractor(triage.path.name)
            if extracted:
                title, number, year = extracted

        volumen_carpeta = _volumen_en_carpeta(triage.path) if volume is None else None
        if volume is None:
            volume = volumen_carpeta
        ajeno = volumen_carpeta is not None and _es_de_otra_serie(triage.path, title or "")

        if not title:
            return MatchResult(
                MatchStatus.UNSORTED,
                notes=["sin título/número tras capas 0-1"],
            )
        if not number:
            # Hay título pero no número (tomos, especiales, aniversarios): no se
            # adivina el número, pero SÍ se guarda la serie reconocida para que
            # «Por revisar» la ofrezca y el coleccionista solo tenga que poner el
            # número (UX 2026-11-16: Sector Lejano sin sugerencia).
            try:
                alias_hit = await self.find_alias(title)
                conflicto_alias = False
            except AliasAmbiguoError:
                alias_hit, conflicto_alias = None, True
            hits = await self.find_series(title, year, volume, ajeno)
            candidatos: list[SeriesHit] = []
            vistos: set[UUID] = set()
            for hit in ([alias_hit] if alias_hit else []) + list(hits):
                if hit.series_id not in vistos:
                    vistos.add(hit.series_id)
                    candidatos.append(hit)
            notas_sin_numero = ["sin número en el nombre: la serie se reconoce, elige el número"]
            if conflicto_alias:
                notas_sin_numero.append("el patrón activo apunta a más de una serie")
            return MatchResult(
                MatchStatus.UNSORTED,
                candidates=candidatos,
                notes=notas_sin_numero,
            )

        if especial:
            number = "E" + (number.lstrip("0") or "0")

        # B13: alias local (corrección manual previa en Pendientes) manda
        # sobre el fuzzy — se salta capa 2 por completo si hay uno.
        try:
            alias_hit = await self.find_alias(title)
        except AliasAmbiguoError:
            return MatchResult(
                MatchStatus.UNSORTED,
                notes=["el patrón activo de un alias apunta a más de una serie: no se enlaza solo"],
                motivo_revision="Un alias activo apunta a dos series distintas. "
                                "Desactiva el que no quieras en «Decisiones reutilizables».",
            )
        if alias_hit and annual and not es_titulo_de_anual(alias_hit.title):
            # Un alias aprendido antes de esta regla pudo apuntar a la serie
            # madre. Para un anual no vale: se ignora y se sigue por la vía
            # normal, donde la madre tampoco será candidata.
            alias_hit = None
        if alias_hit:
            return await self._resolve(alias_hit, number, [alias_hit],
                                        MatchStatus.DIRECT, ["alias local aprendido"],
                                        formato_esperado, nombre=triage.path.name,
                                        especial=especial, declarado=declarado)

        hits = await self.find_series(title, year, volume, ajeno)
        if annual:
            hits = [h for h in hits if es_titulo_de_anual(h.title)]
            if not hits:
                return MatchResult(
                    MatchStatus.UNSORTED,
                    notes=["parece un anual y no hay una serie anual que coincida: "
                           "no se enlaza a la serie madre"],
                )

        # La serie completa («Green Lantern - Origenes Secretos») es más
        # específica que la corta («Green Lantern»). Si hay una única
        # coincidencia EXACTA con la completa, manda: si no, se sigue con la
        # corta y su umbral normal. Nunca se usa la alternativa fuzzy.
        if series_alternativa:
            alt_hits = await self.find_series(series_alternativa, year, volume, ajeno)
            if annual:
                alt_hits = [h for h in alt_hits if es_titulo_de_anual(h.title)]
            exactos = [h for h in alt_hits if h.score == 1.0]
            if len(exactos) == 1:
                return await self._resolve(
                    exactos[0], number, alt_hits, MatchStatus.DIRECT,
                    [f"serie alternativa exacta: {exactos[0].title}"],
                    formato_esperado, nombre=triage.path.name, especial=especial,
                    declarado=declarado)

        good = [h for h in hits if h.score >= FUZZY_THRESHOLD]

        if not good:
            return MatchResult(
                MatchStatus.UNSORTED,
                candidates=hits,
                notes=["ningún candidato supera umbral"],
            )

        top = good[0].score
        tied = [h for h in good if abs(h.score - top) < 0.05]
        notas: list[str] = []
        empatadas: tuple[SeriesHit, ...] = ()
        if len(tied) > 1:
            # La carpeta solo desempata entre candidatos que ya han pasado el
            # umbral. Nunca convierte un desconocido en candidato.
            hit = _desempatar_por_carpeta(tied, triage.path.parent.name)
            if hit is not None:
                notas.append(f"desempatado por la carpeta: {hit.title}")
            else:
                hit, nota = await self._desempatar_por_numero(
                    tied, number, triage.path.parent.name)
                if hit is None:
                    return MatchResult(
                        MatchStatus.UNSORTED,
                        candidates=tied,
                        notes=[f"empate ambiguo: {[h.title for h in tied]}{nota}"],
                    )
                notas.append(nota)
                empatadas = tuple(tied)
        else:
            hit = good[0]

        status = MatchStatus.DIRECT if hit.score == 1.0 else MatchStatus.FUZZY
        if volumen_carpeta is not None and volumen_carpeta == volume:
            notas.append(f"desempatado por la carpeta: {hit.title}")
        resultado = await self._resolve(hit, number, good, status, notas, formato_esperado,
                                        nombre=triage.path.name, especial=especial,
                                        declarado=declarado)
        if resultado.series_id is not None:
            resultado.empatadas_por_numero = empatadas
        return resultado

    async def series_con_numero(self, series_ids: list[UUID], number: str) -> set[UUID]:
        """De esas series, las que tienen ese número (BL-PARSE2 R1).

        Una sola consulta para todas; misma semántica que `find_issue`: ceros a la izquierda
        recortados y sin filas de número vacío (una novela gráfica sin número no es el «0»)."""
        res = await self.db.execute(sa.text("""
            SELECT DISTINCT series_id FROM issues
            WHERE series_id = ANY(CAST(:sids AS uuid[]))
              AND issue_number <> ''
              AND ltrim(issue_number, '0') = ltrim(:num, '0')
        """), {"sids": [str(s) for s in series_ids], "num": number})
        return {UUID(str(r.series_id)) for r in res.fetchall()}

    async def _desempatar_por_numero(
        self, tied: list[SeriesHit], number: str, carpeta: str,
    ) -> tuple[SeriesHit | None, str]:
        """BL-PARSE2: entre ediciones empatadas, la única que tiene el número del archivo.

        Devuelve la serie y la nota para el informe, o `(None, sufijo)` si no decide; el
        sufijo explica la guarda de año (R2) y va detrás de «empate ambiguo: [...]». Un año
        desconocido, en la carpeta o en la serie, no es una contradicción."""
        con_numero = await self.series_con_numero([h.series_id for h in tied], number)
        unicas = [h for h in tied if h.series_id in con_numero]
        if len(unicas) != 1:
            return None, ""
        hit = unicas[0]
        anio = _anio_de_carpeta(carpeta)
        if anio is not None and hit.start_year is not None and abs(hit.start_year - anio) > 1:
            return None, (f"; solo «{hit.title}» tiene el número «{number}», pero la carpeta "
                          f"dice {anio} y la serie empieza en {hit.start_year}")
        return hit, (f"desempatado por el número: «{hit.title}» es la única con el número "
                     f"«{number}»")

    async def _resolve(self, hit: SeriesHit, number: str, candidates: list[SeriesHit],
                        status: MatchStatus, extra_notes: list[str],
                        formato_esperado: str | None = None, *,
                        nombre: str | None = None,
                        especial: bool = False,
                        declarado: _Declarado | None = None) -> MatchResult:
        """Cola común de decide(): buscar el issue exacto y componer el MatchResult.

        B15: si el número está compartido entre ediciones y el formato no permite
        decidir, NO se enlaza: el archivo va a Pendientes.

        BL-INF11: si el número ya tiene archivos de OTRA colección (p. ej. «Superman -
        Godfall #01» y «Superman #01»), tampoco se enlaza: un número con varios archivos
        vale para la misma grapa en varios formatos/copias, no para tebeos distintos.
        """
        if declarado is not None:
            frenada = (_guarda_de_volumen(hit, declarado, candidates)
                       or _guarda_de_anio(hit, declarado, candidates))
            if frenada is not None:
                return frenada
        candidata, conflicto = await self.find_issue_con_archivos(
            hit.series_id, number, formato_esperado)
        if conflicto:
            return MatchResult(
                MatchStatus.UNSORTED,
                candidates=candidates,
                notes=[f"número '{number}' compartido entre ediciones en "
                       f"'{hit.title}': no se enlaza sin poder verificar el formato"],
            )
        if candidata is not None and nombre and candidata.archivos:
            clave = clave_de_coleccion(nombre)
            otras = {clave_de_coleccion(f) for f in candidata.archivos}
            otras.discard("")
            # Un Issue con archivos de varias colecciones ya está contaminado
            # (caso real: «Flashpoint #2» con diez tie-ins distintos). Aunque
            # el archivo nuevo sea una copia de una de esas colecciones, no se
            # añade: primero hay que separar el Issue. Si no, la contaminación
            # se propaga y cada copia la hace más difícil de deshacer.
            if len(otras) > 1:
                return MatchResult(
                    MatchStatus.UNSORTED,
                    candidates=candidates,
                    notes=[f"el número '{number}' de '{hit.title}' mezcla varias "
                           "colecciones; no se añade nada hasta revisarlo"],
                )
            if clave and otras and clave not in otras:
                return MatchResult(
                    MatchStatus.UNSORTED,
                    candidates=candidates,
                    notes=[f"el número '{number}' de '{hit.title}' ya tiene archivos con "
                           "otro título: no se enlaza sin revisarlo (¿otra colección?)"],
                )
        issue_id = candidata.issue_id if candidata is not None else None
        if especial and issue_id is None:
            # BL-PARSE1 R4: un especial sin su número «E{N}» va a revisión; ni se enlaza ni
            # deja un hueco que rellenar con la grapa #N.
            return MatchResult(
                MatchStatus.UNSORTED,
                candidates=candidates,
                notes=[f"parece un especial y la serie «{hit.title}» no tiene el número "
                       f"«{number}»: no se enlaza a la grapa {number[1:]}"],
            )
        notes = list(extra_notes)
        if not issue_id:
            notes.append(
                f"issue '{number}' no registrado en serie '{hit.title}': "
                "posible hueco del enricher, encolar consulta a metadata.py"
            )
        return MatchResult(status, hit.series_id, issue_id, hit.score, candidates, notes)

#: Año de la carpeta, suelto «(1987)» o como rango «(1987-96)», «(1986-1996)»: vale el primero.
_ANIO_DE_CARPETA = re.compile(r"\((19|20)(\d{2})(?:\s*-\s*\d{2,4})?\)")


def _anio_de_carpeta(carpeta: str) -> int | None:
    """El año que afirma la carpeta (BL-PARSE2 R2), o None si no dice ninguno."""
    m = _ANIO_DE_CARPETA.search(carpeta or "")
    return int(m.group(1) + m.group(2)) if m else None


_VOLUMEN_EN_CARPETA = re.compile(
    r"\b(?:vol(?:umen)?|v|tomo)\.?\s*(\d+)\b", re.IGNORECASE)


def _carpeta_con_volumen(path: Path) -> re.Match[str] | None:
    """La carpeta más cercana con un volumen explícito («Vol. 4», «Tomo 2»)."""
    return next((m for parte in reversed(path.parts[:-1])
                 if (m := _VOLUMEN_EN_CARPETA.search(parte))), None)


def _volumen_en_carpeta(path: Path) -> int | None:
    """El volumen declarado por la carpeta, si lo hay («Vol. 4», «Tomo 2»).

    Se miran los ancestros de más cercano a más lejano; la primera carpeta
    con un volumen explícito manda. No inventa: sin carpeta o sin marcador,
    devuelve None.
    """
    m = _carpeta_con_volumen(path)
    return int(m.group(1)) if m else None


def _es_de_otra_serie(path: Path, titulo: str) -> bool:
    """BL-MATCH3 R14: la carpeta que da el volumen lleva un título, y no es el de esta serie."""
    m = _carpeta_con_volumen(path)
    de_carpeta = base_titulo(m.string) if m else ""
    buscado = base_titulo(titulo)
    if not de_carpeta or not buscado:
        return False
    return f" {buscado} " not in f" {de_carpeta} " and f" {de_carpeta} " not in f" {buscado} "


def _volume_matches(hit: SeriesHit, volume: int) -> bool:
    """El volumen de la serie coincide con el volumen de la carpeta.

    Primero usa `Series.volume` (dato persistido); si no está, cae al título
    («Batman Vol. 2»). Es solo un desempate entre candidatos ya encontrados.
    """
    if hit.volume is not None:
        return hit.volume == volume
    title_lower = hit.title.lower()
    vol_patterns = [
        rf"\bvol\.?\s*{volume}\b",
        rf"\bvolume\s+{volume}\b",
        rf"\btomo\s+{volume}\b",
    ]
    return any(re.search(p, title_lower) for p in vol_patterns)
