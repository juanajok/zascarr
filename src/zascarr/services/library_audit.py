"""
LibraryAudit — B16: informe de la biblioteca física ANTES de adoptarla.

Estrictamente de SOLO LECTURA: no borra, no mueve, no renombra y no
registra nada en el catálogo. Su único producto es un informe. La
decisión de qué copia se queda es del coleccionista, nunca del sistema
— que es justo lo que el dedupe silencioso por SHA256 del importador le
quitaba sin avisar (dos carpetas con el mismo tebeo, una gana por orden
alfabético y la otra desaparece del informe como "duplicado").

Qué detecta, con el vocabulario del coleccionista:
  - mismo contenido        → SHA256 idéntico: es el mismo archivo dos veces
  - misma obra, otra copia → mismo título+número, contenido distinto
                             (otra release, otra calidad, otro idioma)
  - carpeta repetida       → dos carpetas con el mismo conjunto de tebeos
  - carpeta vacía          → ni un tebeo en toda la rama
  - no reconocido          → parece un tebeo pero el sistema no lo trata
                             como tal (`.rar` suelto, doble extensión
                             ".cbr.zip") — ver RF-02 de la especificación
                             del parser. Nunca se amplía `COMIC_EXTS` para
                             "solucionarlo": un `.rar` cualquiera podría no
                             ser un tebeo, y abrir archivos dentro de
                             archivos es justo la clase de sorpresa que
                             esta pantalla existe para evitar. Se avisa
                             en vez de adivinar.
  - leído como ZIP         → un `.cbr`/`.cb7` que por dentro es un `.cbz`
                             (#328). Solo informa: no es un hallazgo.

Coste en la Pi (restricción dura, CLAUDE.md §1): hashear 2000 CBR de
~150MB serían ~300GB de lectura. Dos decisiones evitan eso:
  1. Solo se hashean los archivos que COMPARTEN TAMAÑO con algún otro:
     dos ficheros de distinto tamaño no pueden ser idénticos, así que
     los tamaños únicos no se leen jamás. En una biblioteca sana eso
     deja fuera casi todo.
  2. El hash va en streaming (`sha256_streaming`, compartido con el
     triage): la memoria no depende del tamaño del fichero. (Hasta
     2026-10-01 el triage cargaba el CBZ entero en RAM; ya no.)
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.core.formato_contenedor import (
    aviso_de_extension,
    aviso_de_formato,
    clasificar_zip,
    firma_de,
    tratamiento,
)
from zascarr.core.importer_triage import sha256_streaming
from zascarr.core.matcher import normalize_title
from zascarr.models import ClaseZip, ImportRun, Tratamiento
from zascarr.services.importer import COMIC_EXTS
from zascarr.services.raices import FotoDeRaices
from zascarr.utils.fs import buscar_por_extension, listar_comics
from zascarr.utils.naming import parse_comic_filename

logger = structlog.get_logger()

# Dos carpetas se consideran "la misma" si comparten al menos este
# porcentaje de la más pequeña. No se exige identidad: el caso real de
# "La Tempestad 01-06 sueltos + los mismos dentro de [Completo]" es un
# subconjunto perfecto, y "Graphic Novels/Carlos Gimenez" vs "Tebeos/
# Carlos Giménez" se solapa de forma parcial pero inequívoca.
UMBRAL_SOLAPE_CARPETA = 0.5
MIN_ARCHIVOS_COMUNES = 2


def _fuera_de_zascarr(ruta: Path) -> bool:
    """#564: `.zascarr` (cuarentena/diario de conversión) no es biblioteca."""
    return ".zascarr" not in ruta.parts


@dataclass
class MismoContenido:
    """SHA256 idéntico: literalmente el mismo archivo en varios sitios."""
    sha256: str
    size_bytes: int
    rutas: list[str]

    @property
    def bytes_recuperables(self) -> int:
        """Lo que se liberaría quedándose con UNA copia. Es informativo:
        esta clase no borra nada ni sugiere cuál."""
        return self.size_bytes * (len(self.rutas) - 1)


@dataclass
class MismaObraOtraCopia:
    """Mismo título+número aparente pero contenido distinto: otra
    release, otra calidad o otro idioma. NO es un duplicado a eliminar
    — puede ser deliberado (el integral y las grapas sueltas)."""
    obra: str
    rutas: list[str]


@dataclass
class CarpetaRepetida:
    ruta_a: str
    ruta_b: str
    comunes: int
    solo_en_a: int
    solo_en_b: int

    @property
    def es_subconjunto(self) -> bool:
        """Una contiene a la otra entera: el caso más claro de "esta
        carpeta sobra" (pero decide el coleccionista)."""
        return self.solo_en_a == 0 or self.solo_en_b == 0


@dataclass
class CarpetaVacia:
    ruta: str
    subcarpetas: int


@dataclass
class NoReconocido:
    """Un archivo que, a ojo, es un tebeo — pero ZascArr no lo trata como
    tal (RF-02). El motivo es siempre concreto, nunca "formato raro"."""
    ruta: str
    motivo: str


# Contenedores comprimidos genéricos que a veces esconden un cómic sin
# haberlo re-empaquetado a un formato reconocido. `.rar` es el caso real
# más frecuente (packs de la escena que no llegaron a re-encapsularse
# como .cbr); `.7z` aparece con menos frecuencia pero con el mismo motivo.
# #307: `.tar` y `.cbt` también se avisan (antes: silencio)
CONTENEDORES_NO_SOPORTADOS = {".rar", ".7z", ".tar", ".cbt"}



@dataclass
class AuditReport:
    started_at: datetime
    finished_at: datetime | None = None
    files_scanned: int = 0
    files_hashed: int = 0
    bytes_hashed: int = 0
    mismo_contenido: list[MismoContenido] = field(default_factory=list)
    misma_obra: list[MismaObraOtraCopia] = field(default_factory=list)
    carpetas_repetidas: list[CarpetaRepetida] = field(default_factory=list)
    carpetas_vacias: list[CarpetaVacia] = field(default_factory=list)
    no_reconocidos: list[NoReconocido] = field(default_factory=list)
    leidos_como_zip: list[str] = field(default_factory=list)   # informativo: no es un hallazgo

    @property
    def bytes_recuperables(self) -> int:
        return sum(d.bytes_recuperables for d in self.mismo_contenido)

    @property
    def hay_hallazgos(self) -> bool:
        return bool(self.mismo_contenido or self.misma_obra
                    or self.carpetas_repetidas or self.carpetas_vacias
                    or self.no_reconocidos)


class LibraryAudit:
    """Solo lectura. No recibe nada que pueda mutar el disco."""

    def __init__(self, db: AsyncSession):
        self._db = db
        self._library: Path = get_settings().library_path
        self._raices_paths: list[Path] = [self._library]

    @property
    def _rutas_de_escaneo(self) -> list[Path]:
        """Compatibilidad con dobles creados por `__new__` en pruebas."""
        return list(getattr(self, "_raices_paths", None) or [self._library])

    async def _cargar_raices(self) -> None:
        """Corta C: la auditoría recorre las raíces habilitadas, no una sola."""
        if not isinstance(self._db, AsyncSession):
            return
        try:
            foto = await FotoDeRaices.cargar(self._db)
            rutas = [Path(r.path) for r in foto.raices if bool(getattr(r, "enabled", True))]
            if rutas and any(str(self._library) == str(r) for r in rutas):
                self._raices_paths = rutas
        except Exception:  # noqa: BLE001 — una BD no disponible no inventa raíces
            logger.warning("library_audit.raices_no_disponibles", exc_info=False)

    async def run(self) -> AuditReport:
        report = AuditReport(started_at=datetime.now(UTC))
        # TODO el análisis es E/S de disco síncrona (listar, `stat`, hash en
        # streaming): en una biblioteca en red (160 GB en SMB, 2026-10-01) corría
        # en el bucle de eventos y dejaba la app sin responder durante minutos,
        # con el contenedor en `unhealthy`. Un solo salto a un hilo para todo el
        # análisis; solo persistir toca la BD y se queda en el bucle.
        await self._cargar_raices()
        if not await asyncio.to_thread(
                lambda: any(p.is_dir() for p in self._rutas_de_escaneo)):
            report.finished_at = datetime.now(UTC)
            return report

        await asyncio.to_thread(self._analizar, report)

        report.finished_at = datetime.now(UTC)
        # BL-UX15: una revisión sin archivos (carpeta vacía o disco sin montar) no es un informe:
        # guardarla ocultaba el último real y dejaba a Inicio diciendo «había 0 tebeos».
        if report.files_scanned:
            await self._persistir(report)
        return report

    def _analizar(self, report: AuditReport) -> None:
        """Parte síncrona de `run`: sin BD, así que es segura en un hilo."""
        archivos = self._listar_comics()
        report.files_scanned = len(archivos)

        self._detectar_mismo_contenido(archivos, report)
        self._detectar_misma_obra(archivos, report)
        self._detectar_carpetas_repetidas(archivos, report)
        self._detectar_carpetas_vacias(report)
        self._detectar_no_reconocidos(report)

    # ── Recolección ──────────────────────────────────────────────────

    def _listar_comics(self) -> list[tuple[Path, int]]:
        """(ruta, tamaño) de cada cómic, deduplicado por inodo — dos
        rutas que son el mismo inodo (hardlink, o el mismo disco montado
        dos veces) no son dos tebeos, es el mismo. Mismo criterio que
        Importer.scan_and_import."""
        archivos: list[tuple[Path, int]] = []
        for f in listar_comics(self._rutas_de_escaneo, COMIC_EXTS):
            try:
                archivos.append((f, f.stat().st_size))
            except OSError:
                continue
        return archivos

    # ── Detectores ───────────────────────────────────────────────────

    def _detectar_mismo_contenido(
        self, archivos: list[tuple[Path, int]], report: AuditReport
    ) -> None:
        por_tamano: dict[int, list[Path]] = defaultdict(list)
        for ruta, size in archivos:
            por_tamano[size].append(ruta)

        por_hash: dict[str, tuple[int, list[Path]]] = {}
        for size, rutas in por_tamano.items():
            if len(rutas) < 2:
                continue  # tamaño único: imposible que sea idéntico a otro
            for ruta in rutas:
                try:
                    digest = sha256_streaming(ruta)
                except OSError as exc:
                    try:
                        inodo = ruta.stat(follow_symlinks=False).st_ino
                    except OSError:
                        inodo = None
                    logger.warning("library_audit.hash_failed", inodo=inodo,
                                   formato=ruta.suffix.lstrip(".") or "sin_extension",
                                   error_tipo=type(exc).__name__)
                    continue
                report.files_hashed += 1
                report.bytes_hashed += size
                por_hash.setdefault(digest, (size, []))[1].append(ruta)

        report.mismo_contenido = [
            MismoContenido(sha256=digest, size_bytes=size,
                            rutas=sorted(str(r) for r in rutas))
            for digest, (size, rutas) in por_hash.items()
            if len(rutas) > 1
        ]
        report.mismo_contenido.sort(key=lambda d: d.bytes_recuperables, reverse=True)

    def _detectar_misma_obra(
        self, archivos: list[tuple[Path, int]], report: AuditReport
    ) -> None:
        """Mismo título+número, contenido distinto. Se excluyen los que ya
        salieron como 'mismo contenido': ahí no hay nada que comparar."""
        ya_reportadas = {r for d in report.mismo_contenido for r in d.rutas}

        por_obra: dict[str, list[Path]] = defaultdict(list)
        for ruta, _ in archivos:
            if str(ruta) in ya_reportadas:
                continue
            parsed = parse_comic_filename(ruta.name)
            if not parsed.series or not parsed.issue_number:
                continue  # sin número no se puede afirmar que sean la misma obra
            clave = f"{normalize_title(parsed.series)} #{parsed.issue_number}"
            if clave.startswith("#"):
                continue
            por_obra[clave].append(ruta)

        report.misma_obra = [
            MismaObraOtraCopia(obra=clave, rutas=sorted(str(r) for r in rutas))
            for clave, rutas in sorted(por_obra.items())
            if len(rutas) > 1
        ]

    def _detectar_carpetas_repetidas(
        self, archivos: list[tuple[Path, int]], report: AuditReport
    ) -> None:
        por_carpeta: dict[Path, set[str]] = defaultdict(set)
        for ruta, _ in archivos:
            por_carpeta[ruta.parent].add(ruta.name)

        carpetas = sorted(por_carpeta)
        repetidas: list[CarpetaRepetida] = []
        for i, a in enumerate(carpetas):
            for b in carpetas[i + 1:]:
                comunes = por_carpeta[a] & por_carpeta[b]
                if len(comunes) < MIN_ARCHIVOS_COMUNES:
                    continue
                menor = min(len(por_carpeta[a]), len(por_carpeta[b]))
                if len(comunes) / menor < UMBRAL_SOLAPE_CARPETA:
                    continue
                repetidas.append(CarpetaRepetida(
                    ruta_a=str(a), ruta_b=str(b), comunes=len(comunes),
                    solo_en_a=len(por_carpeta[a] - comunes),
                    solo_en_b=len(por_carpeta[b] - comunes),
                ))
        repetidas.sort(key=lambda c: c.comunes, reverse=True)
        report.carpetas_repetidas = repetidas

    def _detectar_carpetas_vacias(self, report: AuditReport) -> None:
        """Ni un cómic en toda la rama. Se reporta solo la carpeta MÁS
        ALTA de cada rama vacía: con `Comics/Hellboy` y sus 20
        subcarpetas igual de vacías, informar de las 21 es ruido que
        esconde el hallazgo ("puede que falte contenido aquí")."""
        vacias: list[CarpetaVacia] = []
        for raiz in self._rutas_de_escaneo:
            for carpeta in sorted(d for d in raiz.rglob("*")
                                  if d.is_dir() and _fuera_de_zascarr(d)):
                if any(carpeta.is_relative_to(Path(v.ruta)) for v in vacias):
                    continue
                if self._tiene_algun_comic(carpeta):
                    continue
                subcarpetas = sum(1 for _ in carpeta.rglob("*") if _.is_dir())
                vacias.append(CarpetaVacia(ruta=str(carpeta), subcarpetas=subcarpetas))
        report.carpetas_vacias = vacias

    def _tiene_algun_comic(self, carpeta: Path) -> bool:
        return next(buscar_por_extension(carpeta, COMIC_EXTS), None) is not None

    def _detectar_no_reconocidos(self, report: AuditReport) -> None:
        """RF-02: dos formas concretas de "parece un tebeo, no lo es para
        ZascArr" — nunca un intento de adivinar formatos nuevos."""
        hallados: list[NoReconocido] = []
        for raiz in self._rutas_de_escaneo:
            for f in buscar_por_extension(raiz, CONTENEDORES_NO_SOPORTADOS):
                hallados.append(NoReconocido(
                    ruta=str(f),
                    motivo=aviso_de_extension(f.suffix.lower()),
                ))

        comic_exts_lower = {e.lower() for e in COMIC_EXTS}
        for raiz in self._rutas_de_escaneo:
            for f in raiz.rglob("*"):
                if not f.is_file():
                    continue
                # Doble extensión: "Las guerras....cbr.zip" — el sufijo final
                # (".zip") no es de cómic, pero el que queda debajo SÍ lo es. La
                # búsqueda por extensión no lo encuentra porque el nombre no TERMINA
                # en una de cómic — por eso hace falta este barrido aparte.
                suffixes = [s.lower() for s in f.suffixes]
                if len(suffixes) >= 2 and suffixes[-1] not in comic_exts_lower \
                        and suffixes[-2] in comic_exts_lower:
                    hallados.append(NoReconocido(
                        ruta=str(f),
                        motivo=f"doble extensión ({''.join(f.suffixes[-2:])}), sin descomprimir",
                    ))

        # #307: por CONTENIDO (≤ 512 B de cada fichero y, en un .cbr/.cb7 que es un ZIP, su índice;
        # solo lectura). Nunca se renombra ni se registra nada.
        leidos_como_zip: list[str] = []
        ya = {h.ruta for h in hallados}
        for raiz in self._rutas_de_escaneo:
            for f in raiz.rglob("*"):
                if not f.is_file() or not _fuera_de_zascarr(f) or f.name.startswith(".") \
                        or str(f) in ya:
                    continue
                ext = f.suffix.lower()
                if ext not in ("", ".cbz", ".cbr", ".cb7"):
                    continue
                firma = firma_de(f)
                que_hacer = tratamiento(ext, firma)
                if que_hacer is Tratamiento.AVISAR:
                    hallados.append(NoReconocido(
                        ruta=str(f), motivo=aviso_de_formato(ext, firma)))
                elif (que_hacer is Tratamiento.LEER_COMO_ZIP and ext != ".cbz"
                        and clasificar_zip(f).clase is ClaseZip.TEBEO):
                    leidos_como_zip.append(str(f))

        report.no_reconocidos = sorted(hallados, key=lambda n: n.ruta)
        report.leidos_como_zip = sorted(leidos_como_zip)

    # ── Persistencia del informe (no del catálogo) ───────────────────

    async def _persistir(self, report: AuditReport) -> None:
        """Se reutiliza import_runs con kind="audit" (mismo patrón que
        kind="adoption" de B11). Las listas se recortan: un informe con
        miles de entradas no cabe razonablemente en una fila y la UI
        tampoco lo pintaría — los contadores sí son completos."""
        tope = 200
        self._db.add(ImportRun(
            started_at=report.started_at,
            finished_at=report.finished_at,
            files_scanned=report.files_scanned,
            imported_count=0,
            duplicate_count=len(report.mismo_contenido),
            unsorted_count=len(report.misma_obra),
            error_count=0,
            details={
                "kind": "audit",
                "files_hashed": report.files_hashed,
                "bytes_hashed": report.bytes_hashed,
                "bytes_recuperables": report.bytes_recuperables,
                "truncado": any(len(x) > tope for x in (
                    report.mismo_contenido, report.misma_obra,
                    report.carpetas_repetidas, report.carpetas_vacias,
                    report.no_reconocidos)),
                "mismo_contenido": [
                    {"sha256": d.sha256, "size_bytes": d.size_bytes, "rutas": d.rutas}
                    for d in report.mismo_contenido[:tope]
                ],
                "misma_obra": [
                    {"obra": d.obra, "rutas": d.rutas} for d in report.misma_obra[:tope]
                ],
                "carpetas_repetidas": [
                    {"ruta_a": c.ruta_a, "ruta_b": c.ruta_b, "comunes": c.comunes,
                     "solo_en_a": c.solo_en_a, "solo_en_b": c.solo_en_b}
                    for c in report.carpetas_repetidas[:tope]
                ],
                "carpetas_vacias": [
                    {"ruta": c.ruta, "subcarpetas": c.subcarpetas}
                    for c in report.carpetas_vacias[:tope]
                ],
                "no_reconocidos": [
                    {"ruta": n.ruta, "motivo": n.motivo}
                    for n in report.no_reconocidos[:tope]
                ],
                "leidos_como_zip": report.leidos_como_zip[:tope],
                "total_leidos_como_zip": len(report.leidos_como_zip),
            },
        ))
        await self._db.flush()
