"""Ruta para descargar un tebeo al dispositivo (BL-LEC11)."""
from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.types import Receive, Scope, Send

from zascarr.database import get_db
from zascarr.services.descarga_dispositivo import (
    Descarga,
    NoDescargableError,
    preparar_descarga,
)
from zascarr.web.errores import pagina_error

router = APIRouter(prefix="/ui/archivos", tags=["ui"])

NO_DISPONIBLE = ("No se puede descargar este archivo. Puede que ya no esté en el disco o que "
                 "no esté vinculado a un número.")


class RespuestaDeArchivo(FileResponse):
    """Entrega el archivo ya abierto y comprobado, y lo cierra al acabar (#1588).

    `FileResponse` abre por nombre; `/proc/self/fd/N` es ese mismo archivo aunque su ruta haya
    cambiado, y conserva `Range`, `If-Range` y `ETag` sin reescribirlos.
    """

    def __init__(self, descarga: Descarga) -> None:
        self._archivo = descarga.archivo
        # `octet-stream` está excluido de gzip en `main.py`; un tipo propio de cómic se comprimiría
        # (CPU de la Pi y sin `Content-Length`).
        super().__init__(
            f"/proc/self/fd/{descarga.archivo.fileno()}", media_type="application/octet-stream",
            filename=descarga.nombre, stat_result=descarga.estado,
            headers={"Cache-Control": "private, no-cache", "X-Content-Type-Options": "nosniff"})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._archivo.close()


async def _cerrar_si_no_se_entrega() -> AsyncIterator[list[Descarga]]:
    """Cierra lo abierto si algo falla antes de empezar a enviar (#1733): en ese caso la respuesta
    no llega a ejecutarse y su `finally` tampoco."""
    abiertas: list[Descarga] = []
    try:
        yield abiertas
    except BaseException:
        for descarga in abiertas:
            descarga.archivo.close()
        raise


@router.get("/{file_id}/descargar", response_class=Response)
async def descargar(
    request: Request, file_id: UUID,
    # Antes que `db`: las dependencias terminan en orden inverso, y así ve fallar su `commit`.
    abiertas: list[Descarga] = Depends(_cerrar_si_no_se_entrega, scope="function"),
    # `scope="function"`: la conexión se devuelve ANTES de enviar. Con el alcance normal, una
    # descarga lenta la retendría hasta el último byte y el grupo solo tiene unas pocas.
    db: AsyncSession = Depends(get_db, scope="function"),
) -> Response:
    try:
        descarga = await preparar_descarga(db, file_id)
    except NoDescargableError:
        return pagina_error(request, 404, mensaje=NO_DISPONIBLE,
                            headers={"Cache-Control": "no-store"})
    abiertas.append(descarga)
    return RespuestaDeArchivo(descarga)
