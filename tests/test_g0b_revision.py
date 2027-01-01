# ruff: noqa: E501
"""BL-IA02 (G0-b): fichas antes del primer sello (§3.2) y revisión ciega de indeterminados (§3.3).

G32–G37. Datos sintéticos y fuentes simuladas; nada sale a la red ni a la base.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import re
import sys
from pathlib import Path
from uuid import uuid4

import pytest

RAIZ = Path(__file__).resolve().parents[1]
MARCA = "MARCADOR_G0B_REV"


def _cargar(nombre):
    spec = importlib.util.spec_from_file_location(nombre, RAIZ / "scripts" / "medicion" / f"{nombre}.py")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = modulo
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture(scope="module")
def g():
    _cargar("medir_ambiguedad_cola")
    return _cargar("g0b")


S_A, S_B = str(uuid4()), str(uuid4())
CATALOGO = [
    {"series_id": S_A, "title": f"{MARCA} Galaxia", "start_year": 1987, "volume": 1, "publisher": "Zinco", "numeros": ["1"], "ids_externos": {}},
    {"series_id": S_B, "title": f"{MARCA} Galaxia", "start_year": 2011, "volume": 2, "publisher": "ECC", "numeros": ["1"], "ids_externos": {}},
]
FUENTES = ["gcd", "comic_vine"]
RESPONDIERON = "gcd=respondio;comic_vine=respondio"


def _filas(n=6):
    return [{"id": f"e{i:03d}", "tarea": "elegir_edicion",
             "ruta": f"/media/{MARCA}/Galaxia/{MARCA} Galaxia {i + 1:02d}.cbz", "nombre": f"{MARCA} Galaxia {i + 1:02d}.cbz",
             "meta": {"match_status": "unsorted", "notes": ["empate ambiguo: [...]"],
                      "candidates": [{"series_id": S_A, "title": "x", "start_year": None, "score": 0.9},
                                     {"series_id": S_B, "title": "x", "start_year": None, "score": 0.9}]}}
            for i in range(n)]


def _escribir(ruta, columnas, filas):
    with ruta.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columnas)
        w.writeheader()
        w.writerows(filas)


def _anotar(g, exp, ruta, respuestas):
    g.exportar(exp, "elegir_edicion", ruta)
    with ruta.open(encoding="utf-8") as f:
        lector = csv.DictReader(f)
        columnas, filas = lector.fieldnames, list(lector)
    for fila in filas:
        fila.update(respuestas[fila["caso"]])
    _escribir(ruta, columnas, filas)


def _expediente_con_indeterminados(g, tmp_path):
    """e000–e002 anotados con edición; e003–e005, `indeterminable`."""
    exp = g.congelar(_filas(), CATALOGO, semilla=1300, fuentes=FUENTES)
    ruta = tmp_path / "anotacion.csv"
    respuestas = {f"e{i:03d}": {"edicion": f"catalogo:{S_B}", "fuentes_consultadas": RESPONDIERON} for i in range(3)}
    respuestas.update({f"e{i:03d}": {"edicion": "indeterminable", "fuentes_consultadas": RESPONDIERON} for i in range(3, 6)})
    _anotar(g, exp, ruta, respuestas)
    return exp, ruta


# ── G32: fichas antes del primer sello ──────────────────────────────────────────────────────────

async def test_fichas_lista_todas_las_fuentes_con_estado_y_sin_recomendar(g, tmp_path):
    exp, ruta = _expediente_con_indeterminados(g, tmp_path)
    llamadas = []

    async def buscar_fichas(fuente, texto):
        llamadas.append((fuente, texto))
        if fuente == "gcd":
            return "ok", [{"id": "gcd:900", "titulo": texto, "anio": 2011, "editorial": "ECC", "enlace": "https://ej/900"},
                          {"id": "gcd:100", "titulo": texto, "anio": 1987, "editorial": "Zinco", "enlace": "https://ej/100"}]
        return "limite_de_cortesia", []

    lista = await g.listar_fichas(exp, "elegir_edicion", g.casos_indeterminables(ruta), FUENTES, buscar_fichas)
    assert sorted(lista) == ["e003", "e004", "e005"]                    # solo los indeterminables
    caso = lista["e003"]
    variantes = {c["variante"] for c in caso["consultas"]}
    assert len(variantes) >= 2 and {c["fuente"] for c in caso["consultas"]} == set(FUENTES)
    assert {c["estado"] for c in caso["consultas"] if c["fuente"] == "comic_vine"} == {"no_consultada_con_exito"}
    assert [f["id"] for f in caso["fichas"]["gcd"]] == ["gcd:100", "gcd:900"]   # ordenadas por identificador
    for ficha in caso["fichas"]["gcd"]:
        assert set(ficha) == {"id", "titulo", "anio", "editorial", "enlace"}     # sin campo de preferencia
    assert "recomendada" not in json.dumps(lista) and "puntuacion" not in json.dumps(lista)


# ── G33–G37: revisión ciega ─────────────────────────────────────────────────────────────────────

async def _evaluado(g, tmp_path, propuestas_boton, propuestas_agente):
    exp, ruta = _expediente_con_indeterminados(g, tmp_path)
    exp = g.sellar_tarea(exp, "elegir_edicion", ruta)

    def estrategia(tabla):
        async def decidir(caso, foto):
            return g.Propuesta(caso=caso, edicion=tabla.get(caso)), []
        return decidir

    exp = await g.evaluar_tarea(exp, "elegir_edicion", "boton", estrategia(propuestas_boton))
    exp = await g.evaluar_tarea(exp, "elegir_edicion", "agente", estrategia(propuestas_agente))
    return exp, ruta


BOTON = {"e000": f"catalogo:{S_B}", "e003": "gcd:900"}
AGENTE = {"e000": f"catalogo:{S_B}", "e001": f"catalogo:{S_B}", "e003": "gcd:900", "e004": "gcd:100", "e005": "gcd:555"}


async def test_revision_exportar_pares_unicos_mezclados_y_sin_estrategia(g, tmp_path):
    exp, ruta = await _evaluado(g, tmp_path, BOTON, AGENTE)
    salida = tmp_path / "revision.csv"
    exp = g.revision_exportar(exp, "elegir_edicion", ruta, salida, semilla=1300)
    with salida.open(encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    # Pares únicos sobre indeterminados: (e003, gcd:900) una sola vez aunque lo propongan los dos.
    assert sorted((exp["tareas"]["elegir_edicion"]["revision"]["pares"][r["par"]]["caso"], r["ficha"]) for r in filas) == \
        [("e003", "gcd:900"), ("e004", "gcd:100"), ("e005", "gcd:555")]
    texto = salida.read_text(encoding="utf-8").lower()
    assert "boton" not in texto and "agente" not in texto and "estrategia" not in texto
    for columna in ("par", "archivo", "carpeta", "ficha", "enlace", "veredicto", "equivalentes"):
        assert columna in filas[0]
    otra = tmp_path / "revision2.csv"
    exp2 = g.revision_exportar(exp, "elegir_edicion", ruta, otra, semilla=1300)
    assert otra.read_text(encoding="utf-8") == salida.read_text(encoding="utf-8")    # mismo orden con la misma semilla
    assert exp2["tareas"]["elegir_edicion"]["revision"]["pares"] == exp["tareas"]["elegir_edicion"]["revision"]["pares"]


def _revisar(salida, veredictos: dict[str, dict], exp):
    pares = exp["tareas"]["elegir_edicion"]["revision"]["pares"]
    with salida.open(encoding="utf-8") as f:
        lector = csv.DictReader(f)
        columnas, filas = lector.fieldnames, list(lector)
    for fila in filas:
        fila.update(veredictos[(pares[fila["par"]]["caso"], fila["ficha"])])
    _escribir(salida, columnas, filas)


async def test_revision_sellar_valida_veredictos_y_tiene_su_propia_huella(g, tmp_path):
    exp, ruta = await _evaluado(g, tmp_path, BOTON, AGENTE)
    salida = tmp_path / "revision.csv"
    exp = g.revision_exportar(exp, "elegir_edicion", ruta, salida, semilla=1300)
    _revisar(salida, {("e003", "gcd:900"): {"veredicto": "quizas"},
                      ("e004", "gcd:100"): {"veredicto": "no_lo_es"},
                      ("e005", "gcd:555"): {"veredicto": "no_se_puede_saber"}}, exp)
    with pytest.raises(g.AnotacionInvalidaError):
        g.revision_sellar(exp, "elegir_edicion", salida)
    _revisar(salida, {("e003", "gcd:900"): {"veredicto": "es_la_edicion", "equivalentes": "comic_vine:77"},
                      ("e004", "gcd:100"): {"veredicto": "no_lo_es"},
                      ("e005", "gcd:555"): {"veredicto": "no_se_puede_saber"}}, exp)
    sellado = g.revision_sellar(exp, "elegir_edicion", salida)
    huella = sellado["tareas"]["elegir_edicion"]["revision"]["huella"]
    assert len(huella) == 64 and huella != sellado["tareas"]["elegir_edicion"]["huella_anotacion"]


async def _con_acta(g, tmp_path):
    exp, ruta = await _evaluado(g, tmp_path, BOTON, AGENTE)
    salida = tmp_path / "revision.csv"
    exp = g.revision_exportar(exp, "elegir_edicion", ruta, salida, semilla=1300)
    _revisar(salida, {("e003", "gcd:900"): {"veredicto": "es_la_edicion", "equivalentes": "comic_vine:77"},
                      ("e004", "gcd:100"): {"veredicto": "no_lo_es"},
                      ("e005", "gcd:555"): {"veredicto": "no_se_puede_saber"}}, exp)
    return g.revision_sellar(exp, "elegir_edicion", salida), ruta, salida


async def test_informe_aplica_el_acta_a_las_dos_estrategias_y_no_toca_la_anotacion(g, tmp_path):
    exp, ruta, salida = await _con_acta(g, tmp_path)
    anotacion_antes = ruta.read_bytes()
    informe = g.informe_tarea(exp, "elegir_edicion", ruta, ruta_revision=salida)
    assert ruta.read_bytes() == anotacion_antes
    assert informe["n"] == 6                                            # mismos denominadores
    # Botón: e000 (acierto) + e003 recuperado; agente: e000, e001 + e003 recuperado; e004 y e005 son error.
    assert informe["boton"]["aciertos"] == 2 and informe["boton"]["errores"] == 0
    assert informe["agente"]["aciertos"] == 3 and informe["agente"]["errores"] == 2


async def test_informe_no_se_emite_sin_acta_si_hay_propuestas_sobre_indeterminados(g, tmp_path):
    exp, ruta = await _evaluado(g, tmp_path, BOTON, AGENTE)
    with pytest.raises(g.RevisionPendienteError):
        g.informe_tarea(exp, "elegir_edicion", ruta)
    # Sin propuestas sobre indeterminados, no hace falta acta.
    otra = tmp_path / "sin"
    otra.mkdir()
    exp2, ruta2 = await _evaluado(g, otra, {"e000": f"catalogo:{S_B}"}, {"e001": f"catalogo:{S_B}"})
    informe = g.informe_tarea(exp2, "elegir_edicion", ruta2)
    assert informe["revision_ciega"]["pares_revisados"] == 0


async def test_informe_publica_aciertos_recuperados_y_propuestas_sin_verificar(g, tmp_path):
    exp, ruta, salida = await _con_acta(g, tmp_path)
    informe = g.informe_tarea(exp, "elegir_edicion", ruta, ruta_revision=salida)
    assert informe["revision_ciega"] == {"pares_revisados": 3, "aciertos_recuperados_boton": 1,
                                         "aciertos_recuperados_agente": 1, "propuestas_sin_verificar": 1}
    # Las huellas se miran aparte: son hexadecimales y a veces contienen «e003» por azar.
    assert all(re.fullmatch(r"[0-9a-f]{64}", h) for h in informe["huellas"].values())
    texto = json.dumps({**informe, "huellas": None}, ensure_ascii=False)
    assert MARCA not in texto and "gcd:900" not in texto and "e003" not in texto
    # Un acta alterada después de sellarla invalida el informe.
    salida.write_text(salida.read_text(encoding="utf-8").replace("no_lo_es", "es_la_edicion"), encoding="utf-8")
    with pytest.raises(g.TareaSinSellarError):
        g.informe_tarea(exp, "elegir_edicion", ruta, ruta_revision=salida)


# ── G38: cobertura por fuente de cada estrategia junto al veredicto ────────────────────────────

async def test_informe_muestra_la_cobertura_por_fuente_de_cada_estrategia(g, tmp_path):
    from zascarr.services import boton_variantes as bv

    exp, ruta = _expediente_con_indeterminados(g, tmp_path)
    exp = g.sellar_tarea(exp, "elegir_edicion", ruta)

    def estrategia(edicion, estados_gcd):
        async def decidir(caso, foto):
            consultas = [bv.Consulta("literal", "comic_vine", f"{MARCA} x", "ok", 2),
                         bv.Consulta("literal", "gcd", f"{MARCA} x", estados_gcd, 0)]
            return g.Propuesta(caso=caso, edicion=edicion if caso in ("e000", "e001") else None), consultas
        return decidir

    exp = await g.evaluar_tarea(exp, "elegir_edicion", "boton", estrategia(f"catalogo:{S_B}", "limite_de_cortesia"))
    exp = await g.evaluar_tarea(exp, "elegir_edicion", "agente", estrategia(f"catalogo:{S_B}", "sin_resultados"))
    informe = g.informe_tarea(exp, "elegir_edicion", ruta)
    assert informe["cobertura"]["boton"] == {
        "comic_vine": {"consultada_con_resultados": 6},
        "gcd": {"no_consultada_con_exito": 6}}
    assert informe["cobertura"]["agente"] == {
        "comic_vine": {"consultada_con_resultados": 6},
        "gcd": {"consultada_sin_coincidencia": 6}}
    texto = json.dumps(informe, ensure_ascii=False)
    assert MARCA not in texto and "e000" not in texto
