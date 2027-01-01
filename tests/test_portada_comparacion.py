"""BL-PORT9: huella perceptual y comparación positiva de portadas."""
from __future__ import annotations

import io
from types import SimpleNamespace

import pytest
from PIL import Image, ImageOps

from zascarr.services import portada_comparacion
from zascarr.utils.cover import ruta_portada_descubrir
from zascarr.utils.portada_hash import (
    UMBRAL_COINCIDENCIA,
    coinciden_las_portadas,
    distancia,
    huella_perceptual,
)

URL = "https://comicvine.gamespot.com/portada.jpg"


def _jpeg(ancho: int = 120, alto: int = 180, invertir: bool = False) -> bytes:
    gradiente = Image.linear_gradient("L").rotate(90, expand=True).resize((ancho, alto))
    if invertir:
        gradiente = ImageOps.invert(gradiente)
    imagen = Image.merge("RGB", (gradiente, gradiente, gradiente))
    buf = io.BytesIO()
    imagen.save(buf, "JPEG")
    return buf.getvalue()


def test_el_umbral_acreditado_es_el_de_la_medicion():
    assert UMBRAL_COINCIDENCIA == 11


def test_la_huella_aguanta_cambiar_escala_y_recomprimir():
    assert huella_perceptual(_jpeg()) == huella_perceptual(_jpeg(ancho=40, alto=60))


def test_la_huella_distingue_imagenes_distintas():
    assert distancia(huella_perceptual(_jpeg()), huella_perceptual(_jpeg(invertir=True))) > 11


def test_coinciden_solo_cuando_las_dos_se_pueden_leer():
    assert coinciden_las_portadas(_jpeg(), _jpeg()) is True
    assert coinciden_las_portadas(_jpeg(), _jpeg(invertir=True)) is False
    assert coinciden_las_portadas(b"no es una imagen", _jpeg()) is None


@pytest.mark.asyncio
async def test_comparar_portada_con_numero_guarda_la_fuente_en_la_cache(tmp_path, monkeypatch):
    ajustes = SimpleNamespace(covers_cache_path=tmp_path / "covers")
    local = tmp_path / "local.jpg"
    local.write_bytes(_jpeg())
    guardada = ruta_portada_descubrir(URL, ajustes)

    async def _descargar(url, destino, **_kw):
        assert url == URL
        assert destino == guardada
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(_jpeg())
        return True

    monkeypatch.setattr(portada_comparacion, "fetch_and_cache_cover", _descargar)

    assert await portada_comparacion.comparar_portada_con_numero(
        local, URL, settings=ajustes) is True
    assert guardada.is_file()


@pytest.mark.asyncio
async def test_comparar_portada_con_numero_no_afirma_coincidencia_si_son_distintas(
        tmp_path, monkeypatch):
    ajustes = SimpleNamespace(covers_cache_path=tmp_path / "covers")
    local = tmp_path / "local.jpg"
    local.write_bytes(_jpeg())

    async def _descargar(_url, destino, **_kw):
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(_jpeg(invertir=True))
        return True

    monkeypatch.setattr(portada_comparacion, "fetch_and_cache_cover", _descargar)

    assert await portada_comparacion.comparar_portada_con_numero(
        local, URL, settings=ajustes) is False


@pytest.mark.asyncio
async def test_comparar_portada_con_numero_reutiliza_la_portada_cacheada(
        tmp_path, monkeypatch):
    ajustes = SimpleNamespace(covers_cache_path=tmp_path / "covers")
    local = tmp_path / "local.jpg"
    local.write_bytes(_jpeg())
    guardada = ruta_portada_descubrir(URL, ajustes)
    guardada.parent.mkdir(parents=True, exist_ok=True)
    guardada.write_bytes(_jpeg())

    async def _no_descargar(*_a, **_k):
        raise AssertionError("la portada ya está en caché")

    monkeypatch.setattr(portada_comparacion, "fetch_and_cache_cover", _no_descargar)

    assert await portada_comparacion.comparar_portada_con_numero(
        local, URL, settings=ajustes) is True


@pytest.mark.asyncio
async def test_comparar_portada_con_numero_devuelve_none_si_falta_la_fuente(
        tmp_path, monkeypatch):
    ajustes = SimpleNamespace(covers_cache_path=tmp_path / "covers")
    local = tmp_path / "local.jpg"
    local.write_bytes(_jpeg())

    async def _descargar(_url, _destino, **_kw):
        return False

    monkeypatch.setattr(portada_comparacion, "fetch_and_cache_cover", _descargar)

    assert await portada_comparacion.comparar_portada_con_numero(
        local, URL, settings=ajustes) is None
