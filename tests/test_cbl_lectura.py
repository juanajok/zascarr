"""BL-BIB6 §2.2: lectura segura de un CBL XML."""
from __future__ import annotations

import pytest

from tests._cbl import cbl, libro
from zascarr.core.cbl import (
    MAX_BYTES,
    CblDemasiadoGrandeError,
    CblDemasiadosNumerosError,
    CblIlegibleError,
    CblNoAdmitidoError,
    CblVacioError,
    leer_cbl,
)


def test_leer_cbl_lee_nombre_y_entradas_en_orden():
    """CA-1."""
    lista = leer_cbl(cbl(libro("Aquaman", "40", 1962, 1968, 2050, 137570),
                         libro("  Mera \t ", "23.1"), nombre="Evento &amp; más"))
    assert lista.nombre == "Evento & más"
    primera, segunda = lista.entradas
    assert (primera.posicion, primera.serie, primera.numero) == (1, "Aquaman", "40")
    assert (primera.volumen, primera.anio) == (1962, 1968)
    assert (primera.cv_serie, primera.cv_numero, primera.valida) == (2050, 137570, True)
    assert (segunda.posicion, segunda.serie, segunda.numero, segunda.volumen) == (
        2, "Mera", "23.1", None)


@pytest.mark.parametrize("dtd", [
    b'<!DOCTYPE ReadingList [<!ENTITY x SYSTEM "file:///etc/passwd">]>',
    b'<!DOCTYPE ReadingList SYSTEM "http://127.0.0.1:9/x.dtd">',
])
def test_leer_cbl_rechaza_doctype_y_entidad_externa(dtd):
    """CA-9, R-2."""
    datos = (b'<?xml version="1.0"?>' + dtd
             + b"<ReadingList><Books><Book Series='a' Number='1'/></Books></ReadingList>")
    with pytest.raises(CblNoAdmitidoError):
        leer_cbl(datos)


def test_leer_cbl_no_expande_entidades_anidadas():
    """CA-9."""
    entidades = '<!ENTITY a "aaaaaaaaaa">' + "".join(
        f'<!ENTITY {n} "{("&" + v + ";") * 10}">'
        for v, n in zip("abcdefgh", "bcdefghi", strict=True))
    datos = (f'<?xml version="1.0"?><!DOCTYPE ReadingList [{entidades}]>'
             "<ReadingList><Name>&i;</Name></ReadingList>").encode()
    with pytest.raises(CblNoAdmitidoError):
        leer_cbl(datos)


def test_leer_cbl_rechaza_doctype_en_utf16():
    """CA-9: la comprobación no depende de buscar bytes."""
    datos = ('<?xml version="1.0" encoding="utf-16"?><!DOCTYPE ReadingList [<!ENTITY x "y">]>'
             "<ReadingList><Name>&x;</Name></ReadingList>").encode("utf-16")
    with pytest.raises(CblNoAdmitidoError):
        leer_cbl(datos)


def test_leer_cbl_corta_al_pasar_de_2000_entradas():
    """CA-10, R-3: corta al llegar a la 2.001; la basura de después ni se lee."""
    cuerpo = "<Book Series='a' Number='1'/>" * 2001
    with pytest.raises(CblDemasiadosNumerosError):
        leer_cbl(f"<ReadingList><Books>{cuerpo}<<<basura".encode())
    justo = "<Book Series='a' Number='1'/>" * 2000
    assert len(leer_cbl(f"<ReadingList><Books>{justo}</Books></ReadingList>".encode()
                        ).entradas) == 2000


def test_leer_cbl_corta_a_mas_de_8_niveles():
    """CA-10."""
    with pytest.raises(CblIlegibleError):
        leer_cbl(("<ReadingList>" + "<a>" * 8 + "<<<basura").encode())


@pytest.mark.parametrize("datos", [b"no es xml", b"<ComicInfo/>", b"<ReadingList><Books>",
                                   b"\x00\x01\x02",
                                   b'<?xml version="1.0" encoding="no-existe"?><ReadingList/>'])
def test_leer_cbl_rechaza_otra_raiz_y_no_xml(datos):
    """CA-11."""
    with pytest.raises(CblIlegibleError):
        leer_cbl(datos)


def test_leer_cbl_sin_entradas():
    """§2.7."""
    with pytest.raises(CblVacioError):
        leer_cbl(b"<ReadingList><Name>x</Name><Books/></ReadingList>")


def test_leer_cbl_invalida_solo_la_entrada_con_atributo_largo():
    """§2.2."""
    lista = leer_cbl(cbl(libro("a" * 501, "1"), libro("b", "9" * 21), libro("c", None),
                         libro("d", "1")))
    assert [e.valida for e in lista.entradas] == [False, False, False, True]


def test_leer_cbl_ignora_ids_no_numericos_y_bases_que_no_son_cv():
    """§2.2."""
    lista = leer_cbl(cbl(libro(cv_serie="abc", cv_numero="-3"),
                         libro(cv_serie=5, cv_numero=6, base="metron"),
                         libro(cv_serie="9" * 19, cv_numero="0"),
                         libro(volumen="tres", anio="²")))
    assert all(e.cv_serie is None and e.cv_numero is None for e in lista.entradas)
    assert (lista.entradas[3].volumen, lista.entradas[3].anio) == (None, None)


def test_leer_cbl_rechaza_mas_de_max_bytes():
    """CA-23, R4: el tope también vive en la función pura, no solo en el router."""
    with pytest.raises(CblDemasiadoGrandeError):
        leer_cbl(b" " * (MAX_BYTES + 1))


def test_el_nombre_se_recorta_y_los_controles_bidi_no_pasan():
    """CA-24, R4: 255 caracteres y sin U+202E en el nombre ni en la serie."""
    lista = leer_cbl(cbl(libro("Aqua\u202eman", "1"), nombre="a" * 10_001))
    assert len(lista.nombre) == 255
    assert "\u202e" not in lista.nombre
    assert lista.entradas[0].serie == "Aquaman"


def test_un_control_que_no_admite_xml_no_llega_a_la_salida():
    """CA-24: \x01 no es XML válido; se rechaza antes de construir la entrada."""
    with pytest.raises(CblIlegibleError):
        leer_cbl(cbl(libro("Aqua\x01man", "1")))
