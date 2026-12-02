"""Fachada del prototipo de reentrada; la lógica vive en `reentrada_ops4`."""

from __future__ import annotations

from deploy.ops.reentrada_ops4 import (  # noqa: F401 — fachada de pruebas
    TerminalObservation,
    assess_reentry,
    assess_revalidated_reentry,
    check_existing_installation,
    check_terminal_reentry,
    hold_existing_locks,
    observe_terminal,
    obtiene_directorio,
    verify_catalogue_installation,
    verify_effective_installation,
    verify_full_state,
    verify_loaded_unit,
)

__all__ = [
    "TerminalObservation",
    "assess_reentry",
    "assess_revalidated_reentry",
    "check_existing_installation",
    "check_terminal_reentry",
    "hold_existing_locks",
    "observe_terminal",
    "obtiene_directorio",
    "verify_catalogue_installation",
    "verify_effective_installation",
    "verify_full_state",
    "verify_loaded_unit",
]
