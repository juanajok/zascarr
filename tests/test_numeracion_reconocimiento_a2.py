# ruff: noqa: E501
"""BL-INT7a.2: rangos `#` entre corchetes, rangos `#` invertidos/iguales (Enmienda P) y títulos que terminan en cifra.

Especificación: `docs/design/especificacion-BL-INT7a2.md` (C-A2-01…36 y M-A2-1…4; D-A2-1 = A, D-A2-2 = b).
Todos los nombres son sintéticos. «A» = comportamiento actual conocido (no es contrato); las pruebas afirman «D».
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import asdict
from pathlib import Path

import pytest

from tests import _corpus_parser as cp
from tests import test_numeracion_reconocimiento_a1 as a1
from tests.test_numeracion_reconocimiento_a1 import de, literales, motivos, obs, uno
from zascarr.utils.naming import parse_comic_filename

RAIZ = Path(__file__).resolve().parents[1]
PRUEBAS_7A = RAIZ / "tests" / "test_numeracion_observada.py"
PRUEBAS_7A1 = RAIZ / "tests" / "test_numeracion_reconocimiento_a1.py"
HUELLA_PRUEBAS_7A = "0a0c883b2e6f70aad57e996afe4230976c82ae08f53adedb381be35e0277e3bb"
HUELLA_PRUEBAS_7A1 = "6207b1fd65e5f95abe23e215711702ce626592892f67cc449d42155980fd0d43"

#: Rangos crecientes marcados con `#` (contenido del grupo) → (literal, base_inicio, base_fin, separador).
CRECIENTES = [("ABC #1-5 USA", "1-5", 1, 5, "-"), ("#1-5", "1-5", 1, 5, "-"), ("#1 al 5", "1 al 5", 1, 5, "al"),
              ("#12 - 14", "12 - 14", 12, 14, "-"), ("#1 - 5 USA", "1 - 5", 1, 5, "-")]
#: Rangos `#` invertidos o iguales → (primer extremo, segundo extremo, orden).
NO_CRECIENTES = [("#5-1", "5", "1", "decreciente"), ("#1-1", "1", "1", "igual"), ("ABC #5-1 USA", "5", "1", "decreciente"),
                 ("#5 – 1", "5", "1", "decreciente"), ("#5 al 1", "5", "1", "decreciente")]
LECTURAS_P = {"decreciente": ["rango_invertido", "numero_y_secundaria"], "igual": ["rango_degenerado", "numero_y_secundaria"]}
TITULOS = ["Zorvak 99 - 04", "Zorvak 99 - 01", "Zorvak 99 - 27", "Zorvak 99 - 99", "Zorvak 99 - 100"]


def tuplas(o) -> list[tuple]:
    return [(e.literal, e.inicio, e.funcion_candidata, e.regla, str(e.estado)) for e in o.expresiones]


def clase_rango(o) -> list[tuple]:
    return [(e.funcion_candidata, e.estado, e.regla,
             *(e.detalle.get(k) for k in ("base_inicio", "base_fin", "separador", "orden", "posicion", "par", "lecturas")))
            for e in o.expresiones if e.funcion_candidata != "anio"]


def comprobar_ambiguo(o, primero: str, segundo: str, orden: str) -> None:
    amb = de(o, "candidato", "AMB-RANGO-DECRECIENTE")
    assert [(e.literal, str(e.estado), e.detalle["orden"]) for e in amb] == [(primero, "sin_atribuir", orden), (segundo, "sin_atribuir", orden)]
    assert o.numero_escrito is None and o.base is None and o.rango is None
    assert o.numeraciones_secundarias == () and o.descartados == ()


# ── 3.1 Rangos entre corchetes ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("nombre", ["Zorvak [ABC #1-5 USA]", "Zorvak [#1-5]"])
def test_a2_rango_entre_corchetes_es_rango(nombre):  # C-A2-01
    r = uno(obs(nombre), "rango")
    assert (r.regla, str(r.estado)) == ("D10-RANGO", "observacion")
    assert (r.detalle["base_inicio"], r.detalle["base_fin"]) == (1, 5)


@pytest.mark.parametrize("grupo,literal,x,y,sep", CRECIENTES[2:])
def test_a2_rango_entre_corchetes_con_al_y_espacios(grupo, literal, x, y, sep):  # C-A2-02
    r = uno(obs(f"Zorvak [{grupo}]"), "rango")
    assert (r.literal, r.detalle["base_inicio"], r.detalle["base_fin"], r.detalle["separador"]) == (literal, x, y, sep)


@pytest.mark.parametrize("grupo,literal,x,y,sep", CRECIENTES)
def test_a2_rango_entre_corchetes_ningun_extremo_es_numero(grupo, literal, x, y, sep):  # C-A2-03
    o = obs(f"Zorvak [{grupo}]")
    assert o.rango is not None and o.numero_escrito is None and o.base is None
    assert o.descartados == () and [e for e in o.expresiones if e.literal in (str(x), str(y))] == []


def test_a2_rango_entre_corchetes_conserva_literal_y_posicion():  # C-A2-04
    nombre = "Zorvak [ABC #1-5 USA].cbz"
    r = uno(obs(nombre), "rango")
    assert (r.literal, r.inicio, r.fin) == ("1-5", nombre.index("1-5"), nombre.index("1-5") + 3)


@pytest.mark.parametrize("grupo,primero,segundo,orden", NO_CRECIENTES)
def test_a2_corchetes_invertidos_o_iguales_son_ambiguos(grupo, primero, segundo, orden):  # C-A2-05
    comprobar_ambiguo(obs(f"Zorvak [{grupo}]"), primero, segundo, orden)


def test_a2_corchetes_con_anio_sigue_igual():  # C-A2-06
    o = obs("Zorvak [#1-2008]")
    assert o.numero_escrito == "1" and (o.anio.literal, o.anio.regla) == ("2008", "P1-PAR") and o.rango is None


def test_a2_corchetes_con_otros_grupos():  # C-A2-07
    a = obs("Zorvak [#1-5] [CRG]")
    assert uno(a, "rango").literal == "1-5" and a.numero_escrito is None
    b = obs("Zorvak [ABC #1-5 USA] (2008)")
    assert uno(b, "rango").literal == "1-5" and (b.anio.literal, b.anio.regla) == ("2008", "P1-PAR")


def test_a2_numero_principal_y_rango_entre_corchetes():  # C-A2-08
    o = obs("Zorvak #3 [ABC #1-5]")
    assert (o.numero_escrito, uno(o, "rango").literal) == ("3", "1-5")
    assert uno(o, "numero_escrito").regla == "D3-ALMOHADILLA" and o.descartados == ()


def test_a2_etiqueta_con_cifra_sigue_sin_ser_numero():  # C-A2-09
    o = obs("Zorvak [CRG 5]")
    assert motivos(o) == {"5": "etiqueta-con-cifra"} and o.numero_escrito is None
    assert obs("Zorvak [ABC #12]").numero_escrito == "12"


@pytest.mark.parametrize("grupo,cifras", [("164 - 169", ["164", "169"]), ("ABC 1-5", ["1", "5"])])
def test_a2_corchetes_sin_almohadilla_mantienen_la_proteccion(grupo, cifras):  # C-A2-10
    o = obs(f"Zorvak [{grupo}]")
    assert literales(o, "descartado", "P7A-ETIQUETA") == cifras and o.rango is None and o.numero_escrito is None


PARENTESIS_HOY = {
    "Zorvak (ABC #1-5 USA)": [("1-5", 13, "rango", "D10-RANGO", "observacion")],
    "Zorvak (#1-5)": [("1-5", 9, "rango", "D10-RANGO", "observacion")],
    "Zorvak (164 - 169)": [("164 - 169", 8, "rango", "D10-RANGO", "observacion")],
    "Zorvak (5-1)": [("5", 8, "numeraciones_secundarias", "D13-PAR", "sin_atribuir"), ("1", 10, "numeraciones_secundarias", "D13-PAR", "sin_atribuir")],
    "Zorvak (CRG 5)": [("5", 12, "numeraciones_secundarias", "D13-PAR", "sin_atribuir")],
    "Zorvak (#1-2008)": [("1", 9, "numero_escrito", "D3-ALMOHADILLA", "observacion"), ("1", 9, "base", "D3-ALMOHADILLA", "observacion"), ("2008", 11, "anio", "P1-PAR", "observacion")],
}


@pytest.mark.parametrize("nombre", PARENTESIS_HOY)
def test_a2_parentesis_no_cambia(nombre):  # C-A2-11
    assert tuplas(obs(nombre)) == PARENTESIS_HOY[nombre]


# ── 3.2 Títulos que terminan en cifra ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("cifra", ["04", "01", "27"])
def test_a2_titulo_con_cifra_final_decreciente_conserva_las_dos_lecturas(cifra):  # C-A2-12
    nombre = f"Zorvak 99 - {cifra}"
    o = obs(nombre)
    assert [(e.literal, e.inicio) for e in de(o, "candidato", "AMB-RANGO-DECRECIENTE")] == [("99", 7), (cifra, 12)]
    assert o.numero_escrito is None and o.base is None and o.rango is None


def test_a2_titulo_con_cifra_final_extremos_iguales():  # C-A2-13
    o = obs("Zorvak 99 - 99")
    d = uno(o, "descartado")
    assert (d.literal, d.inicio, d.detalle["motivo"]) == ("99", 7, "cifra-en-titulo")
    n = uno(o, "numero_escrito")
    assert (n.literal, n.inicio, n.regla) == ("99", 12, "D3-SUELTO")


def test_a2_titulo_con_cifra_final_rango_creciente():  # C-A2-14
    o = obs("Zorvak 99 - 100")
    r = uno(o, "rango")
    assert (r.literal, r.regla, r.detalle["inicio"], r.detalle["fin"]) == ("99 - 100", "D10-RANGO", "99", "100")
    assert o.numero_escrito is None


def test_a2_titulo_con_cifra_final_pegado_no_cambia():  # C-A2-15
    o = obs("Zorvak 99-01")
    assert o.numero_escrito == "01" and uno(o, "numero_escrito").regla == "D3-SUELTO"
    assert motivos(o) == {"99": "cifra-en-titulo"}


@pytest.mark.parametrize("nombre", TITULOS)
def test_a2_titulo_con_cifra_final_con_grupos_no_cambia_lo_observado(nombre):  # C-A2-16
    base = obs(nombre).expresiones
    assert obs(nombre + " [CRG]").expresiones == base
    con_anio = obs(nombre + " (2008)")
    assert tuple(e for e in con_anio.expresiones if e.funcion_candidata != "anio") == base
    assert (con_anio.anio.literal, con_anio.anio.regla) == ("2008", "P1-PAR")


def test_a2_decreciente_detalle_enriquecido():  # C-A2-17
    primera, segunda = de(obs("Zorvak 99 - 04"), "candidato", "AMB-RANGO-DECRECIENTE")
    lecturas = ["rango_invertido", "titulo_y_numero"]
    assert primera.detalle == {"orden": "decreciente", "posicion": "primera", "par": "04", "lecturas": lecturas}
    assert segunda.detalle == {"orden": "decreciente", "posicion": "segunda", "par": "99", "lecturas": lecturas}


def test_a2_decreciente_enriquecido_no_cambia_funcion_estado_regla():  # C-A2-18
    o = obs("Zorvak 169 - 164")
    assert [(e.funcion_candidata, str(e.estado), e.regla) for e in o.expresiones] == [("candidato", "sin_atribuir", "AMB-RANGO-DECRECIENTE")] * 2
    assert o.numero_escrito is None
    assert [e.detalle.get("posicion") for e in o.expresiones] == ["primera", "segunda"]


PERDIDAS = TITULOS + ["Zorvak 99-01", "Zorvak 99 - 04 (2008)", "Zorvak 99 - 99 [CRG]", "Zorvak 99 - 100 (2008)",
                      "Zorvak [CRG 5]", "Zorvak [ABC #12]", "Zorvak #3 [ABC #1-5]", "Zorvak #3 [#5-1]"] + [
                          f"Zorvak {a}{c[0]}{z}" for c in [*CRECIENTES, *NO_CRECIENTES] for a, z in ("[]", "()")]


@pytest.mark.parametrize("nombre", PERDIDAS)
def test_a2_no_se_pierde_ninguna_lectura(nombre):  # C-A2-19 (invariante §3.2.3)
    o = obs(nombre + ".cbz")
    for m in re.finditer(r"\d+", nombre):
        assert any(e.inicio <= m.start() and m.end() <= e.fin for e in o.expresiones), (nombre, m.group(), m.start())


@pytest.mark.parametrize("nombre", ["Zorvak [ABC #1-5 USA]", "Zorvak [#1-5]", "Zorvak [#5-1]", "Zorvak [#1-1]", "Zorvak (#5-1)",
                                    "Zorvak 99 - 04", "Zorvak 99 - 100"])
def test_a2_ningun_extremo_pasa_a_numero_por_si_solo(nombre):  # C-A2-20 (R4)
    o = obs(nombre)
    assert o.numero_escrito is None and o.base is None


@pytest.mark.parametrize("nombre", PERDIDAS)
def test_a2_estados_permitidos(nombre):  # C-A2-21
    for e in obs(nombre).expresiones:
        assert str(e.estado) in a1.ESTADOS
        if e.regla == "D10-RANGO":
            assert str(e.estado) == "observacion"
        if e.regla.startswith("AMB-"):
            assert (e.funcion_candidata, str(e.estado)) == ("candidato", "sin_atribuir")


@pytest.mark.parametrize("nombre", PERDIDAS)
def test_a2_literales_posiciones_y_json(nombre):  # C-A2-22
    o = obs(nombre + ".cbz")
    assert all((nombre + ".cbz")[e.inicio:e.fin] == e.literal for e in o.expresiones)
    assert set(json.loads(json.dumps(o.a_dict()))) == {"serie", "expresiones"}


def test_a2_no_atribuye_significado():  # C-A2-23
    for nombre in PERDIDAS:
        for e in obs(nombre).expresiones:
            texto = json.dumps(e.a_dict(), ensure_ascii=False).lower()
            assert not [p for p in ("copia", "duplicad", "acredit", "equivalen", "mismo") if p in texto], (nombre, e.regla)


def test_a2_modulo_sigue_puro():  # C-A2-24
    a1.test_a1_modulo_sigue_puro()


#: (serie, issue_number) del parser vigente para los casos de §2.2 (columna «parse_comic_filename hoy»).
PARSER_HOY = [("Zorvak 99 - 04", "Zorvak 99", "4"), ("Zorvak 99 - 99", "Zorvak 99", "99"),
              ("Zorvak 99 - 100", "Zorvak 99", "100"), ("Zorvak 99-01", "Zorvak", "")]


def test_a2_no_cambia_parse_comic_filename():  # C-A2-25
    for nombre, serie, numero in PARSER_HOY:
        p = parse_comic_filename(nombre + ".cbz")
        assert (p.series, p.issue_number) == (serie, numero), nombre
    for nombre in PERDIDAS:
        antes = asdict(parse_comic_filename(nombre + ".cbz"))
        obs(nombre + ".cbz")
        assert asdict(parse_comic_filename(nombre + ".cbz")) == antes, nombre
    for caso in json.loads(a1.INSTANTANEA_PARSEO.read_text(encoding="utf-8"))["casos"]:
        assert asdict(parse_comic_filename(caso["nombre"], caso["carpeta"])) == caso["parseo"], caso["id"]
    a1.test_a1_no_cambia_parse_comic_filename()


def test_a2_suite_de_7a_intacta():  # C-A2-26
    assert hashlib.sha256(PRUEBAS_7A.read_bytes()).hexdigest() == HUELLA_PRUEBAS_7A


def test_a2_suite_de_7a1_intacta():  # C-A2-27
    assert hashlib.sha256(PRUEBAS_7A1.read_bytes()).hexdigest() == HUELLA_PRUEBAS_7A1


def test_a2_instantanea_de_41_nombres_identica():  # C-A2-28
    a1.test_a1_instantanea_de_salida_de_7a_solo_cambia_donde_se_dijo()


def test_a2_no_se_anaden_xfail_y_los_nueve_siguen_estrictos():  # C-A2-29
    a1.test_a1_no_se_anaden_xfail_y_los_nueve_siguen_estrictos()
    assert len([c for c in cp.cargar_corpus()["casos"] if c["tipo"] == "defecto"]) == 9
    assert "mark." + "xf" + "ail" not in Path(__file__).read_text(encoding="utf-8")


def test_a2_comportamiento_actual_conocido_no_se_consolida():  # C-A2-30
    actual = [("Zorvak [#1-5]", "numero_escrito", "1"), ("Zorvak [ABC #1-5 USA]", "descartado", "5"),
              ("Zorvak [#5-1]", "descartado", "1"), ("Zorvak (#5-1)", "numero_escrito", "5"),
              ("Zorvak (#5-1)", "numeraciones_secundarias", "1"), ("Zorvak #3 [ABC #1-5]", "descartado", "1")]
    for nombre, funcion, literal in actual:
        assert literal not in literales(obs(nombre), funcion), (nombre, funcion, literal)


def test_a2_rendimiento_no_degrada():  # C-A2-31 (solo degradación estructural: ≥ 3× por nombre en un lote 10× mayor)
    lote = [n + ".cbz" for n in PERDIDAS] * 3

    def por_nombre(nombres: list[str]) -> float:
        mejor = float("inf")
        for _ in range(3):
            t = time.perf_counter()
            for n in nombres:
                obs(n)
            mejor = min(mejor, time.perf_counter() - t)
        return mejor / len(nombres)

    assert por_nombre(lote * 10) < 3 * por_nombre(lote)


@pytest.mark.parametrize("grupo,primero,segundo,orden", NO_CRECIENTES)
def test_a2_parentesis_invertidos_o_iguales_son_ambiguos(grupo, primero, segundo, orden):  # C-A2-32
    comprobar_ambiguo(obs(f"Zorvak ({grupo})"), primero, segundo, orden)


@pytest.mark.parametrize("par", ["()", "[]"])
def test_a2_invertidos_o_iguales_no_promueven_ningun_extremo(par):  # C-A2-33
    a, z = par
    for grupo in ("#5-1", "#1-1"):
        o = obs(f"Zorvak {a}{grupo}{z}")
        assert o.numero_escrito is None and o.base is None and o.rango is None
    o = obs(f"Zorvak #3 {a}#5-1{z}")
    assert o.numero_escrito == "3" and literales(o, "candidato", "AMB-RANGO-DECRECIENTE") == ["5", "1"]
    assert o.descartados == ()


@pytest.mark.parametrize("par", ["()", "[]"])
@pytest.mark.parametrize("grupo,primero,segundo,orden", NO_CRECIENTES)
def test_a2_invertidos_o_iguales_con_claves_de_detalle(par, grupo, primero, segundo, orden):  # C-A2-34
    nombre = f"Zorvak {par[0]}{grupo}{par[1]}"
    x, y = de(obs(nombre), "candidato", "AMB-RANGO-DECRECIENTE")
    assert x.detalle == {"orden": orden, "posicion": "primera", "par": segundo, "lecturas": LECTURAS_P[orden]}
    assert y.detalle == {"orden": orden, "posicion": "segunda", "par": primero, "lecturas": LECTURAS_P[orden]}
    assert x.fin <= y.inicio and (x.literal, y.literal) == (primero, segundo)


SIN_CAMBIO = {
    "Zorvak (5-1)": PARENTESIS_HOY["Zorvak (5-1)"],
    "Zorvak [5-1]": [("5", 8, "descartado", "P7A-ETIQUETA", "observacion"), ("1", 10, "descartado", "P7A-ETIQUETA", "observacion")],
    "Zorvak #5-1": [("5", 8, "numero_escrito", "D3-ALMOHADILLA", "observacion"), ("5", 8, "base", "D3-ALMOHADILLA", "observacion"), ("1", 10, "descartado", "P-TITULO", "observacion")],
    "Zorvak (#1-2008)": PARENTESIS_HOY["Zorvak (#1-2008)"],
}


@pytest.mark.parametrize("nombre", SIN_CAMBIO)
def test_a2_invertidos_o_iguales_sin_hash_o_fuera_de_grupo_no_cambian(nombre):  # C-A2-35
    assert tuplas(obs(nombre)) == SIN_CAMBIO[nombre]


def test_a2_varias_almohadillas_entre_corchetes_quedan_como_estan():  # §9 (fuera de alcance)
    assert tuplas(obs("Zorvak [#1-5 #7]")) == [
        ("1", 9, "numero_escrito", "D3-ALMOHADILLA", "observacion"), ("1", 9, "base", "D3-ALMOHADILLA", "observacion"),
        ("5", 11, "descartado", "P7A-ETIQUETA", "observacion"), ("7", 14, "descartado", "P-NUM-EXTRA", "observacion")]


# ── 4. Metamórficas ──────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("grupo", [c[0] for c in CRECIENTES] + ["#5-1", "#1-1", "ABC #5-1 USA"])
def test_a2_metamorfica_parentesis_y_corchetes(grupo):  # M-A2-1
    assert clase_rango(obs(f"Zorvak [{grupo}]")) == clase_rango(obs(f"Zorvak ({grupo})"))


@pytest.mark.parametrize("grupo", ["#5-1", "#1-1", "ABC #5-1 USA"])
def test_a2_metamorfica_parentesis_corchetes_invertidos_e_iguales(grupo):  # C-A2-36
    corchetes = clase_rango(obs(f"Zorvak [{grupo}]"))
    assert corchetes == clase_rango(obs(f"Zorvak ({grupo})"))
    assert [c[2] for c in corchetes] == ["AMB-RANGO-DECRECIENTE"] * 2


def test_a2_metamorfica_etiqueta_y_mayusculas():  # M-A2-2
    for grupos in (["[ABC #1-5 USA]", "[CRG #1-5 USA]", "[Quendel #1-5]"], ["[#1 al 5]", "[#1 AL 5]", "[#1 Al 5]"]):
        clases = [clase_rango(obs(f"Zorvak {g}")) for g in grupos]
        assert clases[0][0][2] == "D10-RANGO" and clases.count(clases[0]) == len(clases), grupos
    assert motivos(obs("Zorvak [ABC 5]")) == motivos(obs("Zorvak [CRG 5]")) == {"5": "etiqueta-con-cifra"}
    assert obs("Zorvak [CRG #12]").numero_escrito == obs("Zorvak [ABC #12]").numero_escrito == "12"


@pytest.mark.parametrize("nombre", TITULOS)
def test_a2_metamorfica_titulo_con_cifra_final_y_sufijo_de_grupo(nombre):  # M-A2-3
    base = obs(nombre).expresiones
    assert obs(nombre + " [CRG]").expresiones == base == obs(nombre + " (CRG)").expresiones
    for otro in ("Quendel", "Tavira"):
        assert a1.clase(obs(nombre.replace("Zorvak", otro))) == a1.clase(obs(nombre)), otro


@pytest.mark.parametrize("nombre", TITULOS + ["Zorvak [ABC #1-5 USA]", "Zorvak [#5-1]", "Zorvak (#1-1)", "Zorvak [#1 al 5]"])
def test_a2_metamorfica_guion_bajo_y_extension(nombre):  # M-A2-4
    base = clase_rango(obs(nombre))
    assert clase_rango(obs(nombre.replace(" ", "_"))) == base
    for ext in (".cbz", ".cbr", ".pdf"):
        assert clase_rango(obs(nombre + ext)) == base, ext
