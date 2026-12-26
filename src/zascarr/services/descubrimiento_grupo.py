# ruff: noqa: E501
"""Descubrimiento contextualizado (rebanada 2a): buscar en las fuentes DESDE un grupo de la superficie de revisión.

Contrato en `docs/design/rebanada-2-elegir-serie-y-vincular.md` (bloque A). Lo que hace: toma un grupo
(`clave`), propone una consulta, reutiliza `DiscoveryService` para consultar las fuentes y, por cada resultado,
añade lo que se calcula EN LOCAL: si ya existe la serie (mismo id externo), qué series locales se le parecen y
si la carpeta corrobora o contradice el resultado (las MISMAS señales de la rebanada 1).

Lo que NO hace: no escribe nada, no crea series, no vincula, no elige ni recomienda. Ningún campo ni orden
indica «la mejor»; el orden es por parecido a la consulta (BL-UX3, que cambia #276) y, en los empates, el fijo de las fuentes y luego el título. La red solo se usa dentro de
`descubrir()`, que solo se invoca a petición (botón), nunca al abrir el grupo.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.core.carpetas import analizar_carpeta
from zascarr.core.matcher import normalize_title
from zascarr.core.volumen import volumen_explicito
from zascarr.models import ComicTradition, MetadataSource, Series
from zascarr.services.comic_vine import es_portada_de_relleno
from zascarr.services.discovery import (
    CAMPO_ID_EXTERNO,
    CAMPOS_ID_DE_TEXTO,
    ORDEN_DE_FUENTES,
    Busqueda,
    DiscoveryResult,
    DiscoveryService,
    EstadoFuente,
)
from zascarr.services.importer import TRADITION_MAP
from zascarr.services.revision_carpetas import RevisionCarpetas, Senal, senales_contra_serie
from zascarr.services.tokens_revision import (
    CandidataFirmada,
    candidata_firmable,
    crear_token_candidata,
    separar_alcance,
    texto_firmable,
)
from zascarr.utils.texto_html import texto_plano
from zascarr.utils.url_portada import es_url_de_portada_permitida

MAX_DESCRIPCION_VISTA = 300
MAX_EDITORIAL_VISTA = 120
MOTIVO_PARECIDA = "Mismo título normalizado y un año compatible, pero sin ese identificador externo."


class GrupoNoEncontradoError(LookupError):
    """No hay registros pendientes en esa carpeta (puede haberse vinculado o descartado ya)."""


class ConsultaVaciaError(ValueError):
    """No hay consulta posible: ni la persona la dio ni la carpeta ni los nombres permiten proponer una."""


# ── Contrato de salida ────────────────────────────────────────────────────────────────────────

class SerieLocal(BaseModel):
    series_id: str
    titulo: str
    anio: int | None
    tradicion: str


class SerieParecida(SerieLocal):
    motivo: str


class Coincidencia(BaseModel):
    en_conflicto: bool
    senales: list[Senal]


class Candidata(BaseModel):
    token: str
    fuente: str
    titulo: str
    anio: int | None
    # Puede faltar: la fuente no siempre sugiere una tradición (CA6 de #202). `procedencia` dice de dónde sale la
    # sugerencia; sin sugerencia no hay procedencia.
    tradicion_sugerida: str | None
    procedencia: str | None
    sitio_url: str | None
    portada: str | None
    descripcion: str | None
    ya_en_biblioteca: SerieLocal | None
    parecidas_locales: list[SerieParecida]
    coincidencia_con_la_carpeta: Coincidencia
    # BL-ALTA1 (R3): lo que la fuente informa para distinguir ediciones. Ausente = «no consta»: nunca se inventa.
    # `volumen` es solo el que declara el propio título («Vol. 3»); las fuentes no devuelven hoy un campo de volumen.
    # Son para la pantalla: `exclude=True` los deja fuera de la respuesta de la API, cuyo esquema no cambia.
    editorial: str | None = Field(default=None, exclude=True)
    volumen: int | None = Field(default=None, exclude=True)
    # BL-UX3 R4: por qué sale en este lugar («titulo_anio», «titulo», «parecido» o `None`). Solo para la pantalla.
    parecido: str | None = Field(default=None, exclude=True)


class GrupoResumen(BaseModel):
    clave: str
    carpeta_contextual: str | None
    n_archivos: int
    # BL-ALTA1: con alcance «un archivo», el nombre de ese archivo (para enseñarlo). `None` en una carpeta entera.
    archivo_nombre: str | None = Field(default=None, exclude=True)


class AperturaDeGrupo(BaseModel):
    """Lo que se sabe de un grupo al ABRIR el asistente, sin consultar ninguna fuente (#118, criterio 1).

    `consulta_propuesta` es `""` cuando ni la carpeta ni los nombres permiten proponer una: la persona la escribe.
    `tradiciones_de_la_carpeta` es una **pista** (qué tradiciones suelen guardarse en la carpeta raíz del grupo),
    nunca un valor elegido: puede estar vacía o tener varias."""
    grupo: GrupoResumen
    consulta_propuesta: str
    tradiciones_de_la_carpeta: list[str]


class RespuestaDescubrir(BaseModel):
    consulta: str
    consulta_propuesta: str
    grupo: GrupoResumen
    fuentes: dict[str, str]
    avisos: list[str]
    candidatas: list[Candidata]
    # #133: estado, capacidad, motivo y reintento por fuente. `fuentes` se conserva para los
    # consumidores que ya lo leían; esto es información añadida, no sustituta.
    detalles: dict[str, EstadoFuente] = Field(default_factory=dict)


def tradiciones_de_la_carpeta(clave: str) -> list[str]:
    """Tradiciones cuya carpeta raíz de la biblioteca (`TRADITION_MAP`, la que usa el importador para ORGANIZAR) es la
    del grupo. Comparación sin distinguir mayúsculas. Es una pista, no una decisión: «Comics» corresponde a la
    americana y a la británica, y «Manga» a manga y manhua, así que puede haber varias; ninguna se elige por la persona.
    `other` (`_Unsorted`) no es una pista y no se devuelve."""
    raiz = clave.split("/", 1)[0].strip().casefold()
    if not raiz:
        return []
    return [t for t, carpeta in TRADITION_MAP.items()
            if carpeta.casefold() == raiz and t != ComicTradition.OTHER.value]


@dataclass
class _Preparado:
    """Un resultado de una fuente ya depurado: `firmable` es lo que se firma, se consulta y se muestra."""
    resultado: DiscoveryResult
    firmable: CandidataFirmada
    sitio_url: str | None


@dataclass
class _Locales:
    por_id: dict[tuple[str, str], Series]
    por_titulo: dict[str, list[Series]]


def _a_serie_local(s: Series) -> SerieLocal:
    return SerieLocal(series_id=str(s.id), titulo=s.title, anio=s.start_year, tradicion=s.tradition.value)


#: Palabras vacías para comparar títulos en el ranking explicable.
_STOPWORDS_RANKING = {
    "de", "del", "la", "el", "los", "las", "y", "en", "con", "por", "para",
    "un", "una", "unos", "unas", "al", "a",
}


def _normalizar_ranking(texto: str | None) -> str:
    if not texto:
        return ""
    descompuesto = unicodedata.normalize("NFKD", str(texto))
    sin_acentos = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", sin_acentos.lower()))


def _titulo_ranking(resultado: Any) -> str:
    for atributo in ("title", "name", "title_romaji", "title_english"):
        valor = getattr(resultado, atributo, None)
        if valor:
            return str(valor)
    return ""


def _anio_ranking(resultado: Any) -> int | None:
    for atributo in ("start_year", "year_began", "anio"):
        valor = getattr(resultado, atributo, None)
        if isinstance(valor, int):
            return valor
    return None


def _editorial_ranking(resultado: Any) -> str | None:
    for atributo in ("editorial", "sello", "publisher"):
        valor = getattr(resultado, atributo, None)
        if isinstance(valor, dict):
            valor = valor.get("name")
        if isinstance(valor, str) and valor.strip() and not valor.startswith("http"):
            return valor.strip()
    raw = getattr(resultado, "raw", None)
    if isinstance(raw, Mapping):
        valor = raw.get("publisher_name")
        if not valor:
            publisher = raw.get("publisher")
            if isinstance(publisher, Mapping):
                valor = publisher.get("name")
            elif isinstance(publisher, str) and not publisher.startswith("http"):
                valor = publisher
        if valor:
            return str(valor).strip()
    return None


def _pais_ranking(resultado: Any) -> str | None:
    for atributo in ("pais", "country"):
        valor = getattr(resultado, atributo, None)
        if isinstance(valor, str) and valor.strip():
            return valor.strip().lower()
    return None


def _idioma_ranking(resultado: Any) -> str | None:
    for atributo in ("idioma", "language"):
        valor = getattr(resultado, atributo, None)
        if isinstance(valor, str) and valor.strip():
            return valor.strip().lower()
    return None


def _trigramas_ranking(texto: str) -> set[str]:
    compacto = _normalizar_ranking(texto).replace(" ", "")
    return {compacto[i:i + 3] for i in range(len(compacto) - 2)}


def _puntuacion_candidato(resultado: Any, consulta: str, *,
                          anio_esperado: int | None = None,
                          editorial_esperada: str | None = None) -> float:
    """Puntuación explicable; los campos ausentes no suman ni descartan."""
    titulo = _normalizar_ranking(_titulo_ranking(resultado))
    consulta_norm = _normalizar_ranking(consulta)
    puntos = 0.0
    if consulta_norm and titulo:
        if titulo == consulta_norm:
            puntos += 100.0
        elif consulta_norm in titulo:
            puntos += 60.0
        tokens_consulta = set(consulta_norm.split()) - _STOPWORDS_RANKING
        tokens_titulo = set(titulo.split()) - _STOPWORDS_RANKING
        if tokens_consulta:
            puntos += 30.0 * len(tokens_consulta & tokens_titulo) / len(tokens_consulta)
        trigramas = _trigramas_ranking(consulta_norm)
        if trigramas:
            puntos += 10.0 * len(trigramas & _trigramas_ranking(titulo)) / len(trigramas)
    anio = _anio_ranking(resultado)
    if anio_esperado is not None and anio is not None:
        diferencia = abs(anio - anio_esperado)
        if diferencia == 0:
            puntos += 50.0
        elif diferencia <= 1:
            puntos += 25.0
    editorial = _editorial_ranking(resultado)
    if editorial_esperada and editorial:
        esperada = _normalizar_ranking(editorial_esperada)
        actual = _normalizar_ranking(editorial)
        if actual == esperada:
            puntos += 40.0
        elif (esperada and actual
              and (actual.startswith(esperada + " ") or esperada.startswith(actual + " ")
                   or actual.endswith(" " + esperada) or esperada.endswith(" " + actual))):
            puntos += 20.0
    pais = _pais_ranking(resultado)
    idioma = _idioma_ranking(resultado)
    if pais in {"es", "espana", "spain"} or idioma in {"es", "spanish", "espanol", "español"}:
        puntos += 5.0
    return puntos


def _por_que_sale_arriba(consulta: str, titulo: str, anio: int | None, anio_esperado: int | None) -> str | None:
    """BL-UX3 R4: la razón visible de la posición, sin puntuaciones ni «mejor»."""
    c, t = _normalizar_ranking(consulta), _normalizar_ranking(titulo)
    if not c or not t:
        return None
    if c == t:
        return "titulo_anio" if anio_esperado is not None and anio == anio_esperado else "titulo"
    if c in t or (set(c.split()) - _STOPWORDS_RANKING) & (set(t.split()) - _STOPWORDS_RANKING):
        return "parecido"
    return None


def ordenar_candidatos(resultados: Sequence[Any], consulta: str, *,
                       anio_esperado: int | None = None,
                       editorial_esperada: str | None = None) -> list[Any]:
    """Ordena candidatos por relevancia explicable; **nunca descarta**.

    Mira, si existen: título normalizado (sin mayúsculas/acentos; exacto/contenido/tokens/trigramas),
    año de inicio (`start_year`/`year_began`, exacto suma 50 y ±1 suma 25), editorial
    (`editorial`/`sello`/`publisher`/`publisher_name`; exacta suma 40, alias por palabra 20) y
    país/idioma español (suma 5). Los campos que falten simplemente **no suman**; los empates
    conservan el orden de entrada (estable), por lo que sin expectativas el resultado es
    determinista y explicable. No toca red ni BD.
    """
    pares = list(enumerate(resultados))
    return [resultado for _, resultado in sorted(
        pares,
        key=lambda par: (-_puntuacion_candidato(
            par[1], consulta, anio_esperado=anio_esperado,
            editorial_esperada=editorial_esperada), par[0]),
    )]


def _anios_compatibles(a: int | None, b: int | None) -> bool:
    """Un año desconocido no descarta (se avisa de más antes que de menos); dos conocidos, a ±1."""
    return a is None or b is None or abs(a - b) <= 1


class DescubrimientoDeGrupo:
    def __init__(self, db: AsyncSession, descubridor: DiscoveryService | None = None,
                 *, secret: str, ahora: float | None = None):
        self._db = db
        self._descubridor = descubridor or DiscoveryService(db)
        self._secret = secret
        self._ahora = ahora

    async def _contexto(self, clave: str):
        """(división del grupo, archivos, carpeta limpia, consulta propuesta). Una sola definición de «grupo» y de
        «consulta propuesta» para abrir el asistente y para buscar. Sin red."""
        grupo = await RevisionCarpetas(self._db).archivos_del_grupo(clave)
        if grupo is None:
            raise GrupoNoEncontradoError(clave)
        div, archivos = grupo
        carpeta = analizar_carpeta(div.contextual) if div.contextual else None
        # BL-ALTA1: con alcance «un archivo» la consulta sale del título de ESE archivo, no de la carpeta ni del grupo.
        por_archivo = separar_alcance(clave)[1] is not None
        return div, archivos, carpeta, self._consulta_propuesta(carpeta, archivos, por_archivo=por_archivo)

    async def abrir(self, clave: str) -> AperturaDeGrupo:
        """El contexto del grupo y la consulta propuesta. **No consulta ninguna fuente ni usa la red.**"""
        div, archivos, _, propuesta = await self._contexto(clave)
        return AperturaDeGrupo(
            grupo=GrupoResumen(clave=clave, carpeta_contextual=div.contextual, n_archivos=len(archivos),
                               archivo_nombre=archivos[0].nombre if separar_alcance(clave)[1] else None),
            consulta_propuesta=propuesta, tradiciones_de_la_carpeta=tradiciones_de_la_carpeta(clave))

    async def descubrir(self, clave: str, consulta: str | None) -> RespuestaDescubrir:
        div, archivos, carpeta, propuesta = await self._contexto(clave)
        usada = (consulta or "").strip() or propuesta
        if not usada:
            raise ConsultaVaciaError()

        busqueda = await self._descubridor.search_detallada(usada)
        # Primero se PREPARA cada resultado (lo que se firmará, se mostrará y se usará en las consultas), y solo después
        # se consulta la base: un resultado que no se puede dar de alta (título o identificador que no caben en lo que se
        # guarda, o con caracteres no firmables) no llega a ninguna consulta, ni a la BD ni al token. Se avisa, no se calla.
        # BL-UX3 R4 (D4 = B): del orden fijo (#276) se pasa al orden por parecido (#526); los empates conservan el fijo.
        ordenados = ordenar_candidatos(self._ordenar(busqueda), usada, anio_esperado=carpeta.anio if carpeta is not None else None)
        preparados, omitidas = self._preparar(ordenados)
        locales = await self._buscar_locales(preparados)
        avisos = list(busqueda.avisos)
        if omitidas:
            avisos.append(f"Se han omitido {omitidas} resultado(s) cuyo título o identificador no se puede guardar "
                          "(demasiado largo o con caracteres no válidos).")
        return RespuestaDescubrir(
            consulta=usada, consulta_propuesta=propuesta,
            grupo=GrupoResumen(clave=clave, carpeta_contextual=div.contextual, n_archivos=len(archivos)),
            fuentes=busqueda.fuentes, avisos=avisos, detalles=busqueda.detalles,
            candidatas=[self._candidata(clave, p, locales, carpeta, archivos, bool(div.contextual), usada)
                        for p in preparados],
        )

    # ── Piezas ─────────────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _consulta_propuesta(carpeta, archivos, *, por_archivo: bool = False) -> str:
        """La carpeta limpia manda; si no hay carpeta de serie, el título que dominan los nombres.
        Un «título» sin ninguna letra (el parser da «01» para `01.cbz`) no es una consulta: no se propone.
        Con alcance «un archivo» solo cuenta el título de ese archivo (BL-ALTA1, R2): si no tiene letras, no se propone nada."""
        titulo_de_los_nombres = RevisionCarpetas._patron(archivos).titulo_dominante or ""
        if por_archivo:
            return titulo_de_los_nombres if any(c.isalpha() for c in titulo_de_los_nombres) else ""
        candidatos = [carpeta.titulo if carpeta is not None else "", titulo_de_los_nombres]
        return next((t for t in candidatos if t and any(c.isalpha() for c in t)), "")

    @staticmethod
    def _ordenar(b: Busqueda) -> list[DiscoveryResult]:
        """Orden PÚBLICO fijo de la superficie (#276): primero fuente, luego título.

        No se usa el ranking de #526 aquí: ese ranking es para elegir el candidato
        interno al detalle (banco), no para reordenar la lista que ve la persona.
        """
        orden = {f: i for i, f in enumerate(ORDEN_DE_FUENTES)}
        return sorted(b.resultados, key=lambda r: (
            orden.get(r.source, 99), r.title.casefold(), r.external_id))

    @staticmethod
    def _preparar(resultados: list[DiscoveryResult]) -> tuple[list[_Preparado], int]:
        """(resultados utilizables, cuántos se omitieron). La portada solo sale si cumple la política de H1 (y por el
        proxy con lista blanca, nunca `src` externo); la URL de la ficha se muestra solo si es texto firmable."""
        preparados: list[_Preparado] = []
        for r in resultados:
            # #311: la imagen de relleno de Comic Vine («Blank!») no es una portada: ni se ofrece ni se firma.
            portada_ok = (bool(r.cover_url) and es_url_de_portada_permitida(r.cover_url or "")
                          and not es_portada_de_relleno(r.cover_url))
            firmable = candidata_firmable(
                r.source.value, r.external_id, r.title, r.start_year,
                None if r.tradition_guess is None else r.tradition_guess.value, r.description,
                r.cover_url if portada_ok else None,
                None if r.procedencia is None else r.procedencia.value,
                # BL-QUIERO1: solo Comic Vine cuenta números; los demás no acreditan la unidad.
                r.numeros_declarados if r.source == MetadataSource.COMIC_VINE else None)
            if firmable is None:
                continue
            sitio = r.site_url if r.site_url is None or texto_firmable(r.site_url) else None
            preparados.append(_Preparado(r, firmable, sitio))
        return preparados, len(resultados) - len(preparados)

    async def _buscar_locales(self, preparados: list[_Preparado]) -> _Locales:
        """Dos consultas, vengan 3 resultados o 40: por identificador externo y por título normalizado."""
        ids: dict[str, set] = {}
        for p in preparados:
            campo = CAMPO_ID_EXTERNO.get(p.resultado.source)
            if campo is None:
                continue
            valor: int | str | None
            if campo in CAMPOS_ID_DE_TEXTO:
                valor = p.firmable.id_externo
            else:
                try:
                    valor = int(p.firmable.id_externo)
                except ValueError:
                    valor = None
            if valor is not None:
                ids.setdefault(campo, set()).add(valor)

        por_id: dict[tuple[str, str], Series] = {}
        if ids:
            condiciones = [getattr(Series, campo).in_(valores) for campo, valores in ids.items()]
            for s in (await self._db.execute(select(Series).where(or_(*condiciones)))).scalars().all():
                for campo in ids:
                    v = getattr(s, campo)
                    if v is not None:
                        por_id[(campo, str(v))] = s

        normas = {n for p in preparados if (n := normalize_title(p.firmable.titulo))}
        por_titulo: dict[str, list[Series]] = {}
        if normas:
            for s in (await self._db.execute(select(Series).where(Series.title_norm.in_(normas)))).scalars().all():
                por_titulo.setdefault(s.title_norm or "", []).append(s)
        return _Locales(por_id, por_titulo)

    def _candidata(self, clave: str, p: _Preparado, locales: _Locales, carpeta, archivos,
                   tiene_contexto: bool, consulta: str = "") -> Candidata:
        r, firmable = p.resultado, p.firmable
        campo = CAMPO_ID_EXTERNO.get(r.source)
        ya = locales.por_id.get((campo, firmable.id_externo)) if campo else None
        parecidas = [
            SerieParecida(**_a_serie_local(s).model_dump(), motivo=MOTIVO_PARECIDA)
            for s in sorted(locales.por_titulo.get(normalize_title(firmable.titulo), []),
                            key=lambda s: (s.start_year or 0, str(s.id)))
            if (ya is None or s.id != ya.id) and _anios_compatibles(firmable.anio, s.start_year)
        ]
        senales = senales_contra_serie(archivos, carpeta, firmable.titulo, firmable.anio, tiene_contexto=tiene_contexto)
        parecido = _por_que_sale_arriba(consulta, firmable.titulo, firmable.anio, carpeta.anio if carpeta is not None else None)

        cover = firmable.cover_url
        token = crear_token_candidata(clave, firmable, self._secret, ahora=self._ahora)
        return Candidata(
            token=token, fuente=r.source.value, titulo=firmable.titulo, anio=firmable.anio,
            tradicion_sugerida=None if r.tradition_guess is None else r.tradition_guess.value,
            procedencia=None if r.procedencia is None else r.procedencia.value, sitio_url=p.sitio_url,
            portada=None if cover is None else "/ui/descubrir/portada?" + urlencode({"url": cover, "source": r.source.value}),
            # #311: se limpia ANTES de recortar (recortar el HTML dejaba poco o nada visible y etiquetas partidas).
            descripcion=texto_plano(firmable.descripcion)[:MAX_DESCRIPCION_VISTA] or None,
            ya_en_biblioteca=_a_serie_local(ya) if ya is not None else None,
            parecidas_locales=parecidas,
            coincidencia_con_la_carpeta=Coincidencia(
                en_conflicto=any(s.severidad == "conflicto" for s in senales), senales=senales),
            editorial=(r.editorial or "").strip()[:MAX_EDITORIAL_VISTA] or None,
            volumen=volumen_explicito(None, firmable.titulo), parecido=parecido,
        )

