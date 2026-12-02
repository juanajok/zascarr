"""Prototipo D5 v2: reexporta el lector/escritor unificado de `migracion_ops4`.

Se conserva como fachada para las pruebas del prototipo; la lógica vive ya en
el módulo de producción para no duplicar reglas del formato durable.
"""

from __future__ import annotations

from deploy.ops.migracion_ops4 import ESQUEMA_IDENTIDAD, construir_v2, validar_v2
from deploy.ops.migracion_ops4 import serializar as serializar_v2

__all__ = ["ESQUEMA_IDENTIDAD", "construir_v2", "serializar_v2", "validar_v2"]
