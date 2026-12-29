"""«Lo quiero» (BL-QUIERO1): qué se puede pedir de una serie, guardarlo y buscarlo ya.

Contrato: `docs/design/especificacion-BL-QUIERO1.md`. Los routers solo traducen; las reglas viven
aquí.
"""
from __future__ import annotations

import asyncio
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from types import SimpleNamespace
from uuid import UUID

import structlog
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr import database
from zascarr.config import get_settings
from zascarr.core.identidad_descarga import es_seguro
from zascarr.models import (
    Collection,
    CollectionAutoSearch,
    Issue,
    MetadataSource,
    Series,
    SeriesKind,
    Wishlist,
    WishlistOrigin,
    WishlistPolicy,
    WishlistStatus,
    collection_series,
)
from zascarr.services.colecciones import texto_de_veto
from zascarr.services.orchestrator import (
    MOTIVO_FORO_ESPERA,
    MOTIVO_FUENTE_INACCESIBLE,
    MOTIVO_SIN_FUENTE,
    Orchestrator,
    cerrojo_de_busqueda,
    hay_fuente_de_busqueda,
)
from zascarr.services.politica import ESTADOS_TERMINADOS, politica_efectiva, querer_de_serie
from zascarr.services.series import (
    huecos_de_serie,
    numero_de_grapa,
    numeros_poseidos,
    razon_de_no_calculable,
)
from zascarr.utils.naming import parse_comic_filename

logger = structlog.get_logger()

NUMERO_MAXIMO = 9999
MAX_ENCONTRADOS = 100
_SIN_EMPEZAR = (WishlistStatus.WANTED, WishlistStatus.FAILED)

SIN_TOTAL = "No sabemos cuántos números tiene esta serie."
SIN_FUENTE = ("No hay ninguna fuente de descarga encendida. Se guardará y se buscará cuando "
              "enciendas una.")
SIN_CUPO = "La búsqueda automática de números que faltan está desactivada en la configuración."
DESEO_INTOCABLE = ("El deseo de toda la serie que ya tenías se está buscando o descargando: "
                   "no se toca.")


class Alcance(StrEnum):
    TODOS = "todos"
    AHORA_Y_SALGAN = "ahora_y_salgan"
    ENCONTRADOS = "encontrados"
    NUEVOS = "nuevos"
    NUMERO = "numero"
    TOMO = "tomo"


class PeticionNoValidaError(Exception):
    """Lo pedido no se puede guardar; el mensaje está escrito para la persona."""


# ── La pregunta (R2) ─────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Pregunta:
    #: Total FIABLE de números; `None` si no se sabe (regla de `razon_de_no_calculable`).
    total: int | None
    obra_unica: bool = False
    ofrece_tomo: bool = True
    existente: bool = False
    veto: str | None = None
    hay_deseo_de_serie: bool = False

    @property
    def opciones(self) -> tuple[Alcance, ...]:
        if self.obra_unica:
            return (Alcance.TOMO,)
        if self.total:
            primera = Alcance.TODOS
            resto = (Alcance.NUEVOS, Alcance.NUMERO)
        else:
            primera = Alcance.AHORA_Y_SALGAN
            resto = (Alcance.ENCONTRADOS, Alcance.NUEVOS, Alcance.NUMERO)
        return (primera, *resto, *((Alcance.TOMO,) if self.ofrece_tomo else ()))


def pregunta_para_nueva(fuente: str | None, total: int | None) -> Pregunta:
    """Para una serie que todavía no existe: con lo que dijo la fuente."""
    # Lo que mira la regla, sin construir una `Series`: las series solo las construye el alta.
    serie = SimpleNamespace(kind=SeriesKind.REGULAR, total_issues=total,
                            metadata_source=fuente or MetadataSource.MANUAL.value)
    return Pregunta(total=total if razon_de_no_calculable(serie) is None else None)


async def pregunta_para_serie(db: AsyncSession, serie: Series) -> Pregunta:
    unica = serie.kind == SeriesKind.ONE_SHOT
    total = None
    if not unica and (await huecos_de_serie(db, serie)).computable:
        total = serie.total_issues
    publicaciones = (await db.execute(
        select(func.count(Issue.id)).where(Issue.series_id == serie.id))).scalar_one()
    return Pregunta(
        total=total, obra_unica=unica, ofrece_tomo=publicaciones <= 1, existente=True,
        veto=await _veto(db, serie.id),
        hay_deseo_de_serie=bool(await _deseos_de_serie(db, serie.id, solo=_SIN_EMPEZAR)))


async def _veto(db: AsyncSession, series_id: UUID) -> str | None:
    nombre = (await db.execute(
        select(Collection.name)
        .join(collection_series, collection_series.c.collection_id == Collection.id)
        .where(collection_series.c.series_id == series_id,
               Collection.auto_search == CollectionAutoSearch.EXCLUIR)
        .order_by(Collection.name).limit(1))).scalar_one_or_none()
    return texto_de_veto(nombre) if nombre else None


def validar(pregunta: Pregunta, alcance: Alcance, numero: str) -> int | None:
    """Comprueba lo elegido ANTES de escribir nada. Devuelve el número, si es «un número»."""
    if alcance not in pregunta.opciones:
        if alcance == Alcance.TODOS and not pregunta.obra_unica:
            raise PeticionNoValidaError(SIN_TOTAL)
        raise PeticionNoValidaError("Esa opción ya no vale para esta serie: vuelve a abrirla.")
    return validar_numero(numero) if alcance == Alcance.NUMERO else None


def validar_numero(numero: str) -> int:
    escrito = (numero or "").strip()
    if not (escrito.isascii() and escrito.isdigit() and int(escrito) <= NUMERO_MAXIMO):
        raise PeticionNoValidaError(f"Escribe un número entre 0 y {NUMERO_MAXIMO}.")
    return int(escrito)


# ── Guardar lo pedido (R3) ───────────────────────────────────────────────────

@dataclass
class Pedido:
    series_id: UUID
    #: `None`: varios números marcados en la lista de encontrados (R5).
    alcance: Alcance | None
    #: Deseos que todavía se pueden buscar, en el orden en que se buscarían.
    ids: list[UUID] = field(default_factory=list)
    #: Cuántos números quedan pedidos.
    cuantos: int = 0
    ya_tienes: list[int] = field(default_factory=list)
    en_camino: bool = False
    deseo_intocable: bool = False
    veto: str | None = None
    #: BL-QUIERO3: además de los marcados, se sigue la serie.
    seguir: bool = False


async def _bloquear(db: AsyncSession, series_id: UUID) -> None:
    """Dos envíos a la vez de la misma serie van uno detrás de otro: no duplican."""
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
                     {"k": f"quiero:{series_id}"})


async def _deseos_de_serie(db: AsyncSession, series_id: UUID, *, solo=None) -> list[UUID]:
    consulta = select(Wishlist.id).where(
        Wishlist.series_id == series_id, Wishlist.issue_id.is_(None), Wishlist.numero.is_(None),
        Wishlist.status.not_in(ESTADOS_TERMINADOS))
    if solo is not None:
        consulta = consulta.where(Wishlist.status.in_(solo))
    return list((await db.execute(consulta.order_by(Wishlist.added_at))).scalars().all())


async def _quitar_deseo_de_serie(db: AsyncSession, series_id: UUID) -> bool:
    """R3.3. Devuelve si queda alguno que no se ha podido tocar."""
    vivos = await _deseos_de_serie(db, series_id)
    libres: list[UUID] = []
    if vivos and not en_marcha(series_id):
        # `SKIP LOCKED`: «buscando» no se confirma en la BD; una fila bloqueada se está buscando.
        libres = list((await db.execute(
            select(Wishlist.id)
            .where(Wishlist.id.in_(vivos), Wishlist.status.in_(_SIN_EMPEZAR))
            .with_for_update(skip_locked=True))).scalars().all())
    if libres:
        await db.execute(delete(Wishlist).where(Wishlist.id.in_(libres)))
    return len(libres) < len(vivos)


def _seguir(serie: Series) -> None:
    """R3.2: la fecha solo se fija al pasar de apagado a encendido."""
    if not serie.follow_new_issues:
        serie.follow_new_issues_since = datetime.now(UTC)
        serie.follow_new_issues = True


async def numeros_pedidos(db: AsyncSession, series_id: UUID) -> dict[int, tuple[UUID, str]]:
    """Número → (deseo, estado) de todo deseo vivo de un número concreto de la serie."""
    pedidos: dict[int, tuple[UUID, str]] = {}
    filas = (await db.execute(
        select(Wishlist.id, Wishlist.status, Wishlist.numero, Issue.issue_number, Issue.format)
        .outerjoin(Issue, Issue.id == Wishlist.issue_id)
        .where((Wishlist.series_id == series_id) | (Issue.series_id == series_id),
               Wishlist.status.not_in(ESTADOS_TERMINADOS))
        .order_by(Wishlist.added_at))).all()
    for ident, estado, numero, de_issue, formato in filas:
        if numero is None and de_issue is not None:
            numero = numero_de_grapa(de_issue, formato)
        if numero is not None:
            pedidos.setdefault(numero, (ident, estado))
    return pedidos


def _usar(pedido: Pedido, ident: UUID, estado: str) -> None:
    if estado in _SIN_EMPEZAR:
        pedido.ids.append(ident)
        pedido.cuantos += 1
    else:
        pedido.en_camino = True


async def _nuevo_deseo(db: AsyncSession, series_id: UUID, numero: int | None) -> UUID:
    deseo = Wishlist(series_id=series_id, numero=numero, origen=WishlistOrigin.MANUAL)
    db.add(deseo)
    await db.flush()
    return deseo.id


async def _pedir_un_numero(db: AsyncSession, pedido: Pedido, numero: int,
                           poseidos: set[int], pedidos: dict) -> None:
    if numero in poseidos:
        pedido.ya_tienes.append(numero)
    elif numero in pedidos:
        _usar(pedido, *pedidos[numero])
    else:
        _usar(pedido, await _nuevo_deseo(db, pedido.series_id, numero), WishlistStatus.WANTED)


async def pedir(db: AsyncSession, serie: Series, alcance: Alcance, numero: int | None, *,
                total: int | None = None) -> Pedido:
    """Guarda lo elegido en la pregunta. No confirma la transacción ni busca.

    `total`: el de la fuente, solo para una serie recién creada (R3.1)."""
    await _bloquear(db, serie.id)
    pedido = Pedido(serie.id, alcance)
    if alcance in (Alcance.ENCONTRADOS, Alcance.AHORA_Y_SALGAN):
        # La nueva opción solo enseña los números; el seguimiento se enciende al
        # confirmar cuáles se piden. «Los que haya ahora» sigue igual.
        return pedido
    if alcance == Alcance.TOMO:
        serie.kind = SeriesKind.ONE_SHOT
        serie.follow_new_issues = False
        vivos = (await db.execute(
            select(Wishlist.id, Wishlist.status)
            .where(Wishlist.id.in_(await _deseos_de_serie(db, serie.id))))).all()
        if vivos:
            _usar(pedido, *vivos[0])
        else:
            _usar(pedido, await _nuevo_deseo(db, serie.id, None), WishlistStatus.WANTED)
        await db.flush()
        return pedido

    pedido.deseo_intocable = await _quitar_deseo_de_serie(db, serie.id)
    if alcance == Alcance.NUMERO:
        await _pedir_un_numero(db, pedido, numero, await numeros_poseidos(db, serie.id),
                               await numeros_pedidos(db, serie.id))
    elif alcance == Alcance.NUEVOS:
        _seguir(serie)
    else:
        if total and not serie.total_issues:
            serie.total_issues = total
        serie.wishlist_policy = WishlistPolicy.MISSING
        _seguir(serie)
        await db.flush()
        await _generar(db, serie, pedido)
    await db.flush()
    return pedido


async def _generar(db: AsyncSession, serie: Series, pedido: Pedido) -> None:
    querer = await querer_de_serie(db, serie, politica=await politica_efectiva(db, serie))
    pedido.veto = await _veto(db, serie.id)
    if not querer.numeros:
        return
    await Orchestrator(db).generar_todo_lo_de(serie, querer)
    pedido.cuantos = len(querer.numeros)
    pedido.ids = list((await db.execute(
        select(Wishlist.id)
        .where(Wishlist.series_id == serie.id, Wishlist.origen == WishlistOrigin.POLICY,
               Wishlist.numero.in_(sorted(querer.numeros)), Wishlist.status.in_(_SIN_EMPEZAR))
        .order_by(Wishlist.numero))).scalars().all())


async def pedir_numeros(db: AsyncSession, serie: Series, numeros: list[int], *,
                        seguir: bool = False) -> Pedido:
    """R5.3: un deseo por cada número marcado."""
    marcados = sorted(set(numeros))
    if not marcados:
        raise PeticionNoValidaError("No has marcado ningún número.")
    if len(marcados) > MAX_ENCONTRADOS or not all(0 <= n <= NUMERO_MAXIMO for n in marcados):
        raise PeticionNoValidaError("Esa lista de números no vale: vuelve a buscarlos.")
    if serie.kind == SeriesKind.ONE_SHOT:
        raise PeticionNoValidaError("Esa opción ya no vale para esta serie: vuelve a abrirla.")
    await _bloquear(db, serie.id)
    pedido = Pedido(serie.id, None, seguir=seguir)
    pedido.deseo_intocable = await _quitar_deseo_de_serie(db, serie.id)
    poseidos = await numeros_poseidos(db, serie.id)
    pedidos = await numeros_pedidos(db, serie.id)
    for numero in marcados:
        await _pedir_un_numero(db, pedido, numero, poseidos, pedidos)
    if seguir:
        # Mismo gesto: los marcados ahora y el seguimiento para lo que salga.
        _seguir(serie)
    return pedido


# ── La búsqueda inmediata (R4) ───────────────────────────────────────────────

_TAREAS: set[asyncio.Task] = set()
_EN_MARCHA: Counter = Counter()


def en_marcha(series_id: UUID) -> bool:
    """¿Tiene esta serie una búsqueda inmediata sin terminar?"""
    return _EN_MARCHA[series_id] > 0


async def a_buscar_ahora(db: AsyncSession, pedido: Pedido) -> list[UUID]:
    """De lo pedido, lo que se busca ya: sin cupo nuevo. El resto sigue los turnos del ciclo."""
    settings = get_settings()
    if not pedido.ids or not hay_fuente_de_busqueda(settings):
        return []
    orquestador = Orchestrator(db)
    elegibles = {d.id for d in await orquestador.elegibles_entre(pedido.ids)}
    hueco = (await orquestador.cupo_de_politica_libre() if pedido.alcance == Alcance.TODOS
             else settings.max_concurrent_downloads)
    return [i for i in pedido.ids if i in elegibles][:hueco]


def lanzar(series_id: UUID, ids: list[UUID]) -> None:
    """Busca en segundo plano. Lo pedido tiene que estar ya confirmado en la BD."""
    if not ids:
        return
    _EN_MARCHA[series_id] += 1
    tarea = asyncio.create_task(_buscar(ids))
    _TAREAS.add(tarea)

    def _terminada(hecha: asyncio.Task) -> None:
        _TAREAS.discard(hecha)
        _EN_MARCHA[series_id] -= 1
    tarea.add_done_callback(_terminada)


async def _buscar(ids: list[UUID]) -> None:
    try:
        async with database.async_session_factory() as sesion:
            await Orchestrator(sesion).procesar_deseos(ids)
            await sesion.commit()
    except Exception as exc:  # noqa: BLE001 — los deseos están guardados: los busca el ciclo
        logger.error("quiero.busqueda_inmediata_fallo", error=type(exc).__name__)


async def esperar_busquedas() -> None:
    """Espera a las búsquedas inmediatas en marcha (para las pruebas)."""
    while _TAREAS:
        await asyncio.gather(*list(_TAREAS), return_exceptions=True)


def mensajes(pedido: Pedido, *, buscar: bool, ahora: int) -> list[str]:
    """R4.6: lo que pasa de verdad, en palabras."""
    settings = get_settings()
    textos = [f"Ya tienes el número {n}." for n in pedido.ya_tienes]
    if pedido.en_camino:
        textos.append("Lo que pides ya se está buscando o descargando.")
    cuantos = pedido.cuantos
    cabeza = "Pedido 1 número." if cuantos == 1 else f"Pedidos {cuantos} números."
    if pedido.alcance == Alcance.TODOS:
        por_hora = settings.politica_busquedas_por_hora
        if pedido.veto:
            textos.append(pedido.veto)
        elif not cuantos:
            textos.append("Hecho. Se pedirá cada número nuevo cuando salga.")
        elif not por_hora:
            textos.append(f"{cabeza} {SIN_CUPO}")
        elif not ahora:
            textos.append(f"{cabeza} Se buscarán por turnos, unos {por_hora} cada hora.")
        elif ahora >= cuantos:
            textos.append(f"{cabeza} {'Se busca' if cuantos == 1 else 'Se buscan'} ahora.")
        else:
            primeros = ("Se busca ahora el primero" if ahora == 1
                        else f"Se buscan ahora los {ahora} primeros")
            textos.append(f"{cabeza} {primeros} y el resto por turnos, unos {por_hora} cada hora.")
    elif pedido.alcance == Alcance.NUEVOS:
        textos.append("Hecho. Se pedirá cada número nuevo cuando salga.")
    elif cuantos == 1:
        textos.append("Pedido. Se está buscando ahora." if ahora
                      else "Pedido. Se buscará en los próximos turnos.")
    elif cuantos:
        if not ahora:
            textos.append(f"{cabeza} Se buscarán en los próximos turnos.")
        elif ahora >= cuantos:
            textos.append(f"{cabeza} Se buscan ahora.")
        else:
            textos.append(f"{cabeza} Se buscan ahora los {ahora} primeros y el resto por turnos.")
    if pedido.seguir:
        textos.append("También se pedirá cada número nuevo cuando salga.")
    if pedido.deseo_intocable:
        textos.append(DESEO_INTOCABLE)
    if buscar and pedido.ids and not hay_fuente_de_busqueda(settings):
        textos.append(SIN_FUENTE)
    return textos


# ── Los números que hay ahora (R5) ───────────────────────────────────────────

@dataclass(frozen=True)
class Encontrados:
    numeros: list[int]
    hay_mas: bool = False
    dudosos: int = 0
    avisos: tuple[str, ...] = ()


async def buscar_numeros(db: AsyncSession, serie: Series) -> Encontrados:
    """Busca el título en las fuentes de descarga. No guarda ni envía nada."""
    if not hay_fuente_de_busqueda(get_settings()):
        return Encontrados([], avisos=(MOTIVO_SIN_FUENTE,))
    series_id, titulo = serie.id, serie.title
    orquestador = Orchestrator(db)
    objetivo = await orquestador.objetivo_de_serie(series_id)
    alias = set(objetivo.alias)
    await db.commit()                    # nada escrito: no dejar la transacción abierta al esperar
    async with cerrojo_de_busqueda():
        consulta = await orquestador.consultar_fuentes(
            titulo, alias, ident=str(series_id),
            alias_consultas=objetivo.alias_consulta,
            foro=lambda: orquestador._candidatos_del_foro(objetivo, titulo))

    numeros: set[int] = set()
    dudosos: set[str] = set()
    for resultado in orquestador._relevantes(consulta.resultados, titulo, alias):
        leido = (parse_comic_filename(resultado.title).issue_number or "").strip()
        if es_seguro(resultado.title, objetivo) and int(leido) <= NUMERO_MAXIMO:
            numeros.add(int(leido))
        else:
            dudosos.add(resultado.title)
    numeros -= await numeros_poseidos(db, series_id)
    numeros -= set(await numeros_pedidos(db, series_id))

    avisos = []
    if consulta.foro_flood or consulta.foro_espera:
        avisos.append(MOTIVO_FORO_ESPERA)
    avisos += [m for m in (consulta.motivo_prowlarr, consulta.motivo_blog) if m]
    if orquestador.foro_fallo:
        avisos.append(MOTIVO_FUENTE_INACCESIBLE)
    ordenados = sorted(numeros)
    return Encontrados(ordenados[:MAX_ENCONTRADOS], len(ordenados) > MAX_ENCONTRADOS,
                       len(dudosos), tuple(dict.fromkeys(avisos)))
