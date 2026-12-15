#!/usr/bin/env python3
# ruff: noqa: E501
"""BL-IA08b, E4-2: piloto de solo lectura de la numeración que publican Comic Vine y Tebeosfera.

Solicitud autorizada: `docs/design/solicitud-E4-2-piloto-BL-IA08b.md` (0 € de IA; sin BD ni biblioteca).
Solo se transmiten identificadores públicos (id de volumen, slug de colección): nunca nombres de archivo ni rutas.
Cada salto HTTP pasa por `_enviar`, donde se comprueba el TOPE (máximo 30) antes de enviar. Respeta los interruptores de Ajustes (ADR 0013).
No guarda la URL de la petición, claves ni cabeceras (el cuerpo crudo de la respuesta puede contener URL propias de la fuente).

    python e4_2_ia08b.py --objetivos objetivos.json --salida DIR [--tope 30]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cap_a_ia08 import (  # noqa: E402
    CODIGO_SIN_ACCION,
    CODIGO_TOPE,
    Limitador,
    Registro,
    TopeAlcanzado,
    escribir_privado,
    instalar,
    recargar_ajustes,
)

TOPE_PILOTO = 30                      # también el máximo: el PO autorizó 30 peticiones en total
_SLUG = re.compile(r"[a-z0-9][a-z0-9_.\-]{0,150}")
_EXTENSIONES = (".cbz", ".cbr", ".cb7", ".cbt", ".pdf", ".epub", ".zip", ".rar", ".7z", ".tar", ".mobi")
_FUENTES = ("comic_vine", "tebeosfera")
_NOMBRE_HTTP = {"comic_vine": "comicvine", "tebeosfera": "tebeosfera"}      # cómo las cuenta el limitador
__all__ = ["CODIGO_TOPE", "CODIGO_SIN_ACCION"]


def validar_objetivos(objetivos: Any) -> dict[str, list]:
    """Solo ids enteros positivos de Comic Vine y slugs de Tebeosfera; nada que parezca un archivo o una ruta."""
    if not isinstance(objetivos, dict) or not objetivos or set(objetivos) - set(_FUENTES):
        raise ValueError("objetivos: solo comic_vine y tebeosfera")
    limpio: dict[str, list] = {}
    for fuente, lista in objetivos.items():
        if not isinstance(lista, list) or not lista:
            raise ValueError(f"objetivos.{fuente}: lista vacía o inválida")
        for valor in lista:
            if fuente == "comic_vine":
                if isinstance(valor, bool) or not isinstance(valor, int) or valor <= 0:
                    raise ValueError("comic_vine: solo ids enteros positivos")
            elif not isinstance(valor, str) or not _SLUG.fullmatch(valor) or ".." in valor or valor.endswith(_EXTENSIONES):
                raise ValueError("tebeosfera: solo slugs públicos")
        if len(set(lista)) != len(lista):
            raise ValueError(f"objetivos.{fuente}: duplicados")
        limpio[fuente] = list(lista)
    return limpio


def peticiones_previstas(objetivos: dict[str, list]) -> int:
    """Dos por volumen de Comic Vine (detalle y lista de números) y una por colección de Tebeosfera."""
    return 2 * len(objetivos.get("comic_vine", [])) + len(objetivos.get("tebeosfera", []))


def comprobar_plan(objetivos: dict[str, list], tope: int) -> None:
    if tope > TOPE_PILOTO:
        raise ValueError(f"el tope máximo autorizado es {TOPE_PILOTO}")
    if peticiones_previstas(objetivos) > tope:
        raise ValueError(f"el plan ({peticiones_previstas(objetivos)}) supera el tope ({tope})")


async def ejecutar(objetivos: dict[str, list], salida: Path, tope: int = TOPE_PILOTO, *, volumen, coleccion,
                   activas: dict[str, bool] | None = None) -> int:
    objetivos = validar_objetivos(objetivos)
    comprobar_plan(objetivos, tope)
    if activas is not None and any(not activas.get(f, False) for f in objetivos):
        print("Hay una fuente pedida apagada en Ajustes: no se envía nada.", file=sys.stderr)
        return CODIGO_SIN_ACCION
    import os
    salida.mkdir(mode=0o700, parents=True, exist_ok=False)     # una carpeta nueva; nunca se reutiliza ni se cambian sus permisos
    os.chmod(salida, 0o700)
    limitador, registro = Limitador(tope, gcd_hora=25), Registro()
    restaurar = instalar(limitador, registro)
    resultado: dict[str, Any] = {"version": 1, "tope": tope, "objetivos": [], "parada": None}
    ruta = salida / "e4-2.json"
    codigo = 0
    fuente, clave = "", None
    try:
        for fuente in _FUENTES:
            for clave in objetivos.get(fuente, []):
                registro.actual = []
                antes = limitador.por_fuente.get(_NOMBRE_HTTP[fuente], 0)
                try:
                    datos = await (volumen(clave) if fuente == "comic_vine" else coleccion(clave))
                    vacio = isinstance(datos, dict) and not any(datos.get(k) for k in ("volumen", "coleccion"))
                    estado = "sin_datos" if vacio else "ok"        # una ficha ausente (404, HTML sin ficha) no es «ok»
                    if vacio and any((r.get("codigo") or 0) >= 400 and r.get("codigo") != 404 for r in registro.actual):
                        estado = "error_http"                       # un fallo HTTP no es una ficha ausente
                except TopeAlcanzado:
                    raise
                except Exception as exc:                          # un fallo de una petición no detiene las demás
                    datos, estado = None, "error"
                    registro.actual.append({"codigo": None, "cuerpo": type(exc).__name__})
                resultado["objetivos"].append({"fuente": fuente, "objetivo": clave, "estado": estado,
                                               "saltos": limitador.por_fuente.get(_NOMBRE_HTTP[fuente], 0) - antes,
                                               "parseado": datos, "respuestas": registro.actual})
                registro.actual = None
                escribir_privado(ruta, resultado)
    except TopeAlcanzado as tope_alcanzado:
        resultado["parada"] = tope_alcanzado.motivo
        codigo = CODIGO_TOPE
        if registro.actual is not None:
            resultado["objetivos"].append({"fuente": fuente, "objetivo": clave, "estado": "cortada_por_tope",
                                           "saltos": 0, "parseado": None, "respuestas": registro.actual})
    finally:
        restaurar()
        resultado["saltos"] = {"total": limitador.total, **limitador.por_fuente}
        escribir_privado(ruta, resultado)
    print(f"E4-2 total={limitador.total} por_fuente={limitador.por_fuente} parada={resultado['parada']}")
    return codigo


async def _real(objetivos: dict[str, list], salida: Path, tope: int) -> int:
    from zascarr.services.comic_vine import ComicVineClient
    from zascarr.services.tebeosfera import TebeosferaClient

    activas = await recargar_ajustes()
    print("FUENTES_ACTIVAS", activas)
    if any(not activas.get(f, False) for f in objetivos):
        print("Hay una fuente pedida apagada en Ajustes: no se envía nada.", file=sys.stderr)
        return CODIGO_SIN_ACCION
    async with ComicVineClient() as cv, TebeosferaClient() as teb:
        async def volumen(vid: int) -> dict[str, Any]:
            detalle = await cv.get_volume(vid)
            lista = await cv._get("/issues/", {"filter": f"volume:{int(vid)}", "field_list": "id,issue_number",
                                               "sort": "issue_number:asc", "limit": 100})
            return {"volumen": None if detalle is None else {
                        "cantidad": detalle.count_of_issues, "primero": detalle.first_issue, "ultimo": detalle.last_issue},
                    "lista_total": lista.get("number_of_total_results"),
                    "lista_numeros": [i.get("issue_number") for i in (lista.get("results") or [])]}

        async def coleccion(slug: str) -> dict[str, Any]:
            c = await teb.get_collection(slug)
            return {"coleccion": None if c is None else {
                "numeracion_inicio": c.numeracion_inicio, "numeracion_fin": c.numeracion_fin,
                "numeracion_texto": c.numeracion_texto, "anio": c.anio, "anio_fin": c.anio_fin}}

        return await ejecutar(objetivos, salida, tope, volumen=volumen, coleccion=coleccion)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--objetivos", required=True, type=Path)
    p.add_argument("--salida", required=True, type=Path)
    p.add_argument("--tope", type=int, default=TOPE_PILOTO)
    a = p.parse_args(argv)
    try:
        objetivos = validar_objetivos(json.loads(a.objetivos.read_text(encoding="utf-8")))
        comprobar_plan(objetivos, a.tope)
    except (ValueError, OSError) as exc:
        print(f"objetivos no válidos: {exc}", file=sys.stderr)
        return CODIGO_SIN_ACCION
    return asyncio.run(_real(objetivos, a.salida, a.tope))


if __name__ == "__main__":
    raise SystemExit(main())
