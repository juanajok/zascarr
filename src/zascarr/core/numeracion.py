# ruff: noqa: E501
"""BL-INT7a: observar la numeración de un nombre de archivo, sin atribuir significado al sufijo.

Módulo puro y aditivo: sin BD, red ni disco. No modifica `parse_comic_filename` ni lo sustituye; solo lo
consulta para `serie`. Conserva **cada** expresión numérica del nombre con su literal, su posición, su
origen, su función candidata, su estado epistémico y la regla que la reconoce. Anota; no vincula, no crea
nada y no decide qué significa una letra: la persona decide.
Especificación: `docs/design/especificacion-BL-INT7.md` (criterios C-01…C-69; enmiendas K y L).
BL-INT7a.1 amplía el reconocimiento sin atribuir significado: `docs/design/especificacion-BL-INT7a1.md`
(criterios C-A1-01…54; enmiendas M «Tomo», N «rangos ambiguos» y O «codificación URL»).
BL-INT7a.2 (`especificacion-BL-INT7a2.md`): rangos `#` entre corchetes y enmienda P (rangos invertidos o iguales).
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from zascarr.core.interpretaciones import Origen
from zascarr.utils.naming import FILE_EXT_PATTERN, parse_comic_filename


class Estado(StrEnum):
    """Estado epistémico (§3.1): lo que el parser se atreve a afirmar."""

    OBSERVACION = "observacion"
    HIPOTESIS = "hipotesis"
    SIN_ATRIBUIR = "sin_atribuir"


#: Tipos de fragmento (§3.6): conjunto cerrado.
TIPOS_FRAGMENTO = frozenset({"digitos", "letras", "espacio", "simbolo"})


@dataclass(frozen=True)
class Fragmento:
    """Trozo del texto devuelto por un lexer: lo único que la capa de reglas sabe de quién lo produce (§3.6)."""

    literal: str
    inicio: int
    fin: int
    tipo: str


_RE_FRAGMENTO = re.compile(r"(?P<digitos>\d+)|(?P<letras>[^\W\d_]+)|(?P<espacio>\s+)|(?P<simbolo>.)", re.DOTALL)


def fragmentar(texto: str) -> tuple[Fragmento, ...]:
    """Lexer por defecto de 7a: cifras, letras, espacios y un símbolo por carácter; cada cifra es un fragmento propio."""
    return tuple(Fragmento(m.group(), m.start(), m.end(), m.lastgroup or "simbolo") for m in _RE_FRAGMENTO.finditer(texto))


Lexer = Callable[[str], Sequence[Fragmento]]


def _validar(texto: str, fragmentos: Sequence[Fragmento]) -> tuple[Fragmento, ...]:
    """La capa de reglas rechaza lo que no cumpla el contrato, venga de quien venga."""
    pos = 0
    for f in fragmentos:
        if f.tipo not in TIPOS_FRAGMENTO or f.inicio != pos or f.fin <= f.inicio or texto[f.inicio:f.fin] != f.literal:
            raise ValueError("fragmento fuera del contrato")
        pos = f.fin
    if pos != len(texto):
        raise ValueError("los fragmentos no cubren el texto")
    return tuple(fragmentos)


@dataclass(frozen=True)
class Expresion:
    """Una expresión numérica (o con letra) del nombre, localizada por `[inicio, fin)`."""

    literal: str
    inicio: int
    fin: int
    origen: Origen
    funcion_candidata: str
    estado: Estado
    regla: str
    detalle: dict[str, Any] = field(default_factory=dict)

    def a_dict(self) -> dict[str, Any]:
        return {"literal": self.literal, "inicio": self.inicio, "fin": self.fin, "origen": str(self.origen),
                "funcion_candidata": self.funcion_candidata, "estado": str(self.estado), "regla": self.regla,
                "detalle": dict(self.detalle)}


@dataclass(frozen=True)
class NumeracionObservada:
    """Resultado: la tupla completa de expresiones es la fuente; el resto son vistas derivadas (F)."""

    serie: str
    expresiones: tuple[Expresion, ...]

    def de(self, funcion: str) -> tuple[Expresion, ...]:
        return tuple(e for e in self.expresiones if e.funcion_candidata == funcion)

    def _primera(self, funcion: str) -> Expresion | None:
        xs = [e for e in self.de(funcion) if e.origen == Origen.NOMBRE]
        return xs[0] if xs else None

    @property
    def numero_escrito(self) -> str | None:
        e = self._primera("numero_escrito")
        return e.literal if e else None

    @property
    def base(self) -> int | None:
        e = self._primera("base")
        return e.detalle["entero"] if e else None

    @property
    def sufijo(self) -> str | None:
        e = self._primera("sufijo")
        return e.literal if e else None

    @property
    def union_sufijo(self) -> str | None:
        e = self._primera("sufijo")
        return e.detalle["union"] if e else None

    @property
    def posicion(self) -> Expresion | None:
        return self._primera("posicion_lectura")

    @property
    def tipo_sugerido(self) -> Expresion | None:
        return self._primera("tipo")

    @property
    def numero_propio(self) -> Expresion | None:
        return self._primera("numero_propio")

    @property
    def numeraciones_secundarias(self) -> tuple[Expresion, ...]:
        return self.de("numeraciones_secundarias")

    @property
    def numeracion_editorial_alternativa(self) -> Expresion | None:
        return self._primera("numeracion_editorial_alternativa")

    @property
    def volumen(self) -> int | None:
        e = self._primera("volumen")
        return e.detalle["entero"] if e else None

    @property
    def anio(self) -> Expresion | None:
        xs = self.de("anio")
        return xs[0] if xs else None

    @property
    def rango(self) -> Expresion | None:
        return self._primera("rango")

    @property
    def entrega(self) -> Expresion | None:
        return self._primera("entrega")

    @property
    def descartados(self) -> tuple[Expresion, ...]:
        return self.de("descartado")

    def a_dict(self) -> dict[str, Any]:
        """Serializable a JSON: solo cadenas, números y listas; sin el nombre ni la carpeta."""
        return {"serie": self.serie, "expresiones": [e.a_dict() for e in self.expresiones]}


# ── Listas cerradas (§4.1, §3.3, §3.4) ──────────────────────────────────────────────────────────

_TIPOS = {
    "anual": "anual", "annual": "anual", "especial": "especial", "special": "especial",
    "avance": "avance", "adelanto": "avance", "preview": "avance", "sneak peek": "avance",
    "variante": "variante", "variant": "variante",
    "recopilacion": "recopilacion", "recopilatorio": "recopilacion", "pack": "recopilacion",
    "compilation": "recopilacion", "bonus book": "contenido_adicional",
}
#: Tipos que admiten número propio (D7); «especial» admite una palabra intermedia.
_CON_PROPIO = {"anual", "especial"}
_ALTERNATIVAS = {"acumulado": "acumulada", "acumulada": "acumulada", "etapa": "de_etapa",
                 "portada": "de_portada", "cover": "de_portada"}

_RE_TIPO = re.compile(r"\b(" + "|".join(sorted((re.sub(" ", r"\\s+", k) for k in _TIPOS), key=len, reverse=True)) + r")\b")
_RE_ALT = re.compile(r"\b(" + "|".join(_ALTERNATIVAS) + r")\b\s*(?:(?:n\.?|no\.?|num\.?)\s*)?(\d+)\b")
_RE_RESOLUCION = re.compile(r"\b(?:\d{3,4}p|\d+\s*(?:dpi|ppp))\b")
_RE_PAGINAS = re.compile(r"\b\d+\s*(?:paginas?|pages?|pags?|pp)(?![a-z])")
_RE_MAS = re.compile(r"(?<![\w+])(?:[^\W\d_]+\+\d+|\d+\+[^\W\d_]+)(?![\w+])")
_RE_ANIV_ANTES = re.compile(r"(?<![\w.])(\d+(?:º|ª|th|st|nd|rd)?)\s*(?:aniversario|anniversary|aniv)\b")
_RE_ANIV_DESPUES = re.compile(r"\b(?:aniversario|anniversary)\s+(\d+)\b(?!\s*(?:de|of)\b)")
_RE_N_DE_M = re.compile(r"\b(?:(\d+)\s*)?(?:de|of)\s*(\d+)\b")
_RE_VOLUMEN = re.compile(r"\bvol(?:umen|ume)?\.?\s*(\d+)\b")
_RE_PARTE = re.compile(r"\b(parte|part)\s+(\d+)\b")
_RE_ALMOHADILLA = re.compile(r"#\s*(\d+)(?:([.,])(\d+))?")
_RE_ANIO = re.compile(r"(?<![\w.,])(?:19|20)\d{2}(?![\w.,])")
_RE_CIFRA_LETRA = re.compile(r"(?<![\w#.,])\d+[A-Za-z]+(?![\w])")
_RE_PREFIJO = re.compile(r"^(\d{1,4})(?P<sep> - | _ |\. |\.- |- )(?=\S)")
_RE_PREFIJO_DECIMAL = re.compile(r"^(\d{1,4}[.,]\d+)(?=[ _])")
_RE_PREFIJO_SIN_SEP = re.compile(r"^(\d{1,4})(?=[ _])")
_RE_GRUPO = re.compile(r"\(([^()]*)\)|\[([^\[\]]*)\]")
_RE_RANGO_CON = re.compile(r"#\s*((\d{1,4})\s*(?:[-–]|\s+(?:a|al)\s+)\s*(\d{1,4})([a-z]{1,2})?)(?![\w])")
_RE_RANGO_SIN = re.compile(r"(?<![\w.,#\-–])((\d{1,4})(?:\s*[-–]\s*|\s+(?:a|al)\s+)(\d{1,4})([a-z]{1,2})?)(?![\w])")
#: Tres o más cifras unidas por guiones con espacios (`12 - 14 - 16`): se conservan sin elegir ninguna (enmienda N).
_RE_CADENA = re.compile(r"(?<![\w.,#\-–])(\d{1,4}(?:\s+[-–]\s+\d{1,4}){2,})(?![\w])")
#: Lecturas posibles (sin elegir) de cada par ambiguo: enmienda N (sin `#`) y enmienda P (con `#` en un grupo).
_LECTURAS_N = ("rango_invertido", "titulo_y_numero")
_LECTURAS_P = {"decreciente": ("rango_invertido", "numero_y_secundaria"), "igual": ("rango_degenerado", "numero_y_secundaria")}
_RE_URL = re.compile(r"%25[0-9A-Fa-f]{2}|%[0-9A-Fa-f]{2}")  # enmienda O: `%XX` (y la doble codificación `%25XX`) es una unidad
_RE_V_CORTO = re.compile(r"(?:(?<!\S)|(?<=\s-))v(\.?)(\d{1,3})(?![\w]|[.,]\d)")
_RE_TOMO = re.compile(r"\btomo\s+(\d{1,4})(?![\w]|[.,]\d)")
_RE_PROPIO_ANIO = re.compile(r"\s+((?:19|20)\d{2})\s*#\s*(\d{1,4})\b")
_RE_INICIAL = re.compile(r"\d{1,4}(?![\w.,])")
_RE_CIFRA_LETRA_TOTAL = re.compile(r"(\d{1,4})([A-Za-z]{1,2})")
_RE_DECIMAL_TOTAL = re.compile(r"(\d{1,4})([.,]\d{1,2})")
_RE_VERSION_ANTES = re.compile(r"(?:\bv\.?|\bvol\.?\s*)$")
#: Cifra+letra que forma parte de un título (lista cerrada versionada; 3.6): no se ofrece como candidato a número.
_TITULO_CIFRA_LETRA = frozenset({"3d", "2d", "4k", "8k", "1st", "2nd", "3rd", "4th", "4x4"})
#: Extensiones técnicas: `Zorvak.cbz.001` no es un número tras un punto (3.7).
_EXTENSIONES_TECNICAS = frozenset({"cbz", "cbr", "cb7", "pdf", "epub", "zip", "rar", "7z"})
_POSIBLES_TOMO = ["publicacion_numerada", "recopilatorio", "volumen"]


def _plegar(texto: str) -> str:
    """Minúsculas y sin acentos, **del mismo largo** que el original (las posiciones valen para ambos)."""
    salida = []
    for c in texto:
        d = unicodedata.normalize("NFD", c)[0].lower()
        salida.append(d if len(d) == 1 else c)
    return "".join(salida)


def _es_anio(digitos: str) -> bool:
    return len(digitos) == 4 and 1900 <= int(digitos) <= 2099


class _Observador:
    """Recorre un texto (el nombre sin extensión) reclamando tramos en orden de prioridad."""

    def __init__(self, texto: str, origen: Origen, fragmentos: Sequence[Fragmento]) -> None:
        self.t = texto
        self.fr = _validar(texto, fragmentos)
        self.w = texto.replace("_", " ")  # el guion bajo es separador de facto (igual que el parser)
        self.f = _plegar(self.w)
        self.origen = origen
        self.reclamado: list[tuple[int, int]] = []
        self.salida: list[Expresion] = []
        self.grupos = [(m.start(), m.end(), "(" if m.group(1) is not None else "[") for m in _RE_GRUPO.finditer(self.w)]
        self.urls: list[tuple[int, int]] = []

    # utilidades
    def cifras(self, desde: int = 0, hasta: int | None = None) -> list[tuple[int, int]]:
        """Cifras como tramos `(inicio, fin)`; «12.5» y «12,5» (cifra, `.` o `,`, cifra) cuentan como una."""
        salida: list[tuple[int, int]] = []
        i, n = 0, len(self.fr)
        while i < n:
            f = self.fr[i]
            if f.tipo == "digitos":
                fin = f.fin
                if i + 2 < n and self.fr[i + 1].tipo == "simbolo" and self.fr[i + 1].literal in ".," and self.fr[i + 2].tipo == "digitos":
                    fin = self.fr[i + 2].fin
                    i += 2
                if f.inicio >= desde and (hasta is None or fin <= hasta):
                    salida.append((f.inicio, fin))
            i += 1
        return salida

    def digitos_sueltos(self, maximo: int | None) -> list[tuple[int, int]]:
        """Fragmentos de cifras no pegados a letras ni a `.`, `,` o `#` antes, ni a letras después (y de ≤ `maximo` cifras)."""
        salida = []
        for i, f in enumerate(self.fr):
            if f.tipo != "digitos" or (maximo is not None and len(f.literal) > maximo):
                continue
            previo = self.fr[i - 1] if i else None
            siguiente = self.fr[i + 1] if i + 1 < len(self.fr) else None
            if previo and self.en_url(previo.inicio):
                previo = None  # el código `%XX` es una unidad aparte: no pega la cifra a nada (enmienda O)
            if previo and (previo.tipo == "letras" or previo.literal[-1] in ".,#"):
                continue
            if siguiente and siguiente.tipo == "letras":
                continue
            salida.append((f.inicio, f.fin))
        return salida

    def en_url(self, pos: int) -> bool:
        return any(s <= pos < e for s, e in self.urls)

    def _cortar_en_urls(self) -> None:
        """Parte los fragmentos que cruzan el borde de un `%XX` (`%2012` → `%`, `20`, `12`); los tramos conservan su tipo."""
        cortes = sorted({x for s, e in self.urls for x in (s, e)})
        nuevos: list[Fragmento] = []
        for f in self.fr:
            puntos = [c for c in cortes if f.inicio < c < f.fin]
            ini = f.inicio
            for c in [*puntos, f.fin]:
                nuevos.append(Fragmento(self.t[ini:c], ini, c, f.tipo))
                ini = c
        self.fr = tuple(nuevos)

    def libre(self, a: int, b: int) -> bool:
        return not any(a < e and s < b for s, e in self.reclamado)

    def en_grupo(self, a: int) -> str | None:
        for s, e, tipo in self.grupos:
            if s < a < e:
                return tipo
        return None

    def emitir(self, a: int, b: int, funcion: str, estado: Estado, regla: str, detalle: dict[str, Any] | None = None,
               reclamar: bool = True) -> Expresion:
        e = Expresion(self.t[a:b], a, b, self.origen, funcion, estado, regla, detalle or {})
        self.salida.append(e)
        if reclamar:
            self.reclamado.append((a, b))
        return e

    def anotar(self, a: int, b: int, funcion: str, estado: Estado, regla: str, detalle: dict[str, Any] | None = None) -> None:
        """Añade una expresión derivada de un tramo ya reclamado (no reclama de nuevo)."""
        self.salida.append(Expresion(self.t[a:b], a, b, self.origen, funcion, estado, regla, detalle or {}))

    def descartar(self, a: int, b: int, motivo: str, regla: str) -> None:
        self.emitir(a, b, "descartado", Estado.OBSERVACION, regla, {"motivo": motivo})

    # sufijo (D5, P5, P8, P9, P10)
    def _sufijo(self, p: int, con_almohadilla: bool) -> tuple[int, int, str] | None:
        """(inicio, fin, unión) del sufijo de letras que sigue a un número que acaba en `p`."""
        t = self.t
        n = len(t)
        if p < n and t[p].isascii() and t[p].isalpha():
            q = p
            while q < n and t[q].isalpha():
                q += 1
            return (p, q, "pegado") if con_almohadilla and q - p <= 2 and t[p:q].isascii() else None
        if p + 1 < n and t[p] == "-" and t[p + 1].isascii() and t[p + 1].isalpha():
            q = p + 1
            while q < n and t[q].isalpha():
                q += 1
            if q - (p + 1) <= 2 and t[p + 1:q].isascii():
                return p + 1, q, "guion"
            return None
        q = p
        while q < n and t[q] == " ":
            q += 1
        if q > p and q < n and t[q].isascii() and t[q].isalpha() and (q + 1 >= n or not t[q + 1].isalpha()):
            resto = t[q + 1:].strip()
            if t[q].isupper() or not resto:
                return q, q + 1, "espacio"
        return None

    def numero(self, a: int, b: int, *, marca: str, regla: str, decimal: tuple[int, int] | None = None) -> None:
        """Emite número escrito + base (+ sufijo o decimal) para los dígitos `[a, b)`."""
        con_almohadilla = marca == "almohadilla"
        fin = decimal[1] if decimal else b
        suf = None if decimal else self._sufijo(b, con_almohadilla)
        if suf:
            fin = suf[1]
        self.emitir(a, fin, "numero_escrito", Estado.OBSERVACION, regla, {"marca": marca})
        self.anotar(a, b, "base", Estado.OBSERVACION, regla, {"entero": int(self.t[a:b])})
        if decimal:
            self.anotar(decimal[0], decimal[1], "decimal", Estado.SIN_ATRIBUIR, "DEC-ALMOHADILLA", {"marca": marca})
        if suf:
            self.anotar(suf[0], suf[1], "sufijo", Estado.SIN_ATRIBUIR, "SUF-" + suf[2].upper(), {"union": suf[2]})

    # ── pasos ───────────────────────────────────────────────────────────────────────────────────
    def protecciones(self) -> None:
        for m in _RE_URL.finditer(self.w):  # enmienda O: primero, antes que cualquier regla de cifras
            self.urls.append((m.start(), m.end()))
        if self.urls:
            self._cortar_en_urls()
        for a, b in self.urls:
            self.descartar(a, b, "codificacion-url-doble" if self.w[a:a + 3] == "%25" else "codificacion-url", "P7A-URL")
        for m in _RE_RESOLUCION.finditer(self.f):
            if self.libre(m.start(), m.end()):
                self.descartar(m.start(), m.end(), "resolucion", "P7A-RESOLUCION")
        for m in _RE_PAGINAS.finditer(self.f):
            if self.libre(m.start(), m.end()):
                self.descartar(m.start(), m.end(), "paginas", "P7A-PAGINAS")
        for m in _RE_MAS.finditer(self.w):
            if self.libre(m.start(), m.end()):
                self.descartar(m.start(), m.end(), "token-con-mas", "P3")
        for er, motivo in ((_RE_ANIV_ANTES, "aniversario"), (_RE_ANIV_DESPUES, "aniversario")):
            for m in er.finditer(self.f):
                if self.libre(m.start(1), m.end(1)):
                    self.descartar(m.start(1), m.end(1), motivo, "P2")

    def entregas_y_volumen(self) -> None:
        for m in _RE_N_DE_M.finditer(self.f):
            if self.libre(m.start(), m.end()):
                parte = int(m.group(1)) if m.group(1) else None
                if parte is None and (_es_anio(m.group(2)) or not self.f[:m.start()].rstrip().endswith(("(", "["))):
                    # BL-INT7a.3 (H-11): «The Spirit of 2000» es un título. El año lo observa `anios`; otra cifra, sin atribuir
                    if not _es_anio(m.group(2)):
                        self.emitir(m.start(2), m.end(2), "candidato", Estado.SIN_ATRIBUIR, "CAND-DE-M",
                                    {"entero": int(m.group(2))})
                    continue
                self.emitir(m.start(), m.end(), "entrega", Estado.OBSERVACION, "D11-N-DE-M",
                            {"parte": parte, "total": int(m.group(2))})
        for m in _RE_VOLUMEN.finditer(self.f):
            if self.libre(m.start(), m.end()):
                self.emitir(m.start(), m.end(), "volumen", Estado.OBSERVACION, "D8-VOL", {"entero": int(m.group(1))})
        for m in _RE_PARTE.finditer(self.f):
            if self.libre(m.start(), m.end()):
                self.emitir(m.start(), m.start(1) + len(m.group(1)), "tipo", Estado.HIPOTESIS, "VOC-PARTE",
                            {"valor": "parte"}, reclamar=False)
                self.emitir(m.start(), m.end(), "entrega", Estado.OBSERVACION, "D11-PARTE",
                            {"parte": int(m.group(2)), "total": None})
        for m in _RE_V_CORTO.finditer(self.f):  # 3.2: `v2` sin «Vol»; candidato, nunca hecho
            if self.libre(m.start(), m.end()) and self.en_grupo(m.start()) is None:
                self.emitir(m.start(), m.end(), "volumen", Estado.HIPOTESIS, "D8-V-CORTO",
                            {"entero": int(m.group(2)), "forma": "v." if m.group(1) else "v"})

    def tomos(self) -> None:
        """Enmienda M: «Tomo N» es tipo `tomo` + número `tomo`; no es número escrito ni volumen (posibles sin elegir)."""
        for m in _RE_TOMO.finditer(self.f):
            palabra, num = (m.start(), m.start() + 4), (m.start(1), m.end(1))
            if _es_anio(m.group(1)) or not self.libre(*palabra):
                continue
            entrega = next((e for e in self.salida if e.funcion_candidata == "entrega" and e.inicio == num[0]), None)
            if not (self.libre(*num) or entrega):
                continue
            self.emitir(*palabra, "tipo", Estado.HIPOTESIS, "VOC-TOMO", {"valor": "tomo"})
            detalle = {"entero": int(m.group(1)), "posibles": list(_POSIBLES_TOMO)}
            if entrega:  # «Tomo 3 de 5»: la entrega de D11 se conserva tal cual; `tomo` se anota sobre su número
                self.anotar(*num, "tomo", Estado.HIPOTESIS, "VOC-TOMO", detalle)
            else:
                self.emitir(*num, "tomo", Estado.HIPOTESIS, "VOC-TOMO", detalle)

    def alternativas(self) -> None:
        for m in _RE_ALT.finditer(self.f):
            a, b = m.start(1), m.end(1)
            if self.libre(a, b) and self.libre(m.start(2), m.end(2)):
                valor = _ALTERNATIVAS[m.group(1)]
                self.emitir(a, b, "numeracion_editorial_alternativa", Estado.SIN_ATRIBUIR, "ALT-" + valor.upper(), {"valor": valor})
                self.emitir(m.start(2), m.end(2), "numeraciones_secundarias", Estado.SIN_ATRIBUIR, "D13-ALT")

    def tipos_candidatos(self) -> list[tuple[int, int, str]]:
        """Palabras del vocabulario: las que llevan número propio se reconocen ya; las demás, por contexto."""
        pendientes: list[tuple[int, int, str]] = []
        for m in _RE_TIPO.finditer(self.f):
            a, b = m.start(1), m.end(1)
            if not self.libre(a, b):
                continue
            valor = _TIPOS[re.sub(r"\s+", " ", m.group(1))]
            if valor in _CON_PROPIO:
                ya = _RE_PROPIO_ANIO.match(self.f, b)
                if ya and self.libre(ya.start(1), ya.end(1)) and self.libre(ya.start(2), ya.end(2)):
                    # 3.3-A: «Anual 2008 #3» → tipo, año intercalado y número propio (el `#` no es de la serie)
                    self.emitir(a, b, "tipo", Estado.HIPOTESIS, "VOC-" + valor.upper(), {"valor": valor})
                    self.emitir(ya.start(1), ya.end(1), "anio", Estado.OBSERVACION, "P1-INTERCALADO", {"valor": int(ya.group(1))})
                    self.emitir(ya.start(2), ya.end(2), "numero_propio", Estado.HIPOTESIS, "D7-PROPIO",
                                {"de": valor, "con_anio": True})
                    self.reclamado.append((self.f.index("#", ya.end(1)), ya.end(2)))
                    continue
                inter = r"(?P<inter>\s+(?!(?:de|of)\b)[a-z]{2,}\b)?" if valor == "especial" else ""
                p = re.compile(inter + r"\s*(?P<almo>#?)\s*(?P<num>\d{1,4})\b").match(self.f, b)
                if p and inter and p.group("inter") and p.group("almo"):
                    p = None  # «Special Forces #3»: con palabra intermedia y almohadilla el número es el de la serie (C-50)
                if p and self.libre(p.start("num"), p.end("num")) and not _es_anio(p.group("num")):
                    self.emitir(a, b, "tipo", Estado.HIPOTESIS, "VOC-" + valor.upper(), {"valor": valor})
                    ini = p.start("almo") if p.group("almo") else p.start("num")
                    self.emitir(p.start("num"), p.end("num"), "numero_propio", Estado.HIPOTESIS, "D7-PROPIO", {"de": valor})
                    self.reclamado.append((ini, p.end("num")))
                    continue
                if re.compile(r"\s*\d+\s*(?:de|of)\s*\d+").match(self.f, b):
                    self.emitir(a, b, "tipo", Estado.HIPOTESIS, "VOC-" + valor.upper(), {"valor": valor})
                    continue
            pendientes.append((a, b, valor))
        return pendientes

    def cadenas(self) -> None:
        """Enmienda N: `12 - 14 - 16` conserva las tres cifras como ambiguas; ninguna es rango ni número."""
        for m in _RE_CADENA.finditer(self.f):
            a, b = m.start(1), m.end(1)
            cifras = [(x.start() + a, x.end() + a) for x in re.finditer(r"\d+", self.f[a:b])]
            if (not self.libre(a, b) or self.en_grupo(a) or any(_es_anio(self.t[x:y]) for x, y in cifras)):
                continue
            for x, y in cifras:
                self.emitir(x, y, "candidato", Estado.SIN_ATRIBUIR, "AMB-CIFRAS-GUION")

    def _varias_almohadillas(self, pos: int) -> bool:
        return any(s < pos < e and self.w.count("#", s, e) > 1 for s, e, _ in self.grupos)

    def _par_ambiguo(self, m: re.Match[str], orden: str, lecturas: tuple[str, str]) -> None:
        """Conserva los dos extremos como candidatos sin atribuir; ninguno se promueve."""
        for g, posicion, otro in ((2, "primera", 3), (3, "segunda", 2)):
            self.emitir(m.start(g), m.end(g), "candidato", Estado.SIN_ATRIBUIR, "AMB-RANGO-DECRECIENTE",
                        {"orden": orden, "posicion": posicion, "par": self.t[m.start(otro):m.end(otro)],
                         "lecturas": list(lecturas)})

    def _no_creciente(self, m: re.Match[str], *, con_almohadilla: bool, en_grupo: bool, espaciado: bool) -> None:
        """Un par que no crece nunca es un rango; solo dos formas se conservan como ambiguas.

        Enmienda P: con `#` dentro de un grupo, `(#5-1)` o `[#1-1]`. Enmienda N: sin `#` y con espacios,
        `169 - 164`. El resto queda para los pasos siguientes.
        """
        if m.group(4):
            return
        orden = "igual" if int(m.group(3)) == int(m.group(2)) else "decreciente"
        if con_almohadilla and en_grupo:
            self._par_ambiguo(m, orden, _LECTURAS_P[orden])
            self.reclamado.append((m.start(), m.start(1)))
        elif not con_almohadilla and espaciado and orden == "decreciente":
            self._par_ambiguo(m, orden, _LECTURAS_N)

    def rangos(self) -> None:
        for er in (_RE_RANGO_CON, _RE_RANGO_SIN):
            for m in er.finditer(self.f):
                a, b = m.start(1), m.end(1)
                x, y = m.group(2), m.group(3)
                if not self.libre(m.start(), b) or _es_anio(x) or _es_anio(y):
                    continue
                grupo = self.en_grupo(a)
                if grupo == "[" and (er is _RE_RANGO_SIN or self._varias_almohadillas(a)):
                    continue  # la etiqueta se protege; solo un rango con `#` se lee como entre paréntesis
                union = self.f[m.end(2):m.start(3)]
                espaciado = bool(re.search(r"\s", union))
                if er is _RE_RANGO_SIN and espaciado and re.search(r"[-–]\s*$", self.f[:m.start()]):
                    continue  # forma parte de una cadena de guiones (fecha, `1 - 12 - 3`): no es un rango
                if int(y) <= int(x):
                    self._no_creciente(m, con_almohadilla=er is _RE_RANGO_CON, en_grupo=grupo is not None, espaciado=espaciado)
                    continue
                if er is _RE_RANGO_SIN and a == 0 and espaciado and re.search(r"[-–]", union):
                    continue  # `051 - 052 Zorvak`: el prefijo manda (A3); se conserva como ambigüedad en `prefijo`
                suf = m.group(4)
                self.emitir(a, b, "rango", Estado.OBSERVACION, "D10-RANGO", {
                    "inicio": self.t[m.start(2):m.end(2)], "fin": self.t[m.start(3):m.end(4) if suf else m.end(3)],
                    "base_inicio": int(x), "base_fin": int(y), "sufijo_fin": self.t[m.start(4):m.end(4)] if suf else None,
                    "funcion_sufijo": "sin_atribuir" if suf else None,
                    "separador": "al" if re.search(r"\sal\s", union) else "a" if re.search(r"\sa\s", union) else "-"})
                self.reclamado.append((m.start(), m.start(1)))

    def numero_con_almohadilla(self) -> Expresion | None:
        principal = None
        for m in _RE_ALMOHADILLA.finditer(self.w):
            a, b = m.start(1), m.end(1)
            if not self.libre(m.start(), m.end()):
                continue
            if principal is not None:
                self.descartar(a, m.end(), "almohadilla-adicional", "P-NUM-EXTRA")
                continue
            dec = (m.start(2), m.end(3)) if m.group(2) else None
            self.numero(a, b, marca="almohadilla", regla="D3-ALMOHADILLA", decimal=dec)
            principal = next(e for e in reversed(self.salida) if e.funcion_candidata == "numero_escrito")
            self.reclamado.append((m.start(), principal.fin if dec is None else m.end()))
        return principal

    def prefijo(self) -> tuple[int, int, str | None] | None:
        """Prefijo numérico del nombre: reclama su tramo y devuelve (inicio, fin, separador) para decidir luego."""
        m = _RE_PREFIJO_DECIMAL.match(self.t)
        if m:
            self.emitir(m.start(1), m.end(1), "decimal", Estado.SIN_ATRIBUIR, "POS-DECIMAL", {"marca": "prefijo"})
            return None
        m = _RE_PREFIJO.match(self.t) or _RE_PREFIJO_SIN_SEP.match(self.t)
        if not m or not self.libre(m.start(1), m.end(1)):
            return None
        if _es_anio(m.group(1)):
            self.emitir(m.start(1), m.end(1), "anio", Estado.OBSERVACION, "P1-PREFIJO", {"valor": int(m.group(1))})
            return None
        sep = m.groupdict().get("sep")
        self.reclamado.append((m.start(1), m.end(1)))
        return m.start(1), m.end(1), sep

    def cifras_con_letra(self) -> None:
        for m in _RE_CIFRA_LETRA.finditer(self.w):
            if self.libre(m.start(), m.end()):
                self.descartar(m.start(), m.end(), "cifra-letra-en-titulo", "P5")

    def anios(self, inicio_numero: int | None) -> None:
        for m in _RE_ANIO.finditer(self.w):
            a, b = m.start(), m.end()
            if not self.libre(a, b):
                continue
            if self.en_grupo(a) or inicio_numero is None or a > inicio_numero:
                self.emitir(a, b, "anio", Estado.OBSERVACION, "P1-PAR" if self.en_grupo(a) else "P1-SUELTO",
                            {"valor": int(m.group())})
            else:
                self.descartar(a, b, "anio-en-titulo", "P1")

    def numero_suelto(self, arranques: list[int]) -> Expresion | None:
        """Número sin `#`: el último que cierra el nombre o precede a un paréntesis, corchete, guion o palabra de tipo."""
        candidatos = []
        for a, b in self.digitos_sueltos(4):
            if not self.libre(a, b) or self.en_grupo(a):
                continue
            if re.match(r"[.,]\d", self.w[b:b + 2]):
                continue
            suf = self._sufijo(b, False)
            fin = suf[1] if suf else b
            resto = self.w[fin:]
            sig = fin + (len(resto) - len(resto.lstrip()))
            if resto.strip() == "" or resto.lstrip()[:1] in "([-–" or sig in arranques:
                candidatos.append((a, b))
        if not candidatos:
            return None
        a, b = candidatos[-1]
        self.numero(a, b, marca="suelto", regla="D3-SUELTO")
        principal = next(e for e in reversed(self.salida) if e.funcion_candidata == "numero_escrito")
        return principal

    def secundarias(self) -> None:
        for s, e, tipo in self.grupos:
            for a, b in self.cifras(s + 1, e - 1):
                if not self.libre(a, b):
                    continue
                if a > 0 and self.w[a - 1].isalpha():
                    self.descartar(a, b, "cifra-pegada-a-letra", "P5")
                elif "." in self.t[a:b] or "," in self.t[a:b]:
                    self.descartar(a, b, "decimal-sin-almohadilla" if tipo == "(" else "etiqueta-con-cifra", "P7-DEC")
                elif tipo == "(":
                    self.emitir(a, b, "numeraciones_secundarias", Estado.SIN_ATRIBUIR, "D13-PAR")
                else:
                    self.descartar(a, b, "etiqueta-con-cifra", "P7A-ETIQUETA")

    def restantes(self) -> None:
        for a, b in self.cifras():
            if self.libre(a, b):
                dec = "." in self.t[a:b] or "," in self.t[a:b]
                self.descartar(a, b, "decimal-sin-almohadilla" if dec else "cifra-en-titulo",
                               "DEC-SIN-ALMOHADILLA" if dec else "P-TITULO")

    def _cierra(self, fin: int) -> bool:
        """El tramo cierra el nombre o precede a un grupo, un guion o una palabra de tipo (3.6/3.7)."""
        resto = self.t[fin:]
        if not resto.strip():
            return True
        if re.match(r"\s*[(\[]|\s*[-–]", resto):
            return True
        return bool(re.match(r"\s+(?:" + "|".join(re.escape(k) for k in _TIPOS) + r")\b", self.f[fin:]))

    def candidatos_por_forma(self) -> None:
        """BL-INT7a.1 3.6/3.7: lo descartado por forma se conserva además como candidato sin atribuir (Q-1).
        Solo si ninguna expresión principal (número escrito, rango, tomo) ha reclamado el nombre."""
        if any(e.funcion_candidata in ("numero_escrito", "rango", "tomo", "numero_propio") for e in self.salida):
            return
        for e in [x for x in self.salida if x.funcion_candidata == "descartado"]:
            a, b = e.inicio, e.fin
            motivo = e.detalle.get("motivo")
            if not self._cierra(b) or self.en_grupo(a):
                continue
            if motivo == "cifra-letra-en-titulo":
                m = _RE_CIFRA_LETRA_TOTAL.fullmatch(e.literal)
                if (m and not _es_anio(m.group(1)) and e.literal.lower() not in _TITULO_CIFRA_LETRA
                        and not (a and self.t[a - 1] == "#")):
                    self.anotar(a, b, "candidato", Estado.SIN_ATRIBUIR, "CAND-CIFRA-LETRA",
                                {"entero": int(m.group(1)), "sufijo": m.group(2), "union": "pegado"})
            elif motivo == "decimal-sin-almohadilla":
                m = _RE_DECIMAL_TOTAL.fullmatch(e.literal)
                if m and not _RE_VERSION_ANTES.search(self.f[:a]) and not re.match(r"[.,]\d", self.t[b:b + 2]):
                    self.anotar(a, b, "candidato", Estado.SIN_ATRIBUIR, "CAND-DECIMAL",
                                {"entero": int(m.group(1)), "decimal": m.group(2)})
            elif motivo == "cifra-en-titulo" and e.regla == "P-TITULO" and re.fullmatch(r"\d{1,3}", e.literal):
                antes = self.t[:a]
                previa = re.search(r"([A-Za-z0-9]+)\.$", antes)
                if previa and re.search(r"[A-Za-z]$", previa.group(1)) and previa.group(1).lower() not in _EXTENSIONES_TECNICAS:
                    anterior = re.search(r"([A-Za-z0-9]+)\.[A-Za-z0-9]*\.$", antes)
                    if anterior and anterior.group(1).lower() in _EXTENSIONES_TECNICAS:
                        continue
                    self.anotar(a, b, "candidato", Estado.SIN_ATRIBUIR, "CAND-PUNTO",
                                {"entero": int(e.literal), "marca": "punto"})

    # ── orquestación ────────────────────────────────────────────────────────────────────────────
    def observar_nombre(self) -> list[Expresion]:
        self.protecciones()
        self.entregas_y_volumen()
        self.tomos()
        self.alternativas()
        pendientes = self.tipos_candidatos()
        self.cadenas()
        self.rangos()
        prefijo = self.prefijo()
        self.cifras_con_letra()
        principal = self.numero_con_almohadilla()
        self.anios(None)
        if principal is None:
            principal = self.numero_suelto([a for a, _, _ in pendientes])
        # P1: solo ahora se conoce el inicio del número editorial
        self._reclasificar_anios(principal)
        tiene_numero = principal is not None or any(e.funcion_candidata == "rango" for e in self.salida)
        fin_numero = principal.fin if principal is not None else None
        for a, b, valor in pendientes:
            previo = self.w[:a].rstrip()
            despues = fin_numero is not None and a >= fin_numero
            if despues or self.en_grupo(a) or previo.endswith(("-", "–")):
                self.emitir(a, b, "tipo", Estado.HIPOTESIS, "VOC-" + valor.upper(), {"valor": valor}, reclamar=False)
        self.secundarias()
        self.restantes()
        self.candidatos_por_forma()
        if prefijo:
            a, b, sep = prefijo
            siguiente = _RE_INICIAL.match(self.t, b + len(sep)) if sep and sep.strip() == "-" else None
            if siguiente and not tiene_numero and not _es_anio(siguiente.group()):
                # enmienda N: `051 - 052 Zorvak` no es un rango; el prefijo se conserva y la segunda cifra queda ambigua
                self.salida.append(Expresion(self.t[a:b], a, b, self.origen, "posicion_lectura", Estado.HIPOTESIS,
                                             "POS-SEP", {"entero": int(self.t[a:b]), "separador": "-"}))
                self.anotar(siguiente.start(), siguiente.end(), "candidato", Estado.SIN_ATRIBUIR, "AMB-RANGO-INICIAL")
            elif sep and tiene_numero:
                self.salida.append(Expresion(self.t[a:b], a, b, self.origen, "posicion_lectura", Estado.HIPOTESIS,
                                             "POS-SEP", {"entero": int(self.t[a:b]), "separador": sep.strip() or sep}))
            elif tiene_numero:
                self.salida.append(Expresion(self.t[a:b], a, b, self.origen, "posicion_lectura", Estado.SIN_ATRIBUIR,
                                             "POS-SIN-SEP", {"entero": int(self.t[a:b]), "separador": None}))
            else:
                self.salida.append(Expresion(self.t[a:b], a, b, self.origen, "candidato", Estado.SIN_ATRIBUIR,
                                             "POS-CANDIDATO", {"entero": int(self.t[a:b])}))
        return self.salida

    def _reclasificar_anios(self, principal: Expresion | None) -> None:
        """P1 fuera de paréntesis: antes del número editorial es título; después, año."""
        if principal is None:
            return
        for i, e in enumerate(self.salida):
            if e.funcion_candidata == "anio" and e.regla == "P1-SUELTO" and e.inicio < principal.inicio:
                self.salida[i] = Expresion(e.literal, e.inicio, e.fin, e.origen, "descartado", Estado.OBSERVACION, "P1",
                                           {"motivo": "anio-en-titulo"})

    def observar_carpeta(self) -> list[Expresion]:
        """P4/A6: una cifra de la carpeta es solo una pista independiente, sin atribuir."""
        for m in _RE_ANIO.finditer(self.w):
            self.emitir(m.start(), m.end(), "anio", Estado.OBSERVACION, "P1-CARPETA", {"valor": int(m.group())})
        for a, b in self.digitos_sueltos(None):
            if self.libre(a, b):
                self.emitir(a, b, "candidato", Estado.SIN_ATRIBUIR, "P4-CARPETA")
        return self.salida


def _orden(e: Expresion) -> tuple[int, int, int]:
    return list(Origen).index(e.origen), e.inicio, -e.fin


def observar_numeracion(nombre: str, *, carpeta: str | None = None, lexer: Lexer = fragmentar) -> NumeracionObservada:
    """Conserva cada expresión numérica de `nombre` (y las pistas de `carpeta`), sin interpretar el sufijo."""
    ext = FILE_EXT_PATTERN.search(nombre)
    texto = nombre[: ext.start()] if ext else nombre
    expresiones = _Observador(texto, Origen.NOMBRE, lexer(texto)).observar_nombre()
    if carpeta:
        segmentos = carpeta.split("/")
        inicio = 0
        for i, seg in enumerate(segmentos):
            origen = Origen.CARPETA if i == len(segmentos) - 1 else Origen.CARPETA_SUPERIOR
            for e in _Observador(seg, origen, lexer(seg)).observar_carpeta():
                expresiones.append(Expresion(e.literal, e.inicio + inicio, e.fin + inicio, e.origen, e.funcion_candidata,
                                             e.estado, e.regla, e.detalle))
            inicio += len(seg) + 1
    serie = parse_comic_filename(nombre).series
    return NumeracionObservada(serie=serie, expresiones=tuple(sorted(expresiones, key=_orden)))
