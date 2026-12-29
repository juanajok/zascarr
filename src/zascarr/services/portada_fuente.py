"""BL-PORT9: portada de un número concreto en la fuente de una candidata.

La búsqueda del asistente devuelve **series**; su portada no sirve para decidir un número de esa
serie. Este módulo consulta a la fuente de la candidata la portada del número leído del archivo,
solo en las fuentes cuyos clientes actuales la ofrecen (Comic Vine y Fandom). No toca la base, no
crea series ni vincula nada, y no descarga la imagen: devuelve la URL para que el proxy validado de
portadas la sirva y la cachee.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from zascarr.config import get_settings
from zascarr.services.comic_vine import ComicVineClient
from zascarr.services.fandom import FUENTES, FandomClient, FandomMaxLagError
from zascarr.utils.cortesia import CortesiaEnEspera, FuenteApagada


class EstadoPortadaNumero(StrEnum):
    """Resultado de consultar la portada del número en una fuente."""

    OK = "ok"
    SIN_NUMERO = "sin_numero"
    SIN_PORTADA = "sin_portada"
    NO_SOPORTADA = "no_soportada"
    APAGADA = "apagada"
    SIN_CONFIGURAR = "sin_configurar"
    CORTESIA = "cortesia"
    ERROR = "error"


@dataclass(frozen=True)
class ResultadoPortadaNumero:
    estado: EstadoPortadaNumero
    url: str | None = None
    espera_s: float | None = None


#: Fuentes cuyo cliente actual puede pedir la portada de un número. Tebeosfera no expone portada
#: en `TebeosferaNumero`; AniList no tiene portada de capítulo; GCD no da portada en búsqueda;
#: Metron y Open Library trabajan a nivel de serie/obra.
FUENTES_CON_PORTADA_DE_NUMERO = frozenset({"comic_vine", "fandom_dc", "fandom_marvel"})


def estado_fuente_para_portada(fuente: str, settings=None) -> EstadoPortadaNumero | None:
    """Estado que impide consultar la fuente, o `None` si está lista. Sin red."""
    if fuente not in FUENTES_CON_PORTADA_DE_NUMERO:
        return EstadoPortadaNumero.NO_SOPORTADA
    settings = settings or get_settings()
    if fuente == "comic_vine":
        if not getattr(settings, "comicvine_enabled", False):
            return EstadoPortadaNumero.APAGADA
        if not getattr(settings, "comicvine_api_key", ""):
            return EstadoPortadaNumero.SIN_CONFIGURAR
    elif fuente == "fandom_dc":
        if not getattr(settings, "fandom_dc_enabled", False):
            return EstadoPortadaNumero.APAGADA
    elif fuente == "fandom_marvel" and not getattr(settings, "fandom_marvel_enabled", False):
        return EstadoPortadaNumero.APAGADA
    return None


def fuentes_activas_con_portada_de_numero(settings=None) -> set[str]:
    """Las fuentes que pueden comparar una portada de número con la configuración vigente."""
    settings = settings or get_settings()
    return {
        fuente for fuente in FUENTES_CON_PORTADA_DE_NUMERO
        if estado_fuente_para_portada(fuente, settings) is None
    }


async def portada_de_numero_en_fuente(
    fuente: str, id_externo: str, numero: str, *, settings=None,
) -> ResultadoPortadaNumero:
    """Pide a la fuente la portada del número del archivo, solo con su cliente y su cortesía.

    Devuelve la URL sin descargarla; la descarga y la lista blanca de host las aplica el proxy de
    portadas de descubrimiento. Un fallo de la fuente no se convierte en «no se parece»: se
    devuelve un estado propio.
    """
    settings = settings or get_settings()
    estado = estado_fuente_para_portada(fuente, settings)
    if estado is not None:
        return ResultadoPortadaNumero(estado)
    try:
        if fuente == "comic_vine":
            try:
                volume_id = int(id_externo)
            except (TypeError, ValueError):
                return ResultadoPortadaNumero(EstadoPortadaNumero.ERROR)
            async with ComicVineClient() as client:
                issue = await client.find_issue(volume_id, numero)
            if issue is None:
                return ResultadoPortadaNumero(EstadoPortadaNumero.SIN_NUMERO)
            if not issue.image_url:
                return ResultadoPortadaNumero(EstadoPortadaNumero.SIN_PORTADA)
            return ResultadoPortadaNumero(EstadoPortadaNumero.OK, issue.image_url)

        host = FUENTES[fuente]
        # La página del número se construye igual que en el enriquecedor: página de la serie,
        # un espacio y el número.
        page_title = f"{id_externo} {numero}"
        async with FandomClient(host) as client:
            issue = await client.get_issue(page_title)
        if issue is None:
            return ResultadoPortadaNumero(EstadoPortadaNumero.SIN_NUMERO)
        if not issue.cover_url:
            return ResultadoPortadaNumero(EstadoPortadaNumero.SIN_PORTADA)
        return ResultadoPortadaNumero(EstadoPortadaNumero.OK, issue.cover_url)
    except CortesiaEnEspera as exc:
        return ResultadoPortadaNumero(EstadoPortadaNumero.CORTESIA,
                                      espera_s=exc.espera_estimada_s)
    except FandomMaxLagError as exc:
        return ResultadoPortadaNumero(EstadoPortadaNumero.CORTESIA,
                                      espera_s=exc.retry_after_s)
    except FuenteApagada:
        return ResultadoPortadaNumero(EstadoPortadaNumero.APAGADA)
    except Exception:
        return ResultadoPortadaNumero(EstadoPortadaNumero.ERROR)
