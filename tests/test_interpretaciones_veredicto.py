# ruff: noqa: E501
"""BL-INT1 (fase test:, tanda 2, rojo): veredictos, textos, banco y medición.

Especificación: `docs/design/especificacion-BL-INT1.md` (§3, §4, §6, §7). Nombres SINTÉTICOS.
`evaluar` es puro: recibe `decidir(interpretacion) -> MatchResult` (el `decide()` real, envuelto por la CLI)
y `publisher_de(series_id) -> str | None`; así se prueba sin BD.
"""
from __future__ import annotations

import builtins
import json
from uuid import uuid4

import pytest

from zascarr.core.interpretaciones import TEXTOS, V, evaluar, informe_agregado
from zascarr.core.matcher import MatchResult, MatchStatus

SERIE, ISSUE = uuid4(), uuid4()


def directo(_n, _i):
    return MatchResult(MatchStatus.DIRECT, SERIE, ISSUE, 1.0)


def abstiene(_n, _i):
    return MatchResult(MatchStatus.UNSORTED, notes=["empate ambiguo"])


def sin_publisher(_sid):
    return None


def ev(nombres, decidir=directo, publisher_de=sin_publisher, carpeta="Titulo Ficticio",
       editoriales=frozenset({"Panini"})):
    return evaluar(nombres, carpeta=carpeta, decidir=decidir, publisher_de=publisher_de,
                   editoriales=editoriales)


def test_dos_copias_mismo_numero_son_copias_distintas_no_conflicto():  # C2
    r = ev(["Titulo Ficticio #05 [Grupo Escaneo].cbz", "Titulo Ficticio #05 [Otro Grupo].cbz"])
    assert [v.veredicto for v in r] == [V.COPIA_DISTINTA, V.COPIA_DISTINTA]


def test_traduccion_de_aficionados_queda_retenida():  # C3
    r = ev(["Titulo Ficticio #05 [Grupo Escaneo].cbz",
            "Titulo Ficticio #05 [Traducción Aficionados].cbz"])
    assert r[1].veredicto is V.RETENIDA_TRADUCCION and r[1].destino is None
    assert r[0].veredicto in (V.CANDIDATA, V.COPIA_DISTINTA)


def test_edicion_espanola_no_asocia_ficha_del_original():  # C4
    r = ev(["Heroe Ficticio 03.cbz"], carpeta="Heroe Ficticio (Panini)",
           publisher_de=lambda sid: "Editorial Original")
    assert r[0].veredicto is V.EDICION_SIN_SERIE_PROPIA and r[0].destino is None


def test_edicion_con_serie_propia_sigue_candidata():  # C5
    r = ev(["Heroe Ficticio 03.cbz"], carpeta="Heroe Ficticio (Panini)",
           publisher_de=lambda sid: "Panini")
    assert r[0].veredicto is V.CANDIDATA


def test_recopilatorio_no_se_ofrece_como_numero_suelto():  # C8
    llamadas = []
    r = ev(["Obra Inventada Volumen 1 (01-07).cbz"],
           decidir=lambda n, i: llamadas.append(i) or directo(n, i))
    assert r[0].veredicto is V.RECOPILATORIO
    assert r[0].ofrece == "publicacion_sin_numero" and r[0].destino is None
    assert llamadas == []


@pytest.mark.parametrize("nombre,esperado", [
    ("Serie Falsa #10.cbz", V.CANDIDATA),
])
def test_caso_base_identico_a_decide_actual(nombre, esperado):  # C13
    visto = []
    r = ev([nombre], decidir=lambda n, i: visto.append(i) or directo(n, i))
    assert r[0].veredicto is esperado and len(visto) == 1
    assert r[0].resultado.series_id == SERIE and r[0].resultado.issue_id == ISSUE
    ab = ev([nombre], decidir=abstiene)
    assert ab[0].veredicto is V.ABSTENCION and ab[0].resultado.notes == ["empate ambiguo"]


def test_piloto_no_escribe_ni_abre_ficheros(monkeypatch):  # C15
    def prohibido(*a, **k):
        raise AssertionError("el piloto no abre ficheros")
    monkeypatch.setattr(builtins, "open", prohibido)
    ev(["Serie Falsa #10.cbz", "Obra Inventada Volumen 1 (01-07).cbz"])


def test_textos_del_informe_y_vocabulario():  # C17
    assert TEXTOS[V.COPIA_DISTINTA] == "Dos copias del número {n}: las dos valen. Tú eliges cuál conservar."
    assert TEXTOS[V.RETENIDA_TRADUCCION] == "Traducción de aficionados: no se organiza sola. Decídelo tú."
    assert TEXTOS[V.EDICION_SIN_SERIE_PROPIA] == (
        "Esta edición ({editorial}) no está en tu catálogo; la ficha que hay es la del original.")
    assert TEXTOS[V.RECOPILATORIO] == "Tomo que reúne los números {a} a {b}: no es un número suelto."
    assert TEXTOS[V.ILEGIBLE] == "No se entiende el número de este nombre."
    todo = " ".join(TEXTOS.values()).lower()
    for prohibida in ("interpretación", "token", "veredicto", "lote"):
        assert prohibida not in todo


def test_informe_agregado_sin_nombres():  # C21
    r = ev(["Titulo Ficticio #05 [Grupo Escaneo].cbz", "Obra Inventada Volumen 1 (01-07).cbz"])
    agg = informe_agregado(r)
    assert all(isinstance(v, int) for v in agg.values())
    txt = json.dumps(agg).lower()
    assert "titulo" not in txt and "obra" not in txt and ".cbz" not in txt


# --- Banco sintético y medición (§6) -------------------------------------------------------------

from tests._banco_interpretaciones import (  # noqa: E402
    PALABRAS_FICTICIAS,
    catalogo_parcial,
    generar_banco,
    medir,
)


def test_banco_es_sintetico_y_reproducible():  # C18
    b = generar_banco(semilla=7)
    assert b == generar_banco(semilla=7) and len(b) >= 300
    assert all(set(f["titulo"].split()) <= PALABRAS_FICTICIAS for f in b)


def test_banco_cero_errores_calidad_del_motor():  # C19
    b = generar_banco(semilla=7)
    m = medir(b, catalogo_parcial(b, 1.0, semilla=7))
    assert m["candidata_equivocada"] == 0
    assert m["veredicto_exacto"] == m["total"]


@pytest.mark.parametrize("fraccion", [1.0, 0.75, 0.5, 0.25])
def test_banco_cobertura_aparte_sin_candidata_equivocada(fraccion):  # C20
    b = generar_banco(semilla=7)
    cat = catalogo_parcial(b, fraccion, semilla=7)
    assert medir(b, cat)["candidata_equivocada"] == 0
    assert "cobertura_del_catalogo" in medir(b, cat, informe=True)
    assert "calidad_del_motor" in medir(b, cat, informe=True)
