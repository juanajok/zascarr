"""
ReviewService — acciones de la bandeja de pendientes (B2).

Archivos que el importer no supo clasificar viven en _Unsorted/ con
issue_id=None. El coleccionista los resuelve a mano desde la UI:
  - asignar a una serie existente, creando el Issue si el número no
    existe todavía (el caso más común: la mayoría de archivos en
    _Unsorted no tienen un Issue esperando ya en la BD).
  - ignorar: se deja de mostrar en la bandeja para siempre.

Una asignación manual confirmada por el coleccionista es EXACTAMENTE el
caso para el que existe la convención metadata_source='manual' (fix C3
del peer review): el File se marca así y el enricher nunca lo toca (los
archivos no son su terreno). El Issue nuevo, en cambio, NO se marca
'manual' — eso bloquearía sinopsis/portada/créditos que el enricher sí
debería poder rellenar más adelante — sino que protege únicamente la
asignación serie+número vía locked_fields (H3, peer review v2).

Cada asignación manual también alimenta el alias local de B13
(`_learn_alias`): el patrón de nombre que llevó a este archivo a
Pendientes queda memorizado → la serie elegida, para que
SeriesMatcher.decide() no vuelva a preguntar la próxima vez.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import DateTime, case, func, literal, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.core.matcher import normalize_title
from zascarr.models import (
    EDITION_KIND_A_FORMAT,
    File,
    Issue,
    IssueFormat,
    MetadataSource,
    Series,
    SeriesKind,
)
from zascarr.services.alias_decisiones import aprender_alias
from zascarr.services.busqueda_titulo import condicion_de_titulo
from zascarr.services.importer import build_library_path
from zascarr.services.raices import FotoDeRaices, RaizNoDisponibleError
from zascarr.utils.fs import safe_move_en_raiz_async, sanear_excepcion
from zascarr.utils.naming import parse_comic_filename

# B15 (2026-09-26): el mapa edition_kind → IssueFormat vive en models junto al
# enum (lo comparten el camino manual y el automático; ver EDITION_KIND_A_FORMAT).

# B15 (2026-09-26): motivo que se deja en el File cuando el número pedido ya
# existe en la serie con OTRO Issue.format (grapa #12 vs Omnigold 12). Es la
# señal de que hace falta decidir a mano cuál de las dos ediciones es esa.
MOTIVO_COLISION_EDICION = "número compartido entre ediciones"


class ColisionDeEdicionError(ValueError):
    """Un Issue ya existe para la serie + número con distinto Issue.format.

    Enlazar el archivo a esa fila (o cambiarle el format) reutilizaría una
    grapa para una recopilación, o al revés — se deja en Pendientes."""
    def __init__(self, issue_number: str, formato_existente: str, file_name: str):
        self.issue_number = issue_number
        self.formato_existente = formato_existente
        super().__init__(
            f"El número {issue_number} ya existe en esta serie como otra edición "
            f"({formato_existente}) — {MOTIVO_COLISION_EDICION}. El archivo "
            f"'{file_name}' se queda en Pendientes sin asignar."
        )


#: Pendientes por página en «Por revisar».
POR_PAGINA = 50
#: `imported_at` ADMITE NULL en la BD (la migración inicial no pone NOT NULL, aunque el
#: modelo no declare `Optional`). Una comparación con NULL no es verdadera ni falsa: la fila
#: quedaría fuera de todo cursor. Se trata como la fecha más antigua: va la última y siempre
#: se alcanza.
SIN_FECHA = datetime(1970, 1, 1, tzinfo=UTC)
_MOMENTO = func.coalesce(File.imported_at, literal(SIN_FECHA, DateTime(timezone=True)))
#: BL-UX10 (D1): a partir de aquí la sugerencia guardada es «fiable»: va primero en la cola y la
#: tarjeta propone usarla.
UMBRAL_FIABLE = 0.70
_GRUPO = case((File.metadata_["candidates"][0]["score"].as_float() >= UMBRAL_FIABLE, 1), else_=0)


def sugerencia_fiable(archivo: File) -> bool:
    """Lo mismo que `_GRUPO`, en Python."""
    candidatos = (archivo.metadata_ or {}).get("candidates")
    if not isinstance(candidatos, list) or not candidatos or not isinstance(candidatos[0], dict):
        return False                # como el SQL de `_GRUPO`: ilegible es «sin sugerencia»
    puntuacion = candidatos[0].get("score")
    return isinstance(puntuacion, (int, float)) and puntuacion >= UMBRAL_FIABLE


#: Un cursor es `[grupo|]imported_at|id` y cabe de sobra; más es un parámetro manipulado.
MAX_CLAVE = 100


@dataclass(frozen=True)
class ClavePendiente:
    """La posición de un pendiente en una lista: es la CLAVE del cursor.

    Sueltos: `(imported_at, id)`. «Por revisar» (BL-UX10) añade delante el `grupo` (1 = con
    sugerencia fiable), porque es lo primero por lo que ordena."""
    imported_at: datetime
    id: UUID
    grupo: int | None = None

    def a_texto(self) -> str:
        prefijo = "" if self.grupo is None else f"{self.grupo}|"
        return f"{prefijo}{self.imported_at.isoformat()}|{self.id}"

    @staticmethod
    def de(archivo: File) -> ClavePendiente:
        return ClavePendiente(archivo.imported_at or SIN_FECHA, archivo.id,
                              int(sugerencia_fiable(archivo)))

    @staticmethod
    def desde_texto(texto: str | None) -> ClavePendiente | None:
        """None si no tiene la forma exacta. Se lee con desconfianza: viene de la URL."""
        if not texto or len(texto) > MAX_CLAVE or texto.count("|") not in (1, 2):
            return None
        *grupo, ts, ident = texto.split("|")
        if grupo and grupo[0] not in ("0", "1"):
            return None
        try:
            momento = datetime.fromisoformat(ts)
            ident_uuid = UUID(ident)
        except ValueError:
            return None
        if momento.tzinfo is None:
            return None
        return ClavePendiente(momento, ident_uuid, int(grupo[0]) if grupo else None)


@dataclass
class PaginaPendientes:
    archivos: list
    total: int
    desde: int
    hasta: int
    hay_anterior: bool
    hay_siguiente: bool


class ReviewService:
    def __init__(self, db: AsyncSession, *, foto_raices=None):
        self.db = db
        self._foto_raices = foto_raices
        self._library: Path | None = None   # solo para dobles de prueba heredados

    @staticmethod
    def _condiciones_pendientes(*, solo_sugerencia: bool = False) -> tuple:
        """El filtro de «pendiente», UNO solo: lo usan la lista y el recuento del menú (V3). Si el
        recuento tuviera su propio filtro, el número del menú dejaría de coincidir con la lista.
        «Con sugerencia» es un filtro de vista: no cambia lo que es un pendiente."""
        condiciones = (
            File.issue_id.is_(None),
            File.review_dismissed.is_(False),
            File.metadata_["match_status"].astext == "unsorted",
        )
        if solo_sugerencia:
            candidatas = File.metadata_["candidates"]
            hay_candidatas = case(
                (func.jsonb_typeof(candidatas) == "array",
                 func.jsonb_array_length(candidatas)),
                else_=0,
            ) > 0
            condiciones += (hay_candidatas,)
        return condiciones

    async def count_pending(self, *, solo_sugerencia: bool = False) -> int:
        """Cuántos archivos hay por revisar, SIN el tope de 50 de `pending_files`."""
        return (await self.db.execute(
            select(func.count()).select_from(File)
            .where(*self._condiciones_pendientes(solo_sugerencia=solo_sugerencia))
        )).scalar_one()

    async def hay_archivos(self) -> bool:
        """¿Hay algún archivo registrado? Distingue «todo clasificado» de «sin empezar» (U48)."""
        return bool((await self.db.execute(select(select(File.id).exists()))).scalar_one())

    async def pending_files(self, limit: int = 50, *, solo_sugerencia: bool = False) -> list[File]:
        """Archivos sin match fiable que nadie ha resuelto ni descartado.

        Bug real (reportado, B11): filtraba por vivir bajo `_Unsorted/`
        en disco — un proxy que solo es cierto para el importer de
        descargas (que SÍ mueve ahí lo que no reconoce). LibraryAdopter
        (B11) registra los archivos sin match EN SU SITIO REAL, nunca
        los mueve — con el filtro de ruta, quedaban invisibles en
        Pendientes para siempre, aunque `issue_id` fuera NULL.

        `issue_id IS NULL` por sí solo tampoco vale: una serie SÍ
        identificada pero sin el número exacto (issue_id NULL, hueco del
        enricher, D1) también lo cumple y esa NO es la bandeja de
        Pendientes — se resuelve sola cuando el enricher encuentre el
        número. La señal correcta es `match_status == 'unsorted'`
        (guardado en `metadata_` por Importer/LibraryAdopter, el mismo
        criterio con el que ambos deciden mover/registrar en _Unsorted o
        no), no la ruta ni solo el issue_id.
        """
        return list((await self.db.execute(
            select(File)
            .where(*self._condiciones_pendientes(solo_sugerencia=solo_sugerencia))
            .order_by(File.imported_at.desc())
            .limit(limit)
        )).scalars().all())

    @staticmethod
    def _ref(c: ClavePendiente):
        """La clave como valor tipado para comparar con `(imported_at, id)`."""
        return tuple_(literal(c.grupo or 0),
                      literal(c.imported_at, DateTime(timezone=True)), literal(c.id, File.id.type))

    async def pagina_de_pendientes(
        self, *, despues: ClavePendiente | None = None, antes: ClavePendiente | None = None,
        limite: int = POR_PAGINA, solo_sugerencia: bool = False,
    ) -> PaginaPendientes:
        """Una página de la cola, por CURSOR sobre `(grupo DESC, imported_at DESC, id DESC)`
        (U12; BL-UX10: primero lo que tiene sugerencia fiable).

        La cola SE VACÍA: asignar o ignorar una tarjeta la saca del conjunto. Con un
        desplazamiento (`OFFSET`) calculado antes de resolver, «Siguiente» omitiría
        pendientes; una CLAVE no se desplaza: «Siguiente» es «lo que va después de ESTA
        fila», exista ya o no. `id` desempata: una adopción registra muchos archivos en
        una transacción y `now()` es el mismo para todos.

        `despues` = lo que sigue a esa clave; `antes` = lo que la precede (se consulta al
        revés y se invierte); ninguno = el principio. Un cursor que ya no lleva a nada
        cae en el principio.

        Presupuesto: una consulta de lista y dos `COUNT` (el total y la posición del
        primero mostrado), sin `OFFSET`."""
        clave = tuple_(_GRUPO, _MOMENTO, File.id)
        total = await self.count_pending(solo_sugerencia=solo_sugerencia)
        filas: list[File] = []
        if antes is not None or despues is not None:
            consulta = select(File).where(
                *self._condiciones_pendientes(solo_sugerencia=solo_sugerencia))
            if antes is not None:
                consulta = (consulta.where(clave > self._ref(antes))
                            .order_by(_GRUPO.asc(), _MOMENTO.asc(), File.id.asc()).limit(limite))
                filas = list(reversed(list((await self.db.execute(consulta)).scalars().all())))
            else:
                consulta = (consulta.where(clave < self._ref(despues))
                            .order_by(_GRUPO.desc(), _MOMENTO.desc(), File.id.desc()).limit(limite))
                filas = list((await self.db.execute(consulta)).scalars().all())
        if not filas:                       # sin cursor, o un cursor que ya no lleva a nada
            filas = list((await self.db.execute(
                select(File).where(
                    *self._condiciones_pendientes(solo_sugerencia=solo_sugerencia))
                .order_by(_GRUPO.desc(), _MOMENTO.desc(), File.id.desc()).limit(limite)
            )).scalars().all())
        if not filas:
            return PaginaPendientes([], total, 0, 0, False, False)
        delante = await self.contar_antes_de(
            ClavePendiente.de(filas[0]), solo_sugerencia=solo_sugerencia)
        return PaginaPendientes(
            archivos=filas, total=total, desde=delante + 1, hasta=delante + len(filas),
            hay_anterior=delante > 0, hay_siguiente=total - delante - len(filas) > 0)

    async def contar_antes_de(self, c: ClavePendiente, *,
                              solo_sugerencia: bool = False) -> int:
        """Cuántos pendientes van ANTES de esa clave en el orden de la lista."""
        return (await self.db.execute(
            select(func.count()).select_from(File)
            .where(*self._condiciones_pendientes(solo_sugerencia=solo_sugerencia),
                   tuple_(_GRUPO, _MOMENTO, File.id) > self._ref(c))
        )).scalar_one()

    async def contar_entre(self, primero: ClavePendiente, ultimo: ClavePendiente, *,
                           solo_sugerencia: bool = False) -> int:
        """Cuántos pendientes hay hoy entre dos claves, ambas incluidas: lo que queda de
        una página que ya se mostró."""
        clave = tuple_(_GRUPO, _MOMENTO, File.id)
        return (await self.db.execute(
            select(func.count()).select_from(File)
            .where(*self._condiciones_pendientes(solo_sugerencia=solo_sugerencia),
                   clave <= self._ref(primero), clave >= self._ref(ultimo))
        )).scalar_one()

    async def search_series(self, query: str, limit: int = 20, *,
                            incluir_one_shot: bool = False) -> list[Series]:
        """Búsqueda manual para el selector de la bandeja: coincidencia
        parcial de título, no la lógica estricta de SeriesMatcher (esa es
        para decidir sola; aquí decide una persona mirando la pantalla)."""
        condicion = condicion_de_titulo(query)
        if condicion is None:
            return []
        consulta = select(Series).where(condicion)
        if not incluir_one_shot:
            # #1027: los tomos únicos no se ofrecen para asignar un número por
            # defecto; siguen en biblioteca y búsquedas. El selector tiene su
            # interruptor explícito para reemplazos.
            consulta = consulta.where(Series.kind != SeriesKind.ONE_SHOT)
        return list((await self.db.execute(
            consulta.order_by(Series.title).limit(limit)
        )).scalars().all())

    async def assign_to_series(self, file_id, series_id, issue_number: str) -> File:
        """CAMINO HEREDADO: mueve el fichero con la sesión de la petición y deja el `commit` a
        `get_db` (auditoría V6a, `docs/design/auditoria-mover-y-sesion.md`: un fallo entre mover y
        confirmar deja el fichero movido y la BD revertida). **No tiene rutas** (deuda #114): no se
        adapta a raíces en el corte B; se retirará aparte. **Ya no lo usa ninguna ruta**:
        `POST /ui/pendientes/{id}/asignar` va por `services/asignacion.py` (ADR 0006). Se conserva,
        con sus pruebas de B13/B15, hasta retirarlo en una limpieza aparte; **no lo llames desde
        código nuevo**."""
        issue_number = (issue_number or "").strip()
        if not issue_number:
            raise ValueError("El número de issue no puede estar vacío")

        file = await self.db.get(File, file_id)
        if not file:
            raise ValueError("Archivo no encontrado")

        series = await self.db.get(Series, series_id)
        if not series:
            raise ValueError("Serie no encontrada")

        try:
            legacy = getattr(self, "_library", None)
            foto = self._foto_raices or (
                await FotoDeRaices.cargar(self.db) if isinstance(self.db, AsyncSession)
                else FotoDeRaices.compatibilidad(path=legacy))
            raiz = foto.por_tradicion(getattr(series, "tradition", None))
            if raiz.id is not None:
                raiz = foto.raiz_para_escritura(raiz.id)
        except RaizNoDisponibleError as exc:
            raise RuntimeError(
                f"El camino heredado necesita una raíz válida: {sanear_excepcion(exc)}") from exc

        # B15 (2026-09-26): el Issue.format que correspondería a este archivo
        # se decide ANTES de buscar el Issue, para poder compararlo con el que
        # ya exista. Un mismo número puede ser dos ediciones distintas (la
        # grapa #12 y el Omnigold 12): enlazar el recopilatorio a la grapa, o
        # cambiarle el formato, rompe el catálogo. Se re-parsea el nombre
        # original (todavía no reescrito abajo) y no metadata_, que puede
        # faltar en archivos registrados antes de que existiera edition_kind.
        edition_kind = parse_comic_filename(file.file_name).edition_kind
        formato_esperado = EDITION_KIND_A_FORMAT.get(edition_kind, IssueFormat.SINGLE_ISSUE)

        issue = (await self.db.execute(
            select(Issue)
            .where(Issue.series_id == series.id)
            .where(Issue.issue_number == issue_number)
        )).scalar_one_or_none()

        if issue is not None and (issue.format or IssueFormat.SINGLE_ISSUE) != formato_esperado:
            # Colisión de ediciones: mismo número, distinto Issue.format. No se
            # enlaza silenciosamente ni se cambia el format existente; se deja
            # el archivo en Pendientes con un motivo claro para la persona.
            file.metadata_ = {**(file.metadata_ or {}),
                              "review_motivo": MOTIVO_COLISION_EDICION}
            raise ColisionDeEdicionError(
                issue_number, (issue.format or IssueFormat.SINGLE_ISSUE).value, file.file_name
            )

        if not issue:
            # BL-ASIG1: ni se descarta el número ni se añade en silencio a un tomo único.
            if series.kind == SeriesKind.ONE_SHOT:
                raise ValueError("La serie está marcada como tomo único y no lleva números")
            # H3 (peer review v2): antes se marcaba metadata_source='manual',
            # lo que bloqueaba TODO el issue para el enricher (sinopsis,
            # portada, créditos incluidos) solo por proteger la asignación
            # serie+número que hizo el coleccionista. locked_fields protege
            # justo eso y deja que el resto se siga rellenando.
            issue = Issue(
                series_id=series.id,
                issue_number=issue_number,
                locked_fields=["series_id", "issue_number"],
                format=formato_esperado,
            )
            self.db.add(issue)
            await self.db.flush()

        orig = Path(file.file_path)
        # capturado antes de reescribirlo abajo (B13: patrón de aprendizaje)
        original_name = file.file_name
        dest = build_library_path(
            raiz.path, series, issue_number, orig.suffix,
            issue_title=issue.title if issue is not None else None,
            issue_format=issue.format if issue is not None else None)
        # A3: mover a destino verificado — nunca sobreescribe ni borra el
        # original hasta que la copia está completa (ver utils/fs.safe_move).
        final_dest = await safe_move_en_raiz_async(orig, dest, raiz.path)

        file.issue_id = issue.id
        file.file_path = str(final_dest)
        file.root_id = raiz.id
        file.file_name = final_dest.name
        file.metadata_source = MetadataSource.MANUAL.value
        await self.db.flush()
        await self._learn_alias(original_name, series.id)
        return file

    async def _learn_alias(self, original_filename: str, series_id) -> None:
        """B13 + #132: cada asignación manual desde Pendientes es una corrección.
        Se aprende el patrón, pero SIN activarlo: nace `propuesto` y solo se
        aplicará cuando la persona lo active en «Decisiones reutilizables»."""
        parsed = parse_comic_filename(original_filename)
        if not parsed.series:
            return
        pattern = normalize_title(parsed.series)
        if not pattern:
            return
        await aprender_alias(self.db, pattern, series_id)

    async def dismiss(self, file_id) -> None:
        file = await self.db.get(File, file_id)
        if not file:
            raise ValueError("Archivo no encontrado")
        file.review_dismissed = True
        await self.db.flush()

    async def restore(self, file_id) -> bool:
        """#1123: devuelve un archivo ignorado a «Por revisar». Solo revierte `review_dismissed`:
        ni la ruta, ni el archivo, ni sus metadatos. Idempotente. Devuelve si vuelve a la cola (la
        cola exige además `match_status = unsorted`; con número ya no es un pendiente)."""
        file = await self.db.get(File, file_id)
        if not file:
            raise ValueError("Archivo no encontrado")
        if file.issue_id is None:
            file.review_dismissed = False
            await self.db.flush()
        return (file.issue_id is None
                and (file.metadata_ or {}).get("match_status") == "unsorted")

    @staticmethod
    def _condiciones_ignorados() -> tuple:
        """Lo que cuenta Inicio como «ignorado» y lista la bandeja: un filtro, para que cuadren."""
        return (File.is_missing.is_(False), File.issue_id.is_(None),
                File.review_dismissed.is_(True))

    async def contar_ignorados(self) -> int:
        total = (await self.db.execute(
            select(func.count()).select_from(File).where(*self._condiciones_ignorados()))
        ).scalar_one()
        return int(total or 0)

    async def listar_ignorados(self, *, desde: int = 0, limite: int = 50) -> list[File]:
        """Página de ignorados, en orden estable (nombre, id): paginar no repite ni omite."""
        filas = await self.db.execute(
            select(File).where(*self._condiciones_ignorados())
            .order_by(File.file_name, File.id).offset(desde).limit(limite))
        return list(filas.scalars().all())
