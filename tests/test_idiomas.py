"""BL-IDIOMA1: lo que un release declara y lo que no se puede suponer."""
from __future__ import annotations

from zascarr.services.idiomas import (
    etiqueta_idioma,
    idioma_canonico,
    idioma_declarado,
)


def test_lee_el_idioma_declarado_en_grupos():
    assert idioma_declarado("Batman 012 [ESP].cbz") == "es"
    assert idioma_declarado("Batman 012 [Spanish].cbz") == "es"
    assert idioma_declarado("Batman 012 (Français).cbz") == "fr"
    assert idioma_declarado("Batman 012 {English}.cbz") == "en"
    assert idioma_declarado("Batman 012 [Castellano] [CBR].cbz") == "es"


def test_no_confunde_creditos_extensiones_anios_ni_subtitulos():
    assert idioma_declarado("Absolute Batman 17 [HenryKabuto CRG].cbz") is None
    assert idioma_declarado("Batman 012 [CBR].cbz") is None
    assert idioma_declarado("Batman 012 (2016).cbz") is None
    assert idioma_declarado("Batman 012 [VOSE].cbz") is None
    assert idioma_declarado("Batman 012 [Sub Esp].cbz") is None


def test_dos_idiomas_distintos_no_deciden():
    assert idioma_declarado("Batman 012 [ESP] [ENG].cbz") is None


def test_canonico_y_etiqueta():
    assert idioma_canonico("Spanish") == "es"
    assert idioma_canonico("es-ES") == "es"
    assert idioma_canonico("nada") is None
    assert etiqueta_idioma("es") == "Español"
    assert etiqueta_idioma(None) is None
