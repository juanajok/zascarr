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


def informe_tarea(expediente: Mapping[str, Any], tarea: str, ruta: str | Path,
                  umbral_mejora_pp: float | None = None,
                  ruta_revision: str | Path | None = None) -> dict[str, Any]:
    """Agregados de una tarea. Comprueba antes las huellas de la anotación y de las propuestas."""
    from collections import Counter

    t = expediente["tareas"][tarea]
    comprobar_sellado(ruta, t.get("huella_anotacion"))
    for estrategia in ESTRATEGIAS:
        if estrategia not in t["propuestas"]:
            raise PropuestasAlteradasError(f"Falta la evaluación de la estrategia «{estrategia}».")
        if huella_de(t["propuestas"][estrategia]) != t["huella_propuestas"].get(estrategia):
            raise PropuestasAlteradasError("Unas propuestas no coinciden con su huella.")
    anotaciones = {f["caso"].strip(): anotacion_desde_fila(f) for f in _leer_csv(ruta)}
    boton, agente = _propuestas(t["propuestas"]["boton"]), _propuestas(t["propuestas"]["agente"])
    salida = informe(
        tarea=tarea, anotaciones=anotaciones, boton=boton, agente=agente,
        umbral_mejora_pp=umbral_mejora_pp if umbral_mejora_pp is not None else UMBRALES_PP[tarea],
        huellas={"foto": t["huella_foto"], "anotacion": t["huella_anotacion"],
                 "propuestas_boton": t["huella_propuestas"]["boton"],
                 "propuestas_agente": t["huella_propuestas"]["agente"]},
        extra={"semilla": expediente.get("semilla")})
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
    return salida


# ── Fichas antes del primer sello (§3.2) y revisión ciega (§3.3) — esqueleto ───────────────────

class RevisionPendienteError(Exception):
    pass


def casos_indeterminables(ruta):
    raise NotImplementedError


async def listar_fichas(expediente, tarea, casos, fuentes, buscar_fichas):
    raise NotImplementedError


def revision_exportar(expediente, tarea, ruta_anotacion, ruta_salida, semilla=1300):
    raise NotImplementedError


def revision_sellar(expediente, tarea, ruta):
    raise NotImplementedError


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


async def _fuentes_y_busqueda(url: str):
    """Ajustes guardados (en memoria, solo lectura) y la búsqueda de la app por fuente."""
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    from zascarr.config import get_settings
    from zascarr.models import MetadataSource, RuntimeSetting
    from zascarr.services import runtime_settings
    from zascarr.services.discovery import DiscoveryService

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
    ajustes = get_settings()
    interruptor = {"comic_vine": "comicvine_enabled", "anilist": "anilist_enabled",
                   "tebeosfera": "tebeosfera_enabled", "gcd": "gcd_enabled"}
    fuentes = [f for f, clave in interruptor.items() if getattr(ajustes, clave, False)]
    servicio = DiscoveryService(None)

    async def buscar_en(fuente: str, texto: str):
        busqueda = await servicio.buscar_en(MetadataSource(fuente), texto, limit=10)
        return (busqueda.fuentes.get(fuente, "fallo_transitorio"),
                [(f"{fuente}:{r.external_id}", r.title, r.start_year)
                 for r in busqueda.resultados if r.source.value == fuente])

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
    e = sub.add_parser("evaluar")
    e.add_argument("--expediente", required=True)
    e.add_argument("--tarea", required=True, choices=TAREAS)
    e.add_argument("--estrategia", required=True, choices=ESTRATEGIAS)
    e.add_argument("--salida")
    return p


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
                print("El agente todavía no está disponible: necesita la enmienda del ADR 0031 "
                      "con el dictamen de SecOps.", file=sys.stderr)
                return CODIGO_NO_DISPONIBLE
            expediente = cargar_expediente(args.expediente)
            fuentes, buscar_en = await _fuentes_y_busqueda(_url_de_la_base())

            async def boton(caso, foto):
                return await decidir_boton(caso, foto, args.tarea, fuentes, buscar_en)

            nuevo = await evaluar_tarea(expediente, args.tarea, "boton", boton)
            guardar_expediente(nuevo, args.salida or args.expediente)
        elif args.orden == "informe":
            print(json.dumps(informe_tarea(cargar_expediente(args.expediente), args.tarea,
                                           args.csv), ensure_ascii=False, indent=2))
    except (FotoAlteradaError, TareaSinSellarError, AnotacionInvalidaError,
            PropuestasAlteradasError, FileExistsError) as exc:
        print(str(exc), file=sys.stderr)
        return CODIGO_DATOS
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
