"""Novedades semanales de cómic USA (D5, primera entrega).

Lee de Comic Vine los números con `cover_date` en la semana y los cruza con las
series seguidas (deseos activos o política de búsqueda distinta de «ninguno»).
No escribe en la base: la vista se calcula a demanda y se cachea en memoria unos
minutos. Norma y Panini se leen de sus páginas públicas.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.core.matcher import normalize_title
from zascarr.models import Issue, Publisher, Series, Wishlist, WishlistPolicy, WishlistStatus
from zascarr.services.comic_vine import ComicVineClient
from zascarr.services.novedades_es import cargar_novedades_es, novedades_es_en_memoria
from zascarr.services.portada_coleccion import portada_cacheada

logger = structlog.get_logger()

_DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
          "agosto", "septiembre", "octubre", "noviembre", "diciembre")
_CACHE: dict[date, tuple[float, list[dict[str, Any]]]] = {}
_TTL_S = 30 * 60


class NovedadesApagadaError(RuntimeError):
    """Comic Vine está apagado o sin clave: la vista no inventa novedades."""


class NovedadesError(RuntimeError):
    """No se pudo consultar la fuente; la vista lo dice sin romper la página."""


@dataclass(frozen=True)
class Novedad:
    cv_id: int | None
    volumen_id: int | None
    serie: str
    numero: str
    fecha: date
    publicado: bool
    editorial: str | None
    url: str | None
    interes: bool
    series_id: UUID | None
    fuente: str = "Comic Vine"
    tiene_portada: bool = False
    venta: date | None = None  # `store_date` de Comic Vine, cuando existe


@dataclass(frozen=True)
class Semana:
    inicio: date
    fin: date
    novedades: list[Novedad] = field(default_factory=list)
    fuentes_fallidas: tuple[str, ...] = ()
    fuentes_apagadas: tuple[str, ...] = ()

    @property
    def editoriales(self) -> list[str]:
        return sorted({n.editorial for n in self.novedades if n.editorial})

    @property
    def dias(self) -> list[tuple[date, list[Novedad]]]:
        """Por día; dentro de cada uno, lo que sigues, lo demás de tu biblioteca y el resto."""
        salida: list[tuple[date, list[Novedad]]] = []
        actual = self.inicio
        while actual <= self.fin:
            del_dia = sorted((n for n in self.novedades if n.fecha == actual),
                             key=lambda n: (not n.interes, n.series_id is None))
            if del_dia:
                salida.append((actual, del_dia))
            actual += timedelta(days=1)
        return salida

    @property
    def total(self) -> int:
        return len(self.novedades)

    @property
    def interesantes(self) -> int:
        return sum(1 for n in self.novedades if n.interes)

    @property
    def propias(self) -> int:
        """Novedades que casan con una serie de la biblioteca (BL-UX16)."""
        return sum(1 for n in self.novedades if n.series_id is not None)


def lunes_de(fecha: date) -> date:
    return fecha - timedelta(days=fecha.weekday())


def semana_iso(valor: str | None, *, hoy: date | None = None) -> date:
    """Lunes de la semana pedida; sin valor o inválido, la semana de hoy."""
    hoy = hoy or date.today()
    if not valor:
        return lunes_de(hoy)
    try:
        return lunes_de(date.fromisoformat(valor))
    except (TypeError, ValueError):
        return lunes_de(hoy)


def etiqueta_dia(fecha: date) -> str:
    return f"{_DIAS[fecha.weekday()].capitalize()} {fecha.day} de {_MESES[fecha.month - 1]}"


def etiqueta_semana(inicio: date) -> str:
    fin = inicio + timedelta(days=6)
    return (f"del {inicio.day} de {_MESES[inicio.month - 1]} "
            f"al {fin.day} de {_MESES[fin.month - 1]} de {fin.year}")


def etiqueta_semana_corta(inicio: date) -> str:
    """«16–22 nov»; con el mes o el año en los dos extremos solo si cambian."""
    fin = inicio + timedelta(days=6)
    mes_inicio, mes_fin = _MESES[inicio.month - 1][:3], _MESES[fin.month - 1][:3]
    if inicio.year != fin.year:
        return (f"{inicio.day} {mes_inicio} {inicio.year} – "
                f"{fin.day} {mes_fin} {fin.year}")
    if inicio.month != fin.month:
        return f"{inicio.day} {mes_inicio} – {fin.day} {mes_fin}"
    return f"{inicio.day}–{fin.day} {mes_fin}"


def _fecha_o_nada(valor: Any) -> date | None:
    try:
        return date.fromisoformat(str(valor))
    except ValueError:
        return None


def _filas_de_series(series: list[Any]) -> tuple[dict[int, Any], dict[str, list[Any]]]:
    por_cv: dict[int, Any] = {}
    por_titulo: dict[str, list[Any]] = {}
    for fila in series:
        if fila.comic_vine_id is not None:
            por_cv.setdefault(int(fila.comic_vine_id), fila)
        norm = normalize_title(fila.title or "")
        if norm:
            por_titulo.setdefault(norm, []).append(fila)
    return por_cv, por_titulo


_RE_SUFIJO_EDICION = re.compile(
    r"^(?:#?\d|n[o]?\s*\d|vol(?:umen)?\s*\d|tomo\s*\d|book\s*\d|numero\s*\d)")
_RE_MARCADOR_EDICION = re.compile(
    r"^(?:ed|edicion|integral|de lujo|deluxe|omnibus|tomo|vol|volumen|book|numero|n)\b")


def _prefijo_valido(titulo: str, base: str) -> bool:
    """¿`titulo` es `base` + número/edición o un subtítulo con separador?

    Debe aceptar «Batman 24», «Blade Runner 2019 [Ed. Integral]» y
    «Biblioteca Conan. Conan el Bárbaro. 24», pero no «Batman Beyond 1» ni
    «Batman Universe» (mismo prefijo, serie distinta).
    """
    if not base or not titulo.lower().startswith(base.lower()):
        return False
    resto = titulo[len(base):]
    if not resto:
        return True
    if resto[0] in ".:-–—[,(":
        return True
    if not resto[0].isspace():
        return False
    norm_resto = normalize_title(resto)
    return bool(_RE_SUFIJO_EDICION.match(norm_resto)
                or _RE_MARCADOR_EDICION.match(norm_resto))


def _buscar_por_titulo(titulo: str, por_titulo: dict[str, list[Any]]) -> Any | None:
    """Casa por título exacto; si no, por prefijo + número/edición (Norma/Panini)."""
    norm = normalize_title(titulo)
    if not norm:
        return None
    exactas = por_titulo.get(norm, [])
    if len(exactas) == 1:
        return exactas[0]
    candidatas: list[Any] = []
    for filas in por_titulo.values():
        for fila in filas:
            if len(filas) == 1 and _prefijo_valido(titulo, fila.title or ""):
                candidatas.append(fila)
    if not candidatas:
        return None
    candidatas.sort(key=lambda f: len(f.title or ""), reverse=True)
    if len(candidatas) == 1:
        return candidatas[0]
    if len(candidatas[0].title or "") > len(candidatas[1].title or ""):
        return candidatas[0]
    return None


def construir_semana(
    items: list[dict[str, Any]], *, inicio: date, series: list[Any],
    wishlist_series: set[UUID], hoy: date | None = None,
    fuentes_fallidas: tuple[str, ...] = (), fuentes_apagadas: tuple[str, ...] = (),
) -> Semana:
    """Cruce puro entre lo que publica la fuente y la biblioteca local."""
    hoy = hoy or date.today()
    fin = inicio + timedelta(days=6)
    por_cv, por_titulo = _filas_de_series(series)
    novedades: list[Novedad] = []
    vistos: set[tuple] = set()
    for item in items:
        try:
            fecha = date.fromisoformat(str(item.get("cover_date")))
        except (TypeError, ValueError):
            continue
        if not (inicio <= fecha <= fin):
            continue
        volumen = item.get("volume") or {}
        volumen_id = volumen.get("id")
        titulo = str(volumen.get("name") or "").strip()
        numero = str(item.get("issue_number") or "").strip()
        fuente = str(item.get("fuente") or "Comic Vine")
        if not titulo or (not numero and fuente == "Comic Vine"):
            continue
        clave = (fuente, item.get("id"), volumen_id, numero, titulo)
        if clave in vistos:
            continue
        vistos.add(clave)
        fila = None
        if isinstance(volumen_id, int):
            fila = por_cv.get(volumen_id)
        if fila is None:
            fila = _buscar_por_titulo(titulo, por_titulo)
        series_id = fila.id if fila is not None else None
        interes = bool(
            fila is not None
            and (fila.id in wishlist_series
                 or getattr(fila, "wishlist_policy", WishlistPolicy.NONE) != WishlistPolicy.NONE)
        )
        novedades.append(Novedad(
            cv_id=int(item.get("id") or 0),
            volumen_id=volumen_id if isinstance(volumen_id, int) else None,
            serie=titulo,
            numero=numero,
            fecha=fecha,
            publicado=fecha <= hoy,
            editorial=(item.get("editorial")
                       or (getattr(fila, "publisher_name", None) if fila is not None else None)),
            url=item.get("site_detail_url"),
            interes=interes,
            series_id=series_id,
            fuente=fuente,
            tiene_portada=bool(
                series_id is not None
                and portada_cacheada(Path(get_settings().covers_cache_path), series_id)),
            venta=_fecha_o_nada(item.get("store_date")),
        ))
    novedades.sort(key=lambda n: (n.fecha, n.serie.casefold(), n.numero))
    return Semana(inicio=inicio, fin=fin, novedades=novedades,
                  fuentes_fallidas=fuentes_fallidas, fuentes_apagadas=fuentes_apagadas)


async def _items_de_la_semana(inicio: date, *, cliente=None) -> list[dict[str, Any]]:
    fin = inicio + timedelta(days=6)
    guardado = _CACHE.get(inicio)
    if guardado is not None and time.monotonic() - guardado[0] < _TTL_S:
        return guardado[1]
    if cliente is None:
        async with ComicVineClient() as cv:
            items = await cv.issues_by_cover_date(inicio.isoformat(), fin.isoformat())
    else:
        items = await cliente.issues_by_cover_date(inicio.isoformat(), fin.isoformat())
    _CACHE[inicio] = (time.monotonic(), items)
    return items


def _comic_vine_configurado(ajustes) -> bool:
    return bool(getattr(ajustes, "comicvine_enabled", False)
                and getattr(ajustes, "comicvine_api_key", ""))


def semana_en_memoria(inicio: date, *, hoy: date | None = None) -> bool:
    """¿Se puede enseñar la semana sin salir a Internet? (U44)"""
    if not novedades_es_en_memoria(hoy or date.today()):
        return False
    if not _comic_vine_configurado(get_settings()):
        return True
    guardado = _CACHE.get(inicio)
    return guardado is not None and time.monotonic() - guardado[0] < _TTL_S


async def cargar_semana(db: AsyncSession, inicio: date, *, cliente=None,
                        hoy: date | None = None) -> Semana:
    """Consulta la fuente y cruza con las series seguidas. Sin escrituras."""
    ajustes = get_settings()
    items: list[dict[str, Any]] = []
    fuente_caida = None
    fallos: list[str] = []
    cv_configurado = _comic_vine_configurado(ajustes)
    if getattr(ajustes, "comicvine_enabled", False) and not cv_configurado:
        # Encendido pero sin clave: es una fuente que falta, no «cero novedades».
        fallos.append("Comic Vine")
    if cv_configurado:
        try:
            items = await _items_de_la_semana(inicio, cliente=cliente)
        except Exception as exc:  # noqa: BLE001 — la vista sigue con las españolas
            logger.warning("novedades.fuente_fallida", error=type(exc).__name__)
            fuente_caida = exc
            fallos.append("Comic Vine")
    try:
        es = await cargar_novedades_es(hoy=hoy or date.today())
        for n in es.filas:
            items.append({
                "id": None, "issue_number": "", "cover_date": n.fecha.isoformat(),
                "store_date": None, "site_detail_url": n.url,
                "volume": {"id": None, "name": n.titulo},
                "fuente": n.fuente, "editorial": n.editorial,
            })
        fallos.extend(es.fallos)
    except Exception as exc:  # noqa: BLE001
        logger.warning("novedades.es_fallida", error=type(exc).__name__)
        fallos.append("Norma/Panini")
        if fuente_caida is None:
            fuente_caida = exc
    es_fallidas = any(f != "Comic Vine" for f in fallos)
    if not items and (fuente_caida is not None or (es_fallidas and not cv_configurado)):
        raise NovedadesError(
            f"No se pudo consultar: {', '.join(sorted(set(fallos)))}.") from fuente_caida
    if not items and not cv_configurado:
        raise NovedadesApagadaError(
            "Comic Vine está apagado o sin clave y las editoriales españolas "
            "no devolvieron novedades.")
    filas = list((await db.execute(
        select(Series.id, Series.title, Series.comic_vine_id, Series.wishlist_policy,
               Publisher.name.label("publisher_name"))
        .outerjoin(Publisher, Series.publisher_id == Publisher.id)
    )).all())
    # Un deseo puede apuntar a la serie o a un número (issue_id, series_id
    # NULL). Para «Te interesa» cuenta la serie del número, no solo series_id.
    deseos = (await db.execute(
        select(Wishlist.series_id, Issue.series_id.label("issue_series_id"))
        .outerjoin(Issue, Wishlist.issue_id == Issue.id)
        .where(Wishlist.status != WishlistStatus.RETIRADO)
    )).all()
    wishlist_series = {
        sid for fila in deseos for sid in (fila.series_id, fila.issue_series_id)
        if sid is not None
    }
    return construir_semana(
        items, inicio=inicio, series=filas, wishlist_series=wishlist_series, hoy=hoy,
        fuentes_fallidas=tuple(sorted(set(fallos))),
        fuentes_apagadas=() if getattr(ajustes, "comicvine_enabled", False) else ("Comic Vine",))


def filtrar_editorial(semana: Semana, editorial: str | None) -> Semana:
    if not editorial:
        return semana
    return replace(semana, novedades=[n for n in semana.novedades if n.editorial == editorial])


def solo_propias(semana: Semana) -> Semana:
    """Solo las novedades de series de la biblioteca (BL-UX16, D8)."""
    return replace(semana, novedades=[n for n in semana.novedades if n.series_id is not None])


def limpiar_cache() -> None:
    _CACHE.clear()
