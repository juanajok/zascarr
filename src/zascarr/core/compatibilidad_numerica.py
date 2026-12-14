# ruff: noqa: E501
"""Compatibilidad de un número con lo que una fuente sabe de la numeración (BL-IA08b, E4-1).

Módulo PURO (sin red, BD, ficheros ni modelo): un servicio de dominio que podrán compartir el parser, el matcher,
el agente y la revisión manual. Especificación: `docs/design/especificacion-BL-IA08b.md` §10–§11.

Principio: el sistema informa, la persona decide. Solo se afirma lo acreditado; ante cualquier duda, `indeterminada`.
Una compatibilidad positiva NO identifica la edición: es una evidencia más para quien decide.
"""
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum


class FuncionNumero(StrEnum):
    """Qué representa el número que trae el archivo (dimensión A). Solo `entrega` se contrasta con la numeración."""
    ENTREGA = "entrega"
    POSICION_LECTURA = "posicion_lectura"
    VOLUMEN = "volumen"
    TOMO = "tomo"
    ANIO = "anio"
    TOTAL = "total"
    PARTE_TITULO = "parte_titulo"
    DESCONOCIDA = "desconocida"


class TipoEvidencia(StrEnum):
    """Qué conoce la fuente (dimensión B)."""
    CANTIDAD = "cantidad"
    EXTREMOS = "extremos"
    PARCIAL = "parcial"
    EXHAUSTIVA = "exhaustiva"
    DESCONOCIDA = "desconocida"


class Compatibilidad(StrEnum):
    COMPATIBLE = "compatible"
    INCOMPATIBLE = "incompatible"
    INDETERMINADA = "indeterminada"


@dataclass(frozen=True)
class Evidencia:
    """Lo que UNA fuente dice de UNA edición. `ambito` identifica edición, volumen y tipo de publicación."""
    tipo: TipoEvidencia
    fuente: str
    ambito: str
    numeros: tuple[str, ...] = ()
    cantidad: int | None = None
    minimo: str | None = None
    maximo: str | None = None
    #: Los extremos están acreditados como límites editoriales; si no, son solo observados y no descartan.
    limites_editoriales: bool = False


@dataclass(frozen=True)
class NumeroDeArchivo:
    valor: str
    funcion: FuncionNumero


@dataclass(frozen=True)
class Resultado:
    numero: str
    funcion: FuncionNumero
    compatibilidad: Compatibilidad
    fundamento: str                       # vocabulario cerrado (FUNDAMENTOS)
    cobertura_completa: bool
    fuentes: tuple[str, ...]              # las que sostienen el veredicto
    diagnostico: tuple[str, ...] = ()


FUNDAMENTOS = frozenset({
    "presencia_en_lista", "enumeracion_exhaustiva", "limites_editoriales", "evidencias_contradictorias",
    "funcion_no_confirmada", "numero_no_canonico", "sin_evidencia_suficiente",
})

_CANONICO = re.compile(r"[0-9]+")
_MAXIMO = 999_999


def _canonico(valor: str | None) -> int | None:
    """El número como entero si es solo dígitos, entre 1 y 999 999 (ceros a la izquierda y espacios, fuera)."""
    if valor is None:
        return None
    texto = valor.strip()
    if not _CANONICO.fullmatch(texto):
        return None
    n = int(texto)
    return n if 1 <= n <= _MAXIMO else None


def _veredicto(n: int, e: Evidencia) -> tuple[Compatibilidad, str, bool] | None:
    """(compatibilidad, fundamento, cobertura) de una evidencia, o None si no aporta nada."""
    if e.tipo in (TipoEvidencia.PARCIAL, TipoEvidencia.EXHAUSTIVA):
        canonicos = [_canonico(x) for x in e.numeros]
        if n in canonicos:
            exhaustiva = e.tipo is TipoEvidencia.EXHAUSTIVA
            return Compatibilidad.COMPATIBLE, "enumeracion_exhaustiva" if exhaustiva else "presencia_en_lista", exhaustiva
        if e.tipo is TipoEvidencia.EXHAUSTIVA and all(c is not None for c in canonicos):
            return Compatibilidad.INCOMPATIBLE, "enumeracion_exhaustiva", True
        return None
    if e.tipo is TipoEvidencia.EXTREMOS and e.limites_editoriales:
        minimo, maximo = _canonico(e.minimo), _canonico(e.maximo)
        if minimo is not None and maximo is not None and minimo <= maximo and not minimo <= n <= maximo:
            return Compatibilidad.INCOMPATIBLE, "limites_editoriales", False
    return None


def _indeterminada(numero: str, funcion: FuncionNumero, fundamento: str,
                   diagnostico: tuple[str, ...] = ()) -> Resultado:
    return Resultado(numero, funcion, Compatibilidad.INDETERMINADA, fundamento, False, (), diagnostico)


def comprobar(numero: str, funcion: FuncionNumero, evidencias: Sequence[Evidencia], *, ambito: str) -> Resultado:
    """¿Es `numero` compatible con la numeración que acreditan `evidencias` para `ambito`?"""
    if funcion is not FuncionNumero.ENTREGA:
        return _indeterminada(numero, funcion, "funcion_no_confirmada")
    n = _canonico(numero)
    if n is None:
        return _indeterminada(numero, funcion, "numero_no_canonico")
    propias = [e for e in evidencias if e.ambito == ambito]
    ajenas = len(evidencias) - len(propias)
    diag = (f"evidencia_de_otro_ambito:{ajenas}",) if ajenas else ()
    vistos = [(v, e) for e in propias if (v := _veredicto(n, e)) is not None]
    en_contra = [(v, e) for v, e in vistos if v[0] is Compatibilidad.INCOMPATIBLE]
    a_favor = sorted((x for x in vistos if x[0][0] is Compatibilidad.COMPATIBLE), key=lambda x: not x[0][2])
    if en_contra and a_favor:
        pareja = f"contradiccion:{en_contra[0][1].fuente}|{a_favor[0][1].fuente}"
        return _indeterminada(numero, funcion, "evidencias_contradictorias", (*diag, pareja))
    elegido = (en_contra or a_favor or [None])[0]
    if elegido is None:
        return _indeterminada(numero, funcion, "sin_evidencia_suficiente", diag)
    (compat, fundamento, cobertura), evidencia = elegido
    return Resultado(numero, funcion, compat, fundamento, cobertura, (evidencia.fuente,), diag)


def comprobar_numeros(numeros: Sequence[NumeroDeArchivo], evidencias: Sequence[Evidencia], *,
                      ambito: str) -> tuple[Resultado, ...]:
    """Un resultado por número, en orden y cada uno por separado (la posición de lectura no afecta a la entrega)."""
    return tuple(comprobar(x.valor, x.funcion, evidencias, ambito=ambito) for x in numeros)
