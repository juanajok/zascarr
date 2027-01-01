# ruff: noqa: E501
"""Números observados en la ficha de una colección de Tebeosfera (BL-IA08c).

Módulo PURO (sin red, BD ni ficheros). Especificación: `docs/design/especificacion-BL-IA08c-parser-colecciones-tebeosfera.md`.

Separa tres conceptos que no se mezclan: colección cerrada, enumeración internamente consistente y enumeración
exhaustiva acreditada. Este módulo solo observa lo primero y lo segundo; NUNCA acredita lo tercero, así que su
salida máxima hacia el comprobador es evidencia parcial.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from lxml import html as lxml_html

from zascarr.core.compatibilidad_numerica import Evidencia, TipoEvidencia

_SEP = r"[-_.]+"
_LITERAL = re.compile(r"\d+(?:\.\d+)?[A-Za-z]{0,2}")
_TRAMO_NUMERICO = re.compile(r"^(.*?)[-_]+(\d+(?:\.\d+)?[A-Za-z]{0,2})$")
_PARECIDO_MINIMO = 0.6
_COMPUESTO = re.compile(r"\d+(?:[-_.]\d+)+")
_PAGINA_HREF = re.compile(r"[?&](?:pag|pagina|page|p)=", re.IGNORECASE)
_PAGINA_TEXTO = {"siguiente", "ver mas", "mas resultados"}
_RANGO = re.compile(r"Numeración:\s*([\w.]+)(?:\s+al?\s+|\s*[–-]\s*)([\w.]+)", re.IGNORECASE)
_UNO = re.compile(r"Numeración:\s*([\w.]+)", re.IGNORECASE)
_CANTIDAD = re.compile(r"\((\d+)\s+n[úu]meros\)", re.IGNORECASE)


class Clase(StrEnum):
    """Clase de un registro bibliográfico según el resto de su slug; solo `ORDINARIO` es numeración ordinaria."""
    ORDINARIO = "ordinario"
    VARIANTE = "variante"
    EXTRA = "extra"
    ESPECIAL = "especial"
    COMPUESTO = "compuesto"
    SIN_LITERAL = "sin_literal"       # no acredita que carezca de número editorial
    DESCONOCIDA = "desconocida"


class Cobertura(StrEnum):
    """Describe la PÁGINA recibida; no acredita exhaustividad editorial ni conocer toda la numeración."""
    SIN_INDICIOS_DE_RECORTE = "sin_indicios_de_recorte"
    PARCIAL = "parcial"
    INDETERMINADA = "indeterminada"


class Consistencia(StrEnum):
    COINCIDE = "coincide"
    DISCREPA = "discrepa"
    SIN_DECLARACION = "sin_declaracion"


@dataclass(frozen=True)
class NumeroObservado:
    slug: str            # el del enlace, tal cual
    literal: str         # número literal: ceros, letras y decimales conservados
    clave_biblio: str    # identificador bibliográfico normalizado (clave de deduplicación)


@dataclass(frozen=True)
class RegistroNoOrdinario:
    slug: str
    literal: str                 # el resto del slug, conservado tal cual (sin atribuirle significado)
    clase: Clase
    cifras: tuple[str, ...]      # las cifras que contiene, en orden
    clave_biblio: str


@dataclass(frozen=True)
class Declarado:
    texto: str
    inicio: str | None
    fin: str | None
    cantidad: int | None     # solo si la ficha la dice explícitamente; nunca deducida del rango


@dataclass(frozen=True)
class Incidencia:
    codigo: str
    cantidad: int = 1


@dataclass(frozen=True)
class ObservacionColeccion:
    numeros: tuple[NumeroObservado, ...] = ()
    declarado: Declarado | None = None
    consistencia_extremos: Consistencia = Consistencia.SIN_DECLARACION   # extremos declarados presentes entre los observados
    consistencia_recuento: Consistencia = Consistencia.SIN_DECLARACION   # solo frente a una cantidad EXPLÍCITA
    incidencias: tuple[Incidencia, ...] = ()
    cobertura: Cobertura = Cobertura.INDETERMINADA
    #: Forma (dígitos → N) de los literales rechazados, p. ej. `variante_N`; sin números ni slugs (diagnóstico).
    formas_dudosas: tuple[str, ...] = ()
    otros: tuple[RegistroNoOrdinario, ...] = ()      # variantes, extras, especiales, compuestos, sin literal y desconocidos
    enlaces: tuple[str, ...] = ()                    # todos los slugs de número únicos (como los veía el parser anterior)
    ajenos: tuple[str, ...] = ()                     # los descartados por no pertenecer a la colección


def _plano(texto: str) -> str:
    """Minúsculas y sin acentos, carácter a carácter (conserva las posiciones)."""
    salida = []
    for c in texto:
        base = unicodedata.normalize("NFKD", c)[:1] or c
        salida.append(base.lower())
    return "".join(salida)


def _clasificar(literal: str) -> Clase:
    if literal == "":
        return Clase.SIN_LITERAL
    if _LITERAL.fullmatch(literal):
        return Clase.ORDINARIO
    bajo = literal.lower()
    for prefijo, clase in (("variante", Clase.VARIANTE), ("extra", Clase.EXTRA), ("especial", Clase.ESPECIAL)):
        if bajo.startswith(prefijo):
            return clase
    if _COMPUESTO.fullmatch(literal):
        return Clase.COMPUESTO
    return Clase.DESCONOCIDA


def _clave_num(literal: str) -> tuple[Decimal, str]:
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([A-Za-z]*)", literal)
    return (Decimal(m.group(1)), m.group(2).lower()) if m else (Decimal(-1), literal)


def _adoptar_por_acuerdo(ajenos: list[str], declarado: Declarado | None, conocidos: set[str], clave_coleccion: str) -> tuple[list[tuple[str, str]], bool]:
    """Grupos de enlaces descartados que SÍ son de la colección porque coinciden con lo que declara «Numeración».

    Exige: inicio y fin declarados que aún no figuran; mismo prefijo; ≥ 2 enlaces ordinarios; menor y mayor literal iguales a lo
    declarado; y prefijo parecido (Jaccard ≥ 0.6) al slug de la colección. Con dos grupos válidos no se adopta ninguno.
    """
    if declarado is None or declarado.inicio is None or declarado.fin is None or conocidos:      # C1: con números propios no se mezcla nada
        return [], False
    grupos: dict[str, list[tuple[str, str]]] = {}
    for slug in ajenos:
        m = _TRAMO_NUMERICO.match(slug)
        if m:
            grupos.setdefault(_clave(m.group(1)), []).append((slug, m.group(2)))
    tokens_col = set(clave_coleccion.split("_"))
    validos = []
    for prefijo, miembros in grupos.items():
        if len(miembros) < 2:
            continue
        literales = sorted((lit for _, lit in miembros), key=_clave_num)
        tokens = set(prefijo.split("_"))
        parecido = len(tokens & tokens_col) / len(tokens | tokens_col) if tokens | tokens_col else 0.0
        numericos_iguales = {t for t in tokens if any(c.isdigit() for c in t)} == {t for t in tokens_col if any(c.isdigit() for c in t)}     # C2: el año o el volumen no cambian
        cantidad_ok = declarado.cantidad is None or declarado.cantidad == len(miembros)                      # C3
        if (literales[0] == declarado.inicio and literales[-1] == declarado.fin and parecido >= _PARECIDO_MINIMO
                and numericos_iguales and cantidad_ok):
            validos.append(miembros)
    if len(validos) == 1:
        return validos[0], False
    return [], len(validos) > 1


def _es_consecutivo(literales: list[str]) -> bool:
    """Enteros consecutivos de principio a fin (C3: solo así un grupo adoptado puede acreditar la lista completa)."""
    if not literales or not all(re.fullmatch(r"\d+", x) for x in literales):
        return False
    n = sorted(int(x) for x in literales)
    return n == list(range(n[0], n[-1] + 1))


def _sin_ficha() -> ObservacionColeccion:
    return ObservacionColeccion(incidencias=(Incidencia("sin_ficha"),))


def _patron_coleccion(slug: str) -> re.Pattern[str] | None:
    tokens = [t for t in re.split(_SEP, _plano(slug)) if t]
    if not tokens:
        return None
    return re.compile("^" + "[-_.]*" + _SEP.join(re.escape(t) for t in tokens) + _SEP)


def _clave(slug: str) -> str:
    return re.sub(_SEP, "_", _plano(slug)).strip("_")


def _declarado(ficha) -> Declarado | None:
    for nodo in ficha.xpath('.//*[contains(text(),"Numeración:")]'):
        texto = " ".join((nodo.getparent().text_content() if nodo.getparent() is not None else nodo.text_content()).split())
        cantidad = _CANTIDAD.search(texto)
        cant = int(cantidad.group(1)) if cantidad else None
        rango = _RANGO.search(texto)
        if rango:
            return Declarado(f"{rango.group(1)} a {rango.group(2)}", rango.group(1), rango.group(2), cant)
        uno = _UNO.search(texto)
        if uno:
            return Declarado(uno.group(1), uno.group(1), None, cant)      # un valor solo no declara el último extremo
    return None


def _hay_paginacion(ficha) -> bool:
    for a in ficha.xpath(".//a"):
        if (a.get("rel") or "").lower() == "next" or _PAGINA_HREF.search(a.get("href") or ""):
            return True
        texto = re.sub(r"[^\w\s]", "", _plano(" ".join((a.text_content() or "").split()))).strip()
        if texto in _PAGINA_TEXTO:
            return True
    return False


def analizar_numeros_coleccion(html: str | None, slug_coleccion: str) -> ObservacionColeccion:
    """Observa los números de una ficha de colección; nunca lanza ni acredita exhaustividad."""
    try:
        if not isinstance(html, str) or not html.strip():
            return _sin_ficha()
        arbol = lxml_html.fromstring(html)
        fichas = arbol.xpath('//div[@id="div_ficha"]') or arbol.xpath('//div[@id="cuerpo2_ficha"]')
        if not fichas:
            return _sin_ficha()
        return _analizar(html, fichas[0], slug_coleccion)
    except Exception:  # noqa: BLE001 — degradación segura: HTML ilegible
        return _sin_ficha()


def _analizar(html: str, ficha, slug_coleccion: str) -> ObservacionColeccion:
    patron = _patron_coleccion(slug_coleccion)
    clave_coleccion = _clave(slug_coleccion)
    vistos: dict[str, NumeroObservado] = {}
    otros: dict[str, RegistroNoOrdinario] = {}
    enlaces: list[str] = []
    ajenos: list[str] = []
    duplicados = 0
    formas: set[str] = set()
    for a in ficha.xpath('.//a[contains(@href,"/numeros/")]'):
        slug = (a.get("href") or "").split("/numeros/", 1)[-1].split(".html", 1)[0].strip("/")
        if not slug:
            continue
        clave = _clave(slug)
        repetido = clave in vistos or clave in otros
        if slug not in enlaces:
            enlaces.append(slug)
        m = patron.match(_plano(slug)) if patron else None
        if clave == clave_coleccion:
            literal = ""                                    # el slug es el de la propia colección
        elif m:
            literal = slug[m.end():]
        else:
            if slug not in ajenos:
                ajenos.append(slug)
            continue
        if repetido:
            duplicados += 1
            continue
        clase = _clasificar(literal)
        if clase is Clase.ORDINARIO:
            vistos[clave] = NumeroObservado(slug=slug, literal=literal, clave_biblio=clave)
        else:
            if clase is Clase.DESCONOCIDA:
                formas.add(re.sub(r"\d+", "N", literal))
            otros[clave] = RegistroNoOrdinario(slug, literal, clase, tuple(re.findall(r"\d+", literal)), clave)
    conteo = {c: sum(1 for o in otros.values() if o.clase is c) for c in Clase}
    declarado = _declarado(ficha)
    adoptados, ambiguo = _adoptar_por_acuerdo(ajenos, declarado, {n.literal for n in vistos.values()}, clave_coleccion)
    for slug, literal in adoptados:
        vistos[_clave(slug)] = NumeroObservado(slug=slug, literal=literal, clave_biblio=_clave(slug))
        ajenos.remove(slug)
    numeros = tuple(vistos.values())
    literales = {n.literal for n in numeros}

    extremos = recuento = Consistencia.SIN_DECLARACION
    if declarado is not None:
        faltan = {v for v in (declarado.inicio, declarado.fin) if v is not None} - literales
        if faltan:
            extremos = Consistencia.DISCREPA
        elif declarado.fin is not None:
            extremos = Consistencia.COINCIDE           # con un solo valor declarado no hay dos extremos que contrastar
        if declarado.cantidad is not None:
            recuento = Consistencia.COINCIDE if declarado.cantidad == len(numeros) else Consistencia.DISCREPA

    incidencias: list[Incidencia] = []
    if extremos is Consistencia.DISCREPA:
        incidencias.append(Incidencia("extremos_discrepantes"))
    if recuento is Consistencia.DISCREPA:
        incidencias.append(Incidencia("recuento_discrepante"))
    for codigo, n in (("enlaces_ajenos_descartados", len(ajenos)), ("duplicados_descartados", duplicados),
                      ("slug_dudoso", conteo[Clase.DESCONOCIDA]), ("registros_variante", conteo[Clase.VARIANTE]),
                      ("registros_extra", conteo[Clase.EXTRA]), ("registros_especial", conteo[Clase.ESPECIAL]),
                      ("registros_compuestos", conteo[Clase.COMPUESTO]), ("registros_sin_literal", conteo[Clase.SIN_LITERAL])):
        if n:
            incidencias.append(Incidencia(codigo, n))
    if adoptados:
        incidencias.append(Incidencia("pertenencia_por_acuerdo_con_declarado", len(adoptados)))
    if ambiguo:
        incidencias.append(Incidencia("pertenencia_ambigua"))
    truncado = "</html>" not in html.lower()
    paginacion = _hay_paginacion(ficha)
    if truncado:
        incidencias.append(Incidencia("posible_truncamiento"))
    if paginacion:
        incidencias.append(Incidencia("posible_paginacion"))

    consecutivo = _es_consecutivo([lit for _, lit in adoptados]) if adoptados else True
    if truncado or conteo[Clase.DESCONOCIDA] or conteo[Clase.COMPUESTO] or conteo[Clase.SIN_LITERAL]:
        cobertura = Cobertura.INDETERMINADA
    elif paginacion or not consecutivo or extremos is Consistencia.DISCREPA or (
            declarado is not None and declarado.cantidad is not None and declarado.cantidad > len(numeros)):
        cobertura = Cobertura.PARCIAL
    else:
        cobertura = Cobertura.SIN_INDICIOS_DE_RECORTE
    return ObservacionColeccion(numeros, declarado, extremos, recuento, tuple(incidencias), cobertura, tuple(sorted(formas)),
                              tuple(otros.values()), tuple(enlaces), tuple(ajenos))


def a_evidencia(obs: ObservacionColeccion, fuente: str, ambito: str) -> Evidencia:
    """Evidencia hacia el comprobador E4: como mucho PARCIAL; sin cobertura fiable, desconocida."""
    if obs.cobertura is Cobertura.INDETERMINADA or not obs.numeros:
        return Evidencia(tipo=TipoEvidencia.DESCONOCIDA, fuente=fuente, ambito=ambito)
    return Evidencia(tipo=TipoEvidencia.PARCIAL, fuente=fuente, ambito=ambito, numeros=tuple(n.literal for n in obs.numeros))
