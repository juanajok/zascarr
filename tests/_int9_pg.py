# ruff: noqa: E501
"""BL-INT9: taller de las pruebas con Postgres real. Títulos y datos inventados."""
from __future__ import annotations

import asyncio
import io
import zipfile
from contextlib import asynccontextmanager
from dataclasses import dataclass
from itertools import count
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

from PIL import Image
from sqlalchemy import select

from zascarr.models import (
    ComicTradition,
    EstadoAlias,
    File,
    FileFormat,
    Issue,
    IssueFormat,
    LocalAlias,
    Series,
    Wishlist,
    WishlistStatus,
)
from zascarr.services import importer as mod
from zascarr.services.importer import Importer, ImportReport
from zascarr.services.orchestrator import Orchestrator

GRAPA = IssueFormat.SINGLE_ISSUE
_semilla = count(1)


def cbz(ruta: Path, xml: str | None = None) -> Path:
    """Un CBZ con contenido distinto cada vez, con ComicInfo si se pide."""
    n = next(_semilla)
    b = io.BytesIO()
    Image.new("RGB", (120, 180), (n % 256, n // 256 % 256, 90)).save(b, "PNG")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_STORED) as z:
        for i in range(3):
            z.writestr(f"p{i:03d}.png", b.getvalue())
        if xml is not None:
            z.writestr("ComicInfo.xml", f"<?xml version='1.0'?><ComicInfo>{xml}</ComicInfo>")
    return ruta


@dataclass(frozen=True)
class Colocado:
    """Dónde ha acabado un archivo: serie, año y número, o nada si está sin número."""
    en: tuple[str, int | None, str] | None
    estado: str | None
    ruta: Path
    metadata: dict

    @property
    def por_revisar(self) -> bool:
        return self.en is None and self.estado == "unsorted" and "_Unsorted" in self.ruta.parts


@asynccontextmanager
async def sin_confirmar(fabrica, monkeypatch):
    """Un ciclo parado con la ficha y el número escritos y sin guardar. Al salir, sigue hasta el final."""
    parado, seguir = asyncio.Event(), asyncio.Event()
    original = Importer._guardar_y_colocar

    async def esperar(self, *a):
        parado.set()
        await seguir.wait()
        return await original(self, *a)

    async def importar():
        async with fabrica() as s:
            return await Importer(s).scan_and_import()

    with monkeypatch.context() as m:
        m.setattr(Importer, "_guardar_y_colocar", esperar)
        ciclo = asyncio.create_task(importar())
        try:
            await asyncio.wait_for(parado.wait(), 15)
            yield
        finally:
            seguir.set()
            assert (await asyncio.wait_for(ciclo, 15)).errors == []


class Taller:
    def __init__(self, entorno: SimpleNamespace):
        self.fabrica = entorno.banco.fabrica
        self.lib: Path = entorno.lib
        self.ajustes = mod.get_settings()
        self.transmission = Path(self.ajustes.transmission_download_dir)
        self.amule = Path(self.ajustes.amule_incoming_dir)
        self.general: Path = entorno.descargas

    async def serie(self, titulo: str = "Zorvak", anio: int | None = 2011, numeros=range(1, 11), *,
                    formato: IssueFormat = GRAPA, volumen: int | None = None,
                    lista: list[int] | None = None, alias: str | None = None,
                    con_archivo: bool = False) -> UUID:
        sid = uuid4()
        meta = {} if lista is None else {
            "numeros_fuente": {"volumen": 77, "numeros": lista, "fecha": "2026-01-01T00:00:00+00:00"}}
        async with self.fabrica() as s:
            s.add(Series(id=sid, title=titulo, start_year=anio, volume=volumen,
                         tradition=ComicTradition.AMERICAN, wishlist_policy="ninguno",
                         comic_vine_id=None if lista is None else 77, metadata_=meta))
            await s.flush()
            for n in numeros:
                issue = Issue(id=uuid4(), series_id=sid, issue_number=str(n), format=formato)
                s.add(issue)
                if con_archivo:
                    await s.flush()
                    s.add(File(issue_id=issue.id, file_path=f"/fuera/{sid}/{n}.cbz",
                               file_name=f"{titulo} {n}.cbz", file_format=FileFormat.CBZ,
                               metadata_={}))
            if alias:
                s.add(LocalAlias(pattern_norm=alias, series_id=sid, estado=EstadoAlias.ACTIVO))
            await s.commit()
        return sid

    async def deseo(self, sid: UUID, numero: int | None = 11, *, cliente: str | None = "transmission",
                    estado: WishlistStatus = WishlistStatus.DOWNLOADING) -> UUID:
        async with self.fabrica() as s:
            w = Wishlist(id=uuid4(), series_id=sid, numero=numero, status=estado,
                         download_backend=cliente)
            s.add(w)
            await s.commit()
            return w.id

    async def ciclo(self) -> ImportReport:
        """El ciclo del importador y el cierre de deseos, cada uno con su `commit`."""
        async with self.fabrica() as s:
            informe = await Importer(s).scan_and_import()
            await s.commit()
        async with self.fabrica() as s:
            await Orchestrator(s).check_completions()
            await s.commit()
        assert informe.errors == []
        return informe

    async def archivos(self) -> list[Colocado]:
        """Los archivos que han entrado por el importador (no los sembrados con la serie)."""
        async with self.fabrica() as s:
            filas = (await s.execute(
                select(File, Issue.issue_number, Series.title, Series.start_year)
                .outerjoin(Issue, Issue.id == File.issue_id)
                .outerjoin(Series, Series.id == Issue.series_id)
                .where(~File.file_path.startswith("/fuera/")).order_by(File.imported_at))).all()
        return [Colocado((t, a, n) if n is not None else None, (f.metadata_ or {}).get("match_status"),
                         Path(f.file_path), f.metadata_ or {}) for f, n, t, a in filas]

    async def unico(self) -> Colocado:
        (f,) = await self.archivos()
        assert f.ruta.exists()
        return f

    async def numeros(self, sid: UUID, numero: str = "11") -> list[Issue]:
        async with self.fabrica() as s:
            return list((await s.execute(select(Issue).where(
                Issue.series_id == sid, Issue.issue_number == numero))).scalars())

    async def estado_de(self, wid: UUID) -> str | None:
        async with self.fabrica() as s:
            w = await s.get(Wishlist, wid)
            return None if w is None else w.status.value

    async def sigue_como_hoy(self, sid: UUID, wid: UUID | None = None, numero: str = "11") -> None:
        """Lo que pasa hoy con un número que la serie no tiene: «Por revisar» y deseo abierto."""
        f = await self.unico()
        assert f.por_revisar, f
        assert await self.numeros(sid, numero) == []
        if wid is not None:
            assert await self.estado_de(wid) != "imported"

    async def ha_entrado(self, sid: UUID, wid: UUID | None = None, numero: str = "11") -> Colocado:
        f = await self.unico()
        assert f.en is not None and f.en[2] == numero, f
        assert self.lib in f.ruta.parents and "_Unsorted" not in f.ruta.parts
        (issue,) = await self.numeros(sid, numero)
        assert issue.format == GRAPA and issue.metadata_["origen"] == "importador"
        if wid is not None:
            assert await self.estado_de(wid) == "imported"
        return f
