"""¿El nombre de una descarga es, sin duda, lo que pide un deseo? (BL-CICLO1, R3).

Función pura, sin BD ni red. El ciclo automático solo envía lo que pasa esta regla; ante la duda,
elige la persona.
Especificación: `docs/design/especificacion-BL-CICLO1.md`.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from zascarr.core.matcher import normalize_title
from zascarr.core.volumen import volumen_para_la_guarda
from zascarr.utils.naming import normalize_series_name, parse_comic_filename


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
