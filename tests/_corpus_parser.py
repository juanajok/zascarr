# ruff: noqa: E501
"""BL-INT5: ayudante del corpus de regresión del parser y del piloto (solo pruebas).

Sin matcher real, sin BD y sin abrir ficheros fuera de `tests/corpus/`. `decidir` es un objeto mínimo
con `series_id`, `issue_id` y `status`, como el que consume `evaluar`.
Especificación: `docs/design/especificacion-corpus-regresion-parser.md`.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests._banco_interpretaciones import PALABRAS_FICTICIAS
from zascarr.core.interpretaciones import _norm, evaluar, interpretar
from zascarr.utils.naming import parse_comic_filename

DIR_CORPUS = Path(__file__).parent / "corpus"
RUTA_CORPUS = DIR_CORPUS / "parser-v1.json"
RUTA_HUELLA = DIR_CORPUS / "parser-v1.sha256"
RUTA_VOCABULARIO = DIR_CORPUS / "vocabulario-v1.json"

PROCEDENCIAS = ("real-anonimizado", "sintetico")
TIPOS = ("correcto", "negativo", "defecto", "sin_acreditar")
OBLIGATORIAS = {"id", "procedencia", "familia", "tipo", "nombre", "nota"}
OPCIONALES = {"carpeta", "catalogo", "vinculable", "correcto", "actual_conocido"}
CAPAS = {
    "parseo": {"titulo", "subtitulo", "numero", "volumen", "anio", "total"},
    "piloto": {"tipo", "numero", "alternativas", "copia", "veredicto"},
}
OPERADORES = ("_incluye", "_excluye")
RETENIDOS_NO = ("candidata", "copia_distinta")
TOPE_CASOS = 120
RAICES_PROHIBIDAS = frozenset({"media", "wdelements", "tebeos", "datos", "documentos"})


def sha256_de(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def cargar_vocabulario(ruta: Path = RUTA_VOCABULARIO) -> dict:
    return json.loads(ruta.read_text(encoding="utf-8"))


# --- Carga y validación -------------------------------------------------------------------------

def _campos_de_capa(capa: str, valores: dict, id_: str) -> None:
    for clave in valores:
        base = clave
        for op in OPERADORES:
            if clave.endswith(op):
                base = clave[: -len(op)]
        if base not in CAPAS[capa]:
            raise ValueError(f"{id_}: campo desconocido {capa}.{clave}")


def validar_caso(caso: dict, notas: set[str] | None = None) -> None:
    """Rechaza (ValueError) un caso fuera del esquema (§3.2, §3.3)."""
    id_ = str(caso.get("id", "?"))
    claves = set(caso)
    if not OBLIGATORIAS <= claves:
        raise ValueError(f"{id_}: faltan claves {sorted(OBLIGATORIAS - claves)}")
    if claves - OBLIGATORIAS - OPCIONALES:
        raise ValueError(f"{id_}: claves fuera del esquema {sorted(claves - OBLIGATORIAS - OPCIONALES)}")
    if not re.fullmatch(r"C-\d{3}", id_):
        raise ValueError(f"{id_}: id no ordinal")
    if caso["procedencia"] not in PROCEDENCIAS:
        raise ValueError(f"{id_}: procedencia no válida")
    if caso["tipo"] not in TIPOS:
        raise ValueError(f"{id_}: tipo no válido")
    if notas is not None and caso["nota"] not in notas:
        raise ValueError(f"{id_}: nota no está en el vocabulario")
    t = caso["tipo"]
    tiene_c, tiene_a = "correcto" in caso, "actual_conocido" in caso
    if t in ("correcto", "negativo") and (not tiene_c or tiene_a):
        raise ValueError(f"{id_}: {t} exige correcto y no admite actual_conocido")
    if t == "defecto" and not (tiene_c and tiene_a):
        raise ValueError(f"{id_}: defecto exige correcto y actual_conocido")
    if t == "sin_acreditar" and (tiene_c or not tiene_a):
        raise ValueError(f"{id_}: sin_acreditar exige actual_conocido y no admite correcto")
    for clave in ("correcto", "actual_conocido"):
        for capa, valores in caso.get(clave, {}).items():
            if capa not in CAPAS:
                raise ValueError(f"{id_}: capa desconocida {capa}")
            _campos_de_capa(capa, valores, id_)
        if clave in caso and not any(caso[clave].values()):
            raise ValueError(f"{id_}: {clave} sin ningún campo")


def cargar_corpus(ruta: Path = RUTA_CORPUS, validar: bool = True) -> dict:
    corpus = json.loads(ruta.read_text(encoding="utf-8"))
    ids = [c.get("id") for c in corpus["casos"]]
    if len(ids) != len(set(ids)):
        raise ValueError("ids repetidos")
    if validar:
        notas = set(cargar_vocabulario()["notas"])
        for caso in corpus["casos"]:
            validar_caso(caso, notas)
    return corpus


# --- Vocabulario cerrado (§3.4) -----------------------------------------------------------------

def _textos(caso: dict) -> list[tuple[str, str]]:
    """(campo, texto) de todo lo que debe pasar la prueba estática."""
    salida: list[tuple[str, str]] = [("nombre", re.sub(r"\.(cbz|cbr|cb7|pdf|epub)$", "", caso["nombre"], flags=re.I))]
    if caso.get("carpeta"):
        salida.append(("carpeta", caso["carpeta"]))
    cat = caso.get("catalogo") or {}
    salida += [("catalogo", s["titulo"]) for s in cat.get("series", [])]
    salida += [("catalogo", s["editorial"]) for s in cat.get("series", []) if s.get("editorial")]
    salida += [("catalogo", e) for e in cat.get("editoriales", [])]
    for clave in ("correcto", "actual_conocido"):
        parseo = (caso.get(clave) or {}).get("parseo", {})
        for campo in ("titulo", "subtitulo"):
            if isinstance(parseo.get(campo), str):
                salida.append((clave, parseo[campo]))
    return salida


def palabras_fuera_de_vocabulario(caso: dict, vocab: dict) -> list[str]:
    """Problemas estáticos del caso: palabras fuera de lista, rutas y raíces. Nombra id y palabra, nunca el texto."""
    permitidas = {_norm(p) for p in PALABRAS_FICTICIAS} | {_norm(p) for p in vocab["estructurales"]}
    titulos = [_norm(t) for t in vocab["titulos_publicos"]]
    problemas: list[str] = []
    id_ = caso["id"]
    if "/" in caso["nombre"] or "\\" in caso["nombre"]:
        problemas.append(f"{id_}: separador de ruta en el nombre")
    if (caso.get("carpeta") or "").startswith(("/", "\\")):
        problemas.append(f"{id_}: carpeta con raíz absoluta")
    if len(caso["nombre"]) > 120:
        problemas.append(f"{id_}: nombre de más de 120 caracteres")
    ajenas = 0
    for campo, texto in _textos(caso):
        n = _norm(texto)
        for t in titulos:
            n = re.sub(rf"\b{re.escape(t)}\b", " ", n)
        for hallazgo in re.finditer(r"[a-z]+", n):
            palabra = hallazgo.group()
            if len(palabra) == 1 and hallazgo.start() and n[hallazgo.start() - 1].isdigit():
                continue  # sufijo de una letra pegado a una cifra («38b», «601x»)
            if palabra in RAICES_PROHIBIDAS:
                problemas.append(f"{id_}: raíz prohibida «{palabra}» en {campo}")
            elif palabra in permitidas:
                continue
            elif palabra.startswith("x") and palabra[1:] in permitidas:
                continue
            else:
                problemas.append(f"{id_}: palabra fuera de lista «{palabra}» en {campo}")
                ajenas += 1
    if ajenas > 6:
        problemas.append(f"{id_}: más de 6 palabras fuera de lista")
    return problemas


# --- Ejecución de las capas ----------------------------------------------------------------------

def _decidir_con(catalogo: dict):
    series = {s["titulo"]: s for s in (catalogo or {}).get("series", [])}

    def decidir(interp):
        if interp.titulo not in series:
            return SimpleNamespace(series_id=None, issue_id=None, status="unsorted")
        return SimpleNamespace(series_id=interp.titulo, issue_id=f"{interp.titulo}#{interp.numero or ''}",
                               status="direct")
    return decidir, (lambda sid: series.get(sid, {}).get("editorial"))


def ejecutar(caso: dict) -> dict:
    """Lo que el código produce hoy para el caso, con la forma de `correcto`."""
    nombre, carpeta = caso["nombre"], caso.get("carpeta")
    catalogo = caso.get("catalogo") or {}
    editoriales = tuple(catalogo.get("editoriales", ()))
    p = parse_comic_filename(nombre, carpeta)
    lecturas = interpretar(nombre, carpeta, editoriales)
    alternativas: list[str] = []
    for i in lecturas:
        if i.numero and i.numero not in alternativas:
            alternativas.append(i.numero)
    decidir, publisher_de = _decidir_con(catalogo)
    [v] = evaluar([nombre], carpeta=carpeta, decidir=decidir, publisher_de=publisher_de, editoriales=editoriales)
    return {
        "parseo": {"titulo": p.series, "subtitulo": p.subtitulo or None, "numero": p.issue_number or None,
                   "volumen": p.volume, "anio": p.year, "total": p.issue_count},
        "piloto": {"tipo": lecturas[0].tipo.value, "numero": lecturas[0].numero, "alternativas": alternativas,
                   "copia": lecturas[0].copia.value, "veredicto": v.veredicto.value},
    }


def _igual(esperado: Any, observado: Any) -> bool:
    if isinstance(esperado, list):
        return sorted(map(str, esperado)) == sorted(map(str, observado or []))
    return esperado == observado


def diferencias(esperado: dict, observado: dict) -> list[str]:
    """Campos acreditados que no coinciden. Un campo ausente de `esperado` no se afirma (§3.2)."""
    dif: list[str] = []
    for capa, campos in esperado.items():
        for clave, valor in campos.items():
            obs = observado[capa]
            if clave.endswith("_incluye"):
                base = clave[: -len("_incluye")]
                if not set(map(str, valor)) <= set(map(str, obs[base] or [])):
                    dif.append(f"{capa}.{clave}")
            elif clave.endswith("_excluye"):
                base = clave[: -len("_excluye")]
                actual = obs[base] if isinstance(obs[base], list) else [obs[base]]
                if set(map(str, valor)) & set(map(str, actual)):
                    dif.append(f"{capa}.{clave}")
            elif not _igual(valor, obs[clave]):
                dif.append(f"{capa}.{clave}")
    return dif


def marca_xfail(caso: dict):
    return pytest.mark.xfail(strict=True, raises=AssertionError,
                             reason=f"BL-INT5 {caso['id']}: {caso['nota']}")


# --- Informe de cambios y métricas (§3.5, §3.7) ---------------------------------------------------

def _razon(n: int, d: int) -> dict:
    return {"numerador": n, "denominador": d, "valor": (n / d) if d else None,
            "sin_casos_evaluables": d == 0}


def informe_de_cambios(casos: list[dict], ejecutor=ejecutar) -> dict:
    c: Counter = Counter()
    for caso in casos:
        obs = ejecutor(caso)
        t = caso["tipo"]
        if t in ("correcto", "negativo"):
            c["protegidos"] += 1
            c["regresiones"] += bool(diferencias(caso["correcto"], obs))
        elif t == "defecto":
            c["defectos"] += 1
            if not diferencias(caso["correcto"], obs):
                c["arreglados"] += 1
            elif diferencias(caso["actual_conocido"], obs):
                c["cambiados_sin_arreglar"] += 1
        else:
            c["sin_acreditar"] += 1
            c["sin_acreditar_cambiados"] += bool(diferencias(caso["actual_conocido"], obs))
    claves = ("protegidos", "regresiones", "defectos", "arreglados", "cambiados_sin_arreglar",
              "sin_acreditar", "sin_acreditar_cambiados")
    return {**{k: c[k] for k in claves}, "tasa_de_regresion": _razon(c["regresiones"], c["protegidos"])}


def _metricas(casos: list[dict], ejecutor) -> dict:
    n: Counter = Counter()
    d: Counter = Counter()
    for caso in casos:
        if "correcto" not in caso:
            continue
        exp, obs = caso["correcto"], ejecutor(caso)
        ep, op = exp.get("parseo", {}), obs["parseo"]
        epi, opi = exp.get("piloto", {}), obs["piloto"]
        if "numero" in ep:
            d["exactitud_numero"] += 1
            n["exactitud_numero"] += ep["numero"] == op["numero"]
            if op["numero"] is not None:
                d["precision_numero"] += 1
                n["precision_numero"] += ep["numero"] == op["numero"]
            if ep["numero"] is not None:
                d["cobertura_numero"] += 1
                n["cobertura_numero"] += op["numero"] is not None
            else:
                d["falsos_positivos_numero"] += 1
                n["falsos_positivos_numero"] += op["numero"] is not None
        if isinstance(epi.get("numero"), str):
            d["cobertura_interpretaciones"] += 1
            n["cobertura_interpretaciones"] += epi["numero"] in opi["alternativas"]
        if caso["tipo"] in ("correcto", "negativo"):
            d["tasa_de_regresion"] += 1
            n["tasa_de_regresion"] += bool(diferencias(exp, obs))
        if caso["familia"] == "editorial" and "veredicto" in epi:
            d["exactitud_veredicto_editorial"] += 1
            n["exactitud_veredicto_editorial"] += epi["veredicto"] == opi["veredicto"]
        if caso.get("vinculable") is True:
            d["retenciones_injustificadas"] += 1
            n["retenciones_injustificadas"] += opi["veredicto"] not in RETENIDOS_NO
        if caso.get("vinculable") is False and "veredicto" in epi:
            d["motivos_incorrectos"] += 1
            n["motivos_incorrectos"] += epi["veredicto"] != opi["veredicto"]
    nombres = ("exactitud_numero", "precision_numero", "cobertura_numero", "falsos_positivos_numero",
               "cobertura_interpretaciones", "tasa_de_regresion", "exactitud_veredicto_editorial",
               "retenciones_injustificadas", "motivos_incorrectos")
    return {k: _razon(n[k], d[k]) for k in nombres}


def medir_corpus(casos: list[dict] | None = None, ejecutor=ejecutar) -> dict:
    """Solo contadores: global, por procedencia y por familia. Nunca nombres, carpetas ni ids de serie."""
    casos = cargar_corpus()["casos"] if casos is None else casos
    return {
        "global": _metricas(casos, ejecutor),
        "por_procedencia": {p: _metricas([c for c in casos if c["procedencia"] == p], ejecutor)
                            for p in PROCEDENCIAS},
        "por_familia": {f: _metricas([c for c in casos if c["familia"] == f], ejecutor)
                        for f in sorted({c["familia"] for c in casos})},
    }


# --- Metamórficas (§3.6) -------------------------------------------------------------------------

def m1_ceros(nombre: str, carpeta=None):
    return re.sub(r"#(\d+)\b", lambda m: "#" + m[1].zfill(3), nombre), carpeta


def m2_extension(nombre: str, carpeta=None, ext: str = ".cbz"):
    return re.sub(r"\.(cbz|cbr)$", ext, nombre), carpeta


def m3_orden_de_etiquetas(nombre: str, carpeta=None):
    m = re.search(r"(\[[^\]]*\])\s*(\[[^\]]*\])", nombre)
    return nombre[: m.start()] + f"{m[2]} {m[1]}" + nombre[m.end():], carpeta


def m4_digital(nombre: str, carpeta=None):
    return re.sub(r"(\.cb[zr])$", r" (Digital)\1", nombre), carpeta


def m6_de_of(nombre: str, carpeta=None):
    return nombre.replace(" de ", " of "), carpeta


def m8_carpeta_superior(nombre: str, carpeta=None, editorial: str = "Panini"):
    return nombre, f"Raiz ({editorial})/{carpeta or ''}".rstrip("/")


TRANSFORMACIONES = {"M1": m1_ceros, "M2": m2_extension, "M3": m3_orden_de_etiquetas, "M4": m4_digital,
                    "M6": m6_de_of, "M8": m8_carpeta_superior}
PENDIENTES = {
    "M5": "Añadir Vol. 2 restringe a ediciones compatibles: exige el decide() real (BL-INT9).",
    "M9": "Añadir una copia traducida preserva la decisión del original: evaluación conjunta (BL-INT8).",
}


def permutaciones_de_carpeta(nombres: list[str], semilla: int = 5, n: int = 4) -> list[list[str]]:
    rng = random.Random(semilla)
    salida = []
    for _ in range(n):
        copia = list(nombres)
        rng.shuffle(copia)
        salida.append(copia)
    return salida
