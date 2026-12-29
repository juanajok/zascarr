"""BL-IA03, pieza E: coste y reserva antes de cada llamada al proveedor (especificación §7 y §7.1).

Toda llamada al proveedor pasa por `llamar_con_reserva`. Primero se estima el coste y se reserva en
el libro `ia_gasto`, que se confirma en la BD antes de que salga la petición. Después se hace UNA
llamada, sin reintentos (R5). Por último se ajusta al real si el proveedor da las dos cifras de
consumo. Un resultado desconocido (fallo, plazo, cancelación o consumo ausente) cuenta como gastado:
se queda la reserva entera. Si el real supera la reserva, se apunta y la función queda detenida
hasta el mes siguiente (R6, decisión E1). Si el cliente garantiza que la petición no salió
(validación local antes de enviar), la reserva se devuelve.

Los logs llevan solo cifras: nunca el cuerpo, la respuesta, la clave ni el host.
"""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_CEILING, Decimal, InvalidOperation
from typing import Any, Protocol

import structlog
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from zascarr.models import IaGasto
from zascarr.services import ia_mensaje, ia_proveedor
from zascarr.services.ia_proveedor import RespuestaModelo

logger = structlog.get_logger()

#: Tokens de salida que se estiman por llamada: el `max_tokens` que pide el mensaje (pieza D).
MAX_TOKENS_SALIDA = ia_mensaje.MAX_TOKENS_SALIDA
_MILLON = Decimal(1_000_000)
_CENT_DE_CENT = Decimal("0.0001")
_CENTIMO = Decimal("0.01")
#: Máximo que cabe en `ia_gasto.reservado_eur` (`Numeric(12,4)`). Un `usage` desmesurado del
#: proveedor se apunta como este tope, en vez de desbordar la columna (L1 de SecOps).
TOPE_APUNTE_EUR = Decimal("99999999.9999")
_MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre")


class CosteNoCalculableError(ValueError):
    """Sin modo, tarifas o cuerpo válidos no se puede estimar: no se llama."""


class GastoNoApuntadoError(Exception):
    """No se pudo apuntar el ajuste o la liberación. Sin importes ni el error original."""


class PresupuestoAgotadoError(Exception):
    """No cabe la reserva. `motivo`: `presupuesto_mensual` o `detenida`. Sin importes."""

    def __init__(self, motivo: str) -> None:
        super().__init__(motivo)
        self.motivo = motivo


@dataclass(frozen=True)
class Estimacion:
    eur: Decimal
    peticiones: int
    modo: str
    #: Instantánea de las tarifas al reservar: el ajuste usa estas, aunque Ajustes cambie.
    tarifa_entrada: Decimal | None
    tarifa_salida: Decimal | None


@dataclass(frozen=True)
class Reserva:
    mes: date
    eur: Decimal
    peticiones: int
    estimacion: Estimacion


@dataclass(frozen=True)
class EstadoMes:
    reservado_eur: Decimal
    peticiones: int
    detenida: bool
    existe: bool


@dataclass(frozen=True)
class ResumenGasto:
    consumo: str | None
    aviso: str | None
    aviso_tipo: str | None = None


class LibroGasto(Protocol):
    async def reservar(self, estimacion: Estimacion, *, mes: date, tope_eur: Decimal,
                       tope_peticiones: int | None) -> Reserva | None: ...

    async def ajustar(self, reserva: Reserva, real_eur: Decimal) -> None: ...

    async def liberar(self, reserva: Reserva) -> None: ...

    async def estado(self, mes: date) -> EstadoMes: ...


# --- Cifras -------------------------------------------------------------------------------------


def _ceil4(valor: Decimal) -> Decimal:
    return valor.quantize(_CENT_DE_CENT, rounding=ROUND_CEILING)


def _decimal_positivo(valor: Any) -> Decimal:
    try:
        d = Decimal(str(valor).strip().replace(",", "."))
    except (InvalidOperation, ValueError):
        raise CosteNoCalculableError("importe") from None
    if not d.is_finite() or d <= 0:
        raise CosteNoCalculableError("importe")
    return d


def _peticiones_mes(settings: Any) -> int:
    try:
        n = int(getattr(settings, "ia_peticiones_mes", 0) or 0)
    except (TypeError, ValueError):
        raise CosteNoCalculableError("peticiones") from None
    if n < 1:
        raise CosteNoCalculableError("peticiones")
    return n


def estimar(cuerpo: bytes, *, settings: Any) -> Estimacion:
    """Coste conservador de una llamada: los bytes acotan la entrada; la salida, `max_tokens`."""
    if not isinstance(cuerpo, bytes):
        raise CosteNoCalculableError("cuerpo")
    modo = getattr(settings, "ia_modo_coste", "")
    if modo == "cuota_fija":
        _peticiones_mes(settings)
        return Estimacion(Decimal("0"), 1, modo, None, None)
    if modo != "por_uso":
        raise CosteNoCalculableError("modo")
    entrada = _decimal_positivo(getattr(settings, "ia_tarifa_entrada_eur_mtok", ""))
    salida = _decimal_positivo(getattr(settings, "ia_tarifa_salida_eur_mtok", ""))
    eur = _ceil4((len(cuerpo) * entrada + MAX_TOKENS_SALIDA * salida) / _MILLON)
    return Estimacion(eur, 1, modo, entrada, salida)


def coste_real(estimacion: Estimacion, tokens_entrada: int, tokens_salida: int) -> Decimal:
    """Coste de lo que el proveedor dice haber consumido, con las tarifas de la reserva."""
    if estimacion.tarifa_entrada is None or estimacion.tarifa_salida is None:
        return Decimal("0")
    real = _ceil4((tokens_entrada * estimacion.tarifa_entrada
                   + tokens_salida * estimacion.tarifa_salida) / _MILLON)
    return min(real, TOPE_APUNTE_EUR)


# --- Mes natural --------------------------------------------------------------------------------


def _reloj_local() -> datetime:
    return datetime.now().astimezone()


def mes_actual(reloj: Callable[[], datetime] | None = None) -> date:
    """Día 1 del mes natural en la hora local del servidor."""
    return (reloj or _reloj_local)().date().replace(day=1)


def mes_siguiente(mes: date) -> date:
    return date(mes.year + 1, 1, 1) if mes.month == 12 else date(mes.year, mes.month + 1, 1)


# --- Libro --------------------------------------------------------------------------------------


async def leer_estado(db: AsyncSession, mes: date) -> EstadoMes:
    """Lo que lleva gastado el mes; ceros si no hay fila. Solo lectura."""
    fila = (await db.execute(select(IaGasto).where(IaGasto.mes == mes))).scalar_one_or_none()
    if fila is None:
        return EstadoMes(Decimal("0"), 0, False, False)
    return EstadoMes(Decimal(fila.reservado_eur), int(fila.peticiones), bool(fila.detenida), True)


class LibroGastoPostgres:
    """Libro de producción: cada operación en su propia sesión corta, con su `commit`."""

    def __init__(self, fabrica: async_sessionmaker[AsyncSession]) -> None:
        self._fabrica = fabrica

    async def reservar(self, estimacion: Estimacion, *, mes: date, tope_eur: Decimal,
                       tope_peticiones: int | None) -> Reserva | None:
        tope_eur = min(tope_eur, TOPE_APUNTE_EUR)
        if estimacion.eur > tope_eur:
            return None
        condiciones = [
            IaGasto.mes == mes,
            IaGasto.detenida.is_(False),
            IaGasto.reservado_eur + estimacion.eur <= tope_eur,
        ]
        if tope_peticiones is not None:
            condiciones.append(IaGasto.peticiones + estimacion.peticiones <= tope_peticiones)
        async with self._fabrica() as s:
            await s.execute(pg_insert(IaGasto).values(
                mes=mes, reservado_eur=Decimal("0"), peticiones=0, detenida=False,
            ).on_conflict_do_nothing(index_elements=["mes"]))
            fila = (await s.execute(
                update(IaGasto).where(*condiciones).values(
                    reservado_eur=IaGasto.reservado_eur + estimacion.eur,
                    peticiones=IaGasto.peticiones + estimacion.peticiones,
                ).returning(IaGasto.mes)
            )).first()
            await s.commit()
        if fila is None:
            return None
        return Reserva(mes=mes, eur=estimacion.eur, peticiones=estimacion.peticiones,
                       estimacion=estimacion)

    async def ajustar(self, reserva: Reserva, real_eur: Decimal) -> None:
        excedida = real_eur > reserva.eur
        valores: dict[str, Any] = {
            "reservado_eur": func.least(
                func.greatest(IaGasto.reservado_eur + (real_eur - reserva.eur), 0),
                TOPE_APUNTE_EUR),
        }
        if excedida:
            valores["detenida"] = True
        try:
            async with self._fabrica() as s:
                await s.execute(update(IaGasto).where(IaGasto.mes == reserva.mes).values(**valores))
                await s.commit()
            return
        except Exception:
            logger.warning("ia.ajuste_fallido", paso="apunte")
        # El apunte no entró. Si el real superaba la reserva, al menos se para la función.
        if excedida:
            try:
                async with self._fabrica() as s:
                    await s.execute(update(IaGasto).where(IaGasto.mes == reserva.mes)
                                    .values(detenida=True))
                    await s.commit()
            except Exception:
                logger.warning("ia.ajuste_fallido", paso="parada")
        raise GastoNoApuntadoError("ajuste") from None

    async def liberar(self, reserva: Reserva) -> None:
        """Devuelve al mes una reserva de una llamada que se sabe que no salió."""
        try:
            async with self._fabrica() as s:
                await s.execute(update(IaGasto).where(IaGasto.mes == reserva.mes).values(
                    reservado_eur=func.greatest(IaGasto.reservado_eur - reserva.eur, 0),
                    peticiones=func.greatest(IaGasto.peticiones - reserva.peticiones, 0),
                ))
                await s.commit()
        except Exception:
            logger.warning("ia.ajuste_fallido", paso="liberacion")
            raise GastoNoApuntadoError("liberacion") from None

    async def estado(self, mes: date) -> EstadoMes:
        async with self._fabrica() as s:
            return await leer_estado(s, mes)


# --- La llamada ---------------------------------------------------------------------------------


def _llamar_por_defecto() -> Callable[..., Awaitable[RespuestaModelo]]:
    return ia_proveedor.llamar


def _log(mes: date, eur: Decimal, peticiones: int, resultado: str) -> None:
    logger.info("ia.reserva", mes=mes.isoformat(), eur=str(eur), peticiones=peticiones,
                resultado=resultado)


async def llamar_con_reserva(
    cuerpo: bytes, *, settings: Any, libro: LibroGasto,
    reloj: Callable[[], datetime] | None = None,
    llamar: Callable[..., Awaitable[RespuestaModelo]] | None = None,
    vigentes: Any = None, funcion: str | None = None,
    permitido: Callable[[], bool] | None = None,
) -> RespuestaModelo:
    """Reserva, UNA llamada y ajuste (§7.1). Única ruta de F y G hacia el proveedor."""
    llamar = llamar or _llamar_por_defecto()
    # Instantánea antes de cualquier `await`: un guardado en Ajustes no cambia esta llamada.
    estimacion = estimar(cuerpo, settings=settings)
    tope_eur = _decimal_positivo(getattr(settings, "ia_presupuesto_mensual_eur", ""))
    tope_peticiones = _peticiones_mes(settings) if estimacion.modo == "cuota_fija" else None
    mes = mes_actual(reloj)

    reserva = await libro.reservar(estimacion, mes=mes, tope_eur=tope_eur,
                                   tope_peticiones=tope_peticiones)
    if reserva is None:
        detenida = (await libro.estado(mes)).detenida
        _log(mes, estimacion.eur, estimacion.peticiones,
             "detenida" if detenida else "sin_presupuesto")
        raise PresupuestoAgotadoError("detenida" if detenida else "presupuesto_mensual")
    _log(mes, reserva.eur, reserva.peticiones, "reservada")

    # Un fallo de red, el plazo o una cancelación salen de aquí con la reserva entera apuntada;
    # una validación local que garantiza que no se envió la devuelve.
    # Con `vigentes`, el cliente comprueba los ajustes de ahora justo antes de enviar (§6.7.3).
    extra = {"vigentes": vigentes} if vigentes is not None else {}
    if funcion is not None:
        extra["funcion"] = funcion  # solo para el registro
    if permitido is not None:
        extra["permitido"] = permitido
    try:
        respuesta = await llamar(cuerpo, settings=settings, **extra)
    except ia_proveedor.ErrorProveedor as e:
        if e.codigo in ia_proveedor.ERRORES_SIN_ENVIO:
            try:
                await libro.liberar(reserva)
            except GastoNoApuntadoError:
                pass
            else:
                _log(mes, reserva.eur, reserva.peticiones, "liberada")
        raise

    entrada, salida = respuesta.tokens_entrada, respuesta.tokens_salida
    if estimacion.modo == "por_uso" and isinstance(entrada, int) and isinstance(salida, int):
        real = coste_real(estimacion, entrada, salida)
        # Protegido: una cancelación aquí no deja sin apuntar un real mayor que la reserva.
        try:
            await asyncio.shield(libro.ajustar(reserva, real))
        except GastoNoApuntadoError:
            _log(mes, real, reserva.peticiones, "ajuste_fallido")
            raise
        _log(mes, real, reserva.peticiones, "excedida" if real > reserva.eur else "ajustada")
    return respuesta


# --- Ajustes (E2) -------------------------------------------------------------------------------


def _euros(valor: Decimal) -> str:
    return f"{valor.quantize(_CENTIMO, rounding=ROUND_CEILING):.2f}".replace(".", ",")


def resumen_ajustes(settings: Any, estado: EstadoMes, mes: date) -> ResumenGasto:
    """Textos de solo lectura para la tarjeta «Investigar con IA»; nada si el mes no tiene gasto."""
    if not estado.existe:
        return ResumenGasto(None, None)
    siguiente = mes_siguiente(mes)
    cuando = f"el 1 de {_MESES[siguiente.month - 1]}"
    try:
        if getattr(settings, "ia_modo_coste", "") == "cuota_fija":
            tope = _peticiones_mes(settings)
            consumo = f"Este mes: {estado.peticiones} de {tope} peticiones."
            agotado = estado.peticiones >= tope
        else:
            presupuesto = _decimal_positivo(getattr(settings, "ia_presupuesto_mensual_eur", ""))
            consumo = f"Este mes: {_euros(estado.reservado_eur)} € de {_euros(presupuesto)} €."
            agotado = estado.reservado_eur >= presupuesto
    except CosteNoCalculableError:
        return ResumenGasto(None, None)
    if estado.detenida:
        return ResumenGasto(consumo, "Tu proveedor cobró más de lo que ZascArr había calculado. "
                            f"Se ha parado hasta {cuando}; revisa los precios.", "warn")
    if agotado:
        return ResumenGasto(consumo, "Se ha acabado el presupuesto de este mes: no se investigará "
                            f"nada hasta {cuando}.", "amber")
    return ResumenGasto(consumo, None)
