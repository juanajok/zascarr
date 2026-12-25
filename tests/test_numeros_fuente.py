"""BL-NUM1: la lista de números de una serie en Comic Vine: qué se pide y qué se guarda."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from zascarr.services import comic_vine as modulo_cv
from zascarr.services.comic_vine import ComicVineClient
from zascarr.services.enricher import EnrichmentReport, EnrichmentService
from zascarr.utils.cortesia import CortesiaEnEspera
from zascarr.utils.peticiones import CuerpoDemasiadoGrande, ErrorDePeticion


def _serie(**kw):
    base = dict(id="s1", title="Flashpoint", comic_vine_id=39997, total_issues=6,
                metadata_source="comic_vine", metadata_={"alta": 1}, locked_fields=[])
    return SimpleNamespace(**{**base, **kw})


def _bd(*series):
    resultado = SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: list(series)),
                                all=lambda: [])
    return SimpleNamespace(execute=AsyncMock(return_value=resultado), flush=AsyncMock())


def _cliente(**kw):
    return SimpleNamespace(get_volume_issue_numbers=AsyncMock(**kw))


async def _paso(cliente, *series):
    await EnrichmentService(db=_bd(*series))._actualizar_numeros_cv(cliente, 20, EnrichmentReport())


def _api(monkeypatch, numeros, *, total=None, ids=None):
    """API falsa que sirve `numeros` en páginas de 100 y anota lo que se le pide."""
    pedidos = []
    filas = [{"id": (ids or range(len(numeros)))[i], "issue_number": n}
             for i, n in enumerate(numeros)]

    async def pedir(_cliente, _metodo, url, *, datos, **_kw):
        pedidos.append((url, datos))
        desde = datos["offset"]
        return httpx.Response(200, json={
            "error": "OK", "status_code": 1, "results": filas[desde:desde + 100],
            "number_of_total_results": len(filas) if total is None else total})

    monkeypatch.setattr(modulo_cv, "pedir_con_cortesia", pedir)
    return pedidos


async def _pedir(volumen=796):
    cliente = ComicVineClient()
    cliente._api_key = "clave"
    async with cliente:
        return await cliente.get_volume_issue_numbers(volumen)


# ── Criterio 1: pedir la lista entera ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_pide_todas_las_paginas(monkeypatch):
    numeros = [str(n) for n in range(250)]
    pedidos = _api(monkeypatch, numeros)
    assert await _pedir() == numeros
    assert [d["offset"] for _, d in pedidos] == [0, 100, 200]
    url, datos = pedidos[0]
    assert url.endswith("/issues/") and datos["filter"] == "volume:796"
    assert datos["field_list"] == "id,issue_number" and datos["limit"] == 100


@pytest.mark.asyncio
async def test_una_lista_incompleta_no_vale(monkeypatch):
    _api(monkeypatch, ["1", "2"], total=3)
    assert await _pedir() is None
    _api(monkeypatch, ["1", "2", "2"], ids=[7, 8, 8])      # la misma entrada en dos páginas
    assert await _pedir() is None
    _api(monkeypatch, [])
    assert await _pedir() is None


@pytest.mark.asyncio
async def test_no_pasa_de_veinte_paginas(monkeypatch):
    pedidos = _api(monkeypatch, ["1"] * 100, total=2001)
    assert await _pedir() is None
    assert len(pedidos) == 1                                 # con la primera ya se sabe


@pytest.mark.asyncio
async def test_un_error_de_la_api_no_es_una_lista_vacia(monkeypatch):
    monkeypatch.setattr(modulo_cv, "pedir_con_cortesia", AsyncMock(return_value=httpx.Response(
        200, json={"error": "Rate limit exceeded", "status_code": 107, "results": []})))
    with pytest.raises(ErrorDePeticion):
        await _pedir()


# ── Criterios 3, 4 y 5: qué se guarda ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_guarda_enteros_ordenados_y_los_otros_aparte():
    serie = _serie()
    raros = ["½", "1000000", "2", "002", " 0 ", "²", None, "", "x\x00" + "y" * 40]
    await _paso(_cliente(return_value=raros), serie)
    entrada = serie.metadata_["numeros_fuente"]
    assert entrada["volumen"] == 39997
    assert entrada["numeros"] == [0, 2, 1000000]
    assert entrada["otros"] == ["½", "²", "x" + "y" * 19]
    assert entrada["fecha"] == entrada["ultimo_intento"]
    assert serie.metadata_["alta"] == 1


@pytest.mark.asyncio
async def test_los_otros_no_pasan_de_cincuenta():
    serie = _serie()
    await _paso(_cliente(return_value=["1"] + [f"{n}a" for n in range(80)]), serie)
    assert len(serie.metadata_["numeros_fuente"]["otros"]) == 50


@pytest.mark.asyncio
async def test_pone_al_dia_un_total_viejo():
    menos, mas = _serie(), _serie(id="s2", comic_vine_id=160511, total_issues=25)
    cliente = _cliente(side_effect=[list("12345"), [str(n) for n in range(1, 28)]])
    await _paso(cliente, menos, mas)
    pedidos = [c.args for c in cliente.get_volume_issue_numbers.await_args_list]
    assert pedidos == [(39997,), (160511,)]
    assert (menos.total_issues, mas.total_issues) == (5, 27)


@pytest.mark.asyncio
@pytest.mark.parametrize("respuesta", [None, [], ["½"]])
async def test_lista_vacia_no_cambia_nada_y_anota(respuesta):
    previa = {"volumen": 39997, "numeros": [1, 2], "otros": [], "fecha": "a", "ultimo_intento": "a"}
    nueva, con_lista = _serie(), _serie(id="s2", metadata_={"numeros_fuente": previa})
    await _paso(_cliente(return_value=respuesta), nueva, con_lista)
    assert nueva.total_issues == con_lista.total_issues == 6
    assert "numeros" not in nueva.metadata_["numeros_fuente"]
    assert nueva.metadata_["numeros_fuente"]["volumen"] == 39997
    despues = con_lista.metadata_["numeros_fuente"]
    assert despues["numeros"] == [1, 2] and despues["fecha"] == "a"
    assert despues["ultimo_intento"] != "a"


@pytest.mark.asyncio
async def test_un_intento_fallido_con_otro_volumen_no_conserva_la_lista_ajena():
    previa = {"volumen": 1, "numeros": [1, 2], "fecha": "a", "ultimo_intento": "a"}
    serie = _serie(metadata_={"numeros_fuente": previa})
    await _paso(_cliente(return_value=None), serie)
    entrada = serie.metadata_["numeros_fuente"]
    assert entrada["volumen"] == 39997 and "numeros" not in entrada


@pytest.mark.asyncio
@pytest.mark.parametrize("fallo", [
    ErrorDePeticion("x"), httpx.ConnectError("x"), RuntimeError("x"),
    CortesiaEnEspera.__new__(CortesiaEnEspera)])
async def test_un_fallo_corta_el_ciclo_sin_anotar(fallo):
    primera, segunda = _serie(), _serie(id="s2")
    cliente = _cliente(side_effect=fallo)
    await _paso(cliente, primera, segunda)
    assert cliente.get_volume_issue_numbers.await_count == 1
    assert primera.metadata_ == segunda.metadata_ == {"alta": 1}


@pytest.mark.asyncio
async def test_una_respuesta_demasiado_grande_no_bloquea_las_demas():
    enorme, normal = _serie(), _serie(id="s2")
    await _paso(_cliente(side_effect=[
        CuerpoDemasiadoGrande.__new__(CuerpoDemasiadoGrande), ["1", "2"]]), enorme, normal)
    assert enorme.metadata_["numeros_fuente"]["ultimo_intento"] and enorme.total_issues == 6
    assert normal.total_issues == 2


@pytest.mark.asyncio
async def test_sin_cliente_no_toca_la_bd():
    bd = _bd(_serie())
    await EnrichmentService(db=bd)._actualizar_numeros_cv(None, 20, EnrichmentReport())
    bd.execute.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(("clave", "llega"), [("", False), ("  ", False), ("k", True)])
async def test_sin_clave_el_ciclo_no_lo_llama(monkeypatch, clave, llega):
    cliente = AsyncMock()
    servicio = EnrichmentService(db=_bd(), cv_client=cliente)
    monkeypatch.setattr("zascarr.services.enricher.get_settings", lambda: SimpleNamespace(
        comicvine_enabled=True, comicvine_api_key=clave, anilist_enabled=False,
        tebeosfera_enabled=False))
    orden = []
    sinopsis = AsyncMock(side_effect=lambda *a: orden.append("sinopsis"))
    paso = AsyncMock(side_effect=lambda *a: orden.append("numeros"))
    monkeypatch.setattr(servicio, "_rellenar_sinopsis_cv", sinopsis)
    monkeypatch.setattr(servicio, "_actualizar_numeros_cv", paso)
    for otra in ("_cliente_gcd", "_cliente_metron", "_cliente_open_library"):
        monkeypatch.setattr(servicio, otra, AsyncMock(return_value=None))
    await servicio.enrich_pending(limit=20)
    assert paso.await_args.args[0] is (cliente if llega else None)
    assert orden == ["sinopsis", "numeros"]
