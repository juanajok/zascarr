# ruff: noqa: E501
"""BL-IA08c: parser puro de los números de una colección de Tebeosfera (especificación P1–P15).

Todos los fixtures son SINTÉTICOS: nada de HTML de Tebeosfera en el repositorio (derechos sui generis).
"""
from __future__ import annotations

import ast
import dataclasses
from pathlib import Path

import pytest

from zascarr.core.compatibilidad_numerica import (
    Compatibilidad,
    FuncionNumero,
    Sistema,
    TipoEvidencia,
    comprobar,
)
from zascarr.core.numeros_coleccion import (
    Cobertura,
    Consistencia,
    a_evidencia,
    analizar_numeros_coleccion,
)

SLUG = "mi-coleccion_1_editorial-"


def pagina(literales=(), *, slug=SLUG, ajenos=(), duplicar=False, numeracion=None, extra="", cerrar=True, ficha=True):
    """Ficha sintética: enlaces propios (`slug` + `_` + literal), ajenos opcionales y campo «Numeración»."""
    enlaces = [f'<a href="/numeros/{slug}_{n}.html">n</a>' for n in literales]
    if duplicar:
        enlaces = enlaces * 2
    enlaces += [f'<a href="/numeros/{a}.html">x</a>' for a in ajenos]
    campo = f'<div class="dato"><b>Numeración:</b> {numeracion}</div>' if numeracion else ""
    cuerpo = f'<div id="cuerpo1_ficha"><h1>Mi colección</h1>{campo}<div class="dato"><b>Paginación:</b> 32 pp.</div>{"".join(enlaces)}{extra}</div>'
    html = f'<html><body><div id="div_ficha">{cuerpo}</div></body>' if ficha else "<html><body><p>vacío</p></body>"
    return html + ("</html>" if cerrar else "")


def lit(obs):
    return tuple(n.literal for n in obs.numeros)


def codigos(obs):
    return {i.codigo for i in obs.incidencias}


# P1
def test_enlaces_duplicados_dan_un_solo_numero_por_identificador():
    obs = analizar_numeros_coleccion(pagina(["1", "2", "3"], duplicar=True), SLUG)
    assert lit(obs) == ("1", "2", "3")
    assert "duplicados_descartados" in codigos(obs)


# P2
def test_enlaces_ajenos_se_descartan_y_se_cuentan():
    obs = analizar_numeros_coleccion(pagina(["1", "2"], ajenos=["otra-cosa_9", "destacado_3_x_7"]), SLUG)
    assert lit(obs) == ("1", "2")
    assert next(i for i in obs.incidencias if i.codigo == "enlaces_ajenos_descartados").cantidad == 2


# P3
@pytest.mark.parametrize("variante", ["MI_COLECCIÓN-1.editorial", "mi.coleccion.1-editorial_", "Mi-Colección_1_Editorial"])
def test_slug_de_otro_formato_sigue_casando(variante):
    obs = analizar_numeros_coleccion(pagina(["1", "2"], slug=variante), SLUG)
    assert lit(obs) == ("1", "2")
    assert "enlaces_ajenos_descartados" not in codigos(obs)


# P4
def test_literal_conservado_sin_normalizar():
    obs = analizar_numeros_coleccion(pagina(["007", "0", "12a", "22.1", "7"]), SLUG)
    assert lit(obs) == ("007", "0", "12a", "22.1", "7")
    assert len({n.clave_biblio for n in obs.numeros}) == 5          # 007 y 7 son identificadores distintos


# P5
def test_literal_no_reconocible_no_cuenta_como_presencia():
    obs = analizar_numeros_coleccion(pagina(["1", "zzz_navidad"]), SLUG)
    assert lit(obs) == ("1",)
    assert "slug_dudoso" in codigos(obs)
    assert obs.cobertura is Cobertura.INDETERMINADA


# P6
@pytest.mark.parametrize("numeracion, literales, extremos, recuento", [
    (None, ["1", "2", "3"], Consistencia.SIN_DECLARACION, Consistencia.SIN_DECLARACION),
    ("1 a 3", ["1", "2", "3"], Consistencia.COINCIDE, Consistencia.SIN_DECLARACION),
    ("1 a 5", ["1", "2", "3"], Consistencia.DISCREPA, Consistencia.SIN_DECLARACION),
    ("1 a 5", ["1", "5"], Consistencia.COINCIDE, Consistencia.SIN_DECLARACION),      # los extremos no prueban el recuento
    ("1 a 3 (3 números)", ["1", "2", "3"], Consistencia.COINCIDE, Consistencia.COINCIDE),
    ("1 a 3 (4 números)", ["1", "2", "3"], Consistencia.COINCIDE, Consistencia.DISCREPA),
])
def test_extremos_y_recuento_son_indicadores_distintos(numeracion, literales, extremos, recuento):
    obs = analizar_numeros_coleccion(pagina(literales, numeracion=numeracion), SLUG)
    assert (obs.consistencia_extremos, obs.consistencia_recuento) == (extremos, recuento)
    assert ("extremos_discrepantes" in codigos(obs)) == (extremos is Consistencia.DISCREPA)
    assert ("recuento_discrepante" in codigos(obs)) == (recuento is Consistencia.DISCREPA)


# P7
def test_inicio_y_fin_son_cadenas_y_la_cantidad_no_se_deduce_del_rango():
    obs = analizar_numeros_coleccion(pagina(["0", "1", "3"], numeracion="0 a 3"), SLUG)
    assert obs.declarado is not None
    assert (obs.declarado.inicio, obs.declarado.fin) == ("0", "3") and obs.declarado.cantidad is None
    assert obs.consistencia_extremos is Consistencia.COINCIDE          # faltar el 2 no se detecta ni se afirma
    assert obs.consistencia_recuento is Consistencia.SIN_DECLARACION


# P8
def test_paginacion_real_baja_la_cobertura_y_el_campo_paginacion_no():
    sin = analizar_numeros_coleccion(pagina(["1", "2"]), SLUG)
    assert sin.cobertura is Cobertura.SIN_INDICIOS_DE_RECORTE and "posible_paginacion" not in codigos(sin)
    for enlace in ('<a rel="next" href="/x">·</a>', '<a href="/colecciones/c.html?pagina=2">2</a>', '<a href="/y">Siguiente</a>', '<a href="/y">Ver más</a>'):
        obs = analizar_numeros_coleccion(pagina(["1", "2"], extra=enlace), SLUG)
        assert obs.cobertura is Cobertura.PARCIAL and "posible_paginacion" in codigos(obs), enlace


# P9
def test_documento_truncado_o_ficha_vacia_es_indeterminada_sin_excepcion():
    truncado = analizar_numeros_coleccion(pagina(["1", "2"], cerrar=False), SLUG)
    assert truncado.cobertura is Cobertura.INDETERMINADA and "posible_truncamiento" in codigos(truncado)
    vacia = analizar_numeros_coleccion(pagina([], ficha=False), SLUG)
    assert vacia.cobertura is Cobertura.INDETERMINADA


# P10
@pytest.mark.parametrize("html", ["", "   ", "<<<>>>", "\x00\x01", None])
def test_html_ilegible_o_vacio_degrada_sin_excepcion(html):
    obs = analizar_numeros_coleccion(html, SLUG)
    assert obs.numeros == () and obs.cobertura is Cobertura.INDETERMINADA and "sin_ficha" in codigos(obs)


# P11
def test_nunca_se_produce_exhaustividad():
    casos = [pagina([str(i) for i in range(1, 33)], numeracion="1 a 32", duplicar=True),
             pagina([str(i) for i in range(1, 4)], numeracion="1 a 3"), pagina([]), ""]
    for html in casos:
        ev = a_evidencia(analizar_numeros_coleccion(html, SLUG), "tebeosfera", "teb:1")
        assert ev.tipo in (TipoEvidencia.PARCIAL, TipoEvidencia.DESCONOCIDA)
    assert not hasattr(Cobertura, "EXHAUSTIVA")
    fuente = (Path(__file__).resolve().parents[1] / "src/zascarr/core/numeros_coleccion.py").read_text(encoding="utf-8")
    assert "EXHAUSTIVA" not in fuente


# P12
@pytest.mark.parametrize("pedido, esperado", [
    ("21", Compatibilidad.COMPATIBLE), ("33", Compatibilidad.INDETERMINADA), ("0", Compatibilidad.INDETERMINADA),
    ("12.1", Compatibilidad.INDETERMINADA), ("24b", Compatibilidad.INDETERMINADA),
])
def test_coleccion_cerrada_con_32_registros_vista_por_el_comprobador(pedido, esperado):
    obs = analizar_numeros_coleccion(pagina([str(i) for i in range(1, 33)], numeracion="1 a 32"), SLUG)
    ev = dataclasses.replace(a_evidencia(obs, "tebeosfera", "teb:1"), sistema=Sistema.PORTADA)      # integración §13.3
    r = comprobar(pedido, FuncionNumero.ENTREGA, [ev], ambito="teb:1", sistema=Sistema.PORTADA)
    assert r.compatibilidad is esperado


def test_la_evidencia_del_parser_de_colecciones_no_declara_sistema():                              # E4-C17
    obs = analizar_numeros_coleccion(pagina(["1", "2"]), SLUG)
    ev = a_evidencia(obs, "tebeosfera", "teb:1")
    assert ev.sistema is Sistema.DESCONOCIDO
    r = comprobar("1", FuncionNumero.ENTREGA, [ev], ambito="teb:1", sistema=Sistema.PORTADA)
    assert (r.compatibilidad, r.fundamento) == (Compatibilidad.INDETERMINADA, "sistema_no_identificado")


# P13
def test_regresion_forma_de_las_diez_colecciones_del_piloto_1():
    """Duplicado ×2, 1–3 enlaces ajenos, 3 con slug de otro formato, 3 con «Numeración» y 7 sin."""
    formas = [(SLUG, 3, "1 a 3"), ("axis_2_ed-", 2, "1 a 2"), ("tercera_3-", 1, "0"), ("v_1-", 32, None), ("v_2-", 35, None),
              ("s_2001", 7, None), ("a_1", 5, None), ("b_2", 4, None), ("c_3", 8, None), ("d_4-", 6, None)]
    for slug, n, numeracion in formas:
        literales = [str(i) for i in range(1, n + 1)] if numeracion != "0" else ["0"]
        html = pagina(literales, slug=slug.upper(), duplicar=True, ajenos=["foraneo_1", "foraneo_2"], numeracion=numeracion)
        obs = analizar_numeros_coleccion(html, slug)
        assert len(obs.numeros) == n, slug
        esperado = Consistencia.SIN_DECLARACION if numeracion in (None, "0") else Consistencia.COINCIDE      # un valor solo no declara el último extremo
        assert obs.consistencia_extremos is esperado, slug


# P14
def test_parse_collection_entrega_numeros_slugs_filtrados_y_sin_duplicados():
    from zascarr.services.tebeosfera import _parse_collection

    html = pagina(["1", "2", "3"], duplicar=True, ajenos=["otra_9"], numeracion="1 a 3")
    col = _parse_collection(html, SLUG)
    assert col is not None
    assert col.numeros_slugs == (f"{SLUG}_1", f"{SLUG}_2", f"{SLUG}_3")
    assert (col.numeracion_inicio, col.numeracion_fin, col.numeracion_texto) == (1, 3, "1 a 3")


# P15
def test_el_modulo_es_puro():
    ruta = Path(__file__).resolve().parents[1] / "src/zascarr/core/numeros_coleccion.py"
    prohibidos = {"httpx", "requests", "aiohttp", "sqlalchemy", "zascarr.services", "zascarr.models", "zascarr.db", "socket", "urllib"}
    for nodo in ast.walk(ast.parse(ruta.read_text(encoding="utf-8"))):
        nombres = [a.name for a in nodo.names] if isinstance(nodo, ast.Import) else [nodo.module or ""] if isinstance(nodo, ast.ImportFrom) else []
        for nombre in nombres:
            assert not any(nombre == p or nombre.startswith(p + ".") for p in prohibidos), nombre


# P16
def test_consumidores_de_numeros_slugs_no_confunden_variantes_con_el_numero():
    """Regresión: la lista antes sin filtrar dejaba que `..._variante_1` resolviera el número 1."""
    import re

    from zascarr.services.propuestas_comicinfo import _slug_de_numero
    from zascarr.services.tebeosfera import _parse_collection

    col = _parse_collection(pagina(["variante_1", "1", "2"], ajenos=["otra_1"]), SLUG)
    assert col is not None
    assert _slug_de_numero(col.numeros_slugs, 1) == f"{SLUG}_1"
    assert all(re.search(r"(?:^|[-_])1$", x) is None or x == f"{SLUG}_1" for x in col.numeros_slugs)


# P17
def test_la_cobertura_no_se_llama_completa():
    assert not hasattr(Cobertura, "COMPLETA")
    assert Cobertura.SIN_INDICIOS_DE_RECORTE.value == "sin_indicios_de_recorte"


# P18
def test_las_formas_dudosas_son_solo_las_de_clase_desconocida():
    obs = analizar_numeros_coleccion(pagina(["1", "zzz_navidad", "q7x_9"]), SLUG)
    assert obs.formas_dudosas == ("qNx_N", "zzz_navidad")
    assert lit(obs) == ("1",) and obs.cobertura is Cobertura.INDETERMINADA


# P19
def test_un_valor_unico_en_numeracion_no_declara_el_ultimo_extremo():
    presente = analizar_numeros_coleccion(pagina(["0", "1", "2"], numeracion="0"), SLUG)
    assert presente.declarado is not None and (presente.declarado.inicio, presente.declarado.fin) == ("0", None)
    assert presente.consistencia_extremos is Consistencia.SIN_DECLARACION
    ausente = analizar_numeros_coleccion(pagina(["1", "2"], numeracion="0"), SLUG)
    assert ausente.consistencia_extremos is Consistencia.DISCREPA


# P20
@pytest.mark.parametrize("texto, inicio, fin", [("1 al 32", "1", "32"), ("1 a 32", "1", "32"), ("1-32", "1", "32"), ("0 al 13", "0", "13"), ("1 – 5", "1", "5")])
def test_el_rango_de_numeracion_admite_a_al_y_guiones(texto, inicio, fin):
    obs = analizar_numeros_coleccion(pagina(["1"], numeracion=texto), SLUG)
    assert obs.declarado is not None and (obs.declarado.inicio, obs.declarado.fin) == (inicio, fin)


# P21
def test_los_registros_no_ordinarios_se_clasifican_y_no_entran_en_numeros():
    obs = analizar_numeros_coleccion(pagina(["1", "2", "variante_1", "extra_3", "especial_2_4", "5_2", "7_1-3"]), SLUG)
    assert lit(obs) == ("1", "2")
    clases = {o.literal: (o.clase.value, o.cifras) for o in obs.otros}
    assert clases == {"variante_1": ("variante", ("1",)), "extra_3": ("extra", ("3",)), "especial_2_4": ("especial", ("2", "4")),
                      "5_2": ("compuesto", ("5", "2")), "7_1-3": ("compuesto", ("7", "1", "3"))}
    assert {"registros_variante", "registros_extra", "registros_especial", "registros_compuestos"} <= codigos(obs)


# P22
def test_un_literal_vacio_no_acredita_que_falte_el_numero_editorial():
    obs = analizar_numeros_coleccion(pagina(["1"], extra=f'<a href="/numeros/{SLUG}.html">u</a>'), SLUG)
    assert [o.clase.value for o in obs.otros] == ["sin_literal"] and "registros_sin_literal" in codigos(obs)
    assert obs.cobertura is Cobertura.INDETERMINADA          # no se concluye nada de un identificador sin literal
    ev = a_evidencia(obs, "tebeosfera", "teb:1")
    assert ev.tipo is TipoEvidencia.DESCONOCIDA


# P23
def test_un_compuesto_no_genera_numeros_intermedios():
    obs = analizar_numeros_coleccion(pagina(["1_3", "1_5-9"]), SLUG)
    assert lit(obs) == () and sorted(o.literal for o in obs.otros) == ["1_3", "1_5-9"]
    assert all(o.clase.value == "compuesto" for o in obs.otros) and obs.cobertura is Cobertura.INDETERMINADA


# P24
def test_variante_extra_y_especial_no_bajan_la_cobertura_ni_son_numeros_ordinarios():
    obs = analizar_numeros_coleccion(pagina(["1", "2", "variante_1", "extra_1", "especial_1"]), SLUG)
    assert obs.cobertura is Cobertura.SIN_INDICIOS_DE_RECORTE and lit(obs) == ("1", "2")
    ev = a_evidencia(obs, "tebeosfera", "teb:1")
    assert ev.tipo is TipoEvidencia.PARCIAL and ev.numeros == ("1", "2")


# P25
def test_enlaces_y_ajenos_se_conservan_para_revisar_la_pertenencia():
    obs = analizar_numeros_coleccion(pagina(["1", "2"], duplicar=True, ajenos=["otra_9", "otra_9", "raro_3"]), SLUG)
    assert obs.enlaces == (f"{SLUG}_1", f"{SLUG}_2", "otra_9", "raro_3")
    assert obs.ajenos == ("otra_9", "raro_3")


def antiguo(html):
    """Comportamiento anterior de `numeros_slugs`: todos los enlaces `/numeros/` únicos, en orden."""
    import re
    vistos = []
    for m in re.finditer(r'href="[^"]*?/numeros/([^"#?]+?)(?:\.html)?"', html):
        if m.group(1) not in vistos:
            vistos.append(m.group(1))
    return tuple(vistos)


# P26
def test_comparativa_del_parser_anterior_y_el_nuevo_en_propuestas_comicinfo():
    """Qué resoluciones antiguas eran coincidencias incorrectas y cuáles se conservan."""
    from zascarr.services.propuestas_comicinfo import _slug_de_numero
    from zascarr.services.tebeosfera import _parse_collection

    html = pagina(["variante_1", "extra_2", "1", "2"], ajenos=["otra_serie_1", "otra_serie_2"])
    nuevo = _parse_collection(html, SLUG).numeros_slugs
    anterior = antiguo(html)
    # el anterior se equivocaba: la variante, el extra o el enlace ajeno ganaban al número ordinario
    assert _slug_de_numero(anterior, 1) == f"{SLUG}_variante_1"
    assert _slug_de_numero(anterior, 2) == f"{SLUG}_extra_2"
    assert _slug_de_numero(nuevo, 1) == f"{SLUG}_1" and _slug_de_numero(nuevo, 2) == f"{SLUG}_2"
    # todo lo que el nuevo resuelve existía en el anterior (no inventa números)
    assert set(nuevo) <= set(anterior)


COL = "mi-coleccion_2008_acyt_-2_epoca-"
DIV = "mi-coleccion_2008_otro_-2_epoca-"          # los números llevan otro editor en el slug


# P27 y P33
def test_un_numero_legitimo_con_prefijo_divergente_se_resuelve_por_acuerdo_con_lo_declarado():
    from zascarr.services.propuestas_comicinfo import _slug_de_numero
    from zascarr.services.tebeosfera import _parse_collection

    html = pagina(["0", "1", "2", "3"], slug=DIV, numeracion="0 a 3")
    assert _slug_de_numero(antiguo(html), 2) is not None                       # el parser anterior sí lo resolvía
    col = _parse_collection(html, COL)
    assert _slug_de_numero(col.numeros_slugs, 2) == f"{DIV}_2" and len(col.numeros_slugs) == 4
    assert "pertenencia_por_acuerdo_con_declarado" in codigos(col.observacion) and col.observacion.ajenos == ()


# P28
def test_la_adopcion_por_acuerdo_deja_numeros_extremos_coincidentes_e_incidencia():
    obs = analizar_numeros_coleccion(pagina(["0", "1", "2", "3"], slug=DIV, numeracion="0 a 3"), COL)
    assert lit(obs) == ("0", "1", "2", "3") and obs.consistencia_extremos is Consistencia.COINCIDE
    assert next(i for i in obs.incidencias if i.codigo == "pertenencia_por_acuerdo_con_declarado").cantidad == 4


# P29
def test_sin_numeracion_declarada_no_se_adopta_nada():
    obs = analizar_numeros_coleccion(pagina(["0", "1", "2", "3"], slug=DIV), COL)
    assert lit(obs) == () and len(obs.ajenos) == 4 and "pertenencia_por_acuerdo_con_declarado" not in codigos(obs)


# P30
def test_si_los_extremos_no_coinciden_con_lo_declarado_no_se_adopta():
    obs = analizar_numeros_coleccion(pagina(["0", "1", "2"], slug=DIV, numeracion="0 a 3"), COL)
    assert lit(obs) == () and len(obs.ajenos) == 3


# P31
def test_si_dos_grupos_cumplen_no_se_adopta_ninguno():
    html = pagina(["0", "1", "2", "3"], slug=DIV, numeracion="0 a 3", extra="".join(
        f'<a href="/numeros/mi-coleccion_2008_ajeno_-2_epoca-_{n}.html">x</a>' for n in range(4)))
    obs = analizar_numeros_coleccion(html, COL)
    assert "pertenencia_ambigua" in codigos(obs) and "pertenencia_por_acuerdo_con_declarado" not in codigos(obs)


# P32
def test_un_prefijo_poco_parecido_no_se_adopta_aunque_los_extremos_cuadren():
    obs = analizar_numeros_coleccion(pagina(["0", "1", "2", "3"], slug="otra-obra_1999_distinta", numeracion="0 a 3"), COL)
    assert lit(obs) == () and len(obs.ajenos) == 4


# P34 (SecOps C2, caso A)
def test_otro_anio_es_otra_edicion_y_no_se_adopta():
    hermana = "mi-coleccion_1970_vertice"
    obs = analizar_numeros_coleccion(pagina(["1", "2", "3"], slug=hermana, numeracion="1 a 3"), "mi-coleccion_1969_vertice")
    assert lit(obs) == () and len(obs.ajenos) == 3 and "pertenencia_por_acuerdo_con_declarado" not in codigos(obs)


# P35 (SecOps C1, caso B)
def test_con_numeros_propios_reconocidos_no_se_adopta_nada():
    html = pagina(["1", "2"], slug=COL, numeracion="1 a 3", extra="".join(f'<a href="/numeros/{DIV}_{n}.html">x</a>' for n in (1, 2, 3)))
    obs = analizar_numeros_coleccion(html, COL)
    assert lit(obs) == ("1", "2") and len(obs.ajenos) == 3 and "pertenencia_por_acuerdo_con_declarado" not in codigos(obs)


# P36 (SecOps C3, caso D)
def test_un_grupo_adoptado_no_consecutivo_no_da_mejor_cobertura_que_parcial():
    obs = analizar_numeros_coleccion(pagina(["1", "50"], slug=DIV, numeracion="1 a 50"), COL)
    assert lit(obs) == ("1", "50") and obs.cobertura is Cobertura.PARCIAL
    consecutivo = analizar_numeros_coleccion(pagina(["1", "2", "3"], slug=DIV, numeracion="1 a 3"), COL)
    assert consecutivo.cobertura is Cobertura.SIN_INDICIOS_DE_RECORTE


# P37 (SecOps C3, caso F)
def test_una_cantidad_declarada_distinta_del_grupo_impide_adoptar():
    obs = analizar_numeros_coleccion(pagina(["0", "1", "2", "3"], slug=DIV, numeracion="0 a 3 (3 números)"), COL)
    assert lit(obs) == () and len(obs.ajenos) == 4


# P38
def test_con_cantidad_igual_al_grupo_si_se_adopta():
    obs = analizar_numeros_coleccion(pagina(["0", "1", "2", "3"], slug=DIV, numeracion="0 a 3 (4 números)"), COL)
    assert lit(obs) == ("0", "1", "2", "3") and obs.consistencia_recuento is Consistencia.COINCIDE


# P39 (SecOps C2b)
def test_un_volumen_con_letras_y_cifras_tampoco_puede_cambiar():
    obs = analizar_numeros_coleccion(pagina(["1", "2", "3"], slug="spiderman_v3_1999_forum", numeracion="1 a 3"), "spiderman_v2_1999_forum")
    assert lit(obs) == () and len(obs.ajenos) == 3 and "pertenencia_por_acuerdo_con_declarado" not in codigos(obs)
    igual = analizar_numeros_coleccion(pagina(["1", "2", "3"], slug="spiderman_v2_1999_otro", numeracion="1 a 3"), "spiderman_v2_1999_forum")
    assert lit(igual) == ("1", "2", "3")             # cambiar solo el fragmento no numérico sigue permitido
