"""BL-CAND1: el candidato encontrado, guardado sin secretos.

Un `SearchResult` se guarda en `Wishlist.candidates` como un dict plano. La clave
de Prowlarr se sustituye por un marcador y se repone al leerlo para la UI; así el
JSONB (y la API que lo devuelva) no contiene la credencial.
"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from zascarr.config import get_settings
from zascarr.services.prowlarr import SearchResult

#: Mismo marcador que usan los tokens firmados de candidato.
MARCA_CLAVE_PROWLARR = "__clave_de_prowlarr__"
MAX_CANDIDATOS = 5


def _ocultar_clave(url: str) -> str:
    clave = get_settings().prowlarr_api_key
    return url.replace(clave, MARCA_CLAVE_PROWLARR) if clave and clave in url else url


def _mostrar_clave(url: str) -> str:
    clave = get_settings().prowlarr_api_key
    if not clave or MARCA_CLAVE_PROWLARR not in url:
        return url
    return url.replace(MARCA_CLAVE_PROWLARR, clave)


def serializar_candidato(candidate: SearchResult) -> dict:
    return {
        "title": candidate.title,
        "indexer": candidate.indexer,
        "download_url": _ocultar_clave(candidate.download_url),
        "size_bytes": int(candidate.size_bytes or 0),
        "seeders": int(candidate.seeders or 0),
        "category": candidate.category or "",
        "publish_date": candidate.publish_date,
    }


def serializar_candidatos(resultados: Iterable[SearchResult]) -> list[dict]:
    """Hasta `MAX_CANDIDATOS`, sin repetir la misma URL, en el orden recibido."""
    salida: list[dict] = []
    vistos: set[tuple[str, str]] = set()
    for candidato in resultados or ():
        clave = (candidato.title, candidato.download_url)
        if clave in vistos:
            continue
        vistos.add(clave)
        salida.append(serializar_candidato(candidato))
        if len(salida) == MAX_CANDIDATOS:
            break
    return salida


def desserializar_candidato(dato: Any) -> SearchResult | None:
    if not isinstance(dato, dict):
        return None
    try:
        return SearchResult(
            title=str(dato["title"]),
            indexer=str(dato["indexer"]),
            download_url=_mostrar_clave(str(dato["download_url"])),
            size_bytes=int(dato.get("size_bytes") or 0),
            seeders=int(dato.get("seeders") or 0),
            category=str(dato.get("category") or ""),
            publish_date=(str(dato["publish_date"]) if dato.get("publish_date") else None),
        )
    except (KeyError, TypeError, ValueError):
        return None
