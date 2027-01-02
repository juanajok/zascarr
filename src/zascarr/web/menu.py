"""
Menú de navegación (V3): qué entradas hay, cómo se agrupan y cuál está activa.

Datos puros, sin dependencias de la aplicación: lo usan la macro `ui.menu` (plantilla), el router
del fragmento de contadores y las pruebas. Una sola fuente: el menú de escritorio, la barra inferior
del móvil y el panel «Más» salen de esta lista, nunca se escriben a mano en una plantilla.

LAS URL NO CAMBIAN (decisión 2 de la Épica V): solo cambian las etiquetas y qué etiqueta cuelga de
qué ruta. `/estado` se queda en `/estado`.
"""
from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Entrada:
    clave: str
    etiqueta: str
    url: str
    grupo: str
    icono: str                      # nombre en `web/iconos.py::ICONOS` (SVG decorativo)
    corta: str | None = None        # etiqueta de la barra inferior, si la larga no cabe
    movil_principal: bool = False   # ¿va en la barra inferior? (si no, en «Más»)
    contador: str | None = None     # id del contador que muestra: pendientes | deseados | estado
    ayuda: str | None = None        # BL-UX12: frase bajo la etiqueta (solo Colecciones y Listas)


GRUPOS = ("Mi colección", "Añadir", "Sistema")

#: BL-UX12 (F4): las cuatro maneras de agrupar se distinguen con una frase visible antes de elegir.
#: Es el texto que se probó en la prueba de agrupaciones; vive solo aquí.
FRASES_AGRUPACIONES: dict[str, str] = {
    "colecciones": "Grupos de series que tú armas; ZascArr busca solo lo que les falta.",
    "listas": "Números concretos en el orden en que quieres leerlos; pueden mezclar series.",
    "sagas": "Los números de una historia que cruza series, en el orden en que ocurre.",
    # Una sola cadena: una prueba exige que cada frase viva literal solo en este fichero.
    "busquedas": "Filtros de la Biblioteca guardados con un nombre; se recalculan cada vez que los abres.",  # noqa: E501
}

#: BL-UX17: frases de los enlaces «Otras pantallas» de Biblioteca. Cada una es, literal, el
#: comienzo del texto de su pantalla (una prueba lo exige para que no se separen).
FRASES_OTRAS_PANTALLAS: dict[str, str] = {
    "mejoras": "Mejores copias para números que ya tienes.",
    "comicinfo": "Revisa los datos que ya traen tus CBZ vinculados y guarda solo los que falten.",
}

ENTRADAS: tuple[Entrada, ...] = (
    Entrada("inicio", "Inicio", "/ui/", "Mi colección", "inicio", movil_principal=True),
    Entrada("revisar", "Por revisar", "/ui/pendientes", "Mi colección", "revisar",
            corta="Revisar", movil_principal=True, contador="pendientes"),
    Entrada("biblioteca", "Biblioteca", "/ui/biblioteca", "Mi colección", "biblioteca"),
    Entrada("mejoras", "Mejoras", "/ui/mejoras", "Mi colección", "mejoras"),
    Entrada("colecciones", "Colecciones", "/ui/colecciones", "Mi colección", "colecciones",
            ayuda=FRASES_AGRUPACIONES["colecciones"]),
    Entrada("listas", "Listas", "/ui/listas", "Mi colección", "list",
            ayuda=FRASES_AGRUPACIONES["listas"]),
    Entrada("duplicados", "Duplicados", "/ui/auditoria", "Mi colección", "duplicados"),
    Entrada("descubrir", "Descubrir", "/ui/descubrir", "Añadir", "descubrir"),
    Entrada("novedades", "Novedades", "/ui/novedades", "Añadir", "novedades"),
    Entrada("deseados", "Deseados", "/ui/wishlist", "Añadir", "deseados",
            movil_principal=True, contador="deseados"),
    Entrada("estado", "Estado", "/estado", "Sistema", "estado",
            movil_principal=True, contador="estado"),
    Entrada("ajustes", "Ajustes", "/ui/ajustes", "Sistema", "ajustes"),
)

#: UXA-08b (#1205): variantes de la barra inferior del móvil. «a» es `ENTRADAS` tal cual; «b» pone
#: Biblioteca en la barra y Estado dentro de «Más» (cuyo aviso pasa a un punto sobre «Más»).
VARIANTES = ("a", "b")


def entradas_para(variante: str) -> tuple[Entrada, ...]:
    """Entradas del menú para la variante pedida (la desconocida es «a»)."""
    if variante != "b":
        return ENTRADAS
    return tuple(
        replace(e, movil_principal=True) if e.clave == "biblioteca"
        else replace(e, movil_principal=False) if e.clave == "estado"
        else e
        for e in ENTRADAS)


def mas_tiene_aviso(variante: str) -> bool:
    """¿«Más» guarda alguna entrada con contador? Entonces «Más» lleva su propio punto de aviso."""
    return any(e.contador and not e.movil_principal for e in entradas_para(variante))


#: prefijo de ruta → entrada. Se compara por segmentos (`/ui/pendientes` y `/ui/pendientes/x`, no
#: `/ui/pendientes-otra-cosa`). La ficha de serie cuelga de Biblioteca.
_PREFIJOS: tuple[tuple[str, str], ...] = (
    ("/ui/pendientes", "revisar"),
    ("/ui/biblioteca", "biblioteca"),
    ("/ui/mejoras", "mejoras"),
    ("/ui/colecciones", "colecciones"),
    ("/ui/listas", "listas"),
    ("/ui/series", "biblioteca"),
    ("/ui/autores", "biblioteca"),
    ("/ui/personajes", "biblioteca"),
    ("/ui/arcos", "biblioteca"),   # Sagas cuelga de Biblioteca (biblioteca.html)
    ("/ui/vistas", "revisar"),     # Vistas de trabajo cuelga de Por revisar (pendientes.html)
    ("/ui/auditoria", "duplicados"),
    ("/ui/descubrir", "descubrir"),
    ("/ui/novedades", "novedades"),
    ("/ui/wishlist", "deseados"),
    ("/ui/ajustes", "ajustes"),
    ("/estado", "estado"),
    ("/ui/no-disponibles", "estado"),  # #231: cuelga de Estado
)


def entrada_activa(ruta: str) -> str | None:
    """Clave de la entrada que corresponde a `ruta`, o None (aviso legal, login…)."""
    ruta = (ruta or "").split("?", 1)[0]
    if ruta in ("/ui", "/ui/"):
        return "inicio"
    for prefijo, clave in _PREFIJOS:
        if ruta == prefijo or ruta.startswith(prefijo + "/"):
            return clave
    return None


def etiqueta_de(clave: str) -> str:
    return next(e.etiqueta for e in ENTRADAS if e.clave == clave)
