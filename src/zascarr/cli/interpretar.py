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
    return p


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
    async with async_session_factory() as db:
        await db.execute(text("SET TRANSACTION READ ONLY"))
        matcher = SeriesMatcher(db)
        editoriales = frozenset(r[0] for r in (await db.execute(text("SELECT name FROM publishers"))))
        publishers = {str(r[0]): r[1] for r in (await db.execute(text(
            "SELECT s.id, p.name FROM series s JOIN publishers p ON p.id = s.publisher_id")))}
        for carpeta, nombres in carpetas.items():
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
            huecos += huecos_de_carpeta([v.interpretacion for v in vs])
        await db.rollback()
    print(TEXTO_ENTRADA)
    agg = informe_agregado(total)
    print(f"{agg['total']} nombres leídos.")
    for v in V:
        if agg.get(v.value):
            print(f"{agg[v.value]:>6}  {TEXTOS[v].split('{')[0].rstrip(' (:')}")
    for n in huecos:
        print(TEXTO_HUECO.format(n=n))
    print(TEXTO_PIE)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = construir_parser().parse_args(argv)
    return asyncio.run(_ejecutar(args))


if __name__ == "__main__":
    sys.exit(main())
