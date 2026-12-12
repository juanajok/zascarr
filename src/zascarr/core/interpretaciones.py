# ruff: noqa: E501
"""BL-INT1: varias interpretaciones plausibles de un nombre de archivo (piloto, solo lectura).

Módulo puro: sin BD, sin red y sin abrir ficheros. Reutiliza `parse_comic_filename` y no toca
`SeriesMatcher.decide()`. Nada de lo que produce se persiste ni vincula.
Especificación: `docs/design/especificacion-BL-INT1.md`. Umbrales provisionales (a medir, §6).
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePath
from typing import Any

from zascarr.utils.naming import FILE_EXT_PATTERN, parse_comic_filename

#: Interpretaciones que se conservan por nombre.
K_MAXIMO = 3
#: Dos lecturas numéricas a menos de esta diferencia de puntuación no se pueden separar.
MARGEN_EMPATE = 0.15
#: Un rango de recopilatorio abarca como mucho este número de entregas más una.
RANGO_MAXIMO = 99
HUECO_MIN_ARCHIVOS, HUECO_MIN_NUMERADOS = 5, 0.80
HUECO_MAX_FALTAS, HUECO_MAX_FRACCION = 3, 0.20


class Tipo(StrEnum):
    NUMERADO = "numerado"
    RECOPILATORIO = "recopilatorio"
    SIN_NUMERO = "sin_numero"
    ILEGIBLE = "ilegible"


class Copia(StrEnum):
    ESCANEO = "escaneo"
    TRADUCCION_AFICIONADOS = "traduccion_aficionados"
    SIN_ETIQUETA = "sin_etiqueta"


class Rol(StrEnum):
    TITULO = "titulo"
    EDICION = "edicion"
    NUMERO = "numero"
    RANGO = "rango"
    VOLUMEN = "volumen"
    ANIO = "anio"
    ETIQUETA = "etiqueta"


class Origen(StrEnum):
    NOMBRE = "nombre"
    CARPETA = "carpeta"
    CARPETA_SUPERIOR = "carpeta_superior"


@dataclass(frozen=True)
class Fragmento:
    texto: str
    rol: Rol
    origen: Origen


@dataclass(frozen=True)
class Interpretacion:
    tipo: Tipo
    titulo: str = ""
    numero: str | None = None
    rango: tuple[int, int] | None = None
    volumen: int | None = None
    anio: int | None = None
    edicion: str | None = None
    edicion_escrita: str | None = None
    copia: Copia = Copia.SIN_ETIQUETA
    etiqueta: str | None = None
    fragmentos: tuple[Fragmento, ...] = ()
    puntuacion: float = 0.0


def _norm(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


_ETIQUETA = re.compile(r"\[([^\]]*)\]")
_AFICIONADOS = ("traduc", "fansub", "aficion", "fan trad")
_RECOPILATORIO = re.compile(
    r"\b(?P<marca>vol(?:umen|ume)?\.?|tomo|integral)\s*(?P<vol>\d+)?\s*\(?\s*"
    r"(?P<a>\d{1,4})\s*-\s*(?P<b>\d{1,4})\s*\)?", re.IGNORECASE)
_RANGO = re.compile(r"(\d{1,4})\s*-\s*(\d{1,4})")
_NUMERO_SUELTO = re.compile(r"(?<![\w#])(\d{1,4})(?![\w])")
_PARENTESIS = re.compile(r"\(([^)]*)\)")
_ANIO = re.compile(r"^(?:19|20)\d{2}$")


def _clasificar_etiqueta(texto: str | None) -> Copia:
    if texto is None:
        return Copia.SIN_ETIQUETA
    n = _norm(texto)
    return Copia.TRADUCCION_AFICIONADOS if any(p in n for p in _AFICIONADOS) else Copia.ESCANEO


def _unica(nombres: set[str]) -> str | None:
    """El nombre del catálogo si es uno solo; con dos o más (ambigüedad o colisión) el grupo queda sin resolver."""
    return next(iter(nombres)) if len(nombres) == 1 else None


def _editorial_del_catalogo(grupo: str, catalogo: dict[str, set[str]]) -> str | None:
    """BL-INT2: nombre del catálogo al que remite un paréntesis (exacto primero, luego prefijo de palabras)."""
    g = _norm(grupo)
    if len(g) < 2 or not any(c.isalpha() for c in g):
        return None
    if g in catalogo:
        return _unica(catalogo[g])
    palabras = g.split()
    candidatos: set[str] = set()
    for clave, nombres in catalogo.items():
        cp = clave.split()
        if len(cp) > len(palabras) and cp[: len(palabras)] == palabras:
            candidatos |= nombres
    return _unica(candidatos)


def _catalogo_de(editoriales: Iterable[str]) -> dict[str, set[str]]:
    catalogo: dict[str, set[str]] = {}
    for e in editoriales:
        catalogo.setdefault(_norm(e), set()).add(e)
    return catalogo


def _edicion(editoriales: Iterable[str], carpeta: str | None,
             nombre: str) -> tuple[str | None, Origen | None, str | None]:
    """La editorial entre paréntesis (de la carpeta, de la superior o del nombre) que el catálogo conoce.

    Devuelve el nombre del catálogo (BL-INT2 R5), su origen y el texto escrito (BL-INT3 R3).
    """
    catalogo = _catalogo_de(editoriales)
    if not catalogo:
        return None, None, None
    partes = list(PurePath(carpeta).parts) if carpeta else []
    fuentes = []
    if partes:
        fuentes.append((partes[-1], Origen.CARPETA))
    fuentes += [(p, Origen.CARPETA_SUPERIOR) for p in reversed(partes[:-1])]
    fuentes.append((nombre, Origen.NOMBRE))
    for texto, origen in fuentes:
        for grupo in reversed(_PARENTESIS.findall(texto)):
            canonica = _editorial_del_catalogo(grupo, catalogo)
            if canonica is not None:
                return canonica, origen, grupo.strip()
    return None, None, None


def _anio_de_carpeta(carpeta: str | None) -> int | None:
    if not carpeta:
        return None
    anios = {int(g) for g in _PARENTESIS.findall(PurePath(carpeta).name) if _ANIO.match(g.strip())}
    return anios.pop() if len(anios) == 1 else None


def interpretar(nombre: str, carpeta: str | None = None,
                editoriales: Iterable[str] = frozenset()) -> list[Interpretacion]:
    """Hasta `K_MAXIMO` lecturas del nombre, de mayor a menor puntuación (determinista).

    La carpeta solo aporta edición y año: nunca crea ni sustituye un número."""
    etiquetas = _ETIQUETA.findall(nombre)
    etiqueta = etiquetas[-1].strip() if etiquetas else None
    copia = _clasificar_etiqueta(etiqueta)
    edicion, origen_ed, escrita = _edicion(editoriales, carpeta, _ETIQUETA.sub("", nombre))
    frags: list[Fragmento] = []
    if etiqueta is not None:
        frags.append(Fragmento(etiqueta, Rol.ETIQUETA, Origen.NOMBRE))
    if edicion:
        frags.append(Fragmento(edicion, Rol.EDICION, origen_ed or Origen.CARPETA))
    comun = {"edicion": edicion, "edicion_escrita": escrita, "copia": copia, "etiqueta": etiqueta}

    stem = FILE_EXT_PATTERN.sub("", _ETIQUETA.sub(" ", nombre)).strip()
    parsed = parse_comic_filename(nombre)
    anio = parsed.year or _anio_de_carpeta(carpeta)

    m = _RECOPILATORIO.search(stem)
    if m:
        a, b = int(m["a"]), int(m["b"])
        titulo = re.sub(r"[\s\-–:,]+$", "", stem[:m.start()]).strip()
        volumen = int(m["vol"]) if m["vol"] else None
        valido = 1 <= a < b and (b - a) <= RANGO_MAXIMO
        return [Interpretacion(
            Tipo.RECOPILATORIO if valido else Tipo.ILEGIBLE, titulo=titulo, rango=(a, b) if valido else None,
            volumen=volumen, anio=anio, fragmentos=tuple(frags + [
                Fragmento(f"{a}-{b}", Rol.RANGO, Origen.NOMBRE)]),
            puntuacion=0.9 if valido else 0.0, **comun)]
    if parsed.is_pack and (r := _RANGO.search(stem)):
        a, b = int(r[1]), int(r[2])
        valido = 1 <= a < b and (b - a) <= RANGO_MAXIMO
        return [Interpretacion(
            Tipo.RECOPILATORIO if valido else Tipo.ILEGIBLE, titulo=parsed.series,
            rango=(a, b) if valido else None, volumen=parsed.volume, anio=anio,
            fragmentos=tuple(frags), puntuacion=0.8 if valido else 0.0, **comun)]

    sueltos = [] if "#" in stem else [
        t for t in _NUMERO_SUELTO.finditer(stem) if not _ANIO.match(t[1])]
    if len(sueltos) >= 2:
        # Varias lecturas numéricas posibles y sin «#»: cada una es una interpretación.
        lecturas = [
            Interpretacion(
                Tipo.NUMERADO, titulo=re.sub(r"[\s\-–:,]+$", "", stem[:t.start()]).strip(),
                numero=t[1].lstrip("0") or "0", volumen=parsed.volume, anio=anio,
                fragmentos=tuple(frags + [Fragmento(t[1], Rol.NUMERO, Origen.NOMBRE)]),
                puntuacion=round(0.7 - 0.1 * (len(sueltos) - 1 - i), 2), **comun)
            for i, t in enumerate(sueltos)]
        lecturas.sort(key=lambda i: -i.puntuacion)
        if lecturas[0].puntuacion - lecturas[1].puntuacion < MARGEN_EMPATE:
            ilegible = Interpretacion(Tipo.ILEGIBLE, titulo=parsed.series, anio=anio,
                                      fragmentos=tuple(frags), puntuacion=lecturas[0].puntuacion, **comun)
            return ([ilegible] + lecturas)[:K_MAXIMO]
        return lecturas[:K_MAXIMO]

    if parsed.issue_number:
        frags.append(Fragmento(parsed.issue_number, Rol.NUMERO, Origen.NOMBRE))
        return [Interpretacion(Tipo.NUMERADO, titulo=parsed.series, numero=parsed.issue_number,
                               volumen=parsed.volume, anio=anio, fragmentos=tuple(frags),
                               puntuacion=parsed.confidence or 0.8, **comun)]
    if sueltos:
        return [Interpretacion(Tipo.ILEGIBLE, titulo=parsed.series, anio=anio,
                               fragmentos=tuple(frags), puntuacion=0.0, **comun)]
    return [Interpretacion(Tipo.SIN_NUMERO, titulo=parsed.series, volumen=parsed.volume, anio=anio,
                           fragmentos=tuple(frags), puntuacion=0.5, **comun)]


def huecos_de_carpeta(interps: list[Interpretacion]) -> list[int]:
    """R4: números enteros que faltan en una carpeta homogénea. Solo informa; nunca rellena."""
    if len(interps) < HUECO_MIN_ARCHIVOS:
        return []
    numerados = [i for i in interps if i.tipo is Tipo.NUMERADO and i.numero and i.numero.isdigit()]
    if len(numerados) < HUECO_MIN_NUMERADOS * len(interps) or len(numerados) < HUECO_MIN_ARCHIVOS:
        return []
    titulo, _ = Counter(_norm(i.titulo) for i in numerados).most_common(1)[0]
    numeros = {int(i.numero) for i in numerados if _norm(i.titulo) == titulo}
    if len(numeros) < HUECO_MIN_ARCHIVOS:
        return []
    alcance = max(numeros) - min(numeros) + 1
    faltan = sorted(set(range(min(numeros), max(numeros) + 1)) - numeros)
    if len(faltan) > HUECO_MAX_FALTAS or len(faltan) > HUECO_MAX_FRACCION * alcance:
        return []
    return faltan


# --- Veredictos (§3) ------------------------------------------------------------------------------

class V(StrEnum):
    CANDIDATA = "candidata"
    COPIA_DISTINTA = "copia_distinta"
    RETENIDA_TRADUCCION = "retenida_traduccion"
    EDICION_SIN_SERIE_PROPIA = "edicion_sin_serie_propia"
    EDICION_POR_CONFIRMAR = "edicion_por_confirmar"
    RECOPILATORIO = "recopilatorio"
    SIN_NUMERO = "sin_numero"
    ILEGIBLE = "ilegible"
    ABSTENCION = "abstencion"


TEXTOS: dict[V, str] = {
    V.CANDIDATA: "Se puede organizar como el número {n}.",
    V.COPIA_DISTINTA: "Dos copias del número {n}: las dos valen. Tú eliges cuál conservar.",
    V.RETENIDA_TRADUCCION: "Traducción de aficionados: no se organiza sola. Decídelo tú.",
    V.EDICION_SIN_SERIE_PROPIA: (
        "Esta edición ({editorial}) no está en tu catálogo; la ficha que hay es la del original."),
    V.EDICION_POR_CONFIRMAR: (
        "La carpeta superior menciona {editorial}. Falta confirmar la edición de este archivo."),
    V.RECOPILATORIO: "Tomo que reúne los números {a} a {b}: no es un número suelto.",
    V.SIN_NUMERO: "Sin número en el nombre: elige tú el número.",
    V.ILEGIBLE: "No se entiende el número de este nombre.",
    V.ABSTENCION: "No hay una serie clara para este archivo.",
}
TEXTO_ENTRADA = "Así se podrían leer los nombres de esta carpeta. No se ha cambiado nada."
TEXTO_HUECO = "Falta el número {n}."
TEXTO_PIE = "No se ha movido ni renombrado ningún archivo."


@dataclass(frozen=True)
class Veredicto:
    nombre: str
    veredicto: V
    interpretacion: Interpretacion
    destino: tuple[Any, Any] | None = None
    ofrece: str | None = None
    resultado: Any = None
    pista_sin_contraste: bool = False


def _es_pista(i: Interpretacion) -> bool:
    """BL-INT3 R1: la editorial de una carpeta superior es una pista, no una prueba."""
    return any(f.rol is Rol.EDICION and f.origen is Origen.CARPETA_SUPERIOR for f in i.fragmentos)


def _corroborada(i: Interpretacion, nombre: str, catalogo: dict[str, set[str]]) -> bool:
    """BL-INT3 R2: el nombre del archivo (paréntesis o etiqueta) nombra la misma editorial canónica."""
    textos = _PARENTESIS.findall(_ETIQUETA.sub("", nombre)) + _ETIQUETA.findall(nombre)
    return any(_editorial_del_catalogo(t, catalogo) == i.edicion for t in textos)


def evaluar(nombres: list[str], *, carpeta: str | None,
            decidir: Callable[[Interpretacion], Any],
            publisher_de: Callable[[Any], str | None],
            editoriales: Iterable[str] = frozenset()) -> list[Veredicto]:
    """Un veredicto por archivo. Ninguno vincula; `decidir` es el `decide()` real, sin cambios."""
    editoriales = tuple(editoriales)
    catalogo = _catalogo_de(editoriales)
    previos: list[tuple[str, Interpretacion, V, Any]] = []
    sin_contraste: set[int] = set()
    for nombre in nombres:
        mejor = interpretar(nombre, carpeta=carpeta, editoriales=editoriales)[0]
        if mejor.tipo is Tipo.ILEGIBLE:
            previos.append((nombre, mejor, V.ILEGIBLE, None))
        elif mejor.tipo is Tipo.RECOPILATORIO:
            previos.append((nombre, mejor, V.RECOPILATORIO, None))
        elif mejor.tipo is Tipo.SIN_NUMERO:
            previos.append((nombre, mejor, V.SIN_NUMERO, None))
        else:
            res = decidir(mejor)
            if res.series_id is None or getattr(res.status, "value", res.status) == "unsorted":
                v = V.ABSTENCION
            elif mejor.copia is Copia.TRADUCCION_AFICIONADOS:
                v = V.RETENIDA_TRADUCCION
            else:
                propia = publisher_de(res.series_id) if mejor.edicion else None
                pista = (mejor.edicion is not None and _es_pista(mejor)
                         and not _corroborada(mejor, nombre, catalogo))
                if propia and _norm(propia) != _norm(mejor.edicion or ""):
                    v = V.EDICION_POR_CONFIRMAR if pista else V.EDICION_SIN_SERIE_PROPIA
                else:
                    v = V.CANDIDATA
                    if pista and not propia:
                        sin_contraste.add(len(previos))
            if v is V.ABSTENCION and mejor.copia is Copia.TRADUCCION_AFICIONADOS:
                v = V.RETENIDA_TRADUCCION
            previos.append((nombre, mejor, v, res))

    def clave(r, interp):
        return (r.series_id, r.issue_id or interp.numero)

    grupos: dict[Any, list[tuple[Interpretacion, V]]] = {}
    for _n, interp, v, res in previos:
        if res is not None and res.series_id is not None:
            grupos.setdefault(clave(res, interp), []).append((interp, v))
    salida: list[Veredicto] = []
    for idx, (nombre, interp, v, res) in enumerate(previos):
        if v is V.CANDIDATA and res is not None and res.series_id is not None:
            miembros = grupos[clave(res, interp)]
            if len(miembros) >= 2 and len({(i.copia, i.etiqueta) for i, _ in miembros}) >= 2:
                v = V.COPIA_DISTINTA
        destino = ((res.series_id, res.issue_id)
                   if v in (V.CANDIDATA, V.COPIA_DISTINTA) else None)
        ofrece = "publicacion_sin_numero" if v is V.RECOPILATORIO else None
        salida.append(Veredicto(nombre, v, interp, destino, ofrece, res,
                                idx in sin_contraste and v in (V.CANDIDATA, V.COPIA_DISTINTA)))
    return salida


def texto_de(v: Veredicto) -> str:
    """El texto visible de un veredicto, con sus datos (lo escrito en la carpeta para «por confirmar»)."""
    i = v.interpretacion
    editorial = (i.edicion_escrita if v.veredicto is V.EDICION_POR_CONFIRMAR else i.edicion) or ""
    a, b = i.rango or (None, None)
    return TEXTOS[v.veredicto].format(n=i.numero, editorial=editorial, a=a, b=b)


def informe_agregado(veredictos: list[Veredicto]) -> dict[str, int]:
    """Solo contadores: ni nombres, ni rutas, ni títulos (C21)."""
    cuenta = Counter(v.veredicto.value for v in veredictos)
    extra = {"pista_sin_contraste": n} if (n := sum(v.pista_sin_contraste for v in veredictos)) else {}
    return {"total": len(veredictos), **dict(sorted(cuenta.items())), **extra}
