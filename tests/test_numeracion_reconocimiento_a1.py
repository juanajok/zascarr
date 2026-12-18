# ruff: noqa: E501
"""BL-INT7a.1: ampliación del reconocimiento numérico de `observar_numeracion` (enmienda aditiva de 7a).

Especificación: `docs/design/especificacion-BL-INT7a1.md` (criterios C-A1-01…54 y metamórficas M-1…M-8; enmiendas N y O).
Todos los nombres son sintéticos. Cada prueba lleva el id de su criterio en el comentario.
Convención de la spec: «A» = comportamiento actual conocido (NO es contrato; ninguna prueba lo afirma, C-A1-49);
«D» = resultado deseado aprobado (es lo que se comprueba aquí). Las formas que ya hoy son correctas se prueban como regresión.
"""
from __future__ import annotations

import ast
import hashlib
import importlib
import json
import re
from dataclasses import asdict
from pathlib import Path

import pytest

from tests import _corpus_parser as cp
from zascarr.utils.naming import parse_comic_filename

RAIZ = Path(__file__).resolve().parents[1]
FUENTE = RAIZ / "src" / "zascarr" / "core" / "numeracion.py"
PRUEBAS_7A = RAIZ / "tests" / "test_numeracion_observada.py"
INSTANTANEA_PARSEO = cp.DIR_CORPUS / "parser-instantanea-int7a.json"
INSTANTANEA_SALIDA = cp.DIR_CORPUS / "numeracion-instantanea-a1.json"

ESTADOS = {"observacion", "hipotesis", "sin_atribuir"}
#: Huella (SHA-256) de la suite de 7a: la ampliación no la edita (C-A1-32).
HUELLA_PRUEBAS_7A = "0a0c883b2e6f70aad57e996afe4230976c82ae08f53adedb381be35e0277e3bb"
#: Reglas nuevas de 7a.1 (para las propiedades metamórficas y de estado).
REGLAS_NUEVAS = {"AMB-RANGO-DECRECIENTE", "AMB-CIFRAS-GUION", "AMB-RANGO-INICIAL", "D8-V-CORTO", "P1-INTERCALADO",
                 "CAND-CIFRA-LETRA", "CAND-DECIMAL", "CAND-PUNTO", "VOC-TOMO", "P7A-URL"}


def obs(nombre: str, carpeta: str | None = None):
    mod = importlib.import_module("zascarr.core.numeracion")
    return mod.observar_numeracion(nombre, carpeta=carpeta)


def de(o, funcion: str, regla: str | None = None):
    return [e for e in o.expresiones if e.funcion_candidata == funcion and (regla is None or e.regla == regla)]


def uno(o, funcion: str, regla: str | None = None):
    xs = de(o, funcion, regla)
    assert len(xs) == 1, f"{funcion}/{regla}: {[x.literal for x in xs]}"
    return xs[0]


def literales(o, funcion: str, regla: str | None = None) -> list[str]:
    return [e.literal for e in de(o, funcion, regla)]


def motivos(o) -> dict[str, str]:
    return {d.literal: d.detalle["motivo"] for d in o.descartados}


def clase(o, ignorar: tuple[str, ...] = ()) -> list[tuple]:
    """Clasificación sin literal ni posición: función, estado, regla y los datos que identifican la forma."""
    claves = ("base_inicio", "base_fin", "sufijo_fin", "entero", "valor", "total", "parte", "de", "motivo", "posibles", "marca")
    return [(e.funcion_candidata, e.estado, e.regla, tuple((k, str(e.detalle[k])) for k in claves if k in e.detalle))
            for e in o.expresiones if e.funcion_candidata not in ignorar]


# ── 3.1 Rangos (P0-1) y enmienda N ───────────────────────────────────────────────────────────────

RANGOS = [("Zorvak 164 - 169", 164, 169, "-"), ("Zorvak 164 – 169", 164, 169, "-"), ("Zorvak 164 al 169", 164, 169, "al"),
          ("Zorvak 164 AL 169", 164, 169, "al"), ("Zorvak núm. 164 al 169", 164, 169, "al"),
          ("Zorvak 01 al 12", 1, 12, "al"), ("Zorvak #1 al 5 USA", 1, 5, "al")]


@pytest.mark.parametrize("nombre,x,y,sep", RANGOS)
def test_a1_rango_con_espacios_y_con_al_es_rango(nombre, x, y, sep):  # C-A1-01
    r = uno(obs(nombre), "rango")
    assert (r.estado, r.regla) == ("observacion", "D10-RANGO")
    assert (r.detalle["base_inicio"], r.detalle["base_fin"], r.detalle["separador"]) == (x, y, sep)


@pytest.mark.parametrize("nombre,x,y,sep", RANGOS)
def test_a1_rango_no_elige_ningun_extremo_r4(nombre, x, y, sep):  # C-A1-02
    o = obs(nombre)
    assert o.numero_escrito is None and o.base is None
    extremos = {o.rango.detalle["inicio"], o.rango.detalle["fin"]}
    assert [e for e in o.expresiones if e.literal in extremos] == []


def test_a1_rango_conserva_literal_posicion_y_separador_al():  # C-A1-03
    nombre = "Zorvak 164 al 169"
    r = uno(obs(nombre), "rango")
    assert (r.literal, nombre[r.inicio:r.fin]) == ("164 al 169", "164 al 169")
    assert (r.detalle["inicio"], r.detalle["fin"], r.detalle["separador"]) == ("164", "169", "al")


@pytest.mark.parametrize("nombre", ["Zorvak 1 - 2008", "Zorvak 12 - 2008", "Zorvak 2000 - 2005", "Zorvak 3 al 3",
                                    "Zorvak 12 - Tavira 14"])
def test_a1_rango_negativos_no_cambian(nombre):  # C-A1-04
    o = obs(nombre)
    assert de(o, "rango") == []
    assert not [e for e in o.expresiones if e.regla.startswith("AMB-")]


@pytest.mark.parametrize("nombre,funcion_sufijo", [("Zorvak 164-169", None), ("Zorvak #12 - 14", None), ("Zorvak 12 a 14", None),
                                                   ("Zorvak 049-051a", "sin_atribuir"), ("Zorvak 049 - 051a", "sin_atribuir")])
def test_a1_rango_formas_vigentes_identicas(nombre, funcion_sufijo):  # C-A1-05
    r = uno(obs(nombre), "rango")
    assert (r.regla, r.detalle["funcion_sufijo"]) == ("D10-RANGO", funcion_sufijo)
    if funcion_sufijo:
        assert (r.detalle["sufijo_fin"], r.detalle["fin"]) == ("a", "051a")
    assert uno(obs("Zorvak 12 a 14"), "rango").detalle["separador"] == "a"


@pytest.mark.parametrize("nombre", ["Zorvak 164- 169", "Zorvak 164 -169"])
def test_a1_rango_asimetrico_es_el_mismo_rango(nombre):  # C-A1-44 (enmienda N)
    o = obs(nombre)
    assert clase(o) == clase(obs("Zorvak 164-169"))
    assert o.rango.literal == nombre[7:] and o.numero_escrito is None


@pytest.mark.parametrize("nombre,a,b", [("Zorvak 169 - 164", "169", "164"), ("Zorvak 169 al 164", "169", "164")])
def test_a1_rango_decreciente_se_conserva_ambiguo_sin_promover(nombre, a, b):  # C-A1-45
    o = obs(nombre)
    xs = de(o, "candidato", "AMB-RANGO-DECRECIENTE")
    assert [x.literal for x in xs] == [a, b] and {x.estado for x in xs} == {"sin_atribuir"}
    assert xs[0].detalle["orden"] == "decreciente"
    assert o.numero_escrito is None and de(o, "rango") == [] and de(o, "base") == []


def test_a1_tres_cifras_con_guion_no_selecciona_la_ultima():  # C-A1-46
    o = obs("Zorvak 12 - 14 - 16")
    xs = de(o, "candidato", "AMB-CIFRAS-GUION")
    assert [x.literal for x in xs] == ["12", "14", "16"] and {x.estado for x in xs} == {"sin_atribuir"}
    assert o.numero_escrito is None and de(o, "rango") == []


def test_a1_rango_entre_corchetes_mantiene_la_proteccion():  # C-A1-47
    o = obs("Zorvak [164 - 169]")
    assert motivos(o) == {"164": "etiqueta-con-cifra", "169": "etiqueta-con-cifra"}
    assert de(o, "rango") == [] and de(o, "candidato") == [] and o.numero_escrito is None


def test_a1_rango_al_principio_conserva_prefijo_y_ambas_cifras():  # C-A1-48
    o = obs("051 - 052 Zorvak")
    p = uno(o, "posicion_lectura")
    assert (p.literal, p.estado, p.regla) == ("051", "hipotesis", "POS-SEP")
    a = uno(o, "candidato", "AMB-RANGO-INICIAL")
    assert (a.literal, a.estado) == ("052", "sin_atribuir")
    assert de(o, "rango") == [] and o.numero_escrito is None
    o2 = obs("051 - Zorvak")  # sin otra cifra con la que competir: A5/C-52, como hoy
    assert de(o2, "posicion_lectura") == [] and uno(o2, "candidato").regla == "POS-CANDIDATO"


# ── 3.2 `v2` (P0-2) ──────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("nombre,forma", [("Zorvak v2 #05", "v"), ("Zorvak V2 05", "v"), ("Zorvak v.2 #05", "v."), ("Zorvak v2", "v")])
def test_a1_v_corta_es_candidato_a_volumen(nombre, forma):  # C-A1-06
    o = obs(nombre)
    v = uno(o, "volumen")
    assert (v.estado, v.regla, v.detalle["entero"], v.detalle["forma"]) == ("hipotesis", "D8-V-CORTO", 2, forma)
    assert o.volumen == 2 and "2" not in motivos(o)


@pytest.mark.parametrize("nombre", ["Zorvak v2.0 05", "Zorvak v1.2.3 05", "Zorvak (v2) 05", "Zorvak [v2] 05", "Zorvak v2b 05",
                                    "Zorvak dv2 05", "Zorvak-v2 05", "Zorvak 3v2 05"])
def test_a1_v_corta_negativos(nombre):  # C-A1-07
    assert de(obs(nombre), "volumen") == []


def test_a1_v_corta_negativos_conservan_su_proteccion_actual():  # C-A1-07 (Q-4)
    assert motivos(obs("Zorvak (v2) 05"))["2"] == "cifra-pegada-a-letra"
    assert motivos(obs("Zorvak [v2] 05"))["2"] == "cifra-pegada-a-letra"  # igual que hoy (A = D)


def test_a1_v_corta_no_sustituye_a_vol_ni_genera_numero():  # C-A1-08
    v = uno(obs("Zorvak Vol 2 #05"), "volumen")
    assert (v.estado, v.regla) == ("observacion", "D8-VOL")
    o = obs("Zorvak v2 Vol 3")
    assert sorted(e.regla for e in de(o, "volumen")) == ["D8-VOL", "D8-V-CORTO"][::-1]
    o = obs("Zorvak v2 #05")
    assert (o.numero_escrito, o.base) == ("05", 5)


# ── 3.3 Anuales y especiales (P0-3) ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("nombre,de_", [("Zorvak Annual 2008 #3", "anual"), ("Zorvak Anual 2008 #3", "anual"),
                                        ("Zorvak Especial 2008 #3", "especial"), ("Zorvak Special 2008 #3", "especial")])
def test_a1_anual_y_especial_con_anio_intercalado(nombre, de_):  # C-A1-09
    o = obs(nombre)
    t = uno(o, "tipo")
    assert (t.estado, t.detalle["valor"]) == ("hipotesis", de_)
    a = uno(o, "anio")
    assert (a.literal, a.estado, a.regla) == ("2008", "observacion", "P1-INTERCALADO")
    p = uno(o, "numero_propio")
    assert (p.literal, p.estado, p.regla, p.detalle["de"], p.detalle["con_anio"]) == ("3", "hipotesis", "D7-PROPIO", de_, True)
    assert o.numero_escrito is None and "2008" not in motivos(o)


@pytest.mark.parametrize("nombre", ["Zorvak Special #3", "Zorvak Especial #3"])
def test_a1_special_con_almohadilla_es_numero_propio(nombre):  # C-A1-10
    o = obs(nombre)
    assert (uno(o, "tipo").estado, uno(o, "tipo").detalle["valor"]) == ("hipotesis", "especial")
    p = uno(o, "numero_propio")
    assert (p.literal, p.estado, p.regla) == ("3", "hipotesis", "D7-PROPIO")


def test_a1_anual_especial_negativos():  # C-A1-11
    for nombre in ("Zorvak Special Forces #3", "Zorvak Specialty #3", "Zorvak Anualidad 2008 #3"):
        o = obs(nombre)
        assert de(o, "tipo") == [] and de(o, "numero_propio") == [] and o.numero_escrito == "3", nombre
    o = obs("Zorvak Anual 2008")
    assert de(o, "numero_propio") == [] and uno(o, "anio").literal == "2008"
    o = obs("Zorvak #12 Anual 2008")
    assert o.numero_escrito == "12" and de(o, "numero_propio") == []
    o = obs("Zorvak Quendel 2099 #12")
    assert de(o, "tipo") == [] and o.numero_escrito == "12"
    assert de(obs("Zorvak Anual 2008 3"), "numero_propio") == []


def test_a1_anual_formas_vigentes_identicas():  # C-A1-12
    o = obs("Zorvak Annual 05 (1995)")
    assert (uno(o, "numero_propio").literal, uno(o, "anio").regla) == ("05", "P1-PAR")
    assert uno(obs("Zorvak Anual 2"), "numero_propio").literal == "2"
    o = obs("Zorvak 2008 Annual #3")
    assert (uno(o, "numero_propio").literal, uno(o, "tipo").detalle["valor"], uno(o, "anio").literal) == ("3", "anual", "2008")


def test_a1_anual_pasa_de_numero_escrito_a_propio():  # C-A1-13
    for nombre in ("Zorvak Annual 2008 #3", "Zorvak Special #3"):
        o = obs(nombre)
        assert o.numero_escrito is None and o.base is None, nombre


# ── 3.4 «Tomo» (enmienda M, contrato propio) ─────────────────────────────────────────────────────

def test_a1_tomo_3_conserva_literal_y_funcion_tomo():  # C-A1-39 (7b C-73)
    o = obs("Zorvak Tomo 3")
    t = uno(o, "tipo")
    assert (t.literal, t.estado, t.regla, t.detalle["valor"]) == ("Tomo", "hipotesis", "VOC-TOMO", "tomo")
    n = uno(o, "tomo")
    assert (n.literal, n.estado, n.regla, n.detalle["entero"]) == ("3", "hipotesis", "VOC-TOMO", 3)
    assert o.numero_escrito is None and o.base is None


def test_a1_tomo_ya_no_es_numero_escrito():  # C-A1-15 (7b C-75)
    o = obs("Zorvak Tomo 3")
    assert o.numero_escrito is None and o.volumen is None and uno(o, "tomo").literal == "3"
    assert "3" not in motivos(o)
    v = uno(obs("Zorvak Vol 2"), "volumen")
    assert (v.regla, v.detalle["entero"]) == ("D8-VOL", 2)


def test_a1_tomo_con_numero_explicito_conserva_ambos():  # C-A1-40 (7b C-80)
    o = obs("Zorvak Tomo 3 #12")
    assert uno(o, "tomo").literal == "3"
    assert (o.numero_escrito, o.base, uno(o, "numero_escrito").regla) == ("12", 12, "D3-ALMOHADILLA")
    assert "3" not in motivos(o)


def test_a1_tomo_de_m_conserva_total_declarado():  # C-A1-41 (7b C-81; Q-13: la entrega de D11 no cambia)
    o = obs("Zorvak Tomo 3 de 5")
    e = uno(o, "entrega")
    assert (e.literal, e.regla, e.detalle["parte"], e.detalle["total"]) == ("3 de 5", "D11-N-DE-M", 3, 5)
    assert uno(o, "tomo").literal == "3" and o.numero_escrito is None


def test_a1_volumen_y_tomo_son_expresiones_distintas():  # C-A1-42 (7b C-82)
    o = obs("Zorvak Vol 2 Tomo 3")
    v, t = uno(o, "volumen"), uno(o, "tomo")
    assert (v.regla, v.detalle["entero"], t.literal) == ("D8-VOL", 2, "3") and o.numero_escrito is None


def test_a1_tomo_con_ceros_conserva_literal_y_anio():  # C-A1-43 (7b C-83)
    o = obs("Zorvak Tomo 03 (1998)")
    t = uno(o, "tomo")
    assert (t.literal, t.detalle["entero"]) == ("03", 3)
    assert (uno(o, "anio").literal, uno(o, "anio").regla) == ("1998", "P1-PAR") and o.numero_escrito is None


def test_a1_tomo_posibles_sin_elegir():  # C-A1-50 (7b C-74)
    o = obs("Zorvak Tomo 3")
    assert uno(o, "tomo").detalle["posibles"] == ["publicacion_numerada", "recopilatorio", "volumen"]
    assert "posibles" not in uno(o, "tipo").detalle
    assert o.volumen is None and o.numero_escrito is None


@pytest.mark.parametrize("nombre,literal", [("Zorvak TOMO 3", "TOMO"), ("Zorvak tomo 3", "tomo"), ("Zorvak Tómo 3", "Tómo")])
def test_a1_tomo_palabra_completa_insensible_y_literal(nombre, literal):  # C-A1-51 (7b C-76)
    o = obs(nombre)
    assert uno(o, "tipo").literal == literal and uno(o, "tomo").literal == "3"


@pytest.mark.parametrize("nombre", ["Zorvak Tomografía 3", "Zorvak Atomo 3", "Zorvak Átomo 3"])
def test_a1_tomo_palabra_completa_no_reconoce_otras_palabras(nombre):  # C-A1-51
    o = obs(nombre)
    assert de(o, "tomo") == [] and de(o, "tipo") == []


def test_a1_tomo_sin_numero_no_genera_expresion():  # C-A1-52 (7b C-77)
    assert obs("Zorvak Tomo").expresiones == ()


def test_a1_tomo_titulo_ambiguo_queda_en_el_titulo():  # C-A1-53 (7b C-78)
    assert obs("Zorvak Tomo Rojo").expresiones == ()


@pytest.mark.parametrize("nombre,issue", [("Zorvak Tomo 3", "3"), ("Zorvak Tomo 3 #12", "12"), ("Zorvak Tomo 3 de 5", ""),
                                          ("Zorvak Vol 2 Tomo 3", "3"), ("Zorvak Tomo 03 (1998)", "3")])
def test_a1_tomo_no_cambia_parse_comic_filename(nombre, issue):  # C-A1-54 (7b C-79)
    antes = asdict(parse_comic_filename(nombre + ".cbz"))
    obs(nombre + ".cbz")
    assert asdict(parse_comic_filename(nombre + ".cbz")) == antes and antes["issue_number"] == issue


# ── 3.5 Prefijo con guion pegado ─────────────────────────────────────────────────────────────────

def test_a1_prefijo_guion_pegado_es_posicion_hipotesis():  # C-A1-16
    o = obs("243- Zorvak 216")
    p = uno(o, "posicion_lectura")
    assert (p.literal, p.estado, p.regla, p.detalle["separador"], p.detalle["entero"]) == ("243", "hipotesis", "POS-SEP", "-", 243)
    assert o.numero_escrito == "216"
    o = obs("243- Zorvak")
    assert de(o, "posicion_lectura") == [] and (uno(o, "candidato").regla, uno(o, "candidato").estado) == ("POS-CANDIDATO", "sin_atribuir")


@pytest.mark.parametrize("nombre,sep", [("199.- Zorvak 216", ".-"), ("243 - Zorvak 216", "-"), ("051. Zorvak #34", ".")])
def test_a1_prefijo_formas_vigentes_identicas(nombre, sep):  # C-A1-17
    p = uno(obs(nombre), "posicion_lectura")
    assert (p.estado, p.regla, p.detalle["separador"]) == ("hipotesis", "POS-SEP", sep)


def test_a1_prefijo_negativos():  # C-A1-18
    assert de(obs("243-Zorvak 216"), "posicion_lectura") == []
    p = uno(obs("243 -Zorvak 216"), "posicion_lectura")
    assert (p.estado, p.regla) == ("sin_atribuir", "POS-SIN-SEP")
    o = obs("164-169")
    assert de(o, "posicion_lectura") == [] and uno(o, "rango").regla == "D10-RANGO"
    o = obs("2011- Zorvak 5")  # año de cuatro cifras: no es posición (el año ya se descarta hoy como título)
    assert de(o, "posicion_lectura") == [] and o.numero_escrito == "5"
    assert de(obs("12.5- Zorvak"), "posicion_lectura") == []


def test_a1_prefijo_con_v2_combina_posicion_volumen_y_numero():  # C-A1-19
    o = obs("243- Zorvak v2 216")
    assert uno(o, "posicion_lectura").regla == "POS-SEP"
    assert (uno(o, "volumen").regla, o.volumen, o.numero_escrito) == ("D8-V-CORTO", 2, "216")


def test_a1_prefijo_cuatro_variantes_fieles_misma_clasificacion():  # C-A1-20
    variantes = ["243- Zorvak v2 216", "243- Zorvak V2 216 (2021)", "243- Zorvak v2 #216", "243- Zorvak Quendel v2 216 [CRG]"]
    firmas = set()
    for n in variantes:
        o = obs(n)
        firmas.add(tuple(sorted((e.funcion_candidata, e.estado, e.detalle.get("entero")) for e in o.expresiones
                                if e.funcion_candidata in ("posicion_lectura", "volumen", "base"))))
    assert len(firmas) == 1 and firmas != {()}


# ── 3.6 Sufijos y decimales descartados por forma (aditivo, Q-1) ─────────────────────────────────

@pytest.mark.parametrize("nombre,literal,entero,sufijo", [("Zorvak 38b", "38b", 38, "b"), ("Zorvak 12a", "12a", 12, "a"),
                                                         ("Zorvak 02a (Tavira 3)", "02a", 2, "a"), ("Zorvak Vol 02 12a", "12a", 12, "a")])
def test_a1_cifra_letra_sin_almohadilla_es_candidato_integro(nombre, literal, entero, sufijo):  # C-A1-21
    o = obs(nombre)
    c = uno(o, "candidato", "CAND-CIFRA-LETRA")
    assert (c.literal, c.estado) == (literal, "sin_atribuir")
    assert (c.detalle["entero"], c.detalle["sufijo"], c.detalle["union"]) == (entero, sufijo, "pegado")
    assert motivos(o)[literal] == "cifra-letra-en-titulo" and o.numero_escrito is None


@pytest.mark.parametrize("nombre,escrito", [("Zorvak #38b", "38b"), ("Zorvak 38 b", "38 b"), ("Zorvak 38-B", "38-B"), ("Zorvak 12 A", "12 A")])
def test_a1_cifra_letra_formas_vigentes_identicas(nombre, escrito):  # C-A1-22
    o = obs(nombre)
    assert o.numero_escrito == escrito and de(o, "candidato", "CAND-CIFRA-LETRA") == []


@pytest.mark.parametrize("nombre,literal,entero,decimal", [("Zorvak 22.1", "22.1", 22, ".1"), ("Zorvak 22,1 (Tavira)", "22,1", 22, ",1"),
                                                          ("Zorvak 12.5", "12.5", 12, ".5")])
def test_a1_decimal_sin_almohadilla_es_candidato_integro_nunca_22_ni_221(nombre, literal, entero, decimal):  # C-A1-23
    o = obs(nombre)
    c = uno(o, "candidato", "CAND-DECIMAL")
    assert (c.literal, c.estado, c.detalle["entero"], c.detalle["decimal"]) == (literal, "sin_atribuir", entero, decimal)
    assert o.numero_escrito is None and o.base is None and de(o, "base") == []
    assert not [e for e in o.expresiones if e.literal in (str(entero), "1", "5", str(entero) + "1", "125")]


@pytest.mark.parametrize("nombre", ["Zorvak 3D", "Zorvak 3D 02", "Zorvak 2000AD", "Zorvak 4K", "Zorvak 1st", "Zorvak 1080p", "Zorvak X+66",
                                    "Zorvak 12b #5", "Zorvak v2.0", "Zorvak 12.5.3", "Zorvak 12.05.2011", "Zorvak 30 Aniversario"])
def test_a1_cifra_letra_y_decimal_negativos(nombre):  # C-A1-24
    assert [e for e in obs(nombre).expresiones if e.regla in ("CAND-CIFRA-LETRA", "CAND-DECIMAL")] == []


def test_a1_cifra_letra_y_decimal_conservan_el_descartado():  # C-A1-25
    assert motivos(obs("Zorvak 12.5"))["12.5"] == "decimal-sin-almohadilla"
    assert motivos(obs("Zorvak 38b"))["38b"] == "cifra-letra-en-titulo"
    assert motivos(obs("Zorvak 3D"))["3D"] == "cifra-letra-en-titulo"
    assert motivos(obs("Zorvak.02"))["02"] == "cifra-en-titulo"


# ── 3.7 Punto entre título y número ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("nombre,literal", [("Zorvak.02", "02"), ("Zorvak.Quendel.02", "02"), ("Zorvak.02 (Tavira)", "02"), ("Zorvak.002", "002")])
def test_a1_punto_entre_titulo_y_numero_es_candidato(nombre, literal):  # C-A1-26
    o = obs(nombre)
    c = uno(o, "candidato", "CAND-PUNTO")
    assert (c.literal, c.estado, c.detalle["entero"], c.detalle["marca"]) == (literal, "sin_atribuir", int(literal), "punto")
    assert motivos(o)[literal] == "cifra-en-titulo" and o.numero_escrito is None


@pytest.mark.parametrize("nombre", ["Zorvak.2.0", "Zorvak.5.1", "Zorvak.2021", "Zorvak.Quendel.2021", "Zorvak.cbz.001", "Zorvak.zip.002",
                                    "Zorvak.part1", "Zorvak.02 #5", "Zorvak.1080p", "Zorvak.v2", "Zorvak.3D"])
def test_a1_punto_negativos(nombre):  # C-A1-27
    assert de(obs(nombre), "candidato", "CAND-PUNTO") == []


# ── 3.8 Enmienda O: codificación URL ─────────────────────────────────────────────────────────────

def test_a1_codificacion_url_no_es_numero():  # C-A1-28
    o = obs("Zorvak%20Quendel%20")
    ds = [d for d in o.descartados if d.regla == "P7A-URL"]
    assert [d.literal for d in ds] == ["%20", "%20"] and {d.detalle["motivo"] for d in ds} == {"codificacion-url"}
    assert o.numero_escrito is None and "20Quendel" not in motivos(o)


@pytest.mark.parametrize("nombre", ["Zorvak%2012", "Zorvak%20Quendel%2012"])
def test_a1_codificacion_url_no_crea_anio_ni_p5(nombre):  # C-A1-29
    o = obs(nombre)
    assert (o.numero_escrito, uno(o, "numero_escrito").regla) == ("12", "D3-SUELTO")
    assert de(o, "anio") == [] and "20Quendel" not in motivos(o)


def test_a1_codificacion_url_con_almohadilla_real():  # C-A1-29
    o = obs("Zorvak%20Quendel%20#5")
    assert (o.numero_escrito, uno(o, "numero_escrito").regla) == ("5", "D3-ALMOHADILLA")
    assert "20Quendel" not in motivos(o) and literales(o, "descartado", "P7A-URL") == ["%20", "%20"]


def test_a1_codificacion_url_no_se_decodifica():  # C-A1-30
    o = obs("Zorvak%2312")
    assert literales(o, "descartado", "P7A-URL") == ["%23"]
    assert (o.numero_escrito, uno(o, "numero_escrito").regla) == ("12", "D3-SUELTO")
    o = obs("Zorvak%2D12")
    assert literales(o, "descartado", "P7A-URL") == ["%2D"] and o.numero_escrito == "12"
    assert de(o, "rango") == [] and de(o, "posicion_lectura") == []


def test_a1_codificacion_url_doble_es_una_unidad():  # C-A1-30b
    o = obs("Zorvak%2520Quendel")
    d = uno(o, "descartado", "P7A-URL")
    assert (d.literal, d.detalle["motivo"]) == ("%2520", "codificacion-url-doble")
    assert [e for e in o.expresiones if e.literal in ("20", "2520", "25")] == []


@pytest.mark.parametrize("nombre", ["Zorvak%20Quendel%2012", "Zorvak%2520Quendel", "Zorvak%20%2012", "Zorvak%2312"])
def test_a1_codificacion_url_conserva_texto_y_posiciones(nombre):  # C-A1-30c
    o = obs(nombre)
    ds = sorted(de(o, "descartado", "P7A-URL"), key=lambda e: e.inicio)
    assert ds and all(d.literal.startswith("%") and nombre[d.inicio:d.fin] == d.literal for d in ds)
    assert all(a.fin <= b.inicio for a, b in zip(ds, ds[1:], strict=False))


@pytest.mark.parametrize("nombre", ["Zorvak 100% 12", "Zorvak 100%", "Zorvak%2", "Zorvak%ZZ12", "Zorvak%2G12"])
def test_a1_porcentaje_literal_y_secuencia_mal_formada_no_crean_numeros(nombre):  # C-A1-30d
    o = obs(nombre)
    assert de(o, "descartado", "P7A-URL") == []
    assert not [e for e in o.expresiones if e.regla in REGLAS_NUEVAS]
    assert o.numero_escrito in (None, "12", "2")  # las cifras son las del nombre; nada se inventa ni se decodifica


@pytest.mark.parametrize("nombre", ["Zorvak%20%2012", "Zorvak%20%20"])
def test_a1_codificacion_url_contigua_no_introduce_numeros_artificiales(nombre):  # C-A1-30e
    o = obs(nombre)
    assert literales(o, "descartado", "P7A-URL")[:2] == ["%20", "%20"]
    assert de(o, "anio") == [] and [e for e in o.expresiones if e.literal in ("20", "2012", "2020")] == []
    assert o.numero_escrito == ("12" if nombre.endswith("12") else None)


# ── Transversales ────────────────────────────────────────────────────────────────────────────────

POSITIVOS = ["Zorvak 164 - 169", "Zorvak 164 al 169", "Zorvak #1 al 5 USA", "Zorvak 164- 169", "Zorvak 169 - 164", "Zorvak 12 - 14 - 16",
             "Zorvak v2 #05", "Zorvak Annual 2008 #3", "Zorvak Special #3", "Zorvak Tomo 3", "Zorvak Tomo 3 #12", "Zorvak Tomo 03 (1998)",
             "243- Zorvak 216", "Zorvak 38b", "Zorvak 22.1", "Zorvak.02", "Zorvak%20Quendel%2012"]


def test_a1_no_cambia_parse_comic_filename():  # C-A1-31
    for caso in json.loads(INSTANTANEA_PARSEO.read_text(encoding="utf-8"))["casos"]:
        obs(caso["nombre"], caso["carpeta"])
        assert asdict(parse_comic_filename(caso["nombre"], caso["carpeta"])) == caso["parseo"], caso["id"]
    for n in POSITIVOS:
        antes = asdict(parse_comic_filename(n + ".cbz"))
        obs(n + ".cbz")
        assert asdict(parse_comic_filename(n + ".cbz")) == antes, n


def test_a1_suite_de_7a_intacta():  # C-A1-32
    assert hashlib.sha256(PRUEBAS_7A.read_bytes()).hexdigest() == HUELLA_PRUEBAS_7A


@pytest.mark.parametrize("nombre", POSITIVOS)
def test_a1_posiciones_literal_y_json_de_las_nuevas(nombre):  # C-A1-33
    o = obs(nombre)
    assert all(nombre[e.inicio:e.fin] == e.literal for e in o.expresiones)
    d = json.loads(json.dumps(o.a_dict()))
    assert set(d) == {"serie", "expresiones"} and all(
        set(x) == {"literal", "inicio", "fin", "origen", "funcion_candidata", "estado", "regla", "detalle"} for x in d["expresiones"])


def test_a1_estados_nuevos_nunca_observacion_de_funcion():  # C-A1-34
    for n in POSITIVOS:
        for e in obs(n).expresiones:
            assert e.estado in ESTADOS, n
            if e.regla.startswith(("CAND-", "AMB-")):
                assert (e.funcion_candidata, e.estado) == ("candidato", "sin_atribuir"), (n, e.regla)
            if e.regla in ("D8-V-CORTO", "VOC-TOMO"):
                assert e.estado == "hipotesis", (n, e.regla)
    assert uno(obs("Zorvak Special #3"), "numero_propio").estado == "hipotesis"


def test_a1_no_atribuye_significado():  # C-A1-35
    prohibidas = ("copia", "duplicad", "acredit", "equivalen", "mismo")
    for n in ("Zorvak 38b", "Zorvak 22.1", "Zorvak v2 05", "Zorvak Tomo 3", "Zorvak.02"):
        o = obs(n)
        for e in o.expresiones:
            texto = json.dumps(e.a_dict(), ensure_ascii=False).lower()
            assert not [p for p in prohibidas if p in texto], (n, e.regla)
        assert o.numero_escrito is None or n == "Zorvak v2 05"


def _importaciones(ruta: Path) -> list[str]:
    salida: list[str] = []
    for nodo in ast.walk(ast.parse(ruta.read_text(encoding="utf-8"))):
        if isinstance(nodo, ast.Import):
            salida += [a.name for a in nodo.names]
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            salida.append(nodo.module)
    return salida


def test_a1_modulo_sigue_puro():  # C-A1-36
    importadas = _importaciones(FUENTE)
    assert not [m for m in importadas if m.split(".")[0] in ("sqlalchemy", "httpx", "requests", "asyncio", "pathlib", "os", "subprocess", "shutil", "socket")]
    assert not [m for m in importadas if m.startswith("zascarr.models") or m.startswith("zascarr.services")]
    assert not re.search(r"\bopen\(|\.read_text\(|\.read_bytes\(|\.write_", FUENTE.read_text(encoding="utf-8"))


def test_a1_no_se_anaden_xfail_y_los_nueve_siguen_estrictos():  # C-A1-37
    corpus = cp.cargar_corpus()["casos"]
    defectos = sorted(c["id"] for c in corpus if c["tipo"] == "defecto")
    assert defectos == ["C-001", "C-002", "C-003", "C-004", "C-007", "C-008", "C-009", "C-010", "C-012"]
    for ruta in (PRUEBAS_7A, Path(__file__)):
        texto = ruta.read_text(encoding="utf-8")
        marca = "mark." + "xf" + "ail"  # (partido: esta misma prueba no debe contarse a sí misma)
        assert marca not in texto, ruta.name


def test_a1_instantanea_de_salida_de_7a_solo_cambia_donde_se_dijo():  # C-A1-38
    previa = json.loads(INSTANTANEA_SALIDA.read_text(encoding="utf-8"))["casos"]
    entrada = {c["id"]: c for c in json.loads(INSTANTANEA_PARSEO.read_text(encoding="utf-8"))["casos"]}
    assert len(previa) == 41
    for caso in previa:
        c = entrada[caso["id"]]
        assert obs(c["nombre"], c["carpeta"]).a_dict() == caso["salida"], caso["id"]


def test_a1_comportamiento_actual_conocido_no_se_consolida():  # C-A1-49
    """Cada entrada es un resultado «A» (medido en f8643cf6) que la spec manda CAMBIAR: no debe seguir produciéndose."""
    actual = [("Zorvak 164 - 169", "numero_escrito", "169"), ("Zorvak 164- 169", "numero_escrito", "169"),
              ("Zorvak 164 -169", "numero_escrito", "169"), ("Zorvak 169 - 164", "numero_escrito", "164"),
              ("Zorvak 12 - 14 - 16", "numero_escrito", "16"), ("Zorvak Tomo 3", "numero_escrito", "3"),
              ("Zorvak Tomo 3 #12", "descartado", "3"), ("Zorvak Vol 2 Tomo 3", "numero_escrito", "3"),
              ("Zorvak Tomo 03 (1998)", "numero_escrito", "03"), ("Zorvak Special #3", "numero_escrito", "3"),
              ("Zorvak%20Quendel%20", "numero_escrito", "20"), ("Zorvak%2012", "anio", "2012"),
              ("Zorvak%2312", "numero_escrito", "2312")]
    for nombre, funcion, literal in actual:
        assert literal not in literales(obs(nombre), funcion), (nombre, funcion, literal)


# ── Metamórficas (M-1…M-8) ───────────────────────────────────────────────────────────────────────

def test_a1_metamorfica_espacios_y_guiones_del_rango():  # C-A1-M1
    base = clase(obs("Zorvak 164-169"))
    for n in ("Zorvak 164 - 169", "Zorvak 164 – 169", "Zorvak 164  -  169", "Zorvak 164- 169", "Zorvak 164 -169"):
        assert clase(obs(n)) == base, n


def test_a1_metamorfica_al_y_mayusculas():  # C-A1-M2
    base = [t[:3] for t in clase(obs("Zorvak 164 a 169"))]
    for n in ("Zorvak 164 al 169", "Zorvak 164 AL 169", "Zorvak 164 Al 169"):
        assert [t[:3] for t in clase(obs(n))] == base, n
        o = obs(n)
        assert o.numero_escrito is None and not [e for e in o.expresiones if e.literal in ("164", "169")]


def test_a1_metamorfica_permutar_mayusculas():  # C-A1-M3
    for grupo in (["Zorvak v2 #05", "Zorvak V2 #05"], ["Zorvak Anual 2008 #3", "Zorvak ANUAL 2008 #3", "Zorvak anual 2008 #3"],
                  ["Zorvak Special #3", "Zorvak SPECIAL #3"], ["Zorvak 38b", "Zorvak 38B"], ["Zorvak Tomo 3", "Zorvak TOMO 3"]):
        assert len({json.dumps(clase(obs(n)), default=str) for n in grupo}) == 1, grupo


@pytest.mark.parametrize("nombre", POSITIVOS)
def test_a1_metamorfica_sufijo_de_grupo_no_cambia_lo_observado(nombre):  # C-A1-M4
    assert obs(nombre + " [CRG]").expresiones == obs(nombre).expresiones
    assert obs(nombre + " (CRG)").expresiones == obs(nombre).expresiones


def test_a1_metamorfica_guion_bajo_equivale_a_espacio():  # C-A1-M5
    for con_espacios in ("Zorvak v2 05", "Zorvak 164 - 169", "Zorvak Tomo 3", "Zorvak 38b", "Zorvak Annual 2008 #3"):
        assert clase(obs(con_espacios.replace(" ", "_"))) == clase(obs(con_espacios)), con_espacios


@pytest.mark.parametrize("nombre", POSITIVOS)
def test_a1_metamorfica_extension(nombre):  # C-A1-M6
    base = obs(nombre).expresiones
    for ext in (".cbz", ".cbr", ".pdf"):
        assert obs(nombre + ext).expresiones == base, ext


@pytest.mark.parametrize("nombre", POSITIVOS)
def test_a1_metamorfica_titulo_distinto(nombre):  # C-A1-M7
    otro = nombre.replace("Zorvak", "Quendel Tavira")
    assert clase(obs(otro)) == clase(obs(nombre))


@pytest.mark.parametrize("nombre", ["Zorvak 3D", "Zorvak v2.0", "Zorvak%20Quendel%20", "Zorvak X+66", "Zorvak 12.5.3", "Zorvak 1080p"])
def test_a1_metamorfica_negativos_estables(nombre):  # C-A1-M8
    for variante in (nombre, nombre.upper(), nombre + " [CRG]"):
        o = obs(variante)
        assert not [e for e in o.expresiones if e.regla in REGLAS_NUEVAS - {"P7A-URL"}], variante
        assert o.numero_escrito is None, variante
