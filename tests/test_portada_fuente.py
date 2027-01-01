"""BL-PORT9: portada de un número en la fuente de una candidata y lectura del número del archivo."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from zascarr.services import portada_fuente


def _settings(**kw):
    base = dict(
        comicvine_enabled=True, comicvine_api_key="clave",
        fandom_dc_enabled=False, fandom_marvel_enabled=False,
    )
    base.update(kw)
    return SimpleNamespace(**base)


class _CV:
    def __init__(self, issue):
        self.issue = issue
        self.llamadas = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_exc):
        return None

    async def find_issue(self, volume_id, numero):
        self.llamadas.append((volume_id, numero))
        if isinstance(self.issue, Exception):
            raise self.issue
        return self.issue


class _Fandom:
    def __init__(self, host, issue):
        self.host = host
        self.issue = issue
        self.llamadas = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_exc):
        return None

    async def get_issue(self, page_title):
        self.llamadas.append(page_title)
        if isinstance(self.issue, Exception):
            raise self.issue
        return self.issue


def test_solo_comic_vine_y_fandom_ofrecen_portada_de_numero():
    assert {
        "comic_vine", "fandom_dc", "fandom_marvel"} == portada_fuente.FUENTES_CON_PORTADA_DE_NUMERO


def test_fuentes_activas_solo_cuentan_las_configuradas():
    assert portada_fuente.fuentes_activas_con_portada_de_numero(_settings()) == {"comic_vine"}
    assert portada_fuente.fuentes_activas_con_portada_de_numero(
        _settings(fandom_dc_enabled=True, comicvine_enabled=False)
    ) == {"fandom_dc"}
    assert portada_fuente.fuentes_activas_con_portada_de_numero(
        _settings(comicvine_enabled=False)
    ) == set()


@pytest.mark.asyncio
async def test_comic_vine_sin_clave_no_se_consulta(monkeypatch):
    def _no_debe_llamarse(*_a, **_k):
        raise AssertionError("sin clave no se crea el cliente")

    monkeypatch.setattr(portada_fuente, "ComicVineClient", _no_debe_llamarse)
    resultado = await portada_fuente.portada_de_numero_en_fuente(
        "comic_vine", "4050", "12", settings=_settings(comicvine_api_key=""))
    assert resultado.estado is portada_fuente.EstadoPortadaNumero.SIN_CONFIGURAR


@pytest.mark.asyncio
async def test_fuente_no_soportada_no_se_consulta(monkeypatch):
    def _no_debe_llamarse(*_a, **_k):
        raise AssertionError("AniList no da portada de número")

    monkeypatch.setattr(portada_fuente, "ComicVineClient", _no_debe_llamarse)
    monkeypatch.setattr(portada_fuente, "FandomClient", _no_debe_llamarse)
    resultado = await portada_fuente.portada_de_numero_en_fuente(
        "anilist", "5", "12", settings=_settings())
    assert resultado.estado is portada_fuente.EstadoPortadaNumero.NO_SOPORTADA


@pytest.mark.asyncio
async def test_fuente_apagada_no_se_consulta(monkeypatch):
    def _no_debe_llamarse(*_a, **_k):
        raise AssertionError("la fuente está apagada")

    monkeypatch.setattr(portada_fuente, "ComicVineClient", _no_debe_llamarse)
    resultado = await portada_fuente.portada_de_numero_en_fuente(
        "comic_vine", "4050", "12", settings=_settings(comicvine_enabled=False))
    assert resultado.estado is portada_fuente.EstadoPortadaNumero.APAGADA


@pytest.mark.asyncio
async def test_comic_vine_pide_el_numero_y_devuelve_la_portada(monkeypatch):
    fake = _CV(SimpleNamespace(image_url="https://comicvine.gamespot.com/a.jpg"))
    monkeypatch.setattr(portada_fuente, "ComicVineClient", lambda: fake)

    resultado = await portada_fuente.portada_de_numero_en_fuente(
        "comic_vine", "4050", "12", settings=_settings())

    assert resultado.estado is portada_fuente.EstadoPortadaNumero.OK
    assert resultado.url == "https://comicvine.gamespot.com/a.jpg"
    assert fake.llamadas == [(4050, "12")]


@pytest.mark.asyncio
async def test_fandom_pide_la_pagina_del_numero(monkeypatch):
    fake = _Fandom("dc.fandom.com", SimpleNamespace(cover_url="https://static.wikia.nocookie.net/a.jpg"))
    monkeypatch.setattr(portada_fuente, "FandomClient", lambda host: fake)

    resultado = await portada_fuente.portada_de_numero_en_fuente(
        "fandom_dc", "Flash_Vol_1", "12", settings=_settings(fandom_dc_enabled=True))

    assert resultado.estado is portada_fuente.EstadoPortadaNumero.OK
    assert resultado.url == "https://static.wikia.nocookie.net/a.jpg"
    assert fake.host == "dc.fandom.com" and fake.llamadas == ["Flash_Vol_1 12"]


@pytest.mark.asyncio
async def test_con_comic_vine_vacio_distingue_numero_y_portada(monkeypatch):
    monkeypatch.setattr(portada_fuente, "ComicVineClient", lambda: _CV(None))
    sin_numero = await portada_fuente.portada_de_numero_en_fuente(
        "comic_vine", "4050", "12", settings=_settings())
    assert sin_numero.estado is portada_fuente.EstadoPortadaNumero.SIN_NUMERO

    monkeypatch.setattr(
        portada_fuente, "ComicVineClient", lambda: _CV(SimpleNamespace(image_url=None)))
    sin_portada = await portada_fuente.portada_de_numero_en_fuente(
        "comic_vine", "4050", "12", settings=_settings())
    assert sin_portada.estado is portada_fuente.EstadoPortadaNumero.SIN_PORTADA


@pytest.mark.asyncio
async def test_cortesia_y_error_no_se_convierten_en_sin_portada(monkeypatch):
    from zascarr.utils.cortesia import CortesiaEnEspera

    def _espera():
        raise CortesiaEnEspera("comic_vine", "comicvine.gamespot.com", 3.5)

    monkeypatch.setattr(portada_fuente, "ComicVineClient", _espera)
    resultado = await portada_fuente.portada_de_numero_en_fuente(
        "comic_vine", "4050", "12", settings=_settings())
    assert resultado.estado is portada_fuente.EstadoPortadaNumero.CORTESIA
    assert resultado.espera_s == 3.5

    def _revienta():
        raise RuntimeError("fallo de la fuente")

    monkeypatch.setattr(portada_fuente, "ComicVineClient", _revienta)
    resultado = await portada_fuente.portada_de_numero_en_fuente(
        "comic_vine", "4050", "12", settings=_settings())
    assert resultado.estado is portada_fuente.EstadoPortadaNumero.ERROR


@pytest.mark.asyncio
async def test_numero_del_archivo_usa_la_misma_lectura_que_bl_alfa1():
    from zascarr.services.vinculacion_previa import numero_del_archivo_pendiente

    dice = SimpleNamespace(file_name="Flash 12.cbz", issue_id=None, review_dismissed=False)
    assert numero_del_archivo_pendiente(dice) == ("12", False)
    sin_numero = SimpleNamespace(file_name="Flash.cbz", issue_id=None, review_dismissed=False)
    assert numero_del_archivo_pendiente(sin_numero) == (None, False)
