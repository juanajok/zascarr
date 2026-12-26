"""CLI de operador de BL-IA01c: reclasificar los pendientes con el emparejador actual.

    zascarr-reclasificar --simular    # cuenta, no escribe
    zascarr-reclasificar --aplicar    # refresca las sugerencias (nunca vincula)
    zascarr-reclasificar --deshacer   # vuelve atrás lo que nadie ha cambiado después

Con `--ocultos` (BL-MATCH3) mira los pendientes que no están en «Por revisar» porque ya tienen una
serie sugerida, y pasa a la cola solo aquellos cuya serie empezó después del año de su carpeta.

Sin opción solo muestra la ayuda. La salida no lleva rutas, nombres ni títulos; los avisos del
registro van por stderr.
"""
from __future__ import annotations

import argparse
import asyncio
import sys

from zascarr.services import reclasificar_pendientes as rp

CODIGO_SIN_ACCION = 64

_RESULTADOS = {
    "sugerencia_nueva": "con sugerencia nueva",
    "sugerencia_igual": "con la misma sugerencia",
    "sin_sugerencia": "sin sugerencia",
}
_RESULTADOS_DE_OCULTOS = {
    rp.INCOMPATIBLE: "pasan a «Por revisar» porque la serie empezó después",
}
_OMITIDOS = {
    "omitido:comicinfo": "su decisión vino del ComicInfo",
    "omitido:sin_cambios_de_version": "ya revisados con esta versión",
    "omitido:cambio_durante": "cambiaron mientras se revisaban",
    "omitido:ya_no_pendiente": "ya no están pendientes",
    "omitido:cambio_posterior": "cambiaron después de revisarlos",
    "omitido:sin_marca": "no tenían nada que deshacer",
    rp.COMPATIBLE: "el año no contradice su serie",
}


def _fabrica():
    from zascarr.database import async_session_factory

    return async_session_factory


def _version() -> str:
    from zascarr.config import get_settings

    return get_settings().build_sha.strip() or "desconocida"


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="zascarr-reclasificar",
        description=("Vuelve a pedir al emparejador de hoy una sugerencia para cada pendiente de "
                     "«Por revisar». No vincula, no mueve, no renombra ni borra nada."))
    accion = p.add_mutually_exclusive_group()
    accion.add_argument("--simular", action="store_true",
                        help="cuenta lo que cambiaría, sin escribir")
    accion.add_argument("--aplicar", action="store_true", help="refresca las sugerencias guardadas")
    accion.add_argument("--deshacer", action="store_true",
                        help="restaura lo anterior donde nada cambió desde entonces")
    p.add_argument("--ocultos", action="store_true",
                   help="con --simular, --aplicar o --deshacer: los pendientes con serie sugerida que "
                        "no están en «Por revisar», solo si la serie empezó después")
    p.add_argument("--lote", type=int, default=50, help="archivos por transacción (50)")
    return p


def _informe(resumen: rp.Resumen, *, deshacer: bool, simular: bool, ocultos: bool) -> str:
    lineas = []
    if deshacer:
        lineas.append(f"Pendientes restaurados: {resumen.restaurados}")
    else:
        titulo = "Simulación (no se ha escrito nada)" if simular else "Pendientes revisados"
        lineas.append(f"{titulo}: {resumen.revisados}")
        for clave, texto in (_RESULTADOS_DE_OCULTOS if ocultos else _RESULTADOS).items():
            lineas.append(f"  {texto}: {resumen.por_resultado.get(clave, 0)}")
    omitidos = {k: v for k, v in resumen.omitidos.items() if v}
    if omitidos:
        lineas.append("No se han tocado:")
        for clave, n in omitidos.items():
            lineas.append(f"  {_OMITIDOS.get(clave, 'otro motivo')}: {n}")
    if resumen.errores:
        lineas.append(f"No se han podido revisar {resumen.errores}; el resto sí.")
    return "\n".join(lineas)


async def _ejecutar(args) -> int:
    fabrica = _fabrica()
    if args.deshacer:
        resumen = await rp.deshacer(fabrica, lote=args.lote, ocultos=args.ocultos)
    else:
        resumen = await rp.reclasificar(fabrica, version=_version(), simular=args.simular,
                                        lote=args.lote, ocultos=args.ocultos)
    print(_informe(resumen, deshacer=args.deshacer, simular=args.simular, ocultos=args.ocultos))
    return 0


def _argumentos(argv: list[str] | None):
    """Los argumentos, o `None` si no hay acción válida (ya se ha mostrado la ayuda o el error)."""
    parser = _parser()
    args = parser.parse_args(argv)
    if not (args.simular or args.aplicar or args.deshacer):
        parser.print_help(sys.stderr)
        return None
    if args.lote < 1:
        print("--lote debe ser al menos 1", file=sys.stderr)
        return None
    return args


async def main_async(argv: list[str] | None = None) -> int:
    """Igual que `main`, para quien ya tiene un bucle de eventos (las pruebas)."""
    args = _argumentos(argv)
    if args is None:
        return CODIGO_SIN_ACCION
    import structlog

    anterior = structlog.get_config()
    structlog.configure(logger_factory=structlog.PrintLoggerFactory(file=sys.stderr))
    try:
        return await _ejecutar(args)
    finally:
        structlog.configure(**anterior)


def main(argv: list[str] | None = None) -> int:
    if _argumentos(argv) is None:
        return CODIGO_SIN_ACCION
    return asyncio.run(main_async(argv))


if __name__ == "__main__":
    raise SystemExit(main())
