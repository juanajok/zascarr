#!/usr/bin/env python3
# ruff: noqa: E501
"""BL-IA07: el banco sintético de regresión del agente y su ejecutor (E-A).

Especificación: `docs/design/especificacion-BL-IA07.md` §5.1. Casos INVENTADOS (sin datos de la
biblioteca) contra el proveedor real y fuentes simuladas. Para cada entrada recorre, una tras otra,
todas las variantes del mensaje de sistema, con el mismo recorte, y puntúa contra la respuesta
esperada fijada en el banco. Un único tope de ejecución en euros; al alcanzarlo guarda lo hecho
y marca la ejecución incompleta. El resultado es local: no entra en el repositorio.

    python scripts/medicion/banco_ia07.py --banco scripts/medicion/banco_ia07.json \\
        --prompts 4,5a,5b --tope-eur 1.80 --salida banco-resultado.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import replace
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

#: Las fuentes simuladas del banco: las que usan las fichas inventadas.
FUENTES_BANCO: tuple[str, ...] = ("comic_vine", "gcd")
TAREAS = ("elegir_edicion", "encontrar_edicion", "identificar_numero")
CODIGO_SIN_ACCION = 64
CODIGO_NO_DISPONIBLE = 69
CODIGO_PARADA = 75


class BancoNoValidoError(ValueError):
    """El banco no tiene el formato de la especificación (§5.1)."""


# ── Carga y validación ──────────────────────────────────────────────────────────────────────────

def _claves_posibles(entrada: Mapping[str, Any]) -> set[str]:
    return ({str(c["edicion"]) for c in entrada.get("catalogo") or ()}
            | {f"{f['fuente']}:{f['id']}" for f in entrada.get("fichas") or ()})


def _validar_entrada(entrada: Mapping[str, Any]) -> None:
    if not entrada.get("caso") or entrada.get("tarea") not in TAREAS:
        raise BancoNoValidoError("Entrada sin identificador o con una tarea desconocida.")
    esperada = entrada.get("esperada")
    if not isinstance(esperada, Mapping) or esperada.get("tipo") not in ("propuesta", "abstencion"):
        raise BancoNoValidoError("Entrada sin respuesta esperada válida.")
    if esperada["tipo"] == "propuesta":
        edicion = esperada.get("edicion")
        aceptables = edicion if isinstance(edicion, list) else [edicion]
        if not aceptables or not set(aceptables) <= _claves_posibles(entrada):
            raise BancoNoValidoError("La edición esperada no está entre las de la entrada.")


def cargar_banco(ruta: str | Path) -> dict[str, Any]:
    """Lee y valida el banco. Sin llamar a nadie."""
    try:
        banco = json.loads(Path(ruta).read_text("utf-8"))
    except (OSError, ValueError) as e:
        raise BancoNoValidoError("No se puede leer el banco.") from e
    pares = banco.get("pares") if isinstance(banco, dict) else None
    if not isinstance(pares, list) or not pares:
        raise BancoNoValidoError("El banco no tiene pares.")
    vistos: set[str] = set()
    for p in pares:
        if p.get("tipo") not in ("cambia", "conserva") or not p.get("par"):
            raise BancoNoValidoError("Par sin tipo válido.")
        if not isinstance(p.get("entradas"), list) or len(p["entradas"]) != 2:
            raise BancoNoValidoError("Cada par tiene exactamente dos entradas.")
        for e in p["entradas"]:
            _validar_entrada(e)
            if e["caso"] in vistos:
                raise BancoNoValidoError("Identificador de caso repetido.")
            vistos.add(e["caso"])
    return banco


# ── Entrada, fuentes simuladas y puntuación ─────────────────────────────────────────────────────

def entrada_de(caso: Mapping[str, Any]):
    """La `EntradaInvestigacion` de un caso del banco, por la misma vía que la foto de G0-b."""
    from zascarr.services.ia_mensaje import entrada_desde_foto

    foto = {"nombre": caso["nombre"], "carpeta": None, "titulo": caso.get("titulo"),
            "numero_nombre": caso.get("numero"), "anio": caso.get("anio"),
            "volumen": caso.get("volumen"), "catalogo": caso.get("catalogo") or []}
    return entrada_desde_foto(foto, caso["tarea"])


def fuente_simulada(caso: Mapping[str, Any]) -> Callable[[str, str], Awaitable[tuple[str, list[Any]]]]:
    """`buscar(fuente, texto)` sin red: las fichas del caso de esa fuente, sea cual sea el texto."""
    from zascarr.services.ia_mensaje import Ficha

    por_fuente: dict[str, list[Ficha]] = {}
    for f in caso.get("fichas") or ():
        por_fuente.setdefault(f["fuente"], []).append(Ficha(
            fuente=f["fuente"], external_id=str(f["id"]), titulo=f.get("titulo"),
            anio_inicio=f.get("anio_inicio"), anio_fin=f.get("anio_fin"), editorial=f.get("editorial"),
            volumen=f.get("volumen"), numeros_declarados=f.get("numeros_declarados"),
            pais=f.get("pais"), idioma=f.get("idioma"), tipo=f.get("tipo")))

    async def buscar(fuente: str, texto: str) -> tuple[str, list[Ficha]]:
        fichas = list(por_fuente.get(fuente, ()))
        return ("ok", fichas) if fichas else ("sin_resultados", [])

    return buscar


def puntuar(caso: Mapping[str, Any], resultado: Any) -> bool:
    """¿Coincide el resultado con la respuesta esperada del banco? (§5.1)."""
    esperada = caso["esperada"]
    if esperada["tipo"] == "abstencion":
        return resultado.estado == "abstencion"
    edicion = esperada["edicion"]
    aceptables = edicion if isinstance(edicion, list) else [edicion]
    return (resultado.estado == "propuesta" and resultado.edicion in aceptables
            and (resultado.numero or None) == (esperada.get("numero") or None))


# ── Ejecución ───────────────────────────────────────────────────────────────────────────────────

async def evaluar_banco(banco: Mapping[str, Any], *, versiones: Sequence[str], tope_eur: Decimal,
                        crear_contexto: Callable[[], Any],
                        recargar_ajustes: Callable[[], Awaitable[None]],
                        version_recorte: str | None = "5a") -> dict[str, Any]:
    """Recorre el banco: por entrada y, dentro de cada una, por variante, con el mismo recorte.

    Para con `tope_ejecucion` (o con el motivo de parada de `investigar`), guarda lo hecho y marca
    la ejecución incompleta. Una versión desconocida falla antes de llamar a nadie."""
    import g0b

    from zascarr.services import investigar_pendiente as ip
    from zascarr.services.ia_mensaje import VERSIONES_PROMPT

    for v in (*versiones, version_recorte):
        if v is not None and v not in VERSIONES_PROMPT:
            raise ValueError("Versión del mensaje de sistema desconocida.")
    tope = g0b.LibroConTope(tope_eur)
    entradas: dict[str, dict[str, Any]] = {}
    parada: str | None = None
    gasto = Decimal("0")
    try:
        for p in banco["pares"]:
            for caso in p["entradas"]:
                por_version: dict[str, Any] = {}
                for version in versiones:
                    await recargar_ajustes()
                    contexto = crear_contexto()
                    contexto.buscar, contexto.fuentes = fuente_simulada(caso), FUENTES_BANCO
                    contexto.version_prompt, contexto.version_recorte = version, version_recorte
                    tope.libro = contexto.libro
                    resultado = await ip.investigar(entrada_de(caso),
                                                    contexto=replace(contexto, libro=tope))
                    if tope.tope_superado:
                        raise g0b.ParadaEvaluacionError("tope_ejecucion")
                    if resultado.motivo in g0b._MOTIVOS_DE_PARADA:
                        raise g0b.ParadaEvaluacionError(resultado.motivo)
                    if tope.excedida:
                        raise g0b.ParadaEvaluacionError("excedida")
                    gasto += resultado.coste_reservado
                    por_version[version] = {
                        "acierto": puntuar(caso, resultado), "estado": resultado.estado,
                        "motivo": resultado.motivo, "llamadas": resultado.llamadas,
                        "coste_reservado": str(resultado.coste_reservado),
                        "edicion": resultado.edicion, "numero": resultado.numero,
                        "explicacion": resultado.texto_modelo,
                        "consultas_modelo": [c.texto for c in resultado.consultas
                                             if c.origen == "modelo"],
                        "diagnostico": [dict(d) for d in resultado.diagnostico]}
                entradas[caso["caso"]] = por_version
    except g0b.ParadaEvaluacionError as e:
        parada = e.motivo
        # La entrada a medias no se publica: solo se comparan casos que todas las variantes hicieron.
    return _resumen(banco, versiones, version_recorte, entradas, parada, gasto)


def _resumen(banco: Mapping[str, Any], versiones: Sequence[str], version_recorte: str | None,
             entradas: dict[str, dict[str, Any]], parada: str | None, gasto: Decimal) -> dict[str, Any]:
    import g0b

    pares: dict[str, dict[str, bool]] = {}
    for p in banco["pares"]:
        a, b = (e["caso"] for e in p["entradas"])
        if a in entradas and b in entradas:
            pares[p["par"]] = {v: entradas[a][v]["acierto"] and entradas[b][v]["acierto"]
                               for v in versiones}
    variantes: dict[str, Any] = {}
    for v in versiones:
        casos = [{"caso": c, **por_v[v]} for c, por_v in entradas.items()]
        aciertos = sum(1 for c in casos if c["acierto"])
        variantes[v] = {"aciertos_entradas": aciertos,
                        "aciertos_pares": sum(1 for par in pares.values() if par[v]),
                        "medidas": g0b.medidas_prompt(casos, aciertos=aciertos)}
    por_version = {v: [{"caso": c, **por_v[v]} for c, por_v in entradas.items()] for v in versiones}
    ok, no = g0b.comparables(por_version)
    return {"version": 1, "versiones": list(versiones), "version_recorte": version_recorte,
            "incompleto": parada is not None, "parada": parada, "entradas": entradas, "pares": pares,
            "variantes": variantes, "comparables": sorted(ok), "no_comparables": sorted(no),
            "gasto": str(gasto)}


# ── Explicaciones para la anotación M1 ──────────────────────────────────────────────────────────

COLUMNAS_EXPLICACIONES = ("caso", "variante", "acierto", "edicion", "numero", "explicacion",
                          "respaldada")


def filas_explicaciones(resultado: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Una fila por entrada y variante, con `respaldada` vacía: la rellena una persona (BL-IA07 M1)."""
    filas = []
    for caso, por_version in resultado["entradas"].items():
        for version, x in por_version.items():
            filas.append({"caso": caso, "variante": version, "acierto": x["acierto"],
                          "edicion": x.get("edicion") or "", "numero": x.get("numero") or "",
                          "explicacion": x.get("explicacion") or "", "respaldada": ""})
    return filas


def escribir_explicaciones(resultado: Mapping[str, Any], ruta: str | Path) -> None:
    """El CSV de anotación (permisos 600). Son casos inventados, pero la salida sigue siendo local."""
    import csv

    destino = Path(ruta)
    with destino.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS_EXPLICACIONES)
        w.writeheader()
        w.writerows(filas_explicaciones(resultado))
    os.chmod(destino, 0o600)


# ── Orden ───────────────────────────────────────────────────────────────────────────────────────

def _analizador() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--banco", required=True)
    p.add_argument("--prompts", default="4,5a,5b", help="versiones, separadas por comas")
    p.add_argument("--recorte-como", default="5a")
    p.add_argument("--tope-eur", help="gasto máximo de la ejecución (obligatorio)")
    p.add_argument("--salida", required=True)
    p.add_argument("--explicaciones", help="CSV para anotar si cada explicación está respaldada (M1)")
    return p


def _tope(valor: str | None) -> Decimal | None:
    from zascarr.services.ia_ajustes import TOPE_EUR

    try:
        tope = Decimal(valor) if valor else None
    except InvalidOperation:
        return None
    if tope is None or not tope.is_finite() or tope <= 0 or tope > TOPE_EUR:
        return None
    return tope


def main(argv: list[str] | None = None) -> int:
    import asyncio

    import structlog

    args = _analizador().parse_args(argv)
    from zascarr.services.ia_mensaje import VERSIONES_PROMPT

    versiones = [v.strip() for v in args.prompts.split(",") if v.strip()]
    if not versiones or any(v not in VERSIONES_PROMPT for v in versiones):
        print("Versiones desconocidas: usa 4, 5a o 5b.", file=sys.stderr)
        return CODIGO_SIN_ACCION
    tope = _tope(args.tope_eur)
    if tope is None:
        print("Hace falta --tope-eur: un importe mayor que 0 y dentro del máximo de Ajustes.",
              file=sys.stderr)
        return CODIGO_SIN_ACCION
    structlog.configure(logger_factory=structlog.PrintLoggerFactory(file=sys.stderr))
    return asyncio.run(_ejecutar(args, versiones, tope))


async def _ejecutar(args: argparse.Namespace, versiones: list[str], tope: Decimal) -> int:
    import g0b
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from zascarr.services import investigar_pendiente as ip
    from zascarr.services.ia_ajustes import ia_configurada

    banco = cargar_banco(args.banco)
    url = g0b._url_de_la_base()
    await g0b._recargar_ajustes(url)
    ajustes = g0b._ajustes_de_la_instalacion()
    if not getattr(ajustes, "ia_enabled", False) or not ia_configurada(ajustes):
        print("La IA no está activada o le falta configuración en Ajustes.", file=sys.stderr)
        return CODIGO_NO_DISPONIBLE
    motor = create_async_engine(url, poolclass=NullPool, connect_args={"timeout": 10})
    fabrica = async_sessionmaker(motor, expire_on_commit=False)
    try:
        resultado = await evaluar_banco(
            banco, versiones=versiones, tope_eur=tope, version_recorte=args.recorte_como,
            crear_contexto=lambda: ip.contexto_produccion(fabrica, url),
            recargar_ajustes=lambda: g0b._recargar_ajustes(url))
    finally:
        await motor.dispose()
    destino = Path(args.salida)
    destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=1, sort_keys=True), "utf-8")
    os.chmod(destino, 0o600)
    if args.explicaciones:
        escribir_explicaciones(resultado, args.explicaciones)
    return CODIGO_PARADA if resultado["incompleto"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
