"""Cliente Transmission JSON-RPC."""
import asyncio

import httpx
import structlog

from zascarr.config import get_settings
from zascarr.services.compartidos import carpeta_para_transmission, dentro_de
from zascarr.services.enlace_torrent import EnlaceNoSirveError, abrir_enlace

logger = structlog.get_logger()

#: BL-CICLO2: lo que pueden durar, todas juntas, las preguntas sobre la carpeta.
PLAZO_PREGUNTAS_S = 10.0

#: BL-ENVIO1: lo que contesta Transmission (3.x y 4.x) si el problema es el enlace o el torrent.
_RECHAZOS_DEL_ENLACE = (
    "couldn't fetch torrent", "gotmetadatafromurl", "invalid or corrupt torrent",
    "unrecognized info")


def _culpa_del_enlace(resultado: object) -> bool:
    texto = str(resultado or "").casefold()
    return any(frase in texto for frase in _RECHAZOS_DEL_ENLACE)


class TransmissionClient:
    def __init__(self, url: str | None = None, auth: tuple[str, str] | None = None):
        """Sin `url`, lo guardado; con ella, lo que se está probando en Ajustes."""
        s = get_settings()
        if url is None:
            url = s.transmission_url
            auth = ((s.transmission_username, s.transmission_password)
                    if s.transmission_username else None)
        self._rpc_url = f"{url}/transmission/rpc"
        self._auth = auth
        self._session_id = ""
        self._transporte_enlaces: httpx.AsyncBaseTransport | None = None  # solo en pruebas

    async def _rpc(self, method: str, arguments: dict | None = None,
                   *, timeout: float = 30.0) -> dict:
        payload = {"method": method}
        if arguments:
            payload["arguments"] = arguments
        async with httpx.AsyncClient(timeout=timeout) as client:
            for _ in range(2):
                headers = {}
                if self._session_id:
                    headers["X-Transmission-Session-Id"] = self._session_id
                r = await client.post(self._rpc_url, json=payload, auth=self._auth, headers=headers)
                if r.status_code == 409:
                    self._session_id = r.headers.get("X-Transmission-Session-Id", "")
                    continue
                r.raise_for_status()
                return r.json()
        return {"result": "error", "arguments": {}}

    async def _existe(self, carpeta: str) -> bool | None:
        """¿Existe para Transmission? `None` si no se puede saber."""
        try:
            data = await self._rpc("free-space", {"path": carpeta}, timeout=5.0)
            libre = data["arguments"]["size-bytes"]
        except Exception:  # noqa: BLE001 — preguntar nunca puede impedir un envío
            return None
        if isinstance(libre, bool) or not isinstance(libre, (int, float)):
            return None
        return libre >= 0

    async def carpeta_sirve(self, carpeta: str) -> bool | None:
        """Existe, o es una subcarpeta de la de descargas: esa la crea Transmission."""
        existe = await self._existe(carpeta)
        if existe is not False:
            return existe
        s = get_settings()
        for raiz in (getattr(s, "host_downloads_dir", ""), getattr(s, "downloads_path", None)):
            resto = dentro_de(carpeta, raiz)
            if resto is not None and resto.parts:
                return await self._existe(str(raiz))
        return False

    async def elegir_carpeta(self, configurada: str) -> tuple[str | None, bool | None]:
        """BL-CICLO2: a qué carpeta se envía y si sirve (`None`: no se ha podido comprobar)."""
        traducida = carpeta_para_transmission(configurada, get_settings())
        try:
            async with asyncio.timeout(PLAZO_PREGUNTAS_S):
                for carpeta in dict.fromkeys((traducida, configurada)):
                    sirve = await self.carpeta_sirve(carpeta)
                    if sirve is None:
                        return traducida, None
                    if sirve:
                        return carpeta, True
        except TimeoutError:
            return traducida, None
        return None, False

    async def add_torrent(self, url: str, download_dir: str | None = None) -> dict | None:
        """Envía la descarga. `None` si Transmission no la acepta; si lo que falla es el enlace o la
        fuente que lo sirve, `EnvioFallidoError` (BL-ENVIO1)."""
        enlace = await abrir_enlace(url, transporte=self._transporte_enlaces)
        s = get_settings()
        configurada = str(download_dir or s.transmission_download_dir or "")
        # BL-CICLO2: Transmission acepta una carpeta que no existe y falla al terminar, con
        # todo descargado en la temporal. Por eso se comprueba antes de enviar.
        carpeta, sirve = await self.elegir_carpeta(configurada) if configurada else (None, None)
        if sirve is False:
            logger.warning("transmission.download_dir_invalido", resultado="no existe")
        contenido = ({"metainfo": enlace.metainfo} if enlace.metainfo
                     else {"filename": enlace.url})
        envio = {**contenido, "paused": False}
        data = await self._rpc(
            "torrent-add", {**envio, "download-dir": carpeta} if carpeta else envio)
        agregado = data.get("arguments", {}) or {}
        added = agregado.get("torrent-added") or agregado.get("torrent-duplicate")
        if added:
            logger.info("transmission.added", name=added.get("name", ""))
            return added

        # Un «torrent-add» que no devuelve torrent-added ni duplicate es un
        # fallo que antes se perdía en silencio (2026-11-16): se reintenta con la
        # carpeta por defecto de Transmission, que el importador también ve a
        # través del montaje de descargas, en vez de dejar el deseo colgado.
        if carpeta and not _culpa_del_enlace(data.get("result")):
            logger.warning("transmission.download_dir_invalido",
                           resultado=str(data.get("result"))[:80])
            data = await self._rpc("torrent-add", envio)
            agregado = data.get("arguments", {}) or {}
            added = (agregado.get("torrent-added")
                     or agregado.get("torrent-duplicate"))
            if added:
                logger.info("transmission.added_carpeta_por_defecto",
                            name=added.get("name", ""))
                return added
        logger.warning("transmission.add_failed",
                       resultado=str(data.get("result"))[:80],
                       claves=sorted(agregado.keys())[:10])
        if _culpa_del_enlace(data.get("result")):
            raise EnlaceNoSirveError("rechazado_por_transmission")
        return None

    async def list_torrents(self) -> list[dict]:
        """Todos los torrents con su carpeta y sus archivos (#488: guardián de compartidos).

        No filtra por completados ni por carpeta: un archivo de la biblioteca puede estar en
        cualquier torrent que Transmission conozca (incluido uno aún descargando o sembrando).
        """
        data = await self._rpc(
            "torrent-get",
            {
                "fields": [
                    "id",
                    "name",
                    "hashString",
                    "percentDone",
                    "downloadDir",
                    "totalSize",
                    "files",
                ]
            },
        )
        return list(data.get("arguments", {}).get("torrents", []))

    async def list_completed(self, download_dir: str | None = None) -> list[dict]:
        s = get_settings()
        target = download_dir or s.transmission_download_dir
        return [t for t in await self.list_torrents()
                if t.get("percentDone", 0) == 1 and target in t.get("downloadDir", "")]

    async def remove_torrent(self, torrent_id: int, delete_data: bool = False) -> bool:
        data = await self._rpc(
            "torrent-remove", {"ids": [torrent_id], "delete-local-data": delete_data}
        )
        return data.get("result") == "success"

    async def get_session_stats(self) -> dict:
        data = await self._rpc("session-stats")
        return data.get("arguments", {})
