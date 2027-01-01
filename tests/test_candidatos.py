"""BL-CAND1: candidatos guardados en el deseo (puro, sin BD)."""
from __future__ import annotations

from unittest.mock import patch

from zascarr.services.candidatos import (
    MAX_CANDIDATOS,
    desserializar_candidato,
    serializar_candidato,
    serializar_candidatos,
)
from zascarr.services.prowlarr import SearchResult


def _r(titulo: str, url: str = "magnet:?xt=urn:btih:abc", indexer: str = "test") -> SearchResult:
    return SearchResult(titulo, indexer, url, 123, 7, "comics", "2026-12-28")


def test_ida_y_vuelta_conserva_los_campos():
    original = _r("Batman 012.cbz", "magnet:?xt=urn:btih:abc")

    copia = desserializar_candidato(serializar_candidato(original))

    assert copia == original


def test_guarda_como_maximo_cinco_sin_repetir_urls():
    resultados = [_r(f"Batman {n:03d}.cbz", f"magnet:?xt=urn:btih:{n}") for n in range(8)]
    resultados.append(resultados[0])

    guardados = serializar_candidatos(resultados)

    assert len(guardados) == MAX_CANDIDATOS == 5
    assert [g["title"] for g in guardados] == [
        "Batman 000.cbz", "Batman 001.cbz", "Batman 002.cbz", "Batman 003.cbz", "Batman 004.cbz"]


def test_la_clave_de_prowlarr_no_se_guarda():
    with patch("zascarr.services.candidatos.get_settings") as ajustes:
        ajustes.return_value.prowlarr_api_key = "clave-secreta"
        dato = serializar_candidato(_r("Batman 012.cbz", "http://prowlarr:9696/1?apikey=clave-secreta"))

    assert "clave-secreta" not in str(dato)
    with patch("zascarr.services.candidatos.get_settings") as ajustes:
        ajustes.return_value.prowlarr_api_key = "clave-secreta"
        copia = desserializar_candidato(dato)
    assert copia.download_url.endswith("apikey=clave-secreta")


def test_un_dato_roto_no_revienta():
    assert desserializar_candidato({"title": "x"}) is None
    assert desserializar_candidato("no-es-un-dict") is None
