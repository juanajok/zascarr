# ruff: noqa: E501
"""BL-INT5: corpus de regresión del parser y del piloto (esquema, esperados, proporción).

Especificación: `docs/design/especificacion-corpus-regresion-parser.md` (C1–C3, C6–C11).
"""
from __future__ import annotations

import copy
import json
from collections import Counter

import pytest

from tests import _corpus_parser as cp

CASOS = cp.cargar_corpus()["casos"]
DEFECTOS = [c for c in CASOS if c["tipo"] == "defecto"]
PROTEGIDOS = [c for c in CASOS if c["tipo"] in ("correcto", "negativo")]
FIJADORES = [c for c in CASOS if c["tipo"] in ("defecto", "sin_acreditar")]


def _caso(**cambios) -> dict:
    base = {"id": "C-900", "procedencia": "sintetico", "familia": "f", "tipo": "negativo",
            "nombre": "Serie 5.cbz", "nota": "negativo-habitual",
            "correcto": {"parseo": {"numero": "5"}}}
    base.update(cambios)
    return base


NOTAS = set(cp.cargar_vocabulario()["notas"])


class TestEsquema:
    def test_corpus_carga_con_huella_e_ids_unicos(self):
        assert cp.sha256_de(cp.RUTA_CORPUS) == cp.RUTA_HUELLA.read_text().strip()
        ids = [c["id"] for c in CASOS]
        assert len(ids) == len(set(ids))
        assert all(i.startswith("C-") and i[2:].isdigit() and len(i) == 5 for i in ids)
        assert len(CASOS) <= cp.TOPE_CASOS

    def test_caso_sin_procedencia_valida_se_rechaza(self):
        with pytest.raises(ValueError, match="procedencia"):
            cp.validar_caso(_caso(procedencia="real"), NOTAS)
        sin = _caso()
        del sin["procedencia"]
        with pytest.raises(ValueError):
            cp.validar_caso(sin, NOTAS)

    def test_caso_con_claves_fuera_del_esquema_se_rechaza(self):
        for clave in ("fuente", "ruta", "carpeta_real"):
            with pytest.raises(ValueError, match="fuera del esquema"):
                cp.validar_caso(_caso(**{clave: "x"}), NOTAS)
        with pytest.raises(ValueError, match="nota"):
            cp.validar_caso(_caso(nota="texto libre"), NOTAS)

    def test_tipo_de_caso_exige_sus_campos(self):
        actual = {"parseo": {"numero": "5"}}
        cp.validar_caso(_caso(), NOTAS)
        cp.validar_caso(_caso(tipo="correcto"), NOTAS)
        cp.validar_caso(_caso(tipo="defecto", actual_conocido=actual), NOTAS)
        sin = _caso(tipo="sin_acreditar", actual_conocido=actual)
        del sin["correcto"]
        cp.validar_caso(sin, NOTAS)
        con_actual = [_caso(actual_conocido=actual), _caso(tipo="correcto", actual_conocido=actual)]
        defecto_sin_actual = _caso(tipo="defecto")
        sin_acreditar_con_correcto = _caso(tipo="sin_acreditar", actual_conocido=actual)
        sin_correcto = _caso()
        del sin_correcto["correcto"]
        for malo in (*con_actual, defecto_sin_actual, sin_acreditar_con_correcto, sin_correcto):
            with pytest.raises(ValueError):
                cp.validar_caso(malo, NOTAS)

    def test_los_cuatro_estados_estan_en_el_corpus(self):
        assert Counter(c["tipo"] for c in CASOS).keys() == {"correcto", "negativo", "defecto", "sin_acreditar"}
        assert {c["procedencia"] for c in CASOS} == set(cp.PROCEDENCIAS)

    def test_proporcion_de_negativos_por_familia(self):
        assert len(CASOS) >= 40
        assert sum(c["tipo"] == "negativo" for c in CASOS) >= len(CASOS) / 2
        familias = {c["familia"] for c in DEFECTOS}
        negativos = Counter(c["familia"] for c in CASOS if c["tipo"] == "negativo")
        assert familias
        for familia in familias:
            assert negativos[familia] >= 3, familia

    def test_el_corpus_cubre_los_casos_del_po(self):
        nombres = {c["nombre"] for c in CASOS}
        for esperado in ("X-Men #38b.cbr", "X-Men #38 b.cbr", "07 Catwoman Vol 02.cbz", "Serie 3 de 12.cbz",
                         "Serie 5 [Traducción aficionados] [Grupo].cbz", "Serie 5 [Grupo] [Traducción aficionados].cbz"):
            assert esperado in nombres


class TestEsperados:
    @pytest.mark.parametrize("caso", PROTEGIDOS, ids=lambda c: c["id"])
    def test_casos_correctos_y_negativos_producen_lo_esperado(self, caso):
        assert cp.diferencias(caso["correcto"], cp.ejecutar(caso)) == []

    @pytest.mark.parametrize("caso", FIJADORES, ids=lambda c: c["id"])
    def test_defectos_fijan_el_comportamiento_actual(self, caso):
        assert cp.diferencias(caso["actual_conocido"], cp.ejecutar(caso)) == []

    @pytest.mark.parametrize(
        "caso", [pytest.param(c, marks=cp.marca_xfail(c), id=c["id"]) for c in DEFECTOS])
    def test_defecto_cumple_el_correcto(self, caso):
        """Falla hoy (xfail estricto): si pasa, la CI avisa de que hay que actualizar el corpus."""
        assert cp.diferencias(caso["correcto"], cp.ejecutar(caso)) == []

    def test_defectos_documentan_el_correcto_con_xfail_estricto_y_especifico(self):
        for caso in DEFECTOS:
            marca = cp.marca_xfail(caso)
            assert marca.kwargs["strict"] is True
            assert marca.kwargs["raises"] is AssertionError
            assert marca.kwargs["reason"].startswith(f"BL-INT5 {caso['id']}: ")
            assert cp.diferencias(caso["correcto"], cp.ejecutar(caso)), f"{caso['id']} ya cumple su correcto"

    def test_semantica_de_campo_ausente_null_y_operadores(self):
        obs = {"parseo": {"titulo": "X", "numero": None, "volumen": 2},
               "piloto": {"alternativas": ["2", "7"], "numero": "7"}}
        assert cp.diferencias({"parseo": {"titulo": "X"}}, obs) == []                      # ausente: no se afirma
        assert cp.diferencias({"parseo": {"titulo": "X", "numero": None}}, obs) == []      # null: sin número
        assert cp.diferencias({"parseo": {"numero": "3"}}, obs) == ["parseo.numero"]
        assert cp.diferencias({"piloto": {"alternativas_incluye": ["7"]}}, obs) == []
        assert cp.diferencias({"piloto": {"alternativas_incluye": ["9"]}}, obs) == ["piloto.alternativas_incluye"]
        assert cp.diferencias({"piloto": {"alternativas_excluye": ["2"]}}, obs) == ["piloto.alternativas_excluye"]
        assert cp.diferencias({"piloto": {"numero_excluye": ["38"]}}, obs) == []

    def test_sin_acreditar_solo_fija_lo_actual(self):
        sa = [c for c in CASOS if c["tipo"] == "sin_acreditar"]
        assert sa and all("correcto" not in c and "actual_conocido" in c for c in sa)

    def test_los_dictamenes_del_po_estan_en_el_corpus(self):
        por_id = {c["id"]: c for c in CASOS}
        assert por_id["C-005"]["tipo"] == "sin_acreditar"
        assert por_id["C-006"]["tipo"] == "correcto" and por_id["C-011"]["tipo"] == "correcto"
        assert por_id["C-004"]["correcto"]["parseo"] == {
            "titulo": "Zorvak Quendel", "subtitulo": "Hexel Dravia", "numero": "1", "total": 4}
        assert por_id["C-008"]["correcto"]["piloto"]["alternativas_excluye"] == ["2"]
        assert por_id["C-001"]["correcto"]["parseo"]["numero"] is None
        assert por_id["C-002"]["correcto"]["parseo"]["numero"] is None
        assert por_id["C-010"]["correcto"]["piloto"]["copia"] == "traduccion_aficionados"

    def test_el_json_del_corpus_es_estable(self):
        texto = cp.RUTA_CORPUS.read_text(encoding="utf-8")
        assert json.dumps(json.loads(texto), indent=2, ensure_ascii=False) + "\n" == texto
        assert copy.deepcopy(CASOS) == CASOS
