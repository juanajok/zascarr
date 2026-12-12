# ruff: noqa: E501, F811
"""BL-IA07: la herramienta de medición con variantes del prompt y el diagnóstico por llamada.

Especificación: `docs/design/especificacion-BL-IA07.md` §3.6 y §4 (P9, P10, P15, P16). Con dobles del
proveedor y de las fuentes: nada sale a la red ni a un proveedor real.
"""
from __future__ import annotations

import json
from decimal import Decimal

import pytest

from tests.test_g0b_agente import (  # noqa: F401  (fixture `g`)
    PROPUESTA,
    _creador,
    _expediente_sellado,
    _nada,
    g,
)
from tests.test_investigar_pendiente import _ajustes, _contexto, _entrada, _Proveedor
from zascarr.services import ia_mensaje
from zascarr.services import investigar_pendiente as ip
from zascarr.services.ia_proveedor import RespuestaModelo

CAMPOS_DIAGNOSTICO = {"motivo_fin", "tokens_razonamiento", "tokens_salida", "duracion_ms",
                      "huella_datos", "n_fichas", "n_numeros", "recortado"}


def _respuesta(salida, **kw):
    base = dict(motivo_fin="stop", tokens_razonamiento=1200, duracion_ms=18000)
    return RespuestaModelo(json.dumps(salida), 100, 1300, **(base | kw))


# ── P15 ──────────────────────────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_p15_el_resultado_trae_un_diagnostico_por_llamada_y_sin_contenido():
    consulta = {"tipo": "consultas", "consultas": ["Spirou 1990 Dupuis"]}
    proveedor = _Proveedor(_respuesta(consulta, tokens_razonamiento=700, duracion_ms=9000),
                           _respuesta(PROPUESTA | {"edicion": "r1"}, tokens_razonamiento=2100, duracion_ms=21000))
    r = await ip.investigar(_entrada(tarea="elegir_edicion"), contexto=_contexto(llamar=proveedor))
    assert r.llamadas == 2 == len(r.diagnostico)
    for d, (razonamiento, ms) in zip(r.diagnostico, ((700, 9000), (2100, 21000)), strict=True):
        assert set(d) == CAMPOS_DIAGNOSTICO
        assert (d["tokens_razonamiento"], d["duracion_ms"], d["motivo_fin"]) == (razonamiento, ms, "stop")
        assert isinstance(d["huella_datos"], str) and len(d["huella_datos"]) == 64
        assert all(isinstance(v, (int, str, bool, type(None))) for v in d.values())
    texto = json.dumps(r.diagnostico, ensure_ascii=False)
    assert "Spirou" not in texto and "explicacion" not in texto and "r1" not in texto


@pytest.mark.asyncio
async def test_p15_sin_llamadas_el_diagnostico_va_vacio():
    r = await ip.investigar(_entrada(), contexto=_contexto(ajustes=_ajustes(ia_enabled=False)))
    assert r.diagnostico == ()


@pytest.mark.asyncio
async def test_p15_una_salida_cortada_queda_en_el_diagnostico_con_su_motivo():
    corte = RespuestaModelo("", 100, 8000, motivo_fin="length", tokens_razonamiento=8000, duracion_ms=32000,
                            caracteres_contenido=0)
    r = await ip.investigar(_entrada(tarea="elegir_edicion"), contexto=_contexto(llamar=_Proveedor(corte)))
    assert r.motivo == "salida_cortada"
    assert [(d["motivo_fin"], d["tokens_razonamiento"], d["duracion_ms"]) for d in r.diagnostico] == [("length", 8000, 32000)]


# ── la versión del prompt llega al cuerpo ────────────────────────────────────────────────────────


@pytest.mark.asyncio
@pytest.mark.parametrize("version", [None, "4", "5a", "5b"])
async def test_p5_p9_el_contexto_decide_la_version_del_mensaje_de_sistema(version):
    proveedor = _Proveedor(PROPUESTA)
    contexto = _contexto(llamar=proveedor)
    if version is not None:
        contexto.version_prompt = version
    await ip.investigar(_entrada(tarea="elegir_edicion"), contexto=contexto)
    sistema = json.loads(proveedor.cuerpos[0])["messages"][0]["content"]
    esperado = (ia_mensaje.PROMPT_SISTEMA if version in (None, "4")
                else ia_mensaje.prompt_sistema(version, "elegir_edicion"))
    assert sistema == esperado


# ── P9 ───────────────────────────────────────────────────────────────────────────────────────────


def test_p9_la_orden_evaluar_acepta_prompt_4_5a_5b_y_rechaza_otros(g):
    analizador = g._analizador()
    base = ["evaluar", "--expediente", "e.json", "--tarea", "elegir_edicion", "--estrategia", "agente",
            "--tope-eur", "1"]
    assert analizador.parse_args(base).prompt == "4"
    for version in ("4", "5a", "5b"):
        assert analizador.parse_args([*base, "--prompt", version]).prompt == version
    with pytest.raises(SystemExit):
        analizador.parse_args([*base, "--prompt", "6"])
    assert analizador.parse_args([*base, "--prompt", "4", "--recorte-como", "5a"]).recorte_como == "5a"
    with pytest.raises(SystemExit):
        analizador.parse_args([*base, "--recorte-como", "7"])


@pytest.mark.asyncio
async def test_p9_el_expediente_guarda_la_version_usada_y_el_diagnostico_de_cada_caso(g, tmp_path):
    exp = _expediente_sellado(g, tmp_path, n=2)
    crear = _creador(fuentes=("gcd", "comic_vine"),
                     llamar=_Proveedor(_respuesta(PROPUESTA), _respuesta(PROPUESTA)))
    nuevo = await g.evaluar_agente(exp, "elegir_edicion", tope_eur=Decimal("1"), crear_contexto=crear,
                                   recargar_ajustes=_nada, version_prompt="5b", version_recorte="5a")
    t = nuevo["tareas"]["elegir_edicion"]
    assert (t["version_prompt"], t["version_recorte"]) == ("5b", "5a")
    assert all(c.get("diagnostico") and set(c["diagnostico"][0]) == CAMPOS_DIAGNOSTICO for c in t["casos_agente"])
    assert all(ctx.version_prompt == "5b" and ctx.version_recorte == "5a" for ctx in crear.creados)


@pytest.mark.asyncio
async def test_p9_una_version_desconocida_no_llama_a_nadie(g, tmp_path):
    exp = _expediente_sellado(g, tmp_path, n=1)
    proveedor = _Proveedor(PROPUESTA)
    with pytest.raises(ValueError):
        await g.evaluar_agente(exp, "elegir_edicion", tope_eur=Decimal("1"),
                               crear_contexto=_creador(fuentes=("gcd",), llamar=proveedor),
                               recargar_ajustes=_nada, version_prompt="6")
    assert proveedor.cuerpos == []


# ── P10 ──────────────────────────────────────────────────────────────────────────────────────────


def _caso(motivo, *diagnosticos, coste="0.0119"):
    return {"caso": "x", "llamadas": len(diagnosticos), "coste_reservado": coste, "motivo": motivo,
            "diagnostico": [dict(dict.fromkeys(CAMPOS_DIAGNOSTICO), **d) for d in diagnosticos]}


def test_p10_las_medidas_de_un_prompt_se_calculan_sin_leer_contenido(g):
    casos = [
        _caso(None, {"motivo_fin": "stop", "tokens_razonamiento": 4000, "duracion_ms": 16000}),
        _caso("salida_cortada", {"motivo_fin": "length", "tokens_razonamiento": 8000, "duracion_ms": 32000}),
        _caso(None, {"motivo_fin": "stop", "tokens_razonamiento": 6000, "duracion_ms": 41000},
              {"motivo_fin": "stop", "tokens_razonamiento": 2000, "duracion_ms": 12000}, coste="0.0238"),
        _caso("proveedor_no_responde", {"motivo_fin": None, "tokens_razonamiento": None, "duracion_ms": 45000}),
    ]
    medidas = g.medidas_prompt(casos, aciertos=2)
    assert medidas["casos"] == 4 and medidas["llamadas"] == 5
    assert medidas["cortes"] == 1 and medidas["plazo"] == 1
    assert (medidas["razonamiento_mediana"], medidas["razonamiento_max"]) == (4000, 8000)
    assert (medidas["latencia_mediana_ms"], medidas["latencia_max_ms"]) == (32000, 45000)
    assert medidas["lentas_40s"] == 2
    assert Decimal(medidas["coste_reservado"]) == Decimal("0.0119") * 3 + Decimal("0.0238")
    assert Decimal(medidas["coste_por_acierto"]) == Decimal(medidas["coste_reservado"]) / 2
    assert "x" not in medidas and not any(isinstance(v, (list, dict)) for v in medidas.values())


def test_p10_sin_aciertos_el_coste_por_acierto_es_sin_dato_y_sin_diagnostico_no_falla(g):
    medidas = g.medidas_prompt([_caso(None, {"duracion_ms": 1000, "tokens_razonamiento": 10})], aciertos=0)
    assert medidas["coste_por_acierto"] is None
    vacias = g.medidas_prompt([{"caso": "x", "llamadas": 0, "coste_reservado": "0", "motivo": "ia_apagada"}], aciertos=0)
    assert vacias["llamadas"] == 0 and vacias["razonamiento_mediana"] is None and vacias["latencia_max_ms"] is None


@pytest.mark.asyncio
async def test_p10_el_informe_publica_la_version_y_las_medidas(g, tmp_path):
    exp = _expediente_sellado(g, tmp_path, n=2)
    t = exp["tareas"]["elegir_edicion"]
    t["propuestas"]["boton"] = {c: {"edicion": None, "numero": None, "motivo": None} for c in t["muestra"]}
    t["huella_propuestas"]["boton"] = g.huella_de(t["propuestas"]["boton"])
    nuevo = await g.evaluar_agente(exp, "elegir_edicion", tope_eur=Decimal("1"),
                                   crear_contexto=_creador(fuentes=("gcd", "comic_vine"),
                                                           llamar=_Proveedor(_respuesta(PROPUESTA), _respuesta(PROPUESTA))),
                                   recargar_ajustes=_nada, version_prompt="5a")
    salida = g.informe_tarea(nuevo, "elegir_edicion", tmp_path / "a.csv")
    assert salida["prompt"]["version"] == "5a"
    assert salida["prompt"]["medidas"]["llamadas"] == 2 and salida["prompt"]["medidas"]["cortes"] == 0
    assert "x000" not in str(salida["prompt"])


# ── P16 ──────────────────────────────────────────────────────────────────────────────────────────


def _con_huella(caso, huella):
    return {"caso": caso, "llamadas": 1, "coste_reservado": "0.0119", "motivo": None,
            "diagnostico": [{"huella_datos": huella}]}


def test_p16_los_casos_con_huellas_distintas_entre_variantes_no_son_comparables(g):
    por_version = {
        "4": [_con_huella("a", "h1"), _con_huella("b", "h2"), _con_huella("c", "h3")],
        "5a": [_con_huella("a", "h1"), _con_huella("b", "OTRA"), _con_huella("c", "h3")],
        "5b": [_con_huella("a", "h1"), _con_huella("b", "h2"), _con_huella("c", "h3")],
    }
    comparables, no_comparables = g.comparables(por_version)
    assert comparables == {"a", "c"} and no_comparables == {"b"}


def test_p16_un_caso_que_una_variante_no_hizo_no_es_comparable_y_sin_diagnostico_tampoco(g):
    por_version = {"4": [_con_huella("a", "h1"), _con_huella("b", "h2")],
                   "5a": [_con_huella("a", "h1")],
                   "5b": [_con_huella("a", "h1"), {"caso": "b", "llamadas": 0, "coste_reservado": "0", "motivo": "ia_apagada"}]}
    comparables, no_comparables = g.comparables(por_version)
    assert comparables == {"a"} and no_comparables == {"b"}
