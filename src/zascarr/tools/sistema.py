"""`estado_sistema` (BL-IA10 §3 y D1): lo último que dejó `GET /api/health`, sin sondear nada."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.services import salud_resumen
from zascarr.tools.contrato import Avisos, Entrada, Salida, ToolSpec


class SinArgumentos(Entrada):
    pass


class EstadoSistema(Salida):
    estado: str
    comprobaciones: dict[str, str]
    antiguedad_s: int | None


async def estado_sistema(_db: AsyncSession, _entrada: SinArgumentos, _avisos: Avisos) -> dict:
    resumen = salud_resumen.ultimo_resumen()
    if resumen is None:
        return {"estado": "desconocido", "comprobaciones": {}, "antiguedad_s": None}
    return {"estado": resumen.estado, "comprobaciones": dict(resumen.comprobaciones),
            "antiguedad_s": int(resumen.edad())}


HERRAMIENTAS = (
    ToolSpec(name="estado_sistema", title="Estado de ZascArr",
             description="Si ZascArr funciona bien o tiene algún problema.",
             input_model=SinArgumentos, output_model=EstadoSistema,
             scopes=frozenset({"system:read"}), handler=estado_sistema),
)
