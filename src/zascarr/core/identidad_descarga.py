"""¿Una descarga es, sin duda, lo que pide un deseo?

`dictaminar` (BL-IDENT1) es la **única** puerta de identidad: la usan el envío automático
(`es_seguro`), «Buscar ahora», el seguimiento y «Los que haya ahora». `acredita_el_numero`
(BL-INT9) añade las restricciones propias de la creación del número al importar.

Puro, sin BD ni red. Ante la duda, elige la persona. Especificaciones:
`docs/design/especificacion-BL-IDENT1.md`, `especificacion-BL-CICLO1.md` y
`especificacion-BL-INT9.md`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING

from zascarr.core.anio_de_carpeta import empieza_despues
from zascarr.core.matcher import normalize_title
from zascarr.core.volumen import VOLUMEN, volumen_contradice, volumen_para_la_guarda
from zascarr.models import ComicTradition, SeriesKind
from zascarr.utils.naming import es_titulo_de_anual, normalize_series_name, parse_comic_filename

if TYPE_CHECKING:
    from zascarr.core.importer_triage import ComicInfo


class MotivoIdentidad(StrEnum):
    """Por qué un archivo no es, sin duda, el deseado. El orden es el de §4.2.1."""

    OTRA_SERIE = "otra_serie"
    PAQUETE = "paquete"
    ESPECIAL = "especial"
    ANUAL = "anual"
    TOMO = "tomo"
    RECOPILATORIO = "recopilatorio"
    SIN_NUMERO = "sin_numero"
    NO_ENTERO = "no_entero"
    SUBTITULO = "subtitulo"
    VOLUMEN = "volumen"
    OTRO_NUMERO = "otro_numero"
    ELIGE_PERSONA = "elige_persona"


@dataclass(frozen=True)
class Dictamen:
    """Resultado de la identidad de un nombre contra un deseo."""
    coincide: bool
    motivo: MotivoIdentidad | None
    #: Número entero que declara el nombre, aunque el veredicto sea negativo.
    numero: int | None = None


@dataclass(frozen=True)
class ObjetivoDeDeseo:
    """Lo que pide un deseo, con los datos de su serie."""
    titulo: str
    #: Alias locales confirmados a mano (B13) y los importados activos, con
    #: `normalize_title`. Se usan para aceptar resultados (identidad).
    alias: frozenset[str] = frozenset()
    #: BL-ALIAS1: patrones activos que además se consultan en las fuentes, con
    #: tope y en orden (locales primero). Vacío si el deseo trae `search_query`.
    alias_consulta: tuple[str, ...] = ()
    volumen: int | None = None
    #: Obra autoconclusiva: no tiene numeración que comprobar.
    unica: bool = False
    #: La grapa pedida; `None` si se pide la serie entera.
    numero: int | None = None
    #: Se pide un número que no es una grapa entera (anual, 1.5, sin número): nada es seguro.
    elige_persona: bool = False
    #: BL-IDENT1: la tradición de la serie. Sin ella, `Tnn` no es un número.
    tradition: ComicTradition | None = None
    #: BL-IDENT1: la serie es regular, anual, especial u obra única.
    kind: SeriesKind = SeriesKind.REGULAR
    #: BL-IDIOMA1: idioma que se quiere descargar (ISO corto); None = no filtra.
    language: str | None = None


#: Marcadores de recopilatorio que el parser no marca como edición («3 en 1»).
_RECOPILATORIO = re.compile(
    r"\b(?:\d+\s*en\s*1|integral|omnibus|omnigold|deluxe|colecci[oó]n|collection|pack)\b",
    re.IGNORECASE,
)
#: `Astérix T01`: en el BD europeo el tomo es el número; en el resto, es un tomo.
_TNN = re.compile(r"\bT(\d{2,3})\b", re.IGNORECASE)
_SERIE_ANUAL = re.compile(r"\s+(?:annual|anual)\s*$", re.IGNORECASE)


def _numero_declarado(leido) -> int | None:
    texto = (leido.issue_number or "").strip()
    return int(texto) if texto.isdigit() else None


def _objetivo_es_anual(objetivo: ObjetivoDeDeseo) -> bool:
    if objetivo.kind == SeriesKind.ANNUAL:
        return True
    for texto in (objetivo.titulo, *objetivo.alias):
        if {"annual", "anual"} & set(normalize_title(texto or "").split()):
            return True
    return False


def _coincide_serie(leido, objetivo: ObjetivoDeDeseo) -> bool:
    """Serie/título o alias. Un anual también casa por su serie madre.

    Así un `Batman Annual 01` pedido para «Batman» llega al motivo `ANUAL` y no se
    confunde con una serie ajena. El archivo anual sigue sin valer para una serie regular.
    """
    serie = normalize_series_name(leido.series or "")
    if not serie:
        return False
    if serie == normalize_series_name(objetivo.titulo or ""):
        return True
    if normalize_title(leido.series or "") in objetivo.alias:
        return True
    if leido.is_annual:
        base = normalize_series_name(_SERIE_ANUAL.sub("", leido.series or ""))
        return bool(base) and base == normalize_series_name(objetivo.titulo or "")
    return False


def _dictaminar(leido, nombre: str, objetivo: ObjetivoDeDeseo) -> Dictamen:
    """Orden de §4.2.1 de BL-IDENT1. El primer paso que aplica manda."""
    numero = _numero_declarado(leido)
    if objetivo.elige_persona:
        return Dictamen(False, MotivoIdentidad.ELIGE_PERSONA, numero)
    if not _coincide_serie(leido, objetivo):
        return Dictamen(False, MotivoIdentidad.OTRA_SERIE, numero)
    if leido.is_pack:
        return Dictamen(False, MotivoIdentidad.PAQUETE, numero)
    if leido.is_special:
        return Dictamen(False, MotivoIdentidad.ESPECIAL, numero)
    if leido.is_annual and not _objetivo_es_anual(objetivo):
        return Dictamen(False, MotivoIdentidad.ANUAL, numero)
    if _TNN.search(nombre or "") and objetivo.tradition != ComicTradition.FRANCO_BELGIAN:
        return Dictamen(False, MotivoIdentidad.TOMO, numero)

    texto = (leido.issue_number or "").strip()
    if objetivo.unica and objetivo.numero is None:
        # BL-CICLO1: la obra única mantiene su trato; una edición integral de la
        # propia obra vale, pero otro número no.
        if leido.subtitulo:
            return Dictamen(False, MotivoIdentidad.SUBTITULO, numero)
        if texto in ("", "1"):
            return Dictamen(True, None, numero)
        return Dictamen(False, MotivoIdentidad.OTRO_NUMERO, numero)

    if leido.edition_kind is not None:
        return Dictamen(False, MotivoIdentidad.TOMO, numero)
    if _RECOPILATORIO.search(nombre or ""):
        return Dictamen(False, MotivoIdentidad.RECOPILATORIO, numero)
    if not texto:
        return Dictamen(False, MotivoIdentidad.SIN_NUMERO, numero)
    if not texto.isdigit():
        return Dictamen(False, MotivoIdentidad.NO_ENTERO, numero)
    if leido.subtitulo:
        return Dictamen(False, MotivoIdentidad.SUBTITULO, numero)

    volumen = volumen_para_la_guarda(Path(nombre), objetivo.titulo, leido.volume)
    if None not in (objetivo.volumen, volumen) and volumen != objetivo.volumen:
        return Dictamen(False, MotivoIdentidad.VOLUMEN, numero)
    if objetivo.numero is not None and int(texto) != objetivo.numero:
        return Dictamen(False, MotivoIdentidad.OTRO_NUMERO, numero)
    return Dictamen(True, None, numero)


def dictaminar(nombre: str, objetivo: ObjetivoDeDeseo) -> Dictamen:
    """La identidad del archivo contra el deseo (pura y cerrada)."""
    return _dictaminar(parse_comic_filename(nombre or ""), nombre or "", objetivo)


def es_seguro(nombre: str, objetivo: ObjetivoDeDeseo) -> bool:
    """Fachada booleana histórica: `dictaminar` decide, una sola vez."""
    return dictaminar(nombre, objetivo).coincide


def acredita_el_numero(ruta: Path, objetivo: ObjetivoDeDeseo, comienzo: int | None,
                       ci: ComicInfo | None) -> bool:
    """BL-INT9 (R3, R4 y R6): además de seguro de enviar, nada impide crear el número pedido."""
    if not es_seguro(ruta.name, objetivo):
        return False
    leido = parse_comic_filename(ruta.name, carpeta=ruta.parent.name)
    if leido.is_annual or es_titulo_de_anual(objetivo.titulo):
        return False
    # Un volumen que no se puede comparar tampoco vale: podría ser otra edición.
    carpeta = next(filter(None, map(VOLUMEN.search, reversed(ruta.parts[:-1]))), None)
    declarados = (leido.volume, int(carpeta.group(1)) if carpeta else None)
    if any(v is not None and volumen_contradice(v, objetivo.volumen, comienzo) is not False
           for v in declarados):
        return False
    if empieza_despues(objetivo.titulo, comienzo, leido.year):
        return False
    return ci is None or not _contradice(ci, objetivo, comienzo)


def _contradice(ci: ComicInfo, objetivo: ObjetivoDeDeseo, comienzo: int | None) -> bool:
    """R6: `ComicInfo.xml` dice expresamente algo distinto de lo pedido. Lo que calla no cuenta."""
    if ci.series and normalize_title(ci.series) not in {
            normalize_title(objetivo.titulo), *objetivo.alias}:
        return True
    if ci.number and (ci.number.strip().lstrip("0") or "0") != str(objetivo.numero):
        return True
    if (ci.volume or 0) > 0 and volumen_contradice(ci.volume, objetivo.volumen, comienzo):
        return True
    return empieza_despues(objetivo.titulo, comienzo, ci.year)
