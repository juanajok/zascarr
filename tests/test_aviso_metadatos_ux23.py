"""BL-UX23: el Inicio dice el único paso que daría sinopsis a las series, y solo si existe."""
from __future__ import annotations

import re
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from tests.test_inicio import _cola
from tests.test_tarjetas_biblioteca_ux22 import _tarjeta, _visible
from tests.test_web_dashboard import FakeSession, pagina, vista
from zascarr.services import inicio
from zascarr.services.library_adopter import EstadoAdopcion

ANCLA_FUENTES = "/ui/ajustes#ajustes-metadatos"
ANCLA_CLAVE = "/ui/ajustes#ajustes-comic-vine"


def _ajustes(**cambios) -> SimpleNamespace:
    base = {"comicvine_enabled": False, "comicvine_api_key": "", "anilist_enabled": False,
            "tebeosfera_enabled": False, "fandom_dc_enabled": False,
            "fandom_marvel_enabled": False, "prowlarr_enabled": False, "forum_enabled": False,
            "forum_username": "", "forum_url": ""}
    return SimpleNamespace(**{**base, **cambios})


def _paso(total=287, con=52, comic_vine=190, anilist=0, **ajustes):
    from zascarr.services.cobertura import elegir_paso_metadatos

    return elegir_paso_metadatos(total=total, con_sinopsis=con, comic_vine=comic_vine,
                                 anilist=anilist, ajustes=_ajustes(**ajustes))


def _bloque(paso) -> str:
    """HTML del Inicio desde las cifras hasta «Últimas actualizaciones», con ese aviso."""
    html = pagina(replace(vista(registrados=10, series=287), metadatos=paso))
    inicio_seccion = html.index('<section class="inicio-cifras"')
    return html[inicio_seccion:html.index("latest-updates", inicio_seccion)]


@pytest.mark.parametrize(("total", "con", "sale"), [
    (100, 49, True), (100, 50, False), (0, 0, False), (3, 1, True)])
def test_ux23_solo_con_menos_de_la_mitad(total, con, sale):
    assert (_paso(total, con, comic_vine=1) is not None) is sale


@pytest.mark.parametrize("ajustes", [
    {"comicvine_enabled": True, "comicvine_api_key": "x"},
    {"fandom_dc_enabled": True}, {"fandom_marvel_enabled": True}])
def test_ux23_con_la_fuente_en_marcha_no_hay_aviso(ajustes):
    assert _paso(**ajustes) is None
    # Con la de grapa en marcha, todavía puede faltar la de manga.
    assert _paso(anilist=3, **ajustes).fuente == "AniList"
    assert _paso(anilist=3, anilist_enabled=True, **ajustes) is None


def test_ux23_no_promete_sinopsis_de_tebeosfera():
    assert _paso(comic_vine=0, anilist=0) is None


def test_ux23_un_solo_paso_el_que_mas_ayuda():
    assert _paso(comic_vine=5, anilist=9).fuente == "AniList"
    assert _paso(comic_vine=9, anilist=5).fuente == "Comic Vine"
    assert _paso(comic_vine=5, anilist=5).fuente == "Comic Vine"


@pytest.mark.parametrize(("paso", "textos", "enlace"), [
    (_paso, ("52 de tus 287 series tienen sinopsis.",
             "Comic Vine puede tener la de 190 de grapa americana o británica. "
             "Necesita una clave gratuita.",
             "Si la enciendes, se le envían los títulos de tus series. "
             "ZascArr no la enciende por su cuenta.", "Elegir fuentes"), ANCLA_FUENTES),
    (lambda: _paso(comicvine_enabled=True),
     ("Comic Vine está encendida, pero le falta la clave gratuita.",
      "Al guardarla, se le envían los títulos de tus series.", "Añadir la clave"), ANCLA_CLAVE),
    (lambda: _paso(comic_vine=0, anilist=12),
     ("AniList puede tener la de 12 de manga, manhwa o manhua.",
      "ZascArr no la enciende por su cuenta.", "Elegir fuentes"), ANCLA_FUENTES),
])
def test_ux23_textos_y_destinos(paso, textos, enlace):
    bloque = _bloque(paso())
    visible = _visible(bloque)
    assert "Faltan sinopsis en tu tebeoteca" in visible
    for t in textos:
        assert t in visible
    assert f'href="{enlace}"' in bloque


@pytest.mark.parametrize(("total", "con", "frase"), [
    (287, 1, "1 de tus 287 series tiene sinopsis."),
    (287, 0, "Ninguna de tus 287 series tiene sinopsis."),
    (1, 0, "Tu serie no tiene sinopsis."),
])
def test_ux23_singular_y_ninguna(total, con, frase):
    paso = _paso(total, con, comic_vine=1)
    assert paso.texto_cifra == frase
    assert "puede tener la de una de grapa" in paso.texto_paso


def test_ux23_aviso_neutro_y_sin_boton_principal():
    bloque = _bloque(_paso())
    assert bloque.index("metrics-grid") < bloque.index("Faltan sinopsis")
    # Fuera de la columna de cifras: dentro, estiraba la losa de la tarea en escritorio.
    franja = bloque.index('<section class="aviso-metadatos inicio-ancha"')
    assert bloque.index("</section>") < franja
    aviso = bloque[bloque.index('<div class="aviso info"', franja):]
    aviso = aviso[:aviso.index("</section>")]
    assert "role=" not in aviso and "aria-live" not in aviso
    assert "primary" not in aviso and 'class="btn sm"' in aviso
    assert "Faltan sinopsis" not in _bloque(None)


@pytest.mark.asyncio
async def test_ux23_un_fallo_no_rompe_el_inicio(monkeypatch):
    monkeypatch.setattr(inicio.LibraryAdopter, "estado",
                        AsyncMock(return_value=EstadoAdopcion.HECHA))
    monkeypatch.setattr(inicio, "get_settings", _ajustes)
    calculo = AsyncMock(side_effect=RuntimeError("sin base de datos"))
    monkeypatch.setattr(inicio.cobertura, "aviso_metadatos", calculo)
    v = await inicio.cargar_inicio(FakeSession(_cola(archivos=3)))
    calculo.assert_awaited_once()
    assert v.metadatos is None and v.registrados.total == 3


def test_ux23_en_curso_sin_cero_por_ciento():
    sin_terminar = _visible(_tarjeta(0, 100, 1))
    assert "En curso · 0 de 100 terminados" in sin_terminar and "% leído" not in sin_terminar
    assert re.search(r"En curso · 12% leído · 3 de 25 terminados", _visible(_tarjeta(3, 25, 1)))
