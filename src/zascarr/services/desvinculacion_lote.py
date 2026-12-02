# ruff: noqa: E501
"""Devolver un lote de vínculos erróneos a «Por revisar» (BL-VINC2): vista previa de solo lectura y confirmación en una transacción.

Contrato: `docs/design/especificacion-BL-VINC2.md`. Es la desvinculación de UN archivo (`services/desvinculacion.py`, BL-R1a) aplicada a
un lote del informe de vínculos dudosos (BL-VINC1), con una sola confirmación. **No añade reglas de escritura**: cada archivo pasa por
`aplicar_desvinculacion`, la misma sentencia de BL-R1a, con la misma `operacion_id` para todo el lote.

Qué hace la confirmación (recibe SOLO el token, una transacción, todo o nada): bloquea operación › serie (`FOR SHARE`) › archivos
(`FOR UPDATE`, por id) › números (`FOR SHARE`, por id); con las filas bloqueadas vuelve a comprobar que ninguna tiene una asignación
viva, que el estado de todas es el que se firmó y que el matcher de hoy sigue sin vincularlas a ese número; y desvincula cada una.

Lo que NO hace: no toca ficheros, rutas ni números (D1 de BL-R1a: el número se conserva y vuelve a figurar como «me falta»); no crea
series; no reasigna; no usa la red. Volver a vincular es la asignación de siempre, desde «Por revisar».
"""
from __future__ import annotations

import contextlib
import hashlib
import json
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from typing import Literal
from uuid import UUID, uuid4

import structlog
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.core.cohort import detectar_ordenes_de_lectura
from zascarr.core.matcher import MatchStatus, SeriesMatcher
from zascarr.models import File, Issue, ReadingProgress, Series, Wishlist, WishlistStatus
from zascarr.services.desvinculacion import (
    MENSAJE_CADUCADO,
    _asignacion_viva,
    _entrada_de,
    aplicar_desvinculacion,
    huella_de,
    procedencia_de,
)
from zascarr.services.tokens_revision import (
    MAX_ARCHIVOS_LOTE,
    SIN_PROCEDENCIA,
    LoteFirmado,
    crear_token_lote,
    verificar_token_lote,
)
from zascarr.services.vinculacion import (
    ConflictoDeBloqueoError,
    ResultadoInciertoError,
    TokenCaducadoError,
    TokenInvalidoError,
    _es_interbloqueo,
)
from zascarr.services.vinculos_dudosos import Informe

logger = structlog.get_logger()

__all__ = ["MAX_ARCHIVOS_LOTE", "ArchivoDelLote", "DesvinculacionDeLote", "NoElegible", "ResultadoLote", "VistaPreviaLote",
           "lotes_con_elegibles", "reproducen_con_el_matcher"]

VERSION_RESULTADO = 1
_ESPACIO_OPERACION = "desv_lote_op:"

#: Qué hace el matcher de hoy con unos archivos: los ids que volvería a vincular al MISMO número (R2.3).
Reproduce = Callable[[AsyncSession, list[UUID]], Awaitable[set[UUID]]]

#: Códigos de un archivo no elegible y de un resultado `omitido` (estables; el texto lo pone la pantalla).
MOTIVOS = ("no_vinculado", "otra_serie_ahora", "en_curso", "el_matcher_lo_enlazaria", "archivo_inexistente")
MENSAJES_OMITIDO = {
    "en_curso": "Ahora mismo ZascArr está trabajando con alguno de estos archivos. No se ha cambiado nada: prueba de nuevo en unos minutos.",
    "cambio_desde_la_vista_previa": "El grupo ha cambiado desde que lo revisaste. No se ha cambiado nada: ábrelo de nuevo.",
}


# ── Contrato de salida ───────────────────────────────────────────────────────────────────────────

class ArchivoDelLote(BaseModel):
    file_id: str
    nombre: str
    numero: str | None


class NoElegible(BaseModel):
    file_id: str
    nombre: str
    motivo: str


class VistaPreviaLote(BaseModel):
    serie_id: str
    serie_titulo: str
    puede_devolver: bool
    elegibles: list[ArchivoDelLote]
    no_elegibles: list[NoElegible]
    #: Números que se quedarían sin ningún archivo (siguen existiendo: vuelven a figurar como «me faltan»).
    numeros_sin_archivo: int
    lecturas: int
    deseados_abiertos: int
    #: Elegibles que no caben en esta confirmación (`MAX_ARCHIVOS_LOTE`): se tratan en otra.
    quedan_fuera_por_tope: int
    token: str | None


class ResultadoLote(BaseModel):
    """`devuelto` | `ya_devuelto` (repetición: el mismo resultado, sin escribir) | `omitido` con su motivo (no se escribió nada)."""
    version: int
    operacion_id: str
    resultado: Literal["devuelto", "ya_devuelto", "omitido"]
    motivo: str | None
    mensaje: str
    devueltos: int


# ── El matcher de hoy (R2.3) ─────────────────────────────────────────────────────────────────────

async def reproducen_con_el_matcher(db: AsyncSession, ids: list[UUID]) -> set[UUID]:
    """Los archivos que el matcher de hoy volvería a vincular al mismo número: se repite «parsear + decidir» como el importador
    (con la pista de cohorte de la carpeta completa), sin abrir ningún fichero."""
    from zascarr.services.importer import (  # import tardío: el importador es pesado
        decidir_por_nombre,
        parsear_nombre,
    )

    if not ids:
        return set()
    filas = (await db.execute(select(File.id, File.file_path, File.file_name, File.issue_id)
                              .where(File.id.in_(ids)))).all()
    carpetas = {str(PurePosixPath(f.file_path).parent) for f in filas}
    nombres: dict[str, list[str]] = {c: [] for c in carpetas}
    for carpeta in carpetas:
        hermanos = (await db.execute(select(File.file_path, File.file_name).where(
            File.is_missing.is_(False), File.file_path.startswith(carpeta + "/", autoescape=True)))).all()
        nombres[carpeta] = [n for ruta, n in hermanos if str(PurePosixPath(ruta).parent) == carpeta]
    pistas = {c: detectar_ordenes_de_lectura(n) for c, n in nombres.items()}
    matcher = SeriesMatcher(db)
    iguales: set[UUID] = set()
    for f in filas:
        if f.issue_id is None:
            continue
        path = Path(f.file_path)
        parsed, _aplicada = parsear_nombre(path, pistas[str(PurePosixPath(f.file_path).parent)].get(f.file_name))
        try:
            r = await decidir_por_nombre(
                matcher, SimpleNamespace(path=path, strong_candidate=False, comic_info=None), parsed)
        except Exception as exc:  # noqa: BLE001 — un nombre raro no para el lote; sin ruta en el log
            logger.warning("desvinculacion_lote.matcher_fallido", error=type(exc).__name__)
            continue
        if r.status in (MatchStatus.DIRECT, MatchStatus.FUZZY) and r.issue_id is not None and str(r.issue_id) == str(f.issue_id):
            iguales.add(f.id)
    return iguales


# ── Qué archivos de un lote son elegibles (R2) ───────────────────────────────────────────────────

def _huella_estado(f, vinculo_operacion: str) -> list[str]:
    return [str(f.id), str(f.issue_id), huella_de(f.file_path, f.file_size_bytes, f.sha256_hash), vinculo_operacion]


def _digest(estados: list[list[str]]) -> str:
    return hashlib.sha256(json.dumps(sorted(estados), ensure_ascii=False).encode()).hexdigest()


async def _clasificar(db: AsyncSession, serie_id: UUID, ids: Sequence[UUID], reproduce: Reproduce
                      ) -> tuple[list, list[NoElegible], dict]:
    """(filas elegibles, no elegibles, issues por id) de los archivos pedidos, solo con `SELECT`."""
    unicos = list(dict.fromkeys(ids))
    filas = {f.id: f for f in (await db.execute(select(
        File.id, File.file_name, File.file_path, File.file_size_bytes, File.sha256_hash, File.issue_id, File.metadata_,
    ).where(File.id.in_(unicos)))).all()} if unicos else {}
    issue_ids = {f.issue_id for f in filas.values() if f.issue_id is not None}
    issues = {i.id: i for i in (await db.execute(select(Issue.id, Issue.series_id, Issue.issue_number)
                                                 .where(Issue.id.in_(issue_ids)))).all()} if issue_ids else {}
    candidatos, no_elegibles = [], []
    for fid in unicos:
        f = filas.get(fid)
        if f is None:
            no_elegibles.append(NoElegible(file_id=str(fid), nombre="", motivo="archivo_inexistente"))
        elif f.issue_id is None or f.issue_id not in issues:
            no_elegibles.append(NoElegible(file_id=str(fid), nombre=f.file_name, motivo="no_vinculado"))
        elif str(issues[f.issue_id].series_id) != str(serie_id):
            no_elegibles.append(NoElegible(file_id=str(fid), nombre=f.file_name, motivo="otra_serie_ahora"))
        elif await _asignacion_viva(db, fid):
            no_elegibles.append(NoElegible(file_id=str(fid), nombre=f.file_name, motivo="en_curso"))
        else:
            candidatos.append(f)
    iguales = await reproduce(db, [f.id for f in candidatos]) if candidatos else set()
    elegibles = []
    for f in candidatos:
        if f.id in iguales:
            no_elegibles.append(NoElegible(file_id=str(f.id), nombre=f.file_name, motivo="el_matcher_lo_enlazaria"))
        else:
            elegibles.append(f)
    return elegibles, no_elegibles, issues


async def lotes_con_elegibles(db: AsyncSession, informe: Informe, reproduce: Reproduce | None = None) -> set[tuple[str, str]]:
    """Las claves `(serie_id, carpeta)` de los lotes del informe con al menos un archivo elegible (R1). Solo lectura."""
    reproduce = reproduce or reproducen_con_el_matcher
    con: set[tuple[str, str]] = set()
    for lote in informe.lotes:
        try:
            ids = [UUID(m.archivo_id) for m in lote.archivos]
            elegibles, _, _ = await _clasificar(db, UUID(lote.serie_id), ids, reproduce)
        except ValueError:
            continue
        if elegibles:
            con.add((lote.serie_id, lote.carpeta))
    return con


# ── Servicio ─────────────────────────────────────────────────────────────────────────────────────

class DesvinculacionDeLote:
    def __init__(self, db: AsyncSession, *, secret: str, ahora: float | None = None, reproduce: Reproduce | None = None):
        self._db = db
        self._secret = secret
        self._ahora = ahora
        self._reproduce = reproduce or reproducen_con_el_matcher
        self._commit_pedido = False         # tras pedir el `commit` ya no se puede afirmar que no hubo cambios

    # ── Vista previa (solo lectura) ──────────────────────────────────────────────────────────────

    async def previsualizar(self, serie_id: UUID, archivo_ids: Sequence[UUID]) -> VistaPreviaLote:
        """Qué pasaría si se devolvieran a «Por revisar» los archivos elegibles de este lote, SIN hacerlo: solo `SELECT`, sin
        candados, sin `commit`, sin `stat` ni lectura de ficheros. Emite el token solo si hay algo que devolver."""
        db = self._db
        titulo = (await db.execute(select(Series.title).where(Series.id == serie_id))).scalar_one_or_none() or ""
        elegibles, no_elegibles, issues = await _clasificar(db, serie_id, archivo_ids, self._reproduce)
        elegibles.sort(key=lambda f: (f.file_name, str(f.id)))
        incluidos, fuera = elegibles[:MAX_ARCHIVOS_LOTE], elegibles[MAX_ARCHIVOS_LOTE:]
        numeros = {f.issue_id for f in incluidos}
        sin_archivo = lecturas = abiertos = 0
        if numeros:
            totales = dict((await db.execute(select(File.issue_id, func.count()).where(File.issue_id.in_(numeros))
                                             .group_by(File.issue_id))).all())
            dentro = Counter(f.issue_id for f in incluidos)
            sin_archivo = sum(1 for i, n in dentro.items() if totales.get(i, 0) == n)
            lecturas = (await db.execute(select(func.count()).select_from(ReadingProgress)
                                         .where(ReadingProgress.issue_id.in_(numeros)))).scalar_one()
            abiertos = (await db.execute(select(func.count()).select_from(Wishlist).where(
                Wishlist.issue_id.in_(numeros),
                Wishlist.status.notin_([WishlistStatus.IMPORTED, WishlistStatus.DOWNLOADED, WishlistStatus.RETIRADO])))).scalar_one()
        token = None
        if incluidos:
            estados = [_huella_estado(f, self._operacion_del_vinculo(f, issues)) for f in incluidos]
            token = crear_token_lote(LoteFirmado(
                serie_id=str(serie_id), archivos=tuple(sorted(str(f.id) for f in incluidos)), digest=_digest(estados),
                operacion=str(uuid4())), self._secret, ahora=self._ahora)
        return VistaPreviaLote(
            serie_id=str(serie_id), serie_titulo=titulo, puede_devolver=bool(incluidos),
            elegibles=[ArchivoDelLote(file_id=str(f.id), nombre=f.file_name, numero=issues[f.issue_id].issue_number)
                       for f in incluidos],
            no_elegibles=no_elegibles, numeros_sin_archivo=sin_archivo, lecturas=lecturas, deseados_abiertos=abiertos,
            quedan_fuera_por_tope=len(fuera), token=token)

    @staticmethod
    def _operacion_del_vinculo(f, issues: dict) -> str:
        vinculo = procedencia_de(f.metadata_, issues[f.issue_id].series_id)
        return str(UUID(vinculo["operacion_id"])) if vinculo is not None else SIN_PROCEDENCIA

    # ── Confirmación ─────────────────────────────────────────────────────────────────────────────

    async def confirmar(self, token: str) -> ResultadoLote:
        firmado = verificar_token_lote(token, self._secret, ahora=self._ahora, ignorar_caducidad=True)
        if firmado is None:
            raise TokenInvalidoError("El token no es válido: repite la vista previa.")
        vigente = verificar_token_lote(token, self._secret, ahora=self._ahora) is not None
        try:
            return await self._en_transaccion(firmado, vigente)
        except BaseException as e:
            with contextlib.suppress(Exception):
                await self._db.rollback()
            if self._commit_pedido and isinstance(e, Exception):
                raise ResultadoInciertoError("No se pudo confirmar si se devolvió el grupo.") from None
            if isinstance(e, DBAPIError) and _es_interbloqueo(e):
                raise ConflictoDeBloqueoError("Otra operación coincidió; repite la confirmación.") from None
            raise

    async def _en_transaccion(self, firmado: LoteFirmado, vigente: bool) -> ResultadoLote:
        db = self._db
        ids = sorted(UUID(a) for a in firmado.archivos)
        serie_id = UUID(firmado.serie_id)

        # 1. La operación: doble envío, repetición y reintento se serializan aquí.
        await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k || :o, 0))"),
                         {"k": _ESPACIO_OPERACION, "o": firmado.operacion})

        # 2. ¿Ya se devolvió con esta operación? El comprobante es la entrada del historial de cada archivo.
        previos = (await db.execute(select(File.id, File.metadata_).where(File.id.in_(ids)))).all()
        hechos = sum(1 for f in previos if _entrada_de(f.metadata_, firmado.operacion) is not None)
        if hechos:
            return await self._sin_escribir(firmado, "ya_devuelto", None, hechos,
                                            "Ya estaban devueltos: los archivos están en «Por revisar».")
        if not vigente:
            raise TokenCaducadoError(MENSAJE_CADUCADO, puede_haberse_aplicado=False)

        # 3. Serie `FOR SHARE`.
        if (await db.execute(select(Series.id).where(Series.id == serie_id).with_for_update(read=True))).first() is None:
            return await self._sin_escribir(firmado, "omitido", "cambio_desde_la_vista_previa")

        # 4. Archivos `FOR UPDATE` (por id); con las filas bloqueadas se vuelve a comprobar TODO.
        filas = (await db.execute(select(
            File.id, File.file_name, File.file_path, File.file_size_bytes, File.sha256_hash, File.issue_id, File.metadata_,
            File.metadata_source).where(File.id.in_(ids)).order_by(File.id).with_for_update())).all()
        if len(filas) != len(ids) or any(f.issue_id is None for f in filas):
            return await self._sin_escribir(firmado, "omitido", "cambio_desde_la_vista_previa")
        for f in filas:
            if await _asignacion_viva(db, f.id):
                return await self._sin_escribir(firmado, "omitido", "en_curso")

        # 5. Números `FOR SHARE` (por id): siguen siendo de la serie que se vio.
        numeros = sorted({f.issue_id for f in filas})
        issues = {i.id: i for i in (await db.execute(select(Issue.id, Issue.series_id, Issue.issue_number, Issue.format)
                                                     .where(Issue.id.in_(numeros)).order_by(Issue.id)
                                                     .with_for_update(read=True))).all()}
        if len(issues) != len(numeros) or any(str(i.series_id) != firmado.serie_id for i in issues.values()):
            return await self._sin_escribir(firmado, "omitido", "cambio_desde_la_vista_previa")
        estados = [_huella_estado(f, self._operacion_del_vinculo(f, issues)) for f in filas]
        if _digest(estados) != firmado.digest:
            return await self._sin_escribir(firmado, "omitido", "cambio_desde_la_vista_previa")
        if await self._reproduce(db, [f.id for f in filas]):          # el matcher de hoy ya no piensa lo mismo
            return await self._sin_escribir(firmado, "omitido", "cambio_desde_la_vista_previa")

        # 6. Una sentencia por archivo (la de BL-R1a), todas con la misma operación; todo o nada.
        fecha = self._fecha()
        for f in filas:
            issue = issues[f.issue_id]
            vinculo = procedencia_de(f.metadata_, issue.series_id)
            await aplicar_desvinculacion(
                db, file_id=f.id, issue_id=f.issue_id, vinculo=vinculo, metadata_=f.metadata_,
                metadata_source=f.metadata_source, issue_numero=issue.issue_number, issue_formato=issue.format.value,
                serie_id=firmado.serie_id, operacion_id=firmado.operacion, fecha=fecha)
        resultado = ResultadoLote(
            version=VERSION_RESULTADO, operacion_id=firmado.operacion, resultado="devuelto", motivo=None,
            mensaje=f"{len(filas)} archivos devueltos a «Por revisar».", devueltos=len(filas))
        logger.info("desvinculacion_lote.devuelto", operacion=firmado.operacion, archivos=len(filas))   # sin rutas ni nombres
        self._commit_pedido = True
        await db.commit()
        return resultado

    # ── Resultados que no escriben ───────────────────────────────────────────────────────────────

    async def _sin_escribir(self, firmado: LoteFirmado, resultado: Literal["ya_devuelto", "omitido"], motivo: str | None,
                            devueltos: int = 0, mensaje: str | None = None) -> ResultadoLote:
        await self._db.commit()          # (solo suelta los candados: aquí no se escribió nada)
        return ResultadoLote(
            version=VERSION_RESULTADO, operacion_id=firmado.operacion, resultado=resultado, motivo=motivo,
            mensaje=mensaje or MENSAJES_OMITIDO.get(motivo or "", "No se ha cambiado nada."), devueltos=devueltos)

    def _fecha(self) -> str:
        t = self._ahora if self._ahora is not None else datetime.now(UTC).timestamp()
        return datetime.fromtimestamp(t, UTC).isoformat()
