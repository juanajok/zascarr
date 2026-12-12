# ruff: noqa: E501
"""CLI de BL-INT1 (piloto, solo lectura): cómo se podrían leer los nombres de una carpeta.

    zascarr-interpretar --banco banco.json     # nombres sintéticos de un fichero JSON
    zascarr-interpretar --carpeta RUTA         # lista los nombres, sin abrir ningún archivo

No existe `--aplicar`: no vincula, no mueve, no escribe. Lee el catálogo en una transacción de solo
lectura que termina en `ROLLBACK`. La salida son contadores: ni rutas, ni nombres, ni títulos.
Especificación: `docs/design/especificacion-BL-INT1.md`.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

from zascarr.core.interpretaciones import (
    TEXTO_ENTRADA,
    TEXTO_HUECO,
    TEXTO_PIE,
    TEXTOS,
    V,
    evaluar,
    huecos_de_carpeta,
    informe_agregado,
    interpretar,
)


def construir_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="zascarr-interpretar",
        description="Muestra, sin cambiar nada, cómo se podrían leer los nombres de una carpeta.")
    origen = p.add_mutually_exclusive_group(required=True)
    origen.add_argument("--banco", type=Path, help="JSON con filas {nombre, carpeta} sintéticas")
    origen.add_argument("--carpeta", type=Path, help="carpeta cuyos nombres se leen (sin abrirlos)")
    p.add_argument("--detalle", action="store_true",
                   help="una línea por archivo (ordinal alfabético y veredicto), sin nombres")
    return p


def lineas_de_detalle(veredictos) -> list[str]:
    """Una línea por archivo, sin nombre ni ruta: ordinal, veredicto, número leído y serie propuesta."""
    lineas = []
    for n, v in enumerate(veredictos, 1):
        serie = str(v.resultado.series_id)[:8] if v.resultado is not None and v.resultado.series_id else "-"
        lineas.append(f"{n:>3} {v.veredicto.value} tipo={v.interpretacion.tipo.value} "
                      f"numero={v.interpretacion.numero or '-'} serie={serie}")
    return lineas


# Resumen propio cuando el texto cortado en el primer «{» no se entiende (BL-INT3 R9).
RESUMENES = {V.EDICION_POR_CONFIRMAR: "La carpeta superior menciona una editorial. Falta confirmar la edición."}


def lineas_de_resumen(agg: dict[str, int]) -> list[str]:
    """Una línea por veredicto presente: el recuento y su resumen (por defecto, el texto cortado en el primer «{»)."""
    return [f"{agg[v.value]:>6}  {RESUMENES.get(v) or TEXTOS[v].split('{')[0].rstrip(' (:')}"
            for v in V if agg.get(v.value)]


def _nombres(args) -> dict[str, list[str]]:
    if args.banco:
        filas = json.loads(args.banco.read_text(encoding="utf-8"))
        por: dict[str, list[str]] = {}
        for f in filas:
            por.setdefault(f["carpeta"], []).append(f["nombre"])
        return por
    with os.scandir(args.carpeta) as it:
        return {str(args.carpeta): sorted(e.name for e in it if e.is_file())}


async def _ejecutar(args) -> int:
    from sqlalchemy import text

    from zascarr.core.matcher import SeriesMatcher
    from zascarr.database import async_session_factory

    carpetas = _nombres(args)
    total: list = []
    huecos: list[int] = []
    detalle: list[str] = []
    async with async_session_factory() as db:
        await db.execute(text("SET TRANSACTION READ ONLY"))
        matcher = SeriesMatcher(db)
        editoriales = frozenset(r[0] for r in (await db.execute(text("SELECT name FROM publishers"))))
        publishers = {str(r[0]): r[1] for r in (await db.execute(text(
            "SELECT s.id, p.name FROM series s JOIN publishers p ON p.id = s.publisher_id")))}
        for carpeta_n, (carpeta, nombres) in enumerate(carpetas.items(), 1):
            cache: dict = {}
            for n in nombres:  # `decide()` es asíncrono: se precalcula y `evaluar` sigue puro
                for i in interpretar(n, carpeta=carpeta, editoriales=editoriales)[:1]:
                    if i.tipo.value == "numerado":
                        triage = SimpleNamespace(path=Path(carpeta) / n, strong_candidate=False,
                                                 comic_info=None)
                        cache[(i.titulo, i.numero)] = await matcher.decide(
                            triage, extractor=lambda _f, i=i: (i.titulo, i.numero, i.anio))
            vs = evaluar(nombres, carpeta=carpeta, editoriales=editoriales,
                         decidir=lambda i, cache=cache: cache[(i.titulo, i.numero)],
                         publisher_de=lambda sid: publishers.get(str(sid)))
            total += vs
            detalle += [f"[{carpeta_n}]"] + lineas_de_detalle(vs) if args.detalle else []
            huecos += huecos_de_carpeta([v.interpretacion for v in vs])
        await db.rollback()
    print(TEXTO_ENTRADA)
    agg = informe_agregado(total)
    print(f"{agg['total']} nombres leídos.")
    for linea in lineas_de_resumen(agg):
        print(linea)
    for linea in detalle:
        print(linea)
    for n in huecos:
        print(TEXTO_HUECO.format(n=n))
    print(TEXTO_PIE)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = construir_parser().parse_args(argv)
    return asyncio.run(_ejecutar(args))


if __name__ == "__main__":
    sys.exit(main())
