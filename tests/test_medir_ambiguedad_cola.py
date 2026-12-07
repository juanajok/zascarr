# ruff: noqa: E501
"""BL-IA01 (#1299): `scripts/medicion/medir_ambiguedad_cola.py`, medición de solo lectura para la puerta G0.

Contrato: `docs/design/especificacion-BL-IA01.md`. P1–P11 y P15 son puras; P12–P14 usan Postgres real
(`TEST_DATABASE_URL`) con datos sintéticos y se saltan sin él.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
from pathlib import Path
from uuid import uuid4

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SCRIPT = RAIZ / "scripts" / "medicion" / "medir_ambiguedad_cola.py"


def _cargar():
    spec = importlib.util.spec_from_file_location("medir_ambiguedad_cola", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["medir_ambiguedad_cola"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture(scope="module")
def m():
    return _cargar()


S1, S2, S3 = (str(uuid4()) for _ in range(3))
BORRADA = str(uuid4())


def cand(sid: str, score: float = 0.8, titulo: str = "Serie") -> dict:
    return {"series_id": sid, "title": titulo, "start_year": 1990, "score": score}


def meta(notas, candidatos=None, **extra) -> dict:
    datos = {"match_status": "unsorted", "notes": notas}
    if candidatos is not None:
        datos["candidates"] = candidatos
    datos.update(extra)
    return datos


VIGENTES = {S1: "american", S2: "tebeo", S3: None}


# ── P1–P7: clasificación (§4.2–4.3) ─────────────────────────────────────────────────────────────

def test_clasifica_empate_con_dos_vigentes_como_ambiguo(m):
    assert m.clasificar(meta(["empate ambiguo: ['A', 'B']"], [cand(S1, .9), cand(S2, .88)]), VIGENTES) == "ambiguo:empate"
    # Un tercero borrado no impide la ambigüedad si quedan dos vigentes.
    assert m.clasificar(meta(["empate ambiguo: ['A', 'B', 'C']"], [cand(S1), cand(S2), cand(BORRADA)]), VIGENTES) == "ambiguo:empate"


def test_empate_con_candidatos_borrados_es_obsoleto(m):
    assert m.clasificar(meta(["empate ambiguo: ['A', 'B']"], [cand(S1), cand(BORRADA)]), VIGENTES) == "no_evaluable:obsoleto"
    # Un empate con un solo candidato guardado y nada borrado no es un empate: faltan datos.
    assert m.clasificar(meta(["empate ambiguo: ['A']"], [cand(S1)]), VIGENTES) == "no_evaluable:sin_datos"


def test_bajo_umbral_con_un_vigente_es_ambiguo_y_sin_candidatos_no(m):
    assert m.clasificar(meta(["ningún candidato supera umbral"], [cand(S1, .5)]), VIGENTES) == "ambiguo:bajo_umbral"
    assert m.clasificar(meta(["ningún candidato supera umbral"], []), VIGENTES) == "no_ambiguo:sin_candidatos"
    assert m.clasificar(meta(["ningún candidato supera umbral"], [cand(BORRADA, .5)]), VIGENTES) == "no_evaluable:obsoleto"


@pytest.mark.parametrize(("nota", "clase"), [
    ("sin título/número tras capas 0-1", "no_ambiguo:sin_titulo"),
    ("sin número en el nombre: la serie se reconoce, elige el número", "no_ambiguo:sin_numero"),
    ("parece un anual y no hay una serie anual que coincida: no se enlaza a la serie madre", "no_ambiguo:anual_sin_serie"),
    ("volumen distinto: el archivo dice vol. 2 y «X» es vol. 1; no se enlaza", "no_ambiguo:guarda_volumen"),
    ("número '3' compartido entre ediciones en 'X': no se enlaza sin poder verificar el formato", "no_ambiguo:guarda_edicion"),
    ("el número '3' de 'X' mezcla varias colecciones; no se añade nada hasta revisarlo", "no_ambiguo:guarda_coleccion"),
    ("el número '3' de 'X' ya tiene archivos con otro título: no se enlaza sin revisarlo (¿otra colección?)", "no_ambiguo:guarda_coleccion"),
    ("parece un especial y la serie «X» no tiene el número «E3»: no se enlaza a la grapa 3", "no_ambiguo:guarda_especial"),
])
def test_guardas_y_sin_numero_no_son_ambiguos(m, nota, clase):
    assert m.clasificar(meta([nota], [cand(S1), cand(S2)]), VIGENTES) == clase


def test_devuelto_a_revision_es_no_evaluable_aunque_tenga_empate(m):
    datos = meta(["empate ambiguo: ['A', 'B']"], [cand(S1), cand(S2)], match_status_previo="direct")
    assert m.clasificar(datos, VIGENTES) == "no_evaluable:devuelto"


@pytest.mark.parametrize("datos", [
    {"match_status": "unsorted"},                                                            # sin notas
    meta("empate ambiguo: ['A', 'B']", [cand(S1), cand(S2)]),                                # notas no es lista
    meta(["empate ambiguo: ['A', 'B']"], {"series_id": S1}),                                 # candidatos no es lista
    meta(["empate ambiguo: ['A', 'B']"], [cand(S1, 1.7), cand(S2)]),                         # score fuera de rango
    meta(["empate ambiguo: ['A', 'B']"], [cand("no-es-un-uuid"), cand(S2)]),                 # series_id no UUID
    meta(["empate ambiguo: ['A', 'B']"], [{"series_id": S1, "title": "A"}, cand(S2)]),       # sin score
    meta(["empate ambiguo: ['A', 'B']"], [cand(S1, True), cand(S2)]),                        # un booleano no es un score
])
def test_metadatos_malformados_son_sin_datos(m, datos):
    assert m.clasificar(datos, VIGENTES) == "no_evaluable:sin_datos"


def test_motivo_desconocido_y_nota_de_numero_no_creado_al_final(m):
    # Revisión 2 (§4.8): «alias local aprendido» y la lista vacía con candidato son ahora `sugerencia_actual` (P19).
    assert m.clasificar(meta(["texto que ningún emparejador escribe"], [cand(S1)]), VIGENTES) == "no_evaluable:motivo_desconocido"
    assert m.clasificar(meta([], []), VIGENTES) == "no_evaluable:motivo_desconocido"
    notas = ["desempatado por la carpeta: X", "issue '3' no registrado en serie 'X': posible hueco",
             "no se pudo crear el número al importar"]
    assert m.clasificar(meta(notas, [cand(S1)]), VIGENTES) == "no_ambiguo:numero_no_creado"
    # Un prefijo de colección sin su fragmento fijo no se reconoce.
    assert m.clasificar(meta(["el número '3' de 'X' es raro"], [cand(S1)]), VIGENTES) == "no_evaluable:motivo_desconocido"


# ── P8–P10: veredicto y porcentajes (§4.5) ──────────────────────────────────────────────────────

def test_veredicto_g0_por_numero_por_porcentaje_y_frontera_del_15(m):
    v = m.veredicto_g0
    assert v(ambiguos=100, no_evaluables=0, total=10_000, umbral_numero=100, umbral_porcentaje=15) == "alcanzado"
    assert v(ambiguos=30, no_evaluables=0, total=200, umbral_numero=100, umbral_porcentaje=15) == "alcanzado"
    assert v(ambiguos=15, no_evaluables=0, total=100, umbral_numero=100, umbral_porcentaje=15) == "alcanzado"   # 15 % exacto
    assert v(ambiguos=14, no_evaluables=0, total=100, umbral_numero=100, umbral_porcentaje=15) == "no_alcanzado"
    assert v(ambiguos=99, no_evaluables=0, total=1000, umbral_numero=100, umbral_porcentaje=15) == "no_alcanzado"


def test_veredicto_no_evaluable_cuando_las_cotas_cruzan_el_umbral(m):
    v = m.veredicto_g0
    assert v(ambiguos=10, no_evaluables=10, total=100, umbral_numero=100, umbral_porcentaje=15) == "no_evaluable"
    assert v(ambiguos=10, no_evaluables=4, total=100, umbral_numero=100, umbral_porcentaje=15) == "no_alcanzado"
    assert v(ambiguos=0, no_evaluables=0, total=0, umbral_numero=100, umbral_porcentaje=15) == "no_alcanzado"


def test_porcentaje_redondea_a_un_decimal_sin_afectar_al_veredicto(m):
    assert m.porcentaje(1, 8) == "12,5"
    assert m.porcentaje(1, 3) == "33,3"
    assert m.porcentaje(2, 3) == "66,7"
    assert m.porcentaje(1, 16) == "6,3"          # 6,25 → mitad hacia arriba
    assert m.porcentaje(0, 0) == "0,0"
    # 149 de 1000 se muestra como «14,9»; 1499 de 10 000 se muestra «15,0» pero NO alcanza el 15 %.
    assert m.porcentaje(1499, 10_000) == "15,0"
    assert m.veredicto_g0(ambiguos=1499, no_evaluables=0, total=10_000, umbral_numero=10_000,
                          umbral_porcentaje=15) == "no_alcanzado"


# ── P11: los prefijos siguen existiendo en el código ────────────────────────────────────────────

def test_prefijos_reconocidos_existen_en_el_emparejador(m):
    fuente = ((RAIZ / "src/zascarr/core/matcher.py").read_text(encoding="utf-8")
              + (RAIZ / "src/zascarr/services/importer.py").read_text(encoding="utf-8"))
    literales = set(m.PREFIJOS.values()) | set(m.FRAGMENTOS)
    assert literales, "el script debe declarar sus prefijos y fragmentos"
    for literal in literales:
        assert literal in fuente, f"«{literal}» ya no aparece en el emparejador ni en el importador"


# ── P15: errores sin credenciales ───────────────────────────────────────────────────────────────

def test_error_de_conexion_no_muestra_credenciales(m, monkeypatch, capsys):
    monkeypatch.setattr(m, "_url_de_la_base",
                        lambda: "postgresql+asyncpg://usuario_marcador:clave_marcador@127.0.0.1:1/zascarr_test_marcador")
    codigo = m.main([])
    salida = capsys.readouterr()
    assert codigo == 2
    texto = salida.out + salida.err
    assert "No se pudo conectar con la base de datos de ZascArr" in texto
    for marcador in ("usuario_marcador", "clave_marcador", "zascarr_test_marcador", "127.0.0.1"):
        assert marcador not in texto


def test_url_de_la_base_es_la_que_usa_la_app(m, monkeypatch):
    import zascarr.database

    monkeypatch.setattr(zascarr.database, "database_url", "postgresql+asyncpg://marcador_url_de_la_app")
    assert m._url_de_la_base() == "postgresql+asyncpg://marcador_url_de_la_app"


def test_umbral_invalido_sale_con_codigo_64(m, capsys):
    assert m.main(["--umbral-porcentaje", "101"]) == 64
    assert m.main(["--umbral-numero", "-1"]) == 64


# ── P12–P14: Postgres real ──────────────────────────────────────────────────────────────────────

URL = os.environ.get("TEST_DATABASE_URL")
pg = pytest.mark.skipif(not URL, reason="requiere TEST_DATABASE_URL (Postgres real)")

MARCA = "MARCADOR_IA01"


def _url_asyncpg() -> str:
    from tests._pg import url_asyncpg
    return url_asyncpg(URL)


@pytest.fixture
async def datos_sinteticos():
    """Series y archivos con marcadores en títulos, rutas, nombres y notas. Se borran al terminar."""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    motor = create_async_engine(_url_asyncpg())
    series = [str(uuid4()) for _ in range(3)]
    archivos: list[str] = []
    issue = str(uuid4())

    async def archivo(metadata: dict, *, dismissed: bool = False, issue_id: str | None = None) -> None:
        fid = str(uuid4())
        archivos.append(fid)
        async with motor.begin() as c:
            await c.execute(text(
                "INSERT INTO files (id, issue_id, file_path, file_name, file_format, metadata, review_dismissed) "
                "VALUES (:i, :iss, :p, :n, 'cbz', CAST(:m AS jsonb), :d)"),
                {"i": fid, "iss": issue_id, "p": f"/media/{MARCA}/ruta/{fid}.cbz", "n": f"{MARCA} {fid}.cbz",
                 "m": json.dumps(metadata), "d": dismissed})

    async with motor.begin() as c:
        for n, sid in enumerate(series):
            await c.execute(text("INSERT INTO series (id, title, tradition) VALUES (:i, :t, 'american')"),
                            {"i": sid, "t": f"{MARCA} serie {n}"})
        await c.execute(text("INSERT INTO issues (id, series_id, issue_number, volume, format) "
                             "VALUES (:i, :s, '1', 1, 'single_issue')"), {"i": issue, "s": series[0]})

    def c_(sid, score=.8):
        return {"series_id": sid, "title": f"{MARCA} título", "start_year": 1990, "score": score}

    # Pendientes que cuentan
    await archivo(meta([f"empate ambiguo: ['{MARCA} A', '{MARCA} B']"], [c_(series[0], .9), c_(series[1], .88)]))
    await archivo(meta(["ningún candidato supera umbral"], [c_(series[2], .5)]))
    await archivo(meta([f"volumen distinto: el archivo dice vol. 2 y «{MARCA}» es vol. 1"], [c_(series[0])]))
    await archivo(meta([f"empate ambiguo: ['{MARCA}']"], [c_(series[0]), c_(str(uuid4()))]))      # obsoleto
    # No cuentan como pendientes
    await archivo(meta(["ningún candidato supera umbral"], [c_(series[0])]), dismissed=True)
    await archivo(meta(["ningún candidato supera umbral"], [c_(series[0])]), issue_id=issue)
    await archivo({"match_status": "direct", "notes": [], "candidates": [c_(series[0])]})

    yield motor

    async with motor.begin() as c:
        await c.execute(text("DELETE FROM files WHERE id = ANY(CAST(:ids AS uuid[]))"), {"ids": archivos})
        await c.execute(text("DELETE FROM issues WHERE id = :i"), {"i": issue})
        await c.execute(text("DELETE FROM series WHERE id = ANY(CAST(:ids AS uuid[]))"), {"ids": series})
    await motor.dispose()


@pg
async def test_salida_sin_nombres_rutas_titulos_ni_ids(m, datos_sinteticos, monkeypatch, capsys):
    monkeypatch.setattr(m, "_url_de_la_base", _url_asyncpg)
    codigo = await m.main_async([])
    salida = capsys.readouterr()
    assert codigo == 0, salida.err
    texto = salida.out + salida.err
    assert MARCA not in texto
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", texto, re.I)
    assert "/media" not in texto
    datos = json.loads(salida.out)
    assert datos["version_esquema"] == 2
    assert datos["por_clase"]["ambiguo:empate"] >= 1 and datos["por_clase"]["ambiguo:bajo_umbral"] >= 1


@pg
async def test_medicion_corre_en_transaccion_read_only_repeatable_read(m, datos_sinteticos):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    errores: list[str] = []

    async def intentar_escribir(conexion) -> None:
        try:
            await conexion.execute(text("UPDATE files SET review_dismissed = review_dismissed"))
        except DBAPIError as exc:
            errores.append(type(exc.orig).__name__ + " " + str(exc.orig))
            raise

    datos = await m.medir(_url_asyncpg())
    assert datos["garantias"] == {"solo_lectura": True, "aislamiento": "repeatable read"}
    with pytest.raises(DBAPIError):
        await m.medir(_url_asyncpg(), _durante=intentar_escribir)
    assert errores and "read-only" in errores[0].lower()


@pg
async def test_total_coincide_con_el_recuento_de_por_revisar(m, datos_sinteticos):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from zascarr.services.review import ReviewService

    async with async_sessionmaker(datos_sinteticos)() as sesion:
        esperado = await ReviewService(sesion).count_pending()
    datos = await m.medir(_url_asyncpg())
    assert datos["total"] == esperado
    assert sum(datos["por_clase"].values()) == datos["total"]
    assert datos["ambiguos"] == datos["por_clase"]["ambiguo:empate"] + datos["por_clase"]["ambiguo:bajo_umbral"]


@pg
async def test_base_sin_migrar_sale_con_codigo_3_por_el_sqlstate(m, monkeypatch, capsys):
    from tests._pg import bd_efimera

    async with bd_efimera(URL) as url_vacia:
        from tests._pg import url_asyncpg

        monkeypatch.setattr(m, "_url_de_la_base", lambda: url_asyncpg(url_vacia))
        codigo = await m.main_async([])
    salida = capsys.readouterr()
    assert codigo == 3
    assert "no tiene la estructura esperada" in salida.err
    assert "No se pudo conectar" not in salida.err


# ── P19–P23: revisión 2 del clasificador (§4.8) ─────────────────────────────────────────────────

@pytest.mark.parametrize("notas", [
    ["alias local aprendido"],
    ["serie alternativa exacta: X"],
    ["desempatado por la carpeta: X"],
    ["desempatado por el número: «X» es la única con el número «3»"],
    ["issue '3' no registrado en serie 'X': posible hueco del enricher, encolar consulta a metadata.py"],
    ["desempatado por la carpeta: X", "issue '3' no registrado en serie 'X': posible hueco"],
    [],
])
def test_decision_que_elige_serie_es_sugerencia_actual(m, notas):
    assert m.clasificar(meta(notas, [cand(S1)]), VIGENTES) == "no_ambiguo:sugerencia_actual"
    assert m.clasificar(meta(notas, [cand(BORRADA)]), VIGENTES) == "no_evaluable:obsoleto"


def test_motivo_de_no_decidir_manda_sobre_serie_elegida(m):
    notas = ["desempatado por la carpeta: X", "no se pudo crear el número al importar"]
    assert m.clasificar(meta(notas, [cand(S1)]), VIGENTES) == "no_ambiguo:numero_no_creado"
    notas = ["desempatado por el número: «X»", "empate ambiguo: ['A', 'B']"]
    assert m.clasificar(meta(notas, [cand(S1), cand(S2)]), VIGENTES) == "ambiguo:empate"


@pytest.mark.parametrize(("ruta", "clase"), [
    ("/media/library/Comics/_Unsorted/Mortadelo y Filemón.cbz", "no_ambiguo:falta_numero"),
    ("/media/library/Comics/_Unsorted/Thorgal 05 (1985).cbz", "no_evaluable:desfasado"),
])
def test_sin_titulo_se_divide_segun_lo_que_falta(m, ruta, clase):
    assert m.clase_sin_titulo(ruta) == clase


@pytest.mark.parametrize(("series", "numero", "clase"), [
    ("", "", "no_ambiguo:falta_titulo_y_numero"),
    ("", "7", "no_ambiguo:falta_titulo"),
])
def test_sin_titulo_sin_serie_segun_el_analisis(m, monkeypatch, series, numero, clase):
    """Con contexto de carpeta, el analizador casi siempre saca un título: se fija su resultado."""
    from types import SimpleNamespace

    import zascarr.services.importer as importer

    monkeypatch.setattr(importer, "parsear_nombre",
                        lambda ruta, pista=None: (SimpleNamespace(series=series, issue_number=numero), False))
    assert m.clase_sin_titulo("/x/y/z.cbz") == clase


def test_por_tarea_agrupa_las_clases_de_g0b_y_suma_el_total(m):
    por_clase = dict.fromkeys(m.CLASES, 0)
    por_clase.update({"ambiguo:empate": 3, "ambiguo:bajo_umbral": 71, "no_ambiguo:guarda_volumen": 18,
                      "no_ambiguo:sin_candidatos": 246, "no_ambiguo:falta_titulo": 2,
                      "no_ambiguo:falta_titulo_y_numero": 5, "no_ambiguo:falta_numero": 210,
                      "no_ambiguo:sugerencia_actual": 40, "no_evaluable:devuelto": 9})
    tareas = m.por_tarea(por_clase)
    assert tareas == {"elegir_edicion": 92, "encontrar_edicion": 253, "identificar_numero": 210,
                      "fuera_de_g0b": 49}
    assert sum(tareas.values()) == sum(por_clase.values())
    assert "no_ambiguo:sin_titulo" not in m.CLASES


@pg
async def test_salida_v2_sin_nombres_ni_rutas_aunque_lea_los_sin_titulo(m, monkeypatch, capsys):
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    motor = create_async_engine(_url_asyncpg())
    ids = [str(uuid4()) for _ in range(3)]
    nombres = [f"{MARCA}_NOMBRE.cbz", f"{MARCA} Serie Rara.cbz", "0001.cbz"]
    try:
        async with motor.begin() as c:
            for fid, nombre in zip(ids, nombres, strict=True):
                await c.execute(text(
                    "INSERT INTO files (id, file_path, file_name, file_format, metadata) "
                    "VALUES (:i, :p, :n, 'cbz', CAST(:m AS jsonb))"),
                    {"i": fid, "p": f"/media/{MARCA}_RAIZ/{MARCA}_CARPETA/{nombre}", "n": nombre,
                     "m": json.dumps(meta(["sin título/número tras capas 0-1"]))})
        monkeypatch.setattr(m, "_url_de_la_base", _url_asyncpg)
        codigo = await m.main_async([])
    finally:
        async with motor.begin() as c:
            await c.execute(text("DELETE FROM files WHERE id = ANY(CAST(:ids AS uuid[]))"), {"ids": ids})
        await motor.dispose()
    salida = capsys.readouterr()
    assert codigo == 0, salida.err
    for canal in (salida.out, salida.err):
        assert MARCA not in canal and "/media" not in canal and ".cbz" not in canal
    datos = json.loads(salida.out)
    assert datos["version_esquema"] == 2 and "por_tarea" in datos
    assert datos["por_clase"].get("no_ambiguo:sin_titulo", 0) == 0
    assert sum(datos["por_tarea"].values()) == datos["total"]
