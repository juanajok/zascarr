# ruff: noqa: E501
"""BL-IA07: variante «5a.1» (corrección mínima de «5a»). Especificación §3.2.1 y pruebas P26–P31."""
from __future__ import annotations

import hashlib
import json

import pytest

from tests.test_ia_mensaje import _entrada
from tests.test_ia_prompts_ia07 import (
    CINCO_A,
    SALIDA,
    SPEC7,
    TAREAS,
    _bloques,
    _construir_v,
    _sistema,
)
from zascarr.services import ia_coste
from zascarr.services import ia_mensaje as m

REGLA = _bloques(SPEC7.split("### 3.2.1", 1)[1].split("### 3.3", 1)[0])[0]
ANCLA = "Trata las contradicciones relevantes entre fuentes como incertidumbre mientras no puedas resolverlas."
#: Huella del mensaje de sistema de «5a» tal como se midió en E-A (2026-12-12).
HUELLA_5A = "c37b8608eee45107"


def test_p26_la_5a1_esta_registrada_y_la_5a_es_la_medida_en_e_a():
    assert "5a.1" in m.VERSIONES_PROMPT
    assert m.VERSION_PROMPT == "4"
    for tarea in TAREAS:
        assert hashlib.sha256(m.prompt_sistema("5a", tarea).encode()).hexdigest()[:16] == HUELLA_5A


def test_p27_la_5a1_es_la_5a_con_un_unico_parrafo_mas():
    esperado = CINCO_A.replace(ANCLA, ANCLA + "\n\n" + REGLA) + "\n\n" + SALIDA
    assert esperado != CINCO_A + "\n\n" + SALIDA
    for tarea in TAREAS:
        assert m.prompt_sistema("5a.1", tarea) == esperado


def test_p28_el_parrafo_nuevo_esta_una_vez_y_solo_en_la_5a1():
    assert "abstente de elegir arbitrariamente" in REGLA
    assert m.prompt_sistema("5a.1", "elegir_edicion").count(REGLA) == 1
    for version in ("4", "5a", "5b"):
        assert not [t for t in TAREAS if REGLA in m.prompt_sistema(version, t)]


def test_p29_la_5a1_se_puede_pedir_y_comparar_con_la_5a_con_los_mismos_datos():
    entrada = _entrada(m)
    a = _construir_v(entrada, version="5a", version_recorte="5a.1")
    b = _construir_v(entrada, version="5a.1", version_recorte="5a.1")
    assert a.huella_datos == b.huella_datos
    assert _sistema(b) == m.prompt_sistema("5a.1", entrada.tarea)
    with pytest.raises(ValueError):
        _construir_v(entrada, version="5a.2")


def test_p30_las_ordenes_de_medicion_aceptan_5a1_y_rechazan_otras():
    import sys

    sys.path.insert(0, "scripts/medicion")
    import banco_ia07 as b
    import g0b as g

    args = g._analizador().parse_args(["evaluar", "--expediente", "e", "--tarea", "elegir_edicion",
                                       "--estrategia", "agente", "--prompt", "5a.1", "--recorte-como", "5a.1"])
    assert (args.prompt, args.recorte_como) == ("5a.1", "5a.1")
    with pytest.raises(SystemExit):
        g._analizador().parse_args(["evaluar", "--expediente", "e", "--tarea", "elegir_edicion",
                                    "--estrategia", "agente", "--prompt", "5a.2"])
    assert b._analizador().parse_args(["--banco", "b", "--salida", "s", "--prompts", "4,5a.1"]).prompts == "4,5a.1"


def test_p31_la_reserva_de_la_5a1_sigue_a_sus_bytes():
    from decimal import Decimal
    from types import SimpleNamespace

    ajustes = SimpleNamespace(ia_modo_coste="por_uso", ia_tarifa_entrada_eur_mtok="1",
                              ia_tarifa_salida_eur_mtok="2", ia_peticiones_mes=0)
    entrada = _entrada(m)
    cuerpos = {v: _construir_v(entrada, version=v, version_recorte="5a.1").cuerpo for v in ("5a", "5a.1")}
    sist = {v: json.loads(c)["messages"][0]["content"] for v, c in cuerpos.items()}
    assert len(sist["5a.1"]) - len(sist["5a"]) == len(REGLA) + 2
    for c in cuerpos.values():
        esperada = (Decimal(len(c)) + 8000 * 2) / 1_000_000
        assert ia_coste.estimar(c, settings=ajustes).eur == esperada.quantize(Decimal("0.0001"), "ROUND_CEILING")
