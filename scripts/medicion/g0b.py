#!/usr/bin/env python3
"""g0b.py — BL-IA02: herramienta de evaluación de G0-b (agente frente al botón con variantes).

Contrato: `docs/design/especificacion-BL-IA02.md`. Aquí viven las piezas puras de la evaluación:
muestras reproducibles, huellas, foto de entrada congelada, validación y sellado de la anotación,
cómo se comprueba un acierto, medidas, límite de Clopper–Pearson, veredicto e informe con solo
agregados. Los datos reales (fotos, anotaciones, registros) se quedan en local, nunca en el repo.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TAREAS = ("elegir_edicion", "encontrar_edicion", "identificar_numero")
#: Tamaño de la muestra por tarea; `None` = toda la población (decisión del PO, 2026-12-07).
TAMANOS: dict[str, int | None] = {
    "elegir_edicion": None, "encontrar_edicion": 90, "identificar_numero": 90}

ESPECIALES = ("indeterminable", "no_esta_en_fuentes")
FUENTES_DE_EDICION = ("catalogo", "comic_vine", "anilist", "tebeosfera", "gcd", "metron",
                      "open_library", "fandom_dc", "fandom_marvel")
_EDICION = re.compile(rf"^(?:{'|'.join(FUENTES_DE_EDICION)}):\S+$")
PISTAS_DE_NUMERO = ("nombre", "carpeta", "comicinfo")
ESTADOS_DE_FUENTE = ("respondio", "fallo")
ESTADOS_RESPONDIDOS = ("ok", "sin_resultados")

ERROR_MAX = 0.05
LIMITE_SUPERIOR_MAX = 0.10
CONFIANZA = 0.95


class FotoAlteradaError(Exception):
    """La foto de entrada no coincide con su huella: alguien la cambió después de congelarla."""


class TareaSinSellarError(Exception):
    """La anotación de esta tarea no está sellada, o cambió después de sellarla."""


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
    edicion: str | None = None      # None = abstención
    numero: str | None = None       # None = «número por confirmar»
    motivo: str | None = None       # por qué se abstiene el botón (§6.2)


@dataclass(frozen=True)
class Medidas:
    n: int
    aciertos: int
    aciertos_edicion: int
    propuestas_concretas: int
    errores: int

    @property
    def tasa_acierto(self) -> float:
        return self.aciertos / self.n if self.n else 0.0

    @property
    def tasa_error(self) -> float:
        return self.errores / self.propuestas_concretas if self.propuestas_concretas else 0.0


# ── Muestras, huellas y foto congelada ──────────────────────────────────────────────────────────

def elegir_muestras(poblacion: Mapping[str, list[str]], semilla: int) -> dict[str, list[str]]:
    """Muestra reproducible por tarea (semilla y tarea); «elegir edición», entera."""
    muestras: dict[str, list[str]] = {}
    for tarea in TAREAS:
        ids = sorted(poblacion.get(tarea, []))
        tamano = TAMANOS[tarea]
        if tamano is None or len(ids) <= tamano:
            muestras[tarea] = ids
        else:
            # Muestreo reproducible, no criptográfico.
            muestras[tarea] = sorted(random.Random(f"{semilla}:{tarea}").sample(ids, tamano))  # noqa: S311
    return muestras


def huella(datos: bytes | str | Path) -> str:
    """SHA-256 en hexadecimal de unos bytes o del contenido de un fichero."""
    contenido = datos if isinstance(datos, bytes) else Path(datos).read_bytes()
    return hashlib.sha256(contenido).hexdigest()


def congelar_foto(casos: Mapping[str, Any], ruta: str | Path) -> str:
    """Guarda la foto de entrada (lo que recibirán las dos estrategias) y devuelve su huella."""
    contenido = json.dumps(casos, ensure_ascii=False, sort_keys=True, indent=1).encode("utf-8")
    Path(ruta).write_bytes(contenido)
    return huella(contenido)


def cargar_foto(ruta: str | Path, huella_esperada: str) -> dict[str, Any]:
    contenido = Path(ruta).read_bytes()
    if huella(contenido) != huella_esperada:
        raise FotoAlteradaError("La foto de entrada no coincide con su huella.")
    return json.loads(contenido)


# ── Anotación ───────────────────────────────────────────────────────────────────────────────────

def _lista(valor: str) -> list[str]:
    return [x.strip() for x in (valor or "").split(";") if x.strip()]


def _fuentes_consultadas(valor: str) -> dict[str, str]:
    salida: dict[str, str] = {}
    for par in _lista(valor):
        fuente, _, estado = par.partition("=")
        salida[fuente.strip()] = estado.strip()
    return salida


def validar_anotacion(fila: Mapping[str, str], tarea: str,
                      fuentes_relevantes: set[str] | frozenset[str]) -> list[str]:
    """Errores de una fila de anotación (vacío si es válida). Reglas de §3 y §3.1."""
    errores: list[str] = []
    if tarea not in TAREAS:
        return [f"tarea desconocida: {tarea}"]
    if not (fila.get("caso") or "").strip():
        errores.append("falta el caso")
    edicion = (fila.get("edicion") or "").strip()
    concreta = bool(_EDICION.match(edicion))
    if not concreta and edicion not in ESPECIALES:
        errores.append("edición no válida")
    equivalentes = _lista(fila.get("equivalentes", ""))
    if equivalentes and not concreta:
        errores.append("solo una edición concreta puede tener equivalentes")
    for eq in equivalentes:
        if not _EDICION.match(eq):
            errores.append("equivalente no válido")
        elif eq == edicion:
            errores.append("una edición no es equivalente a sí misma")
    numero = (fila.get("numero") or "").strip()
    pista = (fila.get("pista_numero") or "").strip()
    if tarea == "identificar_numero" and concreta and numero in ("", "no_aplica"):
        errores.append("en «identificar número» hace falta el número o «indeterminable»")
    if numero not in ("", "no_aplica", "indeterminable"):
        if not re.fullmatch(r"[0-9A-Za-z.\-]+", numero):
            errores.append("número no válido")
        if pista not in PISTAS_DE_NUMERO:
            errores.append("un número necesita la pista del pendiente que lo une al archivo")
    consultadas = _fuentes_consultadas(fila.get("fuentes_consultadas", ""))
    if any(estado not in ESTADOS_DE_FUENTE for estado in consultadas.values()):
        errores.append("estado de fuente no válido")
    if edicion == "no_esta_en_fuentes":
        faltan = [f for f in fuentes_relevantes if consultadas.get(f) != "respondio"]
        if faltan:
            errores.append("«no está en fuentes» exige que respondan todas las fuentes relevantes")
    return errores


def anotacion_desde_fila(fila: Mapping[str, str]) -> Anotacion:
    return Anotacion(
        caso=fila["caso"].strip(), edicion=fila["edicion"].strip(),
        equivalentes=tuple(_lista(fila.get("equivalentes", ""))),
        numero=(fila.get("numero") or "no_aplica").strip(),
        pista_numero=(fila.get("pista_numero") or "").strip(),
        fuentes_consultadas=_fuentes_consultadas(fila.get("fuentes_consultadas", "")))


def sellar(ruta: str | Path) -> str:
    """Sella la anotación de una tarea: su huella se registra en el informe."""
    return huella(ruta)


def comprobar_sellado(ruta: str | Path, huella_registrada: str | None) -> None:
    if not huella_registrada:
        raise TareaSinSellarError("Esta tarea no está sellada: no se puede evaluar todavía.")
    if huella(ruta) != huella_registrada:
        raise TareaSinSellarError("La anotación cambió después de sellarla.")


# ── Registro, aciertos y medidas ────────────────────────────────────────────────────────────────

def estado_consulta(estado: str, n_resultados: int) -> str:
    if estado in ESTADOS_RESPONDIDOS:
        return "consultada_con_resultados" if n_resultados > 0 else "consultada_sin_coincidencia"
    return "no_consultada_con_exito"


def _norma_numero(numero: str) -> str:
    return numero.strip().lstrip("0") or "0"


def es_acierto_edicion(edicion: str | None, anotacion: Anotacion) -> bool:
    if not edicion or anotacion.edicion in ESPECIALES:
        return False
    return edicion in (anotacion.edicion, *anotacion.equivalentes)


def es_acierto_par(edicion: str | None, numero: str | None, anotacion: Anotacion) -> bool:
    if not es_acierto_edicion(edicion, anotacion) or numero is None:
        return False
    if anotacion.numero in ("", "no_aplica", "indeterminable"):
        return False
    if anotacion.pista_numero not in PISTAS_DE_NUMERO:
        return False
    return _norma_numero(numero) == _norma_numero(anotacion.numero)


def medidas(tarea: str, anotaciones: Mapping[str, Anotacion],
            propuestas: Mapping[str, Propuesta]) -> Medidas:
    """Las abstenciones cuentan en `n`; el error, sobre las propuestas concretas (§5)."""
    aciertos = aciertos_edicion = concretas = errores = 0
    for caso, anotacion in anotaciones.items():
        p = propuestas.get(caso) or Propuesta(caso=caso)
        acierta_edicion = es_acierto_edicion(p.edicion, anotacion)
        aciertos_edicion += acierta_edicion
        if tarea == "identificar_numero":
            concreta = bool(p.edicion) and p.numero is not None
            acierto = concreta and es_acierto_par(p.edicion, p.numero, anotacion)
        else:
            concreta = bool(p.edicion)
            acierto = acierta_edicion
        concretas += concreta
        aciertos += acierto
        errores += concreta and not acierto
    return Medidas(n=len(anotaciones), aciertos=aciertos, aciertos_edicion=aciertos_edicion,
                   propuestas_concretas=concretas, errores=errores)


# ── Estadística y veredicto ─────────────────────────────────────────────────────────────────────

def _cdf_binomial(k: int, n: int, p: float) -> float:
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))


def clopper_pearson_superior(errores: int, n: int, confianza: float = CONFIANZA) -> float:
    """Límite superior unilateral exacto (Clopper–Pearson) de la tasa de error."""
    if n <= 0 or errores >= n:
        return 1.0
    alfa = 1 - confianza
    if errores == 0:
        return 1 - alfa ** (1 / n)
    bajo, alto = errores / n, 1.0
    for _ in range(200):
        medio = (bajo + alto) / 2
        if _cdf_binomial(errores, n, medio) > alfa:
            bajo = medio
        else:
            alto = medio
    return alto


def veredicto(*, mejora_pp: float, errores: int, propuestas: int, umbral_mejora_pp: float,
              error_max: float = ERROR_MAX, limite_max: float = LIMITE_SUPERIOR_MAX) -> str:
    """Primero la evidencia; con evidencia, aprobada si cumple mejora y error, rechazada si no."""
    if not clopper_pearson_superior(errores, propuestas) < limite_max:
        return "inconclusa"
    if mejora_pp >= umbral_mejora_pp and errores / propuestas <= error_max:
        return "aprobada"
    return "rechazada"


# ── Informe (solo agregados) ────────────────────────────────────────────────────────────────────

_EXTRA_PERMITIDO = ("fecha_utc", "sha_desplegado", "semilla")
_HUELLA = re.compile(r"^[0-9a-f]{64}$")


def _resumen(m: Medidas) -> dict[str, Any]:
    return {"aciertos": m.aciertos, "aciertos_edicion": m.aciertos_edicion,
            "propuestas_concretas": m.propuestas_concretas, "errores": m.errores,
            "abstenciones": m.n - m.propuestas_concretas,
            "tasa_acierto": round(m.tasa_acierto, 4), "tasa_error": round(m.tasa_error, 4)}


def informe(*, tarea: str, anotaciones: Mapping[str, Anotacion], boton: Mapping[str, Propuesta],
            agente: Mapping[str, Propuesta], umbral_mejora_pp: float,
            huellas: Mapping[str, str], extra: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Agregados de una tarea: ni casos, ni ediciones, ni nombres, ni rutas."""
    mb, ma = medidas(tarea, anotaciones, boton), medidas(tarea, anotaciones, agente)
    n = ma.n
    mejora_pp = (ma.aciertos - mb.aciertos) / n * 100 if n else 0.0
    return {
        "version_esquema": 1,
        "tarea": tarea,
        "n": n,
        "boton": _resumen(mb),
        "agente": _resumen(ma),
        "mejora_pp": round(mejora_pp, 1),
        "umbral_mejora_pp": umbral_mejora_pp,
        "limite_superior_error_agente": round(
            clopper_pearson_superior(ma.errores, ma.propuestas_concretas), 4),
        "veredicto": veredicto(mejora_pp=mejora_pp, errores=ma.errores,
                               propuestas=ma.propuestas_concretas,
                               umbral_mejora_pp=umbral_mejora_pp),
        "huellas": {k: v for k, v in huellas.items() if isinstance(v, str) and _HUELLA.match(v)},
        **{k: v for k, v in (extra or {}).items() if k in _EXTRA_PERMITIDO},
    }


# ── Subórdenes (§6.2) — esqueleto para las pruebas en rojo ───────────────────────────────────────

class AnotacionInvalidaError(Exception):
    pass


class PropuestasAlteradasError(Exception):
    pass


def huella_de(objeto):
    raise NotImplementedError


def congelar(filas, catalogo, *, semilla, fuentes):
    raise NotImplementedError


def guardar_expediente(expediente, ruta):
    raise NotImplementedError


def cargar_expediente(ruta):
    raise NotImplementedError


def exportar(expediente, tarea, ruta):
    raise NotImplementedError


def sellar_tarea(expediente, tarea, ruta):
    raise NotImplementedError


async def evaluar_tarea(expediente, tarea, estrategia, decidir):
    raise NotImplementedError


async def decidir_boton(caso, foto, tarea, fuentes, buscar_en):
    raise NotImplementedError


def informe_tarea(expediente, tarea, ruta, umbral_mejora_pp=None):
    raise NotImplementedError


async def leer_cola(url):
    raise NotImplementedError


def main(argv=None):
    raise NotImplementedError
