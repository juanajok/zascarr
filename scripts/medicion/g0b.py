#!/usr/bin/env python3
"""g0b.py — BL-IA02: herramienta de evaluación de G0-b.

Esqueleto para las pruebas en rojo: el contrato está en `docs/design/especificacion-BL-IA02.md`.
"""
from __future__ import annotations

from dataclasses import dataclass, field

TAREAS = ("elegir_edicion", "encontrar_edicion", "identificar_numero")


class FotoAlteradaError(Exception):
    pass


class TareaSinSellarError(Exception):
    pass


@dataclass(frozen=True)
class Anotacion:
    caso: str
    edicion: str
    equivalentes: tuple[str, ...] = ()
    numero: str = "no_aplica"
    pista_numero: str = ""
    fuentes_consultadas: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Propuesta:
    caso: str
    edicion: str | None = None
    numero: str | None = None


def elegir_muestras(poblacion, semilla):
    raise NotImplementedError


def huella(datos):
    raise NotImplementedError


def congelar_foto(casos, ruta):
    raise NotImplementedError


def cargar_foto(ruta, huella_esperada):
    raise NotImplementedError


def validar_anotacion(fila, tarea, fuentes_relevantes):
    raise NotImplementedError


def sellar(ruta):
    raise NotImplementedError


def comprobar_sellado(ruta, huella_registrada):
    raise NotImplementedError


def estado_consulta(estado, n_resultados):
    raise NotImplementedError


def es_acierto_edicion(edicion, anotacion):
    raise NotImplementedError


def es_acierto_par(edicion, numero, anotacion):
    raise NotImplementedError


def medidas(tarea, anotaciones, propuestas):
    raise NotImplementedError


def clopper_pearson_superior(errores, n):
    raise NotImplementedError


def veredicto(**_):
    raise NotImplementedError


def informe(**_):
    raise NotImplementedError
