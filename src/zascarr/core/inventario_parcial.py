"""Inventario 0A del «contenido parcial» (BL-PARC0A): núcleo puro.

Cuenta **patrones de nombre** de archivos, grupos y carpetas sobre una lista de registros ya leídos.
No toca la base de datos, no abre ningún archivo de la biblioteca y no concluye nada sobre el
contenido. Contrato: `docs/design/especificacion-BL-PARC0A.md`.

Dos productos: el **informe** (agregados, anonimizado) y el **marco** de muestreo para 0B
(seudonimizado: ids de `files` y claves hash de carpeta/contexto).
"""
# ruff: noqa: E501
from __future__ import annotations

import hashlib
import inspect
import itertools
import json
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import PurePosixPath
from types import ModuleType
from typing import Any

from zascarr.core import matcher
from zascarr.utils import naming
from zascarr.utils.naming import parse_comic_filename

VERSION_ALGORITMO = 1
HERRAMIENTA = "contenido_parcial_0a"

PATRONES = ("N", "N_sufijo", "rango", "numero_otro", "sin_numero", "error_de_lectura")
BANDERAS = ("N_sufijo", "en_tramo_candidato", "en_grupo_plano_y_sufijo",
            "en_grupo_letras_consecutivas", "en_grupo_hash_distinto", "vinculado")
#: Categorías elegibles para el marco de 0B: patrones y banderas de grupo/tramo.
CATEGORIAS_MARCO = ("N_sufijo", "rango", "numero_otro", "sin_numero",
                    "g_plano_y_sufijo", "g_sufijo_sin_plano", "g_letras_consecutivas",
                    "g_hash_distinto", "tramo_candidato")

_RE_N = re.compile(r"^\d+$")
_RE_SUFIJO = re.compile(r"^(\d+)([a-z])$")
_RE_RANGO = re.compile(r"^\d+-\d+$")
_RE_SHA = re.compile(r"^[0-9a-f]{40}$")


@dataclass(frozen=True)
class Registro:
    """Una fila de `files` (solo lo que el inventario necesita)."""
    id: str
    file_path: str
    file_name: str
    sha256: str | None = None
    vinculado: bool = False
    ignorado: bool = False
    ausente: bool = False

    @property
    def carpeta(self) -> str:
        return str(PurePosixPath(self.file_path).parent)


@dataclass(frozen=True)
class Parametros:
    min_tramo: int = 6
    homogeneidad: float = 0.80
    min_colectiva: int = 3
    semilla: int | str | None = None
    muestra: int = 10

    def validar(self) -> None:
        if self.min_tramo < 2 or self.min_colectiva < 1 or self.muestra < 1:
            raise ValueError("parámetro fuera de rango")
        if not 0 < self.homogeneidad <= 1:
            raise ValueError("la homogeneidad debe estar entre 0 y 1")

    def como_dict(self) -> dict[str, Any]:
        return {"min_tramo": self.min_tramo, "homogeneidad": self.homogeneidad,
                "min_colectiva": self.min_colectiva, "semilla": self.semilla, "muestra": self.muestra}


@dataclass
class Resultado:
    informe: dict[str, Any]
    marco: dict[str, Any] | None
    completo: bool


@dataclass
class _Arch:
    reg: Registro
    patron: str
    base: int | None = None
    sufijo: str = ""
    contexto: tuple[str, str] = ("", "")
    volumen: int | None = None
    banderas: set[str] = field(default_factory=set)
    cats: set[str] = field(default_factory=set)


# ── Huellas ─────────────────────────────────────────────────────────────────────────────────────

def _sha(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def huella_parser(modulo: ModuleType = naming) -> str:
    """sha256 del código fuente del módulo del parser (D5: conservador)."""
    return _sha(inspect.getsource(modulo).encode("utf-8"))


def huella_normalizador(modulo: ModuleType = matcher) -> str:
    """sha256 del código de `normalize_title` y de los patrones que usa."""
    partes = [inspect.getsource(modulo.normalize_title)]
    for nombre in ("_ABBREV", "_ARTICLE_LEADING", "_ARTICLE_TRAILING", "_PUNCT", "_WS"):
        patron = getattr(modulo, nombre)
        partes.append(f"{nombre}={patron.pattern!r}/{int(patron.flags)}")
    return _sha("\x1e".join(partes).encode("utf-8"))


def huella_poblacion(registros: Iterable[Registro]) -> str:
    """Entradas relevantes ANTES del parseo, sin ids, ordenadas y con separadores fijos."""
    filas = sorted(
        "\x1f".join((r.carpeta, r.file_name, r.sha256 or "", "1" if r.vinculado else "0",
                     "1" if r.ignorado else "0"))
        for r in registros if not r.ausente)
    return _sha("\x1e".join(filas).encode("utf-8"))


def sha_version(build_sha: str | None) -> str:
    """El SHA de la versión (40 hex) o «desconocida»."""
    valor = (build_sha or "").strip()
    return valor if _RE_SHA.fullmatch(valor) else "desconocida"


def _canonico(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def clave_seudonima(texto: str) -> str:
    return _sha(texto.encode("utf-8"))[:16]


# ── Clasificación por patrón ────────────────────────────────────────────────────────────────────

def _numero_normalizado(valor: str) -> str:
    valor = valor.strip().lower()
    return re.sub(r"^0+(?=\d)", "", valor)


def _clasificar(numero: str, es_pack: bool) -> tuple[str, int | None, str]:
    n = _numero_normalizado(numero)
    if es_pack or _RE_RANGO.match(n):
        return "rango", None, ""
    if not n:
        return "sin_numero", None, ""
    if _RE_N.match(n):
        return "N", int(n), ""
    m = _RE_SUFIJO.match(n)
    if m:
        return "N_sufijo", int(m.group(1)), m.group(2)
    return "numero_otro", None, ""


def _bucket(n: int) -> str:
    return "1-2" if n <= 2 else "3-5" if n <= 5 else "6-20" if n <= 20 else ">20"


# ── Inventario ──────────────────────────────────────────────────────────────────────────────────

def inventariar(registros: Iterable[Registro], parametros: Parametros | None = None, *,
                conocidos: Iterable[str] | None = None, con_marco: bool = False,
                build_sha: str | None = None,
                parser: Callable[[str], Any] | None = None,
                ahora: datetime | None = None) -> Resultado:
    """Calcula el informe (y, si se pide, el marco de muestreo). Sin efectos."""
    p = parametros or Parametros()
    p.validar()
    parser = parser or parse_comic_filename
    todos = list(registros)
    presentes = [r for r in todos if not r.ausente]
    ausentes = len(todos) - len(presentes)

    archivos: list[_Arch] = []
    for r in presentes:
        try:
            parsed = parser(r.file_name)
            patron, base, sufijo = _clasificar(parsed.issue_number or "", bool(parsed.is_pack))
            serie = matcher.normalize_title(parsed.series or "")
            a = _Arch(r, patron, base, sufijo, (r.carpeta, serie), parsed.volume)
        except Exception:  # noqa: BLE001 — el parser no debe tumbar el inventario; se cuenta
            a = _Arch(r, "error_de_lectura", contexto=(r.carpeta, ""))
            a.contexto = ("", "")
        archivos.append(a)

    patrones = Counter(a.patron for a in archivos)
    errores = patrones["error_de_lectura"]
    sin_serie = [a for a in archivos if a.patron != "error_de_lectura" and a.contexto[1] == ""]

    contextos: dict[tuple[str, str], list[_Arch]] = defaultdict(list)
    for a in archivos:
        if a.patron != "error_de_lectura":
            contextos[a.contexto].append(a)

    # Grupos y tramos, por contexto.
    grupos: dict[tuple[tuple[str, str], int], list[_Arch]] = defaultdict(list)
    for a in archivos:
        if a.base is not None:
            grupos[(a.contexto, a.base)].append(a)

    cuenta_g = Counter()
    hash_desconocido = 0
    for (_, _), miembros in grupos.items():
        sufijos = {m.sufijo for m in miembros}
        con_sufijo = {s for s in sufijos if s}
        if "" in sufijos and con_sufijo:
            cuenta_g["g_plano_y_sufijo"] += 1
            for m in miembros:
                m.banderas.add("en_grupo_plano_y_sufijo")
                m.cats.add("g_plano_y_sufijo")
        if con_sufijo and "" not in sufijos:
            cuenta_g["g_sufijo_sin_plano"] += 1
            for m in miembros:
                m.cats.add("g_sufijo_sin_plano")
        letras = sorted(ord(s) for s in con_sufijo)
        if any(b - a_ == 1 for a_, b in itertools.pairwise(letras)):
            cuenta_g["g_letras_consecutivas"] += 1
            for m in miembros:
                m.banderas.add("en_grupo_letras_consecutivas")
                m.cats.add("g_letras_consecutivas")
        hashes_por_sufijo: dict[str, set[str]] = defaultdict(set)
        for m in miembros:
            if m.reg.sha256 is None:
                hash_desconocido += 1
            else:
                hashes_por_sufijo[m.sufijo].add(m.reg.sha256)
        if any(len(h) >= 2 for h in hashes_por_sufijo.values()):
            cuenta_g["g_hash_distinto"] += 1
            for m in miembros:
                m.banderas.add("en_grupo_hash_distinto")
                m.cats.add("g_hash_distinto")

    tramos = archivos_tramo = ctx_con_tramo = 0
    for ctx, miembros in contextos.items():
        bases = sorted({m.base for m in miembros if m.patron == "N" and m.base is not None})
        corridas: list[list[int]] = []
        for b in bases:
            if corridas and corridas[-1][-1] == b - 1:
                corridas[-1].append(b)
            else:
                corridas.append([b])
        candidatas = [c for c in corridas if len(c) >= p.min_tramo]
        if candidatas:
            ctx_con_tramo += 1
        for c in candidatas:
            tramos += 1
            for b in c:
                for m in grupos[(ctx, b)]:
                    archivos_tramo += 1
                    m.banderas.add("en_tramo_candidato")
                    m.cats.add("tramo_candidato")

    mixtos = {ctx for ctx, ms in contextos.items() if len({m.volumen for m in ms if m.volumen is not None}) >= 2}
    grupos_mixtos = sum(1 for (ctx, _) in grupos if ctx in mixtos)
    repetidos = Counter((m.contexto, m.base, m.sufijo) for m in archivos if m.base is not None)

    for a in archivos:
        if a.patron == "N_sufijo":
            a.banderas.add("N_sufijo")
        if a.reg.vinculado:
            a.banderas.add("vinculado")
        if a.patron in ("N_sufijo", "rango", "numero_otro", "sin_numero"):
            a.cats.add(a.patron)

    # Carpetas.
    por_carpeta: dict[str, list[_Arch]] = defaultdict(list)
    for a in archivos:
        por_carpeta[a.reg.carpeta].append(a)
    homogeneas: Counter[str] = Counter()
    colectivas = 0
    histograma = Counter({"1-2": 0, "3-5": 0, "6-20": 0, ">20": 0})
    for ms in por_carpeta.values():
        histograma[_bucket(len(ms))] += 1
        for patron, n in Counter(m.patron for m in ms).items():
            if n >= p.homogeneidad * len(ms) - 1e-9:
                homogeneas[patron] += 1
        if sum(1 for m in ms if m.patron == "N_sufijo") >= p.min_colectiva:
            colectivas += 1

    pares = {f"{x}&{y}": sum(1 for a in archivos if x in a.banderas and y in a.banderas)
             for x, y in itertools.combinations(BANDERAS, 2)}
    individuales = {b: sum(1 for a in archivos if b in a.banderas) for b in BANDERAS}

    # Referencia y marco.
    ids_conocidos = {str(i).strip() for i in (conocidos or []) if str(i).strip()}
    por_id = {a.reg.id: a for a in archivos}
    encontrados = {i for i in ids_conocidos if i in por_id}
    no_encontrados = len(ids_conocidos) - len(encontrados)
    ctx_ref = {por_id[i].contexto for i in encontrados}
    arch_ref = sum(1 for a in archivos if a.contexto in ctx_ref and a.patron != "error_de_lectura")

    marco = None
    cupo: dict[str, int] = {}
    if con_marco:
        marco, cupo = _marco(archivos, ctx_ref, p, huella_poblacion(todos))

    poblacion = {"archivos_totales": len(todos), "ausentes": ausentes,
                 "archivos_analizados": len(archivos),
                 "ignorados": sum(1 for a in archivos if a.reg.ignorado),
                 "grupos": len(grupos), "carpetas": len(por_carpeta), "contextos": len(contextos)}
    resultados = {
        "denominadores": {
            "patrones_de_archivo": {"unidad": "archivos_analizados", "n": poblacion["archivos_analizados"]},
            "grupos": {"unidad": "grupos", "n": poblacion["grupos"]},
            "contexto": {"unidad": "contextos", "n": poblacion["contextos"]},
            "secuencias": {"unidad": "contextos", "n": poblacion["contextos"]},
            "carpetas": {"unidad": "carpetas", "n": poblacion["carpetas"]},
            "sufijo_vinculado": {"unidad": "archivos_analizados", "n": poblacion["archivos_analizados"]},
            "solapamientos": {"unidad": "archivos_analizados", "n": poblacion["archivos_analizados"]},
        },
        "patrones_de_archivo": {k: patrones.get(k, 0) for k in PATRONES},
        "grupos": {k: cuenta_g.get(k, 0) for k in
                   ("g_plano_y_sufijo", "g_sufijo_sin_plano", "g_letras_consecutivas", "g_hash_distinto")},
        "hash_desconocido_excluido": hash_desconocido,
        "contexto": {
            "contextos_sin_serie": len({a.contexto for a in sin_serie}),
            "archivos_sin_serie": len(sin_serie),
            "contextos_con_volumenes_mixtos": len(mixtos),
            "grupos_en_contextos_con_volumenes_mixtos": grupos_mixtos,
            "bases_con_varios_archivos": sum(1 for n in repetidos.values() if n >= 2),
        },
        "referencia": {"contextos_de_referencia_excluidos": len(ctx_ref),
                       "archivos_de_referencia_excluidos": arch_ref,
                       "conocidos_no_encontrados": no_encontrados, "cupo_incompleto": cupo},
        "secuencias": {"tramos_candidatos": tramos, "archivos_en_tramo_candidato": archivos_tramo,
                       "contextos_con_tramo": ctx_con_tramo},
        "carpetas": {"homogeneas_por_patron": dict(homogeneas), "candidatas_decision_colectiva": colectivas,
                     "histograma_tamano": dict(histograma)},
        "sufijo_vinculado": sum(1 for a in archivos if a.patron == "N_sufijo" and a.reg.vinculado),
        "solapamientos": {"pares": pares, "individuales": individuales,
                          "sin_ninguna_bandera": sum(1 for a in archivos if not a.banderas)},
    }
    completo = errores == 0 and no_encontrados == 0
    momento = ahora or datetime.now(UTC)
    informe = {
        "encabezado": {
            "herramienta": HERRAMIENTA, "version_algoritmo": VERSION_ALGORITMO,
            "huella_parser": huella_parser(), "huella_normalizador": huella_normalizador(),
            "huella_poblacion": huella_poblacion(todos), "sha_version": sha_version(build_sha),
            "poblacion": poblacion, "parametros": p.como_dict(),
        },
        "resultados": resultados,
        "huella_resultados": _sha(_canonico({"resultados": resultados, "parametros": p.como_dict()})),
        "meta": {"ejecutado_en": momento.isoformat(), "completo": completo},
    }
    return Resultado(informe, marco, completo)


# ── Marco de muestreo (seudonimizado) ───────────────────────────────────────────────────────────

def _marco(archivos: list[_Arch], ctx_ref: set[tuple[str, str]], p: Parametros,
           huella_pob: str) -> tuple[dict[str, Any], dict[str, int]]:
    semilla = "" if p.semilla is None else str(p.semilla)

    def orden(*partes: str) -> str:
        return _sha("\x1f".join((semilla, *partes)).encode("utf-8"))

    elegibles = [a for a in archivos
                 if a.patron != "error_de_lectura" and a.contexto[1] != "" and a.contexto not in ctx_ref]
    casos: dict[str, list[dict[str, str]]] = {}
    cupo: dict[str, int] = {}
    for cat in CATEGORIAS_MARCO:
        por_carpeta: dict[str, list[_Arch]] = defaultdict(list)
        for a in elegibles:
            if cat in a.cats:
                por_carpeta[clave_seudonima(a.reg.carpeta)].append(a)
        carpetas = sorted(por_carpeta, key=lambda c: orden("carpeta", cat, c))[:p.muestra]
        if len(por_carpeta) < p.muestra:
            cupo[cat] = len(por_carpeta)
        elegidos = []
        for c in carpetas:
            a = min(por_carpeta[c], key=lambda x: orden("candidato", cat, x.reg.id))
            elegidos.append({"id": a.reg.id, "carpeta": c,
                             "contexto": clave_seudonima(a.contexto[0] + "\x1f" + a.contexto[1])})
        casos[cat] = elegidos
    marco = {"naturaleza": "seudonimizado", "herramienta": HERRAMIENTA,
             "version_algoritmo": VERSION_ALGORITMO, "huella_poblacion": huella_pob,
             "parametros": p.como_dict(), "casos": casos, "cupo_incompleto": cupo}
    return marco, cupo
