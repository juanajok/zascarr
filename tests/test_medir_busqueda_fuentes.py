# ruff: noqa: E501
"""BL-IA01b: `scripts/medicion/medir_busqueda_fuentes.py`, medición G0-b sin IA.

Contrato: `docs/design/especificacion-BL-IA01b.md`. Ninguna prueba sale a la red: las búsquedas en
fuentes usan un doble de `DiscoveryService.buscar_en`. Q10–Q12 usan Postgres real (`TEST_DATABASE_URL`).
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest

RAIZ = Path(__file__).resolve().parents[1]
MEDICION = RAIZ / "scripts" / "medicion"


def _cargar(nombre: str):
    spec = importlib.util.spec_from_file_location(nombre, MEDICION / f"{nombre}.py")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = modulo
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture(scope="module")
def g():
    _cargar("medir_ambiguedad_cola")
    return _cargar("medir_busqueda_fuentes")


S1, S2 = str(uuid4()), str(uuid4())


def meta(notas, candidatos=None) -> dict:
    datos = {"match_status": "unsorted", "notes": notas}
    if candidatos is not None:
        datos["candidates"] = candidatos
    return datos


# ── Q1–Q3: población, muestra y señal ───────────────────────────────────────────────────────────

def test_poblacion_son_sin_candidatos_y_sin_titulo_de_bl_ia01(g):
    metas = {
        "a": meta(["ningún candidato supera umbral"], []),                                  # sin_candidatos
        "b": meta(["sin título/número tras capas 0-1"]),                                    # sin_titulo
        "c": meta(["ningún candidato supera umbral"], [{"series_id": S1, "title": "X", "start_year": None, "score": .5}]),  # ambiguo
        "d": meta(["volumen distinto: el archivo dice vol. 2 y «X» es vol. 1"]),            # guarda
        "e": meta(["alias local aprendido"]),                                               # no evaluable
    }
    assert g.poblacion(metas, {S1: "american"}) == ["a", "b"]


def test_muestra_es_reproducible_con_la_semilla_y_toma_todo_si_cabe(g):
    ids = [f"id{i:03d}" for i in range(500)]
    una = g.muestra(ids, 100, 1299)
    assert len(una) == 100 and len(set(una)) == 100 and set(una) <= set(ids)
    assert g.muestra(list(reversed(ids)), 100, 1299) == una      # no depende del orden de entrada
    assert g.muestra(ids, 100, 7) != una
    assert sorted(g.muestra(ids[:30], 100, 1299)) == ids[:30]


def test_senal_del_nombre_y_si_no_de_la_carpeta_inmediata_no_contenedor(g):
    s = g.senal("Thorgal 05 (1985).cbz", "Cualquier carpeta")
    assert s is not None and s.origen == "nombre" and s.titulo.lower().startswith("thorgal")
    s = g.senal("0001.cbz", "Mortadelo y Filemón (1958)")
    assert s is not None and s.origen == "carpeta" and "Mortadelo" in s.titulo and s.anio == 1958
    assert g.senal("0001.cbz", None) is None
    assert g.senal("0001.cbz", "Varios") is None          # carpeta contenedor: no es señal
    assert g.senal("0001.cbz", "_Unsorted") is None


# ── Q4–Q6: clase de cada elemento ───────────────────────────────────────────────────────────────

def test_clase_en_catalogo_con_una_sola_coincidencia_y_anio_mas_menos_uno(g):
    s = g.Senal(titulo="Blacksad", anio=2000, origen="nombre")
    assert g.coincide("Blacksad", 2000, "BLACKSAD", 2001) is True
    assert g.coincide("Blacksad", 2000, "Blacksad", 2003) is False
    assert g.coincide("Blacksad", None, "Blacksad", 2003) is True
    assert g.en_catalogo(s, [("Blacksad", 2001), ("Otra", None)]) == 1
    assert g.en_catalogo(s, [("Blacksad", 2001), ("Blacksad", 1999)]) == 2
    assert g.clasificar_elemento(s, 1, {}) == "en_catalogo"


def test_clases_varios_claro_parecidos_y_nada_segun_las_fuentes(g):
    res = g.ResultadoFuente
    s = g.Senal(titulo="Thorgal", anio=None, origen="nombre")
    assert g.clasificar_elemento(s, 0, {"tebeosfera": res("ok", [("Thorgal", 1980), ("Thorgal", 1993)])}) == "varios_plausibles"
    assert g.clasificar_elemento(s, 0, {"comicvine": res("ok", [("Thorgal", 1980), ("Thorgal: Saga", 1990)]),
                                        "gcd": res("ok", [("Thorgal", 1977)])}) == "claro"
    assert g.clasificar_elemento(s, 0, {"comicvine": res("ok", [("Thorgal Saga", 1990)])}) == "solo_parecidos"
    assert g.clasificar_elemento(s, 0, {"comicvine": res("sin_resultados", []), "gcd": res("sin_resultados", [])}) == "nada"
    # Varias en el catálogo no cambian la clase: se anotan aparte.
    assert g.clasificar_elemento(s, 2, {"gcd": res("ok", [("Thorgal", 1977)])}) == "claro"
    assert g.clasificar_elemento(None, 0, {}) == "sin_senal"


def test_fuentes_apagadas_o_con_error_dan_no_evaluable(g):
    res = g.ResultadoFuente
    s = g.Senal(titulo="X", anio=None, origen="nombre")
    assert g.clasificar_elemento(s, 0, {}) == "no_evaluable"
    assert g.clasificar_elemento(s, 0, {"comicvine": res("fallo_transitorio", []),
                                        "tebeosfera": res("limite_de_cortesia", [])}) == "no_evaluable"
    assert g.clasificar_elemento(s, 0, {"comicvine": res("configuracion_incompleta", []),
                                        "gcd": res("sin_resultados", [])}) == "nada"
    assert g.clasificar_elemento(s, 0, {"gcd": res("tope_de_tiempo", [])}) == "no_evaluable"


# ── Q7–Q8: estadística y veredicto ──────────────────────────────────────────────────────────────

def test_wilson_al_95_y_casos_limite_0_y_n(g):
    inf, sup = g.wilson(20, 100)
    assert inf == pytest.approx(0.1333, abs=1e-3) and sup == pytest.approx(0.2888, abs=1e-3)
    inf, sup = g.wilson(0, 100)
    assert inf == 0.0 and sup == pytest.approx(0.0370, abs=1e-3)
    inf, sup = g.wilson(100, 100)
    assert inf == pytest.approx(0.9630, abs=1e-3) and sup == pytest.approx(1.0)
    assert g.wilson(0, 0) == (0.0, 1.0)


def test_veredicto_g0b_con_intervalos_y_umbral_d6(g):
    v = g.veredicto_g0b
    # 527 × 0,20 = 105,4 → ⌊⌋ 105 ≥ 100 → alcanzado
    assert v(tamano_q=527, total_cola=614, inf_min=0.20, sup_max=0.5, umbral_numero=100, umbral_porcentaje=15) == "alcanzado"
    # 527 × 0,10 = 52,7 y 527 × 0,15 = 79,05 → ⌈⌉ 80 < 100 y 80 < 15 % de 614 (92,1) → no alcanzado
    assert v(tamano_q=527, total_cola=614, inf_min=0.05, sup_max=0.15, umbral_numero=100, umbral_porcentaje=15) == "no_alcanzado"
    assert v(tamano_q=527, total_cola=614, inf_min=0.05, sup_max=0.30, umbral_numero=100, umbral_porcentaje=15) == "no_evaluable"
    # Por porcentaje: 0,18 × 527 = 94,86 → 94; 100·94 = 9400 ≥ 15·614 = 9210 → alcanzado
    assert v(tamano_q=527, total_cola=614, inf_min=0.18, sup_max=0.5, umbral_numero=100, umbral_porcentaje=15) == "alcanzado"
    assert v(tamano_q=0, total_cola=0, inf_min=0.0, sup_max=1.0, umbral_numero=100, umbral_porcentaje=15) == "no_alcanzado"


# ── Q9: búsquedas, una por fuente y elemento, con tope de tiempo ───────────────────────────────

async def test_una_sola_consulta_por_fuente_y_elemento_y_respeta_el_tope_de_tiempo(g):
    llamadas: list[tuple[str, str]] = []
    reloj = {"t": 0.0}

    async def buscar_en(fuente: str, titulo: str):
        llamadas.append((fuente, titulo))
        reloj["t"] += 10.0
        return g.ResultadoFuente("ok", [(titulo, None)])

    elementos = [g.Senal(titulo=f"T{i}", anio=None, origen="nombre") for i in range(5)] + [None]
    res = await g.buscar(elementos, ["comicvine", "gcd"], buscar_en, tope_s=1000, reloj=lambda: reloj["t"])
    assert len(llamadas) == 10 and len(set(llamadas)) == 10                 # sin señal: ninguna llamada
    assert all(len(por_fuente) == 2 for por_fuente in res[:5]) and res[5] == {}

    llamadas.clear()
    reloj["t"] = 0.0
    res = await g.buscar(elementos, ["comicvine", "gcd"], buscar_en, tope_s=25, reloj=lambda: reloj["t"])
    assert len(llamadas) == 3                                              # se para al pasar el tope
    sin_consultar = [r for r in res[:5] if all(x.estado == "tope_de_tiempo" for x in r.values())]
    assert len(sin_consultar) >= 3


# ── Q13–Q14: empaquetado y parámetros ───────────────────────────────────────────────────────────

def _correr(args, entrada=None, env_extra=None):
    env = {**os.environ, "DATABASE_URL": "postgresql+asyncpg://u_marcador:c_marcador@127.0.0.1:1/x_test",
           **(env_extra or {})}
    env.pop("ZASCARR_DB_PASSWORD", None)
    return subprocess.run([sys.executable, *args], input=entrada, capture_output=True, text=True, timeout=120,
                          cwd=RAIZ, env=env)


def test_ejecucion_empaquetada_por_stdin_igual_que_desde_el_repo(g):
    programa = _correr([str(MEDICION / "empaquetar.py"), "medir_ambiguedad_cola", "medir_busqueda_fuentes"])
    assert programa.returncode == 0, programa.stderr
    por_stdin = _correr(["-", "--muestra", "0"], entrada=programa.stdout)
    desde_repo = _correr([str(MEDICION / "medir_busqueda_fuentes.py"), "--muestra", "0"])
    assert por_stdin.returncode == desde_repo.returncode == 64, (por_stdin.stderr, desde_repo.stderr)
    assert por_stdin.stderr == desde_repo.stderr
    # Sin conexión: el mismo código 2 y sin credenciales, por los dos caminos.
    por_stdin = _correr(["-"], entrada=programa.stdout)
    desde_repo = _correr([str(MEDICION / "medir_busqueda_fuentes.py")])
    assert por_stdin.returncode == desde_repo.returncode == 2
    for salida in (por_stdin, desde_repo):
        assert "u_marcador" not in salida.stdout + salida.stderr and "c_marcador" not in salida.stdout + salida.stderr
    # El empaquetador solo acepta nombres de módulo de scripts/medicion.
    for malo in ("../src/zascarr/config", "medir-ambiguedad", "no_existe_xyz", "0abc"):
        assert _correr([str(MEDICION / "empaquetar.py"), malo]).returncode != 0


def test_empaquetar_acepta_nombres_con_digitos(tmp_path):
    """Un módulo como `g0b` (BL-IA02) es un nombre válido aunque lleve un dígito."""
    import shutil

    copia = tmp_path / "medicion"
    copia.mkdir()
    shutil.copy(MEDICION / "empaquetar.py", copia / "empaquetar.py")
    (copia / "mod2b.py").write_text("def main(argv):\n    return 0\n", encoding="utf-8")
    resultado = _correr([str(copia / "empaquetar.py"), "mod2b"])
    assert resultado.returncode == 0, resultado.stderr
    assert "mod2b" in resultado.stdout


def test_parametros_invalidos_salen_con_codigo_64(g, capsys):
    assert g.main(["--muestra", "0"]) == 64
    assert g.main(["--tope-minutos", "0"]) == 64
    assert g.main(["--umbral-porcentaje", "101"]) == 64
    assert g.main(["--muestra", "x"]) == 64


# ── Q10–Q12: Postgres real ──────────────────────────────────────────────────────────────────────

URL = os.environ.get("TEST_DATABASE_URL")
pg = pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")
MARCA = "MARCADOR_G0B"


def _url_asyncpg() -> str:
    from tests._pg import url_asyncpg
    return url_asyncpg(URL)


@pytest.fixture
async def cola_sintetica():
    """Pendientes sin candidatos y sin título, con marcadores en rutas, carpetas y títulos. Se borran al terminar."""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    motor = create_async_engine(_url_asyncpg())
    archivos: list[str] = []
    serie = str(uuid4())
    async with motor.begin() as c:
        await c.execute(text("INSERT INTO series (id, title, tradition) VALUES (:i, :t, 'american')"),
                        {"i": serie, "t": f"{MARCA} Serie Local"})
        for n in range(6):
            fid = str(uuid4())
            archivos.append(fid)
            notas = ["ningún candidato supera umbral"] if n % 2 else ["sin título/número tras capas 0-1"]
            nombre = f"{MARCA} Titulo {n} 01.cbz" if n % 2 else "0001.cbz"
            await c.execute(text(
                "INSERT INTO files (id, file_path, file_name, file_format, metadata) "
                "VALUES (:i, :p, :n, 'cbz', CAST(:m AS jsonb))"),
                {"i": fid, "p": f"/media/library/Comics/{MARCA} Carpeta {n}/{fid}.cbz", "n": nombre,
                 "m": json.dumps(meta(notas, [] if n % 2 else None))})
    yield motor
    async with motor.begin() as c:
        await c.execute(text("DELETE FROM files WHERE id = ANY(CAST(:ids AS uuid[]))"), {"ids": archivos})
        await c.execute(text("DELETE FROM series WHERE id = :i"), {"i": serie})
    await motor.dispose()


def _doble(g, resultados=None, comprobar=None):
    async def buscar_en(fuente: str, titulo: str):
        if comprobar is not None:
            await comprobar()
        return g.ResultadoFuente("ok", resultados if resultados is not None else [(f"{MARCA} {titulo}", 1990)])
    return buscar_en


@pg
async def test_ninguna_sesion_de_base_abierta_durante_la_red(g, cola_sintetica, monkeypatch):
    from sqlalchemy import text

    abiertas: list[int] = []

    async def comprobar():
        async with cola_sintetica.connect() as c:
            abiertas.append((await c.execute(text(
                "SELECT count(*) FROM pg_stat_activity WHERE application_name = 'zascarr-medicion-g0b'"))).scalar_one())

    monkeypatch.setattr(g, "_fuentes_encendidas", lambda: ["gcd"])
    await g.medir(_url_asyncpg(), muestra=100, semilla=1299, tope_minutos=5, _buscar_en=_doble(g, comprobar=comprobar))
    assert abiertas and set(abiertas) == {0}


@pg
async def test_fase_1_en_transaccion_read_only_repeatable_read(g, cola_sintetica, monkeypatch):
    monkeypatch.setattr(g, "_fuentes_encendidas", lambda: ["gcd"])
    datos = await g.medir(_url_asyncpg(), muestra=100, semilla=1299, tope_minutos=5, _buscar_en=_doble(g))
    assert datos["garantias"] == {"solo_lectura": True, "aislamiento": "repeatable read"}
    assert datos["tamano_q"] >= 6 and datos["n_muestra"] == min(100, datos["tamano_q"])


@pg
async def test_salida_sin_nombres_carpetas_titulos_ni_ids(g, cola_sintetica, monkeypatch, capsys):
    monkeypatch.setattr(g, "_url_de_la_base", _url_asyncpg)
    monkeypatch.setattr(g, "_fuentes_encendidas", lambda: ["gcd", "tebeosfera"])
    monkeypatch.setattr(g, "_buscar_en_por_defecto", lambda: _doble(g))
    codigo = await g.main_async(["--muestra", "100", "--tope-minutos", "5"])
    salida = capsys.readouterr()
    assert codigo == 0, salida.err
    texto = salida.out + salida.err
    assert MARCA not in texto and "Carpeta" not in texto and "/media" not in texto
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", texto, re.I)
    datos = json.loads(salida.out)
    assert datos["version_esquema"] == 1 and datos["veredicto_g0b"] in ("alcanzado", "no_alcanzado", "no_evaluable")
    assert sum(datos["por_clase"].values()) == datos["n_muestra"]


def test_avisos_del_registro_van_a_stderr_y_stdout_es_solo_json(g, monkeypatch, capsys):
    import structlog

    configuracion = structlog.get_config()

    async def medir_que_avisa(url, **_):
        structlog.get_logger().warning("tebeosfera.request_failed", tabla="T3_series")
        return {"version_esquema": 1, "veredicto_g0b": "no_evaluable"}

    monkeypatch.setattr(g, "_url_de_la_base", lambda: "postgresql+asyncpg://sin-uso")
    monkeypatch.setattr(g, "medir", medir_que_avisa)
    try:
        codigo = g.main([])
        assert structlog.get_config() == configuracion
    finally:
        structlog.configure(**configuracion)
    salida = capsys.readouterr()
    assert codigo == 0
    assert json.loads(salida.out)["version_esquema"] == 1
    assert "tebeosfera.request_failed" in salida.err
