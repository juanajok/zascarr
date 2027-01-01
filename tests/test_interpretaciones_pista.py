# ruff: noqa: E501
"""BL-INT3 (fase test:, rojo): la editorial de una carpeta superior es una pista que exige corroboración.

Especificación: `docs/design/especificacion-BL-INT3.md`. Todos los nombres son SINTÉTICOS.
"""
from __future__ import annotations

import json
from uuid import UUID

from tests._banco_interpretaciones import generar_banco_pista, medir_pista
from zascarr.core.interpretaciones import (
    TEXTOS,
    Origen,
    Rol,
    V,
    evaluar,
    informe_agregado,
    interpretar,
    texto_de,
)
from zascarr.core.matcher import MatchResult, MatchStatus

CAT = frozenset({"Panini Comics", "Zaltec Comics", "Editorial Original"})
SERIE, ISSUE = UUID(int=1), UUID(int=2)
SUPERIOR = "Raiz (Panini)/Titulo Ficticio"


def directo(_n, _i):
    return MatchResult(MatchStatus.DIRECT, SERIE, ISSUE, 1.0)


def ev(nombres, carpeta=SUPERIOR, publisher="Editorial Original"):
    return evaluar(nombres, carpeta=carpeta, decidir=directo, publisher_de=lambda _sid: publisher,
                   editoriales=CAT)


def uno(nombre="Titulo Ficticio 03.cbz", carpeta=SUPERIOR, publisher="Editorial Original"):
    return ev([nombre], carpeta, publisher)[0]


def test_pista_de_carpeta_superior_sin_corroborar_se_retiene():  # C1
    v = uno()
    assert v.veredicto is V.EDICION_POR_CONFIRMAR and v.destino is None


def test_pista_de_carpeta_no_es_candidata_ni_edicion_concluyente():  # C2
    assert uno().veredicto not in (V.CANDIDATA, V.EDICION_SIN_SERIE_PROPIA)


def test_edicion_acreditada_por_el_nombre_frena_como_edicion():  # C3
    v = uno("Titulo Ficticio 03 (Panini).cbz", carpeta="Titulo Ficticio")
    assert v.veredicto is V.EDICION_SIN_SERIE_PROPIA and v.destino is None


def test_edicion_acreditada_misma_casa_es_candidata():  # C4
    v = uno("Titulo Ficticio 03 (Panini).cbz", carpeta="Titulo Ficticio", publisher="Panini Comics")
    assert v.veredicto is V.CANDIDATA


def test_pista_corroborada_por_el_nombre():  # C5
    assert uno("Titulo Ficticio 03 (Panini).cbz").veredicto is V.EDICION_SIN_SERIE_PROPIA


def test_pista_corroborada_por_etiqueta():  # C6
    assert uno("Titulo Ficticio 03 [Panini].cbz").veredicto is V.EDICION_SIN_SERIE_PROPIA


def test_carpeta_inmediata_sin_editorial_no_corrobora_a_la_superior():  # C7a
    i = interpretar("Titulo Ficticio 03.cbz", carpeta=SUPERIOR, editoriales=CAT)[0]
    assert [f.origen for f in i.fragmentos if f.rol is Rol.EDICION] == [Origen.CARPETA_SUPERIOR]
    assert uno().veredicto is V.EDICION_POR_CONFIRMAR


def test_carpeta_inmediata_y_superior_misma_editorial_es_origen_carpeta():  # C7b
    carpeta = "Raiz (Panini)/Titulo Ficticio (Panini)"
    i = interpretar("Titulo Ficticio 03.cbz", carpeta=carpeta, editoriales=CAT)[0]
    assert [f.origen for f in i.fragmentos if f.rol is Rol.EDICION] == [Origen.CARPETA]
    assert uno(carpeta=carpeta).veredicto is V.EDICION_SIN_SERIE_PROPIA


def test_nombre_repite_editorial_de_la_superior_corrobora_sin_cambiar_el_origen():  # C7c
    i = interpretar("Titulo Ficticio 03 (Panini).cbz", carpeta=SUPERIOR, editoriales=CAT)[0]
    assert [f.origen for f in i.fragmentos if f.rol is Rol.EDICION] == [Origen.CARPETA_SUPERIOR]
    assert uno("Titulo Ficticio 03 (Panini).cbz").veredicto is V.EDICION_SIN_SERIE_PROPIA


def test_recopilatorio_con_pista_sale_por_su_rama():  # C7d
    assert uno("Titulo Ficticio Volumen 1 (01-07).cbz").veredicto is V.RECOPILATORIO


def test_pista_sin_editorial_de_serie_no_retiene_pero_se_cuenta():  # C8
    r = ev(["Titulo Ficticio 03.cbz", "Titulo Ficticio 04.cbz"], publisher=None)
    assert [v.veredicto for v in r] == [V.CANDIDATA, V.CANDIDATA]
    assert informe_agregado(r)["pista_sin_contraste"] == 2


def test_pista_misma_casa_es_candidata():  # C9
    assert uno(publisher="Panini Comics").veredicto is V.CANDIDATA


def test_traduccion_con_pista_de_carpeta_sigue_retenida_como_traduccion():  # C10
    assert uno("Titulo Ficticio 03 [Traducción Aficionados].cbz").veredicto is V.RETENIDA_TRADUCCION


def test_texto_edicion_por_confirmar_fiel_y_breve():  # C11
    assert TEXTOS[V.EDICION_POR_CONFIRMAR] == (
        "La carpeta superior menciona {editorial}. Falta confirmar la edición de este archivo.")
    t = texto_de(uno())
    assert t == "La carpeta superior menciona Panini. Falta confirmar la edición de este archivo."
    assert len(t.split()) <= 20


def test_texto_edicion_por_confirmar_sin_terminos_prohibidos():  # C12
    t = texto_de(uno()).lower()
    for prohibida in ("pista", "veredicto", "corrobor", "token", "interpretación", "lote", "canónic"):
        assert prohibida not in t


def test_edicion_escrita_y_canonica():  # C13
    i = interpretar("Titulo Ficticio 03.cbz", carpeta=SUPERIOR, editoriales=CAT)[0]
    assert i.edicion == "Panini Comics" and i.edicion_escrita == "Panini"
    j = interpretar("Titulo Ficticio 03.cbz", carpeta="Titulo Ficticio (Panini Comics)", editoriales=CAT)[0]
    assert j.edicion == j.edicion_escrita == "Panini Comics"
    assert interpretar("Titulo Ficticio 03.cbz", carpeta="Titulo Ficticio", editoriales=CAT)[0].edicion_escrita is None


def test_banco_pista_cero_injustificadas_y_motivos_aparte():  # C15
    b = generar_banco_pista(semilla=7)
    m = medir_pista(b)
    assert m["retenciones_injustificadas"] == 0
    assert m["motivos_editoriales_incorrectos"] == 0
    assert m["pistas_sin_contraste"] == sum(1 for f in b if f["publisher"] is None)
    assert m["veredicto_exacto"] == m["archivos"]
    assert m["contextos"] == 23 and m["archivos"] == 69  # contextos y archivos, por separado


def test_informe_agregado_incluye_edicion_por_confirmar_sin_nombres():  # C16
    agg = informe_agregado(ev(["Titulo Ficticio 03.cbz", "Titulo Ficticio 04.cbz"]))
    assert agg["edicion_por_confirmar"] == 2
    assert all(isinstance(x, int) for x in agg.values())
    txt = json.dumps(agg).lower()
    assert "titulo" not in txt and ".cbz" not in txt and "panini" not in txt
