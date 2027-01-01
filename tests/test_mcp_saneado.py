"""BL-IA11 §5: lo que BL-IA10 dejó pendiente en el saneado."""
from __future__ import annotations

import pytest

from zascarr.services.ia_saneado import sanear_campo


def s(texto):
    return sanear_campo(texto, 160, frozenset())


@pytest.mark.parametrize("texto,queda", [
    ("Zorvak nas.local", "Zorvak"), ("nas.local.cbz", ".cbz"), ("en NAS.LAN hoy", "en hoy"),
    ("disco.casa.lan", None), ("pi.home.arpa", None), ("srv.internal:8000 x", ":8000 x"),
    ("Zorvak 192_168_1_10", "Zorvak"), ("192-168-1-10.cbz", ".cbz"), ("172_16_0_4", None),
    ("x 10_0_0_7 y", "x y")])
def test_nombres_de_equipo_e_ip_con_guiones(texto, queda):
    assert s(texto) == queda


def test_nombre_de_equipo_en_ancho_completo_se_omite():
    assert s("Zorvak ｎａｓ．ｌｏｃａｌ") is None


@pytest.mark.parametrize("texto", [
    "../x", "ver ../x", "..\\x", "en \\servidor", "«\\nas»", "a/../b", "\\\\servidor"])
def test_rutas_relativas_y_unc_se_omiten(texto):
    assert s(texto) is None


@pytest.mark.parametrize("texto", [
    "The.Long.Way.Home.01.cbz", "Batman.Local.Hero.01.cbz", "Números 10-11-12-13", "1/2",
    "Batman / Superman", "¿Y si...?", "Local", "Home", "Tintín 1930-1931", "10-11-12-13",
    "192-168", "Mortadelo 172-173-174-175"])
def test_titulos_corrientes_no_cambian(texto):
    assert s(texto) == texto
