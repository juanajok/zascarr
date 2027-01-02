"""Cliente Prowlarr REST API."""
from __future__ import annotations

import asyncio
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
import structlog

from zascarr.config import get_settings

logger = structlog.get_logger()

#: Categorías de Prowlarr que interesan a ZascArr (cómic/libros). Viven aquí
#: para que el job de seguimiento no tenga que importar el orquestador.
COMIC_CATEGORIES = [7030, 7020]

#: BL-PROW1: indexadores por petición. Prowlarr no contesta hasta que acaban todos los de una
#: petición, así que uno lento solo retrasa a los de su grupo.
INDEXADORES_POR_PETICION = 4


def prowlarr_indexers_seleccionados(settings) -> list[int]:
    """IDs elegidos en Ajustes; lista vacía = todos los indexers de Prowlarr."""
    crudo = getattr(settings, "prowlarr_indexer_ids", "") or ""
    ids: list[int] = []
    for trozo in crudo.replace(";", ",").split(","):
        trozo = trozo.strip()
        if trozo.isdigit() and int(trozo) > 0 and int(trozo) not in ids:
            ids.append(int(trozo))
    return ids


@dataclass(frozen=True)
class IndexerProwlarr:
    id: int
    name: str
    enabled: bool
    categories: list[str]
    supports_rss: bool = True
    #: BL-PROW1: Prowlarr lo ha apartado un tiempo porque falla.
    en_pausa: bool = False

    @property
    def relevantes(self) -> list[str]:
        """Solo las categorías que importan para este selector (cómic/libros).

        Prowlarr devuelve listas enormes y localizadas («TV, ANIME, PC, AUDIO, …»);
        pintarlas enteras convierte la tarjeta en un muro de texto.
        """
        claves = ("comic", "cómic", "book", "libro")
        vistas: list[str] = []
        for categoria in self.categories:
            texto = str(categoria).casefold()
            if any(clave in texto for clave in claves) and categoria not in vistas:
                vistas.append(categoria)
        return vistas

    @property
    def tiene_categorias_relevantes(self) -> bool:
        return bool(self.relevantes)


@dataclass
class SearchResult:
    title: str
    indexer: str
    download_url: str
    size_bytes: int
    seeders: int
    category: str
    publish_date: str | None = None


def _url_de_descarga(item: dict) -> str:
    """URL que puede consumir un cliente: torrent/http, magnet o eD2K.

    Prowlarr deja `downloadUrl` a null en indexers que solo publican magnet (TPB,
    Knaben): el enlace real viaja en `guid` (magnet) o en `magnetUrl` (proxy HTTP).
    Antes se enviaba la cadena vacía a Transmission; el candidato era inservible.
    """
    descarga = item.get("downloadUrl")
    if isinstance(descarga, str) and descarga.strip().startswith(
            ("http://", "https://", "magnet:", "ed2k://")):
        return descarga.strip()
    guid = item.get("guid")
    if isinstance(guid, str) and guid.strip().startswith(("magnet:", "ed2k://")):
        return guid.strip()
    magnet = item.get("magnetUrl")
    if isinstance(magnet, str) and magnet.strip().startswith(
            ("http://", "https://", "magnet:", "ed2k://")):
        return magnet.strip()
    return ""


def _resultado_de(item: dict) -> SearchResult | None:
    """Una fila de la búsqueda; los campos que faltan quedan vacíos. `None` si no es un torrent."""
    if str(item.get("protocol") or "torrent").lower() != "torrent":
        return None
    categorias = item.get("categories") or [{}]
    return SearchResult(
        title=item.get("title") or "",
        indexer=item.get("indexer") or "",
        download_url=_url_de_descarga(item),
        size_bytes=_entero(item.get("size")),
        seeders=_entero(item.get("seeders")),
        category=str(categorias[0].get("name") or ""),
        publish_date=item.get("publishDate"),
    )


def _ids_en_pausa(data: object, ahora: datetime) -> set[int]:
    """Indexadores con `disabledTill` en el futuro; lo que no se entiende no cuenta."""
    ids: set[int] = set()
    for fila in data if isinstance(data, list) else []:
        try:
            hasta = datetime.fromisoformat(fila["disabledTill"])
            if (hasta if hasta.tzinfo else hasta.replace(tzinfo=UTC)) > ahora:
                ids.add(int(fila["indexerId"]))
        except (KeyError, TypeError, ValueError):
            continue
    return ids


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _url_de_item(item: ET.Element) -> str:
    """URL de descarga del RSS, con prioridad a la directa.

    El orden importa: el `guid` suele ser el magnet original y el `link`/`enclosure`
    el proxy de descarga de Prowlarr (mismo criterio que `_url_de_descarga` en la
    búsqueda JSON).
    """
    candidatos: dict[str, str] = {}
    for hijo in item:
        nombre = _local(hijo.tag)
        if nombre == "enclosure" and "enclosure" not in candidatos:
            candidatos["enclosure"] = hijo.get("url") or ""
        elif nombre == "link" and "link" not in candidatos:
            candidatos["link"] = hijo.text or ""
        elif nombre == "guid" and "guid" not in candidatos:
            candidatos["guid"] = hijo.text or ""
        elif nombre == "attr" and (hijo.get("name") or "").lower() == "magneturl":
            candidatos.setdefault("magneturl", hijo.get("value") or "")
    for clave in ("enclosure", "link", "magneturl", "guid"):
        limpio = (candidatos.get(clave) or "").strip()
        if limpio.startswith(("http://", "https://", "magnet:", "ed2k://")):
            return limpio
    return ""


def _entero(valor, defecto: int = 0) -> int:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return defecto


def _resultados_de_rss(xml_texto: str | bytes) -> list[SearchResult]:
    """Parseo mínimo del RSS Torznab de Prowlarr (sin resolver entidades)."""
    try:
        raiz = ET.fromstring(xml_texto)  # noqa: S314
    except ET.ParseError:
        logger.warning("prowlarr.rss_xml_invalido")
        return []
    resultados: list[SearchResult] = []
    for item in (e for e in raiz.iter() if _local(e.tag) == "item"):
        titulo = ""
        fecha = None
        tamano = 0
        seeders = 0
        categoria = ""
        indexer = ""
        for hijo in item:
            nombre = _local(hijo.tag)
            texto = (hijo.text or "").strip()
            if nombre == "title" and not titulo:
                titulo = texto
            elif nombre in ("pubdate", "published", "updated", "date") and fecha is None:
                fecha = texto
            elif nombre == "size":
                tamano = _entero(texto, tamano)
            elif nombre == "category" and not categoria:
                categoria = texto
            elif nombre == "prowlarrindexer":
                indexer = texto
            elif nombre == "attr":
                clave = (hijo.get("name") or "").lower()
                if clave == "seeders":
                    seeders = _entero(hijo.get("value"), seeders)
                elif clave == "size" and not tamano:
                    tamano = _entero(hijo.get("value"), tamano)
                elif clave == "category" and not categoria:
                    categoria = (hijo.get("value") or "").strip()
        url = _url_de_item(item)
        if not titulo or not url:
            continue
        resultados.append(SearchResult(
            title=titulo, indexer=indexer or "Prowlarr", download_url=url,
            size_bytes=tamano, seeders=seeders, category=categoria,
            publish_date=fecha or None,
        ))
    return resultados


class ProwlarrClient:
    def __init__(self, transporte: httpx.AsyncBaseTransport | None = None):
        s = get_settings()
        self._base = s.prowlarr_url
        self._api_key = s.prowlarr_api_key
        self._transporte = transporte

    async def search(self, query: str, categories: list[int] | None = None,
                     indexer_ids: list[int] | None = None) -> list[SearchResult]:
        if not self._api_key:
            logger.warning("prowlarr.no_api_key")
            return []
        params: dict = {"query": query, "type": "search"}
        if categories:
            params["categories"] = categories
        ids = list(indexer_ids or ())
        # Lista repetida (`indexerIds=1&indexerIds=2`): el modelo List<int> de Prowlarr
        # la enlaza así. Vacío = todos los indexers activos, en una sola petición.
        grupos = [{**params, "indexerIds": ids[i:i + INDEXADORES_POR_PETICION]}
                  for i in range(0, len(ids), INDEXADORES_POR_PETICION)] or [params]
        async with httpx.AsyncClient(timeout=30.0, transport=self._transporte) as client:
            respuestas = await asyncio.gather(
                *(self._buscar_grupo(client, grupo) for grupo in grupos), return_exceptions=True)
        for respuesta in respuestas:
            if isinstance(respuesta, BaseException) and not isinstance(respuesta, Exception):
                raise respuesta  # cancelación: no es un fallo de la fuente
        fallos = [r for r in respuestas if isinstance(r, Exception)]
        if len(fallos) == len(grupos):
            raise fallos[0]
        if fallos:
            # BL-PROW1: un indexador lento o roto no deja sin resultados a los demás.
            logger.warning("prowlarr.indexadores_sin_respuesta", grupos=len(fallos),
                           de=len(grupos), errores=sorted({type(f).__name__ for f in fallos}))
        results = [resultado for respuesta in respuestas if not isinstance(respuesta, Exception)
                   for item in respuesta if (resultado := _resultado_de(item)) is not None]
        results.sort(key=lambda r: r.seeders, reverse=True)
        return results

    async def _buscar_grupo(self, client: httpx.AsyncClient, params: dict) -> list[dict]:
        r = await client.get(f"{self._base}/api/v1/search", params=params,
                             headers={"X-Api-Key": self._api_key})
        r.raise_for_status()
        return r.json()

    async def ids_en_pausa(self) -> set[int]:
        """Los que Prowlarr ha apartado por fallar; vacío si no se puede saber."""
        try:
            async with httpx.AsyncClient(timeout=5.0, transport=self._transporte) as client:
                r = await client.get(f"{self._base}/api/v1/indexerstatus",
                                     headers={"X-Api-Key": self._api_key})
                r.raise_for_status()
                return _ids_en_pausa(r.json(), datetime.now(UTC))
        except Exception as exc:  # noqa: BLE001 — es un aviso: nunca impide elegir indexadores
            logger.info("prowlarr.estado_no_disponible", error=type(exc).__name__)
            return set()

    async def recent(self, indexer_id: int, limit: int = 100) -> list[SearchResult]:
        """Novedades de un indexador concreto vía su RSS Torznab.

        Prowlarr identifica una búsqueda sin `query` como RSS. No hay endpoint
        agregado; se consulta un indexador por petición y se rota fuera de aquí.
        """
        if not self._api_key:
            logger.warning("prowlarr.no_api_key")
            return []
        url = f"{self._base.rstrip('/')}/{int(indexer_id)}/api"
        params = {"t": "search", "apikey": self._api_key, "limit": int(limit)}
        async with httpx.AsyncClient(timeout=60.0, transport=self._transporte) as client:
            r = await client.get(url, params=params)
            r.raise_for_status()
            contenido = r.content
        return _resultados_de_rss(contenido)

    async def list_indexers(self) -> list[IndexerProwlarr]:
        """Indexers que Prowlarr conoce, para elegir cuáles usa ZascArr."""
        if not self._api_key:
            raise ValueError("Falta la API key de Prowlarr")
        async with httpx.AsyncClient(timeout=15.0, transport=self._transporte) as client:
            r = await client.get(f"{self._base}/api/v1/indexer", headers={
                "X-Api-Key": self._api_key, "Accept": "application/json"})
            r.raise_for_status()
            data = r.json()
        if not isinstance(data, list):
            raise ValueError("respuesta inválida de Prowlarr")
        en_pausa = await self.ids_en_pausa()
        indexers: list[IndexerProwlarr] = []
        for item in data:
            if not isinstance(item, dict) or "id" not in item:
                continue
            categorias = []
            capacidades = item.get("capabilities") or {}
            for cat in capacidades.get("categories") or []:
                if isinstance(cat, dict) and cat.get("name"):
                    categorias.append(str(cat["name"]))
            indexers.append(IndexerProwlarr(
                id=int(item["id"]), name=str(item.get("name") or f"Indexer {item['id']}"),
                enabled=bool(item.get("enable", True)), categories=categorias,
                supports_rss=bool(item.get("supportsRss", False)),
                en_pausa=int(item["id"]) in en_pausa))
        # Los que declaran cómic/libros primero: son los útiles para ZascArr.
        indexers.sort(key=lambda i: (
            not i.tiene_categorias_relevantes, not i.enabled, i.name.casefold()))
        return indexers
