"""
WishlistService — alta/baja/búsqueda/reintento de la lista de deseos (D1).

Fuente única de verdad para tanto la API JSON (`api/wishlist.py`) como la
UI HTMX (`web/wishlist.py`) — evita que la lógica de "qué campos son
válidos al crear/actualizar" viva duplicada en dos routers, y de paso
cierra M1 (mass assignment): antes `api/wishlist.py` hacía
`Wishlist(**data)` con el body crudo de la petición.
"""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.models import Issue, Series, Wishlist, WishlistStatus
from zascarr.services.busqueda_titulo import condicion_de_titulo
from zascarr.services.idiomas import condicion_idioma, idioma_canonico
from zascarr.services.lector import lecturas_por_numero


class WishlistService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def count_active(self) -> int:
        """Deseos activos: los que lista /ui/wishlist (los `retirado` no se muestran; D8)."""
        return (await self.db.execute(
            select(func.count()).select_from(Wishlist)
            .where(Wishlist.status != WishlistStatus.RETIRADO)
        )).scalar_one()

    async def count_sin_resultados(self) -> int:
        """Deseos «Sin resultados» (`failed`): los únicos que piden algo («Reintentar»).

        Lo que cuenta la insignia de Deseados (BL-UX21, D9): lo que pide acción y baja al hacerla.
        """
        return (await self.db.execute(
            select(func.count()).select_from(Wishlist)
            .where(Wishlist.status == WishlistStatus.FAILED)
        )).scalar_one()

    async def count_active_series(self) -> int:
        """SERIES distintas con algún deseo activo (el Inicio dice «sigues N series»).

        `count_active` cuenta peticiones: varias de la misma serie, o por número, o duplicadas,
        inflarían ese texto. Una petición por número no lleva `series_id`: se toma el de su issue.
        """
        serie = func.coalesce(Wishlist.series_id, Issue.series_id)
        return (await self.db.execute(
            select(func.count(func.distinct(serie)))
            .select_from(Wishlist)
            .outerjoin(Issue, Issue.id == Wishlist.issue_id)
            .where(Wishlist.status != WishlistStatus.RETIRADO)
        )).scalar_one()

    async def search_series(self, query: str, limit: int = 20, idioma: str = "") -> list[Series]:
        """Búsqueda manual para elegir qué añadir, con la regla común de títulos (U49)."""
        condicion = condicion_de_titulo(query)
        if condicion is None:
            return []
        consulta = select(Series).where(condicion)
        if idioma:
            consulta = consulta.where(condicion_idioma(Series.language, idioma))
        return list((await self.db.execute(
            consulta.order_by(Series.title).limit(limit)
        )).scalars().all())

    async def add(self, series_id: UUID | None = None, issue_id: UUID | None = None,
                   priority: int = 5, notes: str | None = None,
                   language: str | None = None) -> Wishlist:
        if not series_id and not issue_id:
            raise ValueError("Indica series_id o issue_id.")
        item = Wishlist(series_id=series_id, issue_id=issue_id, priority=priority,
                        notes=notes, language=idioma_canonico(language) if language else None)
        self.db.add(item)
        await self.db.flush()
        return item

    async def estado_de_numero(self, issue: Issue) -> str:
        """`en_biblioteca`, `pedido` o `se_puede_pedir` (U54).

        Un tomo que lo recopila ya cuenta como tenerlo. Un deseo retirado o ya conseguido no
        impide volver a pedirlo: aquí lo pide una persona, no un pedido masivo.
        """
        lectura = (await lecturas_por_numero(self.db, [issue.id])).get(issue.id)
        if lectura is not None and lectura.disponible:
            return "en_biblioteca"
        suyo = Wishlist.issue_id == issue.id
        numero = (issue.issue_number or "").strip()
        if numero.isdecimal() and len(numero) <= 6:
            # Los deseos de la política van por (serie, número), sin `issue_id` (D8).
            suyo = or_(suyo, and_(Wishlist.series_id == issue.series_id,
                                  Wishlist.numero == int(numero)))
        pedido = (await self.db.execute(select(select(Wishlist.id).where(
            suyo, Wishlist.status.not_in((WishlistStatus.RETIRADO, WishlistStatus.IMPORTED)),
        ).exists()))).scalar_one()
        return "pedido" if pedido else "se_puede_pedir"

    async def pedir_numero(self, issue: Issue) -> str:
        """Pide el número si procede y devuelve el estado en que estaba; repetirlo no duplica."""
        # Dos pulsaciones a la vez esperan turno en la fila del número.
        await self.db.execute(select(Issue.id).where(Issue.id == issue.id).with_for_update())
        estado = await self.estado_de_numero(issue)
        if estado == "se_puede_pedir":
            await self.add(issue_id=issue.id)
        return estado

    async def set_language(self, item_id: UUID, language: str | None) -> Wishlist:
        """Cambia el idioma de descarga de un deseo accionable y le da turno nuevo."""
        item = await self.db.get(Wishlist, item_id)
        if not item:
            raise ValueError("Item no encontrado")
        if item.status not in (WishlistStatus.WANTED, WishlistStatus.FAILED):
            raise ValueError(
                "Solo se puede cambiar el idioma de un deseo que aún no se ha enviado.")
        codigo = idioma_canonico(language) if language else None
        if language and codigo is None:
            raise ValueError("Ese idioma no es válido.")
        item.language = codigo
        item.candidates = []
        item.last_searched_at = None
        item.next_retry_at = None
        item.last_error = None
        if item.status == WishlistStatus.FAILED:
            item.status = WishlistStatus.WANTED
        await self.db.flush()
        return item

    async def remove(self, item_id: UUID) -> None:
        item = await self.db.get(Wishlist, item_id)
        if not item:
            raise ValueError("Item no encontrado")
        await self.db.delete(item)

    async def marcar_conseguido(self, item_id: UUID) -> Wishlist:
        """Cierra a mano un deseo que ya está en la biblioteca.

        Para descargas manuales que el importador dejó en `_Unsorted` (sin
        Issue): la comprobación automática no las verá ligadas a la serie y el
        deseo se quedaría «Descargando…» para siempre (2026-11-16).
        """
        from datetime import UTC, datetime

        item = await self.db.get(Wishlist, item_id)
        if not item:
            raise ValueError("Item no encontrado")
        item.status = WishlistStatus.IMPORTED
        item.downloaded_at = datetime.now(UTC)
        item.last_error = None
        await self.db.flush()
        return item

    async def retry(self, item_id: UUID) -> Wishlist:
        """Reintento manual desde la UI: salta el cooldown de
        process_wishlist limpiando last_searched_at y, desde T-62, también el
        backoff de envío (el coleccionista manda: no espera 10 min/6 h)."""
        item = await self.db.get(Wishlist, item_id)
        if not item:
            raise ValueError("Item no encontrado")
        item.status = WishlistStatus.WANTED
        item.last_searched_at = None
        item.retry_count = 0
        item.next_retry_at = None
        # BL-CAND1: reintentar es una búsqueda explícita; se descarta el candidato
        # guardado para que el ciclo pueda volver a buscar.
        item.candidates = []
        await self.db.flush()
        return item
