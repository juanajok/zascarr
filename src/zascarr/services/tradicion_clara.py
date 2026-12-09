# ruff: noqa: E501
"""BL-UX3 R2: cuándo una tradición está «clara» y puede llegar preseleccionada (visible y cambiable).

Función pura. Contrato: `docs/design/especificacion-BL-UX3.md`. Una tradición clara nunca se oculta: la vista previa dice de
dónde sale y deja cambiarla. Si no está clara, la persona la elige, como siempre."""
from __future__ import annotations

from dataclasses import dataclass

_EXPLICITA = "explicita"


@dataclass(frozen=True)
class TradicionClara:
    valor: str
    motivo: str          # «fuente» | «carpeta» | «ambas»


def tradicion_clara(sugerida: str | None, procedencia: str | None, de_la_carpeta: list[str]) -> TradicionClara | None:
    """La tradición que se puede aplicar sin preguntar, o `None` si hay que elegirla."""
    if sugerida and procedencia == _EXPLICITA:
        if not de_la_carpeta:
            return TradicionClara(sugerida, "fuente")
        if sugerida in de_la_carpeta:
            return TradicionClara(sugerida, "ambas" if len(de_la_carpeta) == 1 else "fuente")
        return None                                   # la carpeta contradice a la fuente
    if len(de_la_carpeta) == 1:
        return TradicionClara(de_la_carpeta[0], "carpeta")
    return None
