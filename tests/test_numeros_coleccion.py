# ruff: noqa: E501
"""BL-IA08c: parser puro de los números de una colección de Tebeosfera (especificación P1–P15).

Todos los fixtures son SINTÉTICOS: nada de HTML de Tebeosfera en el repositorio (derechos sui generis).
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

from zascarr.core.compatibilidad_numerica import (
    Compatibilidad,
    FuncionNumero,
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
    obs = analizar_numeros_coleccion(pagina(["1", "especial_navidad_x"]), SLUG)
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
    r = comprobar(pedido, FuncionNumero.ENTREGA, [a_evidencia(obs, "tebeosfera", "teb:1")], ambito="teb:1")
    assert r.compatibilidad is esperado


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
def test_las_formas_dudosas_se_conservan_sin_el_numero_ni_el_slug():
    obs = analizar_numeros_coleccion(pagina(["1", "variante_1", "extra_12", "extra_3"]), SLUG)
    assert obs.formas_dudosas == ("extra_N", "variante_N")
    assert lit(obs) == ("1",)


# P19
def test_un_valor_unico_en_numeracion_no_declara_el_ultimo_extremo():
    presente = analizar_numeros_coleccion(pagina(["0", "1", "2"], numeracion="0"), SLUG)
    assert presente.declarado is not None and (presente.declarado.inicio, presente.declarado.fin) == ("0", None)
    assert presente.consistencia_extremos is Consistencia.SIN_DECLARACION
    ausente = analizar_numeros_coleccion(pagina(["1", "2"], numeracion="0"), SLUG)
    assert ausente.consistencia_extremos is Consistencia.DISCREPA
