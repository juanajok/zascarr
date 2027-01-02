"""Modelos ORM de ZascArr — mapeo 1:1 con tebeoteca_schema.sql."""
import enum
from datetime import date, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Computed,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    PrimaryKeyConstraint,
    SmallInteger,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from zascarr.database import Base

# ── Enums ──────────────────────────────────────────────────────────────────────

class EditionKind(enum.StrEnum):
    """Tipo de edición declarado por el coleccionista; nunca se infiere."""
    OFICIAL = "oficial"
    TRADUMAQUETA = "tradumaqueta"
    ESCANEO_PROPIO = "escaneo_propio"
    OTRO = "otro"


class ComicTradition(enum.StrEnum):
    AMERICAN      = "american"
    FRANCO_BELGIAN = "franco_belgian"
    MANGA         = "manga"
    TEBEO         = "tebeo"
    FUMETTI       = "fumetti"
    MANHWA        = "manhwa"
    MANHUA        = "manhua"
    HISPANOAMERICANO = "hispanoamericano"
    BRITISH       = "british"
    OTHER         = "other"


class SeriesKind(enum.StrEnum):
    """Clasificación de la serie, no del Issue.

    Un anual es una línea de numeración propia y se representa como una serie
    con `kind=annual` y `parent_series_id` apuntando a la serie madre. No se
    mete en `Issue.format`: la grapa y el anual comparten formato de
    publicación, lo que cambia es el espacio de numeración.

    `special` queda preparado para la decisión pendiente de los «Especiales»;
    no se usa todavía en el camino automático.
    """

    REGULAR = "regular"
    ANNUAL = "annual"
    SPECIAL = "special"
    #: #1027/ADR 0022: una obra autoconclusiva (un único tomo/publicación), no una
    #: línea de numeración. La marca es explícita del coleccionista, nunca inferida.
    ONE_SHOT = "one_shot"

class CreatorRole(enum.StrEnum):
    WRITER      = "writer"
    PENCILER    = "penciler"
    INKER       = "inker"
    COLORIST    = "colorist"
    LETTERER    = "letterer"
    COVER_ARTIST = "cover_artist"
    EDITOR      = "editor"
    TRANSLATOR  = "translator"

class IssueFormat(enum.StrEnum):
    SINGLE_ISSUE    = "single_issue"
    TRADE_PAPERBACK = "trade_paperback"
    HARDCOVER       = "hardcover"
    OMNIBUS         = "omnibus"
    GRAPHIC_NOVEL   = "graphic_novel"
    ALBUM           = "album"
    MANGA_TANKOBON  = "manga_tankobon"
    DIGITAL         = "digital"


# B15 (2026-09-26): qué Issue.format corresponde a cada marcador de edición que
# naming.py extrae del nombre de archivo. Vive aquí (junto al enum) y no en un
# servicio, porque lo comparten el camino manual (ReviewService.assign_to_series)
# y el automático (SeriesMatcher), y ninguno de los dos puede importar del otro
# sin ciclo. Todo lo que no sea un marcador de edición es una grapa suelta.
EDITION_KIND_A_FORMAT: dict[str, IssueFormat] = {
    "omnigold": IssueFormat.OMNIBUS,
    "integral": IssueFormat.OMNIBUS,
    "omnibus": IssueFormat.OMNIBUS,
    "tomo": IssueFormat.TRADE_PAPERBACK,
    "volumen": IssueFormat.TRADE_PAPERBACK,
    "trade_paperback": IssueFormat.TRADE_PAPERBACK,
    "tpb": IssueFormat.TRADE_PAPERBACK,
    "hardcover": IssueFormat.HARDCOVER,
    "hc": IssueFormat.HARDCOVER,
    "graphic_novel": IssueFormat.GRAPHIC_NOVEL,
}

class FileFormat(enum.StrEnum):
    CBZ  = "cbz"
    CBR  = "cbr"
    CB7  = "cb7"
    PDF  = "pdf"
    EPUB = "epub"


# #307 — formato REAL de un fichero, por su contenido. No son tipos de Postgres (no hay
# migración): se guardan como texto dentro de `files.metadata["formato_contenido"]`.
# `FileFormat` sigue siendo la extensión DECLARADA (lo que dice el nombre); estas dos cosas
# pueden no coincidir.
class Firma(enum.StrEnum):
    ZIP      = "zip"
    RAR      = "rar"
    SIETE_Z  = "7z"
    TAR      = "tar"
    OTRO     = "otro"          # lo que no es ninguno de los anteriores (incluye un fichero vacío)
    ILEGIBLE = "ilegible"      # no se pudo leer (permisos, disco desmontado)


class ClaseZip(enum.StrEnum):
    TEBEO    = "tebeo"         # imágenes suficientes, sin contenedores anidados
    # lleva otros comprimidos, PDF o EPUB dentro: no se interpreta como UN tebeo (no se afirma que
    # sean varios)
    ANIDADOS = "anidados"
    NO_TEBEO = "no_tebeo"
    CIFRADO  = "cifrado"
    INVALIDO = "invalido"
    VACIO    = "vacio"
    LIMITE   = "limite"        # demasiadas entradas


class MotivoRar(enum.StrEnum):
    """#418 (BL-PORT3): por qué no se pudo leer algo de un RAR. Es lo único que se registra y se
    recuerda de un fallo: nunca la ruta ni el nombre del archivo (CLAUDE.md §5.4). Los cinco
    primeros más `TIEMPO` son causas DEL ARCHIVO (se recuerdan); los dos últimos, del ENTORNO
    (se reintentan en la petición siguiente)."""
    CIFRADO          = "cifrado"
    MULTIVOLUMEN     = "multivolumen"
    ILEGIBLE         = "ilegible"
    SIN_IMAGENES     = "sin_imagenes"
    PAQUETE          = "paquete"
    DEMASIADO_GRANDE = "demasiado_grande"
    TIEMPO           = "tiempo"
    HERRAMIENTA_AUSENTE = "herramienta_ausente"   # entorno
    INESPERADO       = "inesperado"               # entorno
    OCUPADO          = "ocupado"                  # entorno: otro lector tiene el turno; sin marca


class Tratamiento(enum.StrEnum):
    # ComicInfo, anchura y portada con el lector ZIP; nunca se escribe
    LEER_COMO_ZIP = "leer_como_zip"
    SOLO_HASH     = "solo_hash"       # como hoy: se hashea y no se abre
    AVISAR        = "avisar"          # SOLO_HASH + aviso con causa y acción


class ResultadoComprobacion(enum.StrEnum):
    """#231 (BL-R2): qué observó el ciclo del importador al revisar si los archivos registrados
    siguen en disco. Vive en `import_runs.details["comprobacion_biblioteca"]["resultado"]`.
    Describe lo observado, no una causa: ninguno afirma «disco desmontado» ni «pérdida»."""
    COMPROBADA          = "comprobada"           # se miró cada ruta registrada
    RAIZ_INACCESIBLE    = "raiz_inaccesible"     # la raíz no existe o no es una carpeta
    RAIZ_VACIA          = "raiz_vacia"           # la raíz existe y no tiene nada dentro
    DESAPARICION_MASIVA = "desaparicion_masiva"  # faltaba más de la mitad: no se marcó ninguna baja
    FALLO_DETECCION     = "fallo_deteccion"      # la comprobación lanzó una excepción


class WishlistStatus(enum.StrEnum):
    WANTED      = "wanted"
    SEARCHING   = "searching"
    DOWNLOADING = "downloading"
    DOWNLOADED  = "downloaded"
    IMPORTED    = "imported"
    FAILED      = "failed"
    #: D8: un deseo que la política generó y que ya no se quiere (p.ej. el
    #: coleccionista pasó la serie a `ninguno`). NO se borra — deja constancia
    #: de que existió y de que se dejó de buscar a propósito. Distinto de
    #: FAILED: aquí no falló nada.
    RETIRADO    = "retirado"


class CollectionAutoSearch(enum.StrEnum):
    """#155/BL-D6: qué hace la colección con la auto-búsqueda de sus series."""
    HEREDAR = "heredar"   # usa la política guardada de cada serie (D8 actual)
    INCLUIR = "incluir"   # busca faltantes aunque la serie diga «ninguno»
    EXCLUIR = "excluir"   # veta la auto-búsqueda y retira items de política


class WishlistPolicy(enum.StrEnum):
    """D8: qué números de una serie busca ZascArr **por su cuenta**.

    No silencia nunca un item añadido a mano: gobierna lo que se **genera**.
    """
    NONE    = "ninguno"      # por defecto, y lo que deja la migración 0015
    MISSING = "faltantes"    # los que faltan, según `huecos_de_serie`
    FUTURE  = "futuros"      # reservado: NO computable todavía (ver ficha D8)
    ALL     = "todos"        # reservado: no se ofrece hasta que D3 lo defina


class WishlistOrigin(enum.StrEnum):
    """D8: de dónde salió el item.

    `manual` = lo pidió el coleccionista (nunca se toca solo).
    `politica` = lo generó ZascArr a partir de `Series.wishlist_policy`.
    """
    MANUAL      = "manual"
    POLICY      = "politica"
    #: #993: número nuevo detectado por el seguimiento de series (foro/Prowlarr).
    SEGUIMIENTO = "seguimiento"

class ReadingStatus(enum.StrEnum):
    UNREAD    = "unread"
    READING   = "reading"
    COMPLETED = "completed"
    ON_HOLD   = "on_hold"
    DROPPED   = "dropped"

class EstadoEvaluacion(enum.StrEnum):
    """Estados de la evaluación de contexto (MIT-M7, #131 AC6)."""
    PROPUESTA_DISPONIBLE = "propuesta_disponible"
    FUERA_DE_ALCANCE = "fuera_de_alcance"
    DESTINO_NO_DISPONIBLE = "destino_no_disponible"
    CONFLICTO_DE_CORRESPONDENCIAS = "conflicto_de_correspondencias"
    EVIDENCIA_INCOMPATIBLE = "evidencia_incompatible"
    REGLA_DESACTUALIZADA = "regla_desactualizada"


class TipoRegistro(enum.StrEnum):
    """Tipo del registro local al que puede aplicar una correspondencia."""
    ARCHIVO = "archivo"
    SERIE = "serie"
    PUBLICACION = "publicacion"


class TipoDestino(enum.StrEnum):
    """Destinos existentes admitidos por una correspondencia."""
    SERIE = "serie"
    PUBLICACION = "publicacion"


class TipoSignificadoCarpeta(enum.StrEnum):
    """MIT-M7 (#130): qué significa una carpeta, no qué contiene."""
    AUTOR = "autor"
    PUBLICACION = "publicacion"


class OrigenRegla(enum.StrEnum):
    """De dónde sale una declaración: decisión local o regla importada."""
    LOCAL = "local"
    IMPORTACION = "importacion"


class EstadoRegla(enum.StrEnum):
    """Ciclo de vida de una declaración."""
    ACTIVA = "activa"
    DESACTIVADA = "desactivada"
    RETIRADA = "retirada"


class OrigenAlias(enum.StrEnum):
    """MIT-M7-US03 (#132): de dónde sale un alias reutilizable."""
    APRENDIDO = "aprendido"
    IMPORTADO = "importado"
    MANUAL = "manual"


class EstadoAlias(enum.StrEnum):
    """MIT-M7-US03 (#132): ciclo de consentimiento de un alias.

    `propuesto` no se aplica hasta una activación explícita; `retirado` es terminal.
    """
    PROPUESTO = "propuesto"
    ACTIVO = "activo"
    DESACTIVADO = "desactivado"
    RETIRADO = "retirado"


class MetadataSource(enum.StrEnum):
    COMIC_VINE    = "comic_vine"
    GCD           = "gcd"
    ANILIST       = "anilist"
    TEBEOSFERA    = "tebeosfera"
    METRON        = "metron"
    OPEN_LIBRARY  = "open_library"
    FANDOM_DC     = "fandom_dc"
    FANDOM_MARVEL = "fandom_marvel"
    COMICINFO_XML = "comicinfo_xml"
    MANUAL        = "manual"


# ── Tablas M:N ─────────────────────────────────────────────────────────────────

series_genres = Table(
    "series_genres",
    Base.metadata,
    Column(
        "series_id",
        UUID(as_uuid=True),
        ForeignKey("series.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "genre_id",
        UUID(as_uuid=True),
        ForeignKey("genres.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)

issue_characters = Table(
    "issue_characters",
    Base.metadata,
    Column(
        "issue_id",
        UUID(as_uuid=True),
        ForeignKey("issues.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "character_id",
        UUID(as_uuid=True),
        ForeignKey("characters.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("is_main", Boolean, default=False),
)

issue_tags = Table(
    "issue_tags",
    Base.metadata,
    Column(
        "issue_id",
        UUID(as_uuid=True),
        ForeignKey("issues.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "tag_id", UUID(as_uuid=True), ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True
    ),
)

# BL-ETQ1a (#403): asignación de etiqueta a serie con procedencia y protección.
series_tags = Table(
    "series_tags",
    Base.metadata,
    Column(
        "series_id", UUID(as_uuid=True),
        ForeignKey("series.id", ondelete="CASCADE"), primary_key=True,
    ),
    Column(
        "tag_id", UUID(as_uuid=True),
        ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True,
    ),
    Column("source", String(20), nullable=False, server_default="manual"),
    Column("weight", SmallInteger),
    Column("oculta", Boolean, nullable=False, server_default="false"),
    Column("created_at", DateTime(timezone=True), server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), server_default=func.now(), onupdate=func.now()),
    CheckConstraint(
        "source IN ('comic_vine','gcd','anilist','tebeosfera','comicinfo_xml','manual')",
        name="ck_series_tags_source",
    ),
    CheckConstraint("weight IS NULL OR weight BETWEEN 0 AND 100",
                    name="ck_series_tags_weight"),
)


# ── Modelos ────────────────────────────────────────────────────────────────────

class Publisher(Base):
    __tablename__ = "publishers"
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name:          Mapped[str]      = mapped_column(String(255), unique=True, nullable=False)
    country:       Mapped[str|None] = mapped_column(String(100))
    website:       Mapped[str|None] = mapped_column(String(500))
    comic_vine_id: Mapped[int|None] = mapped_column(BigInteger, unique=True)
    metadata_:     Mapped[dict]     = mapped_column("metadata", JSONB, default=dict)
    metadata_source: Mapped[str|None] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    imprints: Mapped[list["Imprint"]] = relationship(
        back_populates="publisher", cascade="all, delete-orphan"
    )
    series:    Mapped[list["Series"]]   = relationship(back_populates="publisher")
    universes: Mapped[list["Universe"]] = relationship(back_populates="publisher")


class Imprint(Base):
    __tablename__ = "imprints"
    __table_args__ = (UniqueConstraint("publisher_id", "name"),)
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    publisher_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("publishers.id", ondelete="CASCADE"), nullable=False
    )
    name:         Mapped[str]      = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    publisher: Mapped["Publisher"] = relationship(back_populates="imprints")


class Universe(Base):
    __tablename__ = "universes"
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name:         Mapped[str]      = mapped_column(String(255), unique=True, nullable=False)
    publisher_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("publishers.id", ondelete="SET NULL")
    )
    description:  Mapped[str|None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    publisher:   Mapped["Publisher|None"]  = relationship(back_populates="universes")
    characters:  Mapped[list["Character"]] = relationship(back_populates="universe")
    story_arcs:  Mapped[list["StoryArc"]]  = relationship(back_populates="universe")


class Genre(Base):
    __tablename__ = "genres"
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name:        Mapped[str]      = mapped_column(String(100), unique=True, nullable=False)
    name_es:     Mapped[str|None] = mapped_column(String(100))
    description: Mapped[str|None] = mapped_column(Text)


class Creator(Base):
    __tablename__ = "creators"
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name:            Mapped[str]      = mapped_column(String(255), nullable=False)
    # #448: normalización propia de nombres de autor (minúsculas, sin acentos, espacios
    # colapsados); generada por Postgres con `f_creator_name_norm`.
    name_norm: Mapped[str | None] = mapped_column(
        String(255), Computed("f_creator_name_norm(name)", persisted=True)
    )
    sort_name:       Mapped[str|None] = mapped_column(String(255))
    nationality:     Mapped[str|None] = mapped_column(String(100))
    birth_year:      Mapped[int|None] = mapped_column(SmallInteger)
    death_year:      Mapped[int|None] = mapped_column(SmallInteger)
    biography:       Mapped[str|None] = mapped_column(Text)
    comic_vine_id:   Mapped[int|None] = mapped_column(BigInteger, unique=True)
    photo_url:       Mapped[str|None] = mapped_column(String(500))
    metadata_:       Mapped[dict]     = mapped_column("metadata", JSONB, default=dict)
    metadata_source: Mapped[str|None] = mapped_column(String(20))
    # H3 (peer review v2): campos que el enricher nunca sobrescribe aunque
    # metadata_source no sea 'manual' — bloqueo granular, no todo-o-nada.
    locked_fields:   Mapped[list]     = mapped_column(ARRAY(String), default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    #: BL-AUT1 (#1739): si es otro nombre de alguien, de quién. Sus créditos están en el elegido y
    #: aquí quedan anotados (`numero`, `papel`, `ya_era_suyo`) para poder separarlos.
    unido_a_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("creators.id", ondelete="RESTRICT",
                                       name="fk_creators_unido_a"))
    creditos_unidos: Mapped[list | None] = mapped_column(JSONB(none_as_null=True))
    __table_args__ = (
        CheckConstraint("unido_a_id <> id", name="ck_creators_no_unido_a_si_mismo"),
        Index("ix_creators_unido_a_id", "unido_a_id",
              postgresql_where=text("unido_a_id IS NOT NULL")),
    )
    issue_credits: Mapped[list["IssueCreator"]] = relationship(back_populates="creator")


class Character(Base):
    __tablename__ = "characters"
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name:                   Mapped[str]      = mapped_column(String(255), nullable=False)
    real_name:              Mapped[str|None] = mapped_column(String(255))
    universe_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("universes.id", ondelete="SET NULL")
    )
    publisher_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("publishers.id", ondelete="SET NULL")
    )
    first_appearance_year:  Mapped[int|None] = mapped_column(SmallInteger)
    description:            Mapped[str|None] = mapped_column(Text)
    comic_vine_id:          Mapped[int|None] = mapped_column(BigInteger, unique=True)
    image_url:              Mapped[str|None] = mapped_column(String(500))
    metadata_:              Mapped[dict]     = mapped_column("metadata", JSONB, default=dict)
    metadata_source:        Mapped[str|None] = mapped_column(String(20))
    locked_fields:          Mapped[list]     = mapped_column(ARRAY(String), default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    #: BL-AUT1 (#1739): como en `Creator`; aquí se anota `numero`, `principal` y `ya_era_suyo`.
    unido_a_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("characters.id", ondelete="RESTRICT",
                                       name="fk_characters_unido_a"))
    creditos_unidos: Mapped[list | None] = mapped_column(JSONB(none_as_null=True))
    __table_args__ = (
        CheckConstraint("unido_a_id <> id", name="ck_characters_no_unido_a_si_mismo"),
        Index("ix_characters_unido_a_id", "unido_a_id",
              postgresql_where=text("unido_a_id IS NOT NULL")),
    )
    universe: Mapped["Universe|None"] = relationship(back_populates="characters")


# #155/BL-D6 (M:N): una serie puede estar en varias colecciones.
collection_series = Table(
    "collection_series",
    Base.metadata,
    Column(
        "collection_id", UUID(as_uuid=True),
        ForeignKey("collections.id", ondelete="CASCADE"), primary_key=True,
    ),
    Column(
        "series_id", UUID(as_uuid=True),
        ForeignKey("series.id", ondelete="CASCADE"), primary_key=True,
    ),
    Column("created_at", DateTime(timezone=True), server_default=func.now()),
)


class Collection(Base):
    """#155/BL-D6: agrupación manual de series con política de auto-búsqueda."""
    __tablename__ = "collections"
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))
    auto_search: Mapped[CollectionAutoSearch] = mapped_column(
        Enum(CollectionAutoSearch, name="collection_auto_search",
             values_callable=lambda e: [m.value for m in e]),
        default=CollectionAutoSearch.HEREDAR, nullable=False)
    #: Portada elegida de una serie miembro; NULL = mosaico automático.
    cover_series_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("series.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    series: Mapped[list["Series"]] = relationship(
        secondary=collection_series, back_populates="collections")
    cover_series: Mapped["Series|None"] = relationship(foreign_keys=[cover_series_id])


class LibrarySavedView(Base):
    """BL-BIB5: búsqueda de la Biblioteca guardada con un nombre (consulta canónica)."""
    __tablename__ = "library_saved_views"
    __table_args__ = (
        CheckConstraint("length(btrim(name)) BETWEEN 1 AND 80",
                        name="ck_library_saved_views_name"),
        CheckConstraint("query <> ''", name="ck_library_saved_views_query"),
        Index("uq_library_saved_views_name_lower", text("lower(name)"), unique=True),
        Index("uq_library_saved_views_query", text("md5(query)"), unique=True),
    )
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    query: Mapped[str] = mapped_column(String(4096), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class IaGasto(Base):
    """BL-IA03, pieza E: libro de gasto de «Investigar con IA», una fila por mes (§7.1).

    Solo cifras: ni texto enviado, ni respuesta, ni modelo, ni host. `detenida` (decisión E1 del
    PO) para la función hasta el mes siguiente cuando el proveedor cobró más que la reserva.
    """
    __tablename__ = "ia_gasto"
    __table_args__ = (
        CheckConstraint("reservado_eur >= 0", name="ck_ia_gasto_reservado"),
        CheckConstraint("peticiones >= 0", name="ck_ia_gasto_peticiones"),
    )
    mes: Mapped[date] = mapped_column(Date, primary_key=True)
    reservado_eur: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), nullable=False, default=Decimal("0"), server_default=text("0"))
    peticiones: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0"))
    detenida: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false"))


class Series(Base):
    __tablename__ = "series"
    __table_args__ = (
        CheckConstraint("parent_series_id IS NULL OR parent_series_id <> id",
                        name="ck_series_parent_no_self"),
    )
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    title:           Mapped[str]      = mapped_column(String(500), nullable=False)
    sort_title:      Mapped[str|None] = mapped_column(String(500))
    # H1 (peer review v2): columna generada por Postgres (f_title_norm(title),
    # ver migración 0006) — espejo de core.matcher.normalize_title. Nunca se
    # asigna desde Python; SQLAlchemy solo la lee de vuelta tras un refresh.
    title_norm: Mapped[str | None] = mapped_column(
        Text, Computed("f_title_norm(title)", persisted=True)
    )
    #: Volumen/edición cuando la fuente o el título lo declaran. No es
    #: identidad; se usa para desambiguar la referencia (Catwoman Vol. 4/5).
    volume: Mapped[int | None] = mapped_column(SmallInteger)
    #: Marca local del coleccionista; no se sincroniza con ninguna fuente.
    favorite: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false"))
    #: CUR4: idioma ISO cuando consta (p. ej. «es», «en»); NULL = sin dato.
    language: Mapped[str | None] = mapped_column(String(10))
    #: CUR4: tipo de edición declarado; NULL = sin dato.
    edition_kind: Mapped[EditionKind | None] = mapped_column(
        Enum(EditionKind, name="edition_kind",
             values_callable=lambda e: [m.value for m in e]), nullable=True)
    #: Referencia humana derivada (título + año + volumen). No única, no es
    #: identidad y no sustituye a `title`/`title_norm`.
    reference_name: Mapped[str | None] = mapped_column(
        Text, Computed("public.f_series_reference(title, start_year, volume)", persisted=True)
    )
    publisher_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("publishers.id", ondelete="SET NULL")
    )
    imprint_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("imprints.id", ondelete="SET NULL")
    )
    universe_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("universes.id", ondelete="SET NULL")
    )
    collections: Mapped[list["Collection"]] = relationship(
        secondary=collection_series, back_populates="series")
    tradition: Mapped[ComicTradition] = mapped_column(
        Enum(
            ComicTradition,
            name="comic_tradition",
            values_callable=lambda obj: [e.value for e in obj],
        ),
        default=ComicTradition.AMERICAN,
    )
    # Clasificación de la serie: `annual` es una línea con numeración propia.
    # No se usa `Issue.format` para esto (ver SeriesKind).
    kind: Mapped[SeriesKind] = mapped_column(
        Enum(SeriesKind, name="series_kind",
             values_callable=lambda obj: [e.value for e in obj]),
        nullable=False, default=SeriesKind.REGULAR,
        server_default=SeriesKind.REGULAR.value,
    )
    #: Para una serie anual, la serie madre. Relación de presentación, no
    #: identidad: se propone/confirma, nunca se deduce solo del título.
    parent_series_id: Mapped[str|None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("series.id", ondelete="SET NULL"), index=True
    )
    start_year:      Mapped[int|None] = mapped_column(SmallInteger)
    end_year:        Mapped[int|None] = mapped_column(SmallInteger)
    total_issues:    Mapped[int|None] = mapped_column(Integer)
    status:          Mapped[str]      = mapped_column(String(50), default="ongoing")
    description:     Mapped[str|None] = mapped_column(Text)
    comic_vine_id:   Mapped[int|None] = mapped_column(BigInteger, unique=True)
    # Fuente separada de comic_vine_id: AniList tiene su propio espacio de
    # IDs (manga/manhwa/manhua, que Comic Vine no indexa bien). Una serie
    # solo se enriquece con UNA de las fuentes según su tradition (ver
    # enricher.py), así que en la práctica nunca tienen más de una a la vez.
    anilist_id:      Mapped[int|None] = mapped_column(BigInteger, unique=True)
    # Tebeosfera no tiene IDs numéricos como Comic Vine/AniList: identifica
    # sus fichas por slug de texto (p.ej. "thorgal_1981_distrinovel").
    tebeosfera_slug: Mapped[str|None] = mapped_column(String(255), unique=True)
    # GCD (C0, descubrimiento — ver docs/adr/0002-enricher-scope.md): sí
    # tiene IDs numéricos, igual que Comic Vine/AniList.
    gcd_id:          Mapped[int|None] = mapped_column(BigInteger, unique=True)
    # Metron: solo series EN/IT; datos CC BY-SA 4.0 (atribución en la UI). Open
    # Library: obra/tomo, clave `OL…W`; nunca una grapa. Columnas paralelas, como
    # las demás fuentes (ADR 0002); una serie usa como mucho una en la práctica.
    metron_id:       Mapped[int|None] = mapped_column(BigInteger, unique=True)
    open_library_id: Mapped[str|None] = mapped_column(String(64), unique=True)
    # Fandom (SCR2, migración 0034): DC Database y Marvel Database identifican sus
    # páginas por título de wiki («Batman Vol 1»), un slug de texto como el de
    # Tebeosfera. Columnas paralelas por fuente (mismo principio que las demás).
    fandom_dc_slug:     Mapped[str|None] = mapped_column(String(255), unique=True)
    fandom_marvel_slug: Mapped[str|None] = mapped_column(String(255), unique=True)
    cover_url:       Mapped[str|None] = mapped_column(String(500))
    metadata_:       Mapped[dict]     = mapped_column("metadata", JSONB, default=dict)
    metadata_source: Mapped[str|None] = mapped_column(String(20))
    # H2 (peer review v2): último intento de enriquecimiento, con o sin
    # match. NULL = nunca intentado. El enricher solo reintenta series con
    # NULL o con más de 30 días — antes reintentaba en CADA ciclo para
    # siempre a las que nunca encontraban fuente, quemando rate limit.
    enrichment_attempted_at: Mapped[datetime|None] = mapped_column(DateTime(timezone=True))
    # H3 (peer review v2): ver Creator.locked_fields.
    locked_fields:   Mapped[list]     = mapped_column(ARRAY(String), default=list)
    # D8: qué números de esta serie busca ZascArr por su cuenta. `ninguno` por
    # defecto y para las series ya existentes (migración 0015): sin opt-in
    # explícito no se genera ni se busca nada nuevo.
    wishlist_policy: Mapped[WishlistPolicy] = mapped_column(
        Enum(WishlistPolicy, name="wishlist_policy",
             values_callable=lambda obj: [e.value for e in obj]),
        nullable=False, default=WishlistPolicy.NONE, server_default=WishlistPolicy.NONE.value)
    # #993: seguir números NUEVOS de esta serie (foro/Prowlarr). Independiente de
    # `wishlist_policy`: una serie puede completar huecos y seguir nuevos a la vez.
    follow_new_issues: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false"))
    #: Frontera de la primera pasada. Se fija a `now()` al activar (solo en la
    # transición false→true); desactivar NO la borra y reactivar la renueva.
    follow_new_issues_since: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    publisher: Mapped["Publisher|None"]  = relationship(back_populates="series")
    issues: Mapped[list["Issue"]] = relationship(
        back_populates="series", cascade="all, delete-orphan"
    )
    genres:    Mapped[list["Genre"]]     = relationship(secondary=series_genres)
    # BL-ETQ1a: relación de lectura; el servicio filtra `oculta=false`.
    tags:      Mapped[list["Tag"]]       = relationship(secondary=series_tags)


class StoryArc(Base):
    __tablename__ = "story_arcs"
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    title:         Mapped[str]      = mapped_column(String(500), nullable=False)
    description:   Mapped[str|None] = mapped_column(Text)
    is_crossover:  Mapped[bool]     = mapped_column(Boolean, default=False)
    universe_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("universes.id", ondelete="SET NULL")
    )
    comic_vine_id: Mapped[int|None] = mapped_column(BigInteger, unique=True)
    metadata_:     Mapped[dict]     = mapped_column("metadata", JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    universe:   Mapped["Universe|None"]          = relationship(back_populates="story_arcs")
    arc_issues: Mapped[list["StoryArcIssue"]] = relationship(
        back_populates="story_arc", cascade="all, delete-orphan"
    )


class Issue(Base):
    __tablename__ = "issues"
    __table_args__ = (UniqueConstraint("series_id", "issue_number", "volume"),)
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    series_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("series.id", ondelete="CASCADE"), nullable=False
    )
    issue_number:    Mapped[str|None]     = mapped_column(String(20))
    #: Clave canónica del número dentro de la serie; conserva sufijos,
    #: decimales y especiales. No es única ni sustituye a `issue_number`.
    number_key: Mapped[str | None] = mapped_column(
        Text, Computed("public.f_number_key(issue_number)", persisted=True)
    )
    volume:          Mapped[int]          = mapped_column(Integer, default=1)
    title:           Mapped[str|None]     = mapped_column(String(500))
    release_date:    Mapped[date|None]    = mapped_column(Date)
    format: Mapped[IssueFormat] = mapped_column(
        Enum(IssueFormat, name="issue_format", values_callable=lambda obj: [e.value for e in obj]),
        default=IssueFormat.SINGLE_ISSUE,
    )
    page_count:      Mapped[int|None]     = mapped_column(Integer)
    isbn:            Mapped[str|None]     = mapped_column(String(20))
    synopsis:        Mapped[str|None]     = mapped_column(Text)
    cover_url:       Mapped[str|None]     = mapped_column(String(500))
    comic_vine_id:   Mapped[int|None]     = mapped_column(BigInteger, unique=True)
    # Fase 2: IDs externos por issue, en columnas paralelas por fuente (mismo
    # principio que Series). Ninguno es obligatorio ni sustituye a `id`.
    gcd_id:          Mapped[int|None]     = mapped_column(BigInteger, unique=True)
    metron_id:       Mapped[int|None]     = mapped_column(BigInteger, unique=True)
    anilist_id:      Mapped[int|None]     = mapped_column(BigInteger, unique=True)
    tebeosfera_slug: Mapped[str|None]     = mapped_column(String(255), unique=True)
    # Fandom (SCR2, migración 0034): título de la página del número en su wiki.
    fandom_dc_slug:     Mapped[str|None] = mapped_column(String(255), unique=True)
    fandom_marvel_slug: Mapped[str|None] = mapped_column(String(255), unique=True)
    sort_order:      Mapped[float|None]   = mapped_column(Float)
    metadata_:       Mapped[dict]         = mapped_column("metadata", JSONB, default=dict)
    metadata_source: Mapped[str|None]     = mapped_column(String(20))
    # H2/H3 (peer review v2): ver Series.enrichment_attempted_at / Creator.locked_fields.
    enrichment_attempted_at: Mapped[datetime|None] = mapped_column(DateTime(timezone=True))
    # BL-D3 (#154): última pasada del escaneo de mejor edición para este número.
    upgrade_scanned_at: Mapped[datetime|None] = mapped_column(DateTime(timezone=True))
    locked_fields:   Mapped[list]         = mapped_column(ARRAY(String), default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    series:           Mapped["Series"]               = relationship(back_populates="issues")
    credits: Mapped[list["IssueCreator"]] = relationship(
        back_populates="issue", cascade="all, delete-orphan"
    )
    files:            Mapped[list["File"]]            = relationship(back_populates="issue")
    characters:       Mapped[list["Character"]]       = relationship(secondary=issue_characters)
    tags:             Mapped[list["Tag"]]              = relationship(secondary=issue_tags)
    reading_progress: Mapped["ReadingProgress|None"] = relationship(
        back_populates="issue", uselist=False
    )


class IssueCreator(Base):
    __tablename__ = "issue_creators"
    issue_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("issues.id", ondelete="CASCADE"), primary_key=True
    )
    creator_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("creators.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[CreatorRole] = mapped_column(
        Enum(CreatorRole, name="creator_role", values_callable=lambda obj: [e.value for e in obj]),
        primary_key=True,
    )
    issue:   Mapped["Issue"]   = relationship(back_populates="credits")
    creator: Mapped["Creator"] = relationship(back_populates="issue_credits")


class StoryArcIssue(Base):
    __tablename__ = "story_arc_issues"
    story_arc_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("story_arcs.id", ondelete="CASCADE"), primary_key=True
    )
    issue_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("issues.id", ondelete="CASCADE"), primary_key=True
    )
    reading_order: Mapped[int] = mapped_column(Integer, nullable=False)
    story_arc: Mapped["StoryArc"] = relationship(back_populates="arc_issues")
    issue:     Mapped["Issue"]    = relationship()


class UpgradeProposal(Base):
    """BL-D3 (#154): una edición mejor encontrada para un número que ya tienes.

    Es una PROPUESTA: no sustituye ni borra archivos. El enlace se guarda para
    poder confirmarlo; el token de descarga se firma aparte y caduca.
    """
    __tablename__ = "upgrade_proposals"
    __table_args__ = (
        UniqueConstraint("issue_id", "candidate_url"),
        Index("ix_upgrade_proposals_issue_status", "issue_id", "status"),
    )
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    issue_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("issues.id", ondelete="CASCADE"), nullable=False)
    file_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("files.id", ondelete="SET NULL"))
    current_tier: Mapped[int] = mapped_column(Integer, default=0)
    candidate_title: Mapped[str] = mapped_column(String(500), nullable=False)
    candidate_indexer: Mapped[str] = mapped_column(String(100), nullable=False)
    candidate_url: Mapped[str] = mapped_column(Text, nullable=False)
    candidate_size_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    candidate_seeders: Mapped[int] = mapped_column(Integer, default=0)
    candidate_tier: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="pendiente",
                                        server_default="pendiente", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    issue: Mapped["Issue"] = relationship()
    file: Mapped["File|None"] = relationship()


class Tag(Base):
    __tablename__ = "tags"
    id:    Mapped[str]      = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name:  Mapped[str]      = mapped_column(String(100), nullable=False)
    # D-1: único espacio visible del MVP; el CHECK de 0022 lo limita.
    namespace: Mapped[str] = mapped_column(String(16), nullable=False, default="etiqueta",
                                            server_default="etiqueta")
    # Generada por Postgres (f_tag_norm(name)); nunca se asigna desde Python.
    name_norm: Mapped[str | None] = mapped_column(
        Text, Computed("f_tag_norm(name)", persisted=True)
    )
    color: Mapped[str|None] = mapped_column(String(7))
    series: Mapped[list["Series"]] = relationship(secondary=series_tags, back_populates="tags")


class LibraryRoot(Base):
    """Una raíz de biblioteca: un disco/montaje donde viven los archivos (#156, ADR 0020).

    `path` es la ruta del CONTENEDOR; `host_path` es la ruta del host solo para mostrar.
    """
    __tablename__ = "library_roots"
    __table_args__ = (
        CheckConstraint(
            "path LIKE '/%' AND path <> '/' "
            "AND path NOT LIKE '%/' AND path NOT LIKE '%//%' "
            "AND path NOT LIKE '%/../%' AND path NOT LIKE '%/..' "
            "AND path NOT LIKE '%/./%' AND path NOT LIKE '%/.' "
            "AND path NOT LIKE '%/.zascarr%'",
            name="ck_library_root_path",
        ),
        CheckConstraint("is_default = false OR enabled = true",
                        name="ck_library_root_default_enabled"),
        Index("uq_library_roots_default", "is_default", unique=True,
              postgresql_where=text("is_default")),
    )
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4,
                                    server_default=text("gen_random_uuid()"))
    name: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    path: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    host_path: Mapped[str | None] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True,
                                          server_default="true")
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False,
                                             server_default="false")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    traditions: Mapped[list["LibraryRootTradition"]] = relationship(
        back_populates="root", cascade="all, delete-orphan")


class LibraryRootTradition(Base):
    """Mapeo tradición -> raíz. Una raíz puede servir N tradiciones; cada tradición una sola."""
    __tablename__ = "library_root_traditions"
    __table_args__ = (
        UniqueConstraint("tradition", name="uq_library_root_traditions_tradition"),
        Index("ix_library_root_traditions_tradition", "tradition"),
    )
    root_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("library_roots.id", ondelete="CASCADE"), primary_key=True)
    tradition: Mapped[ComicTradition] = mapped_column(
        Enum(ComicTradition, name="comic_tradition",
             values_callable=lambda obj: [e.value for e in obj]),
        primary_key=True)
    root: Mapped[LibraryRoot] = relationship(back_populates="traditions")


class File(Base):
    __tablename__ = "files"
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    issue_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("issues.id", ondelete="SET NULL")
    )
    file_path: Mapped[str] = mapped_column(String(1000), unique=True, nullable=False)
    #: Raíz explícita (#156). NULL = archivo fuera de toda raíz conocida.
    root_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("library_roots.id", ondelete="RESTRICT"), index=True)
    file_name:           Mapped[str]          = mapped_column(String(500), nullable=False)
    file_format: Mapped[FileFormat] = mapped_column(
        Enum(FileFormat, name="file_format", values_callable=lambda obj: [e.value for e in obj]),
        nullable=False,
    )
    file_size_bytes:     Mapped[int|None]     = mapped_column(BigInteger)
    # BL-R9 (rescan): instante de modificación (st_mtime_ns) del fichero que describen
    # `file_size_bytes` y `sha256_hash`. Lo escribe TODO escritor de un hash (importador,
    # adoptador, reenlace, re-triaje, etiquetador): el stat guardado describe los bytes del
    # hash guardado. NULL = línea de base sin fijar (el rescan la re-tría una vez).
    file_mtime_ns:       Mapped[int|None]     = mapped_column(BigInteger)
    sha256_hash:         Mapped[str|None]     = mapped_column(String(64), index=True)
    # Integridad (ficha benchmark-integridad-hash-dedupe): hash del fichero
    # TAL COMO SE IMPORTÓ, antes de la primera reescritura por B6 — escribir
    # ComicInfo.xml cambia los bytes, así que `sha256_hash` deja de valer para
    # reconocer el original cuando vuelve a llegar. El dedupe busca por
    # `sha256_hash` O `original_sha256`; se fija la primera vez que B6 reemplaza
    # un CBZ y nunca se sobrescribe. NULL = no reescrito aún (o era CBR/PDF).
    original_sha256:     Mapped[str|None]     = mapped_column(String(64), index=True)
    source_tag:          Mapped[str|None]     = mapped_column(String(50))
    width_px:            Mapped[int|None]     = mapped_column(Integer)
    covered_issue_ids: Mapped[list] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)
    quality:             Mapped[str|None]     = mapped_column(String(50))
    is_verified:         Mapped[bool]         = mapped_column(Boolean, default=False)
    metadata_source:     Mapped[str|None]     = mapped_column(String(20))
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    metadata_:           Mapped[dict]         = mapped_column("metadata", JSONB, default=dict)
    # B2: el coleccionista descartó este archivo desde la bandeja de
    # pendientes ("ignorar"). Distinto de tener issue_id — un archivo
    # puede seguir sin issue_id (posible hueco del enricher) sin haber
    # sido nunca revisado ni descartado a mano.
    review_dismissed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # B7: si el fichero desaparece del disco (borrado a mano fuera de
    # ZascArr) deja de "contar como que lo tienes" sin que nadie tenga
    # que avisar — Importer.scan_and_import() lo detecta en cada ciclo
    # (ver Importer._detectar_desaparecidos). Se revierte solo si el
    # fichero reaparece (disco de red que estuvo desmontado, etc.) — el
    # File nunca se borra por esto, solo se marca.
    is_missing: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    missing_since:       Mapped[datetime|None] = mapped_column(DateTime(timezone=True))
    issue: Mapped["Issue|None"] = relationship(back_populates="files")


class AsignacionEstado(enum.StrEnum):
    """Estados PERSISTIDOS de una operación de asignación (ADR 0006, migración 0017).

    Son solo cuatro. Los RESULTADOS que el servicio devuelve al cliente no son estados. Los
    RECUPERABLES (`pendiente`, `reparacion_pendiente`, `asignado_limpieza_pendiente`) dejan la
    operación `preparada` o `confirmada`, es decir, VIVA, con su reserva intacta: una reparación
    pendiente no debe liberar el destino por accidente. `destino_ocupado`, en cambio, CANCELA la
    operación y libera la reserva (el reintento reserva el siguiente nombre libre)."""
    PREPARADA = "preparada"      # reservada; el origen sigue siendo la única copia confirmada
    CONFIRMADA = "confirmada"    # la BD ya apunta al destino; falta (o falló) retirar el origen
    LIMPIADA = "limpiada"        # terminada: el origen se retiró
    CANCELADA = "cancelada"      # abandonada sin efecto (p. ej. el destino lo ocupó un ajeno)


#: Estados que RESERVAN archivo y destino (índices únicos parciales). Fuente única: la migración
#: 0017 y las pruebas comparan contra esta constante.
ASIGNACION_ESTADOS_VIVOS = (AsignacionEstado.PREPARADA, AsignacionEstado.CONFIRMADA)
_VIVOS_SQL = "estado IN ('preparada', 'confirmada')"


class AsignacionOperacion(Base):
    """Una asignación de un archivo a una serie y número, recuperable tras un fallo (ADR 0006)."""
    __tablename__ = "asignacion_operaciones"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('limpiada', 'cancelada') "
            "OR (file_id IS NOT NULL AND series_id IS NOT NULL)",
            name="ck_asignacion_viva_con_referencias",
        ),
        CheckConstraint(
            "origen <> destino AND temporal <> destino AND temporal <> origen",
            name="ck_asignacion_rutas_distintas",
        ),
        CheckConstraint("size_bytes >= 0", name="ck_asignacion_tamano"),
        CheckConstraint("epoca >= 0", name="ck_asignacion_epoca"),
        CheckConstraint("length(btrim(issue_number)) > 0", name="ck_asignacion_issue_number"),
        CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="ck_asignacion_sha256"),
        Index(
            "uq_asignacion_viva_por_archivo",
            "file_id",
            unique=True,
            postgresql_where=text(_VIVOS_SQL),
        ),
        Index(
            "uq_asignacion_viva_por_destino",
            "destino",
            unique=True,
            postgresql_where=text(_VIVOS_SQL),
        ),
        Index("ix_asignacion_viva_creada", "creada", postgresql_where=text(_VIVOS_SQL)),
        # Declarados a mano (no `index=True`, que los llamaría `ix_asignacion_operaciones_*`):
        # mismos nombres que la migración 0017, para que Alembic no proponga renombrarlos.
        Index("ix_asignacion_file_id", "file_id"),
        Index("ix_asignacion_series_id", "series_id"),
    )
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4,
                                    server_default=text("gen_random_uuid()"))
    # SET NULL + el CHECK de arriba: borrar un archivo/serie con una operación VIVA falla; con una
    # cerrada procede y la fila queda como historial.
    file_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("files.id", ondelete="SET NULL"))
    series_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("series.id", ondelete="SET NULL"))
    #: Raíz elegida al preparar la operación (#156); las filas antiguas quedan NULL.
    root_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("library_roots.id", ondelete="RESTRICT"))
    estado: Mapped[AsignacionEstado] = mapped_column(
        Enum(AsignacionEstado, name="asignacion_estado",
             values_callable=lambda obj: [e.value for e in obj]),
        nullable=False, default=AsignacionEstado.PREPARADA,
        server_default=AsignacionEstado.PREPARADA.value)
    origen: Mapped[str] = mapped_column(String(1000), nullable=False)
    # El destino EFECTIVO, no el canónico.
    destino: Mapped[str] = mapped_column(String(1000), nullable=False)
    temporal: Mapped[str] = mapped_column(String(1000), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    mtime_ns: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    issue_number: Mapped[str] = mapped_column(String(20), nullable=False)
    formato: Mapped[IssueFormat] = mapped_column(
        Enum(IssueFormat, name="issue_format",
             values_callable=lambda obj: [e.value for e in obj]),
        nullable=False)
    aprender_alias: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True,
                                                 server_default="true")
    # Ficha de vallado: cada ejecutor que toma la operación la incrementa; sus escrituras llevan
    # `AND epoca = <la suya>`.
    epoca: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    creada: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    actualizada: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class PaqueteEstado(enum.StrEnum):
    """Estado durable de una extracción de paquete (#344). Corte 3 termina en `verificado`."""
    LISTANDO = "listando"
    EXTRAYENDO = "extrayendo"
    VERIFICANDO = "verificando"
    VERIFICADO = "verificado"
    PUBLICANDO = "publicando"
    IMPORTANDO = "importando"
    IMPORTADO = "importado"
    ERROR = "error"


class ApartadoEstado(enum.StrEnum):
    """Estado persistido de una operación de apartar duplicados (ADR 0017, 0030)."""
    EN_CURSO = "en_curso"
    CONFIRMADA = "confirmada"
    DESHECHA = "deshecha"
    CANCELADA = "cancelada"


class ApartadoGrupoEstado(enum.StrEnum):
    """Estado por grupo; `rechazado`/`error` no se presentan como resueltos."""
    PENDIENTE = "pendiente"
    MOVIDO = "movido"
    DESHECHO = "deshecho"
    RECHAZADO = "rechazado"
    ERROR = "error"


class AltaEstado(enum.StrEnum):
    """Estado de una operación de alta de serie (migración 0018). `creada`: la confirmación
    creó la serie; `deshecha`: el deshacer la borró y esa operación **no puede volver a
    crearla**."""
    CREADA = "creada"
    DESHECHA = "deshecha"


class AltaOperacion(Base):
    """Comprobante de una operación de alta de la superficie de revisión (rebanada 2b, 0018).

    **No es un historial de auditoría**: existe para reconocer un reintento del mismo token
    (devolver el mismo resultado) y para que un reintento atrasado NO revierta un «deshacer».
    Se purga pasadas 24 h **y** una vez caducado el token. Guarda lo mínimo —sin token, sesión
    ni credenciales— y **`series_id` no es una clave foránea**: borrar la serie no debe borrar
    su comprobante (con `CASCADE` el reintento volvería a crearla)."""
    __tablename__ = "alta_operaciones"
    __table_args__ = (Index("ix_alta_operaciones_purga", "creada"),)
    operacion_id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True)
    series_id: Mapped[str] = mapped_column(UUID(as_uuid=True), nullable=False)
    estado: Mapped[AltaEstado] = mapped_column(
        Enum(AltaEstado, name="alta_estado", values_callable=lambda obj: [e.value for e in obj]),
        nullable=False)
    token_hasta: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    creada: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)
    actualizada: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)


class VinculacionOperacion(Base):
    """Informe INMUTABLE de una operación de revisión (rebanada 2d, migración 0019).

    Se escribe una sola vez, en la misma transacción que los cambios que describe (un disparador
    de la migración rechaza todo `UPDATE`). **No es un historial de auditoría**: sirve para devolver
    el mismo resultado ante un reintento, también tras un reinicio, y se purga pasadas 24 h
    **y** caducado el token. Sin token, sesión, rutas, nombres ni hash. `series_id` no es
    clave foránea: borrar la serie no borra el informe.

    BL-SER1 (#303): además de las vinculaciones (`resultado.tipo` ausente), guarda los informes de
    RETIRADA de una serie (`resultado.tipo = "retirada_serie"`). Es el mismo contrato de almacén
    inmutable y purgado; quien lee un tipo filtra por `tipo` y no mezcla los dos."""
    __tablename__ = "vinculacion_operaciones"
    __table_args__ = (Index("ix_vinculacion_operaciones_purga", "creada"),)
    operacion_id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True)
    series_id: Mapped[str] = mapped_column(UUID(as_uuid=True), nullable=False)
    resultado: Mapped[dict] = mapped_column(JSONB, nullable=False)
    token_hasta: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    creada: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)


class ApartadoOperacion(Base):
    """Comprobante durable de una operación de apartar copias idénticas (#264, ADR 0017).

    `id` es a la vez el `operacion_id` del token. No guarda el token ni rutas
    completas: el detalle por grupo vive en `apartado_grupos.detalle`."""
    __tablename__ = "apartado_operaciones"
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    #: Raíz de la cuarentena (#156); las operaciones antiguas quedan NULL.
    root_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("library_roots.id", ondelete="RESTRICT"))
    #: `apartar` mueve la copia a cuarentena; `enlazar` además deja un enlace
    #: duro a la copia que se queda. Las operaciones antiguas son `apartar`.
    modo: Mapped[str] = mapped_column(
        String(20), nullable=False, default="apartar", server_default="apartar")
    estado: Mapped[ApartadoEstado] = mapped_column(
        Enum(ApartadoEstado, name="apartado_estado",
             values_callable=lambda obj: [e.value for e in obj]),
        nullable=False, default=ApartadoEstado.EN_CURSO,
        server_default=ApartadoEstado.EN_CURSO.value)
    token_hasta: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    creada: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)
    actualizada: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)
    total_grupos: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0")
    total_archivos: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0")
    total_bytes: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0")
    resultado: Mapped[dict | None] = mapped_column(JSONB)
    grupos: Mapped[list["ApartadoGrupo"]] = relationship(
        back_populates="operacion", cascade="all, delete-orphan")


class ApartadoGrupo(Base):
    """Un grupo de contenido idéntico dentro de una operación de apartado."""
    __tablename__ = "apartado_grupos"
    __table_args__ = (
        UniqueConstraint("operacion_id", "grupo_clave", name="uq_apartado_grupo_operacion_clave"),
        Index("ix_apartado_grupos_operacion", "operacion_id"),
        Index("ix_apartado_grupos_estado", "estado"),
    )
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    operacion_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("apartado_operaciones.id", ondelete="CASCADE"),
        nullable=False)
    grupo_clave: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    estado: Mapped[ApartadoGrupoEstado] = mapped_column(
        Enum(ApartadoGrupoEstado, name="apartado_grupo_estado",
             values_callable=lambda obj: [e.value for e in obj]),
        nullable=False, default=ApartadoGrupoEstado.PENDIENTE,
        server_default=ApartadoGrupoEstado.PENDIENTE.value)
    detalle: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    operacion: Mapped[ApartadoOperacion] = relationship(back_populates="grupos")


class Wishlist(Base):
    __tablename__ = "wishlist"
    __table_args__ = (
        CheckConstraint(
            "series_id IS NOT NULL OR issue_id IS NOT NULL", name="wishlist_target_check"
        ),
        Index("uq_wishlist_seguimiento_numero", "series_id", "numero", unique=True,
              postgresql_where=text("origen <> 'manual' AND numero IS NOT NULL")),
    )
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    series_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("series.id", ondelete="CASCADE")
    )
    issue_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("issues.id", ondelete="CASCADE")
    )
    status: Mapped[WishlistStatus] = mapped_column(
        Enum(
            WishlistStatus,
            name="wishlist_status",
            values_callable=lambda obj: [e.value for e in obj],
        ),
        default=WishlistStatus.WANTED,
    )
    priority:         Mapped[int]             = mapped_column(Integer, default=5)
    search_query:     Mapped[str|None]        = mapped_column(String(500))
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_searched_at: Mapped[datetime|None]   = mapped_column(DateTime(timezone=True))
    downloaded_at:    Mapped[datetime|None]   = mapped_column(DateTime(timezone=True))
    notes:            Mapped[str|None]        = mapped_column(Text)
    #: BL-IDIOMA1: idioma que se quiere descargar para este deseo (ISO corto).
    #: NULL = «cualquier idioma»: no se hereda del idioma de la edición.
    language:         Mapped[str|None]        = mapped_column(String(10))
    #: BL-CAND1: candidatos seguros encontrados por una búsqueda o el seguimiento.
    #: Se guardan para ofrecer «Enviar este» sin volver a buscar. La clave de
    #: Prowlarr se sustituye por un marcador; nunca se guarda en claro.
    candidates:       Mapped[list]            = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"))
    # D1: solo observabilidad (qué backend, qué hash) — no participan en
    # detectar si algo terminó; eso lo hace Orchestrator.check_completions
    # comprobando si ya existe un File enlazado, agnóstico de backend.
    download_ref:     Mapped[str|None]        = mapped_column(String(255))
    download_backend: Mapped[str|None]        = mapped_column(String(20))
    # D8: de dónde salió este item. `manual` para todo lo que ya existía
    # (migración 0015): la retirada de items de política NUNCA puede tocar lo
    # que pidió el coleccionista.
    origen: Mapped[WishlistOrigin] = mapped_column(
        Enum(WishlistOrigin, name="wishlist_origen",
             values_callable=lambda obj: [e.value for e in obj]),
        nullable=False, default=WishlistOrigin.MANUAL,
        server_default=WishlistOrigin.MANUAL.value)
    # D8: número pedido, cuando el item lo pide por número. Es INTEGER a
    # propósito: así `04` y `4` son el mismo valor por construcción (el matcher
    # ya tuvo un bug de ceros: el issue #0 no encontraba nunca su fila), y el
    # índice único parcial puede ser una comparación de enteros. NULL = item de
    # serie o manual sin número.
    numero: Mapped[int|None] = mapped_column(Integer)
    # D9: por qué la última pasada del orquestador no avanzó (texto en
    # español, para la UI) — nunca secretos ni cuerpos HTTP completos.
    # Sin timestamp propio: se correlaciona con last_searched_at, ya
    # marcado en el mismo punto donde se decide la causa.
    last_error:       Mapped[str|None]        = mapped_column(Text)
    # T-62: backoff de envío. `retry_count` son los fallos consecutivos del
    # cliente de descargas; `next_retry_at` es el momento antes del cual el
    # ciclo automático no vuelve a intentarlo. Los limpia un envío correcto o
    # el reintento manual del coleccionista (`WishlistService.retry`).
    retry_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0"))
    next_retry_at:    Mapped[datetime|None]   = mapped_column(DateTime(timezone=True))
    series: Mapped["Series|None"] = relationship()
    issue:  Mapped["Issue|None"]  = relationship()


class SeguimientoVisto(Base):
    """#993: estado de las fuentes de seguimiento (sin guardar enlaces ni títulos).

    Una fila por `(fuente, clave)`: temas del foro (`tema:<id>`) y releases de
    Prowlarr (`release:<hash>`); la rotación de series usa `serie:<uuid>`.
    """
    __tablename__ = "seguimiento_vistos"
    __table_args__ = (
        UniqueConstraint("fuente", "clave", name="uq_seguimiento_vistos_fuente_clave"),
        Index("ix_seguimiento_vistos_visto_en", "visto_en"),
    )
    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    fuente: Mapped[str] = mapped_column(String(20), nullable=False)
    clave: Mapped[str] = mapped_column(String(255), nullable=False)
    huella: Mapped[str | None] = mapped_column(String(255))
    visto_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now())
    procesado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Note(Base):
    """BL-WK4 (#342): nota libre de colección, de una serie o de un número.

    Es una tabla propia a propósito: `ReadingProgress.notes` describe la lectura
    y `Wishlist.notes` el deseo. Aquí solo hay texto de la persona y a qué
    entidad pertenece; nunca usuario, IP ni HTML interpretado.
    """
    __tablename__ = "notes"
    __table_args__ = (
        CheckConstraint(
            "(series_id IS NOT NULL) <> (issue_id IS NOT NULL)",
            name="ck_notes_una_entidad"),
        Index(
            "uq_notes_series", "series_id", unique=True,
            postgresql_where=text("series_id IS NOT NULL")),
        Index(
            "uq_notes_issue", "issue_id", unique=True,
            postgresql_where=text("issue_id IS NOT NULL")),
    )
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    series_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("series.id", ondelete="CASCADE"))
    issue_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("issues.id", ondelete="CASCADE"))
    texto: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class ReadingProgress(Base):
    __tablename__ = "reading_progress"
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    issue_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("issues.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    status: Mapped[ReadingStatus] = mapped_column(
        Enum(
            ReadingStatus, name="reading_status", values_callable=lambda obj: [e.value for e in obj]
        ),
        default=ReadingStatus.UNREAD,
    )
    current_page: Mapped[int]           = mapped_column(Integer, default=0)
    #: BL-LEC1 (#824): archivo concreto que se estaba leyendo. NULL en progresos antiguos.
    file_id:      Mapped[str|None]      = mapped_column(
        UUID(as_uuid=True), ForeignKey("files.id", ondelete="SET NULL"), index=True)
    rating:       Mapped[int|None]      = mapped_column(SmallInteger)
    started_at:   Mapped[datetime|None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime|None] = mapped_column(DateTime(timezone=True))
    notes:        Mapped[str|None]      = mapped_column(Text)
    #: #1088: última lectura real (no se toca al marcar visto).
    last_read_at: Mapped[datetime|None] = mapped_column(DateTime(timezone=True))
    issue: Mapped["Issue"] = relationship(back_populates="reading_progress")


class ReadingGoal(Base):
    """BL-OBJ1: serie o saga que la persona se propone leer («Quiero leer»)."""
    __tablename__ = "reading_goals"
    __table_args__ = (
        CheckConstraint("num_nonnulls(series_id, story_arc_id) = 1",
                        name="ck_reading_goals_un_destino"),
    )
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    series_id: Mapped[str|None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("series.id", ondelete="CASCADE"), unique=True)
    story_arc_id: Mapped[str|None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("story_arcs.id", ondelete="CASCADE"), unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)


class CompletionGoal(Base):
    """BL-META1: serie o saga que la persona se propone completar («Quiero completar»)."""
    __tablename__ = "completion_goals"
    __table_args__ = (
        CheckConstraint("num_nonnulls(series_id, story_arc_id) = 1",
                        name="ck_completion_goals_un_destino"),
    )
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    series_id: Mapped[str|None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("series.id", ondelete="CASCADE"), unique=True)
    story_arc_id: Mapped[str|None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("story_arcs.id", ondelete="CASCADE"), unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)


class ReadingList(Base):
    __tablename__ = "reading_lists"
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    name:        Mapped[str]      = mapped_column(String(255), nullable=False)
    description: Mapped[str|None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    items: Mapped[list["ReadingListItem"]] = relationship(
        back_populates="reading_list", cascade="all, delete-orphan"
    )


class HttpCache(Base):
    """Caché HTTP condicional del proceso (SCR1, migración 0037).

    Una fila por URL canónica y método (`url_hash`), con dos horizontes: `fresh_until`
    (se sirve sin red) y `retain_until` (hasta ahí se puede revalidar con ETag/Last-Modified;
    después la purga la borra). `is_negative` marca una respuesta negativa corta (404/410 o
    `missingtitle`): no guarda cuerpo. El cuerpo va comprimido en `body_zlib` (tope 2 MiB) y
    `url_canonical` redacta credenciales. No la tocan las portadas (esas van por su caché local).
    """

    __tablename__ = "http_cache"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    url_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    url_canonical: Mapped[str] = mapped_column(Text, nullable=False)
    domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    status_code: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(255))
    is_negative: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false")
    etag: Mapped[str | None] = mapped_column(Text)
    last_modified: Mapped[str | None] = mapped_column(Text)
    body_zlib: Mapped[bytes | None] = mapped_column(LargeBinary)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fresh_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    retain_until: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True)


class ImportRun(Base):
    """Un ciclo de Importer.scan_and_import(). Persistido para poder
    responder "¿qué pasó en el ciclo de las 03:00?" desde una futura UI
    sin depender solo de los logs (idea rescatada de zascarr: scrape_runs)."""
    __tablename__ = "import_runs"
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    started_at:      Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at:     Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    files_scanned:   Mapped[int]      = mapped_column(Integer, default=0)
    imported_count:  Mapped[int]      = mapped_column(Integer, default=0)
    duplicate_count: Mapped[int]      = mapped_column(Integer, default=0)
    unsorted_count:  Mapped[int]      = mapped_column(Integer, default=0)
    error_count:     Mapped[int]      = mapped_column(Integer, default=0)
    # B7: ficheros ya en biblioteca que dejaron de existir en disco desde
    # el ciclo anterior — no cuenta llegadas nuevas (eso es imported_count).
    disappeared_count: Mapped[int]    = mapped_column(Integer, default=0, server_default="0")
    # {"imported": [...], "duplicates": [...], "unsorted": [...], "errors": [...]}
    # — cada entrada es una línea legible, no un objeto estructurado: este
    # informe está pensado para mostrarse tal cual, no para consultarse campo
    # a campo (para eso ya están los contadores de arriba).
    details:         Mapped[dict]     = mapped_column(JSONB, default=dict)


class ReadingListItem(Base):
    __tablename__ = "reading_list_items"
    reading_list_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("reading_lists.id", ondelete="CASCADE"), primary_key=True
    )
    issue_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("issues.id", ondelete="CASCADE"), primary_key=True
    )
    position:        Mapped[int] = mapped_column(Integer, nullable=False)
    reading_list: Mapped["ReadingList"] = relationship(back_populates="items")
    issue:        Mapped["Issue"]       = relationship()


class LegalAcknowledgment(Base):
    """Blindaje legal: sin user_id — ZascArr es de un solo operador,
    sin autenticación. "¿Aceptado?" es "¿existe una fila con
    legal_version == la versión actual?" (hash de LEGAL.md, ver
    services/legal.py), no un estado por usuario."""
    __tablename__ = "legal_acknowledgments"
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    accepted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    legal_version: Mapped[str]      = mapped_column(String(64), nullable=False)


class McpCredential(Base):
    """BL-IA11: clave de conexión del MCP de solo lectura. Solo se guarda su SHA-256."""
    __tablename__ = "mcp_credentials"
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    public_id: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    label: Mapped[str] = mapped_column(String(60), nullable=False)
    secret_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    scopes: Mapped[list] = mapped_column(ARRAY(Text), nullable=False)
    #: Versión de sesión con la que se creó: al cambiar la contraseña, la clave deja de valer.
    session_version: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime|None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime|None] = mapped_column(DateTime(timezone=True))


class RuntimeSetting(Base):
    """D11: ajustes de integraciones (Comic Vine, Prowlarr, Transmission,
    aMule) editables desde /ui/ajustes, sin editar .env ni reiniciar.

    Fila única (id=1 fijo, mismo patrón singleton que
    LegalAcknowledgment pero con una sola fila en vez de "la más
    reciente"): un JSONB con solo los campos que el coleccionista
    cambió alguna vez desde la UI. NO es una segunda fuente de verdad
    de configuración — config.py/.env siguen declarando todos los
    campos, tipos y valores por defecto (CLAUDE.md §2); esto es
    exclusivamente el override en caliente que services/
    runtime_settings.py aplica sobre el Settings ya cacheado."""
    __tablename__ = "runtime_settings"
    id:         Mapped[int]      = mapped_column(Integer, primary_key=True, default=1)
    values:     Mapped[dict]     = mapped_column(JSONB, default=dict, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class DeclaracionCarpeta(Base):
    """MIT-M7 (#130): significado declarado de una carpeta, versionado por filas.

    Cada cambio semántico o de ciclo inserta una fila nueva y cierra la anterior
    (`vigente_hasta`). No se borra historial ni se actualizan versiones cerradas.
    `contexto_raiz` es una ruta relativa normalizada y es inmutable por
    `declaracion_id`: cambiar de carpeta es una declaración nueva.
    """
    __tablename__ = "declaraciones_carpeta"
    __table_args__ = (
        UniqueConstraint("declaracion_id", "version",
                         name="uq_declaraciones_carpeta_declaracion_version"),
        Index("uq_declaraciones_carpeta_vigente", "declaracion_id", unique=True,
              postgresql_where=text("vigente_hasta IS NULL")),
        Index("uq_declaraciones_carpeta_raiz_local_activa", "contexto_raiz", unique=True,
              postgresql_where=text(
                  "vigente_hasta IS NULL AND origen = 'local' AND estado = 'activa'")),
        Index("ix_declaraciones_carpeta_contexto_raiz", "contexto_raiz"),
        Index("ix_declaraciones_carpeta_vigente_hasta", "vigente_hasta"),
    )
    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    declaracion_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    contexto_raiz: Mapped[str] = mapped_column(Text, nullable=False)
    incluir_descendientes: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False,
                                                        server_default=text("false"))
    tipo_de_significado: Mapped[TipoSignificadoCarpeta] = mapped_column(
        Enum(TipoSignificadoCarpeta, name="tipo_significado_carpeta",
             values_callable=lambda obj: [e.value for e in obj]), nullable=False)
    origen: Mapped[OrigenRegla] = mapped_column(
        Enum(OrigenRegla, name="origen_regla",
             values_callable=lambda obj: [e.value for e in obj]), nullable=False)
    estado: Mapped[EstadoRegla] = mapped_column(
        Enum(EstadoRegla, name="estado_regla",
             values_callable=lambda obj: [e.value for e in obj]), nullable=False)
    vigente_desde: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                    server_default=func.now())
    vigente_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    procedencia: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict,
                                              server_default=text("'{}'::jsonb"))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                server_default=func.now())


class CorrespondenciaContexto(Base):
    """MIT-M7 (#131): correspondencia local versionada carpeta → destino.

    Referencia una versión exacta de una declaración; si la declaración cambia,
    la correspondencia queda desactualizada y no se aplica. No crea, mueve ni
    vincula nada: solo prepara propuestas.
    """
    __tablename__ = "correspondencias_contexto"
    __table_args__ = (
        UniqueConstraint("correspondencia_id", "version",
                         name="uq_correspondencias_contexto_identidad_version"),
        Index("uq_correspondencias_contexto_vigente", "correspondencia_id", unique=True,
              postgresql_where=text("vigente_hasta IS NULL")),
        Index("ix_correspondencias_contexto_declaracion", "declaracion_version_id"),
        Index("ix_correspondencias_contexto_estado", "estado"),
        Index("ix_correspondencias_contexto_destino", "destino_tipo", "destino_id"),
        Index("ix_correspondencias_contexto_raiz", "contexto_raiz"),
        Index("ix_correspondencias_contexto_vigente_hasta", "vigente_hasta"),
    )
    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    correspondencia_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    supersedes_id: Mapped[UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("correspondencias_contexto.id", ondelete="SET NULL"))
    declaracion_version_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("declaraciones_carpeta.id", ondelete="RESTRICT"),
        nullable=False)
    contexto_raiz: Mapped[str] = mapped_column(Text, nullable=False)
    incluir_descendientes: Mapped[bool] = mapped_column(Boolean, nullable=False,
                                                        default=False, server_default=text("false"))
    tipo_de_registro: Mapped[TipoRegistro | None] = mapped_column(
        Enum(TipoRegistro, name="tipo_registro",
             values_callable=lambda obj: [e.value for e in obj]))
    destino_tipo: Mapped[TipoDestino] = mapped_column(
        Enum(TipoDestino, name="tipo_destino",
             values_callable=lambda obj: [e.value for e in obj]), nullable=False)
    destino_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    origen: Mapped[OrigenRegla] = mapped_column(
        Enum(OrigenRegla, name="origen_regla",
             values_callable=lambda obj: [e.value for e in obj]), nullable=False)
    estado: Mapped[EstadoRegla] = mapped_column(
        Enum(EstadoRegla, name="estado_regla",
             values_callable=lambda obj: [e.value for e in obj]), nullable=False)
    vigente_desde: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                    server_default=func.now())
    vigente_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    procedencia: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict,
                                              server_default=text("'{}'::jsonb"))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                server_default=func.now())


class LocalAlias(Base):
    """B13: patrón de nombre → serie, aprendido de asignaciones manuales
    en Pendientes (ReviewService.assign_to_series). SeriesMatcher.decide()
    lo consulta ANTES del matcher fuzzy — si el coleccionista ya corrigió
    a mano un patrón una vez, no debe volver a preguntarse.

    Alias LOCAL de esta instalación, nunca una regla global (CLAUDE.md
    §5, "el sistema gestiona, nunca facilita"): pattern_norm es
    core.matcher.normalize_title(título extraído por naming.py del
    nombre de archivo original), no un regex ni nada exportable."""
    __tablename__ = "local_aliases"
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    pattern_norm: Mapped[str]      = mapped_column(String(500), nullable=False, unique=True)
    series_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("series.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # MIT-M7-US03 (#132): ciclo de consentimiento e historial de estados/contenido.
    origen: Mapped[OrigenAlias] = mapped_column(
        Enum(OrigenAlias, name="origen_alias",
             values_callable=lambda obj: [e.value for e in obj]),
        nullable=False, default=OrigenAlias.APRENDIDO, server_default="aprendido")
    estado: Mapped[EstadoAlias] = mapped_column(
        Enum(EstadoAlias, name="estado_alias",
             values_callable=lambda obj: [e.value for e in obj]),
        nullable=False, default=EstadoAlias.PROPUESTO, server_default="propuesto")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    scope_path: Mapped[str | None] = mapped_column(Text)
    #: Append-only: {version, estado, origen, series_id, scope_path, fecha, motivo, ...}
    historial: Mapped[list] = mapped_column(JSONB, nullable=False, default=list,
                                            server_default=text("'[]'::jsonb"))
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
        onupdate=func.now())


class AliasImportado(Base):
    """MIT-M7-US03 (#132): alias de importación versionado por filas.

    Sugerencia importada (no una decisión local): se administra en el inventario,
    subordinada a declaraciones/correspondencias locales. En #132 NO tiene consumidor
    en el matcher; su efecto es de evidencia y administración.
    """
    __tablename__ = "alias_importado"
    __table_args__ = (
        UniqueConstraint("alias_id", "version",
                         name="uq_alias_importado_alias_version"),
        Index("uq_alias_importado_vigente", "alias_id", unique=True,
              postgresql_where=text("vigente_hasta IS NULL")),
        Index("uq_alias_importado_activo", "patron_norm", text("COALESCE(scope_path, '')"),
              unique=True,
              postgresql_where=text("vigente_hasta IS NULL AND estado = 'activo'")),
        Index("ix_alias_importado_patron", "patron_norm"),
        Index("ix_alias_importado_scope", "scope_path"),
        Index("ix_alias_importado_estado", "estado"),
        Index("ix_alias_importado_vigente_hasta", "vigente_hasta"),
    )
    id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    alias_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    patron_norm: Mapped[str] = mapped_column(Text, nullable=False)
    scope_path: Mapped[str | None] = mapped_column(Text)
    series_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("series.id", ondelete="CASCADE"), nullable=False)
    origen: Mapped[OrigenAlias] = mapped_column(
        Enum(OrigenAlias, name="origen_alias",
             values_callable=lambda obj: [e.value for e in obj]),
        nullable=False, default=OrigenAlias.IMPORTADO, server_default="importado")
    estado: Mapped[EstadoAlias] = mapped_column(
        Enum(EstadoAlias, name="estado_alias",
             values_callable=lambda obj: [e.value for e in obj]),
        nullable=False, default=EstadoAlias.PROPUESTO, server_default="propuesto")
    vigente_desde: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                     server_default=func.now())
    vigente_hasta: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    procedencia: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict,
                                              server_default=text("'{}'::jsonb"))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False,
                                                server_default=func.now())


class OpsAccion(enum.StrEnum):
    """Acciones que la app puede pedir al auxiliar del host (BL-OPS1, ADR 0021): lista cerrada."""

    COPIA = "copia"
    RESTAURAR = "restaurar"


class CodigoOps(enum.StrEnum):
    """Códigos de respuesta del auxiliar del host (lista cerrada, repetida en `deploy/ops`)."""

    ACEPTADA = "aceptada"
    ESQUEMA_INVALIDO = "esquema_invalido"
    FIRMA_INVALIDA = "firma_invalida"
    CADUCADA = "caducada"
    REPETIDA = "repetida"
    ACCION_NO_DISPONIBLE = "accion_no_disponible"
    DEMASIADO_PRONTO = "demasiado_pronto"
    LIMITE_DIARIO = "limite_diario"
    OPERACION_EN_CURSO = "operacion_en_curso"
    NO_DISPONIBLE = "no_disponible"
    COPIA_DESCONOCIDA = "copia_desconocida"
    AUTENTICACION_NO_ACTIVADA = "autenticacion_no_activada"
    PRUEBA_INVALIDA = "prueba_invalida"
    BLOQUEO_TEMPORAL = "bloqueo_temporal"
    LIMITE_RESTAURACIONES = "limite_restauraciones"


class EntitySourceRecord(Base):
    """Payload normalizado de una fuente y su procedencia (fase 2).

    No es identidad: es la evidencia que respalda los IDs/campos. `entity_type`
    limita los tipos válidos por CHECK; no hay FK polimórfica a propósito.
    """
    __tablename__ = "entity_source_records"
    __table_args__ = (
        CheckConstraint("entity_type IN ('series','issue')", name="ck_entity_source_type"),
        UniqueConstraint("entity_type", "entity_id", "source", "external_id",
                         name="uq_entity_source_record"),
        Index("ix_entity_source_entity", "entity_type", "entity_id"),
        Index("ix_entity_source_external", "source", "external_id"),
    )
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    entity_type: Mapped[str] = mapped_column(String(10), nullable=False)
    entity_id: Mapped[str] = mapped_column(UUID(as_uuid=True), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str|None] = mapped_column(String(500))
    payload: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    payload_hash: Mapped[str|None] = mapped_column(String(64))
    license: Mapped[str|None] = mapped_column(String(100))
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)


class FieldProvenance(Base):
    """Origen del último valor de un campo de una serie o issue (fase 2)."""
    __tablename__ = "field_provenance"
    __table_args__ = (
        CheckConstraint("entity_type IN ('series','issue')", name="ck_field_provenance_type"),
        PrimaryKeyConstraint("entity_type", "entity_id", "field"),
    )
    entity_type: Mapped[str] = mapped_column(String(10), nullable=False)
    entity_id: Mapped[str] = mapped_column(UUID(as_uuid=True), nullable=False)
    field: Mapped[str] = mapped_column(String(100), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    value: Mapped[dict|None] = mapped_column(JSONB)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)
    locked: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default=text("false"))


class RevisionBorrador(Base):
    """Borrador explícito de una revisión de carpeta (#725).

    Solo guarda lo que la persona marcó/escribió; no es una selección válida
    hasta que el asistente la reevalúa. Una fila por carpeta+serie, con
    caducidad: no hay sesión ni estado global.
    """
    __tablename__ = "revision_borradores"
    clave: Mapped[str] = mapped_column(String(500), primary_key=True)
    series_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("series.id", ondelete="CASCADE"), primary_key=True)
    datos: Mapped[dict] = mapped_column(JSONB, nullable=False)
    actualizado: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now())
    caduca: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    __table_args__ = (Index("ix_revision_borradores_caduca", "caduca"),)


class PaqueteOperacion(Base):
    """Comprobante durable de extracción/verificación de un paquete de Descargas (#344).

    No guarda el token ni publica nada: el original permanece intacto. `items` es el progreso
    por fichero; los temporales se borran al terminar y al arrancar si quedaron huérfanos.
    """
    __tablename__ = "paquete_operaciones"
    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    paquete_clave: Mapped[str] = mapped_column(String(200), nullable=False)
    paquete_path: Mapped[str] = mapped_column(Text, nullable=False)
    paquete_dev: Mapped[int] = mapped_column(BigInteger, nullable=False)
    paquete_ino: Mapped[int] = mapped_column(BigInteger, nullable=False)
    paquete_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    paquete_mtime_ns: Mapped[int] = mapped_column(BigInteger, nullable=False)
    firma: Mapped[str] = mapped_column(String(10), nullable=False)
    estado: Mapped[PaqueteEstado] = mapped_column(
        Enum(PaqueteEstado, name="paquete_estado",
             values_callable=lambda obj: [e.value for e in obj]),
        nullable=False, default=PaqueteEstado.LISTANDO,
        server_default=PaqueteEstado.LISTANDO.value)
    temp_dir: Mapped[str | None] = mapped_column(Text)
    staging_dir: Mapped[str | None] = mapped_column(Text)
    destino_dir: Mapped[str | None] = mapped_column(Text)
    items: Mapped[list] = mapped_column(JSONB, nullable=False, default=list,
                                        server_default=text("'[]'::jsonb"))
    total_entradas: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0")
    total_bytes: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0")
    error_codigo: Mapped[str | None] = mapped_column(String(80))
    error_mensaje: Mapped[str | None] = mapped_column(Text)
    creada: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                             nullable=False)
    actualizada: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False)
    finalizada: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        Index("ix_paquete_operaciones_clave", "paquete_clave"),
        Index("ix_paquete_operaciones_estado", "estado"),
        Index("ix_paquete_operaciones_creada", "creada"),
        Index(
            "uq_paquete_operaciones_viva", "paquete_clave", unique=True,
            postgresql_where=text(
                "estado IN ('listando','extrayendo','verificando','publicando','importando')")),
    )


class SeriesRecentView(Base):
    """#1088: última visita a la ficha de una serie (una fila por serie)."""

    __tablename__ = "series_recent_views"
    series_id: Mapped[str] = mapped_column(
        UUID(as_uuid=True), ForeignKey("series.id", ondelete="CASCADE"), primary_key=True)
    last_viewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now())
