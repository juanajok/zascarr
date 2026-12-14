# ruff: noqa: E501
"""BL-INT7a: observar la numeración de un nombre de archivo (contrato aditivo, sin tocar el parser).

Especificación: `docs/design/especificacion-BL-INT7.md` (criterios C-01…C-72; las enmiendas K y L).
Todos los nombres son sintéticos. Cada prueba lleva el id del criterio en su comentario.
El módulo se importa dentro de cada prueba (no a nivel de módulo) para que el rojo sea uno por criterio.
"""
from __future__ import annotations

import ast
import importlib
import json
import re
from dataclasses import asdict, fields
from pathlib import Path

import pytest

from tests import _corpus_parser as cp
from tests._banco_interpretaciones import PALABRAS_FICTICIAS
from zascarr.utils.naming import parse_comic_filename

RAIZ = Path(__file__).resolve().parents[1]
FUENTE = RAIZ / "src" / "zascarr" / "core" / "numeracion.py"
INSTANTANEA = cp.DIR_CORPUS / "parser-instantanea-int7a.json"

ESTADOS = {"observacion", "hipotesis", "sin_atribuir"}


def obs(nombre: str, carpeta: str | None = None):
    mod = importlib.import_module("zascarr.core.numeracion")
    return mod.observar_numeracion(nombre, carpeta=carpeta)


def uno(o, funcion: str):
    xs = o.de(funcion)
    assert len(xs) == 1, f"{funcion}: {[x.literal for x in xs]}"
    return xs[0]


def motivos(o) -> dict[str, str]:
    return {d.literal: d.detalle["motivo"] for d in o.descartados}


def firma(o, sin: tuple[str, ...] = ()) -> list[tuple]:
    return [(e.literal, e.funcion_candidata, e.estado, e.regla, tuple(sorted(e.detalle.items())))
            for e in o.expresiones if e.funcion_candidata not in sin]


# ── D3/D4/D5: literal, base y sufijo ─────────────────────────────────────────────────────────────

def test_numeracion_conserva_literal_con_ceros():  # C-01
    o = obs("Zorvak Quendel #012a.cbz")
    assert (o.numero_escrito, o.base, o.sufijo) == ("012a", 12, "a")


def test_numeracion_sufijo_pegado_se_conserva():  # C-02
    o = obs("Zorvak Quendel #12A.cbz")
    assert (o.numero_escrito, o.base, o.sufijo, o.union_sufijo) == ("12A", 12, "A", "pegado")


def test_numeracion_sufijo_con_espacio_o_guion_no_se_pierde():  # C-03
    for nombre, escrito, union in (
        ("Zorvak Quendel #12 A.cbz", "12 A", "espacio"),
        ("Zorvak Quendel 12 A.cbz", "12 A", "espacio"),
        ("Zorvak Quendel #12-A.cbz", "12-A", "guion"),
    ):
        o = obs(nombre)
        assert (o.numero_escrito, o.base, o.sufijo, o.union_sufijo) == (escrito, 12, "A", union), nombre


def test_numeracion_no_funde_pegado_con_espaciado():  # C-04
    escritos = [obs(f"Zorvak Quendel {n}.cbz").numero_escrito
                for n in ("#12", "#12A", "#12 A", "#12-A", "#12a")]
    assert escritos == ["12", "12A", "12 A", "12-A", "12a"]
    assert len(set(escritos)) == 5


def test_numeracion_no_trunca_sufijo_de_dos_letras():  # C-05
    o = obs("Zorvak Quendel #12ab.cbz")
    assert (o.numero_escrito, o.sufijo) == ("12ab", "ab")


def test_numeracion_misma_base_numeros_distintos():  # C-06
    a, b = obs("Zorvak Quendel #1A.cbz"), obs("Zorvak Quendel #1B.cbz")
    assert a.base == b.base == 1
    assert a.numero_escrito != b.numero_escrito


def test_numeracion_sufijo_nunca_se_marca_como_observacion_de_funcion():  # C-07
    for nombre in ("Zorvak Quendel #12A.cbz", "Zorvak Quendel #12B.cbz", "Zorvak Quendel #12a.cbz"):
        o = obs(nombre)
        assert uno(o, "sufijo").estado == "sin_atribuir"
        assert uno(o, "numero_escrito").estado == "observacion"


# ── D10 rango ────────────────────────────────────────────────────────────────────────────────────

def test_numeracion_rango_con_guion_y_con_a():  # C-08
    r = uno(obs("Zorvak Quendel #12-14.cbz"), "rango")
    assert (r.detalle["inicio"], r.detalle["fin"], r.detalle["separador"]) == ("12", "14", "-")
    r = uno(obs("Zorvak Quendel #12 a 14.cbz"), "rango")
    assert (r.detalle["inicio"], r.detalle["fin"], r.detalle["separador"]) == ("12", "14", "a")
    assert (r.detalle["base_inicio"], r.detalle["base_fin"]) == (12, 14)


def test_numeracion_a_de_rango_no_es_sufijo():  # C-09
    for nombre in ("Zorvak Quendel #12 a 14.cbz", "Zorvak Quendel 12 a 14.cbz"):
        o = obs(nombre)
        assert o.sufijo is None and o.numero_escrito is None, nombre
        assert o.rango is not None, nombre


def test_numeracion_rango_no_infiere_total():  # C-10
    o = obs("Zorvak Quendel #12-14.cbz")
    assert o.entrega is None
    assert "total" not in uno(o, "rango").detalle


# ── D6/D7 tipo y número propio ───────────────────────────────────────────────────────────────────

def test_numeracion_anual_con_numero_propio():  # C-11
    for nombre in ("Zorvak Quendel Anual 2.cbz", "Zorvak Quendel Anual #3.cbz"):
        o = obs(nombre)
        t, p = uno(o, "tipo"), uno(o, "numero_propio")
        assert (t.literal, t.detalle["valor"], t.estado) == ("Anual", "anual", "hipotesis")
        assert p.estado == "hipotesis" and p.literal in ("2", "3")
        assert o.numero_escrito is None, nombre
        assert p.inicio > t.fin - 1, nombre


def test_numeracion_anual_tras_numero_separa_ambos():  # C-12
    o = obs("Zorvak Quendel #12 Anual 1.cbz")
    assert (o.numero_escrito, o.base) == ("12", 12)
    assert (uno(o, "tipo").literal, uno(o, "numero_propio").literal) == ("Anual", "1")


def test_numeracion_especial_con_numero_propio():  # C-13
    o = obs("Zorvak Quendel #12 - Especial Olmeque 2.cbz")
    assert o.numero_escrito == "12"
    assert uno(o, "tipo").detalle["valor"] == "especial"
    assert uno(o, "numero_propio").literal == "2"


# ── D11 entrega, D8 volumen ──────────────────────────────────────────────────────────────────────

def test_numeracion_entrega_n_de_m_y_parte():  # C-14
    e = uno(obs("Zorvak Quendel #12 (1 de 2).cbz"), "entrega")
    assert (e.detalle["parte"], e.detalle["total"], e.estado) == (1, 2, "observacion")
    o = obs("Zorvak Quendel #12 Parte 2.cbz")
    e = uno(o, "entrega")
    assert (e.detalle["parte"], e.detalle["total"]) == (2, None)
    assert uno(o, "tipo").detalle["valor"] == "parte"
    assert o.numero_escrito == "12"


def test_numeracion_volumen_no_es_posicion():  # C-15
    o = obs("Zorvak Quendel Vol 2 #12.cbz")
    assert (o.volumen, o.base, o.posicion) == (2, 12, None)


# ── D1 posición de lectura ───────────────────────────────────────────────────────────────────────

def test_numeracion_posicion_con_separador_es_hipotesis():  # C-16
    for nombre in ("051 - Zorvak #34.cbz", "051. Zorvak #34.cbz", "051.- Zorvak #34.cbz", "051 _ Zorvak #34.cbz"):
        o = obs(nombre)
        p = o.posicion
        assert (p.literal, p.estado, p.detalle["entero"]) == ("051", "hipotesis", 51), nombre
        assert o.base == 34, nombre


def test_numeracion_posicion_sin_separador_queda_sin_atribuir():  # C-17
    for nombre in ("051 Zorvak #34.cbz", "051_Zorvak_34.cbz"):
        o = obs(nombre)
        assert (o.posicion.literal, o.posicion.estado) == ("051", "sin_atribuir"), nombre
        assert o.base == 34, nombre
        assert o.serie == parse_comic_filename(nombre).series, nombre  # no se quita de la serie (7a)


def test_numeracion_posicion_no_toca_el_numero_editorial():  # C-18
    for nombre in ("051 - Zorvak #34.cbz", "0051 - Zorvak #34.cbz", "051 Zorvak #34.cbz"):
        o = obs(nombre)
        assert o.numero_escrito == "34" and o.base == 34, nombre
        assert "51" not in (o.numero_escrito or "")


def test_numeracion_sin_separador_posicion_sin_atribuir_con_sufijo_y_anual():  # C-19a
    o = obs("51 Zorvak #34B Anual 2.cbz")
    assert (o.posicion.literal, o.posicion.estado) == ("51", "sin_atribuir")
    assert (o.numero_escrito, o.sufijo, uno(o, "tipo").detalle["valor"], uno(o, "numero_propio").literal) == ("34B", "B", "anual", "2")
    assert uno(o, "sufijo").estado == "sin_atribuir"
    assert not any("anual" in str(v) for v in uno(o, "sufijo").detalle.values())  # sin relación B ↔ Anual 2


def test_numeracion_con_separador_posicion_hipotesis_con_sufijo_y_anual():  # C-19b
    a, b = obs("51 Zorvak #34B Anual 2.cbz"), obs("51 - Zorvak #34B Anual 2.cbz")
    assert (b.posicion.literal, b.posicion.estado) == ("51", "hipotesis")
    assert firma(a, sin=("posicion_lectura",)) == firma(b, sin=("posicion_lectura",))


# ── Decimales ────────────────────────────────────────────────────────────────────────────────────

def test_numeracion_decimal_con_almohadilla():  # C-20
    for nombre, escrito in (("Zorvak Quendel #12.5.cbz", "12.5"), ("Zorvak Quendel #12,5.cbz", "12,5")):
        o = obs(nombre)
        assert (o.numero_escrito, o.base) == (escrito, 12), nombre
        d = uno(o, "decimal")
        assert (d.literal, d.estado) == (escrito[2:], "sin_atribuir"), nombre


def test_numeracion_decimal_sin_almohadilla_no_es_numero():  # C-21
    o = obs("Zorvak Quendel 12.5.cbz")
    assert o.numero_escrito is None and o.base is None
    assert motivos(o)["12.5"] == "decimal-sin-almohadilla"


# ── Protecciones P1–P7 ───────────────────────────────────────────────────────────────────────────

def test_numeracion_proteccion_anio_no_es_numero():  # C-22
    o = obs("Zorvak Quendel (2011) #12.cbz")
    assert o.base == 12
    a = uno(o, "anio")
    assert (a.literal, a.estado) == ("2011", "observacion")


def test_numeracion_proteccion_anio_pegado_al_titulo():  # C-23
    o = obs("Zorvak Quendel 2099 #12.cbz")
    assert o.base == 12 and not o.de("anio")
    assert motivos(o)["2099"] == "anio-en-titulo"


def test_numeracion_proteccion_aniversario():  # C-24
    o = obs("Zorvak Quendel 30 Aniversario #5.cbz")
    assert o.base == 5
    assert motivos(o)["30"] == "aniversario"
    o = obs("Zorvak Quendel 25th Anniversary #5.cbz")
    assert o.base == 5 and "aniversario" in motivos(o).values()


def test_numeracion_proteccion_token_con_mas():  # C-25
    o = obs("Zorvak X+66 #3.cbz")
    assert o.base == 3
    assert motivos(o)["X+66"] == "token-con-mas"


def test_numeracion_proteccion_numero_de_la_carpeta():  # C-26
    o = obs("Tavira.cbz", carpeta="Zorvak Quendel 12")
    assert o.numero_escrito is None and o.base is None
    c = uno(o, "candidato")
    assert (c.literal, c.origen, c.estado) == ("12", "carpeta", "sin_atribuir")


def test_numeracion_proteccion_cifra_letra_y_letra_suelta():  # C-27
    o = obs("Zorvak Quendel 3D #07.cbz")
    assert (o.base, o.sufijo) == (7, None)
    assert motivos(o)["3D"] == "cifra-letra-en-titulo"
    o = obs("Zorvak Quendel A Tavira #07.cbz")
    assert (o.base, o.sufijo) == (7, None)


def test_numeracion_proteccion_corchetes_ajenos():  # C-28
    casos = {
        "Zorvak #12 (1080p).cbz": ("1080p", "resolucion"),
        "Zorvak #12 (32 pág).cbz": ("32 pág", "paginas"),
        "Zorvak #12 [Scan 05].cbz": ("05", "etiqueta-con-cifra"),
    }
    for nombre, (literal, motivo) in casos.items():
        o = obs(nombre)
        assert o.base == 12 and not o.numeraciones_secundarias, nombre
        assert motivos(o)[literal] == motivo, nombre


def test_numeracion_conflicto_de_protecciones_gana_no_extraer():  # C-29
    o = obs("Zorvak Quendel 2000AD #07.cbz")
    assert o.base == 7 and not o.de("anio")
    assert motivos(o)["2000AD"] == "cifra-letra-en-titulo"


def test_numeracion_descartados_con_motivo():  # C-30
    esperados = {
        "Zorvak Quendel 3D #07.cbz": "3D",
        "Zorvak Quendel 30 Aniversario #5.cbz": "30",
        "Zorvak X+66 #3.cbz": "X+66",
        "Zorvak Quendel 2099 #12.cbz": "2099",
        "Zorvak Quendel 12.5.cbz": "12.5",
        "Zorvak #03 (300 dpi).cbz": "300 dpi",
        "Jamás Quendel 20 años.cbz": "20",
    }
    for nombre, literal in esperados.items():
        d = motivos(obs(nombre))
        assert d.get(literal), (nombre, d)


# ── Forma de la salida (estado, fragmento, origen) ──────────────────────────────────────────────

NOMBRES_FORMA = (
    "Zorvak Quendel #12A.cbz", "051 Zorvak #34B - Anual 2 (1998).cbz", "Zorvak #03 (acumulado 122).cbz",
    "Zorvak Quendel 3D #07.cbz", "Zorvak Quendel #12 (1 de 2).cbz", "Zorvak #049-051a.cbz",
)


def test_numeracion_estado_y_fragmento_en_cada_observacion():  # C-31
    for nombre in NOMBRES_FORMA:
        o = obs(nombre)
        assert o.expresiones, nombre
        for e in o.expresiones:
            assert e.estado in ESTADOS and e.literal and e.origen in ("nombre", "carpeta", "carpeta_superior"), (nombre, e)


def test_numeracion_estados_pertenecen_al_vocabulario_cerrado():  # C-32
    mod = importlib.import_module("zascarr.core.numeracion")
    assert {e.value for e in mod.Estado} == ESTADOS
    for nombre in NOMBRES_FORMA:
        assert {e.estado for e in obs(nombre).expresiones} <= ESTADOS


def _importaciones(ruta: Path) -> set[str]:
    nombres: set[str] = set()
    for n in ast.walk(ast.parse(ruta.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Import):
            nombres |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            nombres.add(n.module or "")
    return nombres


def test_numeracion_es_pura_sin_io():  # C-33
    texto = FUENTE.read_text(encoding="utf-8")
    prohibidas = ("sqlalchemy", "httpx", "requests", "asyncio", "pathlib", "os", "subprocess", "shutil", "socket")
    assert not [m for m in _importaciones(FUENTE) if m.split(".")[0] in prohibidas]
    assert not re.search(r"\bopen\(|\.read_text\(|\.read_bytes\(|\.write_", texto)


def test_numeracion_no_cambia_parse_comic_filename():  # C-34
    instantanea = json.loads(INSTANTANEA.read_text(encoding="utf-8"))["casos"]
    assert len(instantanea) == 41
    for caso in instantanea:
        antes = asdict(parse_comic_filename(caso["nombre"], caso["carpeta"]))
        obs(caso["nombre"], caso["carpeta"])  # la observación se ejecuta entre medias
        despues = asdict(parse_comic_filename(caso["nombre"], caso["carpeta"]))
        assert antes == despues == caso["parseo"], caso["id"]


def test_parse_comic_filename_coincide_con_la_instantanea_int7a():  # guarda de regresión (verde ya hoy)
    for caso in json.loads(INSTANTANEA.read_text(encoding="utf-8"))["casos"]:
        assert asdict(parse_comic_filename(caso["nombre"], caso["carpeta"])) == caso["parseo"], caso["id"]


def test_numeracion_base_coincide_con_issue_number_en_casos_correctos():  # C-35
    corpus = cp.cargar_corpus()["casos"]
    defectos = {c["id"] for c in corpus if c["tipo"] in ("defecto", "sin_acreditar")}
    comprobados = 0
    for caso in corpus:
        if caso["id"] in defectos:
            continue
        numero = parse_comic_filename(caso["nombre"], caso.get("carpeta")).issue_number
        if not numero:
            continue
        entero = int(re.match(r"\d+", numero).group())
        assert obs(caso["nombre"], caso.get("carpeta")).base == entero, (caso["id"], numero)
        comprobados += 1
    assert comprobados >= 15


def test_numeracion_serializa_a_json_sin_rutas():  # C-36
    o = obs("Zorvak Quendel 12.cbz", carpeta="Raiz (Panini)/Zorvak Quendel 7")
    texto = json.dumps(o.a_dict(), ensure_ascii=False)
    assert json.loads(texto)
    assert "Raiz" not in texto and "Panini" not in texto and "/" not in texto and ".cbz" not in texto


def test_numeracion_no_vincula_ni_crea_ni_persiste():  # C-37
    texto = FUENTE.read_text(encoding="utf-8")
    assert not [m for m in _importaciones(FUENTE) if "models" in m or "services" in m or "db" in m.split(".")]
    assert not re.search(r"\b(session|commit|execute|issue_id|add\()", texto)


def test_numeracion_nombres_del_corpus_son_sinteticos():  # C-38
    vocab = cp.cargar_vocabulario()
    fuente = Path(__file__).read_text(encoding="utf-8")
    nombres = set(re.findall(r'"([^"\n]*\.cbz)"', fuente)) | set(re.findall(r'f"([^"{\n]*\.cbz)"', fuente))
    assert len(nombres) > 40
    permitidas = {p.lower() for p in PALABRAS_FICTICIAS} | set(vocab["estructurales"]) | {
        # lista cerrada de la propia especificación (§4.1, §3.3, §3.4): palabras de función, no de serie
        "anual", "annual", "especial", "special", "avance", "preview", "sneak", "peek", "variante", "variant",
        "recopilacion", "pack", "parte", "part", "bonus", "book", "aniversario", "anniversary", "acumulado",
        "etapa", "portada", "dpi", "paginas", "pag", "scan", "forces", "years", "anos", "jamas", "anualidad",
        "specialty", "n", "th", "ad", "de", "x", "catwoman", "men", "etiqueta", "ppp", "p", "sin", "numero",
    }
    import unicodedata
    for nombre in nombres:
        limpio = unicodedata.normalize("NFD", nombre.removesuffix(".cbz").lower())
        limpio = "".join(c for c in limpio if not unicodedata.combining(c))
        for palabra in re.findall(r"(?<![a-z\d])[a-z]+", limpio):  # las letras pegadas a una cifra son sufijos
            if len(palabra) == 1:
                continue
            assert palabra in permitidas, (nombre, palabra)
        assert "/" not in nombre and len(nombre) <= 120


def test_numeracion_nunca_atribuye_en_la_carpeta():  # C-39
    o = obs("Tavira.cbz", carpeta="Raiz 7/Zorvak Quendel 12")
    assert o.numero_escrito is None and o.base is None
    assert {e.origen for e in o.de("candidato")} == {"carpeta", "carpeta_superior"}
    assert all(e.estado == "sin_atribuir" for e in o.de("candidato"))
    assert not o.de("numero_escrito") and not o.de("base")


# ── Tupla completa como fuente (F) ───────────────────────────────────────────────────────────────

def test_numeracion_tupla_completa_es_la_fuente():  # C-41
    mod = importlib.import_module("zascarr.core.numeracion")
    assert {f.name for f in fields(mod.NumeracionObservada)} == {"serie", "expresiones"}
    o = obs("051 Zorvak #34B - Anual 2 (1998).cbz")
    assert isinstance(o.expresiones, tuple)
    assert o.numero_escrito == uno(o, "numero_escrito").literal
    assert o.base == uno(o, "base").detalle["entero"]
    assert o.sufijo == uno(o, "sufijo").literal
    assert o.posicion == uno(o, "posicion_lectura")
    assert o.tipo_sugerido == uno(o, "tipo") and o.numero_propio == uno(o, "numero_propio")
    assert o.anio == uno(o, "anio")
    assert set(o.de("rango")) == set(o.de("entrega")) == set()


def test_numeracion_expresion_lleva_literal_posiciones_origen_funcion_estado_regla():  # C-42
    mod = importlib.import_module("zascarr.core.numeracion")
    assert {f.name for f in fields(mod.Expresion)} >= {"literal", "inicio", "fin", "origen", "funcion_candidata", "estado", "regla"}
    for nombre in NOMBRES_FORMA:
        for e in obs(nombre).expresiones:
            assert isinstance(e.regla, str) and e.regla and 0 <= e.inicio < e.fin, (nombre, e)


def test_numeracion_posiciones_coinciden_con_el_nombre():  # C-43
    for nombre in NOMBRES_FORMA + ("Zorvak #03 (99 páginas).cbz", "Zorvak Quendel #12 Recopilación.cbz"):
        for e in obs(nombre).expresiones:
            assert nombre[e.inicio:e.fin] == e.literal, (nombre, e)
    carpeta = "Raiz 7/Zorvak Quendel 12 (1957)"
    for e in obs("Tavira.cbz", carpeta=carpeta).expresiones:
        assert carpeta[e.inicio:e.fin] == e.literal, e


def test_numeracion_ejemplo_completo_051_34b_anual_2_1998():  # C-44
    o = obs("051 Zorvak #34B - Anual 2 (1998).cbz")
    assert [(e.literal, e.inicio, e.fin, e.funcion_candidata, e.estado) for e in o.expresiones] == [
        ("051", 0, 3, "posicion_lectura", "sin_atribuir"),
        ("34B", 12, 15, "numero_escrito", "observacion"),
        ("34", 12, 14, "base", "observacion"),
        ("B", 14, 15, "sufijo", "sin_atribuir"),
        ("Anual", 18, 23, "tipo", "hipotesis"),
        ("2", 24, 25, "numero_propio", "hipotesis"),
        ("1998", 27, 31, "anio", "observacion"),
    ]


# ── Cifras entre paréntesis (G, J, K) ────────────────────────────────────────────────────────────

def test_numeracion_cifra_entre_parentesis_es_secundaria():  # C-45
    o = obs("Zorvak #03 (122).cbz")
    assert o.base == 3
    s = uno(o, "numeraciones_secundarias")
    assert (s.literal, s.estado) == ("122", "sin_atribuir")


def test_numeracion_secundario_no_entra_en_el_numero_editorial():  # C-46
    o = obs("Zorvak #03 (122).cbz")
    assert o.numero_escrito == "03" and o.base == 3 and "122" not in str(o.numero_escrito)
    assert uno(o, "base").literal == "03"


def test_numeracion_parentesis_con_anio_o_n_de_m_no_es_secundario():  # C-47
    o = obs("Zorvak #03 (1998).cbz")
    assert o.anio.literal == "1998" and not o.numeraciones_secundarias
    o = obs("Zorvak #03 (1 de 2).cbz")
    assert o.entrega is not None and not o.numeraciones_secundarias
    o = obs("Zorvak #03 (Vol 2).cbz")
    assert o.volumen == 2 and not o.numeraciones_secundarias


# ── Vocabulario cerrado (A2) ─────────────────────────────────────────────────────────────────────

def test_numeracion_bonus_book_es_contenido_adicional_no_complementaria():  # C-48
    t = uno(obs("Zorvak #12 - Bonus Book.cbz"), "tipo")
    assert (t.literal, t.detalle["valor"], t.estado) == ("Bonus Book", "contenido_adicional", "hipotesis")


def test_numeracion_vocabulario_palabras_completas_insensible_y_literal():  # C-49
    casos = {
        "Zorvak #12 ANNUAL.cbz": ("ANNUAL", "anual"), "Zorvak #12 Preview.cbz": ("Preview", "avance"),
        "Zorvak #12 Sneak Peek.cbz": ("Sneak Peek", "avance"), "Zorvak #12 RECOPILACION.cbz": ("RECOPILACION", "recopilacion"),
        "Zorvak #12 Recopilación.cbz": ("Recopilación", "recopilacion"), "Zorvak #12 Variant.cbz": ("Variant", "variante"),
    }
    for nombre, (literal, valor) in casos.items():
        t = uno(obs(nombre), "tipo")
        assert (t.literal, t.detalle["valor"]) == (literal, valor), nombre
    for nombre in ("Zorvak #12 Anualidad.cbz", "Zorvak #12 Specialty.cbz"):
        assert not obs(nombre).de("tipo"), nombre


def test_numeracion_expresion_ambigua_queda_en_el_titulo():  # C-50
    for nombre in ("Zorvak Special Forces #3.cbz", "Zorvak Quendel Anual.cbz"):
        o = obs(nombre)
        assert not o.de("tipo"), nombre
    assert obs("Zorvak Special Forces #3.cbz").base == 3


def test_numeracion_separador_punto_guion_es_hipotesis():  # C-51
    assert obs("051.- Zorvak #34.cbz").posicion.estado == "hipotesis"


def test_numeracion_prefijo_sin_separador_y_sin_otro_numero_son_pistas():  # C-52
    o = obs("051_Zorvak_34.cbz")
    assert o.posicion.estado == "sin_atribuir"
    o = obs("051 - Zorvak.cbz")
    assert o.posicion is None
    c = uno(o, "candidato")
    assert (c.literal, c.estado) == ("051", "sin_atribuir")


def test_numeracion_prefijo_decimal_es_decimal_protegido():  # C-53
    o = obs("051.5 Zorvak #34.cbz")
    d = uno(o, "decimal")
    assert (d.literal, d.estado) == ("051.5", "sin_atribuir")
    assert o.posicion is None and o.base == 34


def test_numeracion_numero_inicial_aislado_candidato_sin_funcion():  # C-54
    o = obs("34 - Zorvak.cbz")
    c = uno(o, "candidato")
    assert (c.literal, c.estado) == ("34", "sin_atribuir")
    assert o.posicion is None and o.numero_escrito is None


# ── Rango con sufijo final (A4) ──────────────────────────────────────────────────────────────────

def test_numeracion_rango_con_sufijo_final_unido_al_extremo():  # C-55
    r = uno(obs("Zorvak #049-051a.cbz"), "rango")
    assert {k: r.detalle[k] for k in ("inicio", "fin", "base_inicio", "base_fin", "sufijo_fin", "funcion_sufijo")} == {
        "inicio": "049", "fin": "051a", "base_inicio": 49, "base_fin": 51, "sufijo_fin": "a", "funcion_sufijo": "sin_atribuir"}


def test_numeracion_rango_no_genera_numeros_intermedios():  # C-56
    o = obs("Zorvak #049-051a.cbz")
    assert not o.de("numero_escrito") and not o.de("base") and not o.de("sufijo")
    assert {e.literal for e in o.expresiones} == {"049-051a"}


# ── Límites (I, §11) ─────────────────────────────────────────────────────────────────────────────

def test_numeracion_observacion_sintactica_no_acredita_numero_editorial():  # C-57
    mod = importlib.import_module("zascarr.core.numeracion")
    campos = {f.name for f in fields(mod.Expresion)} | {f.name for f in fields(mod.NumeracionObservada)}
    assert not [c for c in campos if re.search(r"acredit|editorial|confirm|verific", c)]
    d = json.dumps(obs("Zorvak #34B.cbz").a_dict(), ensure_ascii=False)
    assert not re.search(r"acredit|confirmad", d)


def test_numeracion_no_depende_de_ningun_pendiente_0b():  # C-58
    permitidas = {"__future__", "re", "unicodedata", "dataclasses", "enum", "typing", "collections.abc",
                  "zascarr.utils.naming", "zascarr.core.interpretaciones"}
    assert _importaciones(FUENTE) <= permitidas
    assert "adjudic" not in FUENTE.read_text(encoding="utf-8").lower()


# ── Varias numeraciones (J) ──────────────────────────────────────────────────────────────────────

def test_numeracion_secundarias_son_lista_sin_atribuir_con_origen_nombre():  # C-59
    o = obs("Zorvak #03 (99).cbz")
    assert [s.literal for s in o.numeraciones_secundarias] == ["99"]
    s = o.numeraciones_secundarias[0]
    assert (s.estado, s.origen, s.funcion_candidata) == ("sin_atribuir", "nombre", "numeraciones_secundarias")
    d = [x for x in o.a_dict()["expresiones"] if x["funcion_candidata"] == "numeraciones_secundarias"]
    assert [(x["literal"], x["estado"], x["origen"]) for x in d] == [("99", "sin_atribuir", "nombre")]


def test_numeracion_mismo_numero_distinto_secundario_son_observaciones_distintas():  # C-60
    a, b = obs("Zorvak #03 (99).cbz"), obs("Zorvak #03 (122).cbz")
    assert (a.numero_escrito, a.base) == (b.numero_escrito, b.base) == ("03", 3)
    assert a != b and a.a_dict() != b.a_dict()


def test_numeracion_no_sugiere_copias_por_compartir_numero_escrito():  # C-61
    for nombre in ("Zorvak #03 (99).cbz", "Zorvak #03 (122).cbz"):
        texto = json.dumps(obs(nombre).a_dict(), ensure_ascii=False).lower()
        assert not re.search(r"copia|duplicad|mismo|igual|equivalen", texto), nombre


def test_numeracion_alternativa_es_funcion_candidata_nunca_hecho():  # C-62
    for nombre in ("Zorvak #03 (acumulado 122).cbz", "Zorvak #03 (etapa 2, n. 3).cbz", "Zorvak #03 (portada 7).cbz", "Zorvak #03 (99).cbz"):
        o = obs(nombre)
        alt = o.numeracion_editorial_alternativa
        if alt is not None:
            assert alt.detalle["valor"] in {"acumulada", "de_etapa", "de_portada"} and alt.estado == "sin_atribuir", nombre
    a = obs("Zorvak #03 (acumulado 122).cbz")
    assert a.numeracion_editorial_alternativa.detalle["valor"] == "acumulada"
    assert [s.literal for s in a.numeraciones_secundarias] == ["122"]
    e = obs("Zorvak #03 (etapa 2, n. 3).cbz")
    assert e.numeracion_editorial_alternativa.detalle["valor"] == "de_etapa"
    assert [s.literal for s in e.numeraciones_secundarias] == ["2", "3"]
    assert e.base == 3


def test_numeracion_alternativa_solo_con_regla_de_vocabulario():  # C-63
    for nombre in ("Zorvak #03 (122).cbz", "Zorvak #03 (acumulado).cbz", "Zorvak #03 (99 Tavira).cbz"):
        assert obs(nombre).numeracion_editorial_alternativa is None, nombre
    assert obs("Zorvak #03 (acumulado 122).cbz").numeracion_editorial_alternativa.regla.startswith("ALT-")


def test_numeracion_doble_numeracion_portada_y_acumulada():  # C-64
    a, b = obs("Zorvak #03 (acumulado 122).cbz"), obs("Zorvak #122.cbz")
    assert (a.base, b.base) == (3, 122)
    assert a.a_dict() != b.a_dict()
    assert a.numeraciones_secundarias[0].literal == b.numero_escrito == "122"
    assert not b.numeraciones_secundarias  # no se igualan: ninguna lleva referencia a la otra


def test_numeracion_reinicio_de_etapa_no_deduce_orden():  # C-65
    a, b = obs("Quendel #01 (etapa 2).cbz"), obs("Quendel #24 (etapa 1).cbz")
    assert (a.base, b.base) == (1, 24)
    assert a.numeracion_editorial_alternativa.detalle["valor"] == b.numeracion_editorial_alternativa.detalle["valor"] == "de_etapa"
    texto = json.dumps([a.a_dict(), b.a_dict()]).lower()
    assert not re.search(r"orden|equivalen|anterior|siguiente", texto)


# ── Enmienda K: cifra con texto dentro del paréntesis ────────────────────────────────────────────

def test_numeracion_secundaria_con_texto_en_parentesis_se_conserva_sin_atribuir():  # C-66
    o = obs("Zorvak #03 (99 Tavira).cbz")
    s = uno(o, "numeraciones_secundarias")
    assert (s.literal, s.estado, s.origen) == ("99", "sin_atribuir", "nombre")
    assert o.base == 3
    assert not any("Tavira" in e.literal for e in o.expresiones)  # la palabra no se interpreta ni atribuye


def test_numeracion_anio_con_texto_en_parentesis_es_anio_candidato():  # C-67
    o = obs("Zorvak #03 (1999 Tavira).cbz")
    assert o.anio.literal == "1999"
    assert not o.numeraciones_secundarias


def test_numeracion_paginas_en_parentesis_se_descarta():  # C-68
    o = obs("Zorvak #03 (99 páginas).cbz")
    assert not o.numeraciones_secundarias and o.base == 3
    assert motivos(o)["99 páginas"] == "paginas"


def test_numeracion_resolucion_en_parentesis_se_descarta():  # C-69
    o = obs("Zorvak #03 (300 dpi).cbz")
    assert not o.numeraciones_secundarias and o.base == 3
    assert motivos(o)["300 dpi"] == "resolucion"


# ── V1: lo pendiente de 0B se abstiene ───────────────────────────────────────────────────────────

def test_numeracion_sin_atribuir_no_se_resuelve_por_defecto():  # C-40
    pendientes = (
        "Zorvak Quendel #12 Avance.cbz", "Zorvak Quendel #0.cbz", "Zorvak Quendel #12B.cbz", "Zorvak Quendel #12B Tavira.cbz",
        "Zorvak Quendel #12 Especial.cbz", "Olmeque Especial 3 de 5.cbz", "Zorvak Quendel #12a (1 de 2).cbz",
        "Zorvak Quendel #12-A.cbz", "Zorvak Quendel #12 Variante B.cbz", "Zorvak Quendel #12 [Recopilación Aficionados].cbz",
        "051 Zorvak Quendel #34.cbz", "51 Zorvak Quendel #34B Anual 2.cbz", "Zorvak #03 (acumulado 122).cbz",
    )
    semanticas = {"posicion_lectura", "sufijo", "tipo", "numero_propio", "numeraciones_secundarias",
                  "numeracion_editorial_alternativa", "candidato", "decimal"}
    vistas = 0
    for nombre in pendientes:
        for e in obs(nombre).expresiones:
            if e.funcion_candidata in semanticas:
                assert e.estado in ("hipotesis", "sin_atribuir"), (nombre, e)
                vistas += 1
    assert vistas >= 8


# ── Contrato de fragmento (§3.6) ─────────────────────────────────────────────────────────────────

def _numeracion():
    return importlib.import_module("zascarr.core.numeracion")


def test_numeracion_fragmento_contrato_literal_inicio_fin_tipo():  # C-70
    mod = _numeracion()
    assert {f.name for f in fields(mod.Fragmento)} == {"literal", "inicio", "fin", "tipo"}
    texto = "Zorvak #12A (1 de 2)"
    fr = mod.fragmentar(texto)
    assert fr[0].inicio == 0 and fr[-1].fin == len(texto)
    for previo, f in zip(fr, fr[1:], strict=False):
        assert f.inicio == previo.fin  # sin huecos ni solapes
    for f in fr:
        assert texto[f.inicio:f.fin] == f.literal and f.tipo in {"digitos", "letras", "espacio", "simbolo"}
    assert [(f.literal, f.tipo) for f in fr if f.literal in {"12", "A", "#", " "}][:4] == [
        (" ", "espacio"), ("#", "simbolo"), ("12", "digitos"), ("A", "letras")]


def test_numeracion_capa_de_reglas_no_conoce_al_productor_de_fragmentos():  # C-71
    mod = _numeracion()
    nombre = "051 - Zorvak #34B Anual 2 (1998).cbz"

    def uno_a_uno(texto: str):  # otro productor válido: cada carácter no alfanumérico, un fragmento
        salida = []
        for f in mod.fragmentar(texto):
            if f.tipo in ("espacio", "simbolo"):
                salida += [mod.Fragmento(c, f.inicio + i, f.inicio + i + 1, f.tipo) for i, c in enumerate(f.literal)]
            else:
                salida.append(f)
        return tuple(salida)

    base = mod.observar_numeracion(nombre)
    assert mod.observar_numeracion(nombre, lexer=uno_a_uno) == base
    malos = (
        lambda t: (mod.Fragmento("x", 0, 1, "letras"),),  # no cubre el texto
        lambda t: (mod.Fragmento(t[:-1], 0, len(t), "letras"),),  # literal que no coincide
        lambda t: (mod.Fragmento(t, 0, len(t), "otro"),),  # tipo fuera del conjunto cerrado
    )
    for lexer in malos:
        with pytest.raises(ValueError):
            mod.observar_numeracion(nombre, lexer=lexer)
    clase = next(n for n in ast.parse(FUENTE.read_text(encoding="utf-8")).body if isinstance(n, ast.ClassDef) and n.name == "_Observador")
    assert not [n for n in ast.walk(clase) if isinstance(n, ast.Name) and n.id == "fragmentar"]


def test_numeracion_fragmentos_individuales_exactos():  # C-72
    mod = _numeracion()
    assert [f.literal for f in mod.fragmentar("Zorvak #12-14") if f.tipo == "digitos"] == ["12", "14"]
    assert [f.literal for f in mod.fragmentar("Zorvak #3 (1 de 2)") if f.tipo == "digitos"] == ["3", "1", "2"]
    assert uno(obs("Zorvak #12-14.cbz"), "rango").literal == "12-14"  # una sola expresión
    assert uno(obs("Zorvak #3 (1 de 2).cbz"), "entrega").literal == "1 de 2"
