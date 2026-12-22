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


class Sistema(StrEnum):
    """Sistema de numeración (integración §13). Solo se comparan números del mismo sistema conocido."""
    PORTADA = "portada"
    ACUMULADA = "acumulada"
    DE_ETAPA = "de_etapa"
    DESCONOCIDO = "desconocido"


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
    sistema: Sistema = Sistema.DESCONOCIDO


@dataclass(frozen=True)
class NumeroDeArchivo:
    valor: str
    funcion: FuncionNumero
    sistema: Sistema = Sistema.DESCONOCIDO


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
    "funcion_no_confirmada", "numero_no_canonico", "sin_evidencia_suficiente", "ambito_no_identificado",
    "sistema_no_identificado",
})

_CANONICO = re.compile(r"[0-9]+")
_CIFRAS_MAXIMAS = 6          # 999 999 es el mayor número canónico


def _canonico(valor: str | None) -> int | None:
    """El número como entero si es solo dígitos, entre 1 y 999 999 (ceros a la izquierda y espacios, fuera).

    La longitud significativa se mira ANTES de convertir: una cadena enorme nunca llega a `int()`."""
    if valor is None:
        return None
    texto = valor.strip()
    if not _CANONICO.fullmatch(texto):
        return None
    significativo = texto.lstrip("0")
    if not significativo or len(significativo) > _CIFRAS_MAXIMAS:
        return None
    return int(significativo)


def _sistema(valor: object) -> Sistema:
    """Cualquier valor que no sea un sistema válido (texto suelto, None…) es `desconocido`: ni error ni sistema conocido."""
    return next((s for s in Sistema if isinstance(valor, str) and valor == s.value), Sistema.DESCONOCIDO)


def _veredicto(n: int, e: Evidencia) -> tuple[Compatibilidad, str, bool] | None:
    """(compatibilidad, fundamento, cobertura) de una evidencia, o None si no aporta nada."""
    if e.tipo in (TipoEvidencia.PARCIAL, TipoEvidencia.EXHAUSTIVA):
        canonicos = [_canonico(x) for x in e.numeros]
        exhaustiva = e.tipo is TipoEvidencia.EXHAUSTIVA
        if n in canonicos:
            return Compatibilidad.COMPATIBLE, "enumeracion_exhaustiva" if exhaustiva else "presencia_en_lista", exhaustiva
        # Una enumeración vacía puede ser un fallo de extracción: nunca descarta.
        if exhaustiva and canonicos and all(c is not None for c in canonicos):
            return Compatibilidad.INCOMPATIBLE, "enumeracion_exhaustiva", True
        return None
    if e.tipo is TipoEvidencia.EXTREMOS and e.limites_editoriales:
        minimo, maximo = _canonico(e.minimo), _canonico(e.maximo)
        if minimo is not None and maximo is not None and minimo <= maximo and not minimo <= n <= maximo:
            return Compatibilidad.INCOMPATIBLE, "limites_editoriales", False
    return None


#: Precedencia entre fundamentos del mismo veredicto (menor = manda): exhaustiva, presencia, límites.
_PRECEDENCIA = {"enumeracion_exhaustiva": 0, "presencia_en_lista": 1, "limites_editoriales": 2}


def _indeterminada(numero: str, funcion: FuncionNumero, fundamento: str,
                   diagnostico: tuple[str, ...] = ()) -> Resultado:
    return Resultado(numero, funcion, Compatibilidad.INDETERMINADA, fundamento, False, (), diagnostico)


def _fuentes(grupo: Sequence[tuple[tuple[Compatibilidad, str, bool], Evidencia]]) -> tuple[str, ...]:
    return tuple(sorted({e.fuente for _, e in grupo}))


def comprobar(numero: str, funcion: FuncionNumero, evidencias: Sequence[Evidencia], *, ambito: str,
              sistema: Sistema = Sistema.DESCONOCIDO) -> Resultado:
    """¿Es `numero` compatible con la numeración que acreditan `evidencias` para `ambito` en su `sistema`?"""
    if funcion is not FuncionNumero.ENTREGA:
        return _indeterminada(numero, funcion, "funcion_no_confirmada")
    n = _canonico(numero)
    if n is None:
        return _indeterminada(numero, funcion, "numero_no_canonico")
    if not ambito.strip():
        return _indeterminada(numero, funcion, "ambito_no_identificado")
    propio = _sistema(sistema)
    if propio is Sistema.DESCONOCIDO:
        return _indeterminada(numero, funcion, "sistema_no_identificado")
    propias = [e for e in evidencias if e.ambito == ambito]
    ajenas = len(evidencias) - len(propias)
    diag = (f"evidencia_de_otro_ambito:{ajenas}",) if ajenas else ()
    comparables = [e for e in propias if _sistema(e.sistema) is propio]
    sin_sistema = [e for e in propias if _sistema(e.sistema) is Sistema.DESCONOCIDO]
    if de_otro := len(propias) - len(comparables) - len(sin_sistema):
        diag = (*diag, f"evidencia_de_otro_sistema:{de_otro}")
    vistos = [(v, e) for e in comparables if (v := _veredicto(n, e)) is not None]
    en_contra = [x for x in vistos if x[0][0] is Compatibilidad.INCOMPATIBLE]
    a_favor = [x for x in vistos if x[0][0] is Compatibilidad.COMPATIBLE]
    if en_contra and a_favor:
        pareja = f"contradiccion:{','.join(_fuentes(en_contra))}|{','.join(_fuentes(a_favor))}"
        return _indeterminada(numero, funcion, "evidencias_contradictorias", (*diag, pareja))
    grupo = en_contra or a_favor
    if not grupo:
        fundamento = "sistema_no_identificado" if sin_sistema and not comparables else "sin_evidencia_suficiente"
        return _indeterminada(numero, funcion, fundamento, diag)
    # Freno al descarte: una fuente sin sistema que sí contiene el número puede ser del mismo y desmentirlo.
    if en_contra and any(_canonico(x) == n for e in sin_sistema for x in e.numeros):
        return _indeterminada(numero, funcion, "sistema_no_identificado", diag)
    (compat, fundamento, cobertura), _ = min(grupo, key=lambda x: _PRECEDENCIA[x[0][1]])
    return Resultado(numero, funcion, compat, fundamento, cobertura, _fuentes(grupo), diag)


def comprobar_numeros(numeros: Sequence[NumeroDeArchivo], evidencias: Sequence[Evidencia], *,
                      ambito: str) -> tuple[Resultado, ...]:
    """Un resultado por número, en orden y cada uno por separado (la posición de lectura no afecta a la entrega)."""
    return tuple(comprobar(x.valor, x.funcion, evidencias, ambito=ambito, sistema=x.sistema) for x in numeros)
