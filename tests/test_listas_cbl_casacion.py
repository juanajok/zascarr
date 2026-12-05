"""BL-BIB6 §2.3: casación por niveles (función pura, sin BD)."""
from __future__ import annotations

import pytest

from tests._cbl import cbl, libro
from zascarr.core.cbl import leer_cbl
from zascarr.core.matcher import normalize_title
from zascarr.services.listas_cbl import CONFIRMAR, ENCONTRADO, FALTA, REPETIDO, Fila, casar


def fila(issue, titulo="Aquaman", anio=None, volumen=None, numero="1", cv_numero=None,
         cv_serie=None):
    return Fila(issue_id=issue, serie_id="s-" + issue, serie=titulo, start_year=anio,
                volume=volumen, numero=numero, clave=numero.lstrip("0") or "0",
                titulo_norm=normalize_title(titulo), cv_numero=cv_numero, cv_serie=cv_serie)


def resolver(filas, *libros):
    entradas = leer_cbl(cbl(*libros)).entradas
    claves = {e.numero: e.numero.lower().lstrip("0") or "0" for e in entradas if e.numero}
    return casar(entradas, filas, claves)


def ids(c):
    return [f.issue_id for f in c.candidatos]


def test_casar_por_id_de_numero_de_comic_vine():
    """CA-1."""
    [c] = resolver([fila("a", "Otro nombre", numero="99", cv_numero=7)],
                   libro(cv_numero=7))
    assert (c.estado, c.nivel, ids(c)) == (ENCONTRADO, 1, ["a"])


def test_casar_por_id_de_serie_y_numero():
    """CA-2."""
    [c] = resolver([fila("a", "X", cv_serie=5), fila("b", "X", numero="2", cv_serie=5)],
                   libro("Aquaman", "1", cv_serie=5))
    assert (c.estado, c.nivel, ids(c)) == (ENCONTRADO, 2, ["a"])


def test_casar_por_serie_anio_y_numero():
    """CA-3."""
    [c] = resolver([fila("a", anio=1986), fila("b", anio=2011)], libro(volumen=1986))
    assert (c.estado, c.nivel, ids(c)) == (ENCONTRADO, 3, ["a"])


def test_casar_por_serie_sin_anio():
    """CA-4."""
    [c] = resolver([fila("a")], libro(volumen=1986))
    assert (c.estado, c.nivel, ids(c)) == (ENCONTRADO, 4, ["a"])


def test_no_casa_por_nombre_con_otro_anio_conocido():
    """CA-5, R-6."""
    for filas in ([fila("a", anio=2011)], [fila("a", volumen=2)]):
        [c] = resolver(filas, libro(volumen=1986))
        assert (c.estado, ids(c)) == (FALTA, [])


def test_volumen_ordinal_compara_con_el_volumen_declarado():
    """§2.3: `Volume` fuera de 1900–2099 es un ordinal."""
    filas = [fila("a", volumen=2), fila("b", "Aquaman", volumen=3)]
    [c] = resolver(filas, libro(volumen=2))
    assert (c.estado, c.nivel, ids(c)) == (ENCONTRADO, 3, ["a"])
    [c] = resolver([fila("b", volumen=3), fila("c")], libro(volumen=2))
    assert (c.nivel, ids(c)) == (4, ["c"])


def test_casar_solo_letras_y_digitos():
    """CA-6."""
    [c] = resolver([fila("a", "Spider-Man")], libro("Spiderman", "1", 1963))
    assert (c.estado, c.nivel, ids(c)) == (ENCONTRADO, 5, ["a"])


def test_dos_candidatos_quedan_por_confirmar():
    """CA-7, R-5: como mucho cinco, ordenados."""
    [c] = resolver([fila("b"), fila("a")], libro())
    assert (c.estado, sorted(ids(c))) == (CONFIRMAR, ["a", "b"])
    [c] = resolver([fila(f"i{n}", anio=None) for n in range(8)], libro())
    assert len(c.candidatos) == 5


def test_el_primer_nivel_con_resultado_decide():
    """R-4."""
    filas = [fila("a", "Z", cv_numero=7), fila("b", anio=1986)]
    [c] = resolver(filas, libro(volumen=1986, cv_numero=7))
    assert (c.nivel, ids(c)) == (1, ["a"])


def test_numero_con_ceros_casa_y_decimal_no():
    """CA-8."""
    uno, dos = resolver([fila("a", numero="7"), fila("b", numero="23")],
                        libro(numero="007"), libro(numero="23.1"))
    assert (uno.estado, ids(uno)) == (ENCONTRADO, ["a"])
    assert dos.estado == FALTA


def test_entrada_no_valida_no_casa():
    """§2.3."""
    [c] = resolver([fila("a", cv_numero=7)], libro(serie=None, cv_numero=7))
    assert c.estado == FALTA


def test_repetido_solo_cuenta_la_primera_vez():
    """CA-12, R-7."""
    uno, dos = resolver([fila("a")], libro(), libro())
    assert (uno.estado, dos.estado, ids(dos)) == (ENCONTRADO, REPETIDO, ["a"])


@pytest.mark.parametrize("ids_entrada,ids_fila", [
    ({"cv_numero": 111}, {"cv_numero": 999}),
    ({"cv_serie": 100}, {"cv_serie": 555}),
    ({"cv_serie": 100, "cv_numero": 111}, {"cv_serie": 100, "cv_numero": 999}),
])
@pytest.mark.parametrize("titulo,anio,nivel", [
    ("Aquaman", 1986, 3), ("Aquaman", None, 4), ("Aqua man", None, 5),
])
def test_identificador_distinto_deja_por_confirmar(ids_entrada, ids_fila, titulo, anio, nivel):
    """CA-22, R-12 (R3): el único candidato por nombre no va marcado si Comic Vine dice otro."""
    [c] = resolver([fila("a", titulo, anio=anio, **ids_fila)], libro(volumen=1986, **ids_entrada))
    assert (c.estado, c.nivel, ids(c), c.contradice) == (CONFIRMAR, nivel, ["a"], True)


@pytest.mark.parametrize("ids_entrada,ids_fila", [
    ({}, {"cv_numero": 999, "cv_serie": 555}),
    ({"cv_numero": 111, "cv_serie": 100}, {}),
    ({"cv_serie": 100}, {"cv_serie": 100, "cv_numero": 999}),
    ({"cv_numero": 111}, {"cv_serie": 555}),
])
def test_identificador_ausente_o_igual_no_contradice(ids_entrada, ids_fila):
    """CA-22: si falta en un lado o coincide, como antes."""
    filas = [fila("a", anio=1986, **ids_fila)]
    entrada = libro(volumen=1986, **ids_entrada)
    [c] = resolver(filas, entrada)
    esperado_nivel = 2 if ids_entrada.get("cv_serie") and ids_fila.get("cv_serie") == 100 else 3
    assert (c.estado, c.nivel, c.contradice) == (ENCONTRADO, esperado_nivel, False)

