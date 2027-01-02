"""BL-AMULE1: aMule responde 200 aunque ignore el enlace; se comprueba que esté en su lista."""
from __future__ import annotations

from unittest.mock import AsyncMock

import httpx
import pytest

from zascarr.services import amule as modulo
from zascarr.services.amule import AMuleClient
from zascarr.services.enlace_torrent import EnlaceNoSirveError
from zascarr.services.orchestrator import (
    MOTIVO_ENLACE_NO_SIRVE,
    DownloadBackend,
    Orchestrator,
)
from zascarr.services.prowlarr import SearchResult

HASH = "0123456789ABCDEF0123456789ABCDEF"
ENLACE = f"ed2k://|file|Prueba%20001.cbz|1234|{HASH}|/"


def pagina(*hashes: str) -> str:
    filas = "".join(f'<input type="checkbox" name="{h}" >' for h in hashes)
    return f"<script>function formCommandSubmit(command)</script>{filas}"


@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setattr(modulo, "ESPERA_CONFIRMACION_S", 0, raising=False)
    c = AMuleClient()
    c._post = AsyncMock(return_value="")
    c.paginas = {"dload": [pagina()], "shared": [pagina()]}

    async def leer(ruta):
        cola = c.paginas["dload" if "dload" in ruta else "shared"]
        actual = cola.pop(0) if len(cola) > 1 else cola[0]
        if isinstance(actual, Exception):
            raise actual
        return actual

    c._get = AsyncMock(side_effect=leer)
    return c


@pytest.mark.asyncio
@pytest.mark.parametrize("lista", ["dload", "shared"])
async def test_se_da_por_enviado_si_aparece(cliente, lista):
    cliente.paginas[lista] = [pagina("f" * 32, HASH.lower())]
    assert await cliente.add_ed2k_link(ENLACE) is True
    cliente._post.assert_awaited_once()
    assert cliente._get.await_count >= 1


@pytest.mark.asyncio
async def test_se_espera_un_momento_a_que_aparezca(cliente):
    cliente.paginas["dload"] = [pagina(), pagina(HASH)]
    assert await cliente.add_ed2k_link(ENLACE) is True
    assert cliente._get.await_count == 3


@pytest.mark.asyncio
async def test_si_no_aparece_el_enlace_no_sirve(cliente):
    cliente.paginas["dload"] = [pagina("f" * 32)]
    with pytest.raises(EnlaceNoSirveError):
        await cliente.add_ed2k_link(ENLACE)


@pytest.mark.asyncio
@pytest.mark.parametrize("enlace", [
    "ed2k://|file|a.cbz|1234|ABC|/", f"ed2k://|file|a.cbz|cero|{HASH}|/", "ed2k://|server|x|1|/"])
async def test_un_enlace_mal_formado_no_llega_a_amule(cliente, enlace):
    with pytest.raises(EnlaceNoSirveError):
        await cliente.add_ed2k_link(enlace)
    cliente._post.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("respuesta", ["<html>otra plantilla</html>", httpx.ReadTimeout("x")])
async def test_una_plantilla_desconocida_se_da_por_buena(cliente, respuesta):
    cliente.paginas = {"dload": [respuesta], "shared": [respuesta]}
    assert await cliente.add_ed2k_link(ENLACE) is True
    assert cliente._get.await_count >= 1


@pytest.mark.asyncio
async def test_el_ciclo_prueba_el_siguiente(cliente):
    orq = Orchestrator(db=None)
    cliente.login = AsyncMock(return_value=True)
    orq._amule = cliente
    candidato = SearchResult("Prueba 001.cbz", "forum:crg", ENLACE, 1234, 0, "comics")
    assert await orq._send(DownloadBackend.AMULE, candidato) is None
    assert orq._motivo_de_envio(DownloadBackend.AMULE) == MOTIVO_ENLACE_NO_SIRVE
