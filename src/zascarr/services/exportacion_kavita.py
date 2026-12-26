"""B20: exportar una colección a un árbol de carpetas para Kavita.

Nunca escribe ni mueve la biblioteca canónica. Materializa hardlinks (o copia
si el destino está en otro filesystem), escribe un manifiesto atómico y deja
un `ImportRun` auditable. El parche ComicInfo es fase 2 y se rechaza aquí.
"""
from __future__ import annotations

import asyncio
import contextlib
import errno
import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.core.comicinfo_write import (
    Accion,
    CampoPlan,
    ComicInfoInvalidoError,
    fusionar_xml,
    hay_cambios,
    leer_campos,
    parsear,
)
from zascarr.core.comicinfo_write import (
    plan as plan_comicinfo,
)
from zascarr.core.exportacion_kavita import ArchivoFuente, PlanExportacion, plan_export
from zascarr.models import (
    Collection,
    File,
    ImportRun,
    Issue,
    LibraryRoot,
    Series,
    collection_series,
)
from zascarr.services.tagger import TaggerService
from zascarr.utils.cbz import leer_comicinfo, reescribir_con_xml
from zascarr.utils.fs import MODO_ARCHIVO, comprobar_escritura
from zascarr.utils.ruta_visible import ruta_visible

logger = structlog.get_logger()

VERSION_MANIFIESTO = 1
NOMBRE_MANIFIESTO = "_zascarr_manifest.json"


class ExportacionError(RuntimeError):
    """Error en llano para la API/UI (no se ha tocado la biblioteca)."""


class EspacioInsuficienteError(ExportacionError):
    pass


@dataclass
class ResumenExportacion:
    run_id: str
    collection_id: str
    destino: str
    materializados: int
    omitidos: int
    colisiones: int
    deriva: int
    errores: int
    bytes_copiados: int
    archivos: list[dict] = field(default_factory=list)
    saltados: int = 0
    modo: str = "hardlink"
    carpetas_colisionadas: int = 0
    parcheados: int = 0
    patch_no_escribible: int = 0


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest()


def _resolver_raiz(settings, raices: tuple[str, ...] = ()) -> Path:
    root = Path(settings.export_path)
    crudo = str(root)
    if ".." in Path(crudo).parts:
        raise ExportacionError("La ruta de exportación no puede contener «..».")
    actual = root
    while actual != actual.parent:
        if actual.is_symlink():
            raise ExportacionError("La raíz de exportación no puede contener symlinks.")
        actual = actual.parent
    resuelta = root.resolve()
    prohibidas = [
        getattr(settings, "library_path", None),
        getattr(settings, "downloads_path", None),
        getattr(settings, "amule_incoming_dir", None),
        *raices,
    ]
    prohibidas += list(getattr(settings, "carpetas_compartidas", None) or [])
    for p in prohibidas:
        if not p:
            continue
        try:
            objetivo = Path(p).resolve()
        except OSError:
            continue
        if (resuelta == objetivo or resuelta.is_relative_to(objetivo)
                or objetivo.is_relative_to(resuelta)):
            raise ExportacionError(
                "La raíz de exportación no puede estar dentro (ni ser padre) de la "
                "biblioteca, descargas, incoming o una carpeta compartida.")
    return resuelta


def _comprobar_sin_symlinks(destino: Path, root: Path) -> None:
    actual = destino
    while actual != root and actual != actual.parent:
        if actual.exists() and actual.is_symlink():
            raise ExportacionError("El destino contiene un symlink: no se exporta ahí.")
        actual = actual.parent


def _preparar_destino(root: Path, carpeta: Path) -> None:
    """Crea la carpeta de la colección y comprueba que admite archivos (BL-EXP1)."""
    _comprobar_sin_symlinks(carpeta, root)
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        comprobar_escritura(carpeta)
    except OSError as exc:
        logger.warning("exportacion_kavita.destino_no_escribible", error=type(exc).__name__)
        settings = get_settings()
        visible = ruta_visible(str(settings.export_path), biblioteca=settings.export_path,
                               host=getattr(settings, "host_export_dir", ""))
        raise ExportacionError(
            f"ZascArr no puede escribir en la carpeta de exportación ({visible}), así que no "
            "se ha exportado nada. Tu biblioteca no ha cambiado. Comprueba que el disco está "
            "conectado y que ZascArr tiene permiso para escribir en esa carpeta. Después, "
            "vuelve a intentarlo.") from exc


async def _filas(db: AsyncSession, collection: Collection) -> list[tuple[ArchivoFuente, File]]:
    filas = (await db.execute(
        select(Series, Issue, File)
        .join(Issue, Issue.series_id == Series.id)
        .join(File, File.issue_id == Issue.id)
        .join(collection_series, collection_series.c.series_id == Series.id)
        .where(collection_series.c.collection_id == collection.id)
        .order_by(Series.sort_title, Issue.sort_order, Issue.issue_number, File.file_path)
    )).all()
    salida: list[tuple[ArchivoFuente, File]] = []
    for serie, issue, archivo in filas:
        salida.append((ArchivoFuente(
            file_id=str(archivo.id), issue_id=str(issue.id), series_id=str(serie.id),
            series_title=serie.title, numero=issue.issue_number,
            issue_title=issue.title, source_path=archivo.file_path,
            size_bytes=int(archivo.file_size_bytes or 0),
            sha256=archivo.sha256_hash, is_missing=bool(archivo.is_missing),
            form=issue.format.value if hasattr(issue.format, "value") else str(issue.format)),
            archivo))
    return salida


def _plan(collection: Collection, fuentes: list[ArchivoFuente], root: Path) -> PlanExportacion:
    return plan_export(fuentes, root, folder=collection.name)


def _marcar_fuentes(fuentes: list[ArchivoFuente]) -> list[ArchivoFuente]:
    """Fuera del bucle async: comprueba symlinks/fuentes inexistentes."""
    salida: list[ArchivoFuente] = []
    for f in fuentes:
        ruta = Path(f.source_path)
        try:
            raro = ruta.is_symlink() or not ruta.exists()
        except OSError:
            raro = True
        salida.append(f if not raro else type(f)(**{**f.__dict__, "is_missing": True}))
    return salida


def _fsync_directorio(carpeta: Path) -> None:
    try:
        fd = os.open(carpeta, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    except OSError:
        return
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _leer_manifiesto(plan: PlanExportacion, root: Path) -> dict[str, dict]:
    ruta = root / plan.folder / NOMBRE_MANIFIESTO
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {
        str(f.get("dest")): f for f in datos.get("files", [])
        if isinstance(f, dict) and f.get("dest")
    }


def _parchear_copia(temp: Path, datos: tuple[dict, set[str], dict]) -> tuple[bool, str]:
    """Parchea un CBZ temporal con el plan de B6. Nunca toca el original."""
    deseados, bloqueados, propio = datos
    try:
        xml = leer_comicinfo(temp)
        campos = plan_comicinfo(
            leer_campos(parsear(xml) if xml else None), deseados, propio)
        campos = [
            CampoPlan(c.tag, Accion.BLOQUEADO, c.actual, c.nuevo)
            if c.accion is Accion.CAMBIA and c.tag in bloqueados else c
            for c in campos
        ]
        if not hay_cambios(campos):
            return False, "sin_cambios"
        reescribir_con_xml(temp, fusionar_xml(xml, campos))
        return True, "aplicado"
    except ComicInfoInvalidoError:
        return False, "invalido"


def _materializar(
    plan: PlanExportacion, root: Path, *, copiar: bool = False,
    previos: dict[str, dict] | None = None,
    patch_comicinfo: bool = False,
    datos_parche: dict[str, tuple[dict, set[str], dict]] | None = None,
) -> tuple[list[dict], int, int, int, int, int, str]:
    entradas: list[dict] = []
    omitidos = len(plan.omitidos)
    colisiones = len(plan.colisiones)
    deriva = 0
    errores = 0
    copiados = 0
    modos: set[str] = set()
    previos = previos or {}
    datos_parche = datos_parche or {}
    # Preflight: suma de lo que necesitará copia forzada por filesystem distinto.
    previstos: list[tuple[object, Path, str]] = []
    for accion in plan.archivos:
        destino = (root / accion.destino_relativo)
        padre = destino.parent
        _comprobar_sin_symlinks(destino, root)
        padre.mkdir(parents=True, exist_ok=True)
        es_cbz = Path(accion.source_path).suffix.lower() == ".cbz"
        modo = ("copy" if copiar or (patch_comicinfo and es_cbz)
                or Path(accion.source_path).stat().st_dev != padre.stat().st_dev
                else "hardlink")
        previstos.append((accion, destino, modo))
    copias_previstas = sum(a.size_bytes for a, _d, m in previstos if m == "copy")
    if copias_previstas:
        libre = shutil.disk_usage(root).free
        if libre < copias_previstas:
            raise EspacioInsuficienteError(
                f"No hay espacio suficiente en {root}: "
                f"faltan {copias_previstas - libre} bytes.")
    for accion, destino, modo in previstos:
        try:
            sha_fuente = _sha256(Path(accion.source_path))
            es_cbz = Path(accion.source_path).suffix.lower() == ".cbz"
            patched = False
            patch_status = ("no_escribible" if patch_comicinfo and not es_cbz
                            else "sin_parche")
            sha_parcheado = sha_fuente
            relativo = accion.destino_relativo.replace("\\", "/")
            if destino.exists():
                sha_destino = _sha256(destino)
                previo = previos.get(relativo) or {}
                esperado = previo.get("sha256")
                modo_previo = previo.get("mode")
                if esperado is not None and sha_destino != esperado:
                    deriva += 1
                    entradas.append({
                        "dest": relativo, "sha256": sha_destino,
                        "issue_id": accion.issue_id, "file_id": accion.file_id,
                        "mode": modo_previo or "skip", "status": "drift",
                        "patched": bool(previo.get("patched", False)),
                        "patch_status": previo.get("patch_status", "sin_parche"),
                    })
                    continue
                if esperado is None and sha_destino != sha_fuente:
                    deriva += 1
                    entradas.append({
                        "dest": relativo, "sha256": sha_destino,
                        "issue_id": accion.issue_id, "file_id": accion.file_id,
                        "mode": modo_previo or "skip", "status": "drift",
                        "patched": bool(previo.get("patched", False)),
                        "patch_status": previo.get("patch_status", "sin_parche"),
                    })
                    continue
                if patch_comicinfo and es_cbz and not previo.get("patched"):
                    datos = datos_parche.get(accion.file_id)
                    if datos is not None:
                        fd, temp = tempfile.mkstemp(
                            prefix=f".{destino.name}.", dir=str(destino.parent))
                        os.close(fd)
                        try:
                            shutil.copy2(accion.source_path, temp)
                            patched, patch_status = _parchear_copia(Path(temp), datos)
                            sha_parcheado = _sha256(Path(temp))
                            with open(temp, "rb+") as f:
                                os.fsync(f.fileno())
                            os.replace(temp, destino)
                            _fsync_directorio(destino.parent)
                            modos.add("copy")
                            copiados += accion.size_bytes
                            entradas.append({
                                "dest": relativo, "sha256": sha_parcheado,
                                "issue_id": accion.issue_id, "file_id": accion.file_id,
                                "mode": "copy", "status": "ok", "patched": patched,
                                "patch_status": patch_status,
                            })
                            continue
                        finally:
                            Path(temp).unlink(missing_ok=True)
                if patch_comicinfo and not es_cbz and previo.get("patch_status") != "no_escribible":
                    entradas.append({
                        "dest": relativo, "sha256": sha_destino,
                        "issue_id": accion.issue_id, "file_id": accion.file_id,
                        "mode": modo_previo or "skip", "status": "skip",
                        "patched": False, "patch_status": "no_escribible",
                    })
                    continue
                # «Copiar» también deshace un hardlink previo: si el destino
                # comparte inodo con el origen, se sustituye por una copia
                # privada. Solo con contenido idéntico (si hubiera deriva, ya
                # se habría salido arriba sin tocar nada).
                if copiar:
                    try:
                        mismo_inodo = (destino.stat().st_ino
                                       == Path(accion.source_path).stat().st_ino)
                    except OSError:
                        mismo_inodo = False
                    if (mismo_inodo or modo_previo == "hardlink") and sha_destino == sha_fuente:
                        fd, temp = tempfile.mkstemp(
                            prefix=f".{destino.name}.", dir=str(destino.parent))
                        os.close(fd)
                        try:
                            shutil.copy2(accion.source_path, temp)
                            with open(temp, "rb+") as f:
                                os.fsync(f.fileno())
                            os.replace(temp, destino)
                            _fsync_directorio(destino.parent)
                        finally:
                            Path(temp).unlink(missing_ok=True)
                        modos.add("copy")
                        copiados += accion.size_bytes
                        entradas.append({
                            "dest": relativo, "sha256": sha_fuente,
                            "issue_id": accion.issue_id, "file_id": accion.file_id,
                            "mode": "copy", "status": "ok", "patched": False,
                            "patch_status": "sin_parche",
                        })
                        continue
                modo_skip = modo_previo or "skip"
                if modo_skip in {"hardlink", "copy"}:
                    modos.add(modo_skip)
                entradas.append({
                    "dest": relativo, "sha256": sha_destino,
                    "issue_id": accion.issue_id, "file_id": accion.file_id,
                    "mode": modo_skip, "status": "skip",
                    "patched": bool(previo.get("patched", False)),
                    "patch_status": previo.get("patch_status", "sin_parche"),
                })
                continue
            destino.parent.mkdir(parents=True, exist_ok=True)
            if modo == "hardlink":
                try:
                    os.link(accion.source_path, destino)
                    _fsync_directorio(destino.parent)
                except FileExistsError:
                    colisiones += 1
                    continue
                except OSError as exc:
                    if exc.errno != errno.EXDEV:
                        raise
                    modo = "copy"
            if modo == "copy":
                libre = shutil.disk_usage(destino.parent).free
                if libre < accion.size_bytes:
                    raise EspacioInsuficienteError(
                        "No hay espacio suficiente para copiar la exportación.")
                # Temporal único en el mismo directorio; se copia, se hace
                # fsync y se publica con link (atómico y sin pisar).
                fd, temp = tempfile.mkstemp(prefix=f".{destino.name}.", dir=str(destino.parent))
                os.close(fd)
                try:
                    shutil.copy2(accion.source_path, temp)
                    patched = False
                    if patch_comicinfo:
                        if es_cbz:
                            datos = datos_parche.get(accion.file_id)
                            if datos is None:
                                patch_status = "sin_datos"
                            else:
                                patched, patch_status = _parchear_copia(Path(temp), datos)
                        else:
                            patch_status = "no_escribible"
                    sha_parcheado = _sha256(Path(temp))
                    with open(temp, "rb+") as f:
                        os.fsync(f.fileno())
                    try:
                        os.link(temp, destino)
                    except FileExistsError:
                        colisiones += 1
                        continue
                    _fsync_directorio(destino.parent)
                finally:
                    Path(temp).unlink(missing_ok=True)
                copiados += accion.size_bytes
            modos.add(modo)
            entradas.append({
                "dest": accion.destino_relativo.replace("\\", "/"),
                "sha256": sha_parcheado if modo == "copy" and patch_comicinfo else sha_fuente,
                "issue_id": accion.issue_id, "file_id": accion.file_id,
                "mode": modo, "status": "ok", "patched": patched,
                "patch_status": patch_status,
            })
        except EspacioInsuficienteError:
            raise
        except Exception:
            errores += 1
            logger.exception("exportacion_kavita.materializar_falló", file_id=str(accion.file_id))
    modo_global = "mixed" if len(modos) > 1 else (next(iter(modos)) if modos else "hardlink")
    return entradas, omitidos, colisiones, deriva, errores, copiados, modo_global

def _escribir_manifiesto(plan: PlanExportacion, root: Path, collection: Collection,
                         files: list[dict], modo: str,
                         patch_comicinfo: bool = False) -> Path:
    carpeta = root / plan.folder
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / NOMBRE_MANIFIESTO
    datos = {
        "zascarr_version": "1",
        "manifest_version": VERSION_MANIFIESTO,
        "collection_id": str(collection.id),
        "collection_name": collection.name,
        "exported_at": datetime.now(UTC).isoformat(),
        "mode": modo,
        "patch_comicinfo": bool(patch_comicinfo),
        "files": files,
    }
    fd, temp = tempfile.mkstemp(prefix=".zascarr_manifest.", dir=str(carpeta))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=2)
            f.flush()
            with contextlib.suppress(OSError):  # hay discos que no admiten permisos
                os.fchmod(f.fileno(), MODO_ARCHIVO)
            os.fsync(f.fileno())
        os.replace(temp, destino)
        _fsync_directorio(carpeta)
    finally:
        Path(temp).unlink(missing_ok=True)
    return destino


async def exportar_coleccion(db: AsyncSession, collection_id: UUID, *,
                             patch_comicinfo: bool = False,
                             copiar: bool = False) -> ResumenExportacion:
    collection = await db.get(Collection, collection_id)
    if collection is None:
        raise ExportacionError("La colección ya no existe.")
    if collection.auto_search is None:  # defensa: la columna es NOT NULL
        raise ExportacionError("La colección no es válida.")
    settings = get_settings()
    raices = tuple((await db.execute(select(LibraryRoot.path))).scalars().all())
    root = await asyncio.to_thread(_resolver_raiz, settings, raices)
    try:
        pares = await _filas(db, collection)
    except Exception as exc:
        raise ExportacionError(f"No se pudo leer la colección: {exc}") from exc
    fuentes = await asyncio.to_thread(_marcar_fuentes, [a for a, _f in pares])
    datos_parche: dict[str, tuple[dict, set[str], dict]] = {}
    if patch_comicinfo:
        tagger = TaggerService(db)
        for archivo, file in pares:
            if Path(archivo.source_path).suffix.lower() != ".cbz":
                continue
            deseados, bloqueados = await tagger.deseados_para(file)
            datos_parche[archivo.file_id] = (
                deseados, bloqueados, dict(file.metadata_ or {}).get("comicinfo_propio") or {})
    plan = await asyncio.to_thread(_plan, collection, fuentes, root)
    await asyncio.to_thread(_preparar_destino, root, root / plan.folder)
    previos = await asyncio.to_thread(_leer_manifiesto, plan, root)
    (archivos, omitidos, colisiones, deriva, errores,
     copiados, modo) = await asyncio.to_thread(
        _materializar, plan, root, copiar=copiar, previos=previos,
        patch_comicinfo=patch_comicinfo, datos_parche=datos_parche)
    manifiesto = await asyncio.to_thread(
        _escribir_manifiesto, plan, root, collection, archivos, modo, patch_comicinfo)
    ahora = datetime.now(UTC)
    materializados_ok = sum(1 for a in archivos if a.get("status") == "ok")
    saltados = sum(1 for a in archivos if a.get("status") == "skip")
    parcheados = sum(1 for a in archivos
                     if a.get("patched") and a.get("status") == "ok")
    no_escribible = sum(1 for a in archivos if a.get("patch_status") == "no_escribible")
    run = ImportRun(
        id=uuid4(), started_at=ahora, finished_at=ahora,
        files_scanned=len(fuentes), imported_count=materializados_ok,
        duplicate_count=saltados, unsorted_count=omitidos,
        error_count=errores + deriva,
        details={
            "kind": "export", "collection_id": str(collection.id),
            "collection_name": collection.name, "root": str(root),
            "manifest": str(manifiesto), "archivos": archivos,
            "omitidos": plan.omitidos, "colisiones": plan.colisiones,
            "deriva": deriva, "bytes_copiados": copiados, "mode": modo,
            "saltados": saltados,
        })
    db.add(run)
    await db.flush()
    return ResumenExportacion(
        run_id=str(run.id), collection_id=str(collection.id), destino=str(root / plan.folder),
        materializados=materializados_ok, omitidos=omitidos, colisiones=colisiones,
        deriva=deriva, errores=errores, bytes_copiados=copiados, archivos=archivos,
        saltados=saltados, modo=modo,
        carpetas_colisionadas=len(plan.carpetas_colision),
        parcheados=parcheados, patch_no_escribible=no_escribible)


async def historial_exportaciones(
    db: AsyncSession, collection_id: UUID, limit: int = 20,
) -> list[dict]:
    """Últimas exportaciones de esta colección (`ImportRun.details.kind=export`)."""
    filas = (await db.execute(
        select(ImportRun)
        .where(ImportRun.details["kind"].astext == "export")
        .where(ImportRun.details["collection_id"].astext == str(collection_id))
        .order_by(ImportRun.started_at.desc())
        .limit(limit)
    )).scalars().all()
    salida = []
    for run in filas:
        d = run.details or {}
        archivos = d.get("archivos") or []
        salida.append({
            "run_id": str(run.id),
            "fecha": run.started_at,
            "materializados": sum(1 for a in archivos if a.get("status") == "ok"),
            "saltados": int(d.get("saltados", 0)),
            "errores": int(run.error_count or 0),
            "modo": d.get("mode", ""),
        })
    return salida
