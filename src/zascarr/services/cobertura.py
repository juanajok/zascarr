# ruff: noqa: E501
"""Cobertura de la información de la biblioteca (#449 BL-INF3).

Solo lectura y **una** consulta agregada: no recorre series ni números desde
Python, no mira archivos y no sale a la red. Las partes del desglose por
procedencia siempre suman su total.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import and_, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.models import MetadataSource, Series
from zascarr.services.enricher import (
    _ANILIST_TRADITIONS,
    _COMIC_VINE_TRADITIONS,
    _condiciones_pendientes,
)

SIN_REGISTRAR = "sin_registrar"
#: Etiquetas visibles; nada de valores internos en pantalla.
FUENTES_ES: dict[str, str] = {
    MetadataSource.COMIC_VINE.value: "Comic Vine",
    MetadataSource.GCD.value: "GCD",
    MetadataSource.ANILIST.value: "AniList",
    MetadataSource.TEBEOSFERA.value: "Tebeosfera",
    MetadataSource.COMICINFO_XML.value: "Desde el archivo",
    MetadataSource.MANUAL.value: "Puesto a mano",
    SIN_REGISTRAR: "Sin registrar",
}
FUENTES = tuple(FUENTES_ES)


@dataclass(frozen=True)
class Cobertura:
    series_total: int = 0
    series_sinopsis: int = 0
    series_autores: int = 0
    numeros_total: int = 0
    numeros_sinopsis: int = 0
    numeros_autores: int = 0
    numeros_fecha: int = 0
    series_por_fuente: dict[str, int] = field(default_factory=dict)
    numeros_por_fuente: dict[str, int] = field(default_factory=dict)
    calculado: datetime = field(default_factory=lambda: datetime.now(UTC))

    @property
    def series_sin_sinopsis(self) -> int:
        return self.series_total - self.series_sinopsis

    @property
    def numeros_sin_sinopsis(self) -> int:
        return self.numeros_total - self.numeros_sinopsis

    @property
    def baja(self) -> bool:
        if not self.series_total and not self.numeros_total:
            return False
        return (self.series_sinopsis < self.series_total
                or self.numeros_sinopsis < self.numeros_total)

    @property
    def texto_series(self) -> str:
        return (f"Series: {self.series_sinopsis} de {self.series_total} con sinopsis; "
                f"{self.series_autores} de {self.series_total} con autores (guion o dibujo).")

    @property
    def texto_numeros(self) -> str:
        return (f"Números: {self.numeros_sinopsis} de {self.numeros_total} con sinopsis; "
                f"{self.numeros_autores} de {self.numeros_total} con autores; "
                f"{self.numeros_fecha} de {self.numeros_total} con fecha de portada.")

    @property
    def texto_fecha(self) -> str:
        return f"Calculado el {self.calculado.astimezone().strftime('%d/%m/%Y a las %H:%M')}."

    def filas_series(self) -> list[tuple[str, int]]:
        return [(FUENTES_ES[k], self.series_por_fuente.get(k, 0)) for k in FUENTES]


    def __post_init__(self) -> None:
        # dict_fields completos para que las partes sumen siempre.
        series = {k: int(self.series_por_fuente.get(k, 0)) for k in FUENTES}
        numeros = {k: int(self.numeros_por_fuente.get(k, 0)) for k in FUENTES}
        object.__setattr__(self, "series_por_fuente", series)
        object.__setattr__(self, "numeros_por_fuente", numeros)

    def filas_numeros(self) -> list[tuple[str, int]]:  # noqa: F811
        return [(FUENTES_ES[k], self.numeros_por_fuente.get(k, 0)) for k in FUENTES]


_SQL = text("""
WITH
s_total AS (SELECT count(*)::int AS n FROM series),
s_sinopsis AS (
    SELECT count(*)::int AS n FROM series WHERE btrim(coalesce(description, '')) <> ''
),
s_autores AS (
    SELECT count(*)::int AS n FROM series s WHERE EXISTS (
        SELECT 1 FROM issues i JOIN issue_creators ic ON ic.issue_id = i.id
        WHERE i.series_id = s.id AND ic.role IN ('writer', 'penciler')
    )
),
i_total AS (SELECT count(*)::int AS n FROM issues),
i_sinopsis AS (
    SELECT count(*)::int AS n FROM issues WHERE btrim(coalesce(synopsis, '')) <> ''
),
i_autores AS (
    SELECT count(*)::int AS n FROM issues i WHERE EXISTS (
        SELECT 1 FROM issue_creators ic WHERE ic.issue_id = i.id
        AND ic.role IN ('writer', 'penciler')
    )
),
i_fecha AS (
    SELECT count(*)::int AS n FROM issues WHERE release_date IS NOT NULL
),
s_fuentes AS (
    SELECT CASE WHEN metadata_source IN ('comic_vine','gcd','anilist','tebeosfera','comicinfo_xml','manual')
                THEN metadata_source ELSE 'sin_registrar' END AS fuente,
           count(*)::int AS n
    FROM series GROUP BY 1
),
i_fuentes AS (
    SELECT CASE WHEN metadata_source IN ('comic_vine','gcd','anilist','tebeosfera','comicinfo_xml','manual')
                THEN metadata_source ELSE 'sin_registrar' END AS fuente,
           count(*)::int AS n
    FROM issues GROUP BY 1
)
SELECT
    (SELECT n FROM s_total) AS series_total,
    (SELECT n FROM s_sinopsis) AS series_sinopsis,
    (SELECT n FROM s_autores) AS series_autores,
    (SELECT n FROM i_total) AS numeros_total,
    (SELECT n FROM i_sinopsis) AS numeros_sinopsis,
    (SELECT n FROM i_autores) AS numeros_autores,
    (SELECT n FROM i_fecha) AS numeros_fecha,
    coalesce((SELECT string_agg(fuente || '=' || n, ',') FROM s_fuentes), '') AS series_fuentes,
    coalesce((SELECT string_agg(fuente || '=' || n, ',') FROM i_fuentes), '') AS numeros_fuentes
""")


def _mapa(serializado: str) -> dict[str, int]:
    resultado = {k: 0 for k in FUENTES}
    if serializado:
        for trozo in serializado.split(","):
            fuente, _, n = trozo.partition("=")
            if fuente in resultado:
                resultado[fuente] = int(n)
    return resultado


async def calcular(db: AsyncSession) -> Cobertura:
    fila = (await db.execute(_SQL)).mappings().one()
    return Cobertura(
        series_total=fila["series_total"],
        series_sinopsis=fila["series_sinopsis"],
        series_autores=fila["series_autores"],
        numeros_total=fila["numeros_total"],
        numeros_sinopsis=fila["numeros_sinopsis"],
        numeros_autores=fila["numeros_autores"],
        numeros_fecha=fila["numeros_fecha"],
        series_por_fuente=_mapa(fila["series_fuentes"]),
        numeros_por_fuente=_mapa(fila["numeros_fuentes"]),
    )


def fuentes_de_sinopsis(ajustes) -> list[str]:
    """Las fuentes que el enriquecedor consulta de verdad y traen sinopsis, por su nombre visible.

    Sin su clave o su token no se consultan. GCD y Tebeosfera no traen sinopsis."""
    consultadas = {
        "Comic Vine": ajustes.comicvine_enabled and (ajustes.comicvine_api_key or "").strip(),
        "AniList": ajustes.anilist_enabled,
        "Metron": ajustes.metron_enabled and (ajustes.metron_token or "").strip(),
        "Open Library": ajustes.open_library_enabled,
        "DC Database": ajustes.fandom_dc_enabled,
        "Marvel Database": ajustes.fandom_marvel_enabled,
    }
    return [nombre for nombre, activa in consultadas.items() if activa]


# ── BL-UX23: el paso que falta para tener sinopsis (aviso del Inicio) ─────────────────────────


@dataclass(frozen=True)
class PasoMetadatos:
    """El único paso que daría sinopsis a más series; solo informa, no enciende nada (ADR 0013)."""
    total: int
    con_sinopsis: int
    fuente: str                 # «Comic Vine» | «AniList»
    #: series sin sinopsis que esa fuente consultaría si se enciende
    consultables: int
    falta_clave: bool = False

    @property
    def texto_cifra(self) -> str:
        if self.total == 1:
            return "Tu serie no tiene sinopsis."
        if not self.con_sinopsis:
            return f"Ninguna de tus {self.total} series tiene sinopsis."
        verbo = "tiene" if self.con_sinopsis == 1 else "tienen"
        return f"{self.con_sinopsis} de tus {self.total} series {verbo} sinopsis."

    @property
    def texto_paso(self) -> str:
        if self.falta_clave:
            return "Comic Vine está encendida, pero le falta la clave gratuita."
        cuantas = "una" if self.consultables == 1 else str(self.consultables)
        if self.fuente == "AniList":
            return f"AniList puede tener la de {cuantas} de manga, manhwa o manhua."
        return (f"Comic Vine puede tener la de {cuantas} de grapa americana o británica. "
                "Necesita una clave gratuita.")

    @property
    def garantia(self) -> str:
        if self.falta_clave:
            return "Al guardarla, se le envían los títulos de tus series."
        return ("Si la enciendes, se le envían los títulos de tus series. "
                "ZascArr no la enciende por su cuenta.")

    @property
    def accion(self) -> str:
        return "Añadir la clave" if self.falta_clave else "Elegir fuentes"

    @property
    def enlace(self) -> str:
        return "/ui/ajustes#ajustes-comic-vine" if self.falta_clave else "/ui/ajustes#ajustes-metadatos"


def elegir_paso_metadatos(*, total: int, con_sinopsis: int, comic_vine: int, anilist: int,
                          ajustes) -> PasoMetadatos | None:
    """Pura. `comic_vine` y `anilist`: series que cada fuente consultaría si se enciende.

    Tebeosfera no entra: su cliente no trae sinopsis."""
    if con_sinopsis * 2 >= total:
        return None
    con_clave = bool((ajustes.comicvine_api_key or "").strip())
    if ((ajustes.comicvine_enabled and con_clave)
            or ajustes.fandom_dc_enabled or ajustes.fandom_marvel_enabled):
        comic_vine = 0
    if ajustes.anilist_enabled:
        anilist = 0
    if not comic_vine and not anilist:
        return None
    if anilist > comic_vine:
        return PasoMetadatos(total, con_sinopsis, "AniList", anilist)
    return PasoMetadatos(total, con_sinopsis, "Comic Vine", comic_vine,
                         falta_clave=bool(ajustes.comicvine_enabled))


async def aviso_metadatos(db: AsyncSession, ajustes) -> PasoMetadatos | None:
    """Una consulta agregada; «tener sinopsis» es lo mismo que en `_SQL` (Estado)."""
    con = func.btrim(func.coalesce(Series.description, "")) != ""
    # Las condiciones son las del enriquecedor: lo que no volvería a consultar no se promete.
    consultable = and_(~con, *_condiciones_pendientes())
    total, con_sinopsis, comic_vine, anilist = (await db.execute(select(
        func.count(),
        func.count().filter(con),
        func.count().filter(consultable, Series.tradition.in_(_COMIC_VINE_TRADITIONS)),
        func.count().filter(consultable, Series.tradition.in_(_ANILIST_TRADITIONS)),
    ).select_from(Series))).one()
    return elegir_paso_metadatos(total=total, con_sinopsis=con_sinopsis, comic_vine=comic_vine,
                                 anilist=anilist, ajustes=ajustes)
