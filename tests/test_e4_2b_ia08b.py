# ruff: noqa: E501
"""BL-IA08b, E4-2b: ejecutor del piloto 2 (especificación `docs/design/especificacion-E4-2b-ejecutor.md`, X1–X20).

Sin red: los saltos HTTP se simulan en `_enviar`.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import stat
import sys
from pathlib import Path

import httpx
import pytest

RUTA = Path(__file__).resolve().parent.parent / "scripts" / "medicion" / "e4_2b_ia08b.py"
spec = importlib.util.spec_from_file_location("e4_2b_ia08b", RUTA)
e4b = importlib.util.module_from_spec(spec)
sys.modules["e4_2b_ia08b"] = e4b
spec.loader.exec_module(e4b)

PLAN = {"comic_vine": [1, 2, 3, 4, 5], "tebeosfera": [f"c{i}_2000" for i in range(12)],
        "reanalizar_sin_red": ["x_1", "y_2", "z_3"], "paginas_extra_comic_vine": {"1": 1, "2": 1, "3": 1, "4": 1}}


def pag(ids, numeros=None):
    return [{"id": i, "issue_number": str(n)} for i, n in zip(ids, numeros or ids, strict=True)]


def hechos(**kw):
    base = {"literales": [], "formas_dudosas": [], "clases_no_ordinarias": [], "cantidad_declarada": None, "cierre": None,
            "extremos_coinciden": None, "recuento_coincide": None}
    return {**base, **kw}


# X1
def test_el_tope_maximo_es_60_y_un_plan_mayor_se_rechaza_antes_de_enviar(tmp_path):
    with pytest.raises(ValueError, match="60"):
        e4b.comprobar_plan(PLAN, tope=61)
    grande = {"comic_vine": list(range(1, 40))}
    with pytest.raises(ValueError, match="tope"):
        e4b.comprobar_plan(grande, tope=60)
    objetivos = tmp_path / "o.json"
    objetivos.write_text(json.dumps({"comic_vine": [1]}), encoding="utf-8")
    assert e4b.main(["--objetivos", str(objetivos), "--salida", str(tmp_path / "s"), "--tope", "500",
                     "--aprobado-sha256", "0" * 64]) == e4b.CODIGO_SIN_ACCION


# X2
def test_el_plan_aprobado_cuenta_26_peticiones():
    assert e4b.peticiones_previstas(PLAN) == 26         # 12 + 5·2 + 4 páginas extra; el reanálisis no cuenta


# X20
def test_las_paginas_extra_solo_valen_para_ids_del_plan_y_son_de_0_a_2():
    for malo in ({"comic_vine": [1], "paginas_extra_comic_vine": {"9": 1}}, {"comic_vine": [1], "paginas_extra_comic_vine": {"1": 3}},
                 {"comic_vine": [1], "paginas_extra_comic_vine": {"1": -1}}, {"comic_vine": [1], "paginas_extra_comic_vine": {"1": True}},
                 {"comic_vine": [1], "reanalizar_sin_red": ["../x"]}, {"comic_vine": [1], "otra": []}):
        with pytest.raises(ValueError):
            e4b.validar_objetivos(malo)
    assert e4b.validar_objetivos(PLAN)["paginas_extra_comic_vine"] == {"1": 1, "2": 1, "3": 1, "4": 1}


# X13
def test_un_hash_distinto_del_aprobado_no_envia_nada(tmp_path):
    ruta = tmp_path / "o.json"
    ruta.write_text(json.dumps({"comic_vine": [1]}), encoding="utf-8")
    bueno = hashlib.sha256(ruta.read_bytes()).hexdigest()
    e4b.verificar_hash(ruta, bueno)
    with pytest.raises(ValueError, match="aprobad"):
        e4b.verificar_hash(ruta, "0" * 64)
    assert e4b.main(["--objetivos", str(ruta), "--salida", str(tmp_path / "s"), "--aprobado-sha256", "0" * 64]) == e4b.CODIGO_SIN_ACCION
    assert not (tmp_path / "s").exists()


# X14
def test_la_paginacion_registra_total_paginas_unicos_duplicados_y_extremos():
    p1 = pag(range(1, 101))
    p2 = pag(range(100, 160))                                   # el id 100 se repite entre páginas
    r = e4b.evaluar_paginacion(total_declarado=159, paginas=[p1, p2], primero="1", ultimo="159")
    assert (r["total_declarado"], r["por_pagina"], r["recibidos"], r["unicos"], r["duplicados_entre_paginas"]) == (159, [100, 60], 160, 159, 1)
    assert r["extremos_coinciden"] is True and len(r["literales"]) == 159


# X15
def test_pendientes_dan_cobertura_parcial_y_agotar_no_da_exhaustividad():
    parcial = e4b.evaluar_paginacion(total_declarado=159, paginas=[pag(range(1, 101))], primero="1", ultimo="159")
    assert parcial["cobertura"] == "parcial" and parcial["pendientes"] == 59 and parcial["extremos_coinciden"] is False
    agotada = e4b.evaluar_paginacion(total_declarado=3, paginas=[pag(range(1, 4))], primero="1", ultimo="3")
    assert agotada["cobertura"] == "agotada_sin_pendientes" and agotada["pendientes"] == 0
    for r in (parcial, agotada):
        assert r["exhaustividad_editorial"] is False


# X8 y X16
def test_un_decimal_contradice_la_numeracion_entera_sin_segunda_senal():
    r = e4b.clasificar(hechos(literales=["21", "22", "22.1", "23"]))
    assert r["reglas"]["R-d1"]["dictamen"] == "contraejemplo_acreditado" and r["reglas"]["R-d1"]["via"] == "contradiccion_directa"
    assert r["resumen"] == "contraejemplo_acreditado"


# X17
def test_una_secuencia_desde_cero_niega_empezar_en_1_pero_es_consecutiva():
    r = e4b.clasificar(hechos(literales=["0", "1", "2", "3"]))
    assert r["reglas"]["R-d2"]["dictamen"] == "contraejemplo_acreditado" and r["reglas"]["R-d2"]["via"] == "contradiccion_directa"
    assert r["reglas"]["R-d1"]["dictamen"] == "sin_contraejemplo"


# X18
def test_una_variante_o_extra_niega_la_equivalencia_de_registros_sin_probar_que_falten_entregas():
    r = e4b.clasificar(hechos(literales=["1", "2", "3"], clases_no_ordinarias=["variante"], cantidad_declarada=3))
    assert r["reglas"]["R-a"]["dictamen"] == "contraejemplo_acreditado"
    assert r["reglas"]["R-a"]["via"] == "contradiccion_directa"
    assert r["reglas"]["R-d1"]["dictamen"] == "sin_contraejemplo"      # no demuestra que falten entregas


# X9
def test_una_senal_indirecta_sola_es_no_concluyente():
    r = e4b.clasificar(hechos(literales=["1", "2", "4"]))                # hueco entero, sin cantidad declarada
    assert r["reglas"]["R-d1"]["dictamen"] == "no_concluyente"
    r2 = e4b.clasificar(hechos(literales=["1", "2", "4"], cantidad_declarada=3))      # dos señales: hueco y cantidad igual a lo observado
    assert r2["reglas"]["R-d1"]["dictamen"] == "contraejemplo_acreditado" and r2["reglas"]["R-d1"]["via"] == "dos_senales"
    r3 = e4b.clasificar(hechos(literales=["1", "2", "3"], extremos_coinciden=False))
    assert r3["reglas"]["R-b"]["dictamen"] == "contraejemplo_acreditado" and r3["reglas"]["R-b"]["via"] == "dos_senales"


# X19
def test_cada_regla_tiene_su_dictamen_y_el_objetivo_un_resumen():
    r = e4b.clasificar(hechos(literales=["0", "1", "2"], cantidad_declarada=3, extremos_coinciden=True))
    assert set(r["reglas"]) == {"R-a", "R-b", "R-c", "R-d1", "R-d2"}
    assert {k: v["dictamen"] for k, v in r["reglas"].items()} == {
        "R-a": "sin_contraejemplo", "R-b": "sin_contraejemplo", "R-c": "no_concluyente",
        "R-d1": "sin_contraejemplo", "R-d2": "contraejemplo_acreditado"}
    assert r["resumen"] == "contraejemplo_acreditado"
    sin = e4b.clasificar(hechos())
    assert sin["resumen"] == "no_concluyente" and all(v["dictamen"] == "no_concluyente" for v in sin["reglas"].values())
    limpio = e4b.clasificar(hechos(literales=["1", "2", "3"], cantidad_declarada=3, extremos_coinciden=True, cierre=True, recuento_coincide=True))
    assert limpio["resumen"] == "sin_contraejemplo"


def test_cerrada_con_discrepancia_refuta_que_cerrada_implique_exhaustiva():
    r = e4b.clasificar(hechos(literales=["1", "2"], cierre=True, recuento_coincide=False))
    assert r["reglas"]["R-c"]["dictamen"] == "contraejemplo_acreditado" and r["reglas"]["R-c"]["via"] == "dos_senales"
    assert e4b.clasificar(hechos(literales=["1", "2"], cierre=None, recuento_coincide=False))["reglas"]["R-c"]["dictamen"] == "no_concluyente"


# X3
@pytest.mark.asyncio
async def test_la_pagina_extra_solo_se_pide_si_la_lista_supera_100_y_esta_en_el_plan(tmp_path):
    pedidas = []

    async def volumen(vid):
        total = {1: 159, 2: 50, 3: 159}[vid]
        return {"volumen": {"cantidad": total, "primero": "1", "ultimo": str(total)}, "lista_total": total, "lista": pag(range(1, min(total, 100) + 1))}

    async def pagina(vid, offset):
        pedidas.append((vid, offset))
        return pag(range(offset + 1, 160))

    async def nada(x):
        return {}

    plan = {"comic_vine": [1, 2, 3], "paginas_extra_comic_vine": {"1": 1, "2": 1}}
    salida = tmp_path / "e42b"
    assert await e4b.ejecutar(plan, salida, tope=60, volumen=volumen, pagina=pagina, coleccion=nada) == 0
    assert pedidas == [(1, 100)]                           # 2: no supera 100; 3: no tiene página extra en el plan
    datos = json.loads((salida / "e4-2b.json").read_text(encoding="utf-8"))
    tercero = next(o for o in datos["objetivos"] if o["objetivo"] == 3)
    assert tercero["paginacion"]["cobertura"] == "parcial" and "lista_truncada" in tercero["notas"]


# X4
@pytest.mark.asyncio
async def test_el_reanalisis_sin_red_no_cuenta_peticiones_y_falla_si_falta_la_captura(tmp_path):
    cuerpo = '<html><body><div id="div_ficha"><a href="/numeros/mi_2000_1.html">1</a><a href="/numeros/mi_2000_variante_1.html">v</a></div></body></html>'
    capturas = tmp_path / "e4-2.json"
    capturas.write_text(json.dumps({"objetivos": [{"fuente": "tebeosfera", "objetivo": "mi_2000", "respuestas": [{"cuerpo": cuerpo}]}]}), encoding="utf-8")
    res = e4b.reanalizar(["mi_2000"], capturas)
    assert res[0]["resumen_observacion"]["literales"] == ["1"]
    assert [(o["clase"], o["literal"]) for o in res[0]["resumen_observacion"]["otros"]] == [("variante", "variante_1")]
    with pytest.raises(ValueError, match="captura"):
        e4b.reanalizar(["otro_1999"], capturas)

    async def nada(x):
        raise AssertionError("no debe pedir nada")

    salida = tmp_path / "s"
    assert await e4b.ejecutar({"reanalizar_sin_red": ["mi_2000"]}, salida, tope=60, volumen=nada, pagina=nada, coleccion=nada, capturas=capturas) == 0
    datos = json.loads((salida / "e4-2b.json").read_text(encoding="utf-8"))
    assert datos["saltos"]["total"] == 0 and datos["objetivos"][0]["fuente"] == "captura_local"


# X5 y X6
def test_el_resumen_de_tebeosfera_guarda_la_observacion_y_no_el_html():
    from zascarr.core.numeros_coleccion import analizar_numeros_coleccion

    html = '<html><body><div id="div_ficha"><a href="/numeros/mi_2000_1.html">1</a><a href="/numeros/mi_2000_extra_7.html">e</a>Secreto</div></body></html>'
    resumen = e4b.resumen_observacion(analizar_numeros_coleccion(html, "mi_2000"))
    assert resumen["literales"] == ["1"] and resumen["otros"] == [{"clase": "extra", "literal": "extra_7", "cifras": ["7"]}]
    texto = json.dumps(resumen)
    assert "Secreto" not in texto and "<" not in texto and "href" not in texto


# X7
@pytest.mark.asyncio
async def test_una_fuente_apagada_para_sin_enviar_nada(tmp_path):
    llamadas = []

    async def volumen(vid):
        llamadas.append(vid)
        return {}

    async def nada(*a):
        llamadas.append(a)
        return {}

    codigo = await e4b.ejecutar({"comic_vine": [1], "tebeosfera": ["a_2000"]}, tmp_path / "s", tope=60, volumen=volumen, pagina=nada,
                                coleccion=nada, activas={"comic_vine": True, "tebeosfera": False})
    assert codigo == e4b.CODIGO_SIN_ACCION and llamadas == [] and not (tmp_path / "s").exists()


# X10 y X12
@pytest.mark.asyncio
async def test_los_saltos_cuentan_para_el_tope_y_la_salida_no_lleva_urls(tmp_path, monkeypatch):
    from zascarr.utils import peticiones
    enviados = []

    async def falso(cliente, metodo, url, *, fuente="", **kw):
        enviados.append(url)
        return httpx.Response(200, content=b"{}", request=httpx.Request("GET", "https://x.example/?api_key=SECRETA"))

    monkeypatch.setattr(peticiones, "_enviar", falso)

    async def volumen(vid):
        for _ in range(3):
            await peticiones._enviar(None, "GET", "https://x.example/v?api_key=SECRETA", fuente="comicvine")
        return {"volumen": {"cantidad": 1, "primero": "1", "ultimo": "1"}, "lista_total": 1, "lista": pag([1])}

    async def nada(*a):
        return {}

    salida = tmp_path / "s"
    codigo = await e4b.ejecutar({"comic_vine": [1, 2]}, salida, tope=5, volumen=volumen, pagina=nada, coleccion=nada)
    assert codigo == e4b.CODIGO_TOPE and len(enviados) == 5
    texto = (salida / "e4-2b.json").read_text(encoding="utf-8")
    assert "SECRETA" not in texto and "x.example" not in texto and "http" not in texto


# X11
@pytest.mark.asyncio
async def test_carpeta_nueva_con_permisos_privados_y_nunca_se_reutiliza(tmp_path):
    async def nada(*a):
        return {}

    salida = tmp_path / "s"
    await e4b.ejecutar({"tebeosfera": ["a_2000"]}, salida, tope=60, volumen=nada, pagina=nada, coleccion=nada)
    assert stat.S_IMODE(salida.stat().st_mode) == 0o700 and stat.S_IMODE((salida / "e4-2b.json").stat().st_mode) == 0o600
    with pytest.raises(FileExistsError):
        await e4b.ejecutar({"tebeosfera": ["a_2000"]}, salida, tope=60, volumen=nada, pagina=nada, coleccion=nada)


def test_el_ejecutor_no_llama_al_modelo():
    texto = RUTA.read_text(encoding="utf-8")
    for prohibido in ("construir_mensaje", "llamar_con_reserva", "llamar(", "proveedor"):
        assert prohibido not in texto


def test_el_fichero_de_objetivos_aprobado_cabe_en_el_plan_sin_leerlo_aqui():
    """El plan real (26) cabe: no se lee el fichero local, solo se fija su forma."""
    assert e4b.TOPE_PILOTO == 60 and e4b.peticiones_previstas(PLAN) <= e4b.TOPE_PILOTO


# SecOps O1
def test_los_extremos_de_comic_vine_se_leen_del_numero_y_no_del_diccionario():
    assert e4b.extremo_de_comic_vine({"issue_number": "159", "name": "x", "api_detail_url": "https://x"}) == "159"
    assert e4b.extremo_de_comic_vine("7") == "7" and e4b.extremo_de_comic_vine(None) is None
    assert e4b.extremo_de_comic_vine({"name": "sin número"}) is None


# SecOps O2
def test_el_hash_y_el_json_salen_de_los_mismos_bytes(tmp_path):
    ruta = tmp_path / "o.json"
    ruta.write_text(json.dumps({"comic_vine": [1]}), encoding="utf-8")
    bueno = hashlib.sha256(ruta.read_bytes()).hexdigest()
    assert e4b.cargar_objetivos(ruta, bueno) == {"comic_vine": [1]}
    with pytest.raises(ValueError, match="aprobad"):
        e4b.cargar_objetivos(ruta, "0" * 64)


# SecOps O3
@pytest.mark.asyncio
async def test_las_capturas_se_validan_antes_de_enviar_nada(tmp_path):
    llamadas = []

    async def volumen(vid):
        llamadas.append(vid)
        return {}

    async def nada(*a):
        return {}

    capturas = tmp_path / "e4-2.json"
    capturas.write_text(json.dumps({"objetivos": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="captura"):
        await e4b.ejecutar({"comic_vine": [1], "reanalizar_sin_red": ["falta_1"]}, tmp_path / "s", tope=60, volumen=volumen, pagina=nada,
                           coleccion=nada, capturas=capturas)
    assert llamadas == [] and not (tmp_path / "s").exists()


# X21
def test_el_tope_mas_lo_ya_consumido_no_supera_60():
    e4b.comprobar_plan(PLAN, tope=34, ya_consumidas=26)
    with pytest.raises(ValueError, match="60"):
        e4b.comprobar_plan(PLAN, tope=35, ya_consumidas=26)
    with pytest.raises(ValueError, match="plan"):
        e4b.comprobar_plan(PLAN, tope=25, ya_consumidas=0)


# X22
def test_los_extremos_se_comparan_sin_float():
    from decimal import Decimal

    assert e4b.clave_numerica("1") == e4b.clave_numerica("1.0") == (Decimal(1), "")
    assert e4b.clave_numerica("22.1") > e4b.clave_numerica("22") and e4b.clave_numerica("12a") == (Decimal(12), "a")
    assert e4b.clave_numerica("0.1") + () != e4b.clave_numerica("0.10000000000000001")      # Decimal exacto: 0.1 ≠ 0.10000000000000001
    assert e4b.clave_numerica("x") is None and e4b.clave_numerica(None) is None


# X23
def test_se_conservan_literales_e_ids_de_los_cuatro_extremos_y_los_ordenes():
    p1 = [{"id": 11, "issue_number": "2", "cover_date": "2013-02-01"}, {"id": 10, "issue_number": "1", "cover_date": "2013-01-01"}]
    p2 = [{"id": 13, "issue_number": "10", "cover_date": "2013-10-01"}, {"id": 12, "issue_number": "3", "cover_date": "2012-12-01"}]
    r = e4b.evaluar_paginacion(total_declarado=4, paginas=[p1, p2], primero={"id": 900, "literal": "1"}, ultimo={"id": 901, "literal": "11"})
    ex = r["extremos"]
    assert ex["declarados"] == {"primero": {"id": 900, "literal": "1"}, "ultimo": {"id": 901, "literal": "11"}}
    assert ex["observados"] == {"menor": {"id": 10, "literal": "1"}, "mayor": {"id": 13, "literal": "10"}}
    assert ex["recibidos"] == {"primero": {"id": 11, "literal": "2"}, "ultimo": {"id": 12, "literal": "3"}}
    assert ex["por_fecha"] == {"primero": {"id": 12, "literal": "3", "fecha": "2012-12-01"}, "ultimo": {"id": 13, "literal": "10", "fecha": "2013-10-01"}}
    assert r["extremos_coinciden"] is False and r["extremos_equivalencia_numerica"] is False
    igual = e4b.evaluar_paginacion(total_declarado=2, paginas=[p1], primero={"id": 5, "literal": "1.0"}, ultimo={"id": 6, "literal": "2"})
    assert igual["extremos_coinciden"] is False and igual["extremos_equivalencia_numerica"] is True       # literal distinto, mismo valor
    assert "literales" in r and r["literales"] == ["2", "1", "10", "3"]


# X24
def test_tebeosfera_conserva_enlaces_ajenos_y_no_ordinarios_sin_html():
    from zascarr.core.numeros_coleccion import analizar_numeros_coleccion

    html = ('<html><body><div id="div_ficha"><a href="/numeros/mi_2000_1.html">1</a><a href="/numeros/otra_9.html">x</a>'
            '<a href="/numeros/mi_2000_especial_2_3.html">e</a><a href="/numeros/mi_2000.html">u</a></div></body></html>')
    r = e4b.resumen_observacion(analizar_numeros_coleccion(html, "mi_2000"))
    assert r["enlaces"] == ["mi_2000_1", "otra_9", "mi_2000_especial_2_3", "mi_2000"] and r["ajenos"] == ["otra_9"]
    assert {(o["clase"], o["literal"]) for o in r["otros"]} == {("especial", "especial_2_3"), ("sin_literal", "")}
    assert "<" not in json.dumps(r)


# X25
def test_solo_variante_extra_o_especial_refutan_r_a_y_sin_literal_o_compuesto_no_concluyen():
    for clase in ("variante", "extra", "especial"):
        assert e4b.clasificar(hechos(literales=["1", "2"], clases_no_ordinarias=[clase]))["reglas"]["R-a"]["dictamen"] == "contraejemplo_acreditado"
    for clase in ("sin_literal", "compuesto", "desconocida"):
        r = e4b.clasificar(hechos(literales=["1", "2"], clases_no_ordinarias=[clase], cantidad_declarada=2))
        assert r["reglas"]["R-a"]["dictamen"] == "no_concluyente"
    for clase in ("sin_literal", "compuesto"):
        r = e4b.clasificar(hechos(literales=["1", "2", "3"], clases_no_ordinarias=[clase]))
        assert r["reglas"]["R-d1"]["dictamen"] == "no_concluyente" and r["reglas"]["R-d2"]["dictamen"] == "no_concluyente"
    limpio = e4b.clasificar(hechos(literales=["1", "2", "3"], clases_no_ordinarias=["variante"]))
    assert limpio["reglas"]["R-d1"]["dictamen"] == "sin_contraejemplo"


# SecOps C1
@pytest.mark.parametrize("tope, consumidas", [(160, -100), (10, -1), (0, 0), (-5, 0)])
def test_las_consumidas_negativas_y_los_topes_no_positivos_se_rechazan(tope, consumidas):
    with pytest.raises(ValueError):
        e4b.comprobar_plan({"comic_vine": [1]}, tope, consumidas)


def test_main_rechaza_consumidas_negativas_sin_enviar_nada(tmp_path):
    ruta = tmp_path / "o.json"
    ruta.write_text(json.dumps({"comic_vine": [1]}), encoding="utf-8")
    bueno = hashlib.sha256(ruta.read_bytes()).hexdigest()
    assert e4b.main(["--objetivos", str(ruta), "--aprobado-sha256", bueno, "--salida", str(tmp_path / "s"), "--tope", "160",
                     "--ya-consumidas", "-100"]) == e4b.CODIGO_SIN_ACCION
    assert not (tmp_path / "s").exists()


# X26
def test_con_registros_sin_literal_compuestos_o_desconocidos_los_extremos_no_concluyen():
    for clase in ("sin_literal", "compuesto", "desconocida"):
        r = e4b.clasificar(hechos(literales=[], clases_no_ordinarias=[clase], extremos_coinciden=False, cierre=True, recuento_coincide=False))
        assert r["reglas"]["R-b"]["dictamen"] == "no_concluyente" and r["reglas"]["R-c"]["dictamen"] == "no_concluyente"
    r = e4b.clasificar(hechos(literales=["1", "2"], clases_no_ordinarias=["extra"], extremos_coinciden=False, cierre=True))
    assert r["reglas"]["R-b"]["dictamen"] == "contraejemplo_acreditado"          # un extra no impide comparar extremos ordinarios
