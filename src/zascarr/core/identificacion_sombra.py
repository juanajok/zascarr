# ruff: noqa: E501
"""BL-INT8, fase de diagnóstico: por qué no se identifica cada pendiente, y qué se ganaría.

Contrato: `docs/design/especificacion-BL-INT8.md` §3.4. Módulo puro: sin BD, red ni ficheros. No decide destinos ni los
propone; solo lo usa `zascarr-interpretar --registrados --sombra`.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from zascarr.core.interpretaciones import _NOTAS
from zascarr.core.numeracion_resuelta import Funcion, Incertidumbre, NumeracionResuelta, valor
from zascarr.utils.naming import ParsedComicName


class Causa(StrEnum):
    """Una por pendiente, la primera que se cumple en este orden (E5)."""

    IDENTIFICADO = "identificado"
    TITULO_QUIZA_MAL_LEIDO = "titulo_quiza_mal_leido"
    SIN_SERIE_CANDIDATA = "sin_serie_candidata"
    VARIAS_EDICIONES = "varias_ediciones"
    NUMERACION_INCOMPATIBLE = "numeracion_incompatible"
    FORMATO_INCOMPATIBLE = "formato_incompatible"
    SERIE_SIN_ESE_NUMERO = "serie_sin_ese_numero"
    INFORMACION_INSUFICIENTE = "informacion_insuficiente"
    SIN_CLASIFICAR = "sin_clasificar"                   # debe ser 0: una nota nueva del matcher o un error técnico


class Subcausa(StrEnum):
    ALGUNA_PARECIDA = "alguna_parecida"
    NINGUNA = "ninguna"
    ACREDITADA = "acreditada"
    AMBIGUA = "ambigua"
    SIN_FUNCION = "sin_funcion"
    SIN_TITULO = "sin_titulo"
    SIN_NUMERO = "sin_numero"
    NUMERO_OCUPADO = "numero_ocupado"
    ERROR = "error"


@dataclass(frozen=True)
class Pistas:
    """Lo que se sabe de un pendiente después de preguntar al matcher."""

    titulo: bool = False
    candidata: bool = False                             # hay serie con el título de hoy
    alternativa: bool = False                           # la hay con otro título leído
    parecida: bool = False                              # solo por debajo del umbral
    numero: bool = False
    destino: bool = False
    empate: bool = False
    sin_ese_numero: bool = False
    nota: str = ""                                      # la del matcher, si no resolvió
    lectura: Subcausa | None = None                     # E8: el número de hoy, visto por 7b


_POR_NOTA: dict[str, tuple[Causa, Subcausa | None]] = {
    r"sin título/número tras capas": (Causa.INFORMACION_INSUFICIENTE, None),
    r"ningún candidato supera umbral": (Causa.SIN_SERIE_CANDIDATA, None),
    r"parece un anual y no hay una serie anual": (Causa.NUMERACION_INCOMPATIBLE, Subcausa.ACREDITADA),
    r"el patrón activo de un alias apunta a más de una serie": (Causa.VARIAS_EDICIONES, None),
    r"el patrón activo apunta a más de una serie": (Causa.VARIAS_EDICIONES, None),
    r"empate ambiguo:": (Causa.VARIAS_EDICIONES, None),
    r"el patrón activo de un alias apunta a más de una serie": (Causa.VARIAS_EDICIONES, None),
    r"número '.*' compartido entre ediciones": (Causa.FORMATO_INCOMPATIBLE, None),
    r"parece un especial y la serie": (Causa.NUMERACION_INCOMPATIBLE, Subcausa.ACREDITADA),
    r"volumen distinto": (Causa.NUMERACION_INCOMPATIBLE, Subcausa.ACREDITADA),
    r"año incompatible": (Causa.NUMERACION_INCOMPATIBLE, Subcausa.ACREDITADA),
    r"el número '.*' de '.*' mezcla varias": (Causa.INFORMACION_INSUFICIENTE, Subcausa.NUMERO_OCUPADO),
    r"el número '.*' de '.*' ya tiene archivos con otro título": (Causa.INFORMACION_INSUFICIENTE, Subcausa.NUMERO_OCUPADO),
    r"sin número en el nombre": (Causa.INFORMACION_INSUFICIENTE, Subcausa.SIN_NUMERO),
}
#: Las notas que conoce BL-INT4 y su causa. Los patrones son los suyos: aquí no se repite ninguna expresión nueva.
CAUSA_DE_NOTA = _POR_NOTA


def _de_nota(nota: str) -> tuple[Causa, Subcausa | None] | None:
    return next((CAUSA_DE_NOTA[p.pattern] for p, _m in _NOTAS if p.match(nota) and p.pattern in CAUSA_DE_NOTA), None)


def diagnosticar(p: Pistas) -> tuple[Causa, Subcausa | None]:
    """La primera causa que se cumple, en el orden de §3.4."""
    if p.destino:
        return Causa.IDENTIFICADO, None
    causa, sub = (_de_nota(p.nota) or (Causa.SIN_CLASIFICAR, None)) if p.nota else (None, None)
    if causa is Causa.SIN_CLASIFICAR:
        return causa, None
    if not p.candidata:
        if p.alternativa:
            return Causa.TITULO_QUIZA_MAL_LEIDO, None
        if not p.titulo:
            return Causa.INFORMACION_INSUFICIENTE, Subcausa.SIN_TITULO
        return Causa.SIN_SERIE_CANDIDATA, Subcausa.ALGUNA_PARECIDA if p.parecida else Subcausa.NINGUNA
    if causa is Causa.VARIAS_EDICIONES or p.empate:
        return Causa.VARIAS_EDICIONES, None
    if causa is Causa.NUMERACION_INCOMPATIBLE:
        return causa, sub
    if p.lectura is not None:
        return Causa.NUMERACION_INCOMPATIBLE, p.lectura
    if causa is Causa.FORMATO_INCOMPATIBLE:
        return causa, None
    if p.sin_ese_numero:
        return Causa.SERIE_SIN_ESE_NUMERO, None
    return Causa.INFORMACION_INSUFICIENTE, sub or (None if p.numero else Subcausa.SIN_NUMERO)


# ── Lecturas de 7b (E2 y E8) ─────────────────────────────────────────────────────────────────────

#: Motivo con que 7b deja el número que se lee hoy → por qué no vale. `None`: vale.
SUBCAUSA_DE_MOTIVO: dict[str, Subcausa | None] = {
    "misma_evidencia": None, "es_tomo": None,
    **dict.fromkeys(("es_volumen", "es_parte", "extremo_de_rango", "otra_edicion", "es_anio", "es_aniversario", "protegida"), Subcausa.ACREDITADA),
    **dict.fromkeys(("es_posicion", "es_numero_propio", "otra_numeracion", "titulo_y_numero"), Subcausa.AMBIGUA),
    **dict.fromkeys(("cifra_revisable", "parser_actual_sin_respaldo"), Subcausa.SIN_FUNCION),
}
#: Candidatas con duda de forma (sufijo, decimal, punto): compiten con reserva. Las de función, no.
_DUDA_DE_FORMA = frozenset({"RS-S3", "RS-N4", "RS-T2"})


def subcausa_de_lectura(r: NumeracionResuelta, parsed: ParsedComicName) -> Subcausa | None:
    """¿Es admisible el número que se lee hoy? `r` se resuelve con ese mismo `parsed`."""
    hoy = {x.id for x in r.lecturas if x.fuente == "parser_actual"}
    motivo = next((z.motivo for z in r.razones if z.lectura_id in hoy), None)
    if motivo is None or motivo == "es_numero_propio" and (parsed.is_annual or parsed.is_special):
        return None
    sub = SUBCAUSA_DE_MOTIVO.get(motivo, Subcausa.SIN_FUNCION)
    dudas = {"es_volumen": Incertidumbre.NUMERO_O_VOLUMEN, "parser_actual_sin_respaldo": Incertidumbre.NUMERO_O_POSICION}
    return Subcausa.AMBIGUA if dudas.get(motivo) in r.incertidumbres else sub


def lecturas_admisibles(r: NumeracionResuelta) -> dict[str, str]:
    """Los números que competirían con E2 y su clase. Solo se cuentan: no se consultan al catálogo."""
    regla = {z.lectura_id: z.regla for z in r.razones}
    salida: dict[str, str] = {}
    for x in ((r.principal,) if r.principal else ()) + r.alternativas:
        if x.fuente == "parser_actual" or not x.literal:
            continue
        clase = {Funcion.NUMERO_EDITORIAL: "editorial", Funcion.NUMERO_PROPIO: "propio", Funcion.TOMO: "tomo"}.get(x.funcion)
        if x.funcion is Funcion.CANDIDATO:
            clase = "tomo" if regla[x.id] == "RS-TOMO-TOTAL" else "forma" if regla[x.id] in _DUDA_DE_FORMA else None
        if clase:
            salida.setdefault(valor(str(x.detalle.get("numero", x.literal))), clase)
    return salida


# ── Informe ──────────────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Ficha:
    """Un archivo registrado, ya diagnosticado. `carpeta` y `titulo` son solo para agrupar: no salen en el informe."""

    id: str
    carpeta: str
    causa: Causa
    sub: Subcausa | None = None
    titulo: str = ""                                    # normalizado
    numero: str | None = None
    volumen: int | None = None
    formato: str | None = None
    propia: bool = False                                # anual o especial
    adicional: bool = False                             # 7b da un número admisible que hoy no se prueba
    en_interfaz: bool = False                           # y «Por revisar» ya lo enseña (BL-INT7b-4)
    serie: str | None = None                            # candidata con el título de hoy
    obra_entera: bool = False
    estable: bool = True
    vinculado: bool = False
    contraste: str | None = None
    a_mano: bool = False
    firma: tuple = ()


TRAMOS = ("1-2", "3-4", "5-9", "10+")
CONTRASTES = ("mismo_numero", "otro_numero", "otra_serie", "sin_destino")


def _bloque(fichas: Iterable[Ficha]) -> dict[str, int]:
    fs = list(fichas)
    return {"archivos": len(fs), "carpetas": len({f.carpeta for f in fs})}


def _suma(grupos: Sequence[Sequence[Ficha]]) -> dict[str, int]:
    return {"carpetas": len(grupos), "archivos": sum(map(len, grupos))}


def _grupos_independientes(fichas: Sequence[Ficha]) -> int:
    """Carpetas y series unidas entre sí: compartir una de las dos ya no es una observación independiente (E3)."""
    padre: dict[tuple[str, str | None], tuple[str, str | None]] = {}

    def raiz(x):
        padre.setdefault(x, x)
        while padre[x] != x:
            x = padre[x]
        return x
    for f in fichas:
        padre[raiz(("c", f.carpeta))] = raiz(("s", f.serie))
    return len({raiz(x) for x in list(padre)})


def _clase_de_carpeta(todos: Sequence[Ficha], sin_serie: Sequence[Ficha]) -> str:
    if len(todos) != len(sin_serie) or len({f.titulo for f in sin_serie}) > 1:
        return "mezclada"
    declarado: tuple[Callable[[Ficha], Any], ...] = (lambda f: f.volumen, lambda f: f.formato)
    if any(len({d(f) for f in sin_serie} - {None}) > 1 for d in declarado) or len({f.propia for f in sin_serie}) > 1:
        return "senales_contradictorias"
    return "homogenea"


def _numeracion(fichas: Sequence[Ficha]) -> str:
    if not any(f.numero for f in fichas):
        return "sin_numeros"
    enteros = {int(f.numero) for f in fichas if f.numero and f.numero.isdecimal()}
    completos = all(f.numero and f.numero.isdecimal() for f in fichas)
    return "correlativa" if completos and max(enteros) - min(enteros) + 1 == len(enteros) else "irregular"


def _tramo(n: int) -> str:
    return TRAMOS[(n >= 3) + (n >= 5) + (n >= 10)]


def _altas(pendientes: Sequence[Ficha]) -> dict[str, Any]:
    """E7: cuántos archivos podrían resolverse con una sola decisión, por carpeta."""
    def falta(f: Ficha) -> bool:
        return f.estable and f.causa is Causa.SIN_SERIE_CANDIDATA
    por: dict[str, list[Ficha]] = defaultdict(list)
    for f in pendientes:
        por[f.carpeta].append(f)
    clases: dict[str, list[list[Ficha]]] = {"homogenea": [], "senales_contradictorias": [], "mezclada": []}
    for fs in por.values():
        if sin_serie := [f for f in fs if falta(f)]:
            clases[_clase_de_carpeta(fs, sin_serie)].append(sin_serie)

    def tramos(grupos):
        return {t: _suma([g for g in grupos if _tramo(len(g)) == t]) for t in TRAMOS}
    unas, contra, mezcla = clases["homogenea"], clases["senales_contradictorias"], clases["mezclada"]
    de_3 = [g for g in unas if len(g) >= 3]
    por_titulo = [n for g in mezcla for n in Counter(f.titulo for f in g).values() if n >= 3]
    return {
        "titulos_distintos": len({f.titulo for f in pendientes if falta(f)}),
        "homogenea": {**_suma(unas), "tramos": tramos(unas),
                      "acumulado": {f"{n}+": _suma([g for g in unas if len(g) >= n]) for n in (3, 5, 10)},
                      "titulos_3+": len({g[0].titulo for g in de_3}),
                      "numeracion": {c: _suma([g for g in de_3 if _numeracion(g) == c]) for c in ("correlativa", "irregular", "sin_numeros")}},
        "senales_contradictorias": {**_suma(contra), "tramos": tramos(contra)},
        "mezclada": {**_suma(mezcla), "grupos_de_3_o_mas": {"grupos": len(por_titulo), "archivos": sum(por_titulo)}},
    }


def informe(fichas: Sequence[Ficha], *, huella_ids: str, sha_modulos: str, catalogo: tuple[int, int, int],
            corte_empatado: dict[str, int] | None = None) -> dict[str, Any]:
    """Solo recuentos. Sin las huellas de la población y de los módulos no hay informe."""
    if not huella_ids or not sha_modulos:
        raise ValueError("faltan la huella de los identificadores o la de los módulos")
    pendientes = [f for f in fichas if not f.vinculado]
    vinculados = [f for f in fichas if f.vinculado]
    estables = [f for f in pendientes if f.estable]
    adicional = [f for f in pendientes if f.adicional]
    alcanzable = [f for f in estables if f.adicional and f.serie and f.causa is not Causa.IDENTIFICADO]
    ya = sum(f.en_interfaz for f in adicional)
    pares = sorted({(f.causa, f.sub) for f in estables if f.sub}, key=lambda x: (list(Causa).index(x[0]), x[1]))
    return {
        "cabecera": {"huella_ids": huella_ids, "sha_modulos": sha_modulos,
                     "series": catalogo[0], "numeros": catalogo[1], "archivos": catalogo[2]},
        "pendientes": _bloque(pendientes), "vinculados": _bloque(vinculados),
        "inestables": _bloque(f for f in pendientes if not f.estable),
        "vinculados_inestables": _bloque(f for f in vinculados if not f.estable),
        "corte_empatado": corte_empatado or {"titulos": 0, "archivos": 0},
        "causas": {c.value: _bloque(f for f in estables if f.causa is c) for c in Causa},
        "subcausas": {f"{c}/{s}": _bloque(f for f in estables if (f.causa, f.sub) == (c, s)) for c, s in pares},
        "obra_entera_posible": _bloque(f for f in estables if f.obra_entera),
        "beneficio": {"pendientes": len(pendientes), "adicional": len(adicional), "ya_en_interfaz": ya, "restantes": len(adicional) - ya,
                      "alcanzable": len(alcanzable), "grupos_alcanzables": _grupos_independientes(alcanzable)},
        "altas": _altas(pendientes),
        "contraste": {g: {c: sum(f.contraste == c for f in vinculados if f.estable and f.a_mano is mano) for c in CONTRASTES}
                      for g, mano in (("a_mano", True), ("resto", False))},
    }
