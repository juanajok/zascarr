"""¿Una descarga es, sin duda, lo que pide un deseo?

Puro, sin BD ni red. `es_seguro` (BL-CICLO1, R3) decide si el ciclo automático la envía;
`acredita_el_numero` (BL-INT9), si al llegar puede crear el número. Ante la duda, elige la persona.
Especificaciones: `docs/design/especificacion-BL-CICLO1.md` y `especificacion-BL-INT9.md`.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from zascarr.core.anio_de_carpeta import empieza_despues
from zascarr.core.matcher import normalize_title
from zascarr.core.volumen import VOLUMEN, volumen_contradice, volumen_para_la_guarda
from zascarr.utils.naming import es_titulo_de_anual, normalize_series_name, parse_comic_filename

if TYPE_CHECKING:
    from zascarr.core.importer_triage import ComicInfo


@dataclass(frozen=True)
class ObjetivoDeDeseo:
    """Lo que pide un deseo, con los datos de su serie."""
    titulo: str
    #: Alias locales confirmados a mano (B13), con `normalize_title`.
    alias: frozenset[str] = frozenset()
    volumen: int | None = None
    #: Obra autoconclusiva: no tiene numeración que comprobar.
    unica: bool = False
    #: La grapa pedida; `None` si se pide la serie entera.
    numero: int | None = None
    #: Se pide un número que no es una grapa entera (anual, 1.5, sin número): nada es seguro.
    elige_persona: bool = False


def es_seguro(nombre: str, objetivo: ObjetivoDeDeseo) -> bool:
    """Falla cerrado: sin serie con la que comparar, no hay nada seguro."""
    if objetivo.elige_persona:
        return False
    leido = parse_comic_filename(nombre)
    serie = normalize_series_name(leido.series or "")
    if not serie:
        return False
    if (serie != normalize_series_name(objetivo.titulo or "")
            and normalize_title(leido.series) not in objetivo.alias):
        return False
    if leido.is_pack or leido.is_special or leido.subtitulo:
        return False
    # La serie leída conserva «Annual»/«Anual»: si es igual a la pedida, se piden los anuales.
    if leido.is_annual and not {"annual", "anual"} & set(serie.split()):
        return False
    numero = (leido.issue_number or "").strip()
    if objetivo.unica and objetivo.numero is None:
        return numero in ("", "1")
    if leido.edition_kind is not None:
        return False
    # La misma lectura que el matcher (BL-MATCH1): un año («v2016») no es un volumen.
    volumen = volumen_para_la_guarda(Path(nombre), objetivo.titulo, leido.volume)
    if None not in (objetivo.volumen, volumen) and volumen != objetivo.volumen:
        return False
    return numero.isdigit() and objetivo.numero in (None, int(numero))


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
    """R6: `ComicInfo.xml` dice de forma expresa algo distinto de lo pedido. Lo que calla no cuenta."""
    if ci.series and normalize_title(ci.series) not in {
            normalize_title(objetivo.titulo), *objetivo.alias}:
        return True
    if ci.number and (ci.number.strip().lstrip("0") or "0") != str(objetivo.numero):
        return True
    if (ci.volume or 0) > 0 and volumen_contradice(ci.volume, objetivo.volumen, comienzo):
        return True
    return empieza_despues(objetivo.titulo, comienzo, ci.year)
