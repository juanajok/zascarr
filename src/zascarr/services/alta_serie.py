# ruff: noqa: E501
"""Alta o reutilización de una serie desde la superficie de revisión (rebanada 2b).

Contrato: `docs/design/rebanada-2-elegir-serie-y-vincular.md`, bloque B. Tres operaciones:

- `previsualizar`: **solo lectura**. Dice qué pasaría (reutilizar una serie existente, elegir entre posibles
  duplicados o crear una nueva) y, cuando ya no falta ninguna decisión, emite el **token de alta**.
- `confirmar`: recibe **solo el token**. Reutilizar no escribe nada; crear escribe **una fila de `series`**
  (con su procedencia) y nada más: ni números, ni archivos, ni búsquedas ni enriquecimientos.
- `deshacer`: borra una serie **creada por una operación concreta** mientras nada dependa de ella, y marca esa
  operación `deshecha` en la misma transacción: reenviar su token ya no la recrea.

El comprobante de cada alta vive en `alta_operaciones` (migración 0018), **no** en la fila de `series`: así
sobrevive a un deshacer. Orden de bloqueos común a confirmar, repetir y deshacer: operación → título → serie.

Tres reglas que lo sostienen:

1. **Nada se decide en silencio.** El mismo identificador externo es la única coincidencia automática (es exacta).
   Un título normalizado igual, con año compatible (±1) y la misma tradición es un *posible duplicado*: la
   persona decide «usar la existente» o «crear igualmente». La tradición se **elige** (sin valor por defecto).
2. **Lo que se ejecuta es lo que se vio.** El alta usa solo el token. Al confirmar se vuelve a comprobar, DENTRO
   de la transacción y bajo un candado del título normalizado, que no hayan aparecido parecidas que la persona no
   vio; si aparecieron, 409 y hay que rehacer la vista previa.
3. **La identidad elegida no la cambia un enriquecedor.** Alta desde una fuente: `metadata_source` = esa fuente y
   el campo del id externo en `locked_fields`. Alta manual: `metadata_source = 'manual'` (que ningún
   enriquecedor toca). La procedencia va en `Series.metadata_["alta"]` (versionada, sin token ni sesión).
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.core.matcher import normalize_title
from zascarr.models import (
    ASIGNACION_ESTADOS_VIVOS,
    AltaEstado,
    AltaOperacion,
    AsignacionOperacion,
    ComicTradition,
    File,
    Issue,
    MetadataSource,
    Series,
    Wishlist,
    WishlistPolicy,
    WishlistStatus,
)
from zascarr.services.descubrimiento_grupo import (
    MOTIVO_PARECIDA,
    GrupoNoEncontradoError,
    SerieLocal,
    SerieParecida,
    _a_serie_local,
    _anios_compatibles,
)
from zascarr.services.discovery import CAMPO_ID_EXTERNO, CAMPOS_ID_DE_TEXTO
from zascarr.services.revision_carpetas import RevisionCarpetas
from zascarr.services.tokens_revision import (
    CLAVE_SIN_GRUPO,
    MAX_PARECIDAS_FIRMADAS,
    MAX_TITULO,
    AltaFirmada,
    crear_token_alta,
    separar_alcance,
    texto_firmable,
    verificar_token_alta,
    verificar_token_candidata,
)
from zascarr.utils.texto_html import sinopsis_de_fuente
from zascarr.utils.url_portada import es_url_de_portada_permitida

VERSION_PROCEDENCIA = 1
#: Espacio de nombres del candado consultivo: que no choque con otros usos de `pg_advisory_xact_lock`.
_ESPACIO_CANDADO = "alta_serie:"
_ESPACIO_OPERACION = "alta_op:"
#: Retención del comprobante: 24 h Y token caducado (lo que tarde más). Ver `AltaOperacion`.
RETENCION_HORAS = 24
LOTE_DE_PURGA = 100
ANIO_MIN, ANIO_MAX = 1800, 2100

Decision = Literal["reutilizar", "crear_igualmente"]


# ── Errores (el router los traduce) ──────────────────────────────────────────────────────────────

class AltaError(Exception):
    """Base: cada subclase lleva un `codigo` estable para la interfaz."""
    codigo = "alta_error"


class TokenInvalidoError(AltaError):
    codigo = "token_invalido"


class DatosInvalidosError(AltaError):
    codigo = "datos_invalidos"


class DecisionInvalidaError(AltaError):
    codigo = "decision_invalida"


class DemasiadasParecidasError(AltaError):
    """Un alta que CREA firma las series parecidas que la persona vio (para rechazar la confirmación si aparecen
    otras). Con más de `MAX_PARECIDAS_FIRMADAS` ese token no tendría un tamaño máximo conocido, así que no se emite."""
    codigo = "demasiadas_parecidas"


class SerieYaNoExisteError(AltaError):
    """La vista previa decía «usar la existente» y esa serie ya no está: hay que rehacer la vista previa."""
    codigo = "la_serie_ya_no_existe"


class ParecidasNuevasError(AltaError):
    """Aparecieron series parecidas que la persona no vio en la vista previa."""
    codigo = "aparecieron_parecidas"

    def __init__(self, nuevas: list[SerieParecida]):
        super().__init__("aparecieron series parecidas después de la vista previa")
        self.nuevas = nuevas


class IdentificadorCambiadoError(AltaError):
    """La vista previa proponía reutilizar una serie por su identificador externo y esa serie ya no lo tiene."""
    codigo = "identificador_cambiado"


class AltaDeshechaError(AltaError):
    """Esa operación ya se creó y se DESHIZO: reenviar su token no vuelve a crear la serie."""
    codigo = "alta_deshecha"


class AltaSerieAusenteError(AltaError):
    """Esa operación creó la serie, pero la serie ya no existe (borrada por otra vía): no se recrea."""
    codigo = "alta_serie_ausente"


class SerieNoEncontradaError(AltaError):
    codigo = "serie_no_encontrada"


class NoSePuedeDeshacerError(AltaError):
    """`motivo`: `no_creada_por_esta_operacion`, `tiene_archivos`, `tiene_numeros`, `operacion_viva`,
    `tiene_deseados`, `en_marcha`."""
    codigo = "no_se_puede_deshacer"

    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


# ── Contrato de entrada y salida ─────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class DatosManuales:
    titulo: str
    anio: int | None = None


class VistaPreviaAlta(BaseModel):
    """`accion`: `reutilizar` (ya existe con ese identificador, o se eligió una parecida), `elegir` (hay
    posibles duplicados y falta decidir: **sin token**) o `crear`. `token` solo cuando no falta ninguna decisión."""
    accion: Literal["reutilizar", "elegir", "crear"]
    origen: Literal["descubrir", "manual"]
    fuente: str | None
    titulo: str
    anio: int | None
    tradicion: str
    tradicion_sugerida: str | None
    existente: SerieLocal | None
    parecidas: list[SerieParecida]
    decision: str | None
    resumen: str
    efectos: dict[str, int]
    token: str | None
    #: Procedencia de la tradición sugerida (`explicita`, `transformada`, `por_defecto`, `desconocida`). Es contexto
    #: para la persona, no un dato de la obra: no se guarda como tradición ni se aplica al alta.
    procedencia_sugerida: str | None = None


class ResultadoAlta(BaseModel):
    """`resultado`: `creada` o `reutilizada`. `repetida`: esta confirmación ya se había ejecutado y se devuelve
    lo mismo. `deshacer`: solo si se CREÓ; es lo que hace falta para deshacer."""
    resultado: Literal["creada", "reutilizada"]
    serie: SerieLocal
    repetida: bool
    motivo: str | None
    deshacer: dict[str, str] | None


class HechosDeAlta(BaseModel):
    """Lo que CONSTA de un alta al volver a ella (U19, solo lectura). `serie`: la serie si existe. `estado`: el del
    comprobante de ESA operación (`creada` o `deshecha`), o `None` si no hay comprobante (reutilizar no escribe nada, y los
    comprobantes se purgan): entonces solo consta que la serie existe, no quién la creó."""
    serie: SerieLocal | None
    estado: Literal["creada", "deshecha"] | None


class ResultadoDeshacer(BaseModel):
    deshecho: bool
    series_id: str
    titulo: str


# ── Servicio ─────────────────────────────────────────────────────────────────────────────────────

def fusionar_metadata(actual: dict | None, cambios: dict) -> dict:
    """Regla para CUALQUIER escritor de `Series.metadata_` (enriquecedores incluidos): fusionar por clave de primer
    nivel, nunca sustituir el objeto, y no tocar `alta` (la procedencia del alta es de este flujo)."""
    resultado = dict(actual or {})
    for clave, valor in cambios.items():
        if clave != "alta":
            resultado[clave] = valor
    return resultado


def _limpiar_titulo(titulo: str) -> str:
    if not texto_firmable(titulo or ""):
        raise DatosInvalidosError("El título lleva caracteres que no se pueden guardar.")
    limpio = " ".join((titulo or "").split())
    if not limpio or len(limpio) > MAX_TITULO or not normalize_title(limpio):
        raise DatosInvalidosError("El título no puede estar vacío ni ser solo símbolos.")
    return limpio


def _valor_de_id(campo: str, id_externo: str) -> int | str:
    if campo in CAMPOS_ID_DE_TEXTO:
        return id_externo
    try:
        return int(id_externo)
    except ValueError:
        raise DatosInvalidosError("El identificador externo no es válido.") from None


async def bloquear_titulo(db: AsyncSession, titulo: str) -> None:
    """Candado consultivo del TÍTULO NORMALIZADO (sin año ni tradición): serializa todo lo que podría crear o cambiar
    una serie hacia ese título (el alta y la edición de identidad, I5 de #114). Dura hasta el `commit` o el `rollback`."""
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k || f_title_norm(:t), 0))"),
                     {"k": _ESPACIO_CANDADO, "t": titulo})


async def buscar_parecidas(db: AsyncSession, titulo: str, anio: int | None, tradicion: ComicTradition, *,
                           excluir: str | None) -> list[SerieParecida]:
    """Mismo título normalizado (el de Postgres, `f_title_norm`), año compatible (±1; un año desconocido no
    descarta) y la MISMA tradición. Orden fijo: año y id. UNA sola definición para el alta y la edición."""
    filas = (await db.execute(
        select(Series).where(Series.title_norm == func.f_title_norm(titulo), Series.tradition == tradicion)
    )).scalars().all()
    return [SerieParecida(**_a_serie_local(s).model_dump(), motivo=MOTIVO_PARECIDA)
            for s in sorted(filas, key=lambda s: (s.start_year or 0, str(s.id)))
            if _anios_compatibles(anio, s.start_year) and str(s.id) != excluir]


class AltaDeSerie:
    def __init__(self, db: AsyncSession, *, secret: str, ahora: float | None = None):
        self._db = db
        self._secret = secret
        self._ahora = ahora

    # ── Vista previa (solo lectura) ──────────────────────────────────────────────────────────────

    async def previsualizar(
        self, clave: str, *, tradicion: ComicTradition, candidata: str | None = None,
        manual: DatosManuales | None = None, decision: Decision | None = None, serie_id: UUID | None = None,
    ) -> VistaPreviaAlta:
        """El alta desde un GRUPO de carpeta: la `clave` tiene que ser la de un grupo con registros pendientes."""
        return await self._previsualizar(clave, con_grupo=True, tradicion=tradicion, candidata=candidata,
                                         manual=manual, decision=decision, serie_id=serie_id)

    async def previsualizar_sin_grupo(
        self, *, tradicion: ComicTradition, candidata: str | None = None, manual: DatosManuales | None = None,
        decision: Decision | None = None, serie_id: UUID | None = None,
    ) -> VistaPreviaAlta:
        """El alta que NO parte de una carpeta (Descubrir libre, alta a mano; I1 de #114). Mismo contrato que con grupo:
        vista previa, tradición elegida, coincidencia exacta por identificador, parecidas que decide la persona, token,
        candados, comprobante y deshacer. Cambia solo el **contexto** de los tokens: `CLAVE_SIN_GRUPO` (una `candidata` de
        un grupo no vale aquí, ni al revés) y que no hay carpeta que comprobar ni que anotar en la procedencia."""
        return await self._previsualizar(CLAVE_SIN_GRUPO, con_grupo=False, tradicion=tradicion, candidata=candidata,
                                         manual=manual, decision=decision, serie_id=serie_id)

    async def _previsualizar(
        self, clave: str, *, con_grupo: bool, tradicion: ComicTradition, candidata: str | None = None,
        manual: DatosManuales | None = None, decision: Decision | None = None, serie_id: UUID | None = None,
    ) -> VistaPreviaAlta:
        if candidata is not None and manual is not None or (candidata is None and manual is None):
            raise DatosInvalidosError("Indica una candidata de una fuente o los datos a mano, no ambos ni ninguno.")
        # La clave reservada de «sin grupo» no es la de ningún grupo (lleva un NUL): se rechaza sin consultar la base.
        if con_grupo and (clave == CLAVE_SIN_GRUPO or await RevisionCarpetas(self._db).archivos_del_grupo(clave) is None):
            raise GrupoNoEncontradoError(clave)

        if candidata is not None:
            c = verificar_token_candidata(candidata, clave, self._secret, ahora=self._ahora)
            if c is None:
                raise TokenInvalidoError("La candidata no es válida o ha caducado: vuelve a buscar.")
            origen, fuente, id_externo = "descubrir", c.fuente, c.id_externo
            titulo, anio = _limpiar_titulo(c.titulo), c.anio
            descripcion = c.descripcion
            cover = c.cover_url if c.cover_url and es_url_de_portada_permitida(c.cover_url) else None
            total: int | None = c.total
            sugerida: str | None = c.tradicion
            procedencia: str | None = c.procedencia
        elif manual is not None:
            origen, fuente, id_externo = "manual", None, None
            titulo, anio = _limpiar_titulo(manual.titulo), manual.anio
            descripcion = cover = sugerida = procedencia = total = None
        if anio is not None and not (ANIO_MIN <= anio <= ANIO_MAX):
            raise DatosInvalidosError("El año no es válido.")

        existente = await self._por_id_externo(fuente, id_externo) if origen == "descubrir" else None
        parecidas = [] if existente is not None else await self._parecidas(titulo, anio, tradicion, excluir=None)
        operacion = str(uuid4())
        base = dict(clave=clave, origen=origen, fuente=fuente, id_externo=id_externo, titulo=titulo, anio=anio,
                    tradicion=tradicion.value, descripcion=descripcion, cover_url=cover, operacion=operacion, total=total)

        if existente is not None:
            # La única coincidencia automática: el mismo identificador externo. No se modifica la existente.
            token = crear_token_alta(AltaFirmada(modo="reutilizar", criterio="identificador", serie_id=str(existente.id),
                                                 vistas=(), **base),
                                     self._secret, ahora=self._ahora)
            return self._vista(origen, fuente, titulo, anio, tradicion, sugerida, "reutilizar", _a_serie_local(existente), [],
                               None, token, "Ya existe una serie con ese identificador: se usará tal cual, "
                                            "sin modificarla.", procedencia=procedencia)

        if parecidas and decision is None:
            return self._vista(origen, fuente, titulo, anio, tradicion, sugerida, "elegir", None, parecidas, None,
                               None, "Hay series que se parecen: elige si es la misma o si es distinta.",
                               procedencia=procedencia)
        if decision == "reutilizar":
            elegida = next((p for p in parecidas if serie_id is not None and p.series_id == str(serie_id)), None)
            if elegida is None:
                raise DecisionInvalidaError("La serie elegida no está entre las parecidas.")
            token = crear_token_alta(AltaFirmada(modo="reutilizar", criterio="eleccion", serie_id=elegida.series_id,
                                                 vistas=(), **base),
                                     self._secret, ahora=self._ahora)
            return self._vista(origen, fuente, titulo, anio, tradicion, sugerida, "reutilizar",
                               SerieLocal(series_id=elegida.series_id, titulo=elegida.titulo, anio=elegida.anio,
                                          tradicion=elegida.tradicion),
                               parecidas, decision, token, "Se usará la serie existente que elegiste, sin modificarla.",
                               procedencia=procedencia)
        if decision is not None and decision != "crear_igualmente":
            raise DecisionInvalidaError("Decisión desconocida.")
        if decision == "crear_igualmente" and not parecidas:
            decision = None          # nada que decidir: es un alta normal
        if len(parecidas) > MAX_PARECIDAS_FIRMADAS:
            raise DemasiadasParecidasError(
                f"Ya hay {len(parecidas)} series con ese título: son demasiadas para decidir desde aquí. "
                "Revisa los duplicados antes de dar de alta otra.")
        token = crear_token_alta(
            AltaFirmada(modo="crear", serie_id=None, vistas=tuple(p.series_id for p in parecidas), **base),
            self._secret, ahora=self._ahora)
        return self._vista(origen, fuente, titulo, anio, tradicion, sugerida, "crear", None, parecidas, decision,
                           token, "Se creará una serie vacía: sin números ni archivos. Vincular archivos es "
                                  "otro paso, con su propia confirmación.", procedencia=procedencia)

    @staticmethod
    def _vista(origen, fuente, titulo, anio, tradicion, sugerida, accion, existente, parecidas, decision, token,
               resumen, *, procedencia=None) -> VistaPreviaAlta:
        return VistaPreviaAlta(
            accion=accion, origen=origen, fuente=fuente, titulo=titulo, anio=anio, tradicion=tradicion.value,
            tradicion_sugerida=sugerida, procedencia_sugerida=procedencia, existente=existente, parecidas=parecidas,
            decision=decision, resumen=resumen,
            efectos={"series_nuevas": 1 if accion == "crear" else 0, "numeros": 0, "archivos": 0},
            token=token)

    # ── Confirmación ─────────────────────────────────────────────────────────────────────────────

    async def confirmar(self, token: str) -> ResultadoAlta:
        alta = verificar_token_alta(token, self._secret, ahora=self._ahora)
        if alta is None:
            raise TokenInvalidoError("El token no es válido o ha caducado: repite la vista previa.")
        if alta.modo == "reutilizar":
            return await self._reutilizar(alta)
        return await self._crear(alta)

    async def _reutilizar(self, alta: AltaFirmada) -> ResultadoAlta:
        """No escribe nada. Comprueba que la serie que se vio siga existiendo y, según el criterio con el que se
        propuso, lo que la justificaba:

        - `identificador`: la coincidencia automática por identificador externo. Si la serie ya no lo tiene, **409**
          y vista previa nueva: no se convierte en «elegida por la persona», que nunca ocurrió.
        - `eleccion`: la persona eligió una parecida. No se le atribuye ninguna coincidencia por identificador,
          aunque la serie lo haya adquirido después.
        """
        serie = (await self._db.execute(
            select(Series).where(Series.id == UUID(alta.serie_id or "")))).scalar_one_or_none()
        if serie is None:
            raise SerieYaNoExisteError("La serie que ibas a usar ya no existe: repite la vista previa.")
        if alta.criterio == "identificador":
            campo = CAMPO_ID_EXTERNO[MetadataSource(alta.fuente or "")]
            valor = getattr(serie, campo)
            if valor is None or str(valor) != alta.id_externo:
                await self._db.rollback()
                raise IdentificadorCambiadoError(
                    "Esa serie ya no tiene el identificador por el que se iba a reutilizar: repite la vista previa.")
        await self._db.commit()
        return ResultadoAlta(resultado="reutilizada", serie=_a_serie_local(serie), repetida=False,
                             motivo="mismo_identificador" if alta.criterio == "identificador"
                             else "elegida_por_la_persona", deshacer=None)

    async def _crear(self, alta: AltaFirmada) -> ResultadoAlta:
        """Orden de bloqueos, el MISMO en confirmar, repetir y deshacer: **1)** la operación (candado consultivo
        por `operacion_id`), **2)** el título normalizado (solo al crear), **3)** la fila de la serie (solo al
        deshacer). Nadie toma uno posterior antes que uno anterior, así que no hay interbloqueo."""
        db = self._db
        try:
            return await self._crear_en_transaccion(alta)
        except BaseException:
            await db.rollback()          # ni serie ni comprobante a medias
            raise

    async def _crear_en_transaccion(self, alta: AltaFirmada) -> ResultadoAlta:
        db = self._db
        # 1. La operación: confirmación, repetición y deshacer de la MISMA operación se serializan aquí.
        await self._bloquear_operacion(alta.operacion)

        # 2. Comprobante persistido: ya se confirmó (reintento o doble envío) → su resultado; o se deshizo → 409.
        previa = (await db.execute(
            select(AltaOperacion).where(AltaOperacion.operacion_id == UUID(alta.operacion)))).scalar_one_or_none()
        if previa is not None:
            if previa.estado == AltaEstado.DESHECHA:
                raise AltaDeshechaError("Esa alta se creó y se deshizo: repite la vista previa si la quieres de nuevo.")
            serie = (await db.execute(select(Series).where(Series.id == previa.series_id))).scalar_one_or_none()
            if serie is None:
                raise AltaSerieAusenteError("Esa alta creó una serie que ya no existe: repite la vista previa.")
            await db.commit()
            return self._resultado_creada(serie, alta.operacion, repetida=True)

        # 3. Candado del TÍTULO NORMALIZADO (sin año ni tradición): serializa todas las altas que podrían
        #    colisionar, también 1987 frente a 1988. Dura hasta el `commit` o el `rollback`.
        await bloquear_titulo(db, alta.titulo)

        # 4. Carrera por el identificador externo: ya existe → es una REUTILIZACIÓN, no un error.
        campo = CAMPO_ID_EXTERNO.get(MetadataSource(alta.fuente)) if alta.fuente else None
        if campo is not None and alta.id_externo is not None:
            existente = await self._por_id_externo(alta.fuente, alta.id_externo)
            if existente is not None:
                await db.commit()
                return ResultadoAlta(resultado="reutilizada", serie=_a_serie_local(existente), repetida=False,
                                     motivo="mismo_identificador", deshacer=None)

        # 5. Se REPITE la comprobación de parecidas dentro de la transacción y bajo el candado.
        ahora_parecidas = await self._parecidas(alta.titulo, alta.anio, ComicTradition(alta.tradicion), excluir=None)
        nuevas = [p for p in ahora_parecidas if p.series_id not in set(alta.vistas)]
        if nuevas:
            raise ParecidasNuevasError(nuevas)

        # 6. Alta. Si aun así salta el UNIQUE del identificador (otra confirmación con otro título), se trata
        #    como «ya existía» (H4), no como un error 500.
        serie = Series(
            title=alta.titulo, tradition=ComicTradition(alta.tradicion), start_year=alta.anio,
            # BL-SINOP1 R3: un permiso firmado antes de actualizar puede traer HTML.
            description=sinopsis_de_fuente(alta.descripcion),
            cover_url=alta.cover_url if alta.cover_url and es_url_de_portada_permitida(alta.cover_url) else None,
            metadata_source=alta.fuente or MetadataSource.MANUAL.value,
            locked_fields=[campo] if campo is not None else [],
            metadata_={"alta": self._procedencia(alta)},
            **({campo: _valor_de_id(campo, alta.id_externo)} if campo is not None and alta.id_externo else {}),
        )
        try:
            async with db.begin_nested():
                db.add(serie)
                await db.flush()
        except IntegrityError:
            if campo is not None and alta.id_externo is not None:
                existente = await self._por_id_externo(alta.fuente, alta.id_externo)
                if existente is not None:
                    await db.commit()
                    return ResultadoAlta(resultado="reutilizada", serie=_a_serie_local(existente), repetida=False,
                                         motivo="mismo_identificador", deshacer=None)
            raise
        await db.refresh(serie)

        # 7. El comprobante, EN LA MISMA transacción que la serie (y la purga acotada de los viejos).
        await self._registrar_operacion(alta, serie)
        await self._purgar()
        await db.commit()
        return self._resultado_creada(serie, alta.operacion, repetida=False)

    async def _bloquear_operacion(self, operacion: str) -> None:
        await self._db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k || :o, 0))"),
                               {"k": _ESPACIO_OPERACION, "o": str(operacion)})

    async def _registrar_operacion(self, alta: AltaFirmada, serie: Series) -> None:
        self._db.add(AltaOperacion(
            operacion_id=UUID(alta.operacion), series_id=serie.id, estado=AltaEstado.CREADA,
            token_hasta=datetime.fromtimestamp(alta.caduca, UTC)))
        await self._db.flush()

    async def _purgar(self) -> None:
        """Borra, de forma ACOTADA, comprobantes que cumplen las dos condiciones (creados hace más de 24 h Y con
        el token ya caducado). Solo toca `alta_operaciones`: nunca series. No espera a filas ajenas."""
        # `= ANY(ARRAY(…))` y no `IN`: con `IN`, Postgres puede repetir la subconsulta
        # y saltarse el LIMIT (BL-PURGA1).
        await self._db.execute(text(
            "DELETE FROM alta_operaciones WHERE operacion_id = ANY(ARRAY("
            " SELECT operacion_id FROM alta_operaciones"
            " WHERE creada < now() - make_interval(hours => :h) AND token_hasta < now()"
            " ORDER BY creada LIMIT :n FOR UPDATE SKIP LOCKED))"), {"h": RETENCION_HORAS, "n": LOTE_DE_PURGA})

    def _procedencia(self, alta: AltaFirmada) -> dict:
        inicio = self._ahora if self._ahora is not None else datetime.now(UTC).timestamp()
        return {
            "version": VERSION_PROCEDENCIA, "origen": alta.origen, "fuente": alta.fuente,
            "id_externo": alta.id_externo,
            # `null` si no partió de una carpeta; la clave reservada (con NUL) nunca se guarda: JSONB no la admite.
            # Con alcance «un archivo» (BL-ALTA1) el contexto lleva además el archivo: se guarda solo la carpeta.
            "desde_grupo": None if alta.clave == CLAVE_SIN_GRUPO else separar_alcance(alta.clave)[0],
            "fecha": datetime.fromtimestamp(inicio, UTC).isoformat(), "tradicion_elegida": True,
            "operacion_id": alta.operacion,
        }

    @staticmethod
    def _resultado_creada(serie: Series, operacion: str, *, repetida: bool) -> ResultadoAlta:
        return ResultadoAlta(resultado="creada", serie=_a_serie_local(serie), repetida=repetida, motivo=None,
                             deshacer={"series_id": str(serie.id), "operacion_id": operacion})

    async def hechos_del_alta(self, series_id: UUID, operacion_id: UUID | None = None) -> HechosDeAlta:
        """SOLO LECTURA: qué consta de un alta para volver a ella. No confirma, no deshace, no purga, no escribe."""
        serie = (await self._db.execute(select(Series).where(Series.id == series_id))).scalar_one_or_none()
        estado = None
        if operacion_id is not None:
            fila = (await self._db.execute(
                select(AltaOperacion).where(AltaOperacion.operacion_id == operacion_id))).scalar_one_or_none()
            if fila is not None and UUID(str(fila.series_id)) == series_id:
                estado = fila.estado.value
        return HechosDeAlta(serie=_a_serie_local(serie) if serie is not None else None, estado=estado)

    # ── Deshacer ─────────────────────────────────────────────────────────────────────────────────

    async def deshacer(self, series_id: UUID, operacion_id: UUID, *, con_deseos: bool = False,
                       ocupada: Callable[[UUID], bool] | None = None) -> ResultadoDeshacer:
        """Borra la serie SOLO si la creó esa operación y nada depende de ella; y marca la operación `deshecha`
        en la MISMA transacción, para que reenviar su token no la recree.

        Bloqueos, en el orden común: la operación (consultivo) y después la fila de la serie (`FOR UPDATE`).
        Quien quiera colgarle números (insertar en `issues`, que toma `FOR KEY SHARE` por la clave foránea)
        espera a ese candado o lo hace esperar; y como se exige que NO tenga ningún número, un archivo solo puede
        vincularse a un número que antes se creó. Quien vincule archivos a números existentes de esta serie (2d)
        debe tomar `FOR SHARE` sobre la serie antes de comprobar (ficha, bloque D).

        `con_deseos` (BL-QUIERO1, R7): borra también lo pedido, y la política que lo pidió, mientras nada
        se esté buscando, descargando ni conseguido; `ocupada` dice si hay una búsqueda inmediata suya.
        """
        db = self._db
        try:
            return await self._deshacer_en_transaccion(series_id, operacion_id, con_deseos, ocupada)
        except BaseException:
            await db.rollback()
            raise

    async def _deshacer_en_transaccion(
            self, series_id: UUID, operacion_id: UUID, con_deseos: bool,
            ocupada: Callable[[UUID], bool] | None) -> ResultadoDeshacer:
        db = self._db
        await self._bloquear_operacion(str(operacion_id))
        # Antes de bloquear la serie: mientras se busca, esa transacción la retiene y se esperaría a
        # las fuentes para acabar diciendo que no.
        if con_deseos and ((ocupada is not None and ocupada(series_id))
                           or not await self._deseos_sin_empezar(series_id)):
            raise NoSePuedeDeshacerError("en_marcha")
        serie = (await db.execute(select(Series).where(Series.id == series_id).with_for_update())).scalar_one_or_none()
        if serie is None:
            raise SerieNoEncontradaError(str(series_id))
        # Solo el comprobante de la operación que CREÓ esta serie da permiso. Una reutilización no deja
        # comprobante (no escribe nada), así que nunca obtiene permiso para borrar una serie ajena.
        operacion = (await db.execute(
            select(AltaOperacion).where(AltaOperacion.operacion_id == operacion_id).with_for_update())).scalar_one_or_none()
        if operacion is None or operacion.series_id != series_id or operacion.estado != AltaEstado.CREADA:
            raise NoSePuedeDeshacerError("no_creada_por_esta_operacion")

        async def hay(consulta) -> bool:
            return bool((await db.execute(consulta.limit(1))).first())
        motivo = None
        if await hay(select(File.id).join(Issue, File.issue_id == Issue.id).where(Issue.series_id == series_id)):
            motivo = "tiene_archivos"
        elif await hay(select(Issue.id).where(Issue.series_id == series_id)):
            motivo = "tiene_numeros"
        elif await hay(select(AsignacionOperacion.id).where(
                AsignacionOperacion.series_id == series_id,
                AsignacionOperacion.estado.in_(ASIGNACION_ESTADOS_VIVOS))):
            motivo = "operacion_viva"
        elif not con_deseos and (serie.wishlist_policy != WishlistPolicy.NONE or await hay(
                select(Wishlist.id).where(Wishlist.series_id == series_id))):
            motivo = "tiene_deseados"
        if motivo is not None:
            raise NoSePuedeDeshacerError(motivo)
        titulo = serie.title
        await self._marcar_deshecha(operacion_id)
        if con_deseos:
            await db.execute(delete(Wishlist).where(Wishlist.series_id == series_id))
        await db.execute(delete(Series).where(Series.id == series_id))
        await db.commit()
        return ResultadoDeshacer(deshecho=True, series_id=str(series_id), titulo=titulo)

    async def _deseos_sin_empezar(self, series_id: UUID) -> bool:
        """¿Siguen sin empezar TODOS los deseos de la serie? `SKIP LOCKED`: mientras se busca, el
        estado «buscando» no está confirmado, pero la fila está bloqueada y aquí no aparece."""
        todos = (await self._db.execute(
            select(func.count()).select_from(Wishlist)
            .where(Wishlist.series_id == series_id))).scalar_one()
        libres = (await self._db.execute(
            select(Wishlist.id)
            .where(Wishlist.series_id == series_id, Wishlist.status.in_(
                [WishlistStatus.WANTED, WishlistStatus.FAILED, WishlistStatus.RETIRADO]))
            .with_for_update(skip_locked=True))).all()
        return len(libres) == todos

    async def _marcar_deshecha(self, operacion_id: UUID) -> None:
        await self._db.execute(update(AltaOperacion).where(AltaOperacion.operacion_id == operacion_id).values(
            estado=AltaEstado.DESHECHA, actualizada=func.now()))

    # ── Consultas ────────────────────────────────────────────────────────────────────────────────

    async def _por_id_externo(self, fuente: str | None, id_externo: str | None) -> Series | None:
        if not fuente or id_externo is None:
            return None
        campo = CAMPO_ID_EXTERNO.get(MetadataSource(fuente))
        if campo is None:
            raise DatosInvalidosError("Esa fuente no puede dar de alta series.")
        valor = _valor_de_id(campo, id_externo)
        return (await self._db.execute(select(Series).where(getattr(Series, campo) == valor))).scalar_one_or_none()

    async def _parecidas(self, titulo: str, anio: int | None, tradicion: ComicTradition, *,
                         excluir: str | None) -> list[SerieParecida]:
        return await buscar_parecidas(self._db, titulo, anio, tradicion, excluir=excluir)
