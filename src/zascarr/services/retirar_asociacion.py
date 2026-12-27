# ruff: noqa: E501
"""Retirar SOLO la identidad de una fuente, con historial y sin tocar nada más (#129 C).

La columna es la autoridad; la entrada activa de `metadata.asociaciones` pasa a
`metadata.asociaciones_historial` con `previo` y `deshecho`. Además, los ids de número de esa
fuente se retiran y se conservan en `metadata.ids_numero_retirados` (nunca quedan huérfanos en
silencio). No se consulta ninguna fuente, no se tocan archivos, otras fuentes, `metadata_source`
ni `locked_fields`.
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.models import Issue, MetadataSource, Series, VinculacionOperacion
from zascarr.services.asociacion_fuente import (
    _CLAVES_ENTRADA,
    _columna,
    _entrada_valida,
    _metadata,
    _nombre,
    _valor,
)
from zascarr.services.tokens_revision import (
    TTL_SEGUNDOS,
    RetirarAsociacionFirmada,
    crear_token_retirar_asociacion,
    id_canonico,
    verificar_token_retirar_asociacion,
)
from zascarr.services.vinculacion import (
    LOTE_DE_PURGA,
    RETENCION_HORAS,
    ConflictoDeBloqueoError,
    ResultadoInciertoError,
    TokenInvalidoError,
    _es_interbloqueo,
)

VERSION_RESULTADO = 1
TIPO_INFORME = "retirar_asociacion"
_ESPACIO_OPERACION = "ret_asoc_op:"
MENSAJES = {
    "propuesta_desactualizada": "La asociación cambió desde que abriste la vista previa. No se ha retirado nada; vuelve a revisarla.",
    "serie_inexistente": "Esta serie ya no está en tu biblioteca.",
    "conflicto_operacion": "El identificador de esta operación ya está ocupado. No se ha cambiado nada.",
    "conflicto_de_bloqueo": "Otra operación coincidió con esta. No se ha cambiado nada.",
}
#: H2: dentro de la retención no hay comprobante/historial, pero sí consta que no se aplicó.
MENSAJE_CADUCADO_SIN_APLICAR = (
    "Han pasado más de 15 minutos y esta confirmación no llegó a aplicarse: no se ha retirado "
    "nada. Vuelve a revisar la ficha."
)
MENSAJE_CADUCADO_SIN_INFORME = (
    "Han pasado más de 15 minutos y ya no se conserva el registro de esta operación: no se puede "
    "saber si llegó a retirarse. Vuelve a revisar la ficha para ver el estado actual."
)
_CLAVES_HISTORIAL = _CLAVES_ENTRADA | {"deshecho", "previo", "procedencia"}


@dataclass(frozen=True)
class VistaPreviaRetirar:
    serie_id: str
    titulo: str
    fuente: str
    id_externo: str | None
    anio: int | None
    fecha: str | None
    procedencia: str
    estado: str
    mensaje: str
    token: str | None = None


@dataclass
class ResultadoRetirarAsociacion:
    version: int
    tipo: str
    operacion_id: str
    series_id: str
    resultado: Literal["retirada", "ya_retirada", "omitida"]
    motivo: str | None
    mensaje: str
    repetida: bool = False
    fuente: str | None = None
    id_externo: str | None = None
    titulo: str | None = None
    fecha: str | None = None
    efectos: dict = field(default_factory=dict)

    @property
    def codigo(self) -> str:
        return self.motivo or self.resultado

    @property
    def nombre_fuente(self) -> str:
        return _nombre(self.fuente) if self.fuente else "la web"


def huella_de_asociacion_actual(serie: Series, fuente: str) -> str:
    """Huella de SOLO la fuente C: columna + entrada activa válida (o null)."""
    col = _columna(fuente)
    meta = serie.metadata_ if isinstance(serie.metadata_, dict) else {}
    activas = meta.get("asociaciones") if isinstance(meta.get("asociaciones"), list) else []
    activa = None
    for e in activas:
        if isinstance(e, dict) and e.get("fuente") == fuente and not e.get("deshecho"):
            activa = {k: e.get(k) for k in sorted(e)}
            break
    datos = {
        "version": 1, "serie_id": str(serie.id), "fuente": fuente,
        "id_externo": (str(getattr(serie, col)) if getattr(serie, col) is not None else None),
        "activa": activa,
    }
    return hashlib.sha256(json.dumps(
        datos, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _fecha(valor: object) -> str | None:
    if not isinstance(valor, str):
        return None
    try:
        f = datetime.fromisoformat(valor)
    except ValueError:
        return None
    return f.date().isoformat() if f.tzinfo else None


def _historial_valido(entrada: dict) -> bool:
    """H8: una entrada del historial solo acredita una retirada si su forma es válida.

    El historial de C es «entrada activa + deshecho + previo»; las entradas
    inválidas/marcadas como `procedencia: "invalida"` no se usan como evidencia.
    """
    if not isinstance(entrada, dict) or not set(entrada) <= _CLAVES_HISTORIAL:
        return False
    if not set(entrada) >= _CLAVES_ENTRADA:
        return False
    deshecho = entrada.get("deshecho")
    if not isinstance(deshecho, dict) or not isinstance(entrada.get("previo"), dict):
        return False
    try:
        UUID(str(deshecho.get("operacion_id")))
        fecha = datetime.fromisoformat(str(deshecho.get("fecha")))
    except (ValueError, TypeError):
        return False
    if fecha.tzinfo is None or not isinstance(deshecho.get("motivo"), str):
        return False
    procedencia = entrada.get("procedencia")
    if procedencia == "invalida":
        return False
    if procedencia == "desconocida":
        return (entrada.get("origen") == "desconocida"
                and entrada.get("fecha") is None
                and id_canonico(str(entrada.get("fuente")), entrada.get("id_externo"))
                == entrada.get("id_externo"))
    base = {k: entrada.get(k) for k in _CLAVES_ENTRADA}
    return _entrada_valida(base)


class RetirarAsociacionDeFuente:
    def __init__(self, db: AsyncSession, *, secret: str, ahora: float | None = None):
        self._db = db
        self._secret = secret
        self._ahora = ahora
        self._commit_pedido = False

    def _fecha(self) -> str:
        return datetime.fromtimestamp(self._ahora if self._ahora is not None else time.time(),
                                      UTC).isoformat()

    async def previsualizar(self, series_id: UUID,
                            fuente: MetadataSource) -> VistaPreviaRetirar:
        serie = (await self._db.execute(select(Series).where(Series.id == series_id))).scalar_one_or_none()
        if serie is None:
            raise LookupError("serie inexistente")
        col = _columna(fuente.value)
        actual = getattr(serie, col)
        active = None
        meta = serie.metadata_ if isinstance(serie.metadata_, dict) else {}
        for e in (meta.get("asociaciones") or []):
            if isinstance(e, dict) and e.get("fuente") == fuente.value:
                active = e
                break
        if actual is None:
            return VistaPreviaRetirar(
                str(serie.id), serie.title, fuente.value, None, serie.start_year, None,
                "no registrada", "ya_retirada",
                "No se ha cambiado nada: esa ficha ya no estaba asociada.")
        token = crear_token_retirar_asociacion(RetirarAsociacionFirmada(
            version=1, entidad="serie", fuente=fuente.value, id_externo=str(actual),
            huella=huella_de_asociacion_actual(serie, fuente.value),
            operacion=str(uuid4()), serie_id=str(serie.id)), self._secret,
            ahora=self._ahora)
        return VistaPreviaRetirar(
            str(serie.id), serie.title, fuente.value, str(actual), serie.start_year,
            _fecha(active.get("fecha")) if isinstance(active, dict) else None,
            "registrada" if active is not None else "no registrada", "ok",
            "Vas a quitar la ficha de esta serie. No se borra nada.", token)

    async def confirmar(self, token: str, *, serie_esperada: UUID | str | None = None) -> ResultadoRetirarAsociacion:
        firmada = verificar_token_retirar_asociacion(
            token, self._secret, ahora=self._ahora, ignorar_caducidad=True)
        if firmada is None:
            raise TokenInvalidoError("La propuesta no es válida: vuelve a revisar la ficha.")
        if serie_esperada is not None and firmada.serie_id != str(serie_esperada):
            raise TokenInvalidoError(
                "La propuesta pertenece a otra serie; no se ha retirado nada. Vuelve a abrirla "
                "desde su serie.")
        vigente = verificar_token_retirar_asociacion(token, self._secret, ahora=self._ahora) is not None
        try:
            return await self._transaccion(firmada, vigente)
        except BaseException as exc:
            with contextlib.suppress(Exception):
                await self._db.rollback()
            if self._commit_pedido and isinstance(exc, Exception):
                raise ResultadoInciertoError("No se sabe si se retiró la asociación.") from None
            if isinstance(exc, DBAPIError) and _es_interbloqueo(exc):
                raise ConflictoDeBloqueoError(MENSAJES["conflicto_de_bloqueo"]) from None
            raise

    async def _transaccion(self, firmada: RetirarAsociacionFirmada,
                           vigente: bool) -> ResultadoRetirarAsociacion:
        db = self._db
        sid = UUID(firmada.serie_id)
        await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k || :o, 0))"),
                         {"k": _ESPACIO_OPERACION, "o": firmada.operacion})
        previo = (await db.execute(select(VinculacionOperacion).where(
            VinculacionOperacion.operacion_id == UUID(firmada.operacion)))).scalar_one_or_none()
        if previo is not None:
            informe = previo.resultado or {}
            if (informe.get("tipo") == TIPO_INFORME
                    and informe.get("series_id") == firmada.serie_id
                    and informe.get("fuente") == firmada.fuente
                    and informe.get("id_externo") == firmada.id_externo):
                await db.commit()
                return self._repetida(informe)
            await db.commit()
            return self._omitida(firmada, "conflicto_operacion")
        if firmada.entidad != "serie" or firmada.fuente not in {f.value for f in MetadataSource}:
            await db.commit()
            return self._omitida(firmada, "token_invalido")
        serie = (await db.execute(
            select(Series).where(Series.id == sid).with_for_update()
            .execution_options(populate_existing=True)
        )).scalar_one_or_none()
        if serie is None:
            await db.commit()
            return self._omitida(firmada, "serie_inexistente")
        meta = _metadata(serie)
        if meta is None:
            await db.commit()
            return self._omitida(firmada, "propuesta_desactualizada")
        activas = [e for e in (meta.get("asociaciones") or []) if isinstance(e, dict)]
        historial = [e for e in (meta.get("asociaciones_historial") or []) if isinstance(e, dict)]
        for e in historial:
            if not _historial_valido(e):
                continue
            if e.get("operacion_id") == firmada.operacion or (
                    isinstance(e.get("deshecho"), dict)
                    and e["deshecho"].get("operacion_id") == firmada.operacion):
                await db.commit()
                return self._ya_retirada(firmada, repetida=True)
        if not vigente:
            ahora = self._ahora if self._ahora is not None else time.time()
            firma = firmada.caduca - TTL_SEGUNDOS
            puede_haberse_aplicado = ahora >= firma + RETENCION_HORAS * 3600
            await db.commit()
            return self._omitida(
                firmada, "token_caducado",
                mensaje=(MENSAJE_CADUCADO_SIN_INFORME if puede_haberse_aplicado
                         else MENSAJE_CADUCADO_SIN_APLICAR),
            )
        col = _columna(firmada.fuente)
        actual = getattr(serie, col)
        if actual is None:
            await db.commit()
            return self._ya_retirada(firmada, repetida=False)
        if str(actual) != firmada.id_externo:
            await db.commit()
            return self._omitida(firmada, "propuesta_desactualizada")
        if huella_de_asociacion_actual(serie, firmada.fuente) != firmada.huella:
            await db.commit()
            return self._omitida(firmada, "propuesta_desactualizada")

        fecha = self._fecha()
        col_issues = _columna(firmada.fuente)
        filas_ids = (await db.execute(
            select(Issue.id, getattr(Issue, col_issues)).where(
                Issue.series_id == sid, getattr(Issue, col_issues).is_not(None))
        )).all()
        numeros = [{"issue_id": str(iid), "id": valor} for iid, valor in filas_ids]
        activa = next((e for e in activas if e.get("fuente") == firmada.fuente), None)
        if activa is not None:
            previo_dato = dict(activa)
            entrada = {**activa}
            if not _entrada_valida(activa):
                # H8: se retira igual, pero el historial deja constancia de que la
                # procedencia era inválida y no sirve como evidencia.
                entrada["procedencia"] = "invalida"
        else:
            previo_dato = {
                "version": 1, "fuente": firmada.fuente, "id_externo": firmada.id_externo,
                "entidad": "serie", "kind": None, "fecha": None,
                "operacion_id": None, "origen": "desconocida", "modo": "busqueda",
                "procedencia": "desconocida",
            }
            entrada = {**previo_dato, "procedencia": "desconocida"}
        entrada["deshecho"] = {"operacion_id": firmada.operacion, "fecha": fecha,
                               "motivo": "retirada"}
        entrada["previo"] = previo_dato
        nueva = copy.deepcopy(meta)
        nueva["asociaciones"] = [e for e in activas if e.get("fuente") != firmada.fuente]
        nueva["asociaciones_historial"] = [*historial, entrada]
        if numeros:
            previos = nueva.get("ids_numero_retirados")
            previos = list(previos) if isinstance(previos, list) else []
            nueva["ids_numero_retirados"] = [*previos, {
                "version": 1, "fuente": firmada.fuente, "operacion_id": firmada.operacion,
                "fecha": fecha, "ids": numeros}]
        informe = self._informe(firmada, fecha, "retirada", False, activa is not None,
                                numeros=len(numeros))
        try:
            resultado = await db.execute(
                update(Series).where(
                    Series.id == sid,
                    getattr(Series, col) == _valor(firmada.fuente, firmada.id_externo),
                )
                .values({col: None, "metadata_": nueva})
                .execution_options(synchronize_session=False))
            if resultado.rowcount != 1:
                await db.rollback()
                return self._omitida(firmada, "propuesta_desactualizada")
            if numeros:
                await db.execute(update(Issue).where(
                    Issue.series_id == sid, getattr(Issue, col_issues).is_not(None)
                ).values({col_issues: None}).execution_options(synchronize_session=False))
            db.add(VinculacionOperacion(
                operacion_id=UUID(firmada.operacion), series_id=sid, resultado=informe,
                token_hasta=datetime.fromtimestamp(firmada.caduca, UTC)))
            await db.flush()
            await self._purgar()
        except IntegrityError:
            await db.rollback()
            return self._omitida(firmada, "conflicto_operacion")
        self._commit_pedido = True
        await db.commit()
        return ResultadoRetirarAsociacion(**{k: informe[k] for k in ResultadoRetirarAsociacion.__dataclass_fields__ if k in informe})

    def _informe(self, firmada, fecha, resultado, repetida, tenia_procedencia, *, numeros: int = 0):
        mensaje = f"{_nombre(firmada.fuente)} ya no está asociada a esta serie. "
        if numeros:
            mensaje += ("También se han retirado los ids de número de ese volumen, con constancia; "
                        "tus números y archivos siguen igual.")
        else:
            mensaje += "La serie, sus números y tus archivos siguen igual."
        return {
            "version": VERSION_RESULTADO, "tipo": TIPO_INFORME, "operacion_id": firmada.operacion,
            "series_id": firmada.serie_id, "resultado": resultado, "motivo": None,
            "mensaje": mensaje,
            "repetida": repetida, "fuente": firmada.fuente, "id_externo": firmada.id_externo,
            "titulo": None, "fecha": fecha,
            "efectos": {"campos_serie": 1, "asociaciones": 1, "comprobantes": 1,
                        "numeros": numeros, "archivos": 0, "metadatos_aplicados": 0},
        }

    def _omitida(self, firmada, motivo, *, mensaje=None):
        return ResultadoRetirarAsociacion(
            version=VERSION_RESULTADO, tipo=TIPO_INFORME, operacion_id=firmada.operacion,
            series_id=firmada.serie_id, resultado="omitida", motivo=motivo,
            mensaje=mensaje or MENSAJES.get(motivo, "No se ha cambiado nada."),
            fuente=firmada.fuente,
            id_externo=firmada.id_externo,
            efectos={k: 0 for k in ("campos_serie", "asociaciones", "comprobantes", "numeros", "archivos", "metadatos_aplicados")})

    def _ya_retirada(self, firmada, *, repetida):
        return ResultadoRetirarAsociacion(
            version=VERSION_RESULTADO, tipo=TIPO_INFORME, operacion_id=firmada.operacion,
            series_id=firmada.serie_id, resultado="ya_retirada", motivo=None,
            mensaje="No se ha cambiado nada: esa ficha ya no estaba asociada.", repetida=repetida,
            fuente=firmada.fuente, id_externo=firmada.id_externo,
            efectos={k: 0 for k in ("campos_serie", "asociaciones", "comprobantes", "numeros", "archivos", "metadatos_aplicados")})

    def _repetida(self, informe):
        datos = dict(informe)
        datos["repetida"] = True
        datos["resultado"] = "ya_retirada"
        datos.setdefault("mensaje", "No se ha cambiado nada: esa ficha ya no estaba asociada.")
        return ResultadoRetirarAsociacion(**{k: datos[k] for k in ResultadoRetirarAsociacion.__dataclass_fields__ if k in datos})

    async def _purgar(self):
        # `= ANY(ARRAY(…))` y no `IN`: con `IN`, Postgres puede repetir la subconsulta
        # y saltarse el LIMIT (BL-PURGA1).
        await self._db.execute(text(
            "DELETE FROM vinculacion_operaciones WHERE operacion_id = ANY(ARRAY("
            " SELECT operacion_id FROM vinculacion_operaciones"
            " WHERE resultado ->> 'tipo' = :tipo"
            "   AND creada < now() - make_interval(hours => :h)"
            "   AND token_hasta < now()"
            " ORDER BY creada LIMIT :n FOR UPDATE SKIP LOCKED))"),
            {"tipo": TIPO_INFORME, "h": RETENCION_HORAS, "n": LOTE_DE_PURGA})
