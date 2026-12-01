"""M0 read-only del ejecutor OPS4: plan, registro, B1 y estado.

No escribe, no toma cerrojos y no para unidades. Es la preparación que un
`--seco` puede ejecutar y que el ejecutor con efectos repetirá bajo cerrojos.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

try:  # importado como paquete (pruebas, `python -m`)
    from .migracion_ops4 import leer as leer_registro
    from .plan_ops4 import Plan, planificar
    from .verificacion_ops4 import verificar_estado
except ImportError:  # instalado como script suelto
    import os
    import sys

    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    from migracion_ops4 import leer as leer_registro
    from plan_ops4 import Plan, planificar
    from verificacion_ops4 import verificar_estado


@dataclass(frozen=True)
class Preparacion:
    ok: bool
    motivo: str
    plan: Plan | None = None


def preparar(
    *,
    repo: object,
    ops4_dir: object,
    leer_estado_b1: Callable[[], dict | None],
    planificar: Callable[[object], Plan] = planificar,
    leer_registro: Callable[..., dict | None] = leer_registro,
    verificar_estado: Callable[..., object] = verificar_estado,
    uid: int = 0,
    gid: int = 0,
) -> Preparacion:
    """Valida plan, registro, B1 y estado sin ningún efecto."""
    try:
        plan = planificar(repo)
    except (OSError, ValueError):
        return Preparacion(False, "plan")
    try:
        registro = leer_registro(ops4_dir, uid, gid)
    except (OSError, ValueError):
        return Preparacion(False, "registro")
    if registro is not None:
        if registro.get("fase") == "migrada":
            return Preparacion(True, "migrada", plan)
        return Preparacion(False, "reentrada")
    try:
        estado_b1 = leer_estado_b1()
    except Exception:  # noqa: BLE001 — no se migra sin evidencia fiable
        return Preparacion(False, "b1")
    if estado_b1 is not None and estado_b1.get("estado") in {"aceptada", "en_curso"}:
        return Preparacion(False, "b1")
    estado = verificar_estado()
    if not getattr(estado, "ok", False):
        return Preparacion(False, getattr(estado, "motivo", "estado"))
    return Preparacion(True, "ok", plan)
