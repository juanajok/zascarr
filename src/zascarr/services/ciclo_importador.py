# ruff: noqa: E501
"""Ciclo del importador compartido por el bucle automático y la acción manual (#232).

Es el mismo camino de siempre: sesión propia → `scan_and_import`, que guarda archivo a archivo y al
final su informe (BL-REC1) → aviso opcional.
`disparador` viaja al `ImportReport` para que el `ImportRun` distinga manual de automático
sin migración. El aviso sigue yendo DESPUÉS del commit y solo con archivos nuevos.
"""
from __future__ import annotations

import structlog

from zascarr.services.importer import ImportReport
from zascarr.services.orchestrator import Orchestrator

logger = structlog.get_logger()


async def _cerrar_deseos_llegados(session_factory) -> None:
    """BL-CICLO1 (R2.2): Deseados refleja lo importado sin esperar al ciclo de búsqueda (60 min).

    Mejor esfuerzo, con sesión propia: la importación ya está confirmada y no depende de esto."""
    try:
        async with session_factory() as session:
            await Orchestrator(session).check_completions()
            await session.commit()
    except Exception as exc:  # noqa: BLE001 — el ciclo de búsqueda lo volverá a intentar
        logger.warning("importer.cierre_de_deseos_fallido", error=type(exc).__name__)


async def ejecutar_ciclo_y_avisar(notifier, session_factory, importer_cls, *,
                                  disparador: str = "automatico") -> ImportReport:
    """Ejecuta el ciclo y devuelve su informe ya confirmado.

    Si no se puede guardar el informe, la excepción se propaga y no se avisa; los archivos ya
    importados se quedan importados.
    """
    async with session_factory() as session:
        kwargs = {} if disparador == "automatico" else {"disparador": disparador}
        report = await importer_cls(session).scan_and_import(**kwargs)
        await session.commit()
    if report.imported or report.reappeared:
        await _cerrar_deseos_llegados(session_factory)
    if report.imported:
        await notifier.notify_imported(report.imported)
    return report
