# ruff: noqa: E501, F811
"""BL-IA07: el ejecutor de E-B (`scripts/medicion/eb_ia07.py`).

Especificación: `docs/design/especificacion-BL-IA07.md` §5.6 (P32–P38). Con dobles del proveedor y de las
fuentes: nada sale a la red ni a un proveedor real, y no se gasta nada.
"""
from __future__ import annotations

import json
from decimal import Decimal

import pytest

from tests.test_g0b_subordenes import _cargar
from tests.test_investigar_pendiente import _contexto, _ficha, _Fuentes, _Proveedor

VERSIONES = ("4", "5a.1")


@pytest.fixture(scope="module")
def eb():
    _cargar("medir_ambiguedad_cola")
    _cargar("g0b")
    return _cargar("eb_ia07")


@pytest.fixture(scope="module")
def g():
    _cargar("medir_ambiguedad_cola")
    return _cargar("g0b")


def _foto(titulo, numero="5"):
    return {"nombre": f"{titulo} {numero}.cbz", "carpeta": None, "titulo": titulo,
            "numero_nombre": numero, "anio": None, "volumen": None, "catalogo": []}


def _fotos(*titulos):
    return {f"c{i}": _foto(t) for i, t in enumerate(titulos, 1)}


def _fuentes_con_dos_fichas():
    """Cada título devuelve dos fichas homónimas: el motor no decide solo y llama al modelo."""
    class F(_Fuentes):
        async def __call__(self, fuente, texto):
            self.llamadas.append((fuente, texto))
            return "ok", [_ficha(fuente, 100, texto, 2010, editorial="Nova"),
                          _ficha(fuente, 200, texto, 2010, editorial="Brío")]
    return F()


def _creador(proveedor=None):
    proveedor = proveedor or _Proveedor()

    def crear():
        return _contexto(fuentes=("comic_vine",), llamar=proveedor)
    crear.proveedor = proveedor
    return crear


async def _nada():
    return None


async def _correr(eb, fotos, *, tope="100", crear=None, buscar=None, versiones=VERSIONES):
    crear = crear or _creador()
    buscar = buscar or _fuentes_con_dos_fichas()
    r = await eb.correr_eb(fotos, versiones=versiones, tope_eur=Decimal(tope), crear_contexto=crear,
                           recargar_ajustes=_nada, buscar=buscar, version_recorte="5a.1")
    return r, crear, buscar


# ── P32: memoria de búsquedas ────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_p32_la_segunda_variante_recibe_lo_mismo_sin_llamar_a_la_fuente(eb):
    fuentes = _Fuentes(respuestas={("gcd", "x"): ("ok", [_ficha("gcd", 1, "X", 2001)])})
    mem = eb.MemoriaBusquedas()
    primera = await mem.envolver(fuentes, "c1", "4")("gcd", "x")
    segunda = await mem.envolver(fuentes, "c1", "5a.1")("gcd", "x")
    assert primera == segunda
    assert fuentes.llamadas == [("gcd", "x")] and mem.reales == 1
    await mem.envolver(fuentes, "c2", "4")("gcd", "x")           # otro caso: no se comparte
    assert len(fuentes.llamadas) == 2


@pytest.mark.asyncio
async def test_p32_un_fallo_de_la_fuente_tambien_se_repite_a_la_segunda_variante(eb):
    fuentes = _Fuentes(respuestas={"gcd": TimeoutError("lenta")})
    mem = eb.MemoriaBusquedas()
    for variante in ("4", "5a.1"):
        with pytest.raises(TimeoutError):
            await mem.envolver(fuentes, "c1", variante)("gcd", "x")
    assert fuentes.llamadas == [("gcd", "x")]


@pytest.mark.asyncio
async def test_p32_las_busquedas_que_pide_una_sola_variante_quedan_como_no_congeladas(eb):
    fuentes = _Fuentes()
    mem = eb.MemoriaBusquedas()
    a, b = mem.envolver(fuentes, "c1", "4"), mem.envolver(fuentes, "c1", "5a.1")
    await a("gcd", "comun"), await b("gcd", "comun")
    await a("gcd", "solo 4"), await b("comic_vine", "solo 5a.1")
    assert mem.no_congeladas("c1") == {"4": [["gcd", "solo 4"]], "5a.1": [["comic_vine", "solo 5a.1"]]}


# ── P33: misma información en la primera llamada ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_p33_las_dos_variantes_tienen_la_misma_huella_en_la_primera_llamada(eb):
    fotos = _fotos("Capitán Aurora", "Torre de Cobre")
    r, _, buscar = await _correr(eb, fotos)
    for caso in fotos:
        h4, h5 = (r["ejecuciones"][caso][v]["huella_primera"] for v in VERSIONES)
        assert h4 and h4 == h5
        assert r["comparabilidad"][caso] == "misma_informacion"
    # Cada búsqueda llegó a la fuente una sola vez, aunque la hicieron las dos variantes.
    assert len(buscar.llamadas) == len(set(buscar.llamadas))


# ── P34: alternancia ─────────────────────────────────────────────────────────────────────────────


def test_p34_el_orden_alterna_por_caso(eb):
    assert eb.orden_variantes(0, VERSIONES) == ("4", "5a.1")
    assert eb.orden_variantes(1, VERSIONES) == ("5a.1", "4")
    assert eb.orden_variantes(2, VERSIONES) == ("4", "5a.1")


@pytest.mark.asyncio
async def test_p34_cada_caso_corre_las_dos_antes_de_pasar_al_siguiente(eb):
    r, _, _ = await _correr(eb, _fotos("Uno", "Dos", "Tres"))
    assert r["secuencia"] == [["c1", "4"], ["c1", "5a.1"], ["c2", "5a.1"], ["c2", "4"],
                              ["c3", "4"], ["c3", "5a.1"]]
    assert [r["ejecuciones"]["c2"][v]["orden"] for v in VERSIONES] == [2, 1]


@pytest.mark.asyncio
async def test_p34_una_version_desconocida_falla_antes_de_llamar_a_nadie(eb):
    crear = _creador()
    with pytest.raises(ValueError):
        await _correr(eb, _fotos("Uno"), crear=crear, versiones=("4", "5a.2"))
    assert crear.proveedor.cuerpos == []


# ── P35: qué guarda y el tope por llamada ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_p35_cada_ejecucion_guarda_lo_previsto_y_ninguna_ruta(eb):
    r, _, _ = await _correr(eb, _fotos("Uno"))
    x = r["ejecuciones"]["c1"]["4"]
    assert {"estado", "motivo", "llamadas", "coste_reservado", "edicion", "numero", "explicacion",
            "consultas_modelo", "fichas_vistas", "huella_primera", "diagnostico", "orden"} <= set(x)
    assert set(next(iter(x["fichas_vistas"].values()))) == {"titulo", "anio", "editorial"}
    assert x["explicacion"] == "nada"
    texto = json.dumps(r)
    assert "/media/" not in texto and "/home/" not in texto


@pytest.mark.asyncio
async def test_p35_la_llamada_que_no_cabe_se_rechaza_antes_de_consumirla(eb):
    r, crear, _ = await _correr(eb, _fotos("Uno"))
    una = Decimal(r["ejecuciones"]["c1"]["4"]["coste_reservado"])
    llamadas_completas = len(crear.proveedor.cuerpos)
    assert llamadas_completas >= 2 and una > 0

    # Cabe la reserva de la primera ejecución (V4); tras ajustar queda solo el gasto real, y la reserva de la
    # segunda (5a.1, un mensaje de sistema más largo) ya no cabe en lo que queda del tope.
    tope = una
    r2, crear2, _ = await _correr(eb, _fotos("Uno"), tope=str(tope))
    assert r2["incompleto"] is True and r2["parada"] == "tope_ejecucion"
    assert Decimal(r2["gasto"]) <= tope
    assert len(crear2.proveedor.cuerpos) == 1  # la llamada de la segunda variante no llegó al proveedor
    assert r2["ejecuciones"] == {}             # el caso a medias no se publica


@pytest.mark.asyncio
async def test_p35_con_un_tope_menor_que_la_primera_reserva_no_se_llama_a_nadie(eb):
    r, crear, _ = await _correr(eb, _fotos("Uno"), tope="0.0001")
    assert r["incompleto"] is True and crear.proveedor.cuerpos == []


def test_p35_la_orden_pide_tope_y_versiones_conocidas_y_exporta_explicaciones(eb, tmp_path, capsys):
    base = ["ejecutar", "--expediente", "e.json", "--anotacion", "a.csv", "--salida", "s.json"]
    assert eb.main(base) == eb.CODIGO_SIN_ACCION                                   # sin --tope-eur
    assert eb.main([*base, "--tope-eur", "1", "--prompts", "4,5a.2"]) == eb.CODIGO_SIN_ACCION
    resultado = {"ejecuciones": {"c1": {"4": {"estado": "propuesta", "edicion": "gcd:1", "numero": None,
                                              "explicacion": "texto", "acierto": True}}}}
    ruta = tmp_path / "e.csv"
    eb.escribir_explicaciones(resultado, ruta)
    assert oct(ruta.stat().st_mode & 0o777) == "0o600"
    assert ruta.read_text("utf-8").splitlines()[0] == "caso,variante,acierto,edicion,numero,explicacion,respaldada"


# ── P36: informe, métricas históricas, regresiones y mejoras ─────────────────────────────────────


def _ej(estado="propuesta", motivo=None, edicion=None, *, llamadas=1, huella="h", consultas=(), fichas=None,
        orden=1, explicacion="x"):
    return {"estado": estado, "motivo": motivo, "edicion": edicion, "numero": None, "explicacion": explicacion,
            "llamadas": llamadas, "coste_reservado": "0.0100", "consultas_modelo": list(consultas),
            "fichas_vistas": fichas or {}, "huella_primera": huella if llamadas else None, "orden": orden,
            "diagnostico": [{"motivo_fin": "stop", "tokens_razonamiento": 500, "duracion_ms": 2000}] * llamadas}


def _anot(g, **edicion_por_caso):
    return {c: g.Anotacion(caso=c, edicion=e) for c, e in edicion_por_caso.items()}


def _resultado(ejecuciones, no_congeladas=None):
    return {"versiones": list(VERSIONES), "incompleto": False, "parada": None, "gasto": "0.1",
            "ejecuciones": ejecuciones, "no_congeladas": no_congeladas or {}}


def test_p36_metricas_historicas_regresiones_y_mejoras_frente_a_v4(eb, g):
    anot = _anot(g, c1="gcd:1", c2="gcd:2", c3="gcd:3", c4="gcd:4")
    ejec = {
        "c1": {"4": _ej(edicion="gcd:1"), "5a.1": _ej(edicion="gcd:1")},
        "c2": {"4": _ej(edicion="gcd:2"), "5a.1": _ej("abstencion", "modelo_se_abstiene")},
        "c3": {"4": _ej("abstencion", "salida_cortada"), "5a.1": _ej(edicion="gcd:3")},
        "c4": {"4": _ej(edicion="gcd:4"), "5a.1": _ej(edicion="gcd:9")},
    }
    inf = eb.informe_eb(_resultado(ejec), anot)
    v4, v5 = inf["variantes"]["4"], inf["variantes"]["5a.1"]
    assert (v4["historico"]["aciertos"], v4["historico"]["errores"], v4["historico"]["abstenciones"]) == (3, 0, 1)
    assert (v5["historico"]["aciertos"], v5["historico"]["errores"], v5["historico"]["abstenciones"]) == (2, 1, 1)
    assert v4["cortes"] == 1 and v5["cortes"] == 0
    assert inf["regresiones"] == ["c2", "c4"] and inf["mejoras"] == ["c3"]
    assert inf["errores_anadidos"] == ["c4"]
    assert inf["cumple_criterio_de_regresion"] is False


def test_p36_sin_regresiones_el_criterio_se_cumple_y_las_no_congeladas_se_informan(eb, g):
    anot = _anot(g, c1="gcd:1")
    ejec = {"c1": {"4": _ej(edicion="gcd:1"), "5a.1": _ej(edicion="gcd:1")}}
    inf = eb.informe_eb(_resultado(ejec, {"c1": {"4": [], "5a.1": [["gcd", "otra"]]}}), anot)
    assert inf["regresiones"] == [] and inf["cumple_criterio_de_regresion"] is True
    assert inf["consultas_no_congeladas"] == {"c1": {"4": [], "5a.1": [["gcd", "otra"]]}}


# ── P37: cuatro clases de comparabilidad ─────────────────────────────────────────────────────────


def test_p37_clasifica_cada_caso_en_una_sola_clase(eb, g):
    anot = _anot(g, c1="gcd:1", c2="gcd:2", c3="gcd:3", c4="gcd:4", c5="gcd:5")
    ejec = {
        "c1": {"4": _ej(llamadas=0, edicion="gcd:1"), "5a.1": _ej(llamadas=0, edicion="gcd:1")},
        "c2": {"4": _ej(huella="a"), "5a.1": _ej(huella="b")},
        "c3": {"4": _ej(consultas=["q1"], fichas={"gcd:9": {}}), "5a.1": _ej(consultas=["q2"], fichas={"gcd:3": {}})},
        "c4": {"4": _ej(consultas=["q"]), "5a.1": _ej(consultas=["q"])},
        "c5": {"4": _ej(llamadas=0), "5a.1": _ej()},
    }
    inf = eb.informe_eb(_resultado(ejec), anot)
    assert inf["comparabilidad"] == {"c1": "sin_modelo", "c2": "no_comparable", "c3": "investigaciones_distintas",
                                     "c4": "misma_informacion", "c5": "no_comparable"}
    assert inf["conteo_comparabilidad"] == {"sin_modelo": 1, "no_comparable": 2,
                                            "investigaciones_distintas": 1, "misma_informacion": 1}
    # En las investigaciones distintas se ve quién llegó a tener la edición anotada entre las fichas.
    assert inf["esperada_vista"]["c3"] == {"4": False, "5a.1": True}


def test_p37_un_error_tecnico_antes_de_la_primera_llamada_es_no_comparable(eb, g):
    anot = _anot(g, c1="gcd:1")
    ejec = {"c1": {"4": _ej("parcial", "proveedor_no_responde", llamadas=0), "5a.1": _ej(llamadas=0)}}
    assert eb.informe_eb(_resultado(ejec), anot)["comparabilidad"]["c1"] == "no_comparable"


def test_p37_las_regresiones_estrictas_se_calculan_sobre_misma_informacion(eb, g):
    anot = _anot(g, c1="gcd:1", c2="gcd:2")
    ejec = {
        "c1": {"4": _ej(edicion="gcd:1", consultas=["a"]), "5a.1": _ej("abstencion", "modelo_se_abstiene", consultas=["a"])},
        "c2": {"4": _ej(edicion="gcd:2", consultas=["a"]), "5a.1": _ej("abstencion", "modelo_se_abstiene", consultas=["b"])},
    }
    inf = eb.informe_eb(_resultado(ejec), anot)
    assert inf["regresiones_estrictas"] == ["c1"] and inf["regresiones"] == ["c1", "c2"]


# ── P38: clasificación de seis resultados con M1 ─────────────────────────────────────────────────


@pytest.mark.parametrize("estado, motivo, edicion, respaldada, esperado", [
    ("propuesta", None, "gcd:1", None, "acierto_sin_anotar"),
    ("propuesta", None, "gcd:1", "si", "acierto_fundamentado"),
    ("propuesta", None, "gcd:1", "parcial", "acierto_parcialmente_fundamentado"),
    ("propuesta", None, "gcd:1", "no", "acierto_sin_respaldo"),
    ("propuesta", None, "gcd:9", "si", "error_bibliografico"),
    ("abstencion", "modelo_se_abstiene", None, None, "abstencion_sin_anotar"),
    ("abstencion", "modelo_se_abstiene", None, "si", "abstencion_justificada"),
    ("abstencion", "modelo_se_abstiene", None, "parcial", "abstencion_no_justificada"),
    ("abstencion", "presupuesto_agotado", None, "si", "abstencion_justificada"),
    ("abstencion", "salida_cortada", None, "si", "error_tecnico"),
    ("abstencion", "salida_no_valida", None, None, "error_tecnico"),
    ("parcial", "proveedor_no_responde", None, None, "error_tecnico"),
    ("no_disponible", "ia_apagada", None, None, "error_tecnico"),
])
def test_p38_clasifica_el_resultado(eb, g, estado, motivo, edicion, respaldada, esperado):
    anot = g.Anotacion(caso="c1", edicion="gcd:1")
    assert eb.clasificar_resultado(_ej(estado, motivo, edicion), anot, respaldada) == esperado


def test_p38_una_edicion_indeterminable_no_puntua_ni_como_acierto_ni_como_error(eb, g):
    anot = g.Anotacion(caso="c1", edicion="indeterminable")
    assert eb.clasificar_resultado(_ej(edicion="gcd:1"), anot, "si") == "sin_clasificar_indeterminable"


def test_p38_el_informe_cuenta_las_seis_clases_con_la_anotacion_de_m1(eb, g):
    anot = _anot(g, c1="gcd:1", c2="gcd:2", c3="gcd:3")
    ejec = {
        "c1": {"4": _ej(edicion="gcd:1"), "5a.1": _ej(edicion="gcd:1")},
        "c2": {"4": _ej(edicion="gcd:9"), "5a.1": _ej("abstencion", "modelo_se_abstiene")},
        "c3": {"4": _ej("abstencion", "salida_cortada"), "5a.1": _ej(edicion="gcd:3")},
    }
    m1 = {("c1", "4"): "si", ("c1", "5a.1"): "no", ("c2", "5a.1"): "si", ("c3", "5a.1"): "parcial"}
    inf = eb.informe_eb(_resultado(ejec), anot, anotadas=m1)
    assert inf["variantes"]["4"]["clasificacion"] == {"acierto_fundamentado": 1, "error_bibliografico": 1, "error_tecnico": 1}
    assert inf["variantes"]["5a.1"]["clasificacion"] == {"acierto_sin_respaldo": 1, "abstencion_justificada": 1,
                                                        "acierto_parcialmente_fundamentado": 1}
    sin = eb.informe_eb(_resultado(ejec), anot)
    assert sin["variantes"]["4"]["clasificacion"]["acierto_sin_anotar"] == 1
