# ruff: noqa: E501
"""BL-IA02 (G0-b): subórdenes de `g0b.py` y motivo de abstención del botón (§6.2, G18–G26).

Datos sintéticos y fuentes simuladas; G26 usa Postgres real (`TEST_DATABASE_URL`) y se salta sin él.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import os
import sys
from pathlib import Path
from uuid import uuid4

import pytest

from zascarr.services import boton_variantes as bv

RAIZ = Path(__file__).resolve().parents[1]
MARCA = "MARCADOR_G0B_SUB"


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


S_A, S_B, S_C = (str(uuid4()) for _ in range(3))

CATALOGO = [
    {"series_id": S_A, "title": f"{MARCA} Galaxia", "start_year": 1987, "volume": 1, "publisher": "Zinco", "numeros": ["1", "2", "3"],
     "ids_externos": {"gcd": "111"}},
    {"series_id": S_B, "title": f"{MARCA} Galaxia", "start_year": 2011, "volume": 2, "publisher": "ECC", "numeros": ["1", "2", "7"],
     "ids_externos": {"gcd": "222", "comic_vine": "9222"}},
    {"series_id": S_C, "title": f"{MARCA} Otra Cosa", "start_year": 1990, "volume": None, "publisher": None, "numeros": ["1"]},
]


def _cand(sid, score=0.9):
    return {"series_id": sid, "title": f"{MARCA} Galaxia", "start_year": None, "score": score}


def _filas(n_elegir=3, n_encontrar=120, n_numero=95):
    # Prefijos no hexadecimales (x, y, n): se buscan en el informe y no deben coincidir con una huella.
    filas = []
    for i in range(n_elegir):
        filas.append({"id": f"x{i:03d}", "tarea": "elegir_edicion", "ruta": f"/media/{MARCA}/Galaxia (2011)/{MARCA} Galaxia (2011) {i + 1:02d}.cbz",
                      "nombre": f"{MARCA} Galaxia (2011) {i + 1:02d}.cbz",
                      "meta": {"match_status": "unsorted", "notes": ["empate ambiguo: [...]"], "candidates": [_cand(S_A), _cand(S_B)]}})
    for i in range(n_encontrar):
        filas.append({"id": f"y{i:03d}", "tarea": "encontrar_edicion", "ruta": f"/media/{MARCA}/x/{MARCA} Desconocida {i} 01.cbz",
                      "nombre": f"{MARCA} Desconocida {i} 01.cbz",
                      "meta": {"match_status": "unsorted", "notes": ["ningún candidato supera umbral"], "candidates": []}})
    for i in range(n_numero):
        filas.append({"id": f"n{i:03d}", "tarea": "identificar_numero", "ruta": f"/media/{MARCA}/Galaxia/{MARCA} Galaxia (2011) Nº {i}.cbz",
                      "nombre": f"{MARCA} Galaxia (2011) Nº {i}.cbz",
                      "meta": {"match_status": "unsorted", "notes": ["sin título/número tras capas 0-1"], "candidates": []}})
    return filas


FUENTES = ["gcd", "comic_vine"]


# ── G18–G21: subórdenes ─────────────────────────────────────────────────────────────────────────

def test_congelar_escribe_muestras_fotos_y_huellas_desde_la_cola(g):
    exp = g.congelar(_filas(), CATALOGO, semilla=1300, fuentes=FUENTES)
    tareas = exp["tareas"]
    assert [len(tareas[t]["muestra"]) for t in g.TAREAS] == [3, 90, 90]
    assert exp["semilla"] == 1300 and exp["fuentes"] == FUENTES
    foto = tareas["elegir_edicion"]["foto"]["x000"]
    for clave in ("ruta", "nombre", "carpeta", "notes", "candidates", "titulo", "anio", "catalogo"):
        assert clave in foto
    assert "numeros_extraidos" not in foto                              # se calculan al evaluar (§6.2)
    assert {c["edicion"] for c in foto["catalogo"]} >= {f"catalogo:{S_A}", f"catalogo:{S_B}"}
    assert all(len(tareas[t]["huella_foto"]) == 64 for t in g.TAREAS)
    assert tareas["elegir_edicion"]["huella_anotacion"] is None
    assert exp == g.congelar(_filas(), CATALOGO, semilla=1300, fuentes=FUENTES)          # reproducible


def test_exportar_no_sobrescribe_un_csv_existente(g, tmp_path):
    exp = g.congelar(_filas(), CATALOGO, semilla=1300, fuentes=FUENTES)
    ruta = tmp_path / "anotacion_elegir_edicion.csv"
    g.exportar(exp, "elegir_edicion", ruta)
    with ruta.open(encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    assert [r["caso"] for r in filas] == exp["tareas"]["elegir_edicion"]["muestra"]
    for columna in ("edicion", "equivalentes", "numero", "pista_numero", "fuentes_consultadas", "nota"):
        assert columna in filas[0]
    with pytest.raises(FileExistsError):
        g.exportar(exp, "elegir_edicion", ruta)


def _rellenar(ruta, respuestas: dict[str, dict]):
    with ruta.open(encoding="utf-8") as f:
        lector = csv.DictReader(f)
        columnas, filas = lector.fieldnames, list(lector)
    for fila in filas:
        fila.update(respuestas.get(fila["caso"], {}))
    with ruta.open("w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=columnas)
        escritor.writeheader()
        escritor.writerows(filas)


RESPONDIERON = "gcd=respondio;comic_vine=respondio"


def test_sellar_rechaza_filas_invalidas_o_casos_que_no_son_la_muestra(g, tmp_path):
    exp = g.congelar(_filas(), CATALOGO, semilla=1300, fuentes=FUENTES)
    ruta = tmp_path / "a.csv"
    g.exportar(exp, "elegir_edicion", ruta)
    _rellenar(ruta, {"x000": {"edicion": "lo que sea"}})
    with pytest.raises(g.AnotacionInvalidaError) as error:
        g.sellar_tarea(exp, "elegir_edicion", ruta)
    assert "edición no válida" in str(error.value) and MARCA not in str(error.value)
    _rellenar(ruta, {c: {"edicion": f"catalogo:{S_B}", "fuentes_consultadas": RESPONDIERON} for c in ("x000", "x001", "x002")})
    sellado = g.sellar_tarea(exp, "elegir_edicion", ruta)
    assert len(sellado["tareas"]["elegir_edicion"]["huella_anotacion"]) == 64
    # Un caso que no es de la muestra.
    with ruta.open(encoding="utf-8") as f:
        columnas = csv.DictReader(f).fieldnames
    with ruta.open("a", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, fieldnames=columnas).writerow(
            {"caso": "intruso", "edicion": f"catalogo:{S_B}", "fuentes_consultadas": RESPONDIERON})
    with pytest.raises(g.AnotacionInvalidaError):
        g.sellar_tarea(exp, "elegir_edicion", ruta)


async def test_evaluar_no_lee_el_csv_y_se_niega_sin_sello_o_con_foto_alterada(g, tmp_path):
    exp = g.congelar(_filas(), CATALOGO, semilla=1300, fuentes=FUENTES)

    async def decidir(caso, foto):
        return g.Propuesta(caso=caso, edicion=f"catalogo:{S_B}"), []

    with pytest.raises(g.TareaSinSellarError):
        await g.evaluar_tarea(exp, "elegir_edicion", "agente", decidir)
    ruta = tmp_path / "a.csv"
    g.exportar(exp, "elegir_edicion", ruta)
    _rellenar(ruta, {c: {"edicion": f"catalogo:{S_B}", "fuentes_consultadas": RESPONDIERON} for c in ("x000", "x001", "x002")})
    exp = g.sellar_tarea(exp, "elegir_edicion", ruta)
    ruta.unlink()                                                     # evaluar no necesita el CSV: es ciega
    exp = await g.evaluar_tarea(exp, "elegir_edicion", "agente", decidir)
    assert len(exp["tareas"]["elegir_edicion"]["propuestas"]["agente"]) == 3
    alterado = json.loads(json.dumps(exp))
    alterado["tareas"]["elegir_edicion"]["foto"]["x000"]["candidates"] = []
    with pytest.raises(g.FotoAlteradaError):
        await g.evaluar_tarea(alterado, "elegir_edicion", "boton", decidir)


# ── G22: motivo de abstención del botón ─────────────────────────────────────────────────────────

def test_motivo_fichas_de_varias_fuentes(g):
    consulta = bv.Consulta
    dos_fuentes = [consulta("literal", "gcd", "X", "ok", 1, ("gcd:1",)), consulta("literal", "comic_vine", "X", "ok", 1, ("comic_vine:9",))]
    assert bv.motivo_abstencion(dos_fuentes) == "fichas_de_varias_fuentes"
    una_fuente = [consulta("literal", "gcd", "X", "ok", 2, ("gcd:1", "gcd:2")), consulta("literal", "comic_vine", "X", "sin_resultados", 0)]
    assert bv.motivo_abstencion(una_fuente) == "varias_ediciones"
    assert bv.motivo_abstencion([consulta("literal", "gcd", "X", "sin_resultados", 0)]) == "sin_resultados"
    assert bv.motivo_abstencion([consulta("literal", "gcd", "X", "ok", 3)]) == "sin_resultados"     # resultados, ninguno exacto
    assert bv.motivo_abstencion([consulta("literal", "gcd", "X", "fallo_transitorio", 0),
                                 consulta("literal", "comic_vine", "X", "limite_de_cortesia", 0)]) == "fuentes_sin_respuesta"


async def test_boton_en_elegir_edicion_explica_por_que_se_abstiene(g):
    exp = g.congelar(_filas(n_elegir=1, n_encontrar=0, n_numero=0), CATALOGO, semilla=1300, fuentes=FUENTES)
    foto = dict(exp["tareas"]["elegir_edicion"]["foto"]["x000"])

    async def nada(fuente, texto):
        return "sin_resultados", []

    p, _ = await g.decidir_boton("x000", foto, "elegir_edicion", FUENTES, nada)
    assert p.edicion == f"catalogo:{S_B}"                             # el año 2011 del nombre deja una sola
    foto["anio"] = None
    p, _ = await g.decidir_boton("x000", foto, "elegir_edicion", FUENTES, nada)
    assert p.edicion is None and p.motivo == "varias_compatibles"


# ── G23: informe con el recuento nuevo ──────────────────────────────────────────────────────────

def test_informe_cuenta_aparte_las_abstenciones_por_fichas_de_varias_fuentes(g, tmp_path):
    exp = g.congelar(_filas(n_elegir=0, n_encontrar=4, n_numero=0), CATALOGO, semilla=1300, fuentes=FUENTES)
    casos = exp["tareas"]["encontrar_edicion"]["muestra"]
    ruta = tmp_path / "f.csv"
    g.exportar(exp, "encontrar_edicion", ruta)
    _rellenar(ruta, {c: {"edicion": f"gcd:{i}", "fuentes_consultadas": RESPONDIERON} for i, c in enumerate(casos)})
    exp = g.sellar_tarea(exp, "encontrar_edicion", ruta)
    t = exp["tareas"]["encontrar_edicion"]
    t["propuestas"] = {
        "boton": {casos[0]: {"edicion": None, "numero": None, "motivo": "fichas_de_varias_fuentes"},
                  casos[1]: {"edicion": None, "numero": None, "motivo": "fichas_de_varias_fuentes"},
                  casos[2]: {"edicion": None, "numero": None, "motivo": "sin_resultados"},
                  casos[3]: {"edicion": "gcd:3", "numero": None, "motivo": None}},
        "agente": {casos[0]: {"edicion": "gcd:0", "numero": None, "motivo": None},
                   casos[1]: {"edicion": "gcd:99", "numero": None, "motivo": None},
                   casos[2]: {"edicion": None, "numero": None, "motivo": None},
                   casos[3]: {"edicion": "gcd:3", "numero": None, "motivo": None}}}
    t["huella_propuestas"] = {e: g.huella_de(t["propuestas"][e]) for e in ("boton", "agente")}
    salida = g.informe_tarea(exp, "encontrar_edicion", ruta)
    assert salida["abstenciones_boton"] == {"fichas_de_varias_fuentes": 2, "sin_resultados": 1}
    assert salida["fichas_de_varias_fuentes"] == {"abstenciones_boton": 2, "aciertos_agente": 1}


# ── G24: de principio a fin ─────────────────────────────────────────────────────────────────────

async def test_principio_a_fin_congelar_exportar_sellar_evaluar_informe(g, tmp_path):
    exp = g.congelar(_filas(n_elegir=40, n_encontrar=0, n_numero=0), CATALOGO, semilla=1300, fuentes=FUENTES)
    ruta_exp = tmp_path / "expediente.json"
    g.guardar_expediente(exp, ruta_exp)
    exp = g.cargar_expediente(ruta_exp)
    ruta = tmp_path / "anotacion_elegir_edicion.csv"
    g.exportar(exp, "elegir_edicion", ruta)
    casos = exp["tareas"]["elegir_edicion"]["muestra"]
    _rellenar(ruta, {c: {"edicion": f"catalogo:{S_B}", "fuentes_consultadas": RESPONDIERON} for c in casos})
    exp = g.sellar_tarea(exp, "elegir_edicion", ruta)

    async def fuentes_simuladas(fuente, texto):
        return "ok", [(f"{fuente}:{MARCA}", texto, 2011)]

    async def boton(caso, foto):
        return await g.decidir_boton(caso, foto, "elegir_edicion", FUENTES, fuentes_simuladas)

    async def agente_simulado(caso, foto):
        return g.Propuesta(caso=caso, edicion=f"catalogo:{S_B}"), []

    # Sin año en el nombre, el botón no puede elegir: se abstiene; el agente acierta.
    for c in casos:
        exp["tareas"]["elegir_edicion"]["foto"][c]["anio"] = None
    exp["tareas"]["elegir_edicion"]["huella_foto"] = g.huella_de(exp["tareas"]["elegir_edicion"]["foto"])
    exp = await g.evaluar_tarea(exp, "elegir_edicion", "boton", boton)
    exp = await g.evaluar_tarea(exp, "elegir_edicion", "agente", agente_simulado)
    g.guardar_expediente(exp, ruta_exp)

    salida = g.informe_tarea(g.cargar_expediente(ruta_exp), "elegir_edicion", ruta)
    texto = json.dumps(salida, ensure_ascii=False)
    assert MARCA not in texto and "/media" not in texto and ".cbz" not in texto
    assert not any(c in texto for c in casos) and S_B not in texto
    assert salida["n"] == 40 and salida["agente"]["aciertos"] == 40 and salida["boton"]["aciertos"] == 0
    assert salida["veredicto"] == "aprobada"

    # Foto alterada → no se evalúa.
    alterado = g.cargar_expediente(ruta_exp)
    alterado["tareas"]["elegir_edicion"]["foto"][casos[0]]["nombre"] = "otro.cbz"
    with pytest.raises(g.FotoAlteradaError):
        await g.evaluar_tarea(alterado, "elegir_edicion", "boton", boton)
    # Anotación alterada → no hay informe.
    _rellenar(ruta, {casos[0]: {"edicion": f"catalogo:{S_A}"}})
    with pytest.raises(g.TareaSinSellarError):
        g.informe_tarea(g.cargar_expediente(ruta_exp), "elegir_edicion", ruta)
    # Propuestas alteradas → tampoco.
    exp2 = g.cargar_expediente(ruta_exp)
    _rellenar(ruta, {casos[0]: {"edicion": f"catalogo:{S_B}"}})                       # se deshace el cambio
    exp2["tareas"]["elegir_edicion"]["propuestas"]["agente"][casos[0]]["edicion"] = f"catalogo:{S_A}"
    with pytest.raises(g.PropuestasAlteradasError):
        g.informe_tarea(exp2, "elegir_edicion", ruta)


# ── G25: CLI ────────────────────────────────────────────────────────────────────────────────────

def test_cli_agente_sin_tope_de_la_ejecucion_sale_con_64(g, tmp_path, capsys):
    """BL-IA03 §8.1: con el agente, `--tope-eur` es obligatorio (el 69 por IA apagada, en test_g0b_agente)."""
    exp = g.congelar(_filas(n_elegir=1, n_encontrar=0, n_numero=0), CATALOGO, semilla=1300, fuentes=FUENTES)
    ruta_exp = tmp_path / "expediente.json"
    g.guardar_expediente(exp, ruta_exp)
    codigo = g.main(["evaluar", "--expediente", str(ruta_exp), "--tarea", "elegir_edicion", "--estrategia", "agente"])
    salida = capsys.readouterr()
    assert codigo == 64 and "tope" in salida.err.lower()
    assert g.main([]) != 0


# ── G26: leer la cola de la base (Postgres real) ────────────────────────────────────────────────

URL = os.environ.get("TEST_DATABASE_URL")


@pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")
async def test_leer_cola_en_solo_lectura_y_por_tarea(g):
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    from tests._pg import url_asyncpg

    motor = create_async_engine(url_asyncpg(URL))
    sid, fid_a, fid_b = str(uuid4()), str(uuid4()), str(uuid4())
    try:
        async with motor.begin() as c:
            await c.execute(text("INSERT INTO series (id, title, tradition) VALUES (:i, :t, 'american')"), {"i": sid, "t": f"{MARCA} Serie"})
            await c.execute(text("INSERT INTO files (id, file_path, file_name, file_format, metadata) VALUES (:i, :p, :n, 'cbz', CAST(:m AS jsonb))"),
                            {"i": fid_a, "p": f"/media/{MARCA}/a/{MARCA} Serie.cbz", "n": f"{MARCA} Serie.cbz",
                             "m": json.dumps({"match_status": "unsorted", "notes": ["sin título/número tras capas 0-1"], "candidates": []})})
            await c.execute(text("INSERT INTO files (id, file_path, file_name, file_format, metadata) VALUES (:i, :p, :n, 'cbz', CAST(:m AS jsonb))"),
                            {"i": fid_b, "p": f"/media/{MARCA}/b/{MARCA} X 01.cbz", "n": f"{MARCA} X 01.cbz",
                             "m": json.dumps({"match_status": "unsorted", "notes": ["ningún candidato supera umbral"],
                                              "candidates": [{"series_id": sid, "title": "x", "start_year": None, "score": 0.5}]})})
        filas, catalogo, garantias = await g.leer_cola(url_asyncpg(URL))
        por_id = {f["id"]: f for f in filas}
        assert por_id[fid_a]["tarea"] == "identificar_numero"
        assert por_id[fid_b]["tarea"] == "elegir_edicion"
        assert any(c["series_id"] == sid for c in catalogo)
        assert garantias == {"solo_lectura": True, "aislamiento": "repeatable read"}
    finally:
        async with motor.begin() as c:
            await c.execute(text("DELETE FROM files WHERE id = ANY(CAST(:ids AS uuid[]))"), {"ids": [fid_a, fid_b]})
            await c.execute(text("DELETE FROM series WHERE id = :i"), {"i": sid})
        await motor.dispose()


def test_congelar_no_necesita_el_boton_desplegado(g, monkeypatch):
    """En la Pi aún no está desplegado `services/boton_variantes.py`: congelar no debe importarlo."""
    import zascarr.services

    monkeypatch.setitem(sys.modules, "zascarr.services.boton_variantes", None)   # import → ImportError
    monkeypatch.delattr(zascarr.services, "boton_variantes", raising=False)
    with pytest.raises(ImportError):
        from zascarr.services import boton_variantes  # noqa: F401 — comprueba que la ausencia es real
    exp = g.congelar(_filas(n_elegir=2, n_encontrar=0, n_numero=0), CATALOGO, semilla=1300, fuentes=FUENTES)
    assert len(exp["tareas"]["elegir_edicion"]["muestra"]) == 2


# ── G28–G31: «elegir edición» consulta siempre las fuentes (§4.1, ajuste del PO) ────────────────

def _foto_elegir(g, anio=2011, candidatos=(S_A, S_B)):
    filas = _filas(n_elegir=1, n_encontrar=0, n_numero=0)
    filas[0]["meta"]["candidates"] = [_cand(s) for s in candidatos]
    exp = g.congelar(filas, CATALOGO, semilla=1300, fuentes=FUENTES)
    foto = dict(exp["tareas"]["elegir_edicion"]["foto"]["x000"])
    foto["anio"] = anio
    return foto


def _fuentes_que_devuelven(respuestas):
    llamadas = []

    async def buscar_en(fuente, texto):
        llamadas.append(fuente)
        return ("ok", [(f"{fuente}:{i}", texto, a) for i, a in respuestas.get(fuente, [])]) if fuente in respuestas \
            else ("sin_resultados", [])
    return buscar_en, llamadas


async def test_elegir_busca_fuera_si_ningun_candidato_encaja_y_propone_el_alta(g):
    foto = _foto_elegir(g, anio=1999)                                 # ni 1987 ni 2011 encajan
    buscar_en, llamadas = _fuentes_que_devuelven({"gcd": [("777", 1999)]})
    p, consultas = await g.decidir_boton("x000", foto, "elegir_edicion", FUENTES, buscar_en)
    assert llamadas, "con candidatos que no encajan, el botón debe buscar fuera"
    assert p.edicion == "gcd:777" and p.motivo is None                # alta de una serie que no está en ZascArr
    assert consultas


async def test_elegir_con_un_candidato_se_abstiene_si_una_fuente_trae_otra_edicion(g):
    foto = _foto_elegir(g, anio=2011)                                 # solo S_B encaja en local
    buscar_en, llamadas = _fuentes_que_devuelven({"comic_vine": [("5555", 2011)]})  # otra edición, no enlazada
    p, _ = await g.decidir_boton("x000", foto, "elegir_edicion", FUENTES, buscar_en)
    assert llamadas
    assert p.edicion is None and p.motivo == "fichas_de_varias_fuentes"
    # Sin nada fuera, el único candidato local sí se propone.
    buscar_en, _ = _fuentes_que_devuelven({})
    p, _ = await g.decidir_boton("x000", foto, "elegir_edicion", FUENTES, buscar_en)
    assert p.edicion == f"catalogo:{S_B}"


async def test_elegir_traduce_la_ficha_al_catalogo_por_su_identificador(g):
    foto = _foto_elegir(g, anio=2011)
    buscar_en, _ = _fuentes_que_devuelven({"gcd": [("222", 2011)], "comic_vine": [("9222", 2011)]})  # ambas son S_B
    p, _ = await g.decidir_boton("x000", foto, "elegir_edicion", FUENTES, buscar_en)
    assert p.edicion == f"catalogo:{S_B}" and p.motivo is None


def test_congelar_guarda_los_identificadores_externos_del_catalogo(g):
    foto = _foto_elegir(g)
    por_edicion = {c["edicion"]: c for c in foto["catalogo"]}
    assert por_edicion[f"catalogo:{S_B}"]["ids_externos"] == {"comic_vine": "9222", "gcd": "222"}
    assert por_edicion[f"catalogo:{S_A}"]["ids_externos"] == {"gcd": "111"}
