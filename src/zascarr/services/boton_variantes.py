"""BL-IA02: botón con variantes (búsqueda determinista mejorada, sin IA).

Contrato: `docs/design/especificacion-BL-IA02.md` §4.1. Es la referencia de G0-b frente al agente y
podría convertirse en un botón real de «Por revisar» si G0-b lo justifica. No toca la base de datos
ni la red por sí mismo: recibe los datos y la función de búsqueda (`buscar_en`), que en la app es
`DiscoveryService.buscar_en` con su cortesía.

Regla común: **solo propone si queda exactamente una opción**; ante dos o más, se abstiene.
"""
from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from zascarr.core.matcher import normalize_title

#: `buscar_en(fuente, texto)` → (estado, [(edicion, titulo, anio), …]).
BuscarEn = Callable[[str, str], Awaitable[tuple[str, list[tuple[str, str, int | None]]]]]

_ANIO_EN_PARENTESIS = re.compile(r"\(\s*(?:19|20)\d{2}[^)]*\)")
_VOLUMEN = re.compile(r"\b(?:vol(?:umen|ume)?|v|tomo)\.?\s*\d+\b", re.IGNORECASE)
_SUBTITULO = re.compile(r"\s+-\s+|:")
_NUMERO_MARCADO = re.compile(r"(?:#|n[ºo°]\.?\s*|num(?:ero|\.)?\s*|tomo\s*|vol\.?\s*)(\d+)",
                             re.IGNORECASE)
_NUMERO_SUELTO = re.compile(r"(?<![\w.])(\d+)(?![\w])")
_EXTENSION = re.compile(r"\.(?:cbz|cbr|cb7|pdf|epub)$", re.IGNORECASE)


@dataclass(frozen=True)
class Consulta:
    variante: str
    fuente: str
    texto: str
    estado: str
    resultados: int
    coincidencias: tuple[str, ...] = ()


# ── Elegir edición entre candidatos ─────────────────────────────────────────────────────────────

def _compatible(candidato: Mapping[str, Any], pistas: Mapping[str, Any]) -> bool:
    anio, anio_c = pistas.get("anio"), candidato.get("anio")
    if anio is not None and anio_c is not None and abs(int(anio) - int(anio_c)) > 1:
        return False
    vol, vol_c = pistas.get("volumen"), candidato.get("volumen")
    if vol is not None and vol_c is not None and int(vol) != int(vol_c):
        return False
    ed, ed_c = pistas.get("editorial"), candidato.get("editorial")
    if ed and ed_c:
        a, b = str(ed).casefold().strip(), str(ed_c).casefold().strip()
        if a not in b and b not in a:
            return False
    return True


def ediciones_compatibles(candidatos: Sequence[Mapping[str, Any]],
                          pistas: Mapping[str, Any]) -> list[str]:
    """Las ediciones (sin repetir) compatibles con las pistas del nombre y la carpeta."""
    return sorted({c["edicion"] for c in candidatos if _compatible(c, pistas)})


def elegir_edicion(candidatos: Sequence[Mapping[str, Any]],
                   pistas: Mapping[str, Any]) -> str | None:
    """La única edición compatible con las pistas del nombre y la carpeta; si no, `None`."""
    compatibles = ediciones_compatibles(candidatos, pistas)
    return compatibles[0] if len(compatibles) == 1 else None


# ── Encontrar edición en las fuentes ────────────────────────────────────────────────────────────

def _variantes(titulo: str, carpeta: str | None) -> list[tuple[str, str]]:
    literal = (titulo or "").strip()
    sin_anio = _ANIO_EN_PARENTESIS.sub("", literal)
    sin_anio_vol = re.sub(r"\s+", " ", _VOLUMEN.sub("", sin_anio)).strip(" -_.")
    candidatas = [
        ("literal", literal),
        ("normalizado", normalize_title(literal)),
        ("sin_subtitulo", _SUBTITULO.split(literal, maxsplit=1)[0].strip()),
        ("sin_anio_ni_volumen", sin_anio_vol),
        ("carpeta", (carpeta or "").strip()),
    ]
    vistas: set[str] = set()
    salida = []
    for nombre, texto in candidatas:
        clave = texto.casefold().strip()
        if not clave or clave in vistas:
            continue
        vistas.add(clave)
        salida.append((nombre, texto))
    return salida


def variantes(titulo: str, carpeta: str | None) -> list[tuple[str, str]]:
    """Las variantes de búsqueda del botón, en orden y sin repetir (también para listar fichas)."""
    return _variantes(titulo, carpeta)


def _coincide(titulo: str, anio: int | None, otro_titulo: str, otro_anio: int | None) -> bool:
    norma = normalize_title(titulo or "")
    if not norma or norma != normalize_title(otro_titulo or ""):
        return False
    return anio is None or otro_anio is None or abs(anio - otro_anio) <= 1


async def encontrar_edicion(titulo: str, anio: int | None, carpeta: str | None,
                            fuentes: Sequence[str], buscar_en: BuscarEn, presupuesto: int = 6,
                            ) -> tuple[str | None, list[Consulta]]:
    """Variantes en orden; cada una en TODAS las fuentes del presupuesto antes de decidir."""
    consultas: list[Consulta] = []
    ediciones: set[str] = set()
    for variante, texto in _variantes(titulo, carpeta):
        for fuente in fuentes:
            if len(consultas) >= presupuesto:
                break
            try:
                estado, resultados = await buscar_en(fuente, texto)
            except Exception:  # noqa: BLE001 — una fuente rota cuenta como no consultada
                estado, resultados = "fallo_transitorio", []
            exactas = tuple(sorted({ed for ed, t, a in resultados if _coincide(texto, anio, t, a)}))
            consultas.append(Consulta(variante, fuente, texto, estado, len(resultados), exactas))
            ediciones.update(exactas)
        if len(ediciones) == 1:
            return next(iter(ediciones)), consultas
        if len(ediciones) > 1 or len(consultas) >= presupuesto:
            return None, consultas
    return None, consultas


# ── Identificar el número ───────────────────────────────────────────────────────────────────────

def _norma_numero(numero: str) -> str:
    return numero.strip().lstrip("0") or "0"


def extraer_numeros(nombre: str) -> list[str]:
    """Números del nombre: primero los marcados (#, nº, tomo, vol.), después los sueltos."""
    base = _EXTENSION.sub("", nombre or "")
    vistos: list[str] = []
    for patron in (_NUMERO_MARCADO, _NUMERO_SUELTO):
        for m in patron.finditer(base):
            n = _norma_numero(m.group(1))
            if n not in vistos:
                vistos.append(n)
    return vistos


def identificar_numero(candidatos_numero: Sequence[str],
                       numeros_de_la_edicion: set[str] | frozenset[str]) -> str | None:
    """El único candidato que existe en la edición; con cero o varios, `None` (por confirmar)."""
    existentes = {_norma_numero(n) for n in numeros_de_la_edicion}
    validos = {_norma_numero(n) for n in candidatos_numero} & existentes
    return validos.pop() if len(validos) == 1 else None


ESTADOS_CON_RESPUESTA = ("ok", "sin_resultados")


def motivo_abstencion(consultas: Sequence[Consulta]) -> str | None:
    """Por qué no hubo una única edición (§6.2); `None` si la hubo.

    `fichas_de_varias_fuentes`: fichas compatibles de fuentes distintas, cuya equivalencia el botón
    no puede verificar (podrían ser la misma edición)."""
    ediciones = {e for c in consultas for e in c.coincidencias}
    if len(ediciones) == 1:
        return None
    if len(ediciones) > 1:
        fuentes = {c.fuente for c in consultas if c.coincidencias}
        return "fichas_de_varias_fuentes" if len(fuentes) > 1 else "varias_ediciones"
    if consultas and all(c.estado not in ESTADOS_CON_RESPUESTA for c in consultas):
        return "fuentes_sin_respuesta"
    return "sin_resultados"
