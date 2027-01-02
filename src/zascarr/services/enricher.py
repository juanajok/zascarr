# ruff: noqa: E501
"""
Enricher — completa metadatos de series e issues consultando fuentes externas.

Fuentes activas: Comic Vine (grapa americana/British), AniList (manga/
manhwa/manhua), Tebeosfera (tebeo/franco_belgian — grapa/álbum en
español, confirmado con búsquedas reales, no solo supuesto) y, desde la
Fase 2 del estudio de fuentes externas, DC Database y Marvel Database
(wikis de Fandom, API de MediaWiki en /api.php). GCD queda fuera a
propósito: no tiene API pública ni una referencia de scraping ya
identificada. El enum MetadataSource ya la contempla para cuando exista
un cliente propio.

Enrutado por Series.tradition: para american/british hay una CADENA de
respaldo (Comic Vine → DC Database → Marvel Database): se usa la primera
fuente que reconozca el título con coincidencia exacta, y solo si ninguna
lo hace la serie queda como «intentada y sin match» (caché negativa H2).
El resto de tradiciones sigue con una sola fuente. En todos los casos el
emparejamiento es conservador: título normalizado exacto (+ año ±1), nunca
adivinar el primer resultado de una búsqueda.

Fandom aporta además, para las series que identifica: números (issue:
fecha, sinopsis, créditos) desde la plantilla `Comic Template`, y arcos
(`StoryArcs` de la plantilla de volumen de DC) con sus números en orden de
lectura, que se guardan en `story_arcs`/`story_arc_issues.reading_order`.

AniList y Tebeosfera enriquecen SOLO a nivel de serie (título, sinopsis,
portada, nº de números/capítulos): ninguna de las dos tiene aquí un
concepto de "issue" equivalente al de Comic Vine — así que
Issue.metadata_source nunca se pone a 'anilist' ni 'tebeosfera' en esta
versión; _enrich_issues_batch sigue siendo solo Comic Vine.

Reglas de convivencia con datos ya existentes (peer review, fix C3):
  - NUNCA se toca una fila con metadata_source == 'manual': es corrección
    humana y el enricher no pisa criterio humano.
  - NUNCA se sobrescribe un campo ya relleno; solo se completan huecos
    (None / cadena vacía). Si comicinfo_xml ya puso una sinopsis, se respeta.
  - Solo se marca metadata_source con la fuente que aportó el dato (no se
    reetiqueta lo que ya vino de comicinfo_xml).
  - NUNCA se empareja por título una serie que ya tiene una identidad externa
    elegida (comic_vine_id, anilist_id, tebeosfera_slug o gcd_id): la igualdad de
    título no prueba que sea la misma edición. Asociarle otra fuente es una
    acción explícita y confirmada, que no existe todavía.

AC-22 (#565, decisión PO de 2026-11-11 pese a D-7): los clientes piden los
campos que su API documenta en la MISMA petición: AniList solo `genres` en su
GraphQL (sus personajes no se usan) y Comic Vine
`character_credits`/`story_arc_credits` en la búsqueda de número (Comic Vine
**no** expone `genres` en volumen/issue: no se pide). El enricher rellena
`Series.genres` e `Issue.characters` solo si están vacíos y no bloqueados; no
sustituye datos existentes ni toca `metadata_source` de filas manuales. Tebeosfera
no declara género y no se inventa; GCD no tiene cliente aquí. Los
`story_arc_credits` se piden y se documentan, pero NO se persisten: `StoryArc`
no tiene una relación inequívoca serie↔arco en el modelo actual y AC-22 no pide
crear una relación nueva.

AC-23 (#697, D-2 ratificada el 2026-11-13): AniList pide además
`tags { name rank }` en la MISMA petición y el enricher los aplica a
`series_tags` en el espacio `etiqueta`, con `source='anilist'` y `weight=rank`
real (0–100). Las etiquetas manuales en español se conservan y una fila
`oculta` no resucita; no se traducen ni se crean alias (ETQ5). El backfill
reutiliza la caché negativa H2 y el espaciado de AniList, sin toggles nuevos
ni migración.
"""
from __future__ import annotations

from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import httpx
import structlog
from sqlalchemy import String, case, cast, exists, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.core.matcher import normalize_title
from zascarr.models import (
    Character,
    ComicTradition,
    Creator,
    CreatorRole,
    Genre,
    Issue,
    IssueCreator,
    MetadataSource,
    Series,
    SeriesKind,
    StoryArc,
    StoryArcIssue,
    Tag,
    issue_characters,
    series_genres,
    series_tags,
)
from zascarr.services.alias_comic_vine import importar_propuestas
from zascarr.services.anilist import AniListClient, AniListTag
from zascarr.services.comic_vine import ComicVineClient, CVCredit
from zascarr.services.etiquetas import NAMESPACE, EtiquetaInvalida, validar_nombre
from zascarr.services.fandom import (
    FandomArc,
    FandomClient,
    FandomMaxLagError,
    referencia_de_issue,
    titulo_base,
)
from zascarr.services.tebeosfera import TebeosferaClient
from zascarr.services.uniones import elegido_de
from zascarr.utils.cortesia import CortesiaEnEspera, FuenteApagada
from zascarr.utils.peticiones import CuerpoDemasiadoGrande, ErrorDePeticion
from zascarr.utils.texto_html import sinopsis_de_fuente, texto_de_wiki, texto_plano

logger = structlog.get_logger()

# Roles de Comic Vine que sabemos mapear a CreatorRole. El resto de roles en
# texto libre que devuelve la API ("plotter", "cover" ambiguo, etc.) se
# ignoran en vez de adivinar un enum incorrecto.
_CV_ROLE_MAP: dict[str, CreatorRole] = {
    "writer": CreatorRole.WRITER,
    "penciler": CreatorRole.PENCILER,
    "penciller": CreatorRole.PENCILER,
    "inker": CreatorRole.INKER,
    "colorist": CreatorRole.COLORIST,
    "letterer": CreatorRole.LETTERER,
    "cover": CreatorRole.COVER_ARTIST,
    "editor": CreatorRole.EDITOR,
    "translator": CreatorRole.TRANSLATOR,
}

# Tradiciones que cubre cada fuente. El resto (fumetti...) se deja sin
# tocar: ver docstring del módulo.
_ANILIST_TRADITIONS = {ComicTradition.MANGA, ComicTradition.MANHWA, ComicTradition.MANHUA}
_TEBEOSFERA_TRADITIONS = {ComicTradition.TEBEO, ComicTradition.FRANCO_BELGIAN}
_COMIC_VINE_TRADITIONS = {ComicTradition.AMERICAN, ComicTradition.BRITISH}

# Desambiguación por año como en matcher.py: ±1 absorbe discrepancias de
# "año de la serie" vs "año del primer número" entre fuentes.
_YEAR_TOLERANCE = 1


def _paginas_de_volumen(candidatos: list[str], titulo_norm: str) -> list[str]:
    """Páginas que son volúmenes («X Vol N») cuyo título base coincide, sin repetir.

    La búsqueda de MediaWiki ordena por relevancia: con «Batman» a secas delante salen fichas
    de personaje («Bruce Wayne (Earth-One)») y números («Batman Vol 1 1»), no el volumen. Un
    volumen se reconoce porque su título base pierde el sufijo «Vol N»; el resto se descarta.
    """
    paginas: list[str] = []
    for page in candidatos:
        base = titulo_base(page)
        if base == page:          # sin «Vol N» final: personaje, número, recopilatorio…
            continue
        if normalize_title(base) != titulo_norm:
            continue
        if page not in paginas:
            paginas.append(page)
    return paginas


def _fecha_iso(texto: str | None) -> date | None:
    """Fecha ISO `YYYY-MM-DD` de Comic Vine, o None si falta o no es válida."""
    if not texto:
        return None
    try:
        return date.fromisoformat(texto)
    except ValueError:
        return None

# H2 (peer review v2): antes, una serie/issue sin match entraba en el batch
# en CADA ciclo para siempre, quemando rate limit de APIs externas en
# búsquedas condenadas. enrichment_attempted_at marca "lo intentamos" (con o
# sin match) y esto es cuánto se espera antes de reintentar — no en el
# siguiente ciclo (cada pocos minutos), sino a plazo largo: una fuente puede
# indexar una serie recién publicada con retraso.
ENRICHMENT_RETRY_AFTER = timedelta(days=30)


def _nombres_de_detalle(valores: object) -> list[str]:
    """Nombres de `character_credits`/`story_arc_credits` de la respuesta de CV."""
    salida: list[str] = []
    for item in valores or []:
        if not isinstance(item, dict):
            continue
        nombre = str(item.get("name") or "").strip()
        if nombre:
            salida.append(nombre)
    return salida


def _nombres_limpios(valores: list[str], *, maximo: int) -> list[str]:
    """Nombres no vacíos, recortados al tope y sin duplicados por caja."""
    salida: list[str] = []
    vistos: set[str] = set()
    for valor in valores:
        nombre = str(valor or "").strip()
        if not nombre:
            continue
        nombre = nombre[:maximo]
        clave = nombre.casefold()
        if clave in vistos:
            continue
        vistos.add(clave)
        salida.append(nombre)
    return salida


async def _tags_por_norm(db: AsyncSession, normalizados: tuple[str, ...]) -> dict[str, Tag]:
    """Tags existentes del espacio `etiqueta` por `name_norm`."""
    if not normalizados:
        return {}
    filas = await db.execute(
        select(Tag).where(Tag.namespace == NAMESPACE, Tag.name_norm.in_(normalizados))
    )
    return {tag.name_norm: tag for tag in filas.scalars().all()}


def _condiciones_pendientes(ahora: datetime | None = None) -> list:
    """Condiciones SQL compartidas con la ficha: identidad, fuente y reintento.

    Es la parte común a todas las fuentes de `_enrich_series_batch`. La ficha
    añade en Python la tradición y la disponibilidad de Comic Vine.
    """
    momento = ahora or datetime.now(UTC)
    return [
        Series.comic_vine_id.is_(None),
        Series.anilist_id.is_(None),
        Series.tebeosfera_slug.is_(None),
        Series.gcd_id.is_(None),
        Series.metron_id.is_(None),
        Series.open_library_id.is_(None),
        Series.fandom_dc_slug.is_(None),
        Series.fandom_marvel_slug.is_(None),
        Series.metadata_source.is_distinct_from(MetadataSource.MANUAL.value),
        or_(Series.enrichment_attempted_at.is_(None),
            Series.enrichment_attempted_at < momento - ENRICHMENT_RETRY_AFTER),
    ]


def puede_enlazarse_con_comic_vine(
    series: Series, comic_vine_activo: bool, comic_vine_clave: str | None = None,
    *, ahora: datetime | None = None,
) -> bool:
    """¿Puede el enriquecedor enlazar esta serie con Comic Vine?

    Misma condición que `_condiciones_pendientes` + tradición CV + fuente activa
    y clave utilizable. `comic_vine_clave=None` conserva el contrato histórico de
    las llamadas que no disponen de la configuración; la ficha pasa la clave real.
    """
    if comic_vine_clave is not None and not str(comic_vine_clave).strip():
        return False
    momento = ahora or datetime.now(UTC)
    intento = getattr(series, "enrichment_attempted_at", None)
    return bool(
        comic_vine_activo
        and getattr(series, "comic_vine_id", None) is None
        and getattr(series, "anilist_id", None) is None
        and getattr(series, "tebeosfera_slug", None) is None
        and getattr(series, "gcd_id", None) is None
        and getattr(series, "metron_id", None) is None
        and getattr(series, "open_library_id", None) is None
        and getattr(series, "fandom_dc_slug", None) is None
        and getattr(series, "fandom_marvel_slug", None) is None
        and getattr(series, "metadata_source", None) != MetadataSource.MANUAL.value
        and getattr(series, "tradition", None) in _COMIC_VINE_TRADITIONS
        and (intento is None or intento < momento - ENRICHMENT_RETRY_AFTER)
    )


@dataclass
class EnrichmentReport:
    series_enriched: list[str] = field(default_factory=list)
    series_no_match: list[str] = field(default_factory=list)
    issues_enriched: list[str] = field(default_factory=list)
    issues_no_match: list[str] = field(default_factory=list)
    #: SCR7: series a las que el relleno por id añadió algún campo (en memoria, sin modelo).
    series_rellenadas: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def total_enriched(self) -> int:
        return len(self.series_enriched) + len(self.issues_enriched)


@dataclass
class SeriesMatch:
    """Resultado de match a nivel de serie, normalizado entre fuentes.

    source_id es int para Comic Vine/AniList pero str para Tebeosfera
    (slug de texto, no ID numérico) — de ahí el tipo unión.
    """
    source_id: int | str
    description: str | None = None
    cover_url: str | None = None
    count_of_issues: int | None = None
    #: Géneros declarados por la fuente en la MISMA búsqueda (vacío si no los declara).
    genres: list[str] = field(default_factory=list)
    #: ETQ4: tags de tema con su relevancia real (AniList); vacío en las demás fuentes.
    tags: list[AniListTag] = field(default_factory=list)
    #: Fase 2: años que la fuente declara para la serie (hoy solo Fandom los aporta).
    start_year: int | None = None
    end_year: int | None = None


def _huella_de_fuentes(fuentes: str) -> str:
    """Firma estable de las fuentes de relleno disponibles (m-2 de SecOps)."""
    return fuentes


def _sin_huecos_cubribles_vigente(serie, ahora, fuentes: str) -> bool:
    """¿La serie está marcada como sin huecos cubribles **para las fuentes actuales**?

    La marca guarda la huella de las fuentes disponibles: si después se enciende una fuente
    (o se añade el token de Metron), la marca deja de valer y la serie se reevalúa (m-2).
    """
    from datetime import timedelta

    entrada = ((getattr(serie, "metadata_", None) or {}).get("relleno") or {}).get(
        "_sin_huecos_cubribles")
    if isinstance(entrada, dict):
        fecha_texto = entrada.get("fecha")
        huella = entrada.get("fuentes")
    elif isinstance(entrada, str):        # formato anterior sin huella: se reevalúa una vez
        return False
    else:
        return False
    if huella != fuentes or not isinstance(fecha_texto, str) or not fecha_texto:
        return False
    try:
        fecha = datetime.fromisoformat(fecha_texto)
    except ValueError:
        return False
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=UTC)
    return ahora - fecha < timedelta(days=30)


def _marcar_sin_huecos_cubribles(serie, ahora, fuentes: str) -> None:
    """Marca en el JSONB (dict nuevo) que no hay huecos que las fuentes actuales cubran."""
    metadata = dict(getattr(serie, "metadata_", None) or {})
    relleno = dict(metadata.get("relleno") or {})
    relleno["_sin_huecos_cubribles"] = {"fecha": ahora.isoformat(), "fuentes": fuentes}
    metadata["relleno"] = relleno
    serie.metadata_ = metadata


def _fuente_cubrible(serie, fuente, clientes, tradicion, ahora, *, ttl_vigente,
                     campos_faltantes) -> bool:
    from zascarr.services.relleno_huecos import TRADICIONES_DE_FUENTE

    cliente = clientes.get(fuente)
    if cliente is None:
        return False
    ident = (serie.gcd_id if fuente == "gcd"
             else serie.metron_id if fuente == "metron"
             else serie.open_library_id)
    if ident is None:
        return False
    permitidas = TRADICIONES_DE_FUENTE.get(fuente) or frozenset()
    if permitidas and tradicion not in permitidas:
        return False
    if ttl_vigente(serie, fuente, ahora):
        return False
    return bool(campos_faltantes(serie, fuente))


class EnrichmentService:
    """Enriquecimiento incremental: cada llamada procesa un lote pequeño.

    Pensado para correr como job periódico (ver main.py), no como proceso
    batch de una sola vez: las APIs externas limitan a ~1 req/s y una
    biblioteca de miles de series tardaría horas en una sola pasada.
    Procesar en lotes pequeños y frecuentes converge igual sin bloquear
    nada más.
    """

    def __init__(self, db: AsyncSession, cv_client: ComicVineClient | None = None,
                 anilist_client: AniListClient | None = None,
                 tebeosfera_client: TebeosferaClient | None = None,
                 fandom_dc_client: FandomClient | None = None,
                 fandom_marvel_client: FandomClient | None = None,
                 gcd_client=None, metron_client=None, open_library_client=None):
        self.db = db
        self._injected_cv = cv_client                      # para tests
        self._injected_anilist = anilist_client            # para tests
        self._injected_tebeosfera = tebeosfera_client      # para tests
        self._injected_fandom_dc = fandom_dc_client        # para tests
        self._injected_fandom_marvel = fandom_marvel_client  # para tests
        self._injected_gcd = gcd_client                    # para tests (SCR7)
        self._injected_metron = metron_client
        self._injected_open_library = open_library_client

    async def enrich_pending(self, limit: int = 20) -> EnrichmentReport:
        report = EnrichmentReport()
        settings = get_settings()
        async with AsyncExitStack() as stack:
            cv_client = self._injected_cv if settings.comicvine_enabled else None
            if cv_client is None and settings.comicvine_enabled:
                cv_client = await stack.enter_async_context(ComicVineClient())
            anilist_client = self._injected_anilist if settings.anilist_enabled else None
            if anilist_client is None and settings.anilist_enabled:
                anilist_client = await stack.enter_async_context(AniListClient())
            tebeosfera_client = self._injected_tebeosfera if settings.tebeosfera_enabled else None
            if tebeosfera_client is None and settings.tebeosfera_enabled:
                tebeosfera_client = await stack.enter_async_context(TebeosferaClient())
            # getattr con default: los Settings reales siempre tienen el campo (config.py),
            # pero los dobles de prueba de otros módulos no lo declaran.
            dc_activa = bool(getattr(settings, "fandom_dc_enabled", False))
            marvel_activa = bool(getattr(settings, "fandom_marvel_enabled", False))
            # SCR1: los clientes REALES de Fandom comparten una caché HTTP condicional en
            # Postgres (sesión corta propia por operación). Si el test inyectó el cliente, no
            # se construye; los dobles no declaran `fandom_*_enabled` ⇒ ninguna prueba existente
            # llega aquí. Imports locales para no cargar la caché si Fandom está apagada.
            necesita_cache = ((dc_activa and self._injected_fandom_dc is None)
                              or (marvel_activa and self._injected_fandom_marvel is None))
            cache_http = None
            if necesita_cache:
                from zascarr.database import async_session_factory
                from zascarr.utils.cache_http import CacheHttp

                cache_http = CacheHttp(async_session_factory)
            fandom_dc_client = self._injected_fandom_dc if dc_activa else None
            if fandom_dc_client is None and dc_activa:
                fandom_dc_client = await stack.enter_async_context(
                    FandomClient("dc.fandom.com", cache=cache_http))
            fandom_marvel_client = (
                self._injected_fandom_marvel if marvel_activa else None)
            if fandom_marvel_client is None and marvel_activa:
                fandom_marvel_client = await stack.enter_async_context(
                    FandomClient("marvel.fandom.com", cache=cache_http))
            await self._enrich_series_batch(
                cv_client, anilist_client, tebeosfera_client, limit, report,
                fandom_dc_client=fandom_dc_client, fandom_marvel_client=fandom_marvel_client,
            )
            gcd_client = await self._cliente_gcd(stack, settings)
            metron_client = await self._cliente_metron(stack, settings)
            open_library_client = await self._cliente_open_library(stack, settings)
            if any(c is not None for c in (gcd_client, metron_client, open_library_client)):
                await self._enrich_huecos_por_id(
                    gcd_client, metron_client, open_library_client, limit, report)
            con_clave = bool((getattr(settings, "comicvine_api_key", "") or "").strip())
            cv_con_clave = cv_client if con_clave else None
            await self._rellenar_sinopsis_cv(cv_con_clave, limit, report)
            await self._importar_alias_cv(cv_con_clave, limit, report)
            await self._actualizar_numeros_cv(cv_con_clave, limit, report)
            await self._enrich_issues_batch(cv_client, limit, report)
            await self._enrich_issues_fandom(
                fandom_dc_client, fandom_marvel_client, limit, report)
            await self._enrich_arcs_fandom(fandom_dc_client, limit, report)
            await self._backfill_generos_anilist(anilist_client, limit, report)
            await self._backfill_tags_anilist(anilist_client, limit, report)
            await self._backfill_personajes_cv(cv_client, limit, report)
        return report

    # ── SCR7: relleno de huecos por id (GCD / Metron / Open Library) ─────

    async def _cliente_gcd(self, stack, settings):
        if not getattr(settings, "gcd_enabled", False):
            return None
        if self._injected_gcd is not None:
            return self._injected_gcd
        from zascarr.services.gcd import GCDClient

        return await stack.enter_async_context(GCDClient())

    async def _cliente_metron(self, stack, settings):
        if not (getattr(settings, "metron_enabled", False)
                and str(getattr(settings, "metron_token", "") or "").strip()):
            return None
        if self._injected_metron is not None:
            return self._injected_metron
        from zascarr.services.metron import MetronClient

        return await stack.enter_async_context(MetronClient())

    async def _cliente_open_library(self, stack, settings):
        if not getattr(settings, "open_library_enabled", False):
            return None
        if self._injected_open_library is not None:
            return self._injected_open_library
        from zascarr.services.open_library import OpenLibraryClient

        return await stack.enter_async_context(OpenLibraryClient())

    async def _enrich_huecos_por_id(self, gcd_client, metron_client, open_library_client,
                                    limit: int, report: EnrichmentReport) -> None:
        """Rellena huecos por id (SCR7): solo vacíos, orden Metron→OL→GCD, tope 5/fuente."""
        from collections import Counter

        from zascarr.services.relleno_huecos import (
            FUENTES_CON_RELLENO,
            MAX_PETICIONES_FUENTE_POR_CICLO,
            TRADICIONES_DE_FUENTE,
            aplicar_relleno,
            campos_faltantes,
            ttl_vigente,
        )

        clientes = {"metron": metron_client, "open_library": open_library_client,
                    "gcd": gcd_client}
        if not any(clientes.values()):
            return
        filas = (await self.db.execute(
            select(Series)
            .where(Series.metadata_source.is_distinct_from(MetadataSource.MANUAL.value))
            .where(or_(Series.gcd_id.is_not(None), Series.metron_id.is_not(None),
                       Series.open_library_id.is_not(None)))
            .where(or_(Series.description.is_(None), Series.description == "",
                       Series.start_year.is_(None), Series.end_year.is_(None)))
            # O1: la más antigua primero (las nunca intentadas, NULLS FIRST) para que el
            # lote avance y no se quede mirando siempre las mismas filas.
            .order_by(Series.enrichment_attempted_at.asc().nullsfirst(), Series.id)
            .limit(max(limit * 50, 500))
        )).scalars().all()
        ahora = datetime.now(UTC)
        peticiones: Counter[str] = Counter()
        cortadas: set[str] = set()
        # m-2: la marca «sin huecos» solo vale para este conjunto de fuentes disponibles.
        huella_fuentes = ",".join(sorted(f for f, c in clientes.items() if c is not None))

        def clave_de_turno(serie):
            momento = getattr(serie, "enrichment_attempted_at", None)
            return (momento is not None, momento.timestamp() if momento else 0.0,
                    str(getattr(serie, "id", "")))

        filas = sorted(filas, key=clave_de_turno)
        procesadas = 0
        for serie in filas:
            if procesadas >= limit:
                break
            if _sin_huecos_cubribles_vigente(serie, ahora, huella_fuentes):
                continue                    # ya se marcó: no consume el limit ni hace red
            tradicion = (serie.tradition.value if hasattr(serie.tradition, "value")
                         else str(serie.tradition or ""))
            # m-1/O1b: una fuente cortada en este ciclo no cuenta como cubrible (no se
            # hace red); y si todo lo cubrible está cortado, no se marca la serie.
            cubribles = [
                fuente for fuente in FUENTES_CON_RELLENO
                if fuente not in cortadas
                and _fuente_cubrible(serie, fuente, clientes, tradicion, ahora,
                                     ttl_vigente=ttl_vigente,
                                     campos_faltantes=campos_faltantes)
            ]
            if not any(_fuente_cubrible(serie, fuente, clientes, tradicion, ahora,
                                        ttl_vigente=ttl_vigente,
                                        campos_faltantes=campos_faltantes)
                       for fuente in FUENTES_CON_RELLENO):
                _marcar_sin_huecos_cubribles(serie, ahora, huella_fuentes)
                serie.enrichment_attempted_at = ahora      # m-1: la rotación avanza
                await self.db.flush()
                continue
            if not cubribles:
                serie.enrichment_attempted_at = ahora      # cortada: rota sin consumir lote
                await self.db.flush()
                continue
            procesadas += 1
            serie.enrichment_attempted_at = ahora          # m-1: la rotación avanza
            for fuente in FUENTES_CON_RELLENO:
                cliente = clientes[fuente]
                if cliente is None or fuente in cortadas:
                    continue
                if peticiones[fuente] >= MAX_PETICIONES_FUENTE_POR_CICLO:
                    continue
                ident = (serie.gcd_id if fuente == "gcd"
                         else serie.metron_id if fuente == "metron"
                         else serie.open_library_id)
                if ident is None:
                    continue
                permitidas = TRADICIONES_DE_FUENTE.get(fuente) or frozenset()
                if permitidas and tradicion not in permitidas:
                    continue
                if ttl_vigente(serie, fuente, ahora):
                    continue
                if not campos_faltantes(serie, fuente):
                    continue
                peticiones[fuente] += 1
                try:
                    if fuente in ("metron", "gcd"):
                        ficha = await cliente.get_series_por_id(int(ident))
                    else:
                        ficha = await cliente.get_work(str(ident))
                except (ErrorDePeticion, httpx.HTTPError, RuntimeError):
                    # Fallo transitorio/rate-limit: se corta esta fuente en el ciclo y NO se
                    # marca el TTL de 30 días (se reintenta en el siguiente ciclo).
                    logger.warning("enricher.huecos_fuente_cortada", fuente=fuente)
                    cortadas.add(fuente)
                    continue
                campos = aplicar_relleno(serie, fuente, ficha, ahora)
                if campos:
                    report.series_rellenadas.append(str(serie.id))
                    logger.info("enricher.huecos_rellenados", serie=str(serie.id),
                                fuente=fuente, campos=len(campos))
                await self.db.flush()

    async def _rellenar_sinopsis_cv(self, client: ComicVineClient | None, limit: int,
                                    report: EnrichmentReport) -> None:
        """BL-SINOP4: sinopsis por `comic_vine_id` de las series de Comic Vine que no la tienen.

        Solo `description`, vacía y no protegida; nunca busca por título. Un fallo corta el paso
        en este ciclo sin anotar el intento.
        """
        if client is None:
            return
        from zascarr.services.relleno_huecos import (
            MAX_PETICIONES_FUENTE_POR_CICLO,
            TTL_RELLENO,
            aplicar_relleno,
        )

        ahora = datetime.now(UTC)
        fuente = MetadataSource.COMIC_VINE.value
        ultimo = Series.metadata_["relleno"][fuente]["ultimo_intento"].astext
        series = (await self.db.execute(
            select(Series)
            .where(Series.metadata_source == fuente)
            .where(Series.comic_vine_id.is_not(None))
            .where(func.btrim(func.coalesce(Series.description, "")) == "")
            .where(~Series.locked_fields.contains(["description"]))
            # Fechas ISO en UTC, siempre con el mismo formato: se comparan como texto.
            .where(or_(ultimo.is_(None), ultimo < (ahora - TTL_RELLENO).isoformat()))
            .order_by(Series.id)
            .limit(min(limit, MAX_PETICIONES_FUENTE_POR_CICLO))
        )).scalars().all()
        for serie in series:
            try:
                ficha = await client.get_volume(int(serie.comic_vine_id))
            except CuerpoDemasiadoGrande:
                ficha = None        # se anota: si no, bloquearía el paso en cada ciclo
            except (CortesiaEnEspera, FuenteApagada, ErrorDePeticion, httpx.HTTPError,
                    RuntimeError, ValueError) as exc:
                logger.warning("enricher.sinopsis_cv_cortada", error=type(exc).__name__)
                return
            if aplicar_relleno(serie, fuente, ficha, ahora):
                report.series_rellenadas.append(str(serie.id))
                logger.info("enricher.sinopsis_cv_rellenada", serie=str(serie.id))
            await self.db.flush()

    async def _importar_alias_cv(self, client: ComicVineClient | None, limit: int,
                                 report: EnrichmentReport) -> None:
        """BL-ALIAS1: propuestas de alias por `comic_vine_id`, acotadas y con TTL.

        Una ficha de volumen por serie; el enricher ya las lee para otras cosas.
        Las propuestas nacen `propuesto`: este paso no activa nada.
        """
        if client is None:
            return
        from zascarr.services.relleno_huecos import (
            MAX_PETICIONES_FUENTE_POR_CICLO,
            TTL_RELLENO,
        )

        ahora = datetime.now(UTC)
        entrada = Series.metadata_["alias_cv"]
        # El intento con otro identificador no cuenta: la serie se volvió a asociar.
        ultimo = case((entrada["volumen"].astext == cast(Series.comic_vine_id, String),
                       entrada["ultimo_intento"].astext), else_=None)
        series = (await self.db.execute(
            select(Series)
            .where(Series.comic_vine_id.is_not(None))
            .where(or_(ultimo.is_(None), ultimo < (ahora - TTL_RELLENO).isoformat()))
            .order_by(ultimo.asc().nulls_first(), Series.id)
            .limit(min(limit, MAX_PETICIONES_FUENTE_POR_CICLO))
        )).scalars().all()
        for serie in series:
            try:
                ficha = await client.get_volume(int(serie.comic_vine_id))
            except CuerpoDemasiadoGrande:
                ficha = None
            except (CortesiaEnEspera, FuenteApagada, ErrorDePeticion, httpx.HTTPError,
                    RuntimeError, ValueError) as exc:
                logger.warning("enricher.alias_cv_cortado", error=type(exc).__name__)
                return
            if ficha is not None:
                await importar_propuestas(self.db, serie, ficha.aliases)
            metadata = {**(serie.metadata_ or {})}
            metadata["alias_cv"] = {
                "volumen": str(serie.comic_vine_id),
                "ultimo_intento": ahora.isoformat(),
            }
            serie.metadata_ = metadata
            await self.db.flush()

    async def _actualizar_numeros_cv(self, client: ComicVineClient | None, limit: int,
                                     report: EnrichmentReport) -> None:
        """BL-NUM1: la lista de números de las series de Comic Vine que ya enseñan su cuenta.

        Por `comic_vine_id`, nunca por título. Primero las nunca consultadas (o consultadas con otro
        identificador) y luego las más antiguas. Un fallo corta el paso en este ciclo sin anotar.
        """
        if client is None:
            return
        from zascarr.services.numeros_fuente import CLAVE, TTL_NUMEROS, aplicar_numeros
        from zascarr.services.relleno_huecos import MAX_PETICIONES_FUENTE_POR_CICLO

        ahora = datetime.now(UTC)
        entrada = Series.metadata_[CLAVE]
        # El intento con otro identificador no cuenta: la serie se ha vuelto a asociar.
        ultimo = case((entrada["volumen"].astext == cast(Series.comic_vine_id, String),
                       entrada["ultimo_intento"].astext), else_=None)
        no_completar = Series.metadata_["coleccion"]["no_completar"].astext
        series = (await self.db.execute(
            select(Series)
            .where(Series.metadata_source == MetadataSource.COMIC_VINE.value)
            .where(Series.comic_vine_id.is_not(None))
            .where(Series.total_issues > 0)
            .where(Series.kind != SeriesKind.ONE_SHOT)
            .where(func.coalesce(no_completar, "false") != "true")
            .where(~Series.locked_fields.contains(["total_issues"]))
            # Fechas ISO en UTC, siempre con el mismo formato: se comparan como texto.
            .where(or_(ultimo.is_(None), ultimo < (ahora - TTL_NUMEROS).isoformat()))
            .order_by(ultimo.asc().nulls_first(), Series.id)
            .limit(min(limit, MAX_PETICIONES_FUENTE_POR_CICLO))
        )).scalars().all()
        for serie in series:
            try:
                numeros = await client.get_volume_issue_numbers(int(serie.comic_vine_id))
            except CuerpoDemasiadoGrande:
                numeros = None      # se anota: si no, bloquearía el paso en cada ciclo
            except (CortesiaEnEspera, FuenteApagada, ErrorDePeticion, httpx.HTTPError,
                    RuntimeError, ValueError) as exc:
                logger.warning("enricher.numeros_cv_cortados", error=type(exc).__name__)
                return
            if aplicar_numeros(serie, numeros, ahora):
                logger.info("enricher.numeros_cv_actualizados", serie=str(serie.id),
                            total=serie.total_issues)
            await self.db.flush()

    # ── Backfill de identidad estructurada (#565 task-171) ───────────────

    async def _backfill_generos_anilist(self, client: AniListClient | None, limit: int,
                                        report: EnrichmentReport) -> None:
        """Rellena géneros de series ya identificadas con AniList que siguen vacías.

        Acotado por `limit`, idempotente y solo para filas no manuales. La marca
        en `metadata_` evita repetir la petición cada ciclo si la fuente no
        declara géneros; no hay migración.
        """
        if client is None:
            return
        sin_generos = ~exists().where(series_genres.c.series_id == Series.id)
        filas = (await self.db.execute(
            select(Series)
            .where(Series.anilist_id.is_not(None))
            .where(Series.metadata_source.is_distinct_from(MetadataSource.MANUAL.value))
            .where(~Series.locked_fields.contains(["genres"]))
            .where(sin_generos)
            .where(~Series.metadata_.has_key("etq3_generos_intentado"))
            .limit(limit)
        )).scalars().all()
        for series in filas:
            if "genres" in (series.locked_fields or []):
                continue
            try:
                detalle = await client.get_manga(int(series.anilist_id))
            except Exception:
                logger.exception("enricher.generos_backfill_failed", series=series.title)
                report.errors.append(f"serie {series.title}: error pidiendo géneros")
                continue
            series.metadata_ = {**(series.metadata_ or {}), "etq3_generos_intentado": True}
            if detalle is not None:
                await self._aplicar_generos(series, detalle.genres)
            await self.db.flush()

    async def _backfill_tags_anilist(self, client: AniListClient | None, limit: int,
                                     report: EnrichmentReport) -> None:
        """ETQ4: aplica los tags de AniList a series ya identificadas.

        Acotado por `limit`, idempotente y solo para filas no manuales. La marca
        `etq4_tags_intentado` evita repetir la petición cada ciclo aunque la
        fuente no devuelva tags; no hay migración.
        """
        if client is None:
            return
        filas = (await self.db.execute(
            select(Series)
            .where(Series.anilist_id.is_not(None))
            .where(Series.metadata_source.is_distinct_from(MetadataSource.MANUAL.value))
            .where(~Series.locked_fields.contains(["tags"]))
            .where(~Series.metadata_.has_key("etq4_tags_intentado"))
            .limit(limit)
        )).scalars().all()
        for series in filas:
            try:
                detalle = await client.get_manga(int(series.anilist_id))
            except Exception:
                logger.exception("enricher.tags_backfill_failed", series=series.title)
                report.errors.append(f"serie {series.title}: error pidiendo etiquetas")
                continue
            series.metadata_ = {**(series.metadata_ or {}), "etq4_tags_intentado": True}
            if detalle is not None:
                await self._aplicar_tags(series, detalle.tags)
            await self.db.flush()

    async def _backfill_personajes_cv(self, client: ComicVineClient | None, limit: int,
                                      report: EnrichmentReport) -> None:
        """Rellena personajes de números ya identificados con Comic Vine y vacíos."""
        if client is None:
            return
        sin_personajes = ~exists().where(issue_characters.c.issue_id == Issue.id)
        filas = (await self.db.execute(
            select(Issue)
            .where(Issue.comic_vine_id.is_not(None))
            .where(Issue.metadata_source.is_distinct_from(MetadataSource.MANUAL.value))
            .where(~Issue.locked_fields.contains(["characters"]))
            .where(sin_personajes)
            .where(~Issue.metadata_.has_key("etq3_personajes_intentado"))
            .limit(limit)
        )).scalars().all()
        for issue in filas:
            if "characters" in (issue.locked_fields or []):
                continue
            label = f"{issue.issue_number} (cv {issue.comic_vine_id})"
            try:
                detalle = await client.get_issue_detail(int(issue.comic_vine_id))
            except Exception:
                logger.exception("enricher.personajes_backfill_failed", issue=label)
                report.errors.append(f"issue {label}: error pidiendo personajes")
                continue
            issue.metadata_ = {**(issue.metadata_ or {}), "etq3_personajes_intentado": True}
            await self._aplicar_personajes(issue, _nombres_de_detalle(detalle.get("character_credits")))
            await self.db.flush()

    # ── Series ───────────────────────────────────────────────────────────

    async def _enrich_series_batch(self, cv_client: ComicVineClient, anilist_client: AniListClient,
                                    tebeosfera_client: TebeosferaClient, limit: int,
                                    report: EnrichmentReport, *,
                                    fandom_dc_client: FandomClient | None = None,
                                    fandom_marvel_client: FandomClient | None = None) -> None:
        # B8: excluir ANTES del LIMIT las tradiciones cuyas fuentes están TODAS desactivadas
        # (cliente None). Si no, p. ej. 20 mangas con AniList apagada acapararían el lote y
        # dejarían sin turno a un tebeo activo. American/British tiene cadena de respaldo:
        # solo se considera «desactivada» si los tres clientes de la cadena son None.
        desactivadas: list[ComicTradition] = []
        if cv_client is None and fandom_dc_client is None and fandom_marvel_client is None:
            desactivadas.extend(_COMIC_VINE_TRADITIONS)
        if anilist_client is None:
            desactivadas.extend(_ANILIST_TRADITIONS)
        if tebeosfera_client is None:
            desactivadas.extend(_TEBEOSFERA_TRADITIONS)

        stmt = (
            select(Series)
            .where(*_condiciones_pendientes())
        )
        if desactivadas:
            stmt = stmt.where(Series.tradition.not_in(desactivadas))
        pending = (await self.db.execute(stmt.limit(limit))).scalars().all()

        clientes = {
            MetadataSource.COMIC_VINE.value: cv_client,
            MetadataSource.ANILIST.value: anilist_client,
            MetadataSource.TEBEOSFERA.value: tebeosfera_client,
            MetadataSource.FANDOM_DC.value: fandom_dc_client,
            MetadataSource.FANDOM_MARVEL.value: fandom_marvel_client,
        }

        for series in pending:
            fuentes = self._sources_for(series.tradition)
            if not fuentes:
                # Tradición sin fuente (fumetti/other): no hay API que consultar, pero se
                # marca el intento para que la caché negativa (H2) no la re-seleccione en
                # cada ciclo y acapare el lote (ADR-0002).
                series.enrichment_attempted_at = datetime.now(UTC)
                continue

            match: SeriesMatch | None = None
            elegida: tuple[str, str, str] | None = None
            hubo_cliente = False
            error_transitorio = False
            # Una fuente activa que no dio turno (espera de cortesía o maxlag) no se ha
            # probado: marcar el intento consumiría sus 30 días sin haberla consultado.
            fuente_sin_turno = False
            for id_field, source_value, source_label in fuentes:
                cliente = clientes.get(source_value)
                if cliente is None:
                    # B8: fuente desactivada → cero tráfico y no se marca el intento
                    # (no consume el plazo de reintento de 30 días).
                    continue
                hubo_cliente = True
                try:
                    if source_value == MetadataSource.ANILIST.value:
                        match = await self._find_anilist_match(cliente, series)
                    elif source_value == MetadataSource.TEBEOSFERA.value:
                        match = await self._find_tebeosfera_match(cliente, series)
                    elif source_value in (MetadataSource.FANDOM_DC.value,
                                          MetadataSource.FANDOM_MARVEL.value):
                        match = await self._find_fandom_match(cliente, series)
                    else:
                        match = await self._find_cv_series_match(cliente, series)
                except (CortesiaEnEspera, FuenteApagada) as exc:
                    # AC-16: una fuente sin turno (espera o apagada) no es un fallo ni
                    # consume los 30 días de la caché negativa: se omite esa fuente.
                    fuente_sin_turno = True
                    logger.info("enricher.source_sin_turno", source=source_label,
                                motivo=getattr(exc, "motivo", "apagada"))
                    continue
                except FandomMaxLagError as exc:
                    # La wiki pide bajar el ritmo (HTTP 200 + error): transitorio, no
                    # consume la caché negativa; se prueba la fuente siguiente.
                    fuente_sin_turno = True
                    logger.info("enricher.source_maxlag", source=source_label,
                                segundos=exc.retry_after_s)
                    continue
                except Exception:
                    # No se marca enrichment_attempted_at: un fallo de red es transitorio
                    # y debe poder reintentarse en el próximo ciclo.
                    error_transitorio = True
                    logger.exception(
                        "enricher.series_lookup_failed", series=series.title,
                        source=source_label)
                    report.errors.append(
                        f"serie '{series.title}': error consultando {source_label}")
                    continue
                if match is not None:
                    elegida = (id_field, source_value, source_label)
                    break

            if not hubo_cliente:
                continue
            if match is None or elegida is None:
                if error_transitorio or fuente_sin_turno:
                    continue
                # H2: se marca cuando se han probado todas las fuentes de la tradición y
                # ninguna la reconoce.
                series.enrichment_attempted_at = datetime.now(UTC)
                report.series_no_match.append(series.title)
                continue
            id_field, source_value, source_label = elegida

            # H9 (#129 B): reclamar la identidad con un UPDATE condicional. Si otra
            # operación (p. ej. una asociación confirmada) ya la escribió, rowcount=0 y
            # NO se tocan ni el id ni los metadatos de esa serie. En ese caso tampoco se
            # marca `enrichment_attempted_at`: esa serie ya no es nuestra.
            if id_field in (series.locked_fields or []):
                self._apply_series_match(series, match, id_field, source_value)
                series.enrichment_attempted_at = datetime.now(UTC)
            else:
                reclamada = await self.db.execute(
                    update(Series).where(Series.id == series.id,
                                         getattr(Series, id_field).is_(None))
                    .values({id_field: match.source_id})
                    .execution_options(synchronize_session="fetch"))
                if reclamada.rowcount != 1:
                    logger.info("enricher.identity_claimed", series=series.title,
                                source=source_label)
                    continue
                series.enrichment_attempted_at = datetime.now(UTC)
                self._apply_series_match(series, match, id_field, source_value)
            await self._aplicar_generos(series, match.genres)
            await self._aplicar_tags(series, match.tags)
            await self.db.flush()
            report.series_enriched.append(series.title)
            logger.info("enricher.series_enriched", series=series.title,
                       source=source_label, source_id=match.source_id)

    @staticmethod
    def _source_for(tradition: ComicTradition) -> tuple[str, str, str] | None:
        """(campo de id, valor de metadata_source, etiqueta legible) o None
        si esa tradición no tiene fuente de enriquecimiento todavía."""
        if tradition in _ANILIST_TRADITIONS:
            return "anilist_id", MetadataSource.ANILIST.value, "AniList"
        if tradition in _TEBEOSFERA_TRADITIONS:
            return "tebeosfera_slug", MetadataSource.TEBEOSFERA.value, "Tebeosfera"
        if tradition in _COMIC_VINE_TRADITIONS:
            return "comic_vine_id", MetadataSource.COMIC_VINE.value, "Comic Vine"
        return None

    @staticmethod
    def _sources_for(tradition: ComicTradition) -> list[tuple[str, str, str]]:
        """Cadena ordenada de fuentes para una tradición.

        American/British tiene respaldo (Comic Vine → DC Database → Marvel Database): se usa
        la primera que reconozca el título. El resto mantiene su fuente única. Lista vacía si
        la tradición no tiene ninguna fuente.
        """
        if tradition in _COMIC_VINE_TRADITIONS:
            return [
                ("comic_vine_id", MetadataSource.COMIC_VINE.value, "Comic Vine"),
                ("fandom_dc_slug", MetadataSource.FANDOM_DC.value, "DC Database"),
                ("fandom_marvel_slug", MetadataSource.FANDOM_MARVEL.value, "Marvel Database"),
            ]
        unica = EnrichmentService._source_for(tradition)
        return [unica] if unica else []

    @staticmethod
    def _apply_series_match(
        series: Series, match: SeriesMatch, id_field: str, source_value: str
    ) -> None:
        # H3 (peer review v2): locked_fields protege campos concretos aunque
        # metadata_source no sea 'manual' (ese caso ya lo excluye la query
        # de _enrich_series_batch, que es bloqueo total, no granular).
        locked = series.locked_fields or []
        if id_field not in locked:
            setattr(series, id_field, match.source_id)
        if "description" not in locked and not series.description:
            # F4a (#1186): la fuente entrega HTML; el campo es texto plano y la
            # ficha no debe enseñar etiquetas. Vacío se guarda como NULL.
            series.description = sinopsis_de_fuente(match.description)
        if "cover_url" not in locked and not series.cover_url:
            series.cover_url = match.cover_url
        if "total_issues" not in locked and not series.total_issues and match.count_of_issues:
            series.total_issues = match.count_of_issues
        if "start_year" not in locked and series.start_year is None and match.start_year:
            series.start_year = match.start_year
        if "end_year" not in locked and series.end_year is None and match.end_year:
            series.end_year = match.end_year
        if series.metadata_source is None:
            series.metadata_source = source_value

    async def _find_cv_series_match(
        self, client: ComicVineClient, series: Series
    ) -> SeriesMatch | None:
        """Solo acepta coincidencia de título normalizado exacto.

        El ranking de relevancia de /search/ de Comic Vine es una caja negra;
        aceptar el primer resultado sin más repetiría el error que el propio
        peer review señaló en el matcher (ambigüedad resuelta adivinando).
        Sin coincidencia exacta, se prefiere no enriquecer a enriquecer mal.
        """
        candidates = await client.search_series(series.title, limit=10)
        norm = normalize_title(series.title)
        matches = [c for c in candidates if normalize_title(c.name) == norm]
        chosen = self._pick_by_year(matches, series.start_year, lambda c: c.start_year)
        if chosen is None:
            return None
        return SeriesMatch(source_id=chosen.cv_id, description=chosen.description,
                           cover_url=chosen.image_url, count_of_issues=chosen.count_of_issues)

    async def _find_anilist_match(
        self, client: AniListClient, series: Series
    ) -> SeriesMatch | None:
        """Mismo criterio conservador que Comic Vine: solo título exacto
        (romaji O inglés) tras normalizar. AniList no tiene "sort_title"
        separado, así que no hay desambiguación extra más allá del año."""
        candidates = await client.search_manga(series.title, limit=10)
        norm = normalize_title(series.title)
        matches = [
            c
            for c in candidates
            if norm
            in (normalize_title(c.title_romaji or ""), normalize_title(c.title_english or ""))
        ]
        chosen = self._pick_by_year(matches, series.start_year, lambda c: c.start_year)
        if chosen is None:
            return None
        return SeriesMatch(source_id=chosen.anilist_id, description=chosen.description,
                           cover_url=chosen.cover_url, count_of_issues=chosen.chapters,
                           genres=list(chosen.genres),
                           tags=list(getattr(chosen, "tags", []) or []))

    async def _find_tebeosfera_match(
        self, client: TebeosferaClient, series: Series
    ) -> SeriesMatch | None:
        """Mismo criterio conservador: solo título exacto tras normalizar.

        TebeosferaClient ya limpia el sufijo "(año, editorial)" que el
        sitio concatena a cada resultado (ver tebeosfera.py), así que el
        título recibido aquí ya es comparable directamente contra
        Series.title. Sin sort_title propio, igual que AniList.
        """
        candidates = await client.search_series(series.title, limit=10)
        norm = normalize_title(series.title)
        matches = [c for c in candidates if normalize_title(c.title) == norm]
        chosen = self._pick_by_year(matches, series.start_year, lambda c: c.start_year)
        if chosen is None:
            return None
        return SeriesMatch(source_id=chosen.slug, description=chosen.description,
                           cover_url=chosen.cover_url, count_of_issues=chosen.count_of_issues)

    async def _find_fandom_match(
        self, client: FandomClient, series: Series
    ) -> SeriesMatch | None:
        """Coincidencia exacta del título base («Batman» ↔ «Batman Vol 1»), año ±1.

        La wiki devuelve páginas de número y recopilatorios además de volúmenes: se comparan
        solo títulos base exactos y se desambigua por el año que declara la ficha del volumen.
        Como máximo se abren dos fichas (el ritmo lo marca `cortesia.py`, 1,5 s por wiki).
        """
        norm = normalize_title(series.title)
        # Buscar con el sufijo «Vol»: es la forma de que los volúmenes salgan delante frente a
        # las fichas de personaje (verificado en vivo: «Batman» no devuelve «Batman Vol 1»).
        paginas = _paginas_de_volumen(
            await client.search_series(f"{series.title} Vol", limit=10), norm)[:4]
        if not paginas:
            # Respaldo para títulos cuyo página no sigue la convención «X Vol N».
            paginas = _paginas_de_volumen(
                await client.search_series(series.title, limit=10), norm)[:4]
        if not paginas:
            return None
        volumenes = []
        for page in paginas:
            # Sin portada para desambiguar (el `imageinfo` solo se pide para la elegida).
            volumen = await client.get_volume(page, incluir_portada=False)
            if volumen is not None:
                volumenes.append(volumen)
        if not volumenes:
            return None
        elegido = self._pick_by_year(volumenes, series.start_year, lambda v: v.start_year)
        if elegido is not None and not series.cover_url:
            completo = await client.get_volume(elegido.page_title, incluir_portada=True)
            if completo is not None:
                elegido = completo
        return SeriesMatch(
            source_id=elegido.page_title,
            description=elegido.description,
            cover_url=elegido.cover_url,
            count_of_issues=elegido.total_issues,
            start_year=elegido.start_year,
            end_year=elegido.end_year,
        )

    @staticmethod
    def _pick_by_year(matches: list, target_year: int | None, year_of):
        """Común a ambas fuentes: sin match exacto de título, nada; con uno
        solo, ese; con varios, el año de nuestra Series desempata (±1)."""
        if not matches:
            return None
        if len(matches) == 1:
            return matches[0]
        if not target_year:
            # B1b/#1190: varios exactos y sin año propio: el ranking de la fuente
            # es una caja negra; no se elige el primero.
            return None
        by_year = [
            c for c in matches if year_of(c) and abs(year_of(c) - target_year) <= _YEAR_TOLERANCE
        ]
        return by_year[0] if by_year else None

    # ── Issues (solo Comic Vine: ver docstring del módulo) ────────────────

    async def _enrich_issues_batch(self, client: ComicVineClient, limit: int,
                                    report: EnrichmentReport) -> None:
        if client is None:
            # B8: Comic Vine desactivada → los issues solo se enriquecen vía CV.
            return
        rows = (await self.db.execute(
            select(Issue, Series)
            .join(Series, Issue.series_id == Series.id)
            .where(Series.comic_vine_id.is_not(None))
            .where(Issue.comic_vine_id.is_(None))
            .where(Issue.metadata_source.is_distinct_from(MetadataSource.MANUAL.value))
            .where(Issue.issue_number.is_not(None))
            .where(or_(
                Issue.enrichment_attempted_at.is_(None),
                Issue.enrichment_attempted_at < datetime.now(UTC) - ENRICHMENT_RETRY_AFTER,
            ))
            .limit(limit)
        )).all()

        for issue, series in rows:
            label = f"{series.title} #{issue.issue_number}"
            try:
                match = await client.find_issue(series.comic_vine_id, issue.issue_number)
            except (CortesiaEnEspera, FuenteApagada) as exc:
                logger.info("enricher.source_sin_turno", source="comic_vine",
                            motivo=getattr(exc, "motivo", "apagada"))
                continue
            except Exception:
                # Igual que en series: fallo transitorio, no cuenta como
                # intento para la caché negativa de 30 días.
                logger.exception("enricher.issue_lookup_failed", issue=label)
                report.errors.append(f"issue {label}: error consultando Comic Vine")
                continue

            issue.enrichment_attempted_at = datetime.now(UTC)  # H2

            if match is None:
                report.issues_no_match.append(label)
                continue

            # H3: locked_fields protege la asignación manual desde la
            # bandeja de pendientes (review.py) sin bloquear el resto del
            # contenido — ver ReviewService.assign_to_series.
            locked = issue.locked_fields or []
            if "comic_vine_id" not in locked:
                issue.comic_vine_id = match.cv_id
            if "synopsis" not in locked and not issue.synopsis:
                issue.synopsis = texto_plano(match.description) or None
            if "cover_url" not in locked and not issue.cover_url:
                issue.cover_url = match.image_url
            if "release_date" not in locked and issue.release_date is None:
                # Unificación del PO (2026-11-13): `release_date` = fecha de VENTA.
                # Comic Vine expone `store_date` (venta) y `cover_date` (portada): se prefiere
                # la primera y la portada queda solo como aproximación si no hay venta.
                fecha = _fecha_iso(match.store_date) or _fecha_iso(match.cover_date)
                if fecha is not None:
                    issue.release_date = fecha
            if issue.metadata_source is None:
                issue.metadata_source = MetadataSource.COMIC_VINE.value
            await self._apply_credits(issue, match.credits)
            await self._aplicar_personajes(issue, match.characters)
            await self.db.flush()
            report.issues_enriched.append(label)
            logger.info("enricher.issue_enriched", issue=label, cv_id=match.cv_id)

    # ── Fandom: números y arcos (Fase 2 del estudio de fuentes externas) ─────

    #: Arcos que se abren por serie y ciclo; el resto queda para el siguiente ciclo.
    _MAX_ARCOS_POR_SERIE = 8

    async def _enrich_issues_fandom(self, fandom_dc: FandomClient | None,
                                    fandom_marvel: FandomClient | None, limit: int,
                                    report: EnrichmentReport) -> None:
        """Números de series identificadas por Fandom: fecha, sinopsis, créditos y portada.

        La página del número en la wiki se llama «<volumen> <número>» («Batman Vol 1 404»).
        Un número que la wiki no tenga (anuales o especiales con otra convención) se marca
        como intentado y entra en la caché negativa de 30 días, igual que hace Comic Vine.
        """
        if fandom_dc is None and fandom_marvel is None:
            return
        rows = (await self.db.execute(
            select(Issue, Series)
            .join(Series, Issue.series_id == Series.id)
            .where(or_(Series.fandom_dc_slug.is_not(None),
                       Series.fandom_marvel_slug.is_not(None)))
            .where(Series.comic_vine_id.is_(None))
            .where(Issue.fandom_dc_slug.is_(None))
            .where(Issue.fandom_marvel_slug.is_(None))
            .where(Issue.metadata_source.is_distinct_from(MetadataSource.MANUAL.value))
            .where(Issue.issue_number.is_not(None))
            .where(or_(
                Issue.enrichment_attempted_at.is_(None),
                Issue.enrichment_attempted_at < datetime.now(UTC) - ENRICHMENT_RETRY_AFTER,
            ))
            .limit(limit)
        )).all()

        for issue, series in rows:
            if series.fandom_dc_slug:
                cliente, fuente, columna = (fandom_dc, MetadataSource.FANDOM_DC.value,
                                            "fandom_dc_slug")
                base = series.fandom_dc_slug
            else:
                cliente, fuente, columna = (fandom_marvel, MetadataSource.FANDOM_MARVEL.value,
                                            "fandom_marvel_slug")
                base = series.fandom_marvel_slug
            if cliente is None:
                continue  # B8: fuente apagada → no se marca el intento
            page_title = f"{base} {issue.issue_number}"
            label = f"{series.title} #{issue.issue_number}"
            try:
                detalle = await cliente.get_issue(page_title)
            except (CortesiaEnEspera, FuenteApagada) as exc:
                logger.info("enricher.source_sin_turno", source=fuente,
                            motivo=getattr(exc, "motivo", "apagada"))
                continue
            except FandomMaxLagError as exc:
                logger.info("enricher.source_maxlag", source=fuente,
                            segundos=exc.retry_after_s)
                continue
            except Exception:
                logger.exception("enricher.issue_fandom_failed", issue=label)
                report.errors.append(f"issue {label}: error consultando {fuente}")
                continue

            issue.enrichment_attempted_at = datetime.now(UTC)  # H2
            if detalle is None:
                report.issues_no_match.append(label)
                continue

            locked = issue.locked_fields or []
            if columna not in locked:
                setattr(issue, columna, page_title)
            if "title" not in locked and not issue.title and detalle.story_title:
                issue.title = detalle.story_title
            if "release_date" not in locked and issue.release_date is None and detalle.release_date:
                issue.release_date = detalle.release_date
            if "synopsis" not in locked and not issue.synopsis and detalle.synopsis:
                issue.synopsis = texto_de_wiki(detalle.synopsis)
            if "cover_url" not in locked and not issue.cover_url and detalle.cover_url:
                issue.cover_url = detalle.cover_url
            if issue.metadata_source is None:
                issue.metadata_source = fuente
            await self._apply_credits_fandom(issue, detalle.credits, fuente)
            await self.db.flush()
            report.issues_enriched.append(label)
            logger.info("enricher.issue_enriched", issue=label, source=fuente)

    async def _apply_credits_fandom(self, issue: Issue, creditos: dict[str, list[str]],
                                    fuente: str) -> None:
        """Créditos de Fandom → `IssueCreator`/`Creator` (solo si el número no tiene ninguno).

        Igual que `_apply_credits` con Comic Vine: nunca se pisan créditos existentes, y el
        creador se reutiliza por nombre sin robarle la identidad a otra fuente.
        """
        existing = (await self.db.execute(
            select(IssueCreator).where(IssueCreator.issue_id == issue.id)
        )).scalars().first()
        if existing:
            return
        vistos: set[tuple[str, CreatorRole]] = set()
        for rol_valor, nombres in creditos.items():
            try:
                rol = CreatorRole(rol_valor)
            except ValueError:
                continue
            for nombre in nombres:
                nombre = (nombre or "").strip()
                if not nombre:
                    continue
                creador = await self._get_or_create_creator_fandom(nombre, fuente)
                clave = (creador.id, rol)
                if clave in vistos:
                    continue
                vistos.add(clave)
                self.db.add(IssueCreator(issue_id=issue.id, creator_id=creador.id, role=rol))

    async def _creador_por_nombre(self, nombre: str) -> Creator | None:
        """El autor con ese nombre, sin contar tildes, mayúsculas ni espacios.

        Es la regla del índice único `name_norm`: buscarlo por el nombre exacto no lo encontraba y
        al crearlo la base lo rechazaba (#1729).
        """
        return (await self.db.execute(
            select(Creator).where(Creator.name_norm == func.f_creator_name_norm(nombre))
        )).scalar_one_or_none()

    async def _get_or_create_creator_fandom(self, nombre: str, fuente: str) -> Creator:
        existente = await self._creador_por_nombre(nombre)
        if existente is not None:
            return await elegido_de(self.db, existente)
        creador = Creator(name=nombre, metadata_source=fuente)
        self.db.add(creador)
        await self.db.flush()
        return creador

    async def _enrich_arcs_fandom(self, client: FandomClient | None, limit: int,
                                   report: EnrichmentReport) -> None:
        """Arcos declarados por el volumen de DC Database, con sus números en orden.

        Se limita por serie y ciclo (`_MAX_ARCOS_POR_SERIE`); la marca
        `fandom_arcos_intentado` en `metadata_` evita volver a leer la misma ficha en cada
        ciclo. Los números que no están en la biblioteca local se omiten sin error.
        """
        if client is None:
            return
        filas = (await self.db.execute(
            select(Series)
            .where(Series.fandom_dc_slug.is_not(None))
            .where(Series.metadata_source.is_distinct_from(MetadataSource.MANUAL.value))
            .where(~Series.metadata_.has_key("fandom_arcos_intentado"))
            .limit(limit)
        )).scalars().all()

        for series in filas:
            try:
                volumen = await client.get_volume(series.fandom_dc_slug)
            except (CortesiaEnEspera, FuenteApagada) as exc:
                logger.info("enricher.source_sin_turno", source="fandom_dc",
                            motivo=getattr(exc, "motivo", "apagada"))
                continue
            except FandomMaxLagError as exc:
                logger.info("enricher.source_maxlag", source="fandom_dc",
                            segundos=exc.retry_after_s)
                continue
            except Exception:
                logger.exception("enricher.arcos_fandom_failed", series=series.title)
                report.errors.append(f"serie '{series.title}': error leyendo arcos")
                continue
            if volumen is None:
                series.metadata_ = {**(series.metadata_ or {}),
                                    "fandom_arcos_intentado": True}
                await self.db.flush()
                continue
            completado = True
            for pagina in volumen.story_arcs[:self._MAX_ARCOS_POR_SERIE]:
                try:
                    arco = await client.get_arc(pagina)
                except (CortesiaEnEspera, FuenteApagada) as exc:
                    logger.info("enricher.source_sin_turno", source="fandom_dc",
                                motivo=getattr(exc, "motivo", "apagada"))
                    completado = False
                    break
                except FandomMaxLagError as exc:
                    logger.info("enricher.source_maxlag", source="fandom_dc",
                                segundos=exc.retry_after_s)
                    completado = False
                    break
                except Exception:
                    logger.exception("enricher.arco_fandom_failed", arco=pagina)
                    report.errors.append(f"arco '{pagina}': error consultando fandom_dc")
                    completado = False
                    continue
                if arco is None or not arco.issues:
                    # Un arco sin números declarados no se puede enlazar; no es un fallo.
                    continue
                await self._upsert_arc(arco)
            if completado and len(volumen.story_arcs) <= self._MAX_ARCOS_POR_SERIE:
                series.metadata_ = {**(series.metadata_ or {}),
                                    "fandom_arcos_intentado": True}
            await self.db.flush()

    async def _upsert_arc(self, arco: FandomArc) -> None:
        """Crea/actualiza el arco de Fandom y enlaza sus números locales en orden de lectura.

        SCR2 m-3 (SecOps): la identidad de un arco de Fandom es `metadata_["fandom_dc"]`
        (título de la página en la wiki), NO el título visible. Un arco manual (sin metadata
        de fuente) u otro de una fuente distinta con el mismo título es ajeno y no se toca:
        se crea el arco de Fandom aparte.
        """
        descripcion = texto_de_wiki(arco.description)
        # (1) El arco que YA es de este mismo artículo de Fandom.
        fila = (await self.db.execute(
            select(StoryArc).where(
                StoryArc.metadata_["fandom_dc"].astext == arco.page_title)
        )).scalars().first()
        if fila is None:
            # (2) Compatibilidad: un arco antiguo de Fandom sin `origen` pero con
            # `metadata_["fandom_dc"]`; no se adopta un arco manual ni de otra fuente.
            candidata = (await self.db.execute(
                select(StoryArc).where(StoryArc.title == arco.title[:500])
            )).scalars().first()
            if candidata is not None:
                metadata = candidata.metadata_ or {}
                origen = metadata.get("origen")
                # Solo es reutilizable un arco que YA es de Fandom (con o sin `origen`);
                # sin `metadata_["fandom_dc"]` es manual o de otra fuente: no se adopta.
                if origen == "fandom_dc" or (
                        origen is None and metadata.get("fandom_dc")):
                    fila = candidata
        if fila is None:
            fila = StoryArc(
                title=arco.title[:500],
                description=descripcion,
                metadata_={"origen": "fandom_dc", "fandom_dc": arco.page_title},
            )
            self.db.add(fila)
            await self.db.flush()
        else:
            if not fila.description and descripcion:
                fila.description = descripcion
            fila.metadata_ = {**(fila.metadata_ or {}), "fandom_dc": arco.page_title}

        existentes = {
            enlace.issue_id: enlace
            for enlace in (await self.db.execute(
                select(StoryArcIssue).where(StoryArcIssue.story_arc_id == fila.id)
            )).scalars().all()
        }
        orden = 0
        for pagina in arco.issues:
            referencia = referencia_de_issue(pagina)
            if referencia is None:
                continue
            base, numero = referencia
            serie = (await self.db.execute(
                select(Series).where(Series.fandom_dc_slug == base)
            )).scalars().first()
            if serie is None:
                continue
            issue = (await self.db.execute(
                select(Issue).where(Issue.series_id == serie.id,
                                    Issue.issue_number == numero)
            )).scalars().first()
            if issue is None:
                continue
            orden += 1
            enlace = existentes.get(issue.id)
            if enlace is not None:
                if enlace.reading_order != orden:
                    enlace.reading_order = orden
                continue
            self.db.add(StoryArcIssue(story_arc_id=fila.id, issue_id=issue.id,
                                      reading_order=orden))
        await self.db.flush()

    async def _aplicar_tags(self, series: Series, tags: list[AniListTag]) -> int:
        """ETQ4 (AC-23): aplica los tags de AniList con `source='anilist'` y `weight=rank`.

        Idempotente y conservador: no pisa una fila `manual`, no resucita una
        `oculta=true` y no cambia el `source` de una fila que ya existe. Los
        nombres inválidos o de más de 64 caracteres se ignoran.
        """
        if not tags or "tags" in (series.locked_fields or []):
            return 0

        validos: dict[str, tuple[str, int | None]] = {}
        for tag in tags:
            try:
                nombre, normalizado = validar_nombre(tag.name)
            except EtiquetaInvalida:
                continue
            validos.setdefault(normalizado, (nombre, tag.rank))
        if not validos:
            return 0

        existentes = await _tags_por_norm(self.db, tuple(validos))
        faltan = [
            {"name": nombre, "namespace": NAMESPACE}
            for normalizado, (nombre, _rank) in validos.items()
            if normalizado not in existentes
        ]
        if faltan:
            await self.db.execute(
                pg_insert(Tag).values(faltan).on_conflict_do_nothing(
                    constraint="uq_tags_namespace_name_norm"
                )
            )
            existentes = await _tags_por_norm(self.db, tuple(validos))

        ids = tuple(tag.id for tag in existentes.values())
        filas = (await self.db.execute(
            select(series_tags.c.tag_id)
            .where(series_tags.c.series_id == series.id, series_tags.c.tag_id.in_(ids))
        )).scalars().all()
        ya = set(filas)

        nuevas = [
            {
                "series_id": series.id,
                "tag_id": tag.id,
                "source": MetadataSource.ANILIST.value,
                "weight": validos[normalizado][1],
                "oculta": False,
            }
            for normalizado, tag in existentes.items()
            if tag.id not in ya
        ]
        if nuevas:
            await self.db.execute(
                pg_insert(series_tags).values(nuevas).on_conflict_do_nothing(
                    index_elements=["series_id", "tag_id"]
                )
            )
        return len(nuevas)

    async def _aplicar_generos(self, series: Series, generos: list[str]) -> int:
        """Puebla `Series.genres` solo si está vacío, no bloqueado y no es manual.

        No crea etiquetas ni toca B6; los géneros son la relación estructurada
        existente. Si la fuente no declara géneros, no se toca nada.
        """
        if not generos or "genres" in (series.locked_fields or []):
            return 0
        ya = (await self.db.execute(
            select(series_genres.c.genre_id).where(series_genres.c.series_id == series.id)
        )).first()
        if ya is not None:
            return 0
        creados = 0
        for nombre in _nombres_limpios(generos, maximo=100):
            genero = (await self.db.execute(
                select(Genre).where(func.lower(Genre.name) == nombre.casefold())
            )).scalar_one_or_none()
            if genero is None:
                genero = Genre(name=nombre)
                self.db.add(genero)
                await self.db.flush()
                creados += 1
            await self.db.execute(series_genres.insert().values(
                series_id=series.id, genre_id=genero.id))
            creados += 1
        return creados

    async def _aplicar_personajes(self, issue: Issue, personajes: list[str]) -> int:
        """Puebla `Issue.characters` solo si está vacío y no bloqueado; nombres tal cual."""
        if not personajes or "characters" in (issue.locked_fields or []):
            return 0
        ya = (await self.db.execute(
            select(issue_characters.c.character_id).where(issue_characters.c.issue_id == issue.id)
        )).first()
        if ya is not None:
            return 0
        creados = 0
        vistos: set[UUID] = set()
        for nombre in _nombres_limpios(personajes, maximo=255):
            personaje = (await self.db.execute(
                select(Character).where(func.lower(Character.name) == nombre.casefold())
            )).scalar_one_or_none()
            if personaje is None:
                personaje = Character(name=nombre)
                self.db.add(personaje)
                await self.db.flush()
                creados += 1
            personaje = await elegido_de(self.db, personaje)
            if personaje.id in vistos:
                continue  # dos nombres del mismo personaje en un número
            vistos.add(personaje.id)
            await self.db.execute(issue_characters.insert().values(
                issue_id=issue.id, character_id=personaje.id, is_main=False))
            creados += 1
        return creados

    async def _apply_credits(self, issue: Issue, credits: list[CVCredit]) -> None:
        """Añade créditos SOLO si el issue no tiene ninguno todavía.

        Se consulta issue_creators directamente en vez de `issue.credits`:
        tocar una relación lazy sobre un objeto de AsyncSession sin haberla
        cargado explícitamente dispara IO síncrono oculto (MissingGreenlet).
        """
        existing = (await self.db.execute(
            select(IssueCreator).where(IssueCreator.issue_id == issue.id)
        )).scalars().first()
        if existing:
            return

        seen: set[tuple[str, CreatorRole]] = set()
        for credit in credits:
            role = None
            for role_text in credit.roles:
                role = _CV_ROLE_MAP.get(role_text)
                if role is None:
                    continue
                creator = await self._get_or_create_creator(credit)
                key = (creator.id, role)
                if key in seen:
                    continue
                seen.add(key)
                self.db.add(IssueCreator(issue_id=issue.id, creator_id=creator.id, role=role))

    async def _get_or_create_creator(self, credit: CVCredit) -> Creator:
        if credit.cv_id:
            existing = (await self.db.execute(
                select(Creator).where(Creator.comic_vine_id == credit.cv_id)
            )).scalar_one_or_none()
            if existing:
                return await elegido_de(self.db, existing)

        existing = await self._creador_por_nombre(credit.name)
        if existing:
            if credit.cv_id and not existing.comic_vine_id:
                existing.comic_vine_id = credit.cv_id
            return await elegido_de(self.db, existing)

        creator = Creator(
            name=credit.name,
            comic_vine_id=credit.cv_id,
            metadata_source=MetadataSource.COMIC_VINE.value,
        )
        self.db.add(creator)
        await self.db.flush()
        return creator
