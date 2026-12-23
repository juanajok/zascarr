# ruff: noqa: E501
"""BL-INT7b-2: números que 7a descartó por su forma y que la carpeta respalda (`RS-D1`…`RS-D5`).

Contrato: `docs/design/especificacion-BL-INT7b-2.md`, §8 (C7b2-01…21). Nombres sintéticos.
"""
from __future__ import annotations

import ast
import json
import random

import pytest

from tests import test_numeracion_observada as p7a
from tests.test_numeracion_resuelta import (
    CASOS,
    COLECCION_B,
    FUENTE,
    FUENTE_CARPETA,
    FUENTE_FORMAS,
    NOVENTA,
    RAIZ,
    _sin_perdida,
    carpeta,
    de,
    indeterminada,
    mod,
    num,
    razon,
    res,
    resultado,
    sombra,
)
from zascarr.core import compatibilidad_numerica as e4
from zascarr.core.numeracion import observar_numeracion

OTRO_TITULO = "11- Tavira 5 por Quendel"
D1_VOL = [*(f"{p}- Zorvak v2 {n} por Quendel" for p, n in ((10, 216), (12, 217), (13, 218), (20, 219))), OTRO_TITULO]
D1 = [*(f"{p} - Zorvak {n} por Quendel" for p, n in ((41, 105), (43, 106), (44, 107), (50, 108))), OTRO_TITULO]
D2 = [f"Zorvak Vol1 {n:02d} por Quendel" for n in range(4, 8)]
D3_PUNTO = [f"Zorvak.{n:02d}" for n in range(2, 6)]
D3_GUION = [f"Zorvak _{n} Quendel Olmeque" for n in range(65, 69)]
D4 = [f"Zorvak vol1 n║{n:02d} por Quendel" for n in range(9, 13)]
D5 = [f"Zorvak - T{n} - Quendel (2020)" for n in range(11, 15)]
GRUPOS = {"RS-D1": D1, "RS-D1 con volumen": D1_VOL, "RS-D2": D2, "RS-D3 punto": D3_PUNTO, "RS-D3 guion bajo": D3_GUION, "RS-D4": D4, "RS-D5": D5}
PARALELAS = [f"{n + 12} Zorvak {n} por Quendel" for n in range(27, 32)]
grupos = pytest.mark.parametrize("grupo", GRUPOS.values(), ids=GRUPOS)


def preferidas(nombres) -> dict[str, str]:
    """Nombre → número elegido por el patrón de la carpeta."""
    return {n: num(r.principal) for n, r in zip(nombres, carpeta(nombres), strict=True) if r.resolucion == "preferida"}


def reglas_elegidas(nombres) -> set[str]:
    return {razon(r, r.principal).regla for r in carpeta(nombres) if r.resolucion == "preferida"}


def contradicciones(nombres) -> list[str | None]:
    return [next((x.detalle["contradiccion"] for x in r.lecturas if "contradiccion" in x.detalle), None) for r in carpeta(nombres)]


def igual_que_solo(nombres, indices=None) -> bool:
    """La carpeta no cambia lo que 7b-1 dice de cada nombre suelto."""
    rs = carpeta(nombres)
    return all(resultado(rs[i]) == resultado(res(nombres[i])) for i in (range(len(nombres)) if indices is None else indices))


# ── Principio (§2) ───────────────────────────────────────────────────────────────────────────────

@grupos
def test_forma_nombre_solo_no_rescata(grupo):  # C7b2-01
    assert preferidas(grupo)
    for n in preferidas(grupo):
        assert indeterminada(res(n)) and resultado(carpeta([n])[0]) == resultado(res(n))


@pytest.mark.parametrize("nombres", [
    D2[:3], [D2[0]] * 6, [f"Zorvak Vol1 {n:02d} por Quendel" for n in (4, 6, 8, 10)], [f"Zorvak.{n:02d}" for n in (2, 5, 9, 20)]])
def test_forma_coincidencia_de_parsers_no_basta(nombres):  # C7b2-02
    assert igual_que_solo(nombres) and not preferidas(nombres)


def test_forma_solo_actua_sobre_cifra_revisable():  # C7b2-03
    clase_a = [f"Zorvak Vol1 #{n:02d}" for n in range(8, 12)]
    juntos = [*NOVENTA, *COLECCION_B, *D2, *clase_a]
    rs = dict(zip(juntos, carpeta(juntos), strict=True))
    assert [resultado(rs[n]) for n in clase_a] == [resultado(res(n)) for n in clase_a]
    assert all(rs[n].resolucion == "unica" for n in clase_a)
    for grupo in (NOVENTA, COLECCION_B):
        assert [rs[n].a_dict() for n in grupo] == [r.a_dict() for r in carpeta(grupo)]


# ── Familias (§5) ────────────────────────────────────────────────────────────────────────────────

def test_d1_prefijo_y_numero():  # C7b2-04
    assert preferidas(D1) == dict(zip(D1[:4], ("105", "106", "107", "108"), strict=True))
    assert preferidas(D1_VOL) == dict(zip(D1_VOL[:4], ("216", "217", "218", "219"), strict=True))
    assert reglas_elegidas(D1) == reglas_elegidas(D1_VOL) == {"RS-D1"}
    r = carpeta(D1_VOL)[0]
    assert (r.principal.funcion, r.principal.ambito) == ("numero_editorial", "publicacion")
    assert [x.literal for x in de(r, "volumen")] == ["v2"] and [x.literal for x in de(r, "candidato")] == ["10"]
    assert set(r.incertidumbres) == {"numero_o_posicion", "numero_o_volumen"}


def test_d1_numeraciones_paralelas_se_abstiene():  # C7b2-05
    assert not preferidas(PARALELAS)
    con_otros = [*PARALELAS, OTRO_TITULO, "90- Olmeque 3 por Quendel"]
    assert igual_que_solo(con_otros) and contradicciones(con_otros)[:5] == ["X1"] * 5
    un_salto = [*PARALELAS, "80 Zorvak 32 por Quendel", OTRO_TITULO]  # con una excepción ya no son paralelas
    assert len(preferidas(un_salto)) == 6


def test_d1_un_solo_titulo_se_abstiene():  # C7b2-06
    solo = D1[:4]
    assert igual_que_solo(solo) and contradicciones(solo) == ["X8"] * 4
    assert contradicciones([n.replace("- Zorvak ", "- Zorvak.") for n in solo]) == ["X8"] * 4  # P-1


def test_d1_mismo_numero_dos_prefijos():  # C7b2-07
    repetido = [*D1, "60 - Zorvak 109 por Quendel", "52 - Zorvak 105 por Quendel"]
    assert set(preferidas(repetido).values()) == {"106", "107", "108", "109"}
    assert contradicciones(repetido)[0] == contradicciones(repetido)[-1] == "X7"
    assert not preferidas([*D1, "52 - Zorvak 105 por Quendel"])  # P-2: lo protegido no completa la serie


def test_d2_volumen_constante_y_numero():  # C7b2-08
    assert preferidas(D2) == dict(zip(D2, ("04", "05", "06", "07"), strict=True)) and reglas_elegidas(D2) == {"RS-D2"}
    assert [x.literal for x in de(carpeta(D2)[0], "volumen")] == ["Vol1"]
    assert not preferidas([f"Zorvak Vol{v} 04 por Quendel" for v in range(1, 6)])
    assert not preferidas([f"Zorvak Vol{v} {v + 3:02d} por Quendel" for v in range(1, 6)])


def test_d3_punto_y_guion_bajo():  # C7b2-09
    assert list(preferidas(D3_PUNTO).values()) == ["02", "03", "04", "05"] and list(preferidas(D3_GUION).values()) == ["65", "66", "67", "68"]
    assert reglas_elegidas(D3_PUNTO) == reglas_elegidas(D3_GUION) == {"RS-D3"}
    otros = [*D3_PUNTO, "Zorvak.2.0", *(f"Zorvak..Tomo.{n}.-.Quendel" for n in range(1, 6))]
    assert set(preferidas(otros)) == set(D3_PUNTO) and contradicciones(otros)[5:] == ["X4"] * 5


@pytest.mark.parametrize("signo", ["º", "°", "║"])
def test_d4_marcador_deteriorado_lista_cerrada(signo):  # C7b2-10
    grupo = [n.replace("║", signo).replace(" vol1", "") for n in D4]
    assert list(preferidas(grupo).values()) == ["09", "10", "11", "12"] and reglas_elegidas(grupo) == {"RS-D4"}


@pytest.mark.parametrize("marca", ["n-", "n+", "n¬", "Olmeen║"])
def test_d4_otro_signo_no_es_marcador(marca):  # C7b2-10
    assert "RS-D4" not in reglas_elegidas([n.replace("n║", marca) for n in D4])


@pytest.mark.parametrize("signo", ["░", "Âº", "Â°", "\ufffd"])
def test_d4_reconoce_los_signos_dañados_si_el_parser_coincide(signo):  # C7b2-10
    m = mod()
    nombres = [n.replace("║", signo) for n in D4]
    from zascarr.core.numeracion_carpeta import _resolver_casos
    from zascarr.utils.naming import ParsedComicName
    casos = [m._caso(n, None, None, ParsedComicName(series="Zorvak", issue_number=str(i))) for i, n in enumerate(nombres, 9)]
    assert [num(r.principal) for r in _resolver_casos(nombres, casos)] == ["09", "10", "11", "12"]


@pytest.mark.parametrize("signo", ["░", "Âº", "\ufffd"])
def test_d4_no_corrige_al_parser(signo):  # C7b2-11
    grupo = [n.replace("║", signo) for n in D4]
    assert {sombra().clasificar_acuerdo(r) for r in carpeta(grupo)} == {"C1"} and igual_que_solo(grupo)


def test_d5_t_pegada_es_tomo():  # C7b2-12
    rs = carpeta(D5)
    assert [(num(r.principal), str(r.principal.funcion)) for r in rs] == [(str(n), "tomo") for n in range(11, 15)]
    assert reglas_elegidas(D5) == {"RS-D5"}
    for forma in ("Zorvak T-{} por Quendel", "Zorvak - T{} - Quendel (2020)", "ZorvakT{} por Quendel"):
        assert "RS-D5" not in reglas_elegidas([forma.format(n) for n in range(1000, 1005)])
    assert "RS-D5" not in reglas_elegidas([f"Zorvak AT{n} por Quendel" for n in range(11, 15)])


@pytest.mark.parametrize("forma", ["Zorvak..Integral.{}.-.Quendel", "Zorvak INTEGRAL _{} Quendel", "Zorvak Integral Vol1 {} por Quendel"])
def test_integral_es_tomo(forma):  # C7b2-22, P-6
    grupo = [forma.format(n) for n in range(2, 7)]
    assert [(num(r.principal), str(r.principal.funcion)) for r in carpeta(grupo)] == [(str(n), "tomo") for n in range(2, 7)]
    assert all(indeterminada(res(n)) for n in grupo)


@pytest.mark.parametrize("titulo", ["Integral Zorvak", "Zorvak Integrales", "Zorvakintegral"])
def test_integral_en_otro_sitio_no_cambia_la_funcion(titulo):  # C7b2-22, control negativo
    assert {str(r.principal.funcion) for r in carpeta([f"{titulo} _{n} Quendel" for n in range(1, 6)])} == {"numero_editorial"}


def test_especial_corto_se_abstiene():  # C7b2-13
    madre = [f"{p}.- Zorvak {n} por Quendel" for p, n in ((180, 50), (182, 51), (183, 52), (190, 53))]
    especial = [f"{p}.- Zorvak Archivos Secretos & Orígenes {n:02d} por Quendel" for p, n in ((187, 1), (194, 2), (201, 3))]
    juntos = [*madre, *especial]
    assert set(preferidas(juntos)) == set(madre) and igual_que_solo(juntos, range(4, 7))


# ── Contradicciones por archivo (§4) ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("raro, causa", [
    ("Zorvak Vol1 08 usa by Quendel", "X2"), ("Zorvak Vol1 08 edición original por Quendel", "X2"),
    ("Zorvak Vol1 08B por Quendel", "X5"), ("Zorvak Vol1 08 por Quendel - Anual", "X6"),
    ("Zorvak Vol1 2001 por Quendel", None)])
def test_contradicciones_por_archivo_no_afectan_al_grupo(raro, causa):  # C7b2-14
    juntos = [*D2, raro]
    assert preferidas(juntos) == preferidas(D2) and len(preferidas(D2)) == 4
    assert igual_que_solo(juntos, [4]) and contradicciones(juntos)[4] == causa
    assert not preferidas([*D2[1:], raro])  # tres hermanos y el dudoso: no completa la serie


@pytest.mark.parametrize("detras", ["2.0", "33", "_Tavira_09_"])
def test_otra_cifra_detras_se_abstiene(detras):  # C7b2-14, X3
    grupo = [f"Zorvak v2 {n} por Quendel" for n in range(153, 157)]
    juntos = [*grupo, f"Zorvak v2 157 {detras} By Quendel"]
    assert preferidas(juntos) == preferidas(grupo) and len(preferidas(grupo)) == 4
    assert igual_que_solo(juntos, [4]) and contradicciones(juntos)[4] == "X3" and not preferidas(juntos[1:])


def test_cifra_pegada_a_un_alias_no_es_otra_cifra():  # C7b2-14, X3: «Olmeque5000» firma el escaneo
    for grupo in (D1, D1_VOL, D2, D3_GUION, D4):
        firmados = [f"{n} y Olmeque5000" for n in grupo]
        assert list(preferidas(firmados).values()) == list(preferidas(grupo).values()) != []


def test_contradiccion_entre_parentesis_no_cuenta():  # C7b2-14
    assert len(preferidas([f"{n} (2001) [33]" for n in D2])) == 4


# ── Metamórficas ─────────────────────────────────────────────────────────────────────────────────

@grupos
def test_metamorfica_orden_copias_y_ruido(grupo):  # C7b2-15
    esperado = preferidas(grupo)
    assert len(esperado) == 4
    for semilla in range(4):
        otro = [*grupo, *grupo[:2], "Olmeque #3", "Olmeque", "Quendel 1998"]
        random.Random(semilla).shuffle(otro)
        assert preferidas(otro) == esperado


@grupos
def test_metamorfica_renombrar_titulo_o_creditos(grupo):  # C7b2-16
    numeros = list(preferidas(grupo).values())
    assert len(numeros) == 4
    assert list(preferidas([n.replace("Zorvak", "Dravia Hexel") for n in grupo]).values()) == numeros
    assert list(preferidas([n.replace("Quendel", "Olmeque") for n in grupo]).values()) == numeros


@grupos
def test_metamorfica_quitar_hermanos_solo_reduce(grupo):  # C7b2-17
    completo = set(preferidas(grupo).items())
    assert completo
    for i in range(len(grupo)):
        assert set(preferidas(grupo[:i] + grupo[i + 1:]).items()) <= completo


@pytest.mark.parametrize("suma", [1, 7, 100])
def test_metamorfica_sumar_constante_al_prefijo(suma):  # C7b2-18
    def mover(nombres):
        return [f"{int(''.join(c for c in n[:3] if c.isdigit())) + suma}{n.lstrip('0123456789')}" for n in nombres]
    assert len(preferidas(mover(D1))) == 4 and not preferidas(mover([*PARALELAS, OTRO_TITULO]))


# ── Estado, E4 e invariantes ─────────────────────────────────────────────────────────────────────

@grupos
def test_forma_estado_y_e4(grupo):  # C7b2-19
    elegidas = [r for r in carpeta(grupo) if r.resolucion == "preferida"]
    assert len(elegidas) == 4
    for r in elegidas:
        assert r.principal.estado == "hipotesis" and razon(r, r.principal).motivo == "patron_de_carpeta"
        assert ("carpeta",) in [v.fuentes for v in r.principal.evidencias]
        funciones = {n.valor: n.funcion for n in mod().a_numeros_de_archivo(r)}
        assert funciones[num(r.principal)] is e4.FuncionNumero.DESCONOCIDA


@grupos
def test_forma_invariantes_de_7b1(grupo):  # C7b2-20
    nombres = [*grupo, *CASOS]
    rs = carpeta(nombres)
    assert sum(r.resolucion == "preferida" for r in carpeta(grupo)) == 4
    informe = sombra().informe_sombra(rs, huella_ids="x", sha_modulo="y")
    assert informe["violaciones_r4"] == informe["perdidas_de_identificacion"] == 0
    for n, r in zip(nombres, rs, strict=True):
        vistas = {(x.inicio, x.fin) for x in r.lecturas} | {(c["inicio"], c["fin"]) for x in r.lecturas for c in x.detalle.get("componentes", ())}
        vistas |= {(e.inicio, e.fin) for e in r.contexto}
        assert _sin_perdida(r) and {(e.inicio, e.fin) for e in observar_numeracion(n).expresiones} <= vistas
        assert not any(c.isdigit() for c in n) or n not in json.dumps(r.a_dict(), ensure_ascii=False)
        assert {z.regla for z in r.razones} <= {x.id for x in mod().CATALOGO}
        assert sombra().clasificar_acuerdo(r) == sombra().clasificar_acuerdo(res(n))  # P-5
        assert "solo_parser_actual" not in r.incertidumbres or r.resolucion != "preferida"  # P-4


def test_forma_modulos_puros_y_acotados():  # C7b2-21
    texto = FUENTE_FORMAS.read_text(encoding="utf-8")
    assert max(len(f.read_text(encoding="utf-8").splitlines()) for f in (FUENTE_CARPETA, FUENTE_FORMAS)) <= 300
    assert len(FUENTE.read_text(encoding="utf-8").splitlines()) <= 600
    assert {m.split(".")[0] for f in (FUENTE_CARPETA, FUENTE_FORMAS) for m in p7a._importaciones(f)} <= {"__future__", "collections", "dataclasses", "zascarr"}
    usan = [p.name for p in (RAIZ / "src").rglob("*.py") if any("numeracion_carpeta" in m for m in p7a._importaciones(p))]
    assert usan == [] and [p.name for p in (RAIZ / "src").rglob("*.py") if any("numeracion_formas" in m for m in p7a._importaciones(p))] == ["numeracion_carpeta.py"]
    assert not [n for n in ast.walk(ast.parse(texto)) if isinstance(n, ast.Constant) and isinstance(n.value, float)]
    formas = __import__("zascarr.core.numeracion_formas", fromlist=["FORMAS"]).FORMAS
    assert {f.id for f in formas} == {f"RS-D{i}" for i in range(1, 6)} <= {x.id for x in mod().CATALOGO}
