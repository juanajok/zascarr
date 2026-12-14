"""BL-PARC0A — Inventario 0A del «contenido parcial» (herramienta de OPERADOR).

Cuenta patrones de nombre sobre una instantánea del catálogo y entrega un informe ANONIMIZADO
(solo agregados) y, si se pide, un marco de muestreo SEUDONIMIZADO para 0B (permisos 0600).
Solo lectura estricta: una transacción `REPEATABLE READ, READ ONLY` que termina en ROLLBACK; no
escribe en la base ni en la biblioteca y no abre ningún archivo de ella. Lo único que escribe son
`--salida` y `--marco`, fuera del repositorio. Contrato: `docs/design/especificacion-BL-PARC0A.md`.

Ejecutarla sobre datos reales exige autorización aparte del PO.

Uso: PYTHONPATH=src python scripts/medicion/contenido_parcial_0a.py --salida RUTA.json [--marco RUTA]
     [--conocidos RUTA] [--semilla N] [--muestra 10] [--min-tramo 6] [--homogeneidad 0.8]
     [--min-colectiva 3]

Códigos de salida: 0 completo · 1 error de base de datos · 2 informe incompleto · 64 uso incorrecto.
"""
# ruff: noqa: E402, E501
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from zascarr.core.inventario_parcial import Parametros, Registro, inventariar

RAIZ_REPO = Path(__file__).resolve().parents[2]

SENTENCIA_TRANSACCION = "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
CONSULTA = (
    "SELECT f.id::text, f.file_path, f.file_name, f.sha256_hash, (i.id IS NOT NULL), "
    "f.review_dismissed, f.is_missing FROM files f LEFT JOIN issues i ON i.id = f.issue_id")


async def leer_con(conexion: Any) -> list[Registro]:
    """Lee los registros con una conexión ya abierta: SET TRANSACTION primero, ROLLBACK al final."""
    from sqlalchemy import text

    try:
        await conexion.execute(text(SENTENCIA_TRANSACCION))
        filas = (await conexion.execute(text(CONSULTA))).all()
    finally:
        await conexion.rollback()
    return [Registro(id=str(f[0]), file_path=f[1], file_name=f[2], sha256=f[3],
                     vinculado=bool(f[4]), ignorado=bool(f[5]), ausente=bool(f[6])) for f in filas]


async def leer_registros(url: Any) -> list[Registro]:
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    motor = create_async_engine(url, poolclass=NullPool, connect_args={"timeout": 10})
    try:
        async with motor.connect() as conexion:
            return await leer_con(conexion)
    finally:
        await motor.dispose()


def _dentro_del_repo(ruta: Path) -> bool:
    destino = ruta.resolve()
    return destino == RAIZ_REPO or RAIZ_REPO in destino.parents


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--salida", required=True, help="fichero JSON del informe (fuera del repo, no existente)")
    ap.add_argument("--marco", help="fichero JSON del marco de muestreo (seudonimizado, 0600)")
    ap.add_argument("--conocidos", help="ids de archivo de los casos de referencia, uno por línea")
    ap.add_argument("--semilla", type=int)
    ap.add_argument("--muestra", type=int, default=10)
    ap.add_argument("--min-tramo", type=int, default=6)
    ap.add_argument("--homogeneidad", type=float, default=0.80)
    ap.add_argument("--min-colectiva", type=int, default=3)
    ap.add_argument("--url", help="URL de la BD (por defecto, la que usa la aplicación)")
    return ap


def _escribir(ruta: Path, datos: dict[str, Any], modo: int) -> None:
    """Crea el fichero sin sobrescribir y con el permiso pedido desde el primer instante."""
    contenido = json.dumps(datos, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
    fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL, modo)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(contenido)


def main(argv: list[str] | None = None, *,
         leer: Callable[[str], Awaitable[list[Registro]]] = leer_registros) -> int:
    try:
        args = _parser().parse_args(argv)
    except SystemExit:
        return 64
    p = Parametros(min_tramo=args.min_tramo, homogeneidad=args.homogeneidad,
                   min_colectiva=args.min_colectiva, semilla=args.semilla, muestra=args.muestra)
    try:
        p.validar()
    except ValueError:
        print("Parámetros inválidos.", file=sys.stderr)
        return 64
    salida = Path(args.salida)
    marco = Path(args.marco) if args.marco else None
    for destino in (salida, marco):
        if destino is None:
            continue
        if _dentro_del_repo(destino):
            print("La salida no puede estar dentro del repositorio.", file=sys.stderr)
            return 64
        if destino.exists() or not destino.parent.is_dir():
            print("La ruta de salida ya existe o su carpeta no existe.", file=sys.stderr)
            return 64
    if marco is not None and marco.resolve() == salida.resolve():
        return 64
    conocidos: list[str] | None = None
    if args.conocidos:
        try:
            conocidos = Path(args.conocidos).read_text(encoding="utf-8").split()
        except OSError:
            print("No se puede leer el fichero de conocidos.", file=sys.stderr)
            return 64

    from zascarr.config import get_settings
    from zascarr.utils.credenciales import problema_de_credenciales, resolver_url_bd
    ajustes = get_settings()
    url = args.url or resolver_url_bd(ajustes.database_url)
    if not args.url and problema_de_credenciales(url) is not None:
        print("No se pudo leer la base de datos.", file=sys.stderr)
        return 1
    try:
        registros = asyncio.run(leer(url))
    except Exception:  # noqa: BLE001 — el mensaje no lleva ruta ni credencial
        print("No se pudo leer la base de datos.", file=sys.stderr)
        return 1

    r = inventariar(registros, p, conocidos=conocidos, con_marco=marco is not None,
                    build_sha=ajustes.build_sha)
    _escribir(salida, r.informe, 0o644)
    if marco is not None and r.marco is not None:
        _escribir(marco, r.marco, 0o600)
    if not r.completo:
        print("Informe INCOMPLETO: hay archivos ilegibles o conocidos que no se encuentran.",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
