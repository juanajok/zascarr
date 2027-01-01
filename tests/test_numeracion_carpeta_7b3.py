# ruff: noqa: E501
"""BL-INT7b-3: el número delante del título (`RS-D6`), el volumen como tomo (`RS-D7`) y lo que se sigue sin elegir.

Contrato: `docs/design/especificacion-BL-INT7b-3.md`, §7 (C7b3-01…22). Nombres sintéticos.
"""
from __future__ import annotations

import itertools
import json
import random

import pytest

from tests.test_numeracion_carpeta_formas import (
    D2,
    D4,
    GRUPOS,
    contradicciones,
    igual_que_solo,
    preferidas,
    reglas_elegidas,
)
from tests.test_numeracion_resuelta import (
    CASOS,
    COLECCION_B,
    NOVENTA,
    _sin_perdida,
    alt,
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

SALTOS = (1, 2, 3, 9, 14, 20)


def delante(numeros, *, vol="02", titulo="Zorvak") -> list[str]:
    return [f"{n:02d} {titulo} Vol {vol} Quendel" for n in numeros]


D6 = delante(SALTOS)
D7 = [f"Zorvak v{n}" for n in range(90, 94)]
D7_RANGO = [f"Zorvak - Volumen {n} ({n * 5}-{n * 5 + 4})" for n in range(1, 5)]
NUEVOS = {"RS-D6": D6, "RS-D7": D7, "RS-D7 con rango": D7_RANGO}
nuevos = pytest.mark.parametrize("grupo", NUEVOS.values(), ids=NUEVOS)


def sin_posicion(r) -> bool:
    return not de(r, "posicion_lectura", fuente=None)


# ── RS-D6 (§3.1) ─────────────────────────────────────────────────────────────────────────────────

def test_d6_numero_delante_del_titulo():  # C7b3-01
    assert preferidas(D6) == dict(zip(D6, ("01", "02", "03", "09", "14", "20"), strict=True)) and reglas_elegidas(D6) == {"RS-D6"}
    r = carpeta(D6)[3]
    assert (r.principal.funcion, r.principal.ambito, r.principal.estado) == ("numero_editorial", "publicacion", "hipotesis")
    assert {("09", "candidato"), ("Vol 02", "volumen")} <= alt(r) and "numero_o_posicion" in r.incertidumbres
    assert razon(r, r.principal).motivo == "patron_de_carpeta"


@pytest.mark.parametrize("nombre", ["33 Zorvak Vol 02", "33 Zorvak Vol 02 Quendel", "051 - Zorvak"])
def test_d6_nombre_solo_no_promueve(nombre):  # C7b3-02
    assert indeterminada(res(nombre)) and resultado(carpeta([nombre])[0]) == resultado(res(nombre))
    assert resultado(carpeta([nombre] * 6)[0]) == resultado(res(nombre))


def test_d6_coleccion_completa_se_abstiene():  # C7b3-03
    completa = delante(range(1, 13))
    assert igual_que_solo(completa) and not preferidas(completa)
    assert all((f"{i:02d}", "candidato") in alt(r) for i, r in enumerate(carpeta(completa), 1))


def test_d6_sin_volumen_se_abstiene():  # C7b3-04
    sin_volumen = [n.replace(" Vol 02", "") for n in D6]
    assert igual_que_solo(sin_volumen) and not preferidas(sin_volumen)


@pytest.mark.parametrize("otro", ["42 Tavira Vol 1 Quendel", "42 Tavira", "42 - Tavira Olmeque", "42- Tavira 5 por Quendel"])
def test_d6_otro_titulo_con_prefijo_se_abstiene(otro):  # C7b3-05
    juntos = [*D6, otro]
    assert not preferidas(juntos) and igual_que_solo(juntos, range(6)) and contradicciones(juntos)[:6] == ["Z1"] * 6
    assert len(preferidas([*D6, "Tavira #5", "Tavira"])) == 6  # sin prefijo no hay un orden común


def test_d6_prefijo_decimal_ni_se_elige_ni_contradice():  # C7b3-06
    juntos = [*D6, "09.1 Zorvak Vol 02 Quendel", "14.1 - 259 Tavira"]
    assert preferidas(juntos) == preferidas(D6) and len(preferidas(D6)) == 6
    assert igual_que_solo(juntos, [6, 7]) and contradicciones(juntos)[6] == "Z2" and sin_posicion(carpeta(juntos)[6])


@pytest.mark.parametrize("raro", ["30 Zorvak Vol 02 Annual 1", "30 Zorvak Vol 02 Especial", "30 Zorvak Vol 02 5 Quendel"])
def test_d6_otra_cifra_o_anual_se_abstiene(raro):  # C7b3-07
    juntos = [*D6, raro]
    assert preferidas(juntos) == preferidas(D6) and len(preferidas(D6)) == 6
    assert resultado(carpeta(juntos)[6]) == resultado(res(raro)) and contradicciones(juntos)[6] == "Z3"
    assert not preferidas([*delante((1, 2, 3)), raro])  # tres y el dudoso: no completa la serie


def test_d6_cifras_que_no_contradicen():  # C7b3-07, control
    assert len(preferidas([f"{n} (2001) [33]" for n in D6])) == len(preferidas([f"{n} y Olmeque5000" for n in D6])) == 6


# ── E1: huecos y decimales ───────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("total", [5, 6, 7, 12, 40])
def test_d6_perder_uno_o_dos_archivos_no_crea_preferencias(total):  # C7b3-17
    completa = delante(range(1, total + 1))
    parejas = list(itertools.combinations(range(total), 2))
    quitados = [*((i,) for i in range(total)), *(parejas if total <= 12 else random.Random(7).sample(parejas, 12))]
    for fuera in quitados:
        assert not preferidas([n for i, n in enumerate(completa) if i not in fuera]), fuera


def test_d6_umbral_estricto_con_valores_distintos():  # D-7: 3 * huecos > amplitud
    from zascarr.core.numeracion_formas import _con_huecos
    assert not _con_huecos({1, 2, 3, 6}) and _con_huecos({1, 2, 3, 7})  # 2 de 6 es un tercio justo; 3 de 7, más
    for total in range(5, 41):
        completa = set(range(1, total + 1))
        assert not any(_con_huecos(completa - set(q)) for k in (0, 1, 2) for q in itertools.combinations(completa, k) if len(completa) - k >= 4)
    assert not preferidas([*delante((1, 2, 3, 6)), *delante((1, 2, 3)) * 3])  # las copias no cuentan


def test_d6_lista_de_lectura_incompleta_con_volumen():  # C7b3-18, LÍMITE CONOCIDO
    posiciones = range(1, 13)
    pocos = delante(p for p in posiciones if p not in (4, 7, 8, 11))
    assert not preferidas(pocos)
    muchos = delante(p for p in posiciones if p not in (4, 6, 7, 8, 11))
    # Por el nombre es idéntica a una colección incompleta: se elige MAL. Por eso solo es `preferida` y no se conecta sin validar.
    assert len(preferidas(muchos)) == 7
    for r in carpeta(muchos):
        assert r.principal.estado == "hipotesis" and (r.principal.literal, "candidato") in alt(r) and "numero_o_posicion" in r.incertidumbres
        assert {n.funcion for n in mod().a_numeros_de_archivo(r) if n.valor == r.principal.literal} == {e4.FuncionNumero.DESCONOCIDA}


@pytest.mark.parametrize("resto", ["{:02d} Zorvak Vol 01 Quendel", "{:02d} Zorvak Vol 02 Annual 1", "{:02d} Zorvak"])
def test_d6_dos_volumenes_con_un_orden_comun(resto):  # C7b3-22, H-12 y D-8
    mitad = delante((1, 2, 3, 7, 8, 11))
    assert len(preferidas(mitad)) == 6
    lista = [*mitad, *(resto.format(n) for n in (4, 5, 6, 9, 10, 12))]  # juntos, del 1 al 12 sin huecos
    assert not preferidas(lista) and igual_que_solo(lista)
    decimales = [f"{n}.5 Zorvak Vol 01 Quendel" for n in (4, 5, 6, 9, 10)]
    assert preferidas([*mitad, *decimales]) == preferidas(mitad)  # un decimal no ocupa una posición (E1)


def test_d6_dos_volumenes_incompletos_se_eligen():  # C7b3-22, control
    juntos = [*D6, *delante((1, 2, 3, 30, 35), vol="01")]
    assert len(preferidas(juntos)) == 11


def test_d6_coleccion_con_decimales_legitimos():  # C7b3-19
    decimales = [f"{n} Zorvak Vol 02 Quendel" for n in ("1.5", "2.5", "3.5", "9.1")]
    rs = carpeta([*decimales, *D6])
    for n, r in zip(decimales, rs, strict=False):
        assert indeterminada(r) and sin_posicion(r) and (n.split()[0], "candidato") in alt(r)
    assert preferidas([*decimales, *D6]) == preferidas(D6)
    assert not preferidas([*decimales, *delante((1, 2, 3))])  # no completan la serie
    assert not preferidas([*decimales, *delante(range(1, 9)), "20.5 Zorvak Vol 02 Quendel"])  # ni abren huecos


def test_d6_completar_la_coleccion_retira_la_preferencia():  # C7b3-20, LÍMITE CONOCIDO
    assert len(preferidas(D6)) == 6
    completa = delante(range(1, 21))
    assert not preferidas(completa) and ("09", "candidato") in alt(carpeta(completa)[8])


# ── RS-D7 (§3.2) ─────────────────────────────────────────────────────────────────────────────────

def test_d7_volumen_correlativo_es_tomo():  # C7b3-08
    for grupo, numeros in ((D7, ("90", "91", "92", "93")), (D7_RANGO, ("1", "2", "3", "4"))):
        rs = carpeta(grupo)
        assert [(num(r.principal), str(r.principal.funcion)) for r in rs] == [(n, "tomo") for n in numeros] and reglas_elegidas(grupo) == {"RS-D7"}
        assert all(len(de(r, "volumen")) == 1 and de(r, "volumen")[0] in r.alternativas and "numero_o_volumen" in r.incertidumbres for r in rs)
    assert all(de(r, "rango")[0] in r.alternativas and "rango_sin_extremo_individual" in r.incertidumbres for r in carpeta(D7_RANGO))


@pytest.mark.parametrize("hermano", ["Zorvak v2 05", "Zorvak v2 #5", "Zorvak v2 7 por Quendel"])
def test_d7_hermano_con_numero_se_abstiene(hermano):  # C7b3-09
    juntos = [*D7, hermano]
    assert not preferidas(juntos) and igual_que_solo(juntos) and contradicciones(juntos)[:4] == ["W1"] * 4
    assert len(preferidas([*D7, "Tavira v2 05"])) == 4


def test_d7_anual_no_cuenta():  # C7b3-09: un anual no presta su volumen a la serie (`RS-R5b`)
    juntos = [*D7[:3], "Zorvak v93 Especial"]
    assert not preferidas(juntos)
    assert preferidas([*D7, "Zorvak v94 Especial"]) == preferidas(D7)


@pytest.mark.parametrize("cuantos", [1, 2, 3])
def test_d7_grupo_corto_se_abstiene(cuantos):  # C7b3-10
    for grupo in (D7, D7_RANGO):
        assert igual_que_solo(grupo[:cuantos]) and not preferidas(grupo[:cuantos]) and not preferidas([grupo[0]] * 6)


# ── Ranura con el número igual al volumen (§3.3) ─────────────────────────────────────────────────

@pytest.mark.parametrize("grupo, uno, regla", [(D4, "Zorvak vol1 n║01 por Quendel", "RS-D4"), (D2, "Zorvak Vol1 01 por Quendel", "RS-D2")])
def test_ranura_numero_igual_al_volumen(grupo, uno, regla):  # C7b3-11
    juntos = [uno, *grupo]
    assert preferidas(juntos) == {uno: "01", **preferidas(grupo)} and reglas_elegidas(juntos) == {regla}
    r = carpeta(juntos)[0]
    assert r.principal.inicio == uno.index("01") and len(de(r, "volumen")) == 1 and "solo_parser_actual" not in r.incertidumbres
    assert indeterminada(res(uno)) and resultado(carpeta([uno])[0]) == resultado(res(uno))
    assert not preferidas([uno, *grupo[:2]])


def test_ranura_no_corrige_al_parser():  # C7b3-12
    grupo = [n.replace("║", "░") for n in D4]
    assert igual_que_solo(grupo) and not preferidas(grupo)
    distinta = "Zorvak vol1 n░02 por Quendel"
    assert igual_que_solo([distinta, *D4], [0])


# ── Sombra (§4 y §1.1) ───────────────────────────────────────────────────────────────────────────

def test_sombra_cuenta_numero_propio_identificado():  # C7b3-13
    def cuenta(*nombres):
        return sombra().informe_sombra([res(n) for n in nombres], huella_ids="a", sha_modulo="b")["numero_propio_identificado"]
    assert cuenta("Zorvak Annual #01") == cuenta("Zorvak Especial #3") == cuenta("Zorvak Vol 02 Annual 2") == 1
    assert cuenta("Zorvak Anual #19 Quendel 5", "Zorvak #12 Annual 2", "Zorvak #5", "Zorvak Vol 02") == 0
    r = res("Zorvak Annual #01")
    assert indeterminada(r) and ("01", "numero_propio") in alt(r)


def grupos(carpetas, dictaminados=()):
    return sombra().informe_grupos([carpeta(c) for c in carpetas], dictaminados=dictaminados, huella_ids="a" * 64, sha_modulo="b" * 64)


def test_sombra_cuenta_grupos_y_no_solo_archivos():  # C7b3-21
    tavira = [n.replace("Zorvak", "Tavira") for n in D7]
    informe = grupos([[*D6, "09.1 Zorvak Vol 02 Quendel"], [*D7, *tavira], D7_RANGO, delante(range(1, 13))], dictaminados={(0, 0), (0, 1), (0, 6), (2, 0), (3, 0)})
    assert informe["reglas"] == {
        "RS-D6": {"archivos": 6, "grupos": 1, "grupos_independientes": 1, "grupos_con_dictamen": 1, "grupos_con_contradicciones": 1},
        "RS-D7": {"archivos": 12, "grupos": 3, "grupos_independientes": 2, "grupos_con_dictamen": 1, "grupos_con_contradicciones": 0}}
    assert not [t for t in ("Zorvak", "Tavira", "Quendel") if t in json.dumps(informe, ensure_ascii=False)]
    with pytest.raises(ValueError):
        sombra().informe_grupos([], dictaminados=(), huella_ids="", sha_modulo="b")


def test_sombra_cuenta_todas_las_reglas_de_carpeta():  # C7b3-21
    reglas = grupos([NOVENTA, COLECCION_B, *GRUPOS.values()])["reglas"]
    assert set(reglas) == {"RS-TIT1", "RS-COL1", *(f"RS-D{i}" for i in range(1, 6))}
    assert reglas["RS-D1"]["archivos"] == 8 and reglas["RS-D1"]["grupos_independientes"] == 2
    assert reglas["RS-TIT1"]["archivos"] == len(NOVENTA) and reglas["RS-TIT1"]["grupos"] == 1


# ── Abstenciones, metamórficas e invariantes ─────────────────────────────────────────────────────

def test_abstenciones_que_se_mantienen():  # C7b3-14
    arco = [f"{p} - {t} Quendel Olmeque {i}" for i, (p, t) in enumerate(((10, "Zor 226"), (11, "Tav 836"), (12, "Zor 227"), (13, "Tav 837")), 1)]
    recoge = [f"Zorvak {n:02d} - Tavira {n - 2} - Quendel" for n in range(4, 6)]
    for juntos, cifras in ((arco, ("226", "1")), (recoge, ("4", "2"))):
        assert all(indeterminada(r) for r in carpeta(juntos)) and igual_que_solo(juntos)
        assert set(cifras) <= {num(x) for x in carpeta(juntos)[0].lecturas}
    especial = [f"{p}.- Zorvak Archivos Secretos & Orígenes {n:02d} por Quendel" for p, n in ((187, 1), (194, 2), (201, 3))]
    assert all(indeterminada(r) for r in carpeta(especial))


@nuevos
def test_metamorficas_7b3(grupo):  # C7b3-15
    esperado = preferidas(grupo)
    assert len(esperado) == len(grupo)
    for semilla in range(4):
        otro = [*grupo, *grupo[:2], "Olmeque #3", "Olmeque", "Quendel 1998"]
        random.Random(semilla).shuffle(otro)
        assert preferidas(otro) == esperado
    for viejo, nuevo in (("Zorvak", "Dravia Hexel"), ("Quendel", "Olmeque")):
        assert list(preferidas([n.replace(viejo, nuevo) for n in grupo]).values()) == list(esperado.values())
    for i in range(len(grupo)):
        assert set(preferidas(grupo[:i] + grupo[i + 1:]).items()) <= set(esperado.items())


@nuevos
def test_invariantes_7b3(grupo):  # C7b3-16
    nombres = [*grupo, *CASOS]
    solos = carpeta(grupo)
    assert all(r.resolucion == "preferida" and r.principal.estado == "hipotesis" for r in solos)
    informe = sombra().informe_sombra(carpeta(nombres), huella_ids="x", sha_modulo="y")
    assert informe["violaciones_r4"] == informe["perdidas_de_identificacion"] == 0
    for n, r in zip(grupo, solos, strict=True):
        assert _sin_perdida(r) and n not in json.dumps(r.a_dict(), ensure_ascii=False) and "solo_parser_actual" not in r.incertidumbres
        assert {z.regla for z in r.razones} <= {x.id for x in mod().CATALOGO} and sombra().clasificar_acuerdo(r) == sombra().clasificar_acuerdo(res(n))
        assert {x.funcion for x in mod().a_numeros_de_archivo(r) if x.valor == r.principal.literal} == {e4.FuncionNumero.DESCONOCIDA}
