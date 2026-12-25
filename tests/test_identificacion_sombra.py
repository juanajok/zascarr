# ruff: noqa: E501
"""BL-INT8, fase de diagnóstico: las reglas puras. Contrato: `docs/design/especificacion-BL-INT8.md` §3.4. Nombres sintéticos."""
from __future__ import annotations

import ast
import dataclasses
from pathlib import Path

import pytest
from zascarr.core.identificacion_sombra import Causa, Ficha, Pistas, Subcausa

from zascarr.core import identificacion_sombra as sombra
from zascarr.core.interpretaciones import _NOTAS
from zascarr.core.numeracion_resuelta import resolver_numeracion
from zascarr.utils.naming import parse_comic_filename

SRC = Path(__file__).resolve().parents[1] / "src/zascarr"
CON_SERIE = Pistas(titulo=True, candidata=True, numero=True)


def ficha(n: int, carpeta: str = "c1", **kw) -> Ficha:
    base = {"id": f"id{n}", "carpeta": carpeta, "causa": Causa.SIN_SERIE_CANDIDATA, "titulo": "zorvak", "numero": str(n)}
    return Ficha(**{**base, **kw})


def informe(fichas, **kw):
    return sombra.informe(fichas, **{"huella_ids": "h", "sha_modulos": "s", "catalogo": (1, 2, 3), **kw})


# ── P5–P9 y P40: causas y subcausas ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("pistas,causa", [
    (dataclasses.replace(CON_SERIE, destino=True), Causa.IDENTIFICADO),
    (Pistas(titulo=True, alternativa=True, numero=True), Causa.TITULO_QUIZA_MAL_LEIDO),
    (Pistas(titulo=True, numero=True), Causa.SIN_SERIE_CANDIDATA),
    (dataclasses.replace(CON_SERIE, nota="empate ambiguo: ['a', 'b']"), Causa.VARIAS_EDICIONES),
    (dataclasses.replace(CON_SERIE, numero=False, empate=True), Causa.VARIAS_EDICIONES),
    (dataclasses.replace(CON_SERIE, nota="volumen distinto: x"), Causa.NUMERACION_INCOMPATIBLE),
    (dataclasses.replace(CON_SERIE, nota="número '4' compartido entre ediciones en 'x'"), Causa.FORMATO_INCOMPATIBLE),
    (dataclasses.replace(CON_SERIE, sin_ese_numero=True), Causa.SERIE_SIN_ESE_NUMERO),
    (dataclasses.replace(CON_SERIE, nota="el número '4' de 'x' ya tiene archivos con otro título: y"), Causa.INFORMACION_INSUFICIENTE),
    (dataclasses.replace(CON_SERIE, numero=False), Causa.INFORMACION_INSUFICIENTE),
    (Pistas(), Causa.INFORMACION_INSUFICIENTE),
    (dataclasses.replace(CON_SERIE, nota="una nota que nadie conoce"), Causa.SIN_CLASIFICAR),
])
def test_causas_del_diagnostico(pistas, causa):  # P5
    assert sombra.diagnosticar(pistas)[0] is causa


def test_la_primera_causa_del_orden_manda():  # P5
    a_la_vez = dataclasses.replace(CON_SERIE, lectura=Subcausa.SIN_FUNCION, sin_ese_numero=True)
    assert sombra.diagnosticar(a_la_vez) == (Causa.NUMERACION_INCOMPATIBLE, Subcausa.SIN_FUNCION)
    assert sombra.diagnosticar(dataclasses.replace(a_la_vez, nota="empate ambiguo: x"))[0] is Causa.VARIAS_EDICIONES


def test_sin_serie_candidata_separa_las_parecidas():  # P5
    assert sombra.diagnosticar(Pistas(titulo=True, parecida=True))[1] is Subcausa.ALGUNA_PARECIDA
    assert sombra.diagnosticar(Pistas(titulo=True))[1] is Subcausa.NINGUNA


def test_causas_excluyentes_y_suman_el_total():  # P6
    fichas = [ficha(i, causa=c) for i, c in enumerate(Causa)] + [ficha(90, estable=False), ficha(91, vinculado=True)]
    r = informe(fichas)
    assert sum(x["archivos"] for x in r["causas"].values()) + r["inestables"]["archivos"] == r["pendientes"]["archivos"] == len(Causa) + 1


def test_toda_nota_del_matcher_tiene_causa():  # P8 (que `_NOTAS` las cubre todas lo comprueba C21 de BL-INT4)
    assert set(sombra.CAUSA_DE_NOTA) == {p.pattern for p, _m in _NOTAS}


@pytest.mark.parametrize("nombre,esperada", [
    ("Zorvak #04 (1998).cbz", None),
    ("Zorvak Annual #2.cbz", None),
    ("Autor - Zorvak - 03 - Quendel - 2021.cbr", Subcausa.ACREDITADA),
])
def test_subcausas_de_numeracion_incompatible(nombre, esperada):  # P40
    parsed = parse_comic_filename(nombre)
    assert sombra.subcausa_de_lectura(resolver_numeracion(nombre, parser=parsed), parsed) is esperada


def test_subcausas_cubren_todos_los_motivos_del_resolutor():  # P40
    from zascarr.core.numeracion_resuelta import _SEGUN_FUNCION
    motivos = {m for _f, m in _SEGUN_FUNCION} | {"misma_evidencia", "titulo_y_numero", "otra_edicion", "es_anio", "protegida", "es_aniversario"}
    assert motivos <= set(sombra.SUBCAUSA_DE_MOTIVO)
    assert set(sombra.SUBCAUSA_DE_MOTIVO.values()) == {None, Subcausa.ACREDITADA, Subcausa.AMBIGUA, Subcausa.SIN_FUNCION}


# ── P34 y P35: beneficio incremental ────────────────────────────────────────────────────────────

def test_lecturas_admisibles_respetan_el_motivo_de_7b():  # P34 (E2, solo para contar)
    adm = lambda n: set(sombra.lecturas_admisibles(resolver_numeracion(n)))  # noqa: E731
    assert adm("Zorvak #04 de 6.cbr") == {"4"}
    assert adm("Autor - Zorvak - 03 - Quendel - 2021.cbr") == {"3"}
    assert adm("Zorvak #1-12.cbr") == set()                      # los extremos de un rango no compiten
    assert "5" not in adm("05 - Zorvak.cbr")                     # ¿número o posición?


def test_beneficio_incremental_separa_lo_que_ya_da_la_interfaz():  # P34
    r = informe([ficha(1), ficha(2, adicional=True, en_interfaz=True), ficha(3, adicional=True), ficha(4, en_interfaz=True),
                 ficha(5, adicional=True, vinculado=True)])["beneficio"]
    assert (r["pendientes"], r["adicional"], r["ya_en_interfaz"], r["restantes"]) == (4, 2, 1, 1)


def test_maximo_alcanzable_exige_serie_candidata():  # P35
    r = informe([ficha(1, "a", adicional=True, serie="s1"), ficha(2, "b", adicional=True, serie="s1"),   # misma serie: un grupo
                 ficha(3, "c", adicional=True, serie="s2"), ficha(4, "c", adicional=True, serie="s3"),   # misma carpeta: un grupo
                 ficha(5, "d", adicional=True), ficha(6, "e", serie="s4"),
                 ficha(7, "f", adicional=True, serie="s5", causa=Causa.IDENTIFICADO)])["beneficio"]
    assert (r["alcanzable"], r["grupos_alcanzables"]) == (4, 2)


# ── P36–P39: altas por carpeta ──────────────────────────────────────────────────────────────────

def carpeta(nombre: str, n: int, desde: int = 1, **kw) -> list[Ficha]:
    return [ficha(i, nombre, id=f"{nombre}-{i}", **kw) for i in range(desde, desde + n)]


def test_tramos_de_carpetas_no_se_solapan():  # P36
    fichas = [*carpeta("a", 2), *carpeta("b", 4), *carpeta("c", 7), *carpeta("d", 12), *carpeta("e", 10)]
    r = informe(fichas)["altas"]["homogenea"]
    assert {k: (v["carpetas"], v["archivos"]) for k, v in r["tramos"].items()} == {
        "1-2": (1, 2), "3-4": (1, 4), "5-9": (1, 7), "10+": (2, 22)}
    assert sum(v["archivos"] for v in r["tramos"].values()) == len(fichas)
    assert {k: (v["carpetas"], v["archivos"]) for k, v in r["acumulado"].items()} == {"3+": (4, 33), "5+": (3, 29), "10+": (2, 22)}


@pytest.mark.parametrize("a,b", [({"volumen": 1}, {"volumen": 2}), ({"formato": "tomo"}, {"formato": "integral"}), ({}, {"propia": True})])
def test_carpetas_con_senales_contradictorias_van_aparte(a, b):  # P37
    r = informe([*carpeta("a", 2, **a), *carpeta("a", 2, desde=3, **b)])["altas"]
    assert r["senales_contradictorias"]["tramos"]["3-4"] == {"carpetas": 1, "archivos": 4}
    assert r["homogenea"]["tramos"]["3-4"]["carpetas"] == 0


def test_carpeta_mezclada_por_titulo_o_por_causa():  # P37
    r = informe([*carpeta("a", 3), *carpeta("a", 1, desde=9, titulo="otra"),
                 *carpeta("b", 3), *carpeta("b", 1, desde=9, causa=Causa.IDENTIFICADO)])["altas"]
    assert r["mezclada"]["archivos"] == 7 and r["homogenea"]["archivos"] == 0
    assert r["mezclada"]["grupos_de_3_o_mas"] == {"grupos": 2, "archivos": 6}


@pytest.mark.parametrize("numeros,clase", [
    (["1", "2", "3"], "correlativa"), (["07", "8", "9", "9"], "correlativa"), (["1", "2", "5"], "irregular"),
    (["1", "2", None], "irregular"), (["1", "2", "2.5"], "irregular"), ([None, None, None], "sin_numeros")])
def test_numeracion_correlativa_e_irregular(numeros, clase):  # P38
    r = informe([ficha(i, numero=n) for i, n in enumerate(numeros)])["altas"]["homogenea"]["numeracion"]
    assert r[clase] == {"carpetas": 1, "archivos": len(numeros)} and sum(x["carpetas"] for x in r.values()) == 1


def test_un_titulo_en_dos_carpetas_es_una_decision():  # P39
    r = informe([*carpeta("a", 3), *carpeta("b", 5), *carpeta("c", 3, titulo="quendel")])["altas"]
    assert r["homogenea"]["titulos_3+"] == 2 and r["titulos_distintos"] == 2


# ── P26, P27 y P32 ──────────────────────────────────────────────────────────────────────────────

def test_cada_recuento_lleva_archivos_y_carpetas():  # P26
    r = informe([ficha(1, "a"), ficha(2, "a"), ficha(3, "b", estable=False)])
    assert r["causas"]["sin_serie_candidata"] == {"archivos": 2, "carpetas": 1}
    for bloque in (r["pendientes"], r["inestables"], r["vinculados"], *r["causas"].values(), *r["subcausas"].values()):
        assert set(bloque) == {"archivos", "carpetas"}


@pytest.mark.parametrize("falta", ["huella_ids", "sha_modulos"])
def test_sin_huellas_no_hay_informe(falta):  # P27
    with pytest.raises(ValueError):
        informe([ficha(1)], **{falta: ""})


def test_importador_y_app_no_importan_la_sombra():  # P32
    usan = set()
    for f in SRC.rglob("*.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            nombres = [n.module or ""] + [f"{n.module}.{a.name}" for a in n.names] if isinstance(n, ast.ImportFrom) else [a.name for a in n.names] if isinstance(n, ast.Import) else []
            if any("identificacion_sombra" in x for x in nombres):
                usan.add(f.relative_to(SRC).as_posix())
    assert usan == {"cli/interpretar.py", "services/identificacion_sombra.py"}
