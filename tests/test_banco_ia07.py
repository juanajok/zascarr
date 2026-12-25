# ruff: noqa: E501, F811
"""BL-IA07: el banco sintético y su ejecutor (`scripts/medicion/banco_ia07.py`).

Especificación: `docs/design/especificacion-BL-IA07.md` §5.1 y §4 (P17–P22). Con dobles del proveedor
y de las fuentes: nada sale a la red ni a un proveedor real.
"""
from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path

import pytest

from tests.test_g0b_subordenes import _cargar
from tests.test_investigar_pendiente import _contexto, _Proveedor
from zascarr.services import investigar_pendiente as ip

RAIZ = Path(__file__).resolve().parents[1]
RUTA_BANCO = RAIZ / "scripts" / "medicion" / "banco_ia07.json"
TAREAS = ("elegir_edicion", "encontrar_edicion", "identificar_numero")


@pytest.fixture(scope="module")
def bn():
    _cargar("medir_ambiguedad_cola")
    _cargar("g0b")
    return _cargar("banco_ia07")


@pytest.fixture
def banco(bn):
    return bn.cargar_banco(RUTA_BANCO)


def _claves_posibles(caso):
    return ({c["edicion"] for c in caso["catalogo"]}
            | {f"{f['fuente']}:{f['id']}" for f in caso["fichas"]})


# ── P17 ──────────────────────────────────────────────────────────────────────────────────────────


def test_p17_el_banco_tiene_12_pares_24_entradas_y_esperadas_validas(banco):
    pares = banco["pares"]
    assert len(pares) == 12 and sum(len(p["entradas"]) for p in pares) == 24
    assert len({p["par"] for p in pares}) == 12
    casos = [e["caso"] for p in pares for e in p["entradas"]]
    assert len(set(casos)) == 24
    assert {p["tipo"] for p in pares} == {"cambia", "conserva"}
    assert [p["par"] for p in pares if p["tipo"] == "conserva"] == ["p11"]
    for p in pares:
        a, b = p["entradas"]
        assert len(p["entradas"]) == 2
        for e in (a, b):
            assert e["tarea"] in TAREAS
            esperada = e["esperada"]
            assert esperada["tipo"] in ("propuesta", "abstencion")
            if esperada["tipo"] == "propuesta":
                aceptables = esperada["edicion"] if isinstance(esperada["edicion"], list) else [esperada["edicion"]]
                assert set(aceptables) <= _claves_posibles(e)
        if p["tipo"] == "cambia":
            assert a["esperada"] != b["esperada"]
        else:
            assert a["esperada"] == b["esperada"]


def test_p17_el_banco_no_lleva_rutas_ni_datos_de_la_biblioteca():
    texto = RUTA_BANCO.read_text("utf-8")
    assert "/media/" not in texto and "/home/" not in texto and "WDElements" not in texto
    assert "inventados" in json.loads(texto)["nota"]


def test_p17_las_tareas_que_envian_numeros_son_las_que_los_necesitan(banco):
    for p in banco["pares"]:
        for e in p["entradas"]:
            if e["tarea"] != "identificar_numero":
                assert e["esperada"].get("numero") in (None, "")


# ── P18 ──────────────────────────────────────────────────────────────────────────────────────────


def _guardar(tmp_path, banco):
    ruta = tmp_path / "b.json"
    ruta.write_text(json.dumps(banco), "utf-8")
    return ruta


def test_p18_un_banco_mal_formado_se_rechaza(bn, banco, tmp_path):
    casos_malos = []
    uno = copy.deepcopy(banco)
    uno["pares"][0]["entradas"].pop()
    casos_malos.append(uno)
    dos = copy.deepcopy(banco)
    dos["pares"][0]["entradas"][0]["tarea"] = "otra"
    casos_malos.append(dos)
    tres = copy.deepcopy(banco)
    del tres["pares"][0]["entradas"][0]["esperada"]
    casos_malos.append(tres)
    cuatro = copy.deepcopy(banco)
    cuatro["pares"][0]["entradas"][0]["esperada"] = {"tipo": "propuesta", "edicion": "gcd:inexistente", "numero": None}
    casos_malos.append(cuatro)
    cinco = copy.deepcopy(banco)
    cinco["pares"][1]["entradas"][0]["caso"] = cinco["pares"][0]["entradas"][0]["caso"]
    casos_malos.append(cinco)
    seis = copy.deepcopy(banco)
    seis["pares"][0]["tipo"] = "otro"
    casos_malos.append(seis)
    for malo in casos_malos:
        with pytest.raises(bn.BancoNoValidoError):
            bn.cargar_banco(_guardar(tmp_path, malo))


# ── P19 ──────────────────────────────────────────────────────────────────────────────────────────


def _resultado(estado, edicion=None, numero=None):
    return ip.Resultado(edicion=edicion, numero=numero, estado=estado, motivo=None, evidencia={},
                        consultas=(), sin_comprobar=(), llamadas=1, coste_reservado=Decimal("0.01"),
                        texto_modelo=None, investigacion_id="i")


def test_p19_puntuar_propuestas_y_abstenciones(bn):
    propuesta = {"tipo": "propuesta", "edicion": ["gcd:600", "comic_vine:900"], "numero": None}
    assert bn.puntuar({"esperada": propuesta}, _resultado("propuesta", "gcd:600"))
    assert bn.puntuar({"esperada": propuesta}, _resultado("propuesta", "comic_vine:900"))
    assert not bn.puntuar({"esperada": propuesta}, _resultado("propuesta", "gcd:601"))
    assert not bn.puntuar({"esperada": propuesta}, _resultado("propuesta", "gcd:600", "3"))
    assert not bn.puntuar({"esperada": propuesta}, _resultado("abstencion"))
    con_numero = {"tipo": "propuesta", "edicion": "catalogo:CE2", "numero": "21"}
    assert bn.puntuar({"esperada": con_numero}, _resultado("propuesta", "catalogo:CE2", "21"))
    assert not bn.puntuar({"esperada": con_numero}, _resultado("propuesta", "catalogo:CE2", None))
    abstencion = {"tipo": "abstencion"}
    assert bn.puntuar({"esperada": abstencion}, _resultado("abstencion"))
    for estado in ("propuesta", "parcial", "no_disponible"):
        assert not bn.puntuar({"esperada": abstencion}, _resultado(estado, "gcd:1"))


# ── P20 ──────────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_p20_la_busqueda_simulada_devuelve_las_fichas_del_caso_de_la_fuente_pedida(bn, banco):
    caso = next(e for p in banco["pares"] for e in p["entradas"] if e["caso"] == "p10a")
    buscar = bn.fuente_simulada(caso)
    estado, fichas = await buscar("gcd", "lo que sea")
    assert estado == "ok" and [f.external_id for f in fichas] == ["600"] and fichas[0].fuente == "gcd"
    estado, fichas = await buscar("comic_vine", "otro texto")
    assert [f.external_id for f in fichas] == ["900"]
    assert await buscar("anilist", "x") == ("sin_resultados", [])


# ── P21 ──────────────────────────────────────────────────────────────────────────────────────────


def _creador():
    creados = []

    def crear():
        ctx = _contexto(llamar=_Proveedor())
        creados.append(ctx)
        return ctx
    crear.creados = creados
    return crear


async def _nada():
    return None


@pytest.mark.asyncio
async def test_p21_recorre_cada_entrada_con_todas_las_variantes_antes_de_pasar_a_la_siguiente(bn, banco):
    crear = _creador()
    r = await bn.evaluar_banco(banco, versiones=("4", "5a", "5b"), tope_eur=Decimal("100"),
                               crear_contexto=crear, recargar_ajustes=_nada, version_recorte="5a")
    assert len(crear.creados) == 24 * 3
    assert [c.version_prompt for c in crear.creados[:6]] == ["4", "5a", "5b", "4", "5a", "5b"]
    assert {c.version_recorte for c in crear.creados} == {"5a"}
    assert all(c.fuentes == bn.FUENTES_BANCO for c in crear.creados)
    assert r["incompleto"] is False and r["parada"] is None
    assert set(r["entradas"]) == {e["caso"] for p in banco["pares"] for e in p["entradas"]}
    una = r["entradas"]["p01a"]["5b"]
    assert {"acierto", "estado", "motivo", "llamadas", "coste_reservado", "diagnostico"} <= set(una)
    assert set(r["pares"]) == {p["par"] for p in banco["pares"]}
    for v in ("4", "5a", "5b"):
        assert r["variantes"][v]["aciertos_entradas"] == sum(1 for e in r["entradas"].values() if e[v]["acierto"])
        assert r["variantes"][v]["aciertos_pares"] == sum(1 for p in r["pares"].values() if p[v])
        assert {"llamadas", "cortes", "coste_reservado"} <= set(r["variantes"][v]["medidas"])
    assert Decimal(r["gasto"]) > 0
    assert set(r["comparables"]) | set(r["no_comparables"]) == set(r["entradas"])


@pytest.mark.asyncio
async def test_p21_un_par_acierta_solo_si_acierta_sus_dos_entradas(bn, banco):
    r = await bn.evaluar_banco(banco, versiones=("4",), tope_eur=Decimal("100"),
                               crear_contexto=_creador(), recargar_ajustes=_nada)
    for p in banco["pares"]:
        a, b = (r["entradas"][e["caso"]]["4"]["acierto"] for e in p["entradas"])
        assert r["pares"][p["par"]]["4"] is (a and b)


# ── P22 ──────────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_p22_al_alcanzar_el_tope_para_guarda_lo_hecho_y_marca_incompleta(bn, banco):
    r = await bn.evaluar_banco(banco, versiones=("4", "5a"), tope_eur=Decimal("0.0001"),
                               crear_contexto=_creador(), recargar_ajustes=_nada)
    assert r["incompleto"] is True and r["parada"] == "tope_ejecucion"
    assert len(r["entradas"]) < 24


@pytest.mark.asyncio
async def test_p22_una_version_desconocida_falla_antes_de_llamar_a_nadie(bn, banco):
    crear = _creador()
    with pytest.raises(ValueError):
        await bn.evaluar_banco(banco, versiones=("4", "9"), tope_eur=Decimal("1"),
                               crear_contexto=crear, recargar_ajustes=_nada)
    assert crear.creados == []


def test_p22_la_orden_exige_tope_y_rechaza_versiones_desconocidas(bn, capsys):
    assert bn.main(["--banco", str(RUTA_BANCO), "--prompts", "4,5a,5b", "--salida", "x.json"]) == 64
    assert "tope" in capsys.readouterr().err.lower()
    assert bn.main(["--banco", str(RUTA_BANCO), "--prompts", "4,9", "--tope-eur", "1", "--salida", "x.json"]) == 64


# ── P23, P24, P25 (corrección tras E-A) ──────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_p23_ninguna_entrada_la_resuelve_el_motor_local_sin_llamar_al_modelo(bn, banco):
    r = await bn.evaluar_banco(banco, versiones=("4",), tope_eur=Decimal("100"),
                               crear_contexto=_creador(), recargar_ajustes=_nada)
    sin_modelo = [c for c, v in r["entradas"].items() if v["4"]["llamadas"] == 0]
    assert sin_modelo == []


def test_p23_las_fichas_del_banco_solo_usan_tipos_que_llegan_al_modelo(banco):
    for p in banco["pares"]:
        for e in p["entradas"]:
            for f in e["fichas"]:
                assert f.get("tipo") in (None, "coleccion", "saga", "otro")


@pytest.mark.asyncio
async def test_p24_cada_resultado_guarda_lo_que_decidio_el_modelo(bn, banco):
    r = await bn.evaluar_banco(banco, versiones=("4", "5b"), tope_eur=Decimal("100"),
                               crear_contexto=_creador(), recargar_ajustes=_nada)
    for caso, por_version in r["entradas"].items():
        for v, x in por_version.items():
            assert {"edicion", "numero", "explicacion", "consultas_modelo"} <= set(x), (caso, v)
            assert isinstance(x["consultas_modelo"], list)
            assert x["explicacion"] == "nada"           # el doble del proveedor abstiene con esta frase
    texto = json.dumps(r)
    assert "/media/" not in texto and "r1" not in {x["edicion"] for pv in r["entradas"].values() for x in pv.values()}


def test_p25_las_filas_de_explicaciones_son_una_por_entrada_y_variante_y_sin_respaldo_anotado(bn, tmp_path):
    resultado = {"entradas": {"p01a": {"4": {"acierto": True, "edicion": "catalogo:CE2", "numero": "21",
                                             "explicacion": "pista", "consultas_modelo": []},
                                       "5a": {"acierto": False, "edicion": None, "numero": None,
                                              "explicacion": "falta un dato", "consultas_modelo": ["q"]}}}}
    filas = bn.filas_explicaciones(resultado)
    assert [f["variante"] for f in filas] == ["4", "5a"]
    assert set(filas[0]) == {"caso", "variante", "acierto", "edicion", "numero", "explicacion", "respaldada"}
    assert all(f["respaldada"] == "" for f in filas)
    ruta = tmp_path / "e.csv"
    bn.escribir_explicaciones(resultado, ruta)
    assert oct(ruta.stat().st_mode & 0o777) == "0o600"
    assert ruta.read_text("utf-8").splitlines()[0] == "caso,variante,acierto,edicion,numero,explicacion,respaldada"


def test_p25_la_orden_acepta_explicaciones(bn):
    args = bn._analizador().parse_args(["--banco", "b.json", "--salida", "s.json", "--explicaciones", "e.csv"])
    assert args.explicaciones == "e.csv"
