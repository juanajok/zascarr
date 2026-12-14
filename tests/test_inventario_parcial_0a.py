# ruff: noqa: E501
"""BL-PARC0A: inventario 0A del «contenido parcial». Una prueba por criterio (C1–C47).

Contrato: `docs/design/especificacion-BL-PARC0A.md` §4. Todo es sintético y puro (sin BD, sin
disco de biblioteca, sin red); C34 (Postgres real) vive en `test_inventario_parcial_0a_pg.py`.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import itertools
import json
import re
import stat
import sys
import types
from datetime import UTC, datetime
from pathlib import Path

import pytest

from zascarr.core import inventario_parcial as ip
from zascarr.core import matcher
from zascarr.core.inventario_parcial import Parametros, Registro, inventariar
from zascarr.utils.naming import ParsedComicName

RAIZ = Path(__file__).resolve().parents[1]
RUTA_SCRIPT = RAIZ / "scripts" / "medicion" / "contenido_parcial_0a.py"
RUTA_NUCLEO = RAIZ / "src" / "zascarr" / "core" / "inventario_parcial.py"


def _script():
    spec = importlib.util.spec_from_file_location("contenido_parcial_0a", RUTA_SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["contenido_parcial_0a"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


# ── Ayudas sintéticas ───────────────────────────────────────────────────────────────────────────

class Fabrica:
    """Registros sintéticos con ids correlativos."""

    def __init__(self) -> None:
        self.n = 0

    def __call__(self, nombre: str, carpeta: str = "/sintetica/uno", **k) -> Registro:
        self.n += 1
        k.setdefault("id", f"id{self.n:05d}")
        return Registro(file_path=f"{carpeta}/{nombre}", file_name=nombre, **k)


def serie(f: Fabrica, titulo: str, numeros, carpeta: str = "/sintetica/uno", ext: str = "cbz", **k):
    return [f(f"{titulo} {n}.{ext}", carpeta, **k) for n in numeros]


def parser_falso(mapa: dict[str, tuple]):
    """nombre → (serie, número[, volumen[, es_pack]])."""
    def _p(nombre: str) -> ParsedComicName:
        v = mapa[nombre]
        return ParsedComicName(original_filename=nombre, series=v[0], issue_number=v[1],
                               volume=v[2] if len(v) > 2 else None, is_pack=v[3] if len(v) > 3 else False)
    return _p


def res(registros, **k):
    param = k.pop("param", None) or Parametros()
    return inventariar(registros, param, **k)


def r_(resultado):
    return resultado.informe["resultados"]


# ── C1–C3 grupos ────────────────────────────────────────────────────────────────────────────────

def test_sufijo_con_hermano_es_bandera_de_patron_no_significado():
    f = Fabrica()
    r = res([f("Alfa 38.cbz"), f("Alfa 38b.cbz")])
    assert r_(r)["grupos"]["g_plano_y_sufijo"] == 1
    texto = json.dumps(r.informe).lower()
    assert "complementaria" not in texto


def test_sufijo_sin_plano():
    f = Fabrica()
    r = res([f("Alfa 7b.cbz")])
    assert r_(r)["grupos"]["g_sufijo_sin_plano"] == 1
    assert r_(r)["grupos"]["g_plano_y_sufijo"] == 0


def test_letras_consecutivas_solo_si_son_consecutivas():
    f = Fabrica()
    assert r_(res([f("Alfa 38a.cbz"), f("Alfa 38b.cbz")]))["grupos"]["g_letras_consecutivas"] == 1
    assert r_(res([f("Alfa 38a.cbz"), f("Alfa 38c.cbz")]))["grupos"]["g_letras_consecutivas"] == 0


# ── C4–C6 secuencias ────────────────────────────────────────────────────────────────────────────

def test_tramo_continuo_no_se_etiqueta_episodios():
    f = Fabrica()
    r = res(serie(f, "Alfa", range(1, 13)))
    assert r_(r)["secuencias"]["tramos_candidatos"] == 1
    assert "episod" not in json.dumps(r.informe).lower()


def test_umbral_tramo_6_y_parametro():
    f = Fabrica()
    assert r_(res(serie(f, "Alfa", range(1, 6))))["secuencias"]["tramos_candidatos"] == 0
    assert r_(res(serie(f, "Alfa", range(1, 7))))["secuencias"]["tramos_candidatos"] == 1
    r = res(serie(f, "Alfa", range(1, 6)), param=Parametros(min_tramo=5))
    assert r_(r)["secuencias"]["tramos_candidatos"] == 1


def test_hueco_parte_el_tramo():
    f = Fabrica()
    entero = r_(res(serie(f, "Alfa", range(1, 13))))["secuencias"]
    con_hueco = r_(res(serie(f, "Alfa", [n for n in range(1, 13) if n != 7])))["secuencias"]
    assert (entero["tramos_candidatos"], entero["archivos_en_tramo_candidato"]) == (1, 12)
    assert (con_hueco["tramos_candidatos"], con_hueco["archivos_en_tramo_candidato"]) == (1, 6)
    partido = r_(res(serie(f, "Alfa", [n for n in range(1, 12) if n != 6])))["secuencias"]
    assert partido["tramos_candidatos"] == 0


# ── C7–C8 carpetas ──────────────────────────────────────────────────────────────────────────────

def _carpeta_mixta(n_n: int, n_otros: int):
    f = Fabrica()
    return serie(f, "Alfa", range(1, n_n + 1)) + [f(f"Alfa extra {chr(97 + i)}.cbz") for i in range(n_otros)]


def test_umbral_homogeneidad_80():
    homo = r_(res(_carpeta_mixta(16, 4), param=Parametros(min_tramo=99)))["carpetas"]["homogeneas_por_patron"]
    assert homo.get("N") == 1                      # 16/20 = 80 %: sí
    homo = r_(res(_carpeta_mixta(15, 4), param=Parametros(min_tramo=99)))["carpetas"]["homogeneas_por_patron"]
    assert "N" not in homo                         # 15/19 = 78,9 %: no


def test_umbral_decision_colectiva_3():
    f = Fabrica()
    assert r_(res([f("Alfa 1a.cbz"), f("Alfa 2b.cbz"), f("Alfa 3c.cbz")]))["carpetas"]["candidatas_decision_colectiva"] == 1
    assert r_(res([f("Alfa 1a.cbz"), f("Alfa 2b.cbz")]))["carpetas"]["candidatas_decision_colectiva"] == 0


# ── C9–C11 hashes ───────────────────────────────────────────────────────────────────────────────

def test_hash_distinto_misma_base_activa_bandera():
    f = Fabrica()
    r = res([f("Alfa 5.cbz", sha256="a" * 64), f("Alfa 5.cbr", sha256="b" * 64)])
    assert r_(r)["grupos"]["g_hash_distinto"] == 1


def test_mismo_hash_no_es_version():
    f = Fabrica()
    r = res([f("Alfa 5.cbz", sha256="a" * 64), f("Alfa 5.cbr", sha256="a" * 64)])
    assert r_(r)["grupos"]["g_hash_distinto"] == 0


def test_hash_nulo_excluido_de_versiones():
    f = Fabrica()
    r = res([f("Alfa 5.cbz", sha256="a" * 64), f("Alfa 5.cbr", sha256=None)])
    assert r_(r)["grupos"]["g_hash_distinto"] == 0
    assert r_(r)["hash_desconocido_excluido"] == 1


# ── C12–C17 población, contextos, denominadores, solapamientos ─────────────────────────────────

def test_patrones_son_exhaustivos_y_excluyentes():
    f = Fabrica()
    mapa = {"a.cbz": ("Alfa", "3"), "b.cbz": ("Alfa", "3b"), "c.cbz": ("Alfa", ""), "d.cbz": ("Alfa", "2.5"),
            "e.cbz": ("Alfa", "1-5"), "f.cbz": ("Alfa", "", None, True), "g.cbz": ("Alfa", "03"), "h.cbz": ("Alfa", "3bis")}
    regs = [f(n) for n in mapa]
    r = res(regs, parser=parser_falso(mapa))
    p = r_(r)["patrones_de_archivo"]
    assert sum(p.values()) == r.informe["encabezado"]["poblacion"]["archivos_analizados"] == len(regs)
    assert p == {"N": 2, "N_sufijo": 1, "rango": 2, "numero_otro": 2, "sin_numero": 1, "error_de_lectura": 0}


def test_ausentes_excluidos_ignorados_incluidos():
    f = Fabrica()
    regs = [f("Alfa 1.cbz", ausente=True), f("Alfa 2.cbz", ignorado=True), f("Alfa 3.cbz")]
    pob = res(regs).informe["encabezado"]["poblacion"]
    assert (pob["archivos_totales"], pob["ausentes"], pob["archivos_analizados"], pob["ignorados"]) == (3, 1, 2, 1)


def test_contextos_independientes_en_misma_carpeta():
    f = Fabrica()
    r = res([f("Alfa 5.cbz"), f("Beta 5b.cbz")])
    assert r.informe["encabezado"]["poblacion"]["contextos"] == 2
    assert r_(r)["grupos"]["g_plano_y_sufijo"] == 0
    assert r_(r)["grupos"]["g_sufijo_sin_plano"] == 1


def test_el_informe_incluye_denominadores():
    f = Fabrica()
    r = res(serie(f, "Alfa", range(1, 4)))
    den = r_(r)["denominadores"]
    pob = r.informe["encabezado"]["poblacion"]
    for seccion in ("patrones_de_archivo", "grupos", "contexto", "secuencias", "carpetas", "sufijo_vinculado", "solapamientos"):
        assert den[seccion]["unidad"] in pob and den[seccion]["n"] == pob[den[seccion]["unidad"]]


def test_sufijo_vinculado_es_senal_no_cambia_patron():
    f = Fabrica()
    vinc = res([f("Alfa 38b.cbz", vinculado=True)])
    libre = res([f("Alfa 38b.cbz", vinculado=False)])
    assert r_(vinc)["sufijo_vinculado"] == 1 and r_(libre)["sufijo_vinculado"] == 0
    assert r_(vinc)["patrones_de_archivo"] == r_(libre)["patrones_de_archivo"]


def test_solapamientos_pares_y_sin_bandera():
    f = Fabrica()
    regs = serie(f, "Alfa", range(1, 7)) + [f("Alfa 3b.cbz", vinculado=True), f("Gamma 9.cbz", "/sintetica/dos")]
    s = r_(res(regs))["solapamientos"]
    assert s["pares"]["N_sufijo&en_tramo_candidato"] == 1
    assert s["pares"]["N_sufijo&en_grupo_plano_y_sufijo"] == 1
    assert s["pares"]["en_tramo_candidato&en_grupo_plano_y_sufijo"] == 2
    assert s["pares"]["N_sufijo&vinculado"] == 1
    assert set(s["pares"]) == {f"{a}&{b}" for a, b in itertools.combinations(ip.BANDERAS, 2)}
    assert s["sin_ninguna_bandera"] == 1                 # solo Gamma 9: todo lo demás lleva alguna bandera
    # los archivos del tramo llevan banderas aunque no sean sufijo: nadie se asigna a una sola categoría
    assert s["individuales"]["en_tramo_candidato"] == 7


# ── C18–C22 reproducibilidad, huellas, anonimato ────────────────────────────────────────────────

def test_reproducible_misma_huella():
    f = Fabrica()
    regs = serie(f, "Alfa", range(1, 9)) + [f("Alfa 3b.cbz")]
    a, b = res(regs), res(regs)
    assert a.informe["huella_resultados"] == b.informe["huella_resultados"]
    c = res(regs, param=Parametros(min_tramo=7))
    assert c.informe["huella_resultados"] != a.informe["huella_resultados"]


def test_hora_fuera_de_la_huella():
    f = Fabrica()
    regs = serie(f, "Alfa", range(1, 4))
    a = res(regs, ahora=datetime(2026, 1, 1, tzinfo=UTC))
    b = res(regs, ahora=datetime(2030, 6, 6, tzinfo=UTC))
    assert a.informe["huella_resultados"] == b.informe["huella_resultados"]
    assert a.informe["meta"]["ejecutado_en"] != b.informe["meta"]["ejecutado_en"]


def test_encabezado_comparable():
    f = Fabrica()
    e = res(serie(f, "Alfa", range(1, 4)), build_sha="a" * 40).informe["encabezado"]
    for clave in ("version_algoritmo", "huella_parser", "huella_normalizador", "huella_poblacion", "sha_version", "poblacion", "parametros"):
        assert clave in e
    assert re.fullmatch(r"[0-9a-f]{64}", e["huella_parser"]) and re.fullmatch(r"[0-9a-f]{64}", e["huella_normalizador"])
    assert e["poblacion"]["archivos_analizados"] == 3 and e["sha_version"] == "a" * 40


def _modulo(tmp_path: Path, nombre: str, codigo: str):
    ruta = tmp_path / f"{nombre}.py"
    ruta.write_text(codigo, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_huella_parser_cambia_con_el_codigo(tmp_path):
    uno = _modulo(tmp_path, "parser_a", "X = 1\n")
    dos = _modulo(tmp_path, "parser_b", "X = 2\n")
    assert ip.huella_parser(uno) != ip.huella_parser(dos)
    assert ip.huella_parser(uno) == ip.huella_parser(uno)
    import inspect

    from zascarr.utils import naming
    assert ip.huella_parser() == hashlib.sha256(inspect.getsource(naming).encode()).hexdigest()


def test_informe_anonimizado_sin_centinelas():
    f = Fabrica()
    regs = [f("SENTINELA_TITULO 3.cbz", "/SENTINELA_RUTA/sub"), f("SENTINELA_TITULO 3b.cbz", "/SENTINELA_RUTA/sub")]
    texto = json.dumps(res(regs).informe)
    for centinela in ("SENTINELA", "sentinela", "id0000"):
        assert centinela not in texto


# ── C23–C27 errores y solo lectura ──────────────────────────────────────────────────────────────

URL_FALSA = "postgresql+asyncpg://prueba:prueba@bd.invalida/prueba"


def _argv_sin_url(tmp_path, *extra):
    return ["--salida", str(tmp_path / "informe.json"), *extra]


def _argv(tmp_path, *extra):
    return _argv_sin_url(tmp_path, "--url", URL_FALSA, *extra)


def _leer_de(registros):
    async def _leer(_url):
        return registros
    return _leer


def test_error_del_parser_marca_incompleto_y_sale_2(tmp_path, monkeypatch):
    def parser(nombre):
        if "Rota" in nombre:
            raise RuntimeError("parser roto")
        return ParsedComicName(original_filename=nombre, series="Alfa", issue_number="1")
    monkeypatch.setattr(ip, "parse_comic_filename", parser)
    f = Fabrica()
    codigo = _script().main(_argv(tmp_path), leer=_leer_de([f("Alfa 1.cbz"), f("Rota 2.cbz")]))
    assert codigo == 2
    informe = json.loads((tmp_path / "informe.json").read_text())
    assert informe["meta"]["completo"] is False
    assert informe["resultados"]["patrones_de_archivo"]["error_de_lectura"] == 1


def test_error_de_bd_sale_1_sin_secretos(tmp_path, capsys):
    async def falla(_url):
        raise RuntimeError("postgresql://usuario:SECRETO@host/bd falló leyendo /media/biblioteca/x.cbz")
    codigo = _script().main(_argv(tmp_path), leer=falla)
    salida = capsys.readouterr()
    assert codigo == 1 and not (tmp_path / "informe.json").exists()
    assert "SECRETO" not in salida.err + salida.out and "/media" not in salida.err + salida.out


class _Resultado:
    def all(self):
        return []


class _Conexion:
    def __init__(self):
        self.eventos: list[str] = []

    async def execute(self, sentencia, *a, **k):
        self.eventos.append(str(sentencia))
        return _Resultado()

    async def rollback(self):
        self.eventos.append("ROLLBACK")

    async def commit(self):
        self.eventos.append("COMMIT")


@pytest.mark.asyncio
async def test_transaccion_repeatable_read_solo_lectura():
    c = _Conexion()
    await _script().leer_con(c)
    assert c.eventos[0] == "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
    assert c.eventos[-1] == "ROLLBACK" and "COMMIT" not in c.eventos
    assert all(e.startswith(("SELECT", "SET TRANSACTION", "ROLLBACK")) for e in c.eventos)


def test_0a_no_escribe_nada_estatico():
    for ruta in (RUTA_NUCLEO, RUTA_SCRIPT):
        fuente = ruta.read_text(encoding="utf-8")
        assert not re.search(r"\b(INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM)\b", fuente, re.IGNORECASE)
        assert "ImportRun" not in fuente
        assert not ({"commit", "flush", "merge", "delete", "bulk_save_objects", "executemany"} & _llamadas(ast.parse(fuente)))


PROHIBIDOS_IMPORT = {"zipfile", "rarfile", "PIL", "tarfile", "py7zr", "shutil", "subprocess"}
PROHIBIDAS_LLAMADAS = {"open", "stat", "exists", "is_file", "is_dir", "iterdir", "glob", "rglob", "listdir",
                       "scandir", "walk", "read_bytes", "read_text", "lstat"}


def _importados(arbol) -> set[str]:
    nombres: set[str] = set()
    for n in ast.walk(arbol):
        if isinstance(n, ast.Import):
            nombres |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            nombres.add(n.module.split(".")[0])
    return nombres


def _llamadas(arbol) -> set[str]:
    return {(n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", ""))
            for n in ast.walk(arbol) if isinstance(n, ast.Call)}


def test_0a_no_abre_archivos():
    nucleo = ast.parse(RUTA_NUCLEO.read_text(encoding="utf-8"))
    assert not (_importados(nucleo) & PROHIBIDOS_IMPORT)
    assert not (_llamadas(nucleo) & PROHIBIDAS_LLAMADAS)
    script = ast.parse(RUTA_SCRIPT.read_text(encoding="utf-8"))
    assert not (_importados(script) & PROHIBIDOS_IMPORT)
    # El script solo toca rutas de SALIDA y el fichero de conocidos (no de la biblioteca): `os.open`
    # para crear y `read_text` del fichero de ids; nunca `open`/`stat`/listados.
    assert not (_llamadas(script) & (PROHIBIDAS_LLAMADAS - {"exists", "is_dir", "read_text", "open"}))
    assert "open" not in {n.func.id for n in ast.walk(script) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}


# ── C28 / C33 / C46 / C47: ficheros de salida y parámetros ──────────────────────────────────────

def test_salida_dentro_del_repo_se_rechaza(tmp_path):
    s = _script()
    dentro = RAIZ / "informe-0a-prueba.json"
    assert s.main(["--salida", str(dentro)], leer=_leer_de([])) == 64 and not dentro.exists()
    marco = RAIZ / "marco-0a-prueba.json"
    assert s.main(_argv(tmp_path, "--marco", str(marco)), leer=_leer_de([])) == 64 and not marco.exists()
    assert not (tmp_path / "informe.json").exists()


def test_parametros_invalidos_sale_64(tmp_path):
    s = _script()
    for extra in (["--min-tramo", "-1"], ["--homogeneidad", "1.5"], ["--muestra", "0"], ["--min-colectiva", "0"]):
        assert s.main(_argv(tmp_path, *extra), leer=_leer_de([])) == 64
    assert not (tmp_path / "informe.json").exists()


def test_marco_con_permisos_0600_y_sin_sobrescribir(tmp_path):
    s = _script()
    f = Fabrica()
    marco = tmp_path / "marco.json"
    assert s.main(_argv(tmp_path, "--marco", str(marco)), leer=_leer_de([f("Alfa 1b.cbz")])) == 0
    assert stat.S_IMODE(marco.stat().st_mode) == 0o600
    previo = marco.read_bytes()
    assert s.main(["--salida", str(tmp_path / "otro.json"), "--marco", str(marco)], leer=_leer_de([f("Alfa 1b.cbz")])) == 64
    assert marco.read_bytes() == previo and not (tmp_path / "otro.json").exists()
    assert s.main(_argv(tmp_path), leer=_leer_de([])) == 64          # el informe tampoco se sobrescribe


def test_solo_se_escriben_los_ficheros_de_salida_pedidos(tmp_path):
    biblioteca = tmp_path / "biblioteca"
    biblioteca.mkdir()
    (biblioteca / "Alfa 1.cbz").write_bytes(b"contenido")
    antes = {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in biblioteca.iterdir()}
    salidas = tmp_path / "salidas"
    salidas.mkdir()
    f = Fabrica()
    regs = [f("Alfa 1.cbz", str(biblioteca)), f("Alfa 2b.cbz", str(biblioteca))]
    assert _script().main(["--url", URL_FALSA, "--salida", str(salidas / "i.json"), "--marco", str(salidas / "m.json")], leer=_leer_de(regs)) == 0
    assert sorted(p.name for p in salidas.iterdir()) == ["i.json", "m.json"]
    assert {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in biblioteca.iterdir()} == antes
    assert sorted(p.name for p in tmp_path.iterdir()) == ["biblioteca", "salidas"]


# ── C29–C32, C35–C38 marco de muestreo ──────────────────────────────────────────────────────────

def _carpetas_n_sufijo(f: Fabrica, n_carpetas: int, por_carpeta: int = 3):
    regs = []
    for c in range(n_carpetas):
        for i in range(por_carpeta):
            regs.append(f(f"Obra{c:02d} {i + 1}b.cbz", f"/sintetica/c{c:02d}"))
    return regs


def _ids(marco, cat="N_sufijo"):
    return [c["id"] for c in marco["casos"][cat]]


def test_marco_hasta_10_de_carpetas_distintas():
    f = Fabrica()
    r = res(_carpetas_n_sufijo(f, 12), con_marco=True)
    casos = r.marco["casos"]["N_sufijo"]
    assert len(casos) == 10 and len({c["carpeta"] for c in casos}) == 10


def test_marco_reproducible_y_semillas_prefijadas_dan_diversidad():
    f = Fabrica()
    regs = _carpetas_n_sufijo(f, 20)
    por_semilla = {s: _ids(res(regs, param=Parametros(semilla=s), con_marco=True).marco) for s in range(10)}
    assert por_semilla[3] == _ids(res(regs, param=Parametros(semilla=3), con_marco=True).marco)
    assert len({tuple(v) for v in por_semilla.values()}) >= 5


def test_contexto_de_referencia_excluido_de_la_muestra():
    f = Fabrica()
    conocido, vecino = f("Alfa 38b.cbz", "/sintetica/a"), f("Alfa 39b.cbz", "/sintetica/a")
    otro = f("Beta 4b.cbz", "/sintetica/b")
    r = res([conocido, vecino, otro], conocidos=[conocido.id], con_marco=True)
    assert _ids(r.marco) == [otro.id]
    assert r_(r)["patrones_de_archivo"]["N_sufijo"] == 3          # siguen en el inventario
    assert r_(r)["referencia"]["contextos_de_referencia_excluidos"] == 1
    assert r_(r)["referencia"]["archivos_de_referencia_excluidos"] == 2


def test_marco_sin_nombres_ni_rutas_y_es_seudonimizado():
    f = Fabrica()
    regs = [f("SENTINELA_TITULO 3b.cbz", "/SENTINELA_RUTA/sub"), f("SENTINELA_TITULO 4b.cbz", "/SENTINELA_RUTA/sub")]
    marco = res(regs, con_marco=True).marco
    texto = json.dumps(marco)
    assert "SENTINELA" not in texto and "/sintetica" not in texto
    assert marco["naturaleza"] == "seudonimizado" and "anonimiz" not in texto.lower()
    assert regs[0].id in texto or regs[1].id in texto


def test_muestreo_en_dos_pasos_no_favorece_carpetas_grandes():
    f = Fabrica()
    regs = [f(f"Grande {i}b.cbz", "/sintetica/grande") for i in range(1, 101)]
    regs += [f(f"Pequena{k} 1b.cbz", f"/sintetica/pequena{k}") for k in range(9)]
    mapa = {r.file_name: (r.file_name.rsplit(" ", 1)[0], r.file_name.rsplit(" ", 1)[1].split(".")[0]) for r in regs}
    parser = parser_falso(mapa)
    ids_grande = {r.id for r in regs if "grande" in r.file_path}
    veces, intentos = 0, 2000
    for semilla in range(intentos):
        marco = inventariar(regs, Parametros(muestra=1, semilla=semilla), con_marco=True, parser=parser).marco
        veces += _ids(marco)[0] in ids_grande
    assert abs(veces / intentos - 0.1) <= 0.03


def test_candidato_se_elige_dentro_de_la_carpeta():
    f = Fabrica()
    regs = _carpetas_n_sufijo(f, 6, por_carpeta=4)
    por_id = {r.id: r for r in regs}
    for caso in res(regs, con_marco=True).marco["casos"]["N_sufijo"]:
        assert ip.clave_seudonima(por_id[caso["id"]].carpeta) == caso["carpeta"]


def test_cupo_corto_se_informa_y_no_se_rellena():
    f = Fabrica()
    r = res(_carpetas_n_sufijo(f, 3), con_marco=True)
    assert len(r.marco["casos"]["N_sufijo"]) == 3
    assert r_(r)["referencia"]["cupo_incompleto"]["N_sufijo"] == 3


def test_conocido_no_encontrado_marca_incompleto():
    f = Fabrica()
    r = res([f("Alfa 1.cbz")], conocidos=["no-existe"])
    assert r_(r)["referencia"]["conocidos_no_encontrados"] == 1
    assert r.completo is False and r.informe["meta"]["completo"] is False


def test_conocido_no_encontrado_sale_2(tmp_path):
    f = Fabrica()
    ids = tmp_path / "conocidos.txt"
    ids.write_text("no-existe\n")
    assert _script().main(_argv(tmp_path, "--conocidos", str(ids)), leer=_leer_de([f("Alfa 1.cbz")])) == 2
    assert _script().main(["--salida", str(tmp_path / "x.json"), "--conocidos", str(tmp_path / "no.txt")], leer=_leer_de([])) == 64


# ── C39–C45 huellas de entrada y contexto ───────────────────────────────────────────────────────

def test_huella_poblacion_antes_del_parseo_sin_ids():
    def con_ids(nombre):
        return [Registro(id=f"{p}{i}", file_path=f"/sintetica/{nombre}-{i}.cbz", file_name=f"{nombre} {i}.cbz") for i, p in enumerate("xyz")]
    a, b = con_ids("Alfa"), [Registro(id=f"otro{i}", file_path=r.file_path, file_name=r.file_name) for i, r in enumerate(con_ids("Alfa"))]
    assert ip.huella_poblacion(a) == ip.huella_poblacion(b)
    assert ip.huella_poblacion(a) != ip.huella_poblacion(con_ids("Beta"))
    assert ip.huella_poblacion(a) == ip.huella_poblacion(list(reversed(a)))
    assert ip.huella_poblacion(a) == ip.huella_poblacion([*a, Registro(id="m", file_path="/x/y.cbz", file_name="y.cbz", ausente=True)])
    una = inventariar(a, parser=lambda n: ParsedComicName(original_filename=n, series="A", issue_number="1"))
    otra = inventariar(a, parser=lambda n: ParsedComicName(original_filename=n, series="B", issue_number="")).informe
    assert una.informe["encabezado"]["huella_poblacion"] == otra["encabezado"]["huella_poblacion"]


def test_huella_normalizador_cambia_con_el_codigo():
    def copia(**cambios):
        base = {n: getattr(matcher, n) for n in ("normalize_title", "_ABBREV", "_ARTICLE_LEADING", "_ARTICLE_TRAILING", "_PUNCT", "_WS")}
        return types.SimpleNamespace(**{**base, **cambios})
    import re as _re

    def otra_normalizacion(titulo: str) -> str:
        return titulo.lower()
    assert ip.huella_normalizador(copia()) == ip.huella_normalizador()
    assert ip.huella_normalizador(copia(_PUNCT=_re.compile(r"[^\w]"))) != ip.huella_normalizador()
    assert ip.huella_normalizador(copia(_WS=_re.compile(r"\s+", _re.IGNORECASE))) != ip.huella_normalizador()
    assert ip.huella_normalizador(copia(normalize_title=otra_normalizacion)) != ip.huella_normalizador()


def test_sha_version_valida_o_desconocida():
    assert ip.sha_version("0123456789abcdef0123456789abcdef01234567") == "0123456789abcdef0123456789abcdef01234567"
    for malo in ("", None, "abc", "G" * 40, "A" * 40, "a" * 41):
        assert ip.sha_version(malo) == "desconocida"


def test_contexto_usa_normalize_title_sin_quitar_volumen():
    f = Fabrica()
    mapa = {"1.cbz": ("The Série", "1"), "2.cbz": ("Serie, The", "2"), "3.cbz": ("Serie", "3"),
            "4.cbz": ("Serie Vol 2", "4")}
    r = res([f(n) for n in mapa], parser=parser_falso(mapa))
    assert r.informe["encabezado"]["poblacion"]["contextos"] == 2


def test_serie_vacia_va_a_contexto_sin_serie():
    f = Fabrica()
    mapa = {"a.cbz": ("", "1b"), "b.cbz": ("Alfa", "2b")}
    r = res([f(n) for n in mapa], parser=parser_falso(mapa), con_marco=True)
    assert r_(r)["contexto"]["archivos_sin_serie"] == 1 and r_(r)["contexto"]["contextos_sin_serie"] == 1
    assert r_(r)["patrones_de_archivo"]["N_sufijo"] == 2                 # participa en los patrones
    assert len(r.marco["casos"]["N_sufijo"]) == 1                        # pero no en el marco


def test_dos_volumenes_comparten_contexto_y_se_cuentan():
    f = Fabrica()
    r = res([f("Alfa Vol 1 003.cbz"), f("Alfa Vol 2 003.cbz")])
    assert r.informe["encabezado"]["poblacion"]["contextos"] == 1
    assert r_(r)["contexto"]["contextos_con_volumenes_mixtos"] == 1
    assert r_(r)["contexto"]["grupos_en_contextos_con_volumenes_mixtos"] == 1


def test_numeros_repetidos_no_alargan_el_tramo():
    f = Fabrica()
    regs = [f(f"Alfa {n}.cbz") for n in (1, 2, 3, 4, 5)] + [f("Alfa 2.cbr")]
    r = res(regs)
    assert r_(r)["secuencias"]["tramos_candidatos"] == 0
    assert r_(r)["contexto"]["bases_con_varios_archivos"] == 1


# ── C48 URL de la BD sin --url ──────────────────────────────────────────────────────────────────

def _entorno(monkeypatch, *, password=None, database_url=None):
    from zascarr.config import get_settings
    for nombre, valor in (("ZASCARR_DB_PASSWORD", password), ("DATABASE_URL", database_url)):
        if valor is None:
            monkeypatch.delenv(nombre, raising=False)
        else:
            monkeypatch.setenv(nombre, valor)
    get_settings.cache_clear()


def _grabadora():
    vistas: list = []

    async def _leer(url):
        vistas.append(url)
        return []
    return vistas, _leer


def test_url_sin_url_usa_compose_con_password(tmp_path, monkeypatch):
    from zascarr.utils.credenciales import url_bd_compose
    _entorno(monkeypatch, password="clave-de-prueba-9x")
    vistas, leer = _grabadora()
    assert _script().main(_argv_sin_url(tmp_path), leer=leer) == 0
    assert vistas == [url_bd_compose("clave-de-prueba-9x")]


def test_url_database_url_explicita_gana_a_compose(tmp_path, monkeypatch):
    explicita = "postgresql+asyncpg://otro:clave-explicita-7y@bd.local:5432/propia"
    _entorno(monkeypatch, password="clave-de-prueba-9x", database_url=explicita)
    vistas, leer = _grabadora()
    assert _script().main(_argv_sin_url(tmp_path), leer=leer) == 0
    assert [str(u) if not hasattr(u, "render_as_string") else u.render_as_string(hide_password=False)
            for u in vistas] == [explicita]


def test_url_argumento_manda(tmp_path, monkeypatch):
    _entorno(monkeypatch, password="clave-de-prueba-9x", database_url="postgresql+asyncpg://a:b@h/d")
    vistas, leer = _grabadora()
    assert _script().main(_argv_sin_url(tmp_path, "--url", "postgresql+asyncpg://x:y@z/w"), leer=leer) == 0
    assert vistas == ["postgresql+asyncpg://x:y@z/w"]


def test_url_sin_credencial_valida_sale_1_sin_filtrar(tmp_path, monkeypatch, capsys):
    _entorno(monkeypatch)
    vistas, leer = _grabadora()
    assert _script().main(_argv_sin_url(tmp_path), leer=leer) == 1
    salida = capsys.readouterr()
    texto = salida.err + salida.out
    assert vistas == [] and not (tmp_path / "informe.json").exists()
    assert "No se pudo leer la base de datos." in texto
    assert "INVALID" not in texto and "postgresql" not in texto
    # Contraseña conocida (de ejemplo) en DATABASE_URL: tampoco se usa ni se imprime.
    _entorno(monkeypatch, database_url="postgresql+asyncpg://u:changeme@h/d")
    assert _script().main(_argv_sin_url(tmp_path), leer=leer) == 1
    salida = capsys.readouterr()
    assert vistas == [] and "changeme" not in salida.err + salida.out
