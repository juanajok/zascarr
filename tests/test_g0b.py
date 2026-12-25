# ruff: noqa: E501
"""BL-IA02 (G0-b): herramienta de evaluación y botón con variantes.

Contrato: `docs/design/especificacion-BL-IA02.md`. Todas son pruebas puras o con ficheros temporales:
ninguna toca la base de datos ni la red (las fuentes son un doble).
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from zascarr.services import boton_variantes as bv

RAIZ = Path(__file__).resolve().parents[1]


def _cargar():
    spec = importlib.util.spec_from_file_location("g0b", RAIZ / "scripts" / "medicion" / "g0b.py")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["g0b"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture(scope="module")
def g():
    return _cargar()


def anot(g, caso="c1", edicion="gcd:100", **k):
    return g.Anotacion(caso=caso, edicion=edicion, **k)


# ── G1: muestras ────────────────────────────────────────────────────────────────────────────────

def test_muestra_reproducible_con_semilla_y_toda_la_poblacion_en_elegir_edicion(g):
    poblacion = {"elegir_edicion": [f"e{i:03d}" for i in range(92)],
                 "encontrar_edicion": [f"f{i:03d}" for i in range(246)],
                 "identificar_numero": [f"n{i:03d}" for i in range(225)]}
    una = g.elegir_muestras(poblacion, 1300)
    assert sorted(una["elegir_edicion"]) == sorted(poblacion["elegir_edicion"])
    assert len(una["encontrar_edicion"]) == 90 and len(una["identificar_numero"]) == 90
    assert set(una["encontrar_edicion"]) <= set(poblacion["encontrar_edicion"])
    desordenada = {t: list(reversed(ids)) for t, ids in poblacion.items()}
    assert g.elegir_muestras(desordenada, 1300) == una
    assert g.elegir_muestras(poblacion, 7)["encontrar_edicion"] != una["encontrar_edicion"]


# ── G2, G15–G17: anotación y aciertos ───────────────────────────────────────────────────────────

FUENTES = {"comic_vine", "gcd"}


def fila(**k):
    base = {"caso": "c1", "edicion": "gcd:100", "equivalentes": "", "numero": "no_aplica",
            "pista_numero": "", "fuentes_consultadas": "comic_vine=respondio;gcd=respondio"}
    base.update(k)
    return base


def test_anotacion_rechaza_valores_fuera_del_contrato(g):
    assert g.validar_anotacion(fila(), "elegir_edicion", FUENTES) == []
    assert g.validar_anotacion(fila(edicion="catalogo:123e4567-e89b-12d3-a456-426614174000"), "elegir_edicion", FUENTES) == []
    assert g.validar_anotacion(fila(edicion="indeterminable"), "elegir_edicion", FUENTES) == []
    assert g.validar_anotacion(fila(edicion="lo que sea"), "elegir_edicion", FUENTES)
    assert g.validar_anotacion(fila(edicion="desconocida:1"), "elegir_edicion", FUENTES)
    assert g.validar_anotacion(fila(equivalentes="gcd:100"), "elegir_edicion", FUENTES)          # equivalente a sí misma
    assert g.validar_anotacion(fila(caso=""), "elegir_edicion", FUENTES)
    assert g.validar_anotacion(fila(numero="no_aplica"), "identificar_numero", FUENTES)          # en número hace falta número


def test_equivalencias_verificadas_cuentan_igual(g):
    a = anot(g, edicion="gcd:100", equivalentes=("comic_vine:555",))
    assert g.es_acierto_edicion("gcd:100", a)
    assert g.es_acierto_edicion("comic_vine:555", a)
    assert not g.es_acierto_edicion("comic_vine:556", a)
    assert not g.es_acierto_edicion("gcd:100", anot(g, edicion="indeterminable"))


def test_numero_sin_pista_del_pendiente_no_es_acierto(g):
    con_pista = anot(g, edicion="gcd:100", numero="7", pista_numero="nombre")
    assert g.es_acierto_par("gcd:100", "7", con_pista)
    assert g.es_acierto_par("gcd:100", "007", con_pista)                          # ceros a la izquierda
    assert not g.es_acierto_par("gcd:100", "8", con_pista)
    assert not g.es_acierto_par("gcd:101", "7", con_pista)
    sin_pista = anot(g, edicion="gcd:100", numero="7", pista_numero="")
    assert not g.es_acierto_par("gcd:100", "7", sin_pista)
    assert g.validar_anotacion(fila(numero="7", pista_numero=""), "identificar_numero", FUENTES)
    assert g.validar_anotacion(fila(numero="7", pista_numero="nombre"), "identificar_numero", FUENTES) == []


def test_no_esta_en_fuentes_exige_todas_las_relevantes_respondiendo(g):
    assert g.validar_anotacion(fila(edicion="no_esta_en_fuentes"), "encontrar_edicion", FUENTES) == []
    assert g.validar_anotacion(fila(edicion="no_esta_en_fuentes", fuentes_consultadas="comic_vine=respondio;gcd=fallo"),
                               "encontrar_edicion", FUENTES)
    assert g.validar_anotacion(fila(edicion="no_esta_en_fuentes", fuentes_consultadas="comic_vine=respondio"),
                               "encontrar_edicion", FUENTES)
    # Con una fuente caída, «indeterminable» sí vale.
    assert g.validar_anotacion(fila(edicion="indeterminable", fuentes_consultadas="comic_vine=respondio;gcd=fallo"),
                               "encontrar_edicion", FUENTES) == []


# ── G3, G13, G14: huellas, foto congelada y sellado ─────────────────────────────────────────────

def test_hash_de_anotaciones_cambia_si_cambia_una_fila(g, tmp_path):
    csv = tmp_path / "elegir_edicion.csv"
    csv.write_text("caso,edicion\nc1,gcd:100\nc2,indeterminable\n", encoding="utf-8")
    h1 = g.huella(csv)
    assert len(h1) == 64 and h1 == g.huella(csv.read_bytes())
    csv.write_text("caso,edicion\nc1,gcd:101\nc2,indeterminable\n", encoding="utf-8")
    assert g.huella(csv) != h1


def test_estrategias_leen_solo_la_foto_congelada(g, tmp_path):
    ruta = tmp_path / "foto_elegir_edicion.json"
    casos = {"c1": {"file_name": "X 01.cbz", "candidates": [{"series_id": "s1", "score": 0.8}]}}
    h = g.congelar_foto(casos, ruta)
    assert g.cargar_foto(ruta, h) == casos
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    datos["c1"]["candidates"] = []                                  # «alguien cambió el caso después»
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    with pytest.raises(g.FotoAlteradaError):
        g.cargar_foto(ruta, h)


def test_tarea_sin_sellar_no_se_evalua_y_sellado_por_tarea(g, tmp_path):
    a = tmp_path / "elegir_edicion.csv"
    b = tmp_path / "encontrar_edicion.csv"
    a.write_text("caso,edicion\nc1,gcd:100\n", encoding="utf-8")
    b.write_text("caso,edicion\nc9,indeterminable\n", encoding="utf-8")
    sello_a = g.sellar(a)
    g.comprobar_sellado(a, sello_a)                                  # sellada: se puede evaluar
    with pytest.raises(g.TareaSinSellarError):
        g.comprobar_sellado(b, None)                                # la otra sigue sin sellar
    a.write_text("caso,edicion\nc1,gcd:999\n", encoding="utf-8")
    with pytest.raises(g.TareaSinSellarError):
        g.comprobar_sellado(a, sello_a)                             # cambiada tras sellar


# ── G4–G6: botón con variantes ──────────────────────────────────────────────────────────────────

def test_boton_propone_solo_con_una_edicion_compatible(g):
    candidatos = [{"edicion": "catalogo:a", "anio": 1987, "volumen": 1, "editorial": "Zinco"},
                  {"edicion": "catalogo:b", "anio": 2011, "volumen": 2, "editorial": "ECC"}]
    assert bv.elegir_edicion(candidatos, {"anio": 2012}) == "catalogo:b"
    assert bv.elegir_edicion(candidatos, {"volumen": 1}) == "catalogo:a"
    assert bv.elegir_edicion(candidatos, {"editorial": "ecc"}) == "catalogo:b"
    assert bv.elegir_edicion(candidatos, {}) is None                       # dos compatibles: se abstiene
    assert bv.elegir_edicion(candidatos, {"anio": 1999}) is None           # ninguna compatible
    assert bv.elegir_edicion(candidatos[:1], {}) == "catalogo:a"


async def test_boton_aplica_las_variantes_en_orden_y_respeta_el_presupuesto(g):
    llamadas: list[tuple[str, str]] = []

    async def sin_nada(fuente, texto):
        llamadas.append((fuente, texto))
        return "sin_resultados", []

    propuesta, consultas = await bv.encontrar_edicion(
        "The Galaxy - Saga (1990) Vol. 2", 1990, "Galaxia", ["gcd", "comic_vine"], sin_nada, presupuesto=6)
    assert propuesta is None
    assert len(llamadas) == 6 == len(consultas)
    assert [c.variante for c in consultas] == ["literal", "literal", "normalizado", "normalizado",
                                               "sin_subtitulo", "sin_subtitulo"]
    assert all(c.estado == "sin_resultados" for c in consultas)

    llamadas.clear()

    async def a_la_primera(fuente, texto):
        llamadas.append((fuente, texto))
        return "ok", [("gcd:100", "The Galaxy - Saga", 1990)]

    propuesta, consultas = await bv.encontrar_edicion(
        "The Galaxy - Saga", 1990, None, ["gcd", "comic_vine"], a_la_primera, presupuesto=6)
    # Completa la ronda de la variante en las dos fuentes antes de proponer, y no sigue después.
    assert propuesta == "gcd:100" and [f for f, _ in llamadas] == ["gcd", "comic_vine"]


async def test_boton_se_abstiene_si_otra_fuente_trae_otra_edicion_compatible(g):
    llamadas: list[str] = []

    async def dos_ediciones(fuente, texto):
        llamadas.append(fuente)
        if fuente == "gcd":
            return "ok", [("gcd:100", "The Galaxy - Saga", 1990)]
        return "ok", [("comic_vine:555", "The Galaxy - Saga", 1991)]

    propuesta, consultas = await bv.encontrar_edicion(
        "The Galaxy - Saga", 1990, None, ["gcd", "comic_vine"], dos_ediciones, presupuesto=6)
    assert propuesta is None
    assert llamadas == ["gcd", "comic_vine"]                           # consultó la segunda dentro del presupuesto


async def test_boton_no_repite_una_variante_igual_a_la_anterior(g):
    textos: list[str] = []

    async def sin_nada(fuente, texto):
        textos.append(texto)
        return "sin_resultados", []

    await bv.encontrar_edicion("Galaxia", None, None, ["gcd"], sin_nada, presupuesto=6)
    assert len(textos) == len(set(textos))


def test_numero_solo_si_existe_en_la_edicion(g):
    assert "12" in bv.extraer_numeros("Serie Nº 12 (2001).cbz")
    assert "7" in bv.extraer_numeros("Serie #007.cbz")
    assert bv.identificar_numero(["12"], {"12", "13"}) == "12"
    assert bv.identificar_numero(["012"], {"12"}) == "12"
    assert bv.identificar_numero(["12"], {"1", "2"}) is None                # no existe en la edición
    assert bv.identificar_numero(["12", "2001"], {"12", "2001"}) is None    # dos posibles: se abstiene
    assert bv.identificar_numero(["12", "2001"], {"12"}) == "12"


# ── G7–G11: registro, medidas y veredicto ───────────────────────────────────────────────────────

def test_registro_distingue_sin_coincidencia_de_no_consultada(g):
    assert g.estado_consulta("sin_resultados", 0) == "consultada_sin_coincidencia"
    assert g.estado_consulta("ok", 0) == "consultada_sin_coincidencia"
    assert g.estado_consulta("ok", 3) == "consultada_con_resultados"
    for estado in ("limite_de_cortesia", "fallo_transitorio", "tope_de_tiempo", "configuracion_incompleta"):
        assert g.estado_consulta(estado, 0) == "no_consultada_con_exito"


def _escenario(g, n=10, aciertos=0, propuestas=0):
    anotaciones = {f"c{i}": anot(g, caso=f"c{i}", edicion=f"gcd:{i}") for i in range(n)}
    props = {}
    for i in range(n):
        if i < aciertos:
            props[f"c{i}"] = g.Propuesta(caso=f"c{i}", edicion=f"gcd:{i}")
        elif i < propuestas:
            props[f"c{i}"] = g.Propuesta(caso=f"c{i}", edicion="gcd:otra")
        else:
            props[f"c{i}"] = g.Propuesta(caso=f"c{i}")                         # abstención
    return anotaciones, props


def test_mejora_cuenta_abstenciones_en_el_denominador(g):
    anotaciones, props = _escenario(g, n=10, aciertos=3, propuestas=4)
    m = g.medidas("elegir_edicion", anotaciones, props)
    assert (m.n, m.aciertos, m.propuestas_concretas, m.errores) == (10, 3, 4, 1)
    assert m.tasa_acierto == pytest.approx(0.30)                              # 3 / 10, no 3 / 4
    assert m.tasa_error == pytest.approx(0.25)                                # 1 / 4


def test_propuesta_sobre_indeterminable_cuenta_como_error(g):
    anotaciones = {"c1": anot(g, caso="c1", edicion="indeterminable"),
                   "c2": anot(g, caso="c2", edicion="no_esta_en_fuentes")}
    props = {"c1": g.Propuesta(caso="c1", edicion="gcd:1"), "c2": g.Propuesta(caso="c2", edicion="gcd:2")}
    m = g.medidas("encontrar_edicion", anotaciones, props)
    assert (m.aciertos, m.errores) == (0, 2)
    abstenciones = {"c1": g.Propuesta(caso="c1"), "c2": g.Propuesta(caso="c2")}
    m = g.medidas("encontrar_edicion", anotaciones, abstenciones)
    assert (m.aciertos, m.errores, m.propuestas_concretas) == (0, 0, 0)


def test_par_con_numero_por_confirmar_es_acierto_de_edicion_y_abstencion_de_numero(g):
    anotaciones = {"c1": anot(g, caso="c1", edicion="gcd:1", numero="7", pista_numero="nombre")}
    props = {"c1": g.Propuesta(caso="c1", edicion="gcd:1", numero=None)}
    m = g.medidas("identificar_numero", anotaciones, props)
    assert (m.aciertos_edicion, m.aciertos, m.propuestas_concretas) == (1, 0, 0)


def test_clopper_pearson_29_sin_errores_queda_bajo_el_10(g):
    assert g.clopper_pearson_superior(0, 29) < 0.10
    assert g.clopper_pearson_superior(0, 28) >= 0.10
    assert g.clopper_pearson_superior(0, 29) == pytest.approx(1 - 0.05 ** (1 / 29), abs=1e-6)
    assert g.clopper_pearson_superior(1, 46) > g.clopper_pearson_superior(0, 46)
    assert g.clopper_pearson_superior(0, 0) == 1.0


def test_veredicto_aprobada_rechazada_e_inconclusa(g):
    v = g.veredicto
    # Evidencia suficiente.
    assert v(mejora_pp=12, errores=0, propuestas=30, umbral_mejora_pp=10) == "aprobada"
    assert v(mejora_pp=8, errores=0, propuestas=30, umbral_mejora_pp=10) == "rechazada"     # mejora corta
    assert v(mejora_pp=20, errores=2, propuestas=90, umbral_mejora_pp=10) == "aprobada"     # 2,2 % y sup < 10 %
    assert v(mejora_pp=20, errores=4, propuestas=60, umbral_mejora_pp=10) in ("rechazada", "inconclusa")
    # Precedencia: con pocas propuestas manda la evidencia, también si la mejora es baja.
    assert v(mejora_pp=2, errores=0, propuestas=10, umbral_mejora_pp=10) == "inconclusa"
    assert v(mejora_pp=30, errores=0, propuestas=28, umbral_mejora_pp=15) == "inconclusa"


def test_veredicto_error_observado_por_encima_del_5_con_evidencia_es_rechazada(g):
    # 6 errores en 100: límite superior ≈ 11,6 % → sin evidencia; 6 en 200 (3 %): aprobable.
    assert g.veredicto(mejora_pp=20, errores=6, propuestas=100, umbral_mejora_pp=10) == "inconclusa"
    assert g.veredicto(mejora_pp=20, errores=6, propuestas=200, umbral_mejora_pp=10) == "aprobada"


# ── G12: informe solo con agregados ─────────────────────────────────────────────────────────────

def test_informe_solo_agregados(g):
    marca = "MARCADOR_G0B_INFORME"
    anotaciones, props = _escenario(g, n=30, aciertos=29, propuestas=29)
    anotaciones["c0"] = anot(g, caso="c0", edicion="gcd:0", fuentes_consultadas={f"{marca}_fuente": "respondio"})
    salida = g.informe(tarea="elegir_edicion", anotaciones=anotaciones, boton=_escenario(g, n=30, aciertos=10, propuestas=12)[1],
                       agente=props, umbral_mejora_pp=10, huellas={"foto": "a" * 64, "anotaciones": "b" * 64},
                       extra={"nombre": f"{marca} Serie 01.cbz", "ruta": f"/media/{marca}/x.cbz"})
    texto = json.dumps(salida, ensure_ascii=False)
    assert marca not in texto and "/media" not in texto and ".cbz" not in texto
    assert "c0" not in texto and "gcd:0" not in texto                          # ni casos ni ediciones
    assert salida["veredicto"] in ("aprobada", "rechazada", "inconclusa")
    assert salida["huellas"] == {"foto": "a" * 64, "anotaciones": "b" * 64}
