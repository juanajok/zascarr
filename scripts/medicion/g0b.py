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
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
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


Confirmados = Mapping[str, set[tuple[str, str | None]]]


def _confirmada(tarea: str, p: Propuesta, caso: str, confirmados: Confirmados | None,
                con_numero: bool) -> bool:
    """¿El acta de revisión ciega (§3.3) confirma esta propuesta en un caso indeterminado?"""
    if not confirmados or caso not in confirmados or not p.edicion:
        return False
    if not con_numero:
        return any(ed == p.edicion for ed, _ in confirmados[caso])
    if p.numero is None:
        return False
    return (p.edicion, _norma_numero(p.numero)) in {
        (ed, _norma_numero(n)) for ed, n in confirmados[caso] if n is not None}


def medidas(tarea: str, anotaciones: Mapping[str, Anotacion],
            propuestas: Mapping[str, Propuesta],
            confirmados: Confirmados | None = None) -> Medidas:
    """Las abstenciones cuentan en `n`; el error, sobre las propuestas concretas (§5).

    En los casos anotados `indeterminable`, `confirmados` (el acta de §3.3) decide los aciertos."""
    aciertos = aciertos_edicion = concretas = errores = 0
    for caso, anotacion in anotaciones.items():
        p = propuestas.get(caso) or Propuesta(caso=caso)
        revisado = anotacion.edicion in ESPECIALES and confirmados is not None
        acierta_edicion = (_confirmada(tarea, p, caso, confirmados, False) if revisado
                           else es_acierto_edicion(p.edicion, anotacion))
        aciertos_edicion += acierta_edicion
        if tarea == "identificar_numero":
            concreta = bool(p.edicion) and p.numero is not None
            acierto = concreta and (_confirmada(tarea, p, caso, confirmados, True) if revisado
                                    else es_acierto_par(p.edicion, p.numero, anotacion))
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
            huellas: Mapping[str, str], extra: Mapping[str, Any] | None = None,
            confirmados: Confirmados | None = None) -> dict[str, Any]:
    """Agregados de una tarea: ni casos, ni ediciones, ni nombres, ni rutas."""
    mb = medidas(tarea, anotaciones, boton, confirmados)
    ma = medidas(tarea, anotaciones, agente, confirmados)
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


def desglose_por_carpeta(tarea: str, anotaciones: Mapping[str, Anotacion],
                         boton: Mapping[str, Propuesta], agente: Mapping[str, Propuesta],
                         afectados: list[str], confirmados: Confirmados | None) -> dict[str, Any]:
    """Los casos cuya carpeta no usa el agente, leídos aparte (§8.1). Sin identificadores."""
    def grupo(casos: set[str]) -> dict[str, Any] | None:
        if not casos:
            return None
        sus = {c: a for c, a in anotaciones.items() if c in casos}
        mb = medidas(tarea, sus, boton, confirmados)
        ma = medidas(tarea, sus, agente, confirmados)
        return {"n": ma.n, "boton": _resumen(mb), "agente": _resumen(ma),
                "mejora_pp": round((ma.aciertos - mb.aciertos) / ma.n * 100, 1)}

    dentro = set(afectados) & set(anotaciones)
    return {"casos": len(dentro), "afectados": grupo(dentro),
            "resto": grupo(set(anotaciones) - dentro)}


# ── Subórdenes (§6.2) ────────────────────────────────────────────────────────────────────────────
#
# Todo el estado vive en un expediente local (JSON) y un CSV de anotación por tarea. Nada de esto
# va al repo: contiene nombres y rutas reales. Al repo solo va la salida de `informe`.

#: Umbral de mejora de cada tarea (decisión del PO, 2026-12-07).
UMBRALES_PP = {"elegir_edicion": 10.0, "encontrar_edicion": 15.0, "identificar_numero": 10.0}
ESTRATEGIAS = ("boton", "agente")
COLUMNAS_CSV = ("caso", "archivo", "carpeta", "titulo_analizado", "numero_en_nombre", "candidatos",
                "edicion", "equivalentes", "numero", "pista_numero", "fuentes_consultadas", "nota")
CODIGO_SIN_ACCION = 64
CODIGO_DATOS = 65
CODIGO_NO_DISPONIBLE = 69
CODIGO_PARADA = 75
#: Resultados de `investigar` que paran la evaluación del agente (BL-IA03 §8 y §8.1).
_MOTIVOS_DE_PARADA = frozenset({"otra_investigacion_en_curso", "presupuesto_mensual",
                                "gasto_no_apuntado", "ia_apagada", "sin_configurar"})


class ParadaEvaluacionError(Exception):
    """La evaluación del agente para con `codigo` (75) y `motivo`; no se guarda nada de la tarea."""

    def __init__(self, motivo: str, codigo: int = CODIGO_PARADA) -> None:
        super().__init__(f"La evaluación se ha parado: {motivo}.")
        self.motivo, self.codigo = motivo, codigo


class AnotacionInvalidaError(Exception):
    """El CSV de anotación no valida o sus casos no son los de la muestra."""


class PropuestasAlteradasError(Exception):
    """Unas propuestas no coinciden con su huella."""


def huella_de(objeto: Any) -> str:
    """Huella de un objeto JSON en forma canónica (claves ordenadas)."""
    texto = json.dumps(objeto, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return huella(texto.encode("utf-8"))


def _copia(objeto: Any) -> Any:
    return json.loads(json.dumps(objeto))


def _entrada_de_catalogo(serie: Mapping[str, Any], origen: str) -> dict[str, Any]:
    return {"edicion": f"catalogo:{serie['series_id']}", "titulo": serie.get("title"),
            "anio": serie.get("start_year"), "volumen": serie.get("volume"),
            "editorial": serie.get("publisher"), "numeros": list(serie.get("numeros") or []),
            "ids_externos": {f: str(v) for f, v in sorted((serie.get("ids_externos") or {}).items())
                             if v not in (None, "")},
            "origen": [origen]}


def _foto_de_caso(fila: Mapping[str, Any], por_id: Mapping[str, Mapping[str, Any]],
                  por_titulo: Mapping[str, list[Mapping[str, Any]]]) -> dict[str, Any]:
    from pathlib import PurePosixPath

    from zascarr.core.matcher import normalize_title
    from zascarr.services import importer

    # Solo código ya desplegado en la Pi: el botón (aún sin desplegar) no se usa al congelar (§6.2).
    meta = fila.get("meta") or {}
    analizado, _ = importer.parsear_nombre(Path(fila["ruta"]), None)
    catalogo: dict[str, dict[str, Any]] = {}
    for cand in meta.get("candidates") or []:
        serie = por_id.get(str(cand.get("series_id")))
        if serie is not None:
            entrada = _entrada_de_catalogo(serie, "candidato")
            catalogo[entrada["edicion"]] = entrada
    for serie in por_titulo.get(normalize_title(analizado.series or ""), []):
        entrada = catalogo.setdefault(f"catalogo:{serie['series_id']}",
                                      _entrada_de_catalogo(serie, "titulo"))
        if "titulo" not in entrada["origen"]:
            entrada["origen"].append("titulo")
    return {
        "ruta": fila["ruta"], "nombre": fila["nombre"],
        "carpeta": PurePosixPath(fila["ruta"]).parent.name,
        "notes": meta.get("notes"), "candidates": meta.get("candidates"),
        "match_score": meta.get("match_score"), "review_motivo": meta.get("review_motivo"),
        "titulo": analizado.series or "", "anio": analizado.year, "volumen": analizado.volume,
        "numero_nombre": analizado.issue_number or "",
        "catalogo": [catalogo[k] for k in sorted(catalogo)],
    }


def congelar(filas: list[Mapping[str, Any]], catalogo: list[Mapping[str, Any]], *,
             semilla: int, fuentes: list[str]) -> dict[str, Any]:
    """Expediente con muestras, fotos de entrada y sus huellas (sin anotación ni propuestas)."""
    from zascarr.core.matcher import normalize_title

    poblacion = {t: [f["id"] for f in filas if f["tarea"] == t] for t in TAREAS}
    muestras = elegir_muestras(poblacion, semilla)
    por_fila = {f["id"]: f for f in filas}
    por_id = {str(s["series_id"]): s for s in catalogo}
    por_titulo: dict[str, list[Mapping[str, Any]]] = {}
    for serie in catalogo:
        por_titulo.setdefault(normalize_title(serie.get("title") or ""), []).append(serie)
    tareas: dict[str, Any] = {}
    for tarea in TAREAS:
        foto = {caso: _foto_de_caso(por_fila[caso], por_id, por_titulo) for caso in muestras[tarea]}
        tareas[tarea] = {"muestra": muestras[tarea], "foto": foto, "huella_foto": huella_de(foto),
                         "huella_anotacion": None, "propuestas": {}, "huella_propuestas": {},
                         "registro": {}}
    return {"version": 1, "semilla": semilla, "fuentes": list(fuentes), "tareas": tareas}


def guardar_expediente(expediente: Mapping[str, Any], ruta: str | Path) -> None:
    texto = json.dumps(expediente, ensure_ascii=False, sort_keys=True, indent=1)
    Path(ruta).write_text(texto, encoding="utf-8")


def cargar_expediente(ruta: str | Path) -> dict[str, Any]:
    return json.loads(Path(ruta).read_text(encoding="utf-8"))


def exportar(expediente: Mapping[str, Any], tarea: str, ruta: str | Path) -> None:
    """CSV para anotar, en el orden de la muestra. No sobrescribe uno que ya exista."""
    import csv

    ruta = Path(ruta)
    if ruta.exists():
        raise FileExistsError("Ya hay un CSV de anotación para esta tarea; no se sobrescribe.")
    t = expediente["tareas"][tarea]
    with ruta.open("x", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=COLUMNAS_CSV)
        escritor.writeheader()
        for caso in t["muestra"]:
            foto = t["foto"][caso]
            candidatos = " | ".join(f"{c['titulo']} ({c['anio']}) [{c['edicion']}]"
                                    for c in foto["catalogo"])
            escritor.writerow({"caso": caso, "archivo": foto["nombre"], "carpeta": foto["carpeta"],
                               "titulo_analizado": foto["titulo"],
                               "numero_en_nombre": foto["numero_nombre"], "candidatos": candidatos})


def _leer_csv(ruta: str | Path) -> list[dict[str, str]]:
    import csv

    with Path(ruta).open(encoding="utf-8", newline="") as f:
        return [dict(fila) for fila in csv.DictReader(f)]


def sellar_tarea(expediente: Mapping[str, Any], tarea: str, ruta: str | Path) -> dict[str, Any]:
    """Valida el CSV entero y, si todo está bien, registra su huella en el expediente."""
    from collections import Counter

    filas = _leer_csv(ruta)
    errores: Counter[str] = Counter()
    for fila in filas:
        for error in validar_anotacion(fila, tarea, set(expediente["fuentes"])):
            errores[error] += 1
    casos = [f.get("caso", "").strip() for f in filas]
    muestra = set(expediente["tareas"][tarea]["muestra"])
    if len(casos) != len(set(casos)):
        errores["casos repetidos"] += len(casos) - len(set(casos))
    if muestra - set(casos):
        errores["faltan casos de la muestra"] += len(muestra - set(casos))
    if set(casos) - muestra:
        errores["sobran casos que no son de la muestra"] += len(set(casos) - muestra)
    if errores:
        raise AnotacionInvalidaError("; ".join(f"{e}: {n}" for e, n in sorted(errores.items())))
    nuevo = _copia(expediente)
    nuevo["tareas"][tarea]["huella_anotacion"] = huella(ruta)
    return nuevo


async def evaluar_tarea(expediente: Mapping[str, Any], tarea: str, estrategia: str,
                        decidir) -> dict[str, Any]:
    """Ejecuta una estrategia sobre la foto congelada. Ciega: no lee el CSV de anotación."""
    from zascarr.services.boton_variantes import Consulta

    t = expediente["tareas"][tarea]
    if not t.get("huella_anotacion"):
        raise TareaSinSellarError("Esta tarea no está sellada: no se puede evaluar todavía.")
    if huella_de(t["foto"]) != t["huella_foto"]:
        raise FotoAlteradaError("La foto de entrada no coincide con su huella.")
    propuestas: dict[str, Any] = {}
    registro: list[dict[str, Any]] = []
    for caso in t["muestra"]:
        propuesta, consultas = await decidir(caso, _copia(t["foto"][caso]))
        propuestas[caso] = {"edicion": propuesta.edicion, "numero": propuesta.numero,
                            "motivo": propuesta.motivo}
        for c in consultas:
            if isinstance(c, Consulta):
                registro.append({"caso": caso, "variante": c.variante, "fuente": c.fuente,
                                 "estado": estado_consulta(c.estado, c.resultados),
                                 "coincidencias": list(c.coincidencias)})
    nuevo = _copia(expediente)
    nt = nuevo["tareas"][tarea]
    nt["propuestas"][estrategia] = propuestas
    nt["huella_propuestas"][estrategia] = huella_de(propuestas)
    nt["registro"][estrategia] = registro
    return nuevo


class LibroConTope:
    """Envuelve el libro mensual con el tope de UNA ejecución de G0-b (§8.1).

    `libro` es el libro mensual del contexto de cada investigación; el acumulado es de toda la
    ejecución. Si la reserva no cabe en el tope de la ejecución, no toca la base."""

    def __init__(self, tope_eur: Decimal) -> None:
        self.tope_eur = tope_eur
        self.libro: Any = None
        self.acumulado = Decimal("0")
        self.tope_superado = False
        self.excedida = False

    async def reservar(self, estimacion, *, mes, tope_eur, tope_peticiones):
        if self.acumulado + estimacion.eur > self.tope_eur:
            self.tope_superado = True
            return None
        reserva = await self.libro.reservar(estimacion, mes=mes, tope_eur=tope_eur,
                                            tope_peticiones=tope_peticiones)
        if reserva is not None:
            self.acumulado += reserva.eur
        return reserva

    async def ajustar(self, reserva, real_eur):
        await self.libro.ajustar(reserva, real_eur)
        self.acumulado += real_eur - reserva.eur
        if real_eur > reserva.eur:
            self.excedida = True

    async def estado(self, mes):
        return await self.libro.estado(mes)


async def evaluar_agente(expediente: Mapping[str, Any], tarea: str, *, tope_eur: Decimal,
                         crear_contexto, recargar_ajustes, version_prompt: str = "4",
                         version_recorte: str | None = None) -> dict[str, Any]:
    """G0-b con el agente por `investigar`, caso tras caso (§8.1); para con `ParadaEvaluacionError`.

    BL-IA07: `version_prompt` («4», «5a» o «5b») y `version_recorte` (la versión cuyo mensaje de sistema
    fija el recorte, para que variantes de distinto tamaño envíen los mismos datos) se guardan en el
    expediente. Una versión desconocida falla antes de llamar a nadie."""
    from dataclasses import replace

    from zascarr.services import investigar_pendiente as ip
    from zascarr.services.ia_mensaje import VERSIONES_PROMPT, entrada_desde_foto

    for version in (version_prompt, version_recorte):
        if version is not None and version not in VERSIONES_PROMPT:
            raise ValueError("Versión del mensaje de sistema desconocida.")

    tope = LibroConTope(tope_eur)
    registro: list[dict[str, Any]] = []
    casos: list[dict[str, Any]] = []
    sin_carpeta: list[str] = []
    gasto = Decimal("0")

    async def decidir(caso: str, foto: Mapping[str, Any]):
        nonlocal gasto
        await recargar_ajustes()
        contexto = crear_contexto()
        contexto.version_prompt, contexto.version_recorte = version_prompt, version_recorte
        tope.libro = contexto.libro
        # F2: la búsqueda inicial del agente omite esta carpeta; el botón sí la usó.
        if foto.get("carpeta") and not ip.carpeta_utilizable(foto["carpeta"], contexto.valores):
            sin_carpeta.append(caso)
        resultado = await ip.investigar(entrada_desde_foto(foto, tarea),
                                        contexto=replace(contexto, libro=tope))
        if tope.tope_superado:
            raise ParadaEvaluacionError("tope_ejecucion")
        if resultado.motivo in _MOTIVOS_DE_PARADA:
            raise ParadaEvaluacionError(resultado.motivo)
        if tope.excedida:
            raise ParadaEvaluacionError("excedida")
        gasto += resultado.coste_reservado
        for c in resultado.consultas:
            registro.append({"caso": caso, "variante": c.variante, "fuente": c.fuente,
                             "estado": estado_consulta(c.estado, c.resultados), "origen": c.origen})
        casos.append({"caso": caso, "llamadas": resultado.llamadas,
                      "coste_reservado": str(resultado.coste_reservado),
                      "motivo": resultado.motivo,
                      "diagnostico": [dict(d) for d in resultado.diagnostico]})
        return Propuesta(caso, resultado.edicion, resultado.numero, resultado.motivo), ()

    nuevo = await evaluar_tarea(expediente, tarea, "agente", decidir)
    nt = nuevo["tareas"][tarea]
    nt["registro"]["agente"] = registro
    nt["casos_agente"] = casos
    nt["version_prompt"], nt["version_recorte"] = version_prompt, version_recorte
    nt["casos_sin_carpeta"] = sin_carpeta
    nt.setdefault("gasto", {})["agente"] = str(gasto)
    return nuevo


async def decidir_boton(caso: str, foto: Mapping[str, Any], tarea: str, fuentes: list[str],
                        buscar_en) -> tuple[Propuesta, list]:
    """El botón con variantes sobre la foto de un caso (§4.1), con su motivo si se abstiene."""
    from zascarr.services import boton_variantes as bv

    pistas = {"anio": foto.get("anio"), "volumen": foto.get("volumen")}
    catalogo = foto.get("catalogo") or []
    # Equivalencia determinista: una ficha cuyo identificador guarda ya una serie ES esa serie.
    al_catalogo = {f"{fuente}:{ident}": c["edicion"]
                   for c in catalogo for fuente, ident in (c.get("ids_externos") or {}).items()}
    por_edicion = {c["edicion"]: c for c in catalogo}

    async def decidir(locales: set[str],
                      hay_candidatos: bool) -> tuple[str | None, list, str | None]:
        """Locales compatibles + fichas de las fuentes traducidas al catálogo: una sola o nada."""
        _edicion, consultas = await bv.encontrar_edicion(
            foto.get("titulo") or "", foto.get("anio"), foto.get("carpeta"), fuentes, buscar_en)
        externas: set[str] = set()
        sin_traducir: set[str] = set()
        for ficha in {e for c in consultas for e in c.coincidencias}:
            traducida = al_catalogo.get(ficha)
            if traducida is None:
                externas.add(ficha)
                sin_traducir.add(ficha)
            elif bv.ediciones_compatibles([por_edicion[traducida]], pistas):
                externas.add(traducida)
        opciones = locales | externas
        if len(opciones) == 1:
            return next(iter(opciones)), consultas, None
        if len(opciones) > 1:
            origenes = {o.split(":", 1)[0] for o in opciones}
            motivo = ("fichas_de_varias_fuentes" if sin_traducir and len(origenes) > 1
                      else "varias_compatibles")
            return None, consultas, motivo
        motivo = bv.motivo_abstencion(consultas) if consultas else None
        if motivo in (None, "sin_resultados") and hay_candidatos:
            motivo = "ninguna_compatible"
        return None, consultas, motivo or "sin_resultados"

    if tarea == "elegir_edicion":
        # Ajuste del PO: candidatos locales Y fuentes, siempre, con el mismo presupuesto.
        candidatos = [c for c in catalogo if "candidato" in c["origen"]] or catalogo
        edicion, consultas, motivo = await decidir(
            set(bv.ediciones_compatibles(candidatos, pistas)), bool(candidatos))
        return Propuesta(caso=caso, edicion=edicion, motivo=motivo), consultas

    if tarea == "encontrar_edicion":
        edicion, consultas, motivo = await decidir(set(), False)
        return Propuesta(caso=caso, edicion=edicion, motivo=motivo), consultas

    # identificar_numero: edición del catálogo por título (con números) o, si no, de las fuentes.
    por_titulo = [c for c in catalogo if "titulo" in c["origen"]]
    compatibles = bv.ediciones_compatibles(por_titulo, pistas)
    if len(compatibles) == 1:
        entrada = next(c for c in por_titulo if c["edicion"] == compatibles[0])
        # Los números se extraen al evaluar, del nombre congelado (§6.2).
        numeros = bv.extraer_numeros(foto.get("nombre") or "")
        numero = bv.identificar_numero(numeros, set(entrada["numeros"]))
        return Propuesta(caso=caso, edicion=compatibles[0], numero=numero,
                         motivo=None if numero else "numero_por_confirmar"), []
    if len(compatibles) > 1:
        return Propuesta(caso=caso, motivo="varias_compatibles"), []
    edicion, consultas, motivo = await decidir(set(), False)
    # De una ficha externa no se conocen los números: el número queda por confirmar.
    return Propuesta(caso=caso, edicion=edicion,
                     motivo="numero_por_confirmar" if edicion else motivo), consultas


def _propuestas(datos: Mapping[str, Mapping[str, Any]]) -> dict[str, Propuesta]:
    return {caso: Propuesta(caso=caso, edicion=d.get("edicion"), numero=d.get("numero"),
                            motivo=d.get("motivo")) for caso, d in datos.items()}


def _concreta(tarea: str, p: Propuesta) -> bool:
    return bool(p.edicion) and (tarea != "identificar_numero" or p.numero is not None)


def _acierta(tarea: str, p: Propuesta, a: Anotacion) -> bool:
    if tarea == "identificar_numero":
        return es_acierto_par(p.edicion, p.numero, a)
    return es_acierto_edicion(p.edicion, a)


def _cobertura(registro: list[Mapping[str, Any]]) -> dict[str, dict[str, int]]:
    """Consultas por fuente y estado de una ejecución (solo recuentos, §5)."""
    from collections import Counter

    cuenta = Counter((c["fuente"], c["estado"]) for c in registro)
    salida: dict[str, dict[str, int]] = {}
    for (fuente, estado), n in sorted(cuenta.items()):
        salida.setdefault(fuente, {})[estado] = n
    return salida


def medidas_prompt(casos_agente: Sequence[Mapping[str, Any]], *, aciertos: int) -> dict[str, Any]:
    """BL-IA07 §3.6: las medidas de una variante a partir del diagnóstico por llamada.

    Solo números: ni casos ni contenido. Medianas inferiores (enteros). `plazo` cuenta los casos que
    acabaron sin respuesta del proveedor (el plazo incluido); `lentas_40s`, las llamadas de 40 s o más."""
    from statistics import median_low

    diag = [d for c in casos_agente for d in c.get("diagnostico") or ()]
    razonamiento = [d["tokens_razonamiento"] for d in diag if d.get("tokens_razonamiento") is not None]
    latencias = [d["duracion_ms"] for d in diag if d.get("duracion_ms") is not None]
    coste = sum((Decimal(c.get("coste_reservado") or "0") for c in casos_agente), Decimal("0"))
    return {
        "casos": len(casos_agente),
        "llamadas": sum(int(c.get("llamadas") or 0) for c in casos_agente),
        "cortes": sum(1 for c in casos_agente if c.get("motivo") == "salida_cortada"),
        "plazo": sum(1 for c in casos_agente if c.get("motivo") == "proveedor_no_responde"),
        "razonamiento_mediana": median_low(razonamiento) if razonamiento else None,
        "razonamiento_max": max(razonamiento) if razonamiento else None,
        "latencia_mediana_ms": median_low(latencias) if latencias else None,
        "latencia_max_ms": max(latencias) if latencias else None,
        "lentas_40s": sum(1 for x in latencias if x >= 40_000),
        "coste_reservado": str(coste),
        "coste_por_acierto": str(coste / aciertos) if aciertos else None,
    }


def comparables(por_version: Mapping[str, Sequence[Mapping[str, Any]]]) -> tuple[set[str], set[str]]:
    """BL-IA07 P16: los casos cuya `huella_datos` de la primera llamada coincide en TODAS las variantes.

    Un caso que una variante no hizo, o sin diagnóstico, no es comparable."""
    huellas: dict[str, dict[str, str | None]] = {}
    for version, casos in por_version.items():
        for c in casos:
            diag = c.get("diagnostico") or ()
            huellas.setdefault(c["caso"], {})[version] = diag[0].get("huella_datos") if diag else None
    ok, no = set(), set()
    for caso in set(huellas) | {c["caso"] for casos in por_version.values() for c in casos}:
        vistas = [huellas.get(caso, {}).get(v) for v in por_version]
        (ok if None not in vistas and len(set(vistas)) == 1 else no).add(caso)
    return ok, no


def informe_tarea(expediente: Mapping[str, Any], tarea: str, ruta: str | Path,
                  umbral_mejora_pp: float | None = None,
                  ruta_revision: str | Path | None = None) -> dict[str, Any]:
    """Agregados de una tarea. Comprueba antes las huellas de la anotación y de las propuestas."""
    from collections import Counter

    t = expediente["tareas"][tarea]
    comprobar_sellado(ruta, t.get("huella_anotacion"))
    _comprobar_propuestas(t)
    anotaciones = {f["caso"].strip(): anotacion_desde_fila(f) for f in _leer_csv(ruta)}
    boton, agente = _propuestas(t["propuestas"]["boton"]), _propuestas(t["propuestas"]["agente"])
    indeterminados = {c for c, a in anotaciones.items() if a.edicion == "indeterminable"}
    pendientes = _pares_sobre_indeterminados(t, tarea, indeterminados)
    revision = t.get("revision") or {}
    confirmados: dict[str, set[tuple[str, str | None]]] | None = None
    sin_verificar = 0
    if pendientes:
        if not revision.get("huella") or ruta_revision is None:
            raise RevisionPendienteError(
                "Hay propuestas sobre casos indeterminados: falta el acta sellada de revisión.")
        comprobar_sellado(ruta_revision, revision["huella"])
        confirmados, sin_verificar = _confirmados_del_acta(revision, ruta_revision)
    salida = informe(
        tarea=tarea, anotaciones=anotaciones, boton=boton, agente=agente,
        umbral_mejora_pp=umbral_mejora_pp if umbral_mejora_pp is not None else UMBRALES_PP[tarea],
        huellas={"foto": t["huella_foto"], "anotacion": t["huella_anotacion"],
                 "propuestas_boton": t["huella_propuestas"]["boton"],
                 "propuestas_agente": t["huella_propuestas"]["agente"],
                 **({"revision": revision["huella"]} if pendientes else {})},
        extra={"semilla": expediente.get("semilla")}, confirmados=confirmados)

    def recuperados(propuestas: Mapping[str, Propuesta]) -> int:
        return sum(1 for caso in indeterminados
                   if _confirmada(tarea, propuestas.get(caso) or Propuesta(caso=caso), caso,
                                  confirmados, tarea == "identificar_numero"))

    salida["cobertura"] = {e: _cobertura(t.get("registro", {}).get(e, [])) for e in ESTRATEGIAS}
    salida["revision_ciega"] = {
        "pares_revisados": len(pendientes) if pendientes else 0,
        "aciertos_recuperados_boton": recuperados(boton) if confirmados else 0,
        "aciertos_recuperados_agente": recuperados(agente) if confirmados else 0,
        "propuestas_sin_verificar": sin_verificar}
    motivos: Counter[str] = Counter()
    fichas = aciertos_agente_en_fichas = 0
    for caso, a in anotaciones.items():
        pb = boton.get(caso) or Propuesta(caso=caso)
        if _concreta(tarea, pb):
            continue
        motivos[pb.motivo or "sin_motivo"] += 1
        if pb.motivo == "fichas_de_varias_fuentes":
            fichas += 1
            pa = agente.get(caso) or Propuesta(caso=caso)
            aciertos_agente_en_fichas += _concreta(tarea, pa) and _acierta(tarea, pa, a)
    salida["abstenciones_boton"] = dict(sorted(motivos.items()))
    salida["fichas_de_varias_fuentes"] = {"abstenciones_boton": fichas,
                                          "aciertos_agente": aciertos_agente_en_fichas}
    salida["gasto_agente_eur"] = (t.get("gasto") or {}).get("agente")
    if t.get("version_prompt"):
        salida["prompt"] = {"version": t["version_prompt"], "version_recorte": t.get("version_recorte"),
                            "medidas": medidas_prompt(t.get("casos_agente") or [],
                                                      aciertos=salida["agente"]["aciertos"])}
    afectados = t.get("casos_sin_carpeta")
    salida["carpeta_no_usada"] = None if afectados is None else desglose_por_carpeta(
        tarea, anotaciones, boton, agente, afectados, confirmados)
    return salida


# ── Fichas antes del primer sello (§3.2) y revisión ciega (§3.3) ────────────────────────────────

VEREDICTOS = ("es_la_edicion", "no_lo_es", "no_se_puede_saber")
COLUMNAS_REVISION = ("par", "archivo", "carpeta", "ficha", "numero", "titulo", "anio", "enlace",
                     "veredicto", "equivalentes", "nota")
_ENLACES = {
    "comic_vine": "https://comicvine.gamespot.com/volume/4050-{}/",
    "gcd": "https://www.comics.org/series/{}/",
    "anilist": "https://anilist.co/manga/{}",
    "tebeosfera": "https://www.tebeosfera.com/colecciones/{}.html",
}


class RevisionPendienteError(Exception):
    """Hay propuestas concretas sobre casos indeterminados y no hay acta de revisión sellada."""


def casos_indeterminables(ruta: str | Path) -> list[str]:
    return sorted(f["caso"].strip() for f in _leer_csv(ruta)
                  if (f.get("edicion") or "").strip() == "indeterminable")


async def listar_fichas(expediente: Mapping[str, Any], tarea: str, casos: list[str],
                        fuentes: list[str], buscar_fichas) -> dict[str, Any]:
    """Todas las variantes en todas las fuentes activas; fichas sin recomendar (§3.2)."""
    from zascarr.services import boton_variantes as bv

    t = expediente["tareas"][tarea]
    if huella_de(t["foto"]) != t["huella_foto"]:
        raise FotoAlteradaError("La foto de entrada no coincide con su huella.")
    salida: dict[str, Any] = {}
    for caso in sorted(casos):
        foto = t["foto"][caso]
        consultas: list[dict[str, str]] = []
        fichas: dict[str, dict[str, dict[str, Any]]] = {}
        for variante, texto in bv.variantes(foto.get("titulo") or "", foto.get("carpeta")):
            for fuente in fuentes:
                try:
                    estado, encontradas = await buscar_fichas(fuente, texto)
                except Exception:  # noqa: BLE001 — una fuente rota cuenta como no consultada
                    estado, encontradas = "fallo_transitorio", []
                consultas.append({"variante": variante, "fuente": fuente,
                                  "estado": estado_consulta(estado, len(encontradas))})
                for f in encontradas:
                    fichas.setdefault(fuente, {})[f["id"]] = {
                        "id": f["id"], "titulo": f.get("titulo"), "anio": f.get("anio"),
                        "editorial": f.get("editorial"), "enlace": f.get("enlace")}
        salida[caso] = {"consultas": consultas,
                        "fichas": {fu: [fichas[fu][k] for k in sorted(fichas[fu])]
                                   for fu in sorted(fichas)}}
    return salida


def _enlace(ficha: str) -> str:
    fuente, _, ident = ficha.partition(":")
    patron = _ENLACES.get(fuente)
    return patron.format(ident) if patron else ""


def _comprobar_propuestas(t: Mapping[str, Any]) -> None:
    for estrategia in ESTRATEGIAS:
        if estrategia not in t["propuestas"]:
            raise PropuestasAlteradasError(f"Falta la evaluación de la estrategia «{estrategia}».")
        if huella_de(t["propuestas"][estrategia]) != t["huella_propuestas"].get(estrategia):
            raise PropuestasAlteradasError("Unas propuestas no coinciden con su huella.")


def _pares_sobre_indeterminados(t: Mapping[str, Any], tarea: str,
                                indeterminados: set[str]) -> list[tuple[str, str, str | None]]:
    pares = set()
    for estrategia in ESTRATEGIAS:
        for caso, d in t["propuestas"][estrategia].items():
            p = Propuesta(caso=caso, edicion=d.get("edicion"), numero=d.get("numero"))
            if caso in indeterminados and _concreta(tarea, p):
                numero = _norma_numero(p.numero) if tarea == "identificar_numero" else None
                pares.add((caso, p.edicion, numero))
    return sorted(pares, key=lambda x: (x[0], x[1], x[2] or ""))


def revision_exportar(expediente: Mapping[str, Any], tarea: str, ruta_anotacion: str | Path,
                      ruta_salida: str | Path, semilla: int = 1300) -> dict[str, Any]:
    """Pares caso–ficha únicos sobre indeterminados, mezclados y sin estrategia (§3.3)."""
    import csv

    t = expediente["tareas"][tarea]
    comprobar_sellado(ruta_anotacion, t.get("huella_anotacion"))
    _comprobar_propuestas(t)
    pares = _pares_sobre_indeterminados(t, tarea, set(casos_indeterminables(ruta_anotacion)))
    random.Random(f"{semilla}:revision:{tarea}").shuffle(pares)  # noqa: S311 — orden reproducible
    ruta_salida = Path(ruta_salida)
    if ruta_salida.exists():
        raise FileExistsError("Ya hay un CSV de revisión para esta tarea; no se sobrescribe.")
    mapa: dict[str, dict[str, Any]] = {}
    with ruta_salida.open("x", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=COLUMNAS_REVISION)
        escritor.writeheader()
        for i, (caso, ficha, numero) in enumerate(pares, start=1):
            par = f"p{i:03d}"
            mapa[par] = {"caso": caso, "ficha": ficha, "numero": numero}
            foto = t["foto"][caso]
            del_catalogo = next((c for c in foto.get("catalogo", []) if c["edicion"] == ficha), {})
            escritor.writerow({"par": par, "archivo": foto["nombre"], "carpeta": foto["carpeta"],
                               "ficha": ficha, "numero": numero or "",
                               "titulo": del_catalogo.get("titulo") or "",
                               "anio": del_catalogo.get("anio") or "", "enlace": _enlace(ficha)})
    nuevo = _copia(expediente)
    nuevo["tareas"][tarea]["revision"] = {"pares": mapa, "huella": None}
    return nuevo


def revision_sellar(expediente: Mapping[str, Any], tarea: str,
                    ruta: str | Path) -> dict[str, Any]:
    """Valida el acta de revisión y la sella aparte (§3.3)."""
    from collections import Counter

    revision = expediente["tareas"][tarea].get("revision") or {}
    pares = revision.get("pares") or {}
    filas = _leer_csv(ruta)
    errores: Counter[str] = Counter()
    for fila in filas:
        veredicto = (fila.get("veredicto") or "").strip()
        if veredicto not in VEREDICTOS:
            errores["veredicto no válido"] += 1
        equivalentes = _lista(fila.get("equivalentes", ""))
        if equivalentes and veredicto != "es_la_edicion":
            errores["solo una edición confirmada puede tener equivalentes"] += 1
        if any(not _EDICION.match(e) for e in equivalentes):
            errores["equivalente no válido"] += 1
        par = (fila.get("par") or "").strip()
        if par not in pares or pares[par]["ficha"] != (fila.get("ficha") or "").strip():
            errores["par que no es de esta revisión"] += 1
    if {(f.get("par") or "").strip() for f in filas} != set(pares):
        errores["faltan o sobran pares"] += 1
    if errores:
        raise AnotacionInvalidaError("; ".join(f"{e}: {n}" for e, n in sorted(errores.items())))
    nuevo = _copia(expediente)
    nuevo["tareas"][tarea]["revision"]["huella"] = huella(ruta)
    return nuevo


def _confirmados_del_acta(revision: Mapping[str, Any], ruta: str | Path,
                          ) -> tuple[dict[str, set[tuple[str, str | None]]], int]:
    confirmados: dict[str, set[tuple[str, str | None]]] = {}
    sin_verificar = 0
    for fila in _leer_csv(ruta):
        datos = revision["pares"][fila["par"].strip()]
        veredicto = fila["veredicto"].strip()
        if veredicto == "es_la_edicion":
            for ed in (datos["ficha"], *_lista(fila.get("equivalentes", ""))):
                confirmados.setdefault(datos["caso"], set()).add((ed, datos["numero"]))
        elif veredicto == "no_se_puede_saber":
            sin_verificar += 1
    return confirmados, sin_verificar


# ── Lectura de la cola (en la Pi, dentro del contenedor) ─────────────────────────────────────────

async def leer_cola(url: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Filas de las tres tareas y el catálogo, en una transacción `REPEATABLE READ READ ONLY`."""
    import medir_ambiguedad_cola as ia01
    from sqlalchemy import select, text
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    from zascarr.models import File, Issue, Publisher, Series
    from zascarr.services.review import ReviewService

    tarea_de_clase = {c: tarea for tarea, clases in ia01.TAREAS.items() for c in clases}
    motor = create_async_engine(url, poolclass=NullPool, connect_args={"timeout": 10})
    try:
        async with motor.connect() as base:
            conexion = await base.execution_options(
                isolation_level="REPEATABLE READ", postgresql_readonly=True)
            async with conexion.begin():
                solo_lectura = (await conexion.execute(
                    text("SELECT current_setting('transaction_read_only')"))).scalar_one()
                aislamiento = (await conexion.execute(
                    text("SELECT current_setting('transaction_isolation')"))).scalar_one()
                pendientes = (await conexion.execute(
                    select(File.id, File.file_path, File.file_name, File.metadata_)
                    .where(*ReviewService._condiciones_pendientes()))).all()
                series = (await conexion.execute(
                    select(Series.id, Series.title, Series.start_year, Series.volume,
                           Publisher.name, Series.comic_vine_id, Series.anilist_id,
                           Series.tebeosfera_slug, Series.gcd_id)
                    .outerjoin(Publisher, Series.publisher_id == Publisher.id))).all()
                numeros: dict[str, list[str]] = {}
                for sid, numero in (await conexion.execute(
                        select(Issue.series_id, Issue.issue_number))).all():
                    if numero:
                        numeros.setdefault(str(sid), []).append(numero)
    finally:
        await motor.dispose()
    vigentes = {str(i): None for i, *_ in series}
    filas: list[dict[str, Any]] = []
    for fid, ruta, nombre, meta in pendientes:
        clase = ia01.clasificar(dict(meta or {}), vigentes)
        if clase == ia01.SIN_TITULO_INTERMEDIA:
            clase = ia01.clase_sin_titulo(ruta)
        tarea = tarea_de_clase.get(clase)
        if tarea is not None:
            filas.append({"id": str(fid), "tarea": tarea, "ruta": ruta, "nombre": nombre,
                          "meta": dict(meta or {})})
    catalogo = [{"series_id": str(i), "title": titulo, "start_year": anio, "volume": vol,
                 "publisher": editorial, "numeros": sorted(numeros.get(str(i), [])),
                 "ids_externos": {"comic_vine": cv, "anilist": al, "tebeosfera": tb, "gcd": gcd}}
                for i, titulo, anio, vol, editorial, cv, al, tb, gcd in series]
    return filas, catalogo, {"solo_lectura": solo_lectura == "on", "aislamiento": aislamiento}


async def _recargar_ajustes(url: str) -> None:
    """Lee los ajustes guardados en Ajustes (solo lectura) y los aplica en memoria."""
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    from zascarr.models import RuntimeSetting
    from zascarr.services import runtime_settings

    motor = create_async_engine(url, poolclass=NullPool, connect_args={"timeout": 10})
    try:
        async with motor.connect() as base:
            conexion = await base.execution_options(postgresql_readonly=True)
            async with conexion.begin():
                valores = (await conexion.execute(
                    select(RuntimeSetting.values)
                    .where(RuntimeSetting.id == runtime_settings._SETTINGS_ROW_ID))).scalar()
    finally:
        await motor.dispose()
    if valores:
        runtime_settings.apply_overrides(dict(valores))


def _ajustes_de_la_instalacion():
    from zascarr.config import get_settings

    return get_settings()


async def _fuentes_y_busqueda(url: str):
    """Ajustes guardados (en memoria, solo lectura) y la búsqueda de la app por fuente."""
    from zascarr.models import MetadataSource
    from zascarr.services.discovery import DiscoveryService

    await _recargar_ajustes(url)
    ajustes = _ajustes_de_la_instalacion()
    interruptor = {"comic_vine": "comicvine_enabled", "anilist": "anilist_enabled",
                   "tebeosfera": "tebeosfera_enabled", "gcd": "gcd_enabled"}
    fuentes = [f for f, clave in interruptor.items() if getattr(ajustes, clave, False)]
    servicio = DiscoveryService(None)

    async def buscar_en(fuente: str, texto: str):
        busqueda = await servicio.buscar_en(MetadataSource(fuente), texto, limit=10)
        return (busqueda.fuentes.get(fuente, "fallo_transitorio"),
                [(f"{fuente}:{r.external_id}", r.title, r.start_year)
                 for r in busqueda.resultados if r.source.value == fuente])

    async def buscar_fichas(fuente: str, texto: str):
        busqueda = await servicio.buscar_en(MetadataSource(fuente), texto, limit=10)
        return (busqueda.fuentes.get(fuente, "fallo_transitorio"),
                [{"id": f"{fuente}:{r.external_id}", "titulo": r.title, "anio": r.start_year,
                  "editorial": getattr(r, "editorial", None), "enlace": r.site_url}
                 for r in busqueda.resultados if r.source.value == fuente])

    buscar_en.fichas = buscar_fichas  # type: ignore[attr-defined]
    return fuentes, buscar_en


# ── Línea de órdenes ────────────────────────────────────────────────────────────────────────────

def _analizador():
    import argparse

    p = argparse.ArgumentParser(prog="g0b.py", description="Evaluación G0-b (BL-IA02).")
    sub = p.add_subparsers(dest="orden")
    c = sub.add_parser("congelar", help="lee la cola de la Pi y escribe el expediente")
    c.add_argument("--salida", default="-")
    c.add_argument("--semilla", type=int, default=1300)
    for nombre in ("exportar", "sellar", "informe"):
        o = sub.add_parser(nombre)
        o.add_argument("--expediente", required=True)
        o.add_argument("--tarea", required=True, choices=TAREAS)
        o.add_argument("--csv", required=True)
        if nombre == "informe":
            o.add_argument("--revision", help="acta de revisión ciega sellada (§3.3)")
    fi = sub.add_parser("fichas", help="lista las fichas de los casos indeterminables (§3.2)")
    fi.add_argument("--expediente", required=True)
    fi.add_argument("--tarea", required=True, choices=TAREAS)
    fi.add_argument("--casos", required=True, help="identificadores separados por comas")
    fi.add_argument("--salida", default="-")
    ca = sub.add_parser("casos", help="imprime los casos `indeterminable` de un CSV (local)")
    ca.add_argument("--csv", required=True)
    re_ = sub.add_parser("revision-exportar")
    re_.add_argument("--expediente", required=True)
    re_.add_argument("--tarea", required=True, choices=TAREAS)
    re_.add_argument("--csv", required=True)
    re_.add_argument("--revision", required=True)
    re_.add_argument("--semilla", type=int, default=1300)
    rs = sub.add_parser("revision-sellar")
    rs.add_argument("--expediente", required=True)
    rs.add_argument("--tarea", required=True, choices=TAREAS)
    rs.add_argument("--revision", required=True)
    e = sub.add_parser("evaluar")
    e.add_argument("--expediente", required=True)
    e.add_argument("--tarea", required=True, choices=TAREAS)
    e.add_argument("--estrategia", required=True, choices=ESTRATEGIAS)
    e.add_argument("--salida")
    e.add_argument("--tope-eur", help="gasto máximo de esta ejecución (obligatorio con el agente)")
    e.add_argument("--prompt", default="4", choices=("4", "5a", "5a.1", "5b"),
                   help="versión del mensaje de sistema del agente (BL-IA07); la de producción es la 4")
    e.add_argument("--recorte-como", choices=("4", "5a", "5a.1", "5b"),
                   help="versión cuyo mensaje de sistema fija el recorte (comparación controlada)")
    return p


def _tope_de_la_ejecucion(valor: str | None) -> Decimal | None:
    from zascarr.services.ia_ajustes import TOPE_EUR

    try:
        tope = Decimal(valor) if valor else None
    except InvalidOperation:
        return None
    if tope is None or not tope.is_finite() or tope <= 0 or tope > TOPE_EUR:
        return None
    return tope


def _url_de_la_base() -> str:
    import medir_ambiguedad_cola as ia01

    return ia01._url_de_la_base()


async def main_async(argv: list[str] | None = None) -> int:
    import sys

    analizador = _analizador()
    try:
        args = analizador.parse_args(argv)
    except SystemExit:
        return CODIGO_SIN_ACCION
    if not args.orden:
        analizador.print_help(sys.stderr)
        return CODIGO_SIN_ACCION
    try:
        if args.orden == "congelar":
            filas, catalogo, _garantias = await leer_cola(_url_de_la_base())
            fuentes, _buscar = await _fuentes_y_busqueda(_url_de_la_base())
            expediente = congelar(filas, catalogo, semilla=args.semilla, fuentes=fuentes)
            texto = json.dumps(expediente, ensure_ascii=False, sort_keys=True, indent=1)
            if args.salida == "-":
                print(texto)
            else:
                Path(args.salida).write_text(texto, encoding="utf-8")
        elif args.orden == "exportar":
            exportar(cargar_expediente(args.expediente), args.tarea, args.csv)
        elif args.orden == "sellar":
            guardar_expediente(sellar_tarea(cargar_expediente(args.expediente), args.tarea,
                                            args.csv), args.expediente)
        elif args.orden == "evaluar":
            if args.estrategia == "agente":
                return await _evaluar_agente_cli(args)
            expediente = cargar_expediente(args.expediente)
            fuentes, buscar_en = await _fuentes_y_busqueda(_url_de_la_base())

            async def boton(caso, foto):
                return await decidir_boton(caso, foto, args.tarea, fuentes, buscar_en)

            nuevo = await evaluar_tarea(expediente, args.tarea, "boton", boton)
            guardar_expediente(nuevo, args.salida or args.expediente)
        elif args.orden == "informe":
            print(json.dumps(informe_tarea(cargar_expediente(args.expediente), args.tarea,
                                           args.csv, ruta_revision=args.revision),
                             ensure_ascii=False, indent=2))
        elif args.orden == "casos":
            print(",".join(casos_indeterminables(args.csv)))
        elif args.orden == "fichas":
            _fuentes, buscar_en = await _fuentes_y_busqueda(_url_de_la_base())
            casos = [c.strip() for c in args.casos.split(",") if c.strip()]
            lista = await listar_fichas(cargar_expediente(args.expediente), args.tarea, casos,
                                        _fuentes, buscar_en.fichas)
            texto = json.dumps(lista, ensure_ascii=False, indent=1)
            if args.salida == "-":
                print(texto)
            else:
                Path(args.salida).write_text(texto, encoding="utf-8")
        elif args.orden == "revision-exportar":
            guardar_expediente(revision_exportar(cargar_expediente(args.expediente), args.tarea,
                                                 args.csv, args.revision, args.semilla),
                               args.expediente)
        elif args.orden == "revision-sellar":
            guardar_expediente(revision_sellar(cargar_expediente(args.expediente), args.tarea,
                                               args.revision), args.expediente)
    except (FotoAlteradaError, TareaSinSellarError, AnotacionInvalidaError,
            PropuestasAlteradasError, RevisionPendienteError, FileExistsError) as exc:
        print(str(exc), file=sys.stderr)
        return CODIGO_DATOS
    return 0


async def _evaluar_agente_cli(args) -> int:
    import sys

    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from zascarr.services import investigar_pendiente as ip
    from zascarr.services.ia_ajustes import ia_configurada

    tope = _tope_de_la_ejecucion(args.tope_eur)
    if tope is None:
        print("Con el agente hace falta --tope-eur: un importe mayor que 0 y dentro del máximo "
              "de Ajustes.", file=sys.stderr)
        return CODIGO_SIN_ACCION
    expediente = cargar_expediente(args.expediente)
    url = _url_de_la_base()
    await _recargar_ajustes(url)
    ajustes = _ajustes_de_la_instalacion()
    if not getattr(ajustes, "ia_enabled", False) or not ia_configurada(ajustes):
        print("La IA no está activada o le falta configuración en Ajustes.", file=sys.stderr)
        return CODIGO_NO_DISPONIBLE
    motor = create_async_engine(url, poolclass=NullPool, connect_args={"timeout": 10})
    fabrica = async_sessionmaker(motor, expire_on_commit=False)
    try:
        nuevo = await evaluar_agente(
            expediente, args.tarea, tope_eur=tope,
            crear_contexto=lambda: ip.contexto_produccion(fabrica, url),
            recargar_ajustes=lambda: _recargar_ajustes(url),
            version_prompt=args.prompt, version_recorte=args.recorte_como)
    except ParadaEvaluacionError as parada:
        print(str(parada), file=sys.stderr)
        return parada.codigo
    finally:
        await motor.dispose()
    guardar_expediente(nuevo, args.salida or args.expediente)
    return 0


def main(argv: list[str] | None = None) -> int:
    import asyncio
    import sys

    import structlog

    anterior = structlog.get_config()
    structlog.configure(logger_factory=structlog.PrintLoggerFactory(file=sys.stderr))
    try:
        return asyncio.run(main_async(argv))
    finally:
        structlog.configure(**anterior)


if __name__ == "__main__":
    import sys

    sys.exit(main(sys.argv[1:]))
