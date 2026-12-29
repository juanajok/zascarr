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
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import PurePath
from typing import Any

from zascarr.utils.naming import FILE_EXT_PATTERN, ParsedComicName, parse_comic_filename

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


@dataclass(frozen=True)
class Lectura:
    """BL-INT4 R4: lo que se lee de un nombre y cuántas formas había antes del recorte por `K_MAXIMO`."""

    elegidas: tuple[Interpretacion, ...]
    generadas: int


def lectura_de(nombre: str, carpeta: str | None = None, editoriales: Iterable[str] = frozenset(),
               parsed: ParsedComicName | None = None) -> Lectura:
    """Única función que elige las lecturas de un nombre (la usan `evaluar` y el CLI)."""
    lecturas, generadas = _leer(nombre, carpeta, editoriales, parsed)
    return Lectura(tuple(lecturas), generadas)


def interpretar(nombre: str, carpeta: str | None = None, editoriales: Iterable[str] = frozenset(),
                parsed: ParsedComicName | None = None) -> list[Interpretacion]:
    """Hasta `K_MAXIMO` lecturas del nombre, de mayor a menor puntuación (determinista).

    La carpeta solo aporta edición y año: nunca crea ni sustituye un número. Con `parsed` (el parseo del
    importador, BL-INT4 R2) se interpreta el nombre efectivo y no se vuelve a parsear."""
    return list(lectura_de(nombre, carpeta, editoriales, parsed).elegidas)


def _leer(nombre: str, carpeta: str | None, editoriales: Iterable[str],
          parsed: ParsedComicName | None) -> tuple[list[Interpretacion], int]:
    if parsed is not None and parsed.original_filename:
        nombre = parsed.original_filename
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
    parsed = parsed or parse_comic_filename(nombre)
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
            puntuacion=0.9 if valido else 0.0, **comun)], 1
    if parsed.is_pack and (r := _RANGO.search(stem)):
        a, b = int(r[1]), int(r[2])
        valido = 1 <= a < b and (b - a) <= RANGO_MAXIMO
        return [Interpretacion(
            Tipo.RECOPILATORIO if valido else Tipo.ILEGIBLE, titulo=parsed.series,
            rango=(a, b) if valido else None, volumen=parsed.volume, anio=anio,
            fragmentos=tuple(frags), puntuacion=0.8 if valido else 0.0, **comun)], 1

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
            return ([ilegible] + lecturas)[:K_MAXIMO], len(lecturas) + 1
        return lecturas[:K_MAXIMO], len(lecturas)

    if parsed.issue_number:
        frags.append(Fragmento(parsed.issue_number, Rol.NUMERO, Origen.NOMBRE))
        return [Interpretacion(Tipo.NUMERADO, titulo=parsed.series, numero=parsed.issue_number,
                               volumen=parsed.volume, anio=anio, fragmentos=tuple(frags),
                               puntuacion=parsed.confidence or 0.8, **comun)], 1
    if sueltos:
        return [Interpretacion(Tipo.ILEGIBLE, titulo=parsed.series, anio=anio,
                               fragmentos=tuple(frags), puntuacion=0.0, **comun)], 1
    return [Interpretacion(Tipo.SIN_NUMERO, titulo=parsed.series, volumen=parsed.volume, anio=anio,
                           fragmentos=tuple(frags), puntuacion=0.5, **comun)], 1


def huecos_de_carpeta(interps: list[Interpretacion]) -> list[int]:
    """R4: números enteros que faltan en una carpeta homogénea. Solo informa; nunca rellena."""
    if len(interps) < HUECO_MIN_ARCHIVOS:
        return []
    numerados = [i for i in interps if i.tipo is Tipo.NUMERADO and i.numero and i.numero.isdigit()]
    if len(numerados) < HUECO_MIN_NUMERADOS * len(interps) or len(numerados) < HUECO_MIN_ARCHIVOS:
        return []
    frecuencias = Counter(_norm(i.titulo) for i in numerados)
    titulo = min(frecuencias, key=lambda t: (-frecuencias[t], t))  # BL-INT4 R11: sin depender del orden
    numeros = {int(i.numero) for i in numerados if _norm(i.titulo) == titulo}
    if len(numeros) < HUECO_MIN_ARCHIVOS:
        return []
    alcance = max(numeros) - min(numeros) + 1
    faltan = sorted(set(range(min(numeros), max(numeros) + 1)) - numeros)
    if len(faltan) > HUECO_MAX_FALTAS or len(faltan) > HUECO_MAX_FRACCION * alcance:
        return []
    return faltan


# --- Formas de leer (BL-INT4 R5–R6) ----------------------------------------------------------------

class MotivoDescarte(StrEnum):
    EMPATE = "empate"
    NO_ELEGIDA = "no_elegida"
    LIMITE = "limite"


@dataclass(frozen=True)
class FormasDeUnNombre:
    """Cifras de un nombre: generadas ≥ conservadas; se selecciona 1; se consultan las que llegan a `decide()`."""

    generadas: int
    conservadas: int
    seleccionadas: int
    consultadas: int
    descartes: tuple[MotivoDescarte, ...]


def formas_de(lectura: Lectura) -> FormasDeUnNombre:
    """Solo registra: no cambia qué forma se evalúa (siempre `elegidas[0]`)."""
    c = len(lectura.elegidas)
    primera = lectura.elegidas[0]
    resto = MotivoDescarte.EMPATE if primera.tipo is Tipo.ILEGIBLE and c > 1 else MotivoDescarte.NO_ELEGIDA
    descartes = (resto,) * (c - 1) + (MotivoDescarte.LIMITE,) * (lectura.generadas - c)
    return FormasDeUnNombre(lectura.generadas, c, 1, 1 if primera.tipo is Tipo.NUMERADO else 0, descartes)


# --- Motivos de abstención (BL-INT4 R7) ------------------------------------------------------------

class MotivoAbstencion(StrEnum):
    SIN_SERIE = "sin_serie"
    AMBIGUA = "ambigua"
    FALTA_NUMERO = "falta_numero"
    CONTRADICCION = "contradiccion"
    SIN_CLASIFICAR = "sin_clasificar"


#: Prefijos de las notas de `UNSORTED` de `core/matcher.py` (expresiones sobre el comienzo de la nota).
_NOTAS: tuple[tuple[re.Pattern[str], MotivoAbstencion | None], ...] = tuple(
    (re.compile(p), m) for p, m in (
        (r"sin título/número tras capas", MotivoAbstencion.SIN_SERIE),
        (r"ningún candidato supera umbral", MotivoAbstencion.SIN_SERIE),
        (r"parece un anual y no hay una serie anual", MotivoAbstencion.SIN_SERIE),
        (r"el patrón activo de un alias apunta a más de una serie", MotivoAbstencion.AMBIGUA),
        (r"el patrón activo apunta a más de una serie", MotivoAbstencion.AMBIGUA),
        (r"empate ambiguo:", MotivoAbstencion.AMBIGUA),
        (r"el patrón activo de un alias apunta a más de una serie", MotivoAbstencion.AMBIGUA),
        (r"número '.*' compartido entre ediciones", MotivoAbstencion.AMBIGUA),
        (r"parece un especial y la serie", MotivoAbstencion.FALTA_NUMERO),
        (r"volumen distinto", MotivoAbstencion.CONTRADICCION),
        (r"año incompatible", MotivoAbstencion.CONTRADICCION),
        (r"el número '.*' de '.*' mezcla varias", MotivoAbstencion.CONTRADICCION),
        (r"el número '.*' de '.*' ya tiene archivos con otro título", MotivoAbstencion.CONTRADICCION),
        # Nota que `decide()` solo emite sin número en el nombre (el piloto nunca la provoca): conocida, sin motivo propio.
        (r"sin número en el nombre", None),
    ))


def nota_conocida(nota: str) -> bool:
    """¿La nota empieza por uno de los prefijos de la tabla? (C21: el matcher no gana notas sin clasificar)."""
    return any(p.match(nota) for p, _m in _NOTAS)


def motivo_de_abstencion(res: Any) -> MotivoAbstencion:
    """Por qué el matcher no ofrece destino, sin tocarlo: por `motivo_revision` y por el prefijo de la nota."""
    if getattr(res, "motivo_revision", None):
        return MotivoAbstencion.CONTRADICCION
    notas = list(getattr(res, "notes", None) or [])
    for nota in notas:
        for patron, motivo in _NOTAS:
            if patron.match(nota) and motivo is not None:
                return motivo
    if not notas and not getattr(res, "candidates", None):
        return MotivoAbstencion.SIN_SERIE
    return MotivoAbstencion.SIN_CLASIFICAR


TEXTOS_ABSTENCION: dict[MotivoAbstencion, str] = {
    MotivoAbstencion.SIN_SERIE: "No se ha encontrado una serie que coincida con este archivo.",
    MotivoAbstencion.AMBIGUA: "Hay varias series posibles para este archivo.",
    MotivoAbstencion.FALTA_NUMERO: "La serie está en tu catálogo, pero falta este número.",
    MotivoAbstencion.CONTRADICCION: "Lo que dice el archivo no cuadra con lo que ya hay. Revísalo tú.",
    MotivoAbstencion.SIN_CLASIFICAR: "No hay una serie clara para este archivo.",
}
TEXTO_CANDIDATA_SIN_NUMERO = "Hay una serie candidata. Falta confirmar el número en el catálogo."


# --- Errores técnicos y decisiones por archivo (BL-INT4 R3, R15) -----------------------------------

@dataclass(frozen=True)
class FalloDeEvaluacion:
    """`decide()` no pudo responder. Solo el tipo de excepción: el mensaje podría llevar rutas o nombres."""

    tipo: str


class Decisiones:
    """Decisiones precalculadas con clave `(carpeta, nombre)`: cada archivo escribe solo su entrada (R3)."""

    def __init__(self) -> None:
        self._por_archivo: dict[tuple[str, str], tuple[Interpretacion, Any]] = {}

    def registrar(self, carpeta: str, nombre: str, i: Interpretacion, decision: Any) -> None:
        self._por_archivo[(carpeta, nombre)] = (i, decision)

    def de(self, carpeta: str) -> Callable[[str, Interpretacion], Any]:
        def decidir(nombre: str, i: Interpretacion) -> Any:
            previa = self._por_archivo.get((carpeta, nombre))
            if previa is None or previa[0] != i:
                raise ValueError("No hay una decisión calculada para esta lectura del archivo.")
            return previa[1]
        return decidir


# --- Comparación diagnóstica con la lectura del importador (BL-INT4 R1c) ---------------------------

COINCIDENCIAS = ("decisiones_coincidentes", "decisiones_coincidentes_sin_destino", "serie_distinta", "numero_distinto",
                 "solo_piloto_resuelve", "solo_importador_resuelve", "comparacion_no_posible")


def _resuelve(r: Any) -> bool:
    return r.series_id is not None and getattr(r.status, "value", r.status) != "unsorted"


def clasificar_coincidencia(piloto: Any, diagnostico: Any, numero_piloto: str, numero_importador: str) -> str:
    """Una sola casilla por lectura propia; gana la primera regla que se cumple."""
    rp, ri = _resuelve(piloto), _resuelve(diagnostico)
    if rp and not ri:
        return "solo_piloto_resuelve"
    if ri and not rp:
        return "solo_importador_resuelve"
    if not rp and not ri:
        return "decisiones_coincidentes_sin_destino"
    if piloto.series_id != diagnostico.series_id:
        return "serie_distinta"

    def entrega(r: Any, numero: str) -> Any:
        return r.issue_id if r.issue_id is not None else (numero.lstrip("0") or "0")

    if entrega(piloto, numero_piloto) != entrega(diagnostico, numero_importador):
        return "numero_distinto"
    return "decisiones_coincidentes"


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
    ERROR_EVALUACION = "error_evaluacion"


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
    V.ABSTENCION: TEXTOS_ABSTENCION[MotivoAbstencion.SIN_CLASIFICAR],
    V.ERROR_EVALUACION: "No se ha podido comprobar este archivo.",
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
    motivo: MotivoAbstencion | None = None
    sin_numero_en_catalogo: bool = False
    formas: FormasDeUnNombre | None = None
    #: Código de R1c; solo en lecturas propias. No influye en el veredicto: lo añade quien lo calcula.
    coincidencia: str | None = None
    clave_compartida: bool = False
    senales_propias: bool = False


def _es_pista(i: Interpretacion) -> bool:
    """BL-INT3 R1: la editorial de una carpeta superior es una pista, no una prueba."""
    return any(f.rol is Rol.EDICION and f.origen is Origen.CARPETA_SUPERIOR for f in i.fragmentos)


def _corroborada(i: Interpretacion, nombre: str, catalogo: dict[str, set[str]]) -> bool:
    """BL-INT3 R2: el nombre del archivo (paréntesis o etiqueta) nombra la misma editorial canónica."""
    textos = _PARENTESIS.findall(_ETIQUETA.sub("", nombre)) + _ETIQUETA.findall(nombre)
    return any(_editorial_del_catalogo(t, catalogo) == i.edicion for t in textos)


def _serie_de(res: Any) -> Any:
    return None if res is None or isinstance(res, FalloDeEvaluacion) else res.series_id


def evaluar(nombres: list[str], *, carpeta: str | None,
            decidir: Callable[[str, Interpretacion], Any],
            publisher_de: Callable[[Any], str | None],
            editoriales: Iterable[str] = frozenset(),
            parseds: Mapping[str, ParsedComicName] | None = None) -> list[Veredicto]:
    """Un veredicto por archivo. Ninguno vincula; `decidir(nombre, lectura)` es el `decide()` real, sin cambios."""
    editoriales = tuple(editoriales)
    catalogo = _catalogo_de(editoriales)
    previos: list[tuple[str, Interpretacion, V, Any, dict[str, Any]]] = []
    sin_contraste: set[int] = set()
    for nombre in nombres:
        parsed = parseds.get(nombre) if parseds else None
        lectura = lectura_de(nombre, carpeta, editoriales, parsed)
        mejor = lectura.elegidas[0]
        p = parsed or parse_comic_filename(nombre)
        extra: dict[str, Any] = {
            "formas": formas_de(lectura),
            "senales_propias": bool(p.is_annual or p.is_special or p.edition_kind or p.volume is not None
                                    or p.series_alternativa),
        }
        if mejor.tipo is Tipo.ILEGIBLE:
            previos.append((nombre, mejor, V.ILEGIBLE, None, extra))
        elif mejor.tipo is Tipo.RECOPILATORIO:
            previos.append((nombre, mejor, V.RECOPILATORIO, None, extra))
        elif mejor.tipo is Tipo.SIN_NUMERO:
            previos.append((nombre, mejor, V.SIN_NUMERO, None, extra))
        else:
            res = decidir(nombre, mejor)
            if isinstance(res, FalloDeEvaluacion):
                v = V.ERROR_EVALUACION
            elif res.series_id is None or getattr(res.status, "value", res.status) == "unsorted":
                v = V.ABSTENCION
                extra["motivo"] = motivo_de_abstencion(res)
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
                extra.pop("motivo", None)
            previos.append((nombre, mejor, v, res, extra))

    def clave(r, interp):
        return (r.series_id, r.issue_id or interp.numero)

    claves_numeradas = Counter((m.titulo, m.numero) for _n, m, _v, _r, _e in previos if m.tipo is Tipo.NUMERADO)
    grupos: dict[Any, list[tuple[Interpretacion, V]]] = {}
    for _n, interp, v, res, _e in previos:
        if _serie_de(res) is not None:
            grupos.setdefault(clave(res, interp), []).append((interp, v))
    salida: list[Veredicto] = []
    for idx, (nombre, interp, v, res, extra) in enumerate(previos):
        if v is V.CANDIDATA and _serie_de(res) is not None:
            miembros = grupos[clave(res, interp)]
            if len(miembros) >= 2 and len({(i.copia, i.etiqueta) for i, _ in miembros}) >= 2:
                v = V.COPIA_DISTINTA
        destino = ((res.series_id, res.issue_id)
                   if v in (V.CANDIDATA, V.COPIA_DISTINTA) else None)
        ofrece = "publicacion_sin_numero" if v is V.RECOPILATORIO else None
        sin_num = destino is not None and destino[1] is None
        salida.append(Veredicto(
            nombre, v, interp, destino, ofrece, res, idx in sin_contraste and v in (V.CANDIDATA, V.COPIA_DISTINTA),
            motivo=extra.get("motivo"), sin_numero_en_catalogo=sin_num, formas=extra["formas"],
            clave_compartida=interp.tipo is Tipo.NUMERADO and claves_numeradas[(interp.titulo, interp.numero)] >= 2,
            senales_propias=extra["senales_propias"]))
    return salida


def texto_de(v: Veredicto) -> str:
    """El texto visible de un veredicto, con sus datos (lo escrito en la carpeta para «por confirmar»)."""
    if v.veredicto is V.ABSTENCION and v.motivo is not None:
        return TEXTOS_ABSTENCION[v.motivo]
    if v.veredicto is V.CANDIDATA and v.sin_numero_en_catalogo:
        return TEXTO_CANDIDATA_SIN_NUMERO
    i = v.interpretacion
    editorial = (i.edicion_escrita if v.veredicto is V.EDICION_POR_CONFIRMAR else i.edicion) or ""
    a, b = i.rango or (None, None)
    return TEXTOS[v.veredicto].format(n=i.numero, editorial=editorial, a=a, b=b)


def informe_agregado(veredictos: list[Veredicto], sin_comprobar: int = 0) -> dict[str, int]:
    """Solo contadores: ni nombres, ni rutas, ni títulos (C21, C23)."""
    cuenta = Counter(v.veredicto.value for v in veredictos)
    agg: dict[str, int] = {"total": len(veredictos), **dict(sorted(cuenta.items()))}
    if n := sum(v.pista_sin_contraste for v in veredictos):
        agg["pista_sin_contraste"] = n
    for motivo, n in sorted(Counter(v.motivo.value for v in veredictos if v.motivo is not None).items()):
        agg[f"abstencion_{motivo}"] = n
    agg["archivos_evaluados"] = len(veredictos) - cuenta.get(V.ERROR_EVALUACION.value, 0)
    sin_num = Counter(v.veredicto.value for v in veredictos if v.sin_numero_en_catalogo)
    if sin_num.get("candidata"):
        agg["candidata_sin_numero_en_catalogo"] = sin_num["candidata"]
    if sin_num.get("copia_distinta"):
        agg["copia_distinta_sin_numero_en_catalogo"] = sin_num["copia_distinta"]
    formas = [v.formas for v in veredictos if v.formas is not None]
    descartes = Counter(d for f in formas for d in f.descartes)
    agg.update(
        formas_generadas=sum(f.generadas for f in formas), formas_conservadas=sum(f.conservadas for f in formas),
        formas_seleccionadas=sum(f.seleccionadas for f in formas), formas_consultadas=sum(f.consultadas for f in formas),
        formas_descartadas_por_empate=descartes[MotivoDescarte.EMPATE], formas_no_elegidas=descartes[MotivoDescarte.NO_ELEGIDA],
        formas_descartadas_por_limite=descartes[MotivoDescarte.LIMITE])
    opcionales = {
        "nombres_con_varias_formas": sum(1 for f in formas if f.generadas > 1),
        "nombres_con_clave_compartida": sum(v.clave_compartida for v in veredictos),
        "nombres_con_senales_propias": sum(v.senales_propias for v in veredictos),
        "lecturas_propias": sum(v.coincidencia is not None for v in veredictos),
    }
    por_codigo = Counter(v.coincidencia for v in veredictos if v.coincidencia is not None)
    opcionales["decisiones_coincidentes"] = (por_codigo["decisiones_coincidentes"]
                                             + por_codigo["decisiones_coincidentes_sin_destino"])
    opcionales["decisiones_coincidentes_sin_destino"] = por_codigo["decisiones_coincidentes_sin_destino"]
    for c in COINCIDENCIAS[2:]:
        opcionales[c] = por_codigo[c]
    opcionales["sin_comprobar"] = sin_comprobar
    agg.update({k: n for k, n in opcionales.items() if n})
    return agg


def contraste_agregado(veredictos: list[Veredicto],
                       vinculos: Mapping[str, tuple[Any, Any]]) -> dict[str, int]:
    """R13: cada nombre en una sola casilla según el estado actual en la BD. `vinculos[nombre]` = (serie, número)
    o (None, None) si la fila está pendiente; sin entrada = sin fila. No mide corrección: mide concordancia."""
    c = dict.fromkeys(("vinculados_actuales", "vinculado_reproduce", "vinculado_contradice_serie",
                       "vinculado_contradice_numero", "vinculado_sin_resolver", "pendientes_actuales",
                       "pendiente_con_destino", "pendiente_serie_sin_numero", "pendiente_sin_destino", "sin_fila"), 0)
    for v in veredictos:
        fila = vinculos.get(v.nombre)
        if fila is None:
            c["sin_fila"] += 1
            continue
        serie, numero = fila
        d = v.destino
        if numero is not None:
            c["vinculados_actuales"] += 1
            if d is None:
                c["vinculado_sin_resolver"] += 1
            elif d[0] != serie:
                c["vinculado_contradice_serie"] += 1
            elif d[1] == numero:
                c["vinculado_reproduce"] += 1
            else:
                c["vinculado_contradice_numero"] += 1
        else:
            c["pendientes_actuales"] += 1
            if d is None:
                c["pendiente_sin_destino"] += 1
            elif v.sin_numero_en_catalogo:
                c["pendiente_serie_sin_numero"] += 1
            else:
                c["pendiente_con_destino"] += 1
    return c
