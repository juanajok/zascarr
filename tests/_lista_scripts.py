"""Ayudante de BL-UX13: reglas de la ADR 0033 sobre los scripts propios, como funciones de texto.

Cada función devuelve una lista de mensajes (vacía si todo cumple). Cada mensaje nombra la regla y el camino a
seguir. Es análisis de texto: una red contra descuidos, no una defensa (docs/design/especificacion-BL-UX13.md).
"""
from __future__ import annotations

import re

TOPE_LINEAS = 150
CLAVE_TEMA = "zascarr-tema"
EN_LINEA_PERMITIDOS = {"estado.html": 2}
SOLO_EN = {"tema.js": "base.html", "biblioteca-atajo.js": "biblioteca.html"}
SIN_DEFER = {"tema.js"}
AJENOS = {"lector.js", "vendor/htmx.min.js"}

_CAMINO = "añade la fila en static/README.md y una ADR o enmienda a la 0033"
_RED = re.compile(r"\bfetch\s*\(|XMLHttpRequest|WebSocket|EventSource|sendBeacon|importScripts|\bimport\s*\(")
_EVAL = re.compile(r"\beval\s*\(|new\s+Function\b")
_ALMACEN = re.compile(r"localStorage|sessionStorage|indexedDB|document\.cookie")
_CLAVE = re.compile(r"""["'](zascarr-[a-z0-9-]+)["']""")
_FILA = re.compile(r"^\|\s*`([^`/]+\.js)`\s*\|")
_ETIQUETA = re.compile(r"<script\b([^>]*)>", re.IGNORECASE)
_SRC = re.compile(r"""\bsrc\s*=\s*["']/static/([^"']+)["']""")


def _m(regla: str, camino: str = "") -> str:
    return f"ADR 0033: {regla}" + (f" — {camino}" if camino else "")


def leer_registro(readme: str) -> list[str]:
    """Nombres de las filas de la tabla de scripts (primera columna, entre comillas invertidas)."""
    return [m.group(1) for linea in readme.splitlines() if (m := _FILA.match(linea.strip()))]


def quitar_comentarios(js: str) -> str:
    """Quita `/* … */` y `// …` (este último no si va tras `:` o comillas, como en una URL)."""
    sin_bloques = re.sub(r"/\*.*?\*/", "", js, flags=re.DOTALL)
    return re.sub(r"(?<![:\"'\\])//.*$", "", sin_bloques, flags=re.MULTILINE)


def infracciones_de_lista(ficheros: set[str], registro: list[str]) -> list[str]:
    """R2: los `.js` de static son `lector.js` más los registrados; ninguno en subcarpetas."""
    malas = []
    for f in sorted(ficheros):
        if "/" in f:
            malas.append(_m(f"{f} está en una subcarpeta de static/", "los scripts propios van en static/"))
        elif f != "lector.js" and f not in registro:
            malas.append(_m(f"{f} no está en el registro", _CAMINO))
    for r in sorted(set(registro) - ficheros):
        malas.append(_m(f"{r} está en el registro y no existe el fichero", "quita la fila de static/README.md"))
    return malas


def infracciones_de_script(nombre: str, texto: str) -> list[str]:
    """R3: sin red, sin evaluación, tope de líneas y almacenamiento solo en tema.js con su clave."""
    malas = []
    codigo = quitar_comentarios(texto)
    if _RED.search(codigo):
        malas.append(_m(f"{nombre} usa red (fetch, XMLHttpRequest, WebSocket…)", "HTMX es la única vía al servidor"))
    if _EVAL.search(codigo):
        malas.append(_m(f"{nombre} evalúa código (eval, new Function)", "escríbelo sin evaluación"))
    n = len(texto.splitlines())
    if n > TOPE_LINEAS:
        malas.append(_m(f"{nombre} tiene {n} líneas (tope {TOPE_LINEAS})", "pide otra solución o una enmienda a la 0033"))
    if _ALMACEN.search(codigo) and nombre != "tema.js":
        malas.append(_m(f"{nombre} usa almacenamiento del navegador", "solo tema.js, con una clave; " + _CAMINO))
    if nombre == "tema.js" and set(_CLAVE.findall(codigo)) != {CLAVE_TEMA}:
        malas.append(_m(f"tema.js debe usar una única clave, {CLAVE_TEMA}", "enmienda la 0033 si hace falta otra"))
    return malas


def scripts_en_linea(plantillas: dict[str, str]) -> dict[str, int]:
    """Cuenta de `<script>` sin `src` por plantilla (solo las que tienen alguno)."""
    cuentas = {}
    for nombre, html in plantillas.items():
        n = sum(1 for m in _ETIQUETA.finditer(html) if not _SRC.search(m.group(1)))
        if n:
            cuentas[nombre] = n
    return cuentas


def infracciones_de_carga(plantillas: dict[str, str], registro: list[str]) -> list[str]:
    """R4 y R5: qué plantillas cargan qué, con `defer`, y los scripts en línea."""
    malas, cargados = [], set()
    for nombre, html in plantillas.items():
        for m in _ETIQUETA.finditer(html):
            src = _SRC.search(m.group(1))
            if not src:
                continue
            fichero = src.group(1)
            if fichero in AJENOS:
                continue
            cargados.add(fichero)
            if fichero not in registro:
                malas.append(_m(f"{nombre} carga {fichero}, que no está en el registro", _CAMINO))
                continue
            tiene_defer = re.search(r"\bdefer\b", m.group(1)) is not None
            if fichero in SIN_DEFER and tiene_defer:
                malas.append(_m(f"{nombre} carga {fichero} con defer", "va sin defer para evitar el destello del tema"))
            if fichero not in SIN_DEFER and not tiene_defer:
                malas.append(_m(f"{nombre} carga {fichero} sin defer", "añade defer"))
            if fichero in SOLO_EN and nombre != SOLO_EN[fichero]:
                malas.append(_m(f"{fichero} solo se carga en {SOLO_EN[fichero]}, no en {nombre}",
                                "una carga nueva es una historia aparte"))
    for r in sorted(set(registro) - cargados):
        malas.append(_m(f"{r} no se carga desde ninguna plantilla", "quítalo de la lista o cárgalo donde toque"))
    en_linea = scripts_en_linea(plantillas)
    for nombre, n in sorted(en_linea.items()):
        permitidos = EN_LINEA_PERMITIDOS.get(nombre, 0)
        if n > permitidos:
            malas.append(_m(f"{nombre} tiene {n} <script> en línea (permitidos {permitidos}, deuda de Estado)",
                            "no se amplían: pásalo a un fichero de la lista"))
    return malas
