# ruff: noqa: E501
"""BL-INT7b-1: clasificar en agregados el acuerdo entre BL-INT7a, el parser vigente y la resolución (§9).

Funciones puras: no leen la biblioteca, no escriben y su salida nunca lleva nombres, carpetas ni números.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Sequence
from typing import Any

from zascarr.core.numeracion_resuelta import Funcion, NumeracionResuelta, Razon, valor

_POR_MOTIVO = {"misma_evidencia": "A", "extremo_de_rango": "C3", "cifra_revisable": "C2a", "es_anio": "C-anio", "es_aniversario": "C-anio", "protegida": "C-anio"}
#: Lecturas que deduce el patrón de la carpeta: no cambian lo que dijeron 7a y el parser vigente.
_DE_CARPETA = ("RS-TIT1", "RS-D")
_OTRA_FUNCION = ("es_volumen", "es_parte", "es_numero_propio", "es_tomo", "es_posicion", "otra_numeracion", "otra_edicion")


def _parser(r: NumeracionResuelta) -> tuple[str, Razon] | None:
    return next(((x.literal, z) for x, z in zip(r.lecturas, r.razones, strict=True) if x.fuente == "parser_actual"), None)


def clasificar_acuerdo(r: NumeracionResuelta) -> str:
    """Clase de §5.3: A, B, C1, C2a, C2b, C2c, C-anio, C3, D o E."""
    escrito = any(x.funcion is Funcion.NUMERO_EDITORIAL and x.fuente == "observada" and not z.regla.startswith(_DE_CARPETA) for x, z in zip(r.lecturas, r.razones, strict=True))
    parser = _parser(r)
    if parser is None:
        return "D" if escrito else "B"
    literal, z = parser
    if z.motivo == "misma_evidencia":
        return "A"
    if escrito:
        return "E"
    if z.motivo in _OTRA_FUNCION:
        return "C1"
    if z.motivo == "parser_actual_sin_respaldo":
        return "C2b" if any(x.funcion is Funcion.CANDIDATO and valor(x.literal) == valor(literal) for x in r.lecturas) else "C2c"
    return "C3" if z.motivo == "titulo_y_numero" else _POR_MOTIVO[z.motivo]


def _pierde(r: NumeracionResuelta) -> bool:
    parser = _parser(r)
    return parser is not None and parser[1].decision == "descartada" and not parser[1].regla.startswith("RS-P")


def _asciende_extremo(r: NumeracionResuelta) -> bool:
    extremos = {x.detalle[k] for x in r.lecturas if x.funcion in (Funcion.RANGO, Funcion.RANGO_CONTENIDOS) for k in ("inicio", "fin")}
    return r.resolucion == "unica" and r.principal is not None and r.principal.literal in extremos


def _propio_identificado(r: NumeracionResuelta) -> bool:
    """Un anual o especial con un solo número propio, el mismo que da el parser, y sin número de serie (BL-INT7b-3, §4)."""
    propios = [x for x in r.lecturas if x.fuente == "observada" and x.funcion is Funcion.NUMERO_PROPIO]
    editorial = any(x.fuente == "observada" and x.funcion is Funcion.NUMERO_EDITORIAL for x in r.lecturas)
    parser = _parser(r)
    return len(propios) == 1 and not editorial and parser is not None and valor(parser[0]) == valor(str(propios[0].detalle.get("numero", propios[0].literal)))


def _con_huella(huella_ids: str, sha_modulo: str) -> dict[str, Any]:
    """Sin la huella de la población y la del módulo no hay comparación posible (S-11)."""
    if not huella_ids or not sha_modulo:
        raise ValueError("faltan la huella de ids o el SHA del módulo")
    return {"huella_ids": huella_ids, "sha_modulo": sha_modulo}


def informe_grupos(carpetas: Sequence[Sequence[NumeracionResuelta]], *, dictaminados: Collection[tuple[int, int]], huella_ids: str, sha_modulo: str) -> dict[str, Any]:
    """Cuántos grupos sostienen cada regla de carpeta (BL-INT7b-3, §1.1). `dictaminados`: (carpeta, archivo), por posición.

    Los archivos de un grupo no son observaciones independientes; los grupos de una misma carpeta, tampoco.
    """
    elegidos: dict[str, list[tuple[int, int, str]]] = {}
    contradichos: set[tuple[int, str]] = set()
    for i, carpeta in enumerate(carpetas):
        for j, r in enumerate(carpeta):
            contradichos |= {(i, x.detalle["grupo"]) for x in r.lecturas if "contradiccion" in x.detalle}
            for x, z in zip(r.lecturas, r.razones, strict=True):
                if z.motivo == "patron_de_carpeta":
                    elegidos.setdefault(z.regla, []).append((i, j, x.detalle.get("grupo", z.regla)))
    return {**_con_huella(huella_ids, sha_modulo), "reglas": {regla: {
        "archivos": len(xs), "grupos": len(grupos := {(i, g) for i, _, g in xs}), "grupos_independientes": len({i for i, _ in grupos}),
        "grupos_con_dictamen": len({(i, g) for i, j, g in xs if (i, j) in dictaminados}), "grupos_con_contradicciones": len(grupos & contradichos)}
        for regla, xs in sorted(elegidos.items())}}


def informe_sombra(resoluciones: Sequence[NumeracionResuelta], *, huella_ids: str, sha_modulo: str) -> dict[str, Any]:
    """Solo recuentos."""
    return {**_con_huella(huella_ids, sha_modulo), "total": len(resoluciones),
            "clases": dict(sorted(Counter(map(clasificar_acuerdo, resoluciones)).items())),
            "resoluciones": dict(sorted(Counter(str(r.resolucion) for r in resoluciones).items())),
            "incertidumbres": dict(sorted(Counter(str(x) for r in resoluciones for x in r.incertidumbres).items())),
            "reglas": dict(sorted(Counter(z.regla for r in resoluciones for z in r.razones).items())),
            "numero_propio_identificado": sum(map(_propio_identificado, resoluciones)),
            "violaciones_r4": sum(map(_asciende_extremo, resoluciones)), "perdidas_de_identificacion": sum(map(_pierde, resoluciones))}
