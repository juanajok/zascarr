"""BL-BIB6: leer y escribir órdenes de lectura en CBL (XML). Puro: sin BD, disco ni red.

El fichero es de terceros: se lee en *streaming* con `pyexpat`, sin construir el árbol; una DTD
o cualquier declaración de entidad se rechaza en cuanto aparece, antes de expandir nada.
"""
from __future__ import annotations

import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from xml.parsers import expat

MAX_BYTES = 240 * 1024
MAX_ENTRADAS = 2000
MAX_PROFUNDIDAD = 8
MAX_NOMBRE = 255
#: Como las columnas `Series.title` e `Issue.issue_number`.
MAX_SERIE = 500
MAX_NUMERO = 20
_MAX_CIFRAS_ID = 18

_CIFRAS = re.compile(r"[0-9]+")
#: Lo que XML 1.0 no admite (se conservan tabulador y salto de línea).
_NO_XML = re.compile("[^\t\n -퟿-�\U00010000-\U0010ffff]")


#: Controles bidireccionales que pueden falsear el orden visual de un texto.
_SIN_BIDI = re.compile("[\u202a-\u202e\u2066-\u2069]")


class CblError(ValueError):
    """Rechazo con texto para el coleccionista; nunca lleva contenido del fichero."""
    mensaje = "No se puede leer el fichero: no parece una lista CBL."

    def __init__(self) -> None:
        super().__init__(self.mensaje)


class CblIlegibleError(CblError):
    pass


class CblNoAdmitidoError(CblError):
    mensaje = ("Este fichero trae declaraciones internas que no se aceptan por seguridad. "
               "Prueba con otra copia de la lista.")


class CblDemasiadosNumerosError(CblError):
    mensaje = "La lista tiene más de 2.000 números. Divídela en partes más pequeñas."


class CblDemasiadoGrandeError(CblError):
    mensaje = "El fichero pasa de 240 KB. Divide la lista en partes más pequeñas."


class CblVacioError(CblError):
    mensaje = "El fichero no trae ningún número."


@dataclass(frozen=True)
class EntradaCbl:
    posicion: int
    serie: str
    numero: str
    volumen: int | None
    anio: int | None
    cv_serie: int | None
    cv_numero: int | None
    valida: bool


@dataclass(frozen=True)
class ListaCbl:
    nombre: str
    entradas: list[EntradaCbl]


@dataclass(frozen=True)
class LibroCbl:
    """Un número de una lista propia, listo para exportar."""
    serie: str
    numero: str | None
    volumen: int | None
    anio: int | None
    cv_serie: int | None
    cv_numero: int | None


def _limpio(texto: str) -> str:
    """Espacios plegados y sin caracteres de control."""
    plegado = " ".join(texto.split())
    sin_control = "".join(c for c in plegado if unicodedata.category(c) != "Cc")
    return _SIN_BIDI.sub("", sin_control)


def _entero(texto: str | None, cifras: int) -> int | None:
    texto = (texto or "").strip()
    if len(texto) > cifras or not _CIFRAS.fullmatch(texto):
        return None
    return int(texto) or None


class _Lector:
    def __init__(self) -> None:
        self.pila: list[str] = []
        self.nombre: list[str] = []
        self.largo_nombre = 0
        self.libros: list[dict] = []
        self.libro: dict | None = None

    def inicio(self, etiqueta: str, atributos: dict) -> None:
        if not self.pila and etiqueta != "ReadingList":
            raise CblIlegibleError
        self.pila.append(etiqueta)
        if len(self.pila) > MAX_PROFUNDIDAD:
            raise CblIlegibleError
        ruta = self.pila[1:]
        if ruta == ["Books", "Book"]:
            if len(self.libros) >= MAX_ENTRADAS:
                raise CblDemasiadosNumerosError
            self.libro = {"atributos": atributos}
            self.libros.append(self.libro)
        elif ruta == ["Books", "Book", "Database"] and atributos.get("Name") == "cv":
            self.libro["cv_serie"] = _entero(atributos.get("Series"), _MAX_CIFRAS_ID)
            self.libro["cv_numero"] = _entero(atributos.get("Issue"), _MAX_CIFRAS_ID)

    def fin(self, _etiqueta: str) -> None:
        self.pila.pop()

    def texto(self, datos: str) -> None:
        if self.pila[1:] == ["Name"] and self.largo_nombre < MAX_NOMBRE:
            self.nombre.append(datos[:MAX_NOMBRE - self.largo_nombre])
            self.largo_nombre += len(self.nombre[-1])


def _prohibido(*_args) -> None:
    raise CblNoAdmitidoError


def _entrada(posicion: int, libro: dict) -> EntradaCbl:
    atributos = libro["atributos"]
    serie_cruda, numero_crudo = atributos.get("Series", ""), atributos.get("Number", "")
    cabe = len(serie_cruda) <= MAX_SERIE and len(numero_crudo) <= MAX_NUMERO
    serie = _limpio(serie_cruda[:MAX_SERIE])
    numero = _limpio(numero_crudo[:MAX_NUMERO])
    return EntradaCbl(
        posicion, serie, numero,
        _entero(atributos.get("Volume"), 9), _entero(atributos.get("Year"), 9),
        libro.get("cv_serie"), libro.get("cv_numero"),
        valida=cabe and bool(serie) and bool(numero))


def leer_cbl(datos: bytes) -> ListaCbl:
    """Lee un CBL XML. Lanza `CblError` (con su texto visible) si no se admite."""
    if len(datos) > MAX_BYTES:
        raise CblDemasiadoGrandeError
    lector = _Lector()
    parser = expat.ParserCreate()
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    parser.StartDoctypeDeclHandler = _prohibido
    parser.EntityDeclHandler = _prohibido
    parser.ExternalEntityRefHandler = _prohibido
    parser.StartElementHandler = lector.inicio
    parser.EndElementHandler = lector.fin
    parser.CharacterDataHandler = lector.texto
    try:
        parser.Parse(datos, True)
    except CblError:
        raise
    except (expat.ExpatError, LookupError, ValueError):
        raise CblIlegibleError from None
    if not lector.libros:
        raise CblVacioError
    return ListaCbl(_limpio("".join(lector.nombre)),
                    [_entrada(n, libro) for n, libro in enumerate(lector.libros, 1)])


def _para_xml(texto: str) -> str:
    return _SIN_BIDI.sub("", _NO_XML.sub("", texto))


def escribir_cbl(nombre: str, libros: list[LibroCbl]) -> bytes:
    """CBL en UTF-8. Un dato que falta no se emite: no se inventa nada."""
    raiz = ET.Element("ReadingList")
    ET.SubElement(raiz, "Name").text = _para_xml(nombre)
    ET.SubElement(raiz, "NumIssues").text = str(len(libros))
    contenedor = ET.SubElement(raiz, "Books")
    for libro in libros:
        atributos = {"Series": _para_xml(libro.serie)}
        for clave, valor in (("Number", libro.numero), ("Volume", libro.volumen),
                             ("Year", libro.anio)):
            if valor not in (None, ""):
                atributos[clave] = _para_xml(str(valor))
        elemento = ET.SubElement(contenedor, "Book", atributos)
        if libro.cv_numero is not None:
            base = {"Name": "cv"}
            if libro.cv_serie is not None:
                base["Series"] = str(libro.cv_serie)
            base["Issue"] = str(libro.cv_numero)
            ET.SubElement(elemento, "Database", base)
    ET.SubElement(raiz, "Matchers")
    return ET.tostring(raiz, encoding="utf-8", xml_declaration=True)
