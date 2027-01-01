# ruff: noqa: E501
"""BL-INT7b-1: resolver qué representa cada número, con qué evidencia y qué incertidumbre queda.

Especificación: `docs/design/especificacion-BL-INT7b.md` (C7b-01…145; precisiones en §12.7). Nombres sintéticos.
Los módulos se importan dentro de cada prueba: así el rojo previo es individual y no un error de recolección.
"""
from __future__ import annotations

import ast
import importlib
import itertools
import json
import random
from dataclasses import fields, replace
from pathlib import Path

import pytest

from tests import _corpus_parser as cp
from tests import test_numeracion_observada as p7a
from tests import test_numeracion_reconocimiento_a1 as p7a1
from zascarr.core import compatibilidad_numerica as e4
from zascarr.core.numeracion import Expresion, observar_numeracion
from zascarr.utils.naming import ParsedComicName, parse_comic_filename

RAIZ = Path(__file__).resolve().parents[1]
FUENTE = RAIZ / "src/zascarr/core/numeracion_resuelta.py"
FUENTE_CARPETA = RAIZ / "src/zascarr/core/numeracion_carpeta.py"
FUENTE_FORMAS = RAIZ / "src/zascarr/core/numeracion_formas.py"
FUENTE_SOMBRA = RAIZ / "src/zascarr/core/numeracion_sombra.py"

USA_12 = "Zorvak [ZVv2 #1-12 USA] (Editorial) [CRG]"
USA_5 = "Quendel [QK #1-5 USA] (Editorial) [CRG]"
REINO, ENEMIGO = "Zorvak 18 - El Reino Perdido 03", "Zorvak 35 - El Enemigo Oculto 03"
COLECCION_B = [*(f"Zorvak {n} - El Reino Perdido {i:02d}" for n, i in zip(range(17, 22), range(2, 7), strict=True)), "Zorvak 22 - 1948"]
CASOS = [
    "Zorvak #34", "Zorvak 12", "Zorvak Vol 02 #12", "051 - Zorvak #34 (1998)", "051 - Zorvak", "Zorvak Vol 02", "Zorvak Parte 1",
    "Zorvak #164-169", "Zorvak 164-169", "Zorvak 164 - 169", "Zorvak #049-051a", "Zorvak #12 Annual 2", "Zorvak Annual 2",
    "Zorvak #12 - Especial Olmeque 2", "Special Forces #3", "Zorvak #03 (acumulado 122)", "Zorvak #03 (99)", "Zorvak #01 (etapa 2)",
    "Zorvak #12.5", "Zorvak #34B", "Zorvak #12 A", "Zorvak #12-A", "Zorvak 30 Aniversario #5", "Zorvak 1998", "Zorvak Quendel",
    "Zorvak 12B", "Zorvak 38b", "Zorvak 22.1", "Zorvak.02", "Zorvak #03 Año 2", "Zorvak Año 2 #25 - Anual", "12 Zorvak Vol 02",
    "12 - Zorvak 2", "Zorvak 3 de 12", "Zorvak 3 of 12", "Zorvak Parte 3 de 12", "Zorvak #3 de 12", "Zorvak Vol 3 de 12",
    "Zorvak #45 (3 de 12)", "Zorvak #45 - Parte 3 de 12", "Zorvak 3 de 12 - Parte 2", "Zorvak Hexel Dravia 1 de 4", "Zorvak Tomo 3",
    "Zorvak Tomo 3 #12", "Zorvak Tomo 3 de 5", "Zorvak Vol 2 Tomo 3", "Zorvak Tomo 03 (1998)", "Zorvak Tomo 99 - Parte 01",
    "Zorvak 99 - 04", "Zorvak 99 - 99", "Zorvak 99 - 100", "Zorvak 01 - 05", REINO, ENEMIGO, "Zorvak 22 - 1948",
    "Zorvak 22 - 1948 (2015)", "Zorvak 1080p #3", "Zorvak #7 (32 pags)", USA_12, USA_5, "Zorvak [ZVv2 #2 USA]", "Zorvak #2 [USA]",
    "Zorvak #0", "Zorvak (X+66)", "Zorvak 70 The Spirit of 2000", "",
]


def mod():
    return importlib.import_module("zascarr.core.numeracion_resuelta")


def sombra():
    return importlib.import_module("zascarr.core.numeracion_sombra")


def res(nombre: str, **kw):
    return mod().resolver_numeracion(nombre, **kw)


def carpeta(nombres, **kw):
    return importlib.import_module("zascarr.core.numeracion_carpeta").resolver_carpeta(nombres, **kw)


def num(lectura) -> str | None:
    return None if lectura is None else lectura.detalle.get("numero", lectura.literal)


def de(r, funcion: str, *, fuente: str | None = "observada"):
    return [x for x in r.lecturas if x.funcion == funcion and fuente in (None, x.fuente)]


def alt(r) -> set[tuple[str, str]]:
    return {(num(x), str(x.funcion)) for x in r.alternativas}


def razon(r, lectura):
    return next(z for z in r.razones if z.lectura_id == lectura.id)


def del_parser(r):
    return next((x for x in r.lecturas if x.fuente == "parser_actual"), None)


def resultado(r):
    """Lo que decide la resolución, sin los ids de lectura."""
    def ver(x):
        return None if x is None else (num(x), str(x.funcion), str(x.ambito), str(x.fuente))
    return str(r.resolucion), ver(r.principal), sorted(map(str, map(ver, r.alternativas))), sorted(map(str, r.incertidumbres))


def indeterminada(r) -> bool:
    return r.resolucion == "indeterminada" and r.principal is None and bool(r.incertidumbres)


# ── 12.1 Requisitos R1–R3 ────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("nombre", CASOS)
def test_resolucion_conserva_todas_las_expresiones_y_su_procedencia(nombre):  # C7b-01
    r = res(nombre)
    vistas = {(x.literal, x.inicio, x.fin, x.origen) for x in r.lecturas}
    vistas |= {(c["literal"], c["inicio"], c["fin"], x.origen) for x in r.lecturas for c in x.detalle.get("componentes", ())}
    vistas |= {(e.literal, e.inicio, e.fin, e.origen) for e in r.contexto}
    assert {(e.literal, e.inicio, e.fin, e.origen) for e in observar_numeracion(nombre).expresiones} <= vistas
    for x in r.lecturas:
        assert x.id and x.funcion and x.estado and x.evidencias and all(v.regla for v in x.evidencias)
    assert not [e for e in r.contexto if any(c.isdigit() for c in e.literal)]


def test_resolucion_incluye_la_hipotesis_del_parser_actual():  # C7b-02
    x = del_parser(res("Zorvak #34"))
    assert (x.literal, x.inicio, x.fin, x.funcion, x.estado) == ("34", None, None, "numero_editorial", "hipotesis")
    assert [v.regla for v in x.evidencias] == ["PA-ISSUE"]
    assert del_parser(res("Zorvak Quendel")) is None


def test_resolucion_hipotesis_del_parser_no_es_verdad_automatica():  # C7b-03
    r = res("Zorvak Quendel", parser=ParsedComicName(series="Zorvak", issue_number="7"))
    assert indeterminada(r) and "solo_parser_actual" in r.incertidumbres and ("7", "numero_editorial") in alt(r)


@pytest.mark.parametrize("nombre", CASOS)
def test_resolucion_es_conjunta_y_no_depende_del_orden(nombre):  # C7b-04
    o = observar_numeracion(nombre)
    base = res(nombre).a_dict()
    for semilla in range(3):
        xs = list(o.expresiones)
        random.Random(semilla).shuffle(xs)
        assert res(nombre, observada=replace(o, expresiones=tuple(xs))).a_dict() == base


@pytest.mark.parametrize("nombre,numero", [("Zorvak Vol 02 #12", "12"), ("051 - Zorvak #34 (1998)", "34")])
def test_resolucion_no_elige_numero_con_una_expresion_aislada(nombre, numero):  # C7b-05
    r = res(nombre)
    assert r.resolucion == "unica" and num(r.principal) == numero


@pytest.mark.parametrize("nombre,literal,funcion", [
    ("Zorvak #34", "34", "numero_editorial"), ("Zorvak Vol 02", "Vol 02", "volumen"), ("Zorvak Parte 1", "Parte 1", "parte"),
    ("051 - Zorvak #34", "051", "posicion_lectura"), ("Zorvak #164-169", "164-169", "rango"),
    ("Zorvak #03 (acumulado 122)", "122", "numeracion_alternativa"), ("Zorvak Annual 2", "2", "numero_propio"),
    ("Zorvak #5 (1998)", "1998", "anio"), ("Zorvak Tomo 3", "3", "tomo"), ("051 - Zorvak", "051", "candidato")])
def test_resolucion_distingue_las_funciones(nombre, literal, funcion):  # C7b-06
    assert literal in [x.literal for x in de(res(nombre), funcion)]


def test_resolucion_vol_no_es_numero_editorial_pero_no_se_pierde():  # C7b-07
    r = res("Zorvak Vol 02")
    assert indeterminada(r) and ("Vol 02", "volumen") in alt(r) and ("2", "numero_editorial") in alt(r)
    assert set(r.incertidumbres) == {"numero_o_volumen", "solo_parser_actual"}
    assert razon(r, del_parser(r)).motivo == "es_volumen"


def test_resolucion_parte_no_es_numero_editorial():  # C7b-08
    r = res("Zorvak Parte 1")
    assert indeterminada(r) and de(r, "parte") and not de(r, "numero_editorial")
    assert razon(r, del_parser(r)).motivo == "es_parte" and ("1", "numero_editorial") in alt(r)


# ── R4 rangos ────────────────────────────────────────────────────────────────────────────────────

def test_resolucion_extremo_de_rango_no_es_numero_individual():  # C7b-09
    r = res("Zorvak #164-169")
    assert indeterminada(r) and r.incertidumbres == ("rango_sin_extremo_individual",) and not de(r, "numero_editorial")


def test_resolucion_rango_con_y_sin_espacios_se_trata_igual():  # C7b-10
    rs = [res(n) for n in ("Zorvak 164-169", "Zorvak 164 - 169", "Zorvak #164 - 169")]
    assert len({(str(r.resolucion), r.principal, r.incertidumbres) for r in rs}) == 1
    assert {(x.detalle["inicio"], x.detalle["fin"]) for r in rs for x in de(r, "rango")} == {("164", "169")}
    assert all(razon(r, x).motivo == "extremo_de_rango" for r in rs if (x := del_parser(r)))


def test_resolucion_rango_con_sufijo_final_no_genera_intermedios():  # C7b-11
    r = res("Zorvak #049-051a")
    assert indeterminada(r) and [x.literal for x in r.lecturas] == ["049-051a"]
    assert r.lecturas[0].detalle["sufijo_fin"] == "a" and "sufijo_sin_funcion" in r.incertidumbres


@pytest.mark.parametrize("nombre", CASOS)
def test_resolucion_ninguna_regla_asciende_un_extremo(nombre):  # C7b-12
    r = res(nombre)
    extremos = {x.detalle[k] for f in ("rango", "rango_contenidos") for x in de(r, f) for k in ("inicio", "fin")}
    assert num(r.principal) not in extremos


# ── R5 anuales y especiales ──────────────────────────────────────────────────────────────────────

def test_resolucion_numero_propio_del_anual_no_es_el_de_la_serie():  # C7b-13
    r = res("Zorvak #12 Annual 2")
    assert r.resolucion == "unica" and num(r.principal) == "12" and [x.literal for x in de(r, "numero_propio")] == ["2"]


def test_resolucion_anual_sin_serie_no_inventa_numero():  # C7b-14
    r = res("Zorvak Annual 2")
    assert indeterminada(r) and "numero_propio_o_serie" in r.incertidumbres and ("2", "numero_propio") in alt(r)


def test_resolucion_especial_con_palabra_intermedia():  # C7b-15
    r = res("Zorvak #12 - Especial Olmeque 2")
    assert r.resolucion == "unica" and num(r.principal) == "12" and [x.literal for x in de(r, "numero_propio")] == ["2"]


def test_resolucion_cifra_suelta_no_desplaza_al_numero_marcado_del_anual():  # C7b-13, §12.7 punto 16
    r = res("Zorvak Anual #19 Quendel 5")
    assert indeterminada(r) and "numero_propio_o_serie" in r.incertidumbres
    assert {("19", "numero_propio"), ("19", "numero_editorial"), ("5", "numero_editorial")} <= alt(r)
    assert num(res("Zorvak #12 Annual 2").principal) == "12"


def test_resolucion_palabra_de_tipo_del_titulo_no_activa_numero_propio():  # C7b-16
    r = res("Special Forces #3")
    assert (r.resolucion, num(r.principal), r.incertidumbres) == ("unica", "3", ()) and not de(r, "numero_propio")


# ── R6 razones ───────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("nombre", CASOS)
def test_resolucion_cada_candidato_tiene_razon(nombre):  # C7b-17
    r, m = res(nombre), mod()
    assert sorted(z.lectura_id for z in r.razones) == sorted(x.id for x in r.lecturas)
    for z in r.razones:
        assert z.decision in set(m.Decision) and z.motivo in m.MOTIVOS
    por_decision = {d: {z.lectura_id for z in r.razones if z.decision == d} for d in m.Decision}
    assert por_decision["elegida"] == ({r.principal.id} if r.principal else set())
    assert por_decision["alternativa"] == {x.id for x in r.alternativas}
    assert por_decision["descartada"] == {x.id for x in r.descartadas}


@pytest.mark.parametrize("nombre", CASOS)
def test_resolucion_razones_citan_regla_existente(nombre):  # C7b-18
    r, m = res(nombre), mod()
    assert {z.regla for z in r.razones} <= {x.id for x in m.CATALOGO}


@pytest.mark.parametrize("nombre", CASOS)
def test_resolucion_razon_sin_texto_libre(nombre):  # C7b-19
    m = mod()
    assert [f.name for f in fields(m.Razon)] == ["lectura_id", "decision", "regla", "motivo"]
    for z in res(nombre).razones:
        assert not [t for t in ("Zorvak", "Quendel", "Reino", "Editorial") if t in f"{z.lectura_id}{z.regla}{z.motivo}"]


# ── R7 indeterminada ─────────────────────────────────────────────────────────────────────────────

def test_resolucion_indeterminada_con_hipotesis_incompatibles():  # C7b-20
    r = res("Zorvak 7 Quendel 3", parser=ParsedComicName(series="Zorvak", issue_number="7"))
    assert indeterminada(r) and {("7", "numero_editorial"), ("3", "numero_editorial")} <= alt(r)
    assert "discrepancia_con_parser_actual" in r.incertidumbres


@pytest.mark.parametrize("nombre", CASOS)
def test_resolucion_indeterminada_conserva_todas_las_alternativas(nombre):  # C7b-21
    r = res(nombre)
    if r.resolucion == "indeterminada":
        competidoras = {"numero_editorial", "volumen", "parte", "rango", "rango_contenidos", "tomo", "numero_propio",
                        "numero_edicion_original", "numeracion_alternativa", "candidato"}
        assert r.alternativas and r.incertidumbres and r.principal is None
        fuera = {x.id for x in r.descartadas}
        assert {x.id for x in r.lecturas if x.funcion in competidoras and x.origen != "carpeta"} - fuera <= {x.id for x in r.alternativas}
    else:
        assert r.principal is not None


@pytest.mark.parametrize("nombre", CASOS)
def test_resolucion_preferida_exige_regla_aprobada(nombre):  # C7b-22
    assert res(nombre).resolucion in ("unica", "indeterminada")
    aprobadas = {f"RS-D{i}" for i in range(1, 8)}  # BL-INT7b-2, D-1, y BL-INT7b-3, D-2 y D-3 (2026-12-23); una más exige otra aprobación
    assert {x.id for x in mod().CATALOGO if x.id.startswith("RS-D")} == aprobadas and not aprobadas & {z.regla for z in res(nombre).razones}


# ── R8 sin efectos y sombra ──────────────────────────────────────────────────────────────────────

def test_resolucion_no_cambia_parse_comic_filename_ni_observar():  # C7b-23
    for caso in json.loads(p7a.INSTANTANEA.read_text(encoding="utf-8"))["casos"]:
        res(caso["nombre"], carpeta=caso["carpeta"])
    p7a.test_parse_comic_filename_coincide_con_la_instantanea_int7a()
    p7a1.test_a1_instantanea_de_salida_de_7a_solo_cambia_donde_se_dijo()


def _sin_perdida(r) -> bool:
    x = del_parser(r)
    if x is None:
        return True
    n = mod().valor(x.literal)
    vivas = [y for y in (r.principal, *r.alternativas) if y]
    if n in {mod().valor(z) for y in vivas for z in (num(y), *(c["literal"] for c in y.detalle.get("componentes", ()) if c["funcion"] == "base"))}:
        return True
    return razon(r, x).regla.startswith("RS-P")


def test_resolucion_no_pierde_el_numero_del_parser_actual():  # C7b-24
    corpus = [c["nombre"] for c in cp.cargar_corpus()["casos"]]
    assert len(corpus) >= 41 and [n for n in (*corpus, *CASOS) if not _sin_perdida(res(n))] == []


def test_resolucion_si_ambos_coinciden_nunca_queda_indeterminada():  # S-6
    r = res("Zorvak 3 - El Reino Perdido 596", parser=ParsedComicName(series="Zorvak 3", issue_number="596"))
    assert (r.resolucion, num(r.principal)) == ("unica", "596") and not de(r, "tomo")
    for nombre in (*(c["nombre"] for c in cp.cargar_corpus()["casos"]), *CASOS):
        x = res(nombre)
        if sombra().clasificar_acuerdo(x) == "A":
            assert x.resolucion == "unica", nombre


CLASES = [("Zorvak #34", "A"), ("Zorvak Quendel", "B"), ("Zorvak Vol 02", "C1"), ("Zorvak Annual 2", "C1"), ("Zorvak 7 Quendel", "C2a"),
          ("12 Zorvak Vol 02", "C2b"), ("Zorvak 1998", "C-anio"), ("Zorvak 164 - 169", "C3"), ("Zorvak Año 2 #25 - Anual", "D"), (REINO, "E")]


@pytest.mark.parametrize("nombre,clase", CLASES)
def test_sombra_clasifica_las_clases_de_acuerdo(nombre, clase):  # C7b-25
    parser = ParsedComicName(series="Zorvak", issue_number="7") if nombre == "Zorvak 7 Quendel" else None
    assert sombra().clasificar_acuerdo(res(nombre, parser=parser)) == clase


def test_sombra_salida_solo_agregados():  # C7b-26
    informe = sombra().informe_sombra([res(n) for n in CASOS], huella_ids="a" * 64, sha_modulo="b" * 64)
    texto = json.dumps(informe, ensure_ascii=False)
    assert informe["total"] == len(CASOS) == sum(informe["clases"].values()) == sum(informe["resoluciones"].values())
    assert informe["violaciones_r4"] == informe["perdidas_de_identificacion"] == 0
    assert not [t for t in ("Zorvak", "Quendel", "Reino", "USA", "/") if t in texto]


# ── R9 E4 ────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("nombre,valor,funcion", [
    ("Zorvak Vol 02", "Vol 02", "volumen"), ("Zorvak Parte 1", "Parte 1", "parte_titulo"), ("051 - Zorvak #34", "051", "posicion_lectura"),
    ("Zorvak #5 (1998)", "1998", "anio"), ("Zorvak Annual 2", "2", "desconocida"), ("Zorvak Tomo 3", "3", "desconocida"),
    ("Zorvak #03 (acumulado 122)", "122", "desconocida"), (USA_12, "1-12", "desconocida"), ("Zorvak [ZVv2 #2 USA]", "2", "desconocida")])
def test_adaptador_e4_traduce_funciones_segun_tabla(nombre, valor, funcion):  # C7b-27
    assert (valor, funcion) in {(n.valor, str(n.funcion)) for n in mod().a_numeros_de_archivo(res(nombre))}


@pytest.mark.parametrize("nombre", CASOS)
def test_adaptador_e4_no_pasa_hipotesis_como_entrega_confirmada(nombre):  # C7b-28
    r = res(nombre)
    numeros = mod().a_numeros_de_archivo(r)
    assert e4.FuncionNumero.ENTREGA not in {n.funcion for n in numeros}
    assert len(numeros) == len(r.lecturas) - len(r.descartadas)


@pytest.mark.parametrize("nombre,literal", [("Zorvak #34B", "34B"), ("Zorvak #12.5", "12.5"), ("Zorvak #0", "0")])
def test_adaptador_e4_conserva_el_literal_de_sufijos_decimales_y_cero(nombre, literal):  # C7b-29
    assert literal in [n.valor for n in mod().a_numeros_de_archivo(res(nombre))]
    fundamento = e4.comprobar(literal, e4.FuncionNumero.ENTREGA, [], ambito="x", sistema=e4.Sistema.PORTADA).fundamento
    assert fundamento == "numero_no_canonico"


def test_adaptador_e4_rango_es_desconocida():  # C7b-30
    assert [(n.valor, str(n.funcion)) for n in mod().a_numeros_de_archivo(res("Zorvak #164-169"))] == [("164-169", "desconocida")]


def test_e4_no_importa_numeracion_resuelta():  # C7b-31
    assert FUENTE.exists()
    assert not [m for m in p7a._importaciones(RAIZ / "src/zascarr/core/compatibilidad_numerica.py") if "numeracion" in m]


def test_resolucion_y_adaptador_son_puros_sin_modelo():  # C7b-32
    permitidas = {"__future__", "collections", "dataclasses", "enum", "typing", "zascarr"}
    for fuente in (FUENTE, FUENTE_CARPETA, FUENTE_SOMBRA):
        modulos = set(p7a._importaciones(fuente))
        assert {m.split(".")[0] for m in modulos} <= permitidas
        assert not [m for m in modulos if m.startswith("zascarr.") and not m.startswith(("zascarr.core.", "zascarr.utils.naming"))]
        assert not [t for t in ("open(", ".read_text(", ".write_", "print(") if t in fuente.read_text(encoding="utf-8")]


def test_resolucion_sin_sistema_no_se_supone_portada():  # C7b-33
    r = res("Zorvak #34")
    assert r.principal.sistema == "desconocido"
    assert {str(n.sistema) for n in mod().a_numeros_de_archivo(r)} == {"desconocido"}


def _veredictos(*numeros, tipo=e4.TipoEvidencia.EXHAUSTIVA, sistema=e4.Sistema.PORTADA):
    lista = e4.Evidencia(tipo, "fuente", "ed", tuple(map(str, range(1, 6))), sistema=e4.Sistema.PORTADA)
    return e4.comprobar_numeros([e4.NumeroDeArchivo(n, e4.FuncionNumero.ENTREGA, sistema) for n in numeros], [lista], ambito="ed")


def test_agregador_incompatible_solo_si_todas_las_lecturas_lo_son():  # C7b-34
    agregar = mod().agregar_veredictos
    assert agregar(_veredictos("8", "9"))[0] == "incompatible"
    assert agregar(_veredictos("8", "12B"))[0] == "indeterminada" and agregar(_veredictos("8", "12B"))[1] == ("12B",)
    assert agregar(())[0] == "indeterminada"
    a, b = _veredictos("8", "9")
    assert agregar((a, replace(b, fuentes=("otra",))))[0] == "indeterminada"


def test_agregador_compatible_si_alguna_lo_es():  # C7b-35
    assert mod().agregar_veredictos(_veredictos("8", "3"))[0] == "compatible"


def test_agregador_principal_solo_no_basta_si_hay_alternativas():  # C7b-36
    principal, = _veredictos("8")
    alternativa, = _veredictos("9", sistema=e4.Sistema.DESCONOCIDO)
    assert mod().agregar_veredictos((principal,))[0] == "incompatible"
    assert mod().agregar_veredictos((principal, alternativa))[0] == "indeterminada"


# ── 12.2 Numeraciones alternativas ───────────────────────────────────────────────────────────────

def test_resolucion_doble_numeracion_acumulada_y_portada():  # C7b-37
    a, b = res("Zorvak #03 (acumulado 122)"), res("Zorvak #122")
    assert (num(a.principal), num(b.principal)) == ("03", "122") and "sistema_desconocido" in a.incertidumbres
    assert ("122", "numeracion_alternativa") in alt(a) and resultado(a) != resultado(b)


def test_resolucion_mismo_numero_distinta_secundaria_no_son_copias():  # C7b-38
    a, b = res("Zorvak #03 (99)"), res("Zorvak #03 (122)")
    assert num(a.principal) == num(b.principal) == "03" and alt(a) != alt(b)
    assert not [f.name for f in fields(mod().NumeracionResuelta) if "copia" in f.name or "igual" in f.name]


def test_resolucion_reinicio_de_etapa_no_deduce_orden():  # C7b-39
    for nombre, numero, etapa in (("Zorvak #01 (etapa 2)", "01", "2"), ("Zorvak #24 (etapa 1)", "24", "1")):
        r = res(nombre)
        x, = de(r, "numeracion_alternativa")
        assert (num(r.principal), x.literal, x.sistema) == (numero, etapa, "de_etapa")
        assert "orden" not in json.dumps(r.a_dict())


@pytest.mark.parametrize("nombre", CASOS)
def test_resolucion_alternativa_es_hipotesis_nunca_hecho(nombre):  # C7b-40
    for x in res(nombre).lecturas:
        if x.sistema not in ("desconocido", "no_aplica"):
            assert x.estado != "observacion" and any(v.regla.startswith("ALT-") for v in x.evidencias)


def test_resolucion_no_expresa_acreditacion_editorial():  # C7b-41
    m = mod()
    vocabulario = [str(v) for c in (m.Resolucion, m.Decision, m.Incertidumbre, m.Funcion, m.Ambito) for v in c] + sorted(m.MOTIVOS)
    vocabulario += [f.name for c in (m.Lectura, m.NumeracionResuelta, m.Razon, m.Evidencia) for f in fields(c)]
    assert not [v for v in vocabulario if any(t in v for t in ("acredit", "confirm", "verific"))]


def test_resolucion_prefijo_sin_otro_numero_no_se_promueve():  # C7b-42
    r = res("051 - Zorvak")
    assert indeterminada(r) and alt(r) == {("051", "candidato")} and set(r.incertidumbres) == {"sin_numero", "numero_o_posicion"}


def test_resolucion_posicion_no_ocupa_el_numero_editorial():  # C7b-43
    r = res("051 - Zorvak #34")
    assert num(r.principal) == "34" and [x.literal for x in de(r, "posicion_lectura")] == ["051"] and alt(r) == set()


def test_resolucion_decimal_no_se_funde():  # C7b-44
    assert [num(res(f"Zorvak #{n}").principal) for n in ("12.5", "12", "13")] == ["12.5", "12", "13"]
    assert len({mod().valor(n) for n in ("12.5", "12", "13", "12.50")}) == 4


@pytest.mark.parametrize("nombre,literal,union", [("Zorvak #34B", "34B", "pegado"), ("Zorvak #12 A", "12 A", "espacio"), ("Zorvak #12-A", "12-A", "guion")])
def test_resolucion_sufijo_se_conserva_sin_atribuir_funcion(nombre, literal, union):  # C7b-45
    r = res(nombre)
    sufijo, = [c for c in r.principal.detalle["componentes"] if c["funcion"] == "sufijo"]
    assert (r.resolucion, r.principal.literal, sufijo["detalle"]["union"], sufijo["estado"]) == ("unica", literal, union, "sin_atribuir")
    assert "sufijo_sin_funcion" in r.incertidumbres


def test_resolucion_anio_y_aniversario_protegidos():  # C7b-46
    r = res("Zorvak 30 Aniversario #5")
    treinta, = de(r, "descartada")
    assert num(r.principal) == "5" and razon(r, treinta).motivo == "es_aniversario"
    assert num(res("Zorvak #5 (1998)").principal) == "5" and de(res("Zorvak #5 (1998)"), "anio")


def test_resolucion_carpeta_nunca_rellena_el_numero():  # C7b-47
    r = res("Zorvak Quendel", carpeta="Zorvak 07")
    assert indeterminada(r) and not de(r, "numero_editorial", fuente=None) and "07" not in {n for n, _ in alt(r)}
    assert all(x.origen != "carpeta" or x.fuente == "pista_carpeta" for x in r.lecturas)


def test_resolucion_sin_numero_ofrece_tomo_unico_sin_atribuir():  # C7b-48
    r = res("Zorvak Quendel")
    unico, = r.alternativas
    assert indeterminada(r) and r.incertidumbres == ("sin_numero",)
    assert (unico.funcion, unico.estado, unico.literal) == ("tomo_unico", "sin_atribuir", "")


@pytest.mark.parametrize("nombre", CASOS)
def test_resolucion_serializa_a_json_sin_nombre_ni_carpeta(nombre):  # C7b-49
    datos = res(nombre, carpeta="Carpeta Privada 07").a_dict()
    texto = json.dumps(datos, ensure_ascii=False)
    assert json.loads(texto) == datos and "Carpeta" not in texto
    assert not {"nombre", "carpeta", "ruta"} & set(datos)


# ── 12.3 Hallazgos de 7a, protecciones y «N de M» ────────────────────────────────────────────────

def test_resolucion_cifra_letra_pegada_sin_almohadilla_se_conserva_como_alternativa():  # C7b-50
    r = res("Zorvak 12B")
    assert indeterminada(r) and {("12B", "numero_editorial"), ("12B", "candidato")} <= alt(r)


def test_resolucion_anio_argumental_no_se_pierde():  # C7b-51
    r = res("Zorvak #03 Año 2")
    dos, = de(r, "candidato")
    assert num(r.principal) == "03" and dos.literal == "2" and razon(r, dos).regla == "RS-A1"


def test_resolucion_prefijo_vs_numero_equivalente_sintetico():  # C7b-52 (sin equivalente fiel: §12.7, punto 12)
    r = res("12 - Zorvak 2")
    assert num(r.principal) == "2" and [x.literal for x in de(r, "posicion_lectura")] == ["12"]


def test_resolucion_descarte_por_forma_es_revisable():  # C7b-53
    r = res("Zorvak.02")
    x, = de(r, "descartada")
    assert x.detalle["revisable"] is True and razon(r, del_parser(r)).motivo == "cifra_revisable" and ("2", "numero_editorial") in alt(r)


@pytest.mark.parametrize("nombre", ["Zorvak 1998", "Zorvak 30 Aniversario #5", "Zorvak 1080p #3", "Zorvak #7 (32 pags)", "Zorvak (X+66)"])
def test_resolucion_proteccion_firme_no_es_revisable(nombre):  # C7b-54
    r = res(nombre)
    firmes = [x for x in r.lecturas if razon(r, x).regla.startswith("RS-P")]
    assert firmes and not [x for x in firmes if x.detalle.get("revisable")]
    assert not {x.id for x in firmes} & {x.id for x in r.alternativas}


def test_resolucion_prefijo_como_numero_del_parser_se_conserva():  # C7b-55
    r = res("12 Zorvak Vol 02")
    assert indeterminada(r) and ("12", "numero_editorial") in alt(r) and {"numero_o_posicion", "numero_o_volumen"} <= set(r.incertidumbres)


@pytest.mark.parametrize("huella,sha", [("", "b" * 64), ("a" * 64, ""), ("", "")])
def test_sombra_exige_huella_de_ids_y_sha_del_modulo(huella, sha):  # C7b-56
    with pytest.raises(ValueError):
        sombra().informe_sombra([res("Zorvak #1")], huella_ids=huella, sha_modulo=sha)


def test_resolucion_coincidencia_de_parsers_es_una_sola_evidencia():  # C7b-57
    r = res("Zorvak #34")
    evidencia, = [v for v in r.principal.evidencias if v.regla == "RS-C1"]
    assert (r.resolucion, r.incertidumbres, evidencia.fuentes) == ("unica", (), ("7a", "parser_actual"))
    assert mod().fuerza([r.principal, del_parser(r)]) == 1


def test_resolucion_cifra_recuperada_no_se_promueve_a_principal():  # C7b-58
    assert indeterminada(res("Zorvak.02"))


def test_resolucion_proteccion_firme_prevalece_sobre_el_parser_antiguo():  # C7b-59
    r = res("Zorvak 1998")
    x = del_parser(r)
    assert indeterminada(r) and x in r.descartadas and (razon(r, x).regla, razon(r, x).motivo) == ("RS-P1", "es_anio")


def test_resolucion_c2a_y_c2b_se_clasifican_por_separado():  # C7b-60
    informe = sombra().informe_sombra(
        [res("Zorvak 7 Quendel", parser=ParsedComicName(series="Zorvak", issue_number="7")), res("12 Zorvak Vol 02")],
        huella_ids="a", sha_modulo="b")
    assert informe["clases"] == {"C2a": 1, "C2b": 1}


@pytest.mark.parametrize("nombre", ["Zorvak Tomo 3"])
def test_resolucion_tomo_n_funcion_propia_sin_decidir(nombre):  # C7b-61
    r = res(nombre)
    x, = de(r, "tomo")
    assert indeterminada(r) and x.detalle["posibles"] == ["publicacion_numerada", "recopilatorio", "volumen"]
    assert not de(r, "numero_editorial") and not de(r, "volumen")


@pytest.mark.parametrize("nombre", ["Zorvak 3 de 12", "Zorvak 3 of 12"])
def test_nde_m_sin_marcador_numero_candidato_y_total(nombre):  # C7b-69
    r = res(nombre)
    assert (r.resolucion, num(r.principal), r.principal.estado, r.principal.detalle["total_declarado"]) == ("unica", "3", "hipotesis", 12)
    assert razon(r, r.principal).regla == "RS-F2a"


def test_nde_m_corpus_c004_numero_1_total_4():  # C7b-70
    r = res("Zorvak Hexel Dravia 1 de 4")
    assert (num(r.principal), r.principal.detalle["total_declarado"]) == ("1", 4)


def test_nde_m_parte_es_parte_de_total():  # C7b-71
    r = res("Zorvak Parte 3 de 12")
    x, = de(r, "parte")
    assert indeterminada(r) and (num(x), x.detalle["total_declarado"]) == ("3", 12) and not de(r, "numero_editorial")


def test_nde_m_almohadilla_es_numero_explicito_y_total():  # C7b-72
    r = res("Zorvak #3 de 12")
    assert (r.resolucion, num(r.principal), r.principal.estado, r.principal.detalle["total_declarado"]) == ("unica", "3", "observacion", 12)


def test_nde_m_volumen_es_volumen_de_total():  # C7b-73
    r = res("Zorvak Vol 3 de 12")
    x, = de(r, "volumen")
    assert indeterminada(r) and (num(x), x.detalle["total_declarado"]) == ("3", 12) and "numero_o_volumen" in r.incertidumbres


def test_nde_m_parentesis_es_ordinal_secundario_sin_atribuir():  # C7b-74
    r = res("Zorvak #45 (3 de 12)")
    x, = de(r, "candidato")
    assert (r.resolucion, num(r.principal), num(x), x.estado) == ("unica", "45", "3", "sin_atribuir")


def test_nde_m_numero_y_parte_de_total_son_expresiones_distintas():  # C7b-75
    a, b = res("Zorvak #45 - Parte 3 de 12"), res("Zorvak 3 de 12 - Parte 2")
    assert num(a.principal) == "45" and [(num(x), x.detalle["total_declarado"]) for x in de(a, "parte")] == [("3", 12)]
    assert (b.resolucion, num(b.principal), b.principal.detalle["total_declarado"]) == ("unica", "3", 12)
    assert [x.literal for x in de(b, "parte")] == ["Parte 2"]


def test_nde_m_total_declarado_no_prueba_entrega_ni_exhaustividad():  # C7b-76
    r = res("Zorvak 3 de 12")
    assert not [v for x in r.lecturas for v in x.evidencias if "total" in v.tipo or "exhaust" in v.tipo]
    assert "12" not in {n.valor for n in mod().a_numeros_de_archivo(r)}


def test_nde_m_reconocer_estructura_y_atribuir_funcion_son_pasos_distintos():  # C7b-77
    for nombre, regla in (("Zorvak 3 de 12", "RS-F2a"), ("Zorvak Parte 3 de 12", "RS-F2b"), ("Zorvak #3 de 12", "RS-F2c"),
                          ("Zorvak Vol 3 de 12", "RS-F2d"), ("Zorvak #45 (3 de 12)", "RS-F2e"), ("Zorvak #45 - Parte 3 de 12", "RS-F2f")):
        r = res(nombre)
        x, = [x for x in r.lecturas if x.literal == "3 de 12"]
        assert x.evidencias[0].regla == "D11-N-DE-M" and razon(r, x).regla == regla


def test_caso_38b_sin_almohadilla_candidato_integro():  # C7b-78
    r = res("Zorvak 38b")
    x, = de(r, "candidato")
    assert indeterminada(r) and (x.literal, x.detalle["entero"], x.detalle["sufijo"]) == ("38b", 38, "b")
    assert "sufijo_sin_funcion" in r.incertidumbres and razon(r, x).regla == "RS-S3"


def test_caso_22_1_decimal_literal_nunca_22_ni_221():  # C7b-79
    r = res("Zorvak 22.1")
    assert indeterminada(r) and alt(r) == {("22.1", "candidato")} and not {"22", "221"} & {num(x) for x in r.lecturas}


def test_caso_zorvak_02_candidato_numerico_terminal():  # C7b-80
    r = res("Zorvak.02")
    assert ("02", "candidato") in alt(r) and razon(r, de(r, "candidato")[0]).regla == "RS-T2"
    assert not de(res("Zorvak 7 Quendel"), "candidato")


def test_caso_anio_n_25_anual_sin_atribuir():  # C7b-81
    r = res("Zorvak Año 2 #25 - Anual")
    assert indeterminada(r) and "numero_propio_o_serie" in r.incertidumbres and ("25", "numero_editorial") in alt(r)
    assert [razon(r, x).regla for x in de(r, "candidato")] == ["RS-A1"]


# ── 5.0 Condiciones de la arquitectura ───────────────────────────────────────────────────────────

def test_resolucion_no_vuelve_a_tokenizar(monkeypatch):  # C7b-62
    m = mod()
    observadas = {n: observar_numeracion(n) for n in CASOS}
    esperado = {n: res(n).a_dict() for n in CASOS}

    def prohibido(*_a, **_k):
        raise AssertionError("7b no debe volver a observar el nombre")
    monkeypatch.setattr(m, "observar_numeracion", prohibido)
    assert {n: m.resolver_numeracion(n, observada=o).a_dict() for n, o in observadas.items()} == esperado
    assert "re" not in p7a._importaciones(FUENTE) and "fragmentar" not in FUENTE.read_text(encoding="utf-8")


def test_reglas_declarativas_con_identificador_condicion_y_efecto():  # C7b-63
    m = mod()
    ids = [x.id for x in m.CATALOGO]
    assert len(ids) == len(set(ids)) and set(m.REGLAS) <= set(m.CATALOGO)
    for x in m.REGLAS:
        assert callable(x.condicion) and x.efecto.funcion in set(m.Funcion) and x.efecto.motivo in m.MOTIVOS


@pytest.mark.parametrize("nombre", CASOS)
def test_descartes_conservan_evidencia_y_motivo(nombre):  # C7b-64
    r = res(nombre)
    for x in r.descartadas:
        assert x.evidencias and razon(r, x).motivo in mod().MOTIVOS


def test_orden_de_registro_de_reglas_no_decide(monkeypatch):  # C7b-65
    m = mod()
    esperado = {n: res(n).a_dict() for n in CASOS}
    for semilla in range(4):
        reglas = list(m.REGLAS)
        random.Random(semilla).shuffle(reglas)
        monkeypatch.setattr(m, "REGLAS", tuple(reglas))
        assert {n: res(n).a_dict() for n in CASOS} == esperado


def test_metamorfica_permutar_candidatos_resolucion_identica():  # C7b-66
    for nombre in ("Zorvak 99 - 04", "Zorvak #45 (3 de 12)", USA_12):
        o = observar_numeracion(nombre)
        assert len({json.dumps(res(nombre, observada=replace(o, expresiones=p)).a_dict())
                    for p in itertools.islice(itertools.permutations(o.expresiones), 24)}) == 1


def test_sin_puntuaciones_precedencias_explicitas_y_abstencion():  # C7b-67
    m = mod()
    assert [str(p.name) for p in sorted(m.Precedencia)] == ["FIRME", "MARCADOR", "ESTRUCTURA", "FORMA"]
    nombres = [f.name for c in (m.Lectura, m.NumeracionResuelta, m.Razon, m.Evidencia) for f in fields(c)]
    assert not [n for n in nombres if any(t in n for t in ("puntu", "score", "peso", "confian"))]
    for fuente in (FUENTE, FUENTE_CARPETA):
        arbol = ast.parse(fuente.read_text(encoding="utf-8"))
        assert not [n for n in ast.walk(arbol) if isinstance(n, ast.Constant) and isinstance(n.value, float)]
    assert indeterminada(res(REINO))


def test_implementacion_minima_sin_framework_ni_dependencia_nueva():  # C7b-68
    texto = FUENTE.read_text(encoding="utf-8")
    assert len(texto.splitlines()) <= 600
    assert "rebulk" not in (RAIZ / "pyproject.toml").read_text(encoding="utf-8").lower()
    assert not [c for c in ast.walk(ast.parse(texto)) if isinstance(c, ast.ClassDef) and any(t in c.name.lower() for t in ("motor", "engine"))]


def test_representaciones_del_mismo_fragmento_no_son_evidencias_independientes():  # C7b-82
    r = res("Zorvak.02")
    assert len(r.lecturas) == 3 and mod().fuerza(r.lecturas) == 1


@pytest.mark.parametrize("nombre", CASOS)
def test_metamorfica_duplicar_la_representacion_no_cambia_el_resultado(nombre):  # C7b-83
    o = observar_numeracion(nombre)
    assert resultado(res(nombre, observada=replace(o, expresiones=o.expresiones * 2))) == resultado(res(nombre))


def test_duplicar_con_otra_regla_no_cambia_el_resultado():  # C7b-83 (otra representación, no una copia exacta)
    o = observar_numeracion("Zorvak.02")
    otra = [replace(e, regla="CAND-OTRA") for e in o.expresiones if e.funcion_candidata == "candidato"]
    assert resultado(res("Zorvak.02", observada=replace(o, expresiones=(*o.expresiones, *otra)))) == resultado(res("Zorvak.02"))


def test_fuerza_cuenta_fragmentos_independientes():  # C7b-84
    r = res("Zorvak #45 (3 de 12)")
    assert mod().fuerza([r.principal, *de(r, "candidato")]) == 2 > mod().fuerza([r.principal] * 3)


# ── «Tomo» ───────────────────────────────────────────────────────────────────────────────────────

def test_resolucion_tomo_3_es_candidato_sin_elegir_funcion():  # C7b-85
    test_resolucion_tomo_n_funcion_propia_sin_decidir("Zorvak Tomo 3")
    assert {("3", "tomo"), ("3", "numero_editorial")} == alt(res("Zorvak Tomo 3"))


def test_resolucion_tomo_3_con_numero_explicito_12_principal_12():  # C7b-86
    r = res("Zorvak Tomo 3 #12")
    assert r.resolucion == "unica" and num(r.principal) == "12" and [x.literal for x in de(r, "tomo")] == ["3"]


def test_resolucion_tomo_3_de_5_total_no_prueba_entrega():  # C7b-87
    r = res("Zorvak Tomo 3 de 5")
    x, = de(r, "tomo")
    assert indeterminada(r) and (num(x), x.detalle["total_declarado"]) == ("3", 5) and not de(r, "numero_editorial")
    assert {str(n.funcion) for n in mod().a_numeros_de_archivo(r)} == {"desconocida"}


def test_resolucion_volumen_2_y_tomo_3_no_se_funden():  # C7b-88
    r = res("Zorvak Vol 2 Tomo 3")
    assert indeterminada(r) and [num(x) for x in de(r, "tomo")] == ["3"] and [x.literal for x in de(r, "volumen")] == ["Vol 2"]


def test_resolucion_tomo_03_conserva_literal_y_anio():  # C7b-89
    r = res("Zorvak Tomo 03 (1998)")
    assert [x.literal for x in de(r, "tomo")] == ["03"] and [x.literal for x in de(r, "anio")] == ["1998"]


def test_rs_tomo_prevalece_sobre_nde_m_sin_marcador():  # C7b-90
    assert "RS-F2a" not in {z.regla for z in res("Zorvak Tomo 3 de 5").razones}
    assert "RS-F2a" in {z.regla for z in res("Zorvak 3 de 5").razones}


def test_total_declarado_no_es_segunda_evidencia_independiente():  # C7b-91
    r = res("Zorvak Tomo 3 de 5")
    assert mod().fuerza(r.lecturas) == 1


def test_parte_interna_de_d11_no_es_fragmento_de_publicacion():  # C7b-92
    assert not de(res("Zorvak Tomo 3 de 5"), "parte") and not de(res("Zorvak 3 de 5"), "parte")


# ── 12.4 RS-TIT1 ─────────────────────────────────────────────────────────────────────────────────

def prefiere_titulo(r, numero: str) -> bool:
    return (r.resolucion, num(r.principal), r.serie) == ("preferida", numero, "Zorvak 99") and razon(r, r.principal).regla == "RS-TIT1"


NOVENTA = [f"Zorvak 99 - {i:02d}" for i in range(1, 28)]


def test_tit1_carpeta_correlativa_prefiere_titulo_con_cifra_y_numero():  # C7b-93
    rs = carpeta(NOVENTA)
    assert len(rs) == 27 and all(prefiere_titulo(r, f"{i:02d}") for i, r in enumerate(rs, 1))


def test_tit1_nombre_solo_zorvak_99_04_es_indeterminada_con_ambas_lecturas():  # C7b-94
    for r in (res("Zorvak 99 - 04"), *carpeta(["Zorvak 99 - 04"])):
        assert indeterminada(r) and "titulo_o_rango" in r.incertidumbres
        assert {x.detalle["lectura"] for x in r.alternativas if "lectura" in x.detalle} == {"titulo_y_numero", "rango"}


def test_tit1_zorvak_99_99_es_numero_99():  # C7b-95
    r = res("Zorvak 99 - 99")
    assert (r.resolucion, num(r.principal)) == ("unica", "99") and "titulo_o_rango" not in r.incertidumbres


def test_tit1_zorvak_99_100_conserva_rango_y_alternativa():  # C7b-96
    r = res("Zorvak 99 - 100")
    assert indeterminada(r) and "titulo_o_rango" in r.incertidumbres and {("99 - 100", "rango"), ("100", "numero_editorial")} <= alt(r)


def sin_preferencia(nombres) -> bool:
    return all(indeterminada(r) for r in carpeta(nombres))


def test_tit1_rangos_autenticos_de_extremos_distintos_no_se_convierten_en_titulo():  # C7b-97
    nombres = ["Zorvak 01 - 05", "Zorvak 06 - 10", "Zorvak 11 - 15", "Zorvak 16 - 20", "Zorvak 21 - 25"]
    assert sin_preferencia(nombres) and all(de(r, "rango") for r in carpeta(nombres))


def test_tit1_carpeta_heterogenea_no_activa_la_regla():  # C7b-98
    assert sin_preferencia(["Quendel 3 - 01", "Tavira 7 - 02", "Olmeque 9 - 03", "Zorvak 8 - 04"])


def test_tit1_saga_con_segunda_cifra_constante_no_activa_la_regla():  # C7b-99
    assert sin_preferencia([f"Zorvak 99 - 04{c}" for c in ("", " (Quendel)", " (Tavira)", " (Olmeque)")])


def test_tit1_prefijo_de_posicion_no_es_cifra_terminal_de_titulo():  # C7b-100
    rs = carpeta([f"051 - Zorvak #{n}" for n in range(12, 18)])
    assert [(r.resolucion, num(r.principal)) for r in rs] == [("unica", str(n)) for n in range(12, 18)]


def test_tit1_pocos_hermanos_o_de_otra_carpeta_no_activan_la_regla():  # C7b-101
    assert sin_preferencia(NOVENTA[:3])
    a, b = carpeta(NOVENTA[:2]), carpeta(NOVENTA[2:4])
    assert all(indeterminada(r) for r in (*a, *b))


@pytest.mark.parametrize("contrario", ["Zorvak 99 a 104", "Zorvak 99-104"])
def test_tit1_marcador_explicito_de_rango_contra_patron_abstiene(contrario):  # C7b-102
    assert sin_preferencia([*NOVENTA, contrario])


def test_tit1_ausencia_de_titulo_en_catalogo_no_es_evidencia_en_contra():  # C7b-103
    for titulo in (None, "Quendel"):
        assert all(prefiere_titulo(r, f"{i:02d}") for i, r in enumerate(carpeta(NOVENTA, titulo_catalogo=titulo), 1))
    assert prefiere_titulo(carpeta(["Zorvak 99 - 04"], titulo_catalogo="ZORVAK 99")[0], "04")


def test_tit1_patron_de_carpeta_es_una_sola_evidencia_con_cualquier_numero_de_hermanos():  # C7b-104
    corta, larga, doble = carpeta(NOVENTA[:4])[0], carpeta(NOVENTA)[0], carpeta(NOVENTA * 2)[0]
    assert corta.a_dict() == larga.a_dict() == doble.a_dict()
    assert len([v for v in corta.principal.evidencias if v.tipo == "patron_de_carpeta"]) == 1


def test_tit1_permutar_los_nombres_de_la_carpeta_no_cambia_el_resultado():  # C7b-105
    for nombres in (NOVENTA, COLECCION_B, [*NOVENTA, "Quendel 3 - 01"]):
        esperado = dict(zip(nombres, carpeta(nombres), strict=True))
        mezcla = random.Random(7).sample(nombres, len(nombres))
        assert dict(zip(mezcla, carpeta(mezcla), strict=True)) == esperado


def test_tit1_sin_excepciones_por_titulo_concreto():  # C7b-106
    texto = (FUENTE.read_text(encoding="utf-8") + FUENTE_CARPETA.read_text(encoding="utf-8").replace("from __future__ import annotations", "")).lower()
    nombres_del_corpus = {p.lower() for p in cp.PALABRAS_FICTICIAS}
    codigo = {n.value.lower() for n in ast.walk(ast.parse(texto)) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    assert not [c for c in codigo if c in nombres_del_corpus or c in {"99", "zorvak", "zorvak 99"}]
    otra = carpeta([n.replace("Zorvak 99", "Tavira 88") for n in NOVENTA])
    assert all(r.resolucion == "preferida" and r.serie == "Tavira 88" for r in otra)


def test_tit1_preferida_sigue_siendo_hipotesis_y_e4_recibe_desconocida():  # C7b-107
    for r in carpeta(NOVENTA):
        assert r.principal.estado == "hipotesis" and "titulo_o_rango" in r.incertidumbres
        assert {str(n.funcion) for n in mod().a_numeros_de_archivo(r)} == {"desconocida"}


def test_tit1_la_carpeta_no_sale_hacia_ningun_proveedor():  # C7b-108
    uno = carpeta([*NOVENTA, "Quendel Privado"])[0]
    texto = json.dumps(uno.a_dict(), ensure_ascii=False)
    assert "Privado" not in texto and "05" not in texto
    test_resolucion_y_adaptador_son_puros_sin_modelo()


def test_tit1_continuidad_097_a_101_cruza_99_100_sin_confundir_rango():  # C7b-109
    numeros = ["097", "098", "099", "100", "101"]
    for n, r in zip(numeros, carpeta([f"Zorvak 99 - {n}" for n in numeros]), strict=True):
        assert num(r.principal) == n and r.resolucion in (("preferida",) if n != "099" else ("preferida", "unica"))


@pytest.mark.parametrize("nombres", [
    NOVENTA[:3], [*NOVENTA[:3], "Zorvak 99 - 03 (Quendel)"], ["Zorvak 99 - 01", "Zorvak 99 - 02", "Zorvak 99 - 04", "Zorvak 99 - 05"]],
    ids=["3 archivos", "3 valores", "sin 3 consecutivos"])
def test_tit1_umbrales_minimos_4_archivos_4_valores_3_consecutivos(nombres):  # C7b-110
    assert sin_preferencia(nombres) and not sin_preferencia(NOVENTA[:4])


def test_tit1_copias_identicas_no_refuerzan():  # C7b-111
    assert sin_preferencia(NOVENTA[:3] * 4) and sin_preferencia([*NOVENTA[:3], NOVENTA[0] + ".cbr", NOVENTA[0] + ".cbz"])


# ── 12.5 RS-COL1 / RS-COL2 ───────────────────────────────────────────────────────────────────────

def comprobar_coleccion(r, tomo: str, interno: str) -> None:
    x, = de(r, "tomo")
    y, = [y for y in de(r, "candidato") if y.detalle.get("papel") == "orden_interno"]
    assert (num(x), x.estado, razon(r, x).regla) == (tomo, "hipotesis", "RS-COL1")
    assert (num(y), razon(r, y).regla) == (interno, "RS-COL2")


def test_col1_numero_tras_la_serie_es_tomo_de_la_coleccion():  # C7b-112
    assert [num(x) for x in de(res(REINO), "tomo")] == ["18"]


def test_col2_cifra_final_tras_el_titulo_del_arco_es_orden_interno():  # C7b-113
    comprobar_coleccion(res(REINO), "18", "03")


def test_col2_el_orden_interno_no_desplaza_el_tomo():  # C7b-114
    r = res(REINO)
    assert indeterminada(r) and {("18", "tomo"), ("03", "candidato")} <= alt(r)


def test_col2_un_anio_tras_la_serie_es_hipotesis_de_titulo_no_entrega():  # C7b-115
    for nombre in ("Zorvak 22 - 1948", "Zorvak 22 - 1948 (2015)"):
        r = res(nombre)
        assert indeterminada(r) and [num(x) for x in de(r, "tomo")] == ["22"]
        assert "1948" not in {n for n, _ in alt(r)}
        papeles = {x.literal: x.detalle.get("papel") for x in de(r, "anio")}
        assert papeles["1948"] == "posible_titulo" and papeles.get("2015", "anio_de_edicion") == "anio_de_edicion"


def test_col1_col2_segunda_variante_enemigo_oculto():  # C7b-116
    comprobar_coleccion(res(ENEMIGO), "35", "03")


@pytest.mark.parametrize("nombre,numero", [(REINO, "18"), (ENEMIGO, "35")])
def test_col_el_numero_del_parser_no_se_pierde_i4(nombre, numero):  # C7b-117
    r = res(nombre)
    assert del_parser(r).literal == numero and (numero, "numero_editorial") in alt(r)


def test_col_el_anio_gana_a_rs_tit1_con_cuatro_anios_correlativos():  # C7b-118
    for r in carpeta([f"Zorvak 22 - {a}" for a in range(1945, 1949)]):
        assert indeterminada(r) and razon(r, del_parser(r)).regla == "RS-P1"


def test_col_sin_palabras_de_titulo_no_activa_col2():  # C7b-119
    assert not {"RS-COL1", "RS-COL2"} & {z.regla for z in res("Zorvak 99 - 04").razones}


def test_col_no_hay_excepciones_por_titulo_concreto():  # C7b-120
    otra = carpeta([n.replace("Zorvak", "Tavira").replace("El Reino Perdido", "La Torre Hueca") for n in COLECCION_B])
    assert [(num(r.principal), str(r.resolucion)) for r in otra] == [(str(n), "preferida") for n in range(17, 23)]


def test_col_la_lectura_es_hipotesis_y_e4_recibe_desconocida():  # C7b-121
    for r in (res(REINO), *carpeta(COLECCION_B)):
        assert de(r, "tomo")[0].estado == "hipotesis"
        assert {str(n.funcion) for n in mod().a_numeros_de_archivo(r)} <= {"desconocida", "anio"}


def test_tit1_primera_cifra_constante_y_segunda_correlativa_prefiere_titulo():  # C7b-122
    assert all(prefiere_titulo(r, f"{i:02d}") for i, r in enumerate(carpeta(NOVENTA[:4]), 1))


def test_col_primera_cifra_correlativa_y_segunda_reiniciada_por_arco_prefiere_col1_col2():  # C7b-123
    rs = carpeta(COLECCION_B)
    assert [(str(r.resolucion), num(r.principal), str(r.principal.funcion)) for r in rs] == [("preferida", str(n), "tomo") for n in range(17, 23)]
    assert all(razon(r, r.principal).regla == "RS-COL1" and r.principal.ambito == "publicacion" for r in rs)
    comprobar_coleccion(rs[0], "17", "02")


def test_col_marcadores_explicitos_de_tomo_y_parte_prevalecen_sobre_el_patron():  # C7b-124
    for i, r in enumerate(carpeta([f"Zorvak Tomo 99 - Parte {i:02d}" for i in range(1, 5)]), 1):
        x, = de(r, "tomo")
        assert indeterminada(r) and num(x) == "99" and razon(r, x).regla == "RS-TOMO"
        assert [y.literal for y in de(r, "parte")] == [f"Parte {i:02d}"]


def test_col_ambas_cifras_progresan_sin_subtitulo_es_indeterminada():  # C7b-125
    nombres = [f"Zorvak {n} - {n - 15:02d}" for n in range(17, 23)]
    assert sin_preferencia(nombres) and all(len(r.alternativas) >= 2 for r in carpeta(nombres))


@pytest.mark.parametrize("nombres", [[f"Zorvak 22 - {a}" for a in range(1945, 1949)], [f"Zorvak {a}" for a in range(1945, 1949)],
                                     [f"Zorvak {n} - {a}" for n, a in zip(range(17, 21), range(1945, 1949), strict=True)]])
def test_col_cuatro_anios_consecutivos_nunca_se_convierten_en_entregas(nombres):  # C7b-126
    for r, anio in zip(carpeta(nombres), range(1945, 1949), strict=True):
        assert [x.literal for x in de(r, "anio")] == [str(anio)]
        assert str(anio) not in {num(x) for x in (r.principal, *r.alternativas) if x}


def test_col_una_observacion_contextual_no_se_cuenta_dos_veces_via_tit1_y_col1():  # C7b-127
    for nombres in (NOVENTA, COLECCION_B, [*NOVENTA, *COLECCION_B]):
        for r in carpeta(nombres):
            contexto = [v for x in r.lecturas for v in x.evidencias if v.tipo == "patron_de_carpeta"]
            assert len(contexto) <= 1


def test_col_dos_colecciones_mezcladas_en_una_carpeta_no_se_refuerzan():  # C7b-128
    assert sin_preferencia([*COLECCION_B[:3], *(n.replace("Zorvak", "Quendel") for n in COLECCION_B[3:])])


@pytest.mark.parametrize("sep", ["-", " - "])
def test_col_carpeta_de_recopilatorios_con_rangos_sucesivos_conserva_los_intervalos(sep):  # C7b-129
    nombres = [f"Zorvak {a:02d}{sep}{a + 3:02d}" for a in range(1, 21, 4)]
    assert sin_preferencia(nombres) and all(de(r, "rango") and not de(r, "tomo") for r in carpeta(nombres))


@pytest.mark.parametrize("nombres", [
    [COLECCION_B[0], COLECCION_B[1], COLECCION_B[5]],
    ["Zorvak 17 - Reino 01", "Zorvak 17 - Torre 01", "Zorvak 18 - Reino 02", "Zorvak 19 - Reino 03"],
    ["Zorvak 17 - Reino 01", "Zorvak 18 - Reino 02", "Zorvak 20 - Torre 01", "Zorvak 21 - Torre 02"],
    ["Zorvak 17 - Reino 01", "Zorvak 18 - Reino 02", "Quendel 19 - Torre 01", "Tavira 20 - Torre 02"],
    COLECCION_B[:5],
    [*COLECCION_B, "Zorvak Tomo 17 - La Torre Hueca", "Zorvak Tomo 18 - La Torre Hueca"]],
    ids=["3 archivos", "3 valores", "sin 3 consecutivos", "titulo no comun", "sin segunda estructura", "marcadores contradictorios"])
def test_col1_condiciones_provisionales_una_prueba_por_umbral(nombres):  # C7b-130
    for n, r in zip(nombres, carpeta(nombres), strict=True):
        assert indeterminada(r) and de(r, "tomo"), n


def _con_hermanos(*otros: str) -> tuple[list, list]:
    """Las seis resoluciones de la colección con y sin otros archivos en la carpeta."""
    return list(carpeta(COLECCION_B)), list(carpeta([*COLECCION_B, *otros]))[:len(COLECCION_B)]


@pytest.mark.parametrize("otro", [
    "Zorvak Tomo 8", "Zorvak Tomo 23", "Zorvak Tomo 18", "Zorvak Tomo 08 - La Torre Hueca", "Zorvak Tomo 18 - El Reino Perdido",
    "Zorvak TOMO 18 - El Reino Perdido 03 (Tavira) [Digital].cbr", "Zorvak Tomo 18 - El Reino Perdido.cbz", "Zorvak Tomo 22 - 1948"])
def test_col1_hermano_con_tomo_compatible_no_cambia_las_preferencias(otro):  # C7b-134
    antes, despues = _con_hermanos(otro)
    assert antes == despues and all(r.resolucion == "preferida" for r in despues)


@pytest.mark.parametrize("otro", ["Zorvak 17-20", "Zorvak 17 - 20", "Zorvak 01-04", "Zorvak Vol 2", "Zorvak Parte 3"])
def test_col1_recopilatorio_aislado_no_invalida_la_coleccion(otro):  # C7b-135
    antes, despues = _con_hermanos(otro)
    assert antes == despues and all(r.resolucion == "preferida" for r in despues)


@pytest.mark.parametrize("marca", ["(Tomo 5)", "(Vol 2)"])
def test_col1_marcador_contradictorio_propio_solo_protege_ese_archivo(marca):  # C7b-136
    antes, despues = _con_hermanos(malo := f"Zorvak 23 - El Reino Perdido 07 {marca}")
    r = carpeta([*COLECCION_B, malo])[-1]
    assert antes == despues and indeterminada(r) and ("23", "tomo") in alt(r)
    assert sin_preferencia([*COLECCION_B[2:5], malo])
    assert carpeta([*COLECCION_B, "Zorvak 23 - El Reino Perdido 07 (Tomo 23)"])[-1].resolucion == "preferida"


@pytest.mark.parametrize("otro", [
    "Zorvak Tomo 18 - La Torre Hueca", "Zorvak Vol 18 - La Torre Hueca", "Zorvak Tomo 03 - El Reino Perdido", "Zorvak #18", "Zorvak 18 - La Torre Hueca 01"],
    ids=["a tomo", "a volumen", "b", "c", "d"])
def test_col1_un_solo_numero_en_conflicto_se_protege_sin_bloquear_el_resto(otro):  # C7b-137
    antes, despues = _con_hermanos(otro)
    assert indeterminada(despues[1]) and ("18", "tomo") in alt(despues[1])
    assert despues[:1] + despues[2:] == antes[:1] + antes[2:]
    assert carpeta([*COLECCION_B, otro])[-1].resolucion != "preferida"


@pytest.mark.parametrize("otros", [
    ("Zorvak Tomo 17 - La Torre Hueca", "Zorvak Tomo 18 - La Torre Alta"), ("Zorvak Tomo 02 - El Reino Perdido", "Zorvak Tomo 03 - El Reino Perdido"),
    ("Zorvak #17", "Zorvak #18"), ("Zorvak 17 - La Torre Hueca 01", "Zorvak 18 - La Torre Hueca 02"), ("Zorvak 13-18", "Zorvak 19-24")],
    ids=["a", "b", "c", "d", "e"])
def test_col1_dos_sistemas_incompatibles_impiden_la_preferencia(otros):  # C7b-138
    assert not [r for r in carpeta([*COLECCION_B, *otros]) if r.resolucion == "preferida"]


def test_col1_orden_y_duplicados_no_cambian_el_resultado_con_hermanos_marcados():  # C7b-139
    for otros in (("Zorvak Tomo 8",), ("Zorvak #18",), ("Zorvak #17", "Zorvak #18"), ("Zorvak 17-20",), ("Zorvak Tomo 18 - La Torre Hueca",)):
        nombres = [*COLECCION_B, *otros]
        esperado = dict(zip(nombres, carpeta(nombres), strict=True))
        mezcla = random.Random(3).sample(nombres * 2, len(nombres) * 2)
        assert all(esperado[n] == r for n, r in zip(mezcla, carpeta(mezcla), strict=True))


def test_col1_lo_protegido_no_completa_los_umbrales():  # C7b-140
    cuatro = ["Zorvak 17 - El Reino Perdido 01", "Zorvak 18 - El Reino Perdido 02", "Zorvak 19 - El Reino Perdido 03", "Zorvak 20 - La Torre Hueca 01"]
    assert not sin_preferencia(cuatro) and sin_preferencia([*cuatro, "Zorvak Tomo 8"]) is False
    assert not [r for r in carpeta([*cuatro, "Zorvak #18"]) if r.resolucion == "preferida"]


# ── 12.6 Edición original y contenidos recopilados ───────────────────────────────────────────────

def test_integracion_rango_usa_1_12_no_da_numero_editorial_espanol():  # C7b-131
    r = res(USA_12)
    x, = de(r, "rango_contenidos")
    v, = de(r, "volumen")
    assert indeterminada(r) and not [y for y in r.lecturas if y.funcion == "numero_editorial" and y.ambito == "publicacion"]
    assert (x.literal, x.ambito) == ("1-12", "recopilatorio") and (num(v), v.ambito, v.estado) == ("2", "edicion_original", "hipotesis")
    assert set(r.incertidumbres) == {"edicion_original_sin_numero_editorial", "composicion_recopilatorio"}


def test_integracion_rango_usa_1_5_no_da_numero_editorial_espanol():  # C7b-132
    r = res(USA_5)
    x, = de(r, "rango_contenidos")
    assert indeterminada(r) and (x.literal, x.ambito) == ("1-5", "recopilatorio") and "composicion_recopilatorio" in r.incertidumbres


def test_integracion_ambito_no_se_confunde_con_sistema():  # C7b-133
    r = res("Zorvak [ZVv2 #2 USA]")
    x, = de(r, "numero_edicion_original")
    assert indeterminada(r) and (x.literal, x.ambito, x.sistema) == ("2", "edicion_original", "desconocido")
    for nombre in ("Zorvak #2", "Zorvak #2 [USA]"):  # el marcador de otro grupo no basta
        p = res(nombre).principal
        assert (p.funcion, p.ambito, p.sistema) == ("numero_editorial", "publicacion", "desconocido")
    assert not de(res("Zorvak [ZVv2] #2"), "volumen")  # sin numeración original en el grupo, el `v2` no se recupera
    assert de(res("Zorvak (#2 edición original)"), "numero_edicion_original")
    h = res("Zorvak [ZVv2 #2 USA]", parser=ParsedComicName(series="Zorvak", issue_number="2"))
    assert indeterminada(h) and del_parser(h).ambito == "edicion_original" and del_parser(h) in h.alternativas


# ── 12.8 Cifra suelta pegada a un año del título ─────────────────────────────────────────────────

ANIO_N = "061.- Zorvak_2001_07(Quendel)"


def sin_elegir(r, numero: str) -> bool:
    return indeterminada(r) and (numero, "candidato") in alt(r) and not de(r, "numero_editorial")


def test_anio_en_titulo_y_cifra_suelta_se_abstiene():  # C7b-141
    r = res(ANIO_N)
    x, = de(r, "candidato")
    assert sin_elegir(r, "07") and alt(r) == {("07", "candidato")} and x.estado == "sin_atribuir"
    assert set(r.incertidumbres) == {"numero_o_posicion", "sin_numero"} and razon(r, x).regla == "RS-ANIO-N"
    assert [(num(y), y.funcion) for y in r.descartadas] == [("2001", "descartada"), ("2001", "numero_editorial")]
    assert [num(y) for y in de(r, "posicion_lectura")] == ["061"]
    assert {(n.valor, str(n.funcion)) for n in mod().a_numeros_de_archivo(r)} == {("061", "posicion_lectura"), ("07", "desconocida")}


@pytest.mark.parametrize("nombre,numero", [
    ("Zorvak_2001_07(Quendel)", "07"), ("061 - Zorvak 2001 07 (Quendel)", "07"), ("061.- Zorvak_2099_07(Quendel)", "07"),
    ("Zorvak 2001 - 07", "07"), ("061.- Zorvak_2001_345(Quendel)", "345"), *((f"{n + 60:03d}.- Tavira_1994_{n:02d}(Olmeque)", f"{n:02d}") for n in range(1, 13)),
])
def test_anio_en_titulo_misma_forma_misma_abstencion(nombre, numero):  # C7b-142
    assert sin_elegir(res(nombre), numero)


@pytest.mark.parametrize("nombre,numero", [
    ("Zorvak 1976 02 [Quendel]", "02"), ("Zorvak 1976 10 [Quendel]", "10"), ("Zorvak 2099 07", "07"), ("Zorvak 2001 345", "345"),
    ("Zorvak (2001) 07", "07"), ("061.- Zorvak (2001) 07", "07"), ("Zorvak (2001-07) 12 (digital)", "12"), ("061.- Zorvak_07(Quendel)", "07"),
    ("Zorvak - 01 - Editorial - 2021", "01"), ("Zorvak 2001 Quendel 07", "07"), ("Zorvak 2001 #07", "07"), ("Zorvak 1998", None),
])
def test_anio_en_titulo_no_penaliza_numeros_legitimos(nombre, numero):  # C7b-143
    r = res(nombre)
    assert num(r.principal) == numero and (r.resolucion == "unica") == (numero is not None)
    assert "RS-ANIO-N" not in {z.regla for z in r.razones}


def test_anio_en_titulo_un_marcador_devuelve_el_numero():  # C7b-144
    assert sin_elegir(res(ANIO_N), "07")
    for otro in (ANIO_N.replace("_07", "_#07"), ANIO_N.replace("_2001", "")):
        r = res(otro)
        assert r.resolucion == "unica" and num(r.principal) == "07"


def test_anio_en_titulo_en_carpeta_tampoco_se_prefiere():  # C7b-145
    rs = carpeta([f"{n + 60:03d}.- Zorvak_2001_{n:02d}(Quendel)" for n in range(1, 7)])
    assert all(sin_elegir(r, f"{n:02d}") for n, r in enumerate(rs, 1))


# ── Contrato (§3) ────────────────────────────────────────────────────────────────────────────────

def test_contrato_errores_de_entrada():  # §3
    with pytest.raises(ValueError):
        res("Zorvak #1", observada=observar_numeracion("Quendel Tavira #22"))
    for args in ({"nombre": 7}, {"nombre": "x", "carpeta": 7}, {"nombre": "x", "observada": "x"}, {"nombre": "x", "parser": "x"}):
        with pytest.raises(TypeError):
            mod().resolver_numeracion(args.pop("nombre"), **args)
    with pytest.raises(TypeError):
        carpeta("Zorvak #1")


def test_contrato_expresion_de_7a_no_se_modifica():  # §10.2
    o = observar_numeracion("Zorvak #34B")
    antes = [e.a_dict() for e in o.expresiones]
    res("Zorvak #34B", observada=o)
    assert [e.a_dict() for e in o.expresiones] == antes and isinstance(o.expresiones[0], Expresion)
    assert parse_comic_filename("Zorvak #34B").issue_number == "34B"
