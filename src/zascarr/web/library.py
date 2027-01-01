"""
Biblioteca (C1) — /ui/biblioteca. Primera pantalla de navegación real:
hasta ahora solo existían pantallas de un único propósito (pendientes,
wishlist) y una ficha de serie (C2) alcanzable solo por URL directa.

BL-IT01 (#283, 2026-11-05): los filtros dejan de reiniciarse al elegir un
personaje o una saga. El estado de la vista es **la URL**: `q`, tradición,
editorial, personaje, saga y página. Cada filtro activo se pinta como un
chip con su propia retirada; «Limpiar todos» es una acción aparte y
explícita. El recuento y los chips viven dentro del fragmento que se
intercambia, y el servidor empuja a la URL de la PÁGINA completa (no a la
del fragmento) tras cada intercambio.

La lógica de consulta sigue en `SeriesService` (CLAUDE.md §3.1); aquí solo
se normaliza la entrada, se construyen URLs y se elige qué plantilla se
sirve.
"""
from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass, replace
from urllib.parse import parse_qsl, urlencode
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.exc import InterfaceError, OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

import zascarr.web.escaparate as escaparate
from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.models import ComicTradition, IssueFormat, SeriesKind
from zascarr.services import ia_ajustes
from zascarr.services.coleccion import TIPOS as COLECCION_TIPOS
from zascarr.services.comicinfo import (
    TEXTOS_COMICINFO,
    archivos_para_leer,
    leer_archivos_vinculados,
)
from zascarr.services.etiquetas import (
    ExpresionEtiquetas,
    facetas_etiquetas,
    parse_expresion,
    resolver_etiquetas,
    sugerencias_filtro,
)
from zascarr.services.idiomas import IDIOMAS
from zascarr.services.series import SeriesService
from zascarr.web.iconos import icono
from zascarr.web.retorno import url_de_ficha
from zascarr.web.routes import crear_templates

logger = structlog.get_logger()

#: Sin base no hay nada que enseñar: se deja pasar al 503 común (`web/errores.py`). Un buscador
#: que lo callara diría «sin resultados».
_SIN_CONEXION = (OperationalError, InterfaceError)
templates = crear_templates()
templates.env.globals["icono"] = icono

router = APIRouter(prefix="/ui/biblioteca", tags=["ui"])

_PAGE_SIZE = 24

_TRADICION_LABEL = {
    ComicTradition.AMERICAN: "Grapa americana",
    ComicTradition.FRANCO_BELGIAN: "Franco-belga (BD)",
    ComicTradition.MANGA: "Manga",
    ComicTradition.TEBEO: "Tebeo español",
    ComicTradition.FUMETTI: "Fumetti",
    ComicTradition.MANHWA: "Manhwa",
    ComicTradition.MANHUA: "Manhua",
    ComicTradition.HISPANOAMERICANO: "Hispanoamericano",
    ComicTradition.BRITISH: "Británico",
    ComicTradition.OTHER: "Otra",
}
_TRADICIONES_VALIDAS = {t.value for t in ComicTradition}
_NATURALEZA_LABEL = {
    SeriesKind.REGULAR.value: "Serie regular", SeriesKind.ANNUAL.value: "Anual",
    SeriesKind.SPECIAL.value: "Especial", SeriesKind.ONE_SHOT.value: "Tomo único",
}
_FORMATO_LABEL = {
    IssueFormat.SINGLE_ISSUE.value: "Grapa", IssueFormat.TRADE_PAPERBACK.value: "Tomo",
    IssueFormat.HARDCOVER.value: "Tapa dura", IssueFormat.OMNIBUS.value: "Ómnibus",
    IssueFormat.GRAPHIC_NOVEL.value: "Novela gráfica", IssueFormat.ALBUM.value: "Álbum",
    IssueFormat.MANGA_TANKOBON.value: "Tankobon", IssueFormat.DIGITAL.value: "Digital",
}
_NATURALEZAS_VALIDAS = set(_NATURALEZA_LABEL)
_FORMATOS_VALIDOS = set(_FORMATO_LABEL)


def _texto_buscador(valor: str) -> str:
    """Texto libre de un buscador auxiliar: sin controles y acotado a 200.

    Los buscadores de personaje/saga no pasan por `_leer_filtros` (no son
    filtros de la URL canónica), pero sí deben respetar el mismo contrato de
    entrada que el resto de la pantalla (#283, AC-05/AC-07).
    """
    texto = (valor or "").strip()
    texto = "".join(
        caracter for caracter in texto
        if ord(caracter) >= 32 and ord(caracter) != 127
    )
    return texto[:200]


def _etiqueta_tradicion(tradicion) -> str:
    """La etiqueta del filtro también en la tarjeta: antes la tarjeta enseñaba el valor interno
    («franco_belgian», «american») justo debajo de un filtro que ya decía «Franco-belga (BD)»."""
    if not tradicion:
        return ""
    try:
        return _TRADICION_LABEL[ComicTradition(tradicion)]
    except (ValueError, KeyError):
        return "Otra tradición"


templates.env.filters["tradicion"] = _etiqueta_tradicion


@dataclass(frozen=True)
class Filtros:
    """Filtros ya normalizados de la biblioteca.

    Los UUID se guardan como texto porque la URL canónica se reconstruye con
    ellos; la conversión a `UUID` ocurre al consultar. Un valor inválido se
    descarta y se explica en `avisos`: nunca debe acabar en un 500 ni en una
    biblioteca vacía silenciosa (#283, criterio 5).
    """

    q: str = ""
    tradition: str = ""
    genero: str = ""
    publisher_id: str = ""
    character_id: str = ""
    story_arc_id: str = ""
    author_id: str = ""
    favorito: bool = False
    language: str = ""
    edition_kind: str = ""
    year_from: str = ""
    year_to: str = ""
    etiquetas: str = ""
    leido: str = ""
    orden: str = "titulo"
    coleccion: str = ""
    page: int = 1
    vista: str = "tarjetas"
    densidad: str = "intermedia"
    modo: str = "gestion"
    naturaleza: str = ""
    formato: str = ""
    puntuacion: str = ""
    avisos: tuple[str, ...] = ()

    def uuid(self, nombre: str) -> UUID | None:
        """UUID del filtro, o None si está vacío. No lanza: `_leer_filtros` ya validó."""

        valor = getattr(self, nombre)
        return UUID(valor) if valor else None


@dataclass(frozen=True)
class FiltroActivo:
    """Un filtro activo y sus dos URLs: página completa (sin htmx) y fragmento."""

    clave: str
    etiqueta: str
    url_quitar: str
    url_quitar_fragmento: str


def _leer_filtros(
    page: str | int,
    q: str,
    tradition: str,
    publisher_id: str,
    character_id: str,
    story_arc_id: str,
    vista: str = "tarjetas",
    etiquetas: str = "",
    leido: str = "",
    orden: str = "",
    coleccion: str = "",
    author_id: str = "",
    favoritos: str = "",
    idioma: str = "",
    edicion: str = "",
    anio_desde: str = "",
    anio_hasta: str = "",
    densidad: str = "",
    modo: str = "",
    naturaleza: str = "",
    formato: str = "",
    puntuacion: str = "", genero: str = "",
) -> Filtros:
    """Normaliza y valida la entrada de la URL; nunca lanza por un valor inválido.

    Se conservan los filtros válidos y se explican los descartados. Un
    `page<1` se corrige a 1; una página posterior al final se corrige tras
    conocer el total, en `_contexto`.
    """
    avisos: list[str] = []
    bruto = q or ""
    if any(ord(caracter) < 32 or ord(caracter) == 127 for caracter in bruto):
        bruto = "".join(
            caracter for caracter in bruto
            if ord(caracter) >= 32 and ord(caracter) != 127
        )
        avisos.append("La búsqueda tenía caracteres no válidos; se han quitado.")
    texto = bruto.strip()
    if len(texto) > 200:
        texto = texto[:200]
        avisos.append("La búsqueda era demasiado larga; se han usado los primeros 200 caracteres.")

    tradicion = (tradition or "").strip()
    if tradicion and tradicion not in _TRADICIONES_VALIDAS:
        avisos.append("La tradición de ese filtro no existe; se ha quitado.")
        tradicion = ""

    # U36: el género es texto libre (nombres de las fuentes). Se limpia, se
    # acota y se conserva tal como se escribió para el chip y el campo.
    genero_bruto = genero or ""
    if any(ord(caracter) < 32 or ord(caracter) == 127 for caracter in genero_bruto):
        genero_bruto = "".join(
            caracter for caracter in genero_bruto
            if ord(caracter) >= 32 and ord(caracter) != 127
        )
        avisos.append("El género tenía caracteres no válidos; se han quitado.")
    genero_limpio = re.sub(r"\s+", " ", genero_bruto).strip()
    if len(genero_limpio) > 100:
        genero_limpio = genero_limpio[:100]
        avisos.append("El género era demasiado largo; se han usado los primeros 100 caracteres.")

    def _uuid(valor: str, nombre: str) -> str:
        limpio = (valor or "").strip()
        if not limpio:
            return ""
        try:
            UUID(limpio)
        except ValueError:
            avisos.append(f"El filtro de {nombre} no es válido; se ha quitado.")
            return ""
        return limpio

    try:
        pagina = int(page)
    except (TypeError, ValueError):
        pagina = 1
        avisos.append("La página pedida no es válida; se muestra la primera.")
    if pagina < 1:
        pagina = 1
        avisos.append("La página pedida no existe; se muestra la primera.")

    vista_limpia = (vista or "").strip().lower()
    if vista_limpia not in ("", "tarjetas", "lista"):
        avisos.append("La vista pedida no existe; se muestran tarjetas.")
        vista_limpia = "tarjetas"
    densidad_limpia = (densidad or "").strip().lower()
    if densidad_limpia not in ("", "grande", "intermedia", "compacta"):
        avisos.append("La densidad pedida no existe; se usa la intermedia.")
        densidad_limpia = ""
    densidad_final = densidad_limpia or "intermedia"

    modo_limpio = (modo or "").strip().lower()
    if modo_limpio not in ("", "gestion", "escaparate"):
        avisos.append("El modo pedido no existe; se usa la gestión.")
        modo_limpio = ""
    modo_final = modo_limpio or "gestion"
    if modo_final == "escaparate" and (
            any((texto, tradicion, genero_limpio, publisher_id, character_id, story_arc_id,
                 author_id, favoritos, (idioma or ""), (edicion or ""), etiquetas,
                 leido, coleccion, (anio_desde or ""), (anio_hasta or ""),
                 (naturaleza or ""), (formato or ""), (puntuacion or "")))
            or vista_limpia == "lista"):
        # Un escaparate nunca se pinta con filtros: se fuerza gestión.
        modo_final = "gestion"

    naturaleza_limpia = (naturaleza or "").strip().lower()
    if naturaleza_limpia and naturaleza_limpia not in _NATURALEZAS_VALIDAS:
        avisos.append("La naturaleza pedida no existe; se ha quitado.")
        naturaleza_limpia = ""
    formato_limpio = (formato or "").strip().lower()
    if formato_limpio and formato_limpio not in _FORMATOS_VALIDOS:
        avisos.append("El formato pedido no existe; se ha quitado.")
        formato_limpio = ""
    puntuacion_limpia = (puntuacion or "").strip().lower()
    if puntuacion_limpia and puntuacion_limpia not in ("con", "sin", "4-5"):
        avisos.append("La puntuación pedida no existe; se ha quitado.")
        puntuacion_limpia = ""
    expresion = parse_expresion(etiquetas)
    avisos.extend(expresion.avisos)
    texto_etiquetas = " ".join(
        ["-" + t for t in expresion.negativas] + list(expresion.positivas)
    )
    leido = (leido or "").strip().lower()
    if leido not in ("", "si", "no", "leyendo"):
        avisos.append("El filtro de lectura no es válido; se ha quitado.")
        leido = ""
    orden = (orden or "").strip().lower()
    if orden not in ("titulo", "titulo_desc", "anio_desc", "anio_asc", "reciente",
                     "valoracion", "leido_ultimo"):
        orden = "titulo"
    coleccion = (coleccion or "").strip().lower()
    if coleccion and coleccion not in COLECCION_TIPOS:
        avisos.append("El filtro de estado de colección no es válido; se ha quitado.")
        coleccion = ""

    def _anio(valor: str, etiqueta: str) -> str:
        texto = (valor or "").strip()
        if not texto:
            return ""
        if not re.fullmatch(r"[0-9]+", texto) or not 1000 <= int(texto) <= 9999:
            avisos.append(f"El año de «{etiqueta}» no es válido; se ha quitado.")
            return ""
        return texto

    desde = _anio(anio_desde, "desde")
    hasta = _anio(anio_hasta, "hasta")
    if desde and hasta and int(desde) > int(hasta):
        desde, hasta = hasta, desde
        avisos.append("El año inicial era mayor que el final; se han intercambiado.")
    return Filtros(
        q=texto,
        tradition=tradicion,
        genero=genero_limpio,
        publisher_id=_uuid(publisher_id, "editorial"),
        character_id=_uuid(character_id, "personaje"),
        story_arc_id=_uuid(story_arc_id, "saga"),
        author_id=_uuid(author_id, "autor"),
        favorito=favoritos in ("1", "si", "true"),
        language=(idioma or "").strip().lower()[:10],
        edition_kind=(edicion if edicion in
                      {"oficial", "tradumaqueta", "escaneo_propio", "otro"} else ""),
        year_from=desde,
        year_to=hasta,
        etiquetas=texto_etiquetas,
        leido=leido,
        orden=orden,
        coleccion=coleccion,
        page=pagina,
        vista="lista" if vista_limpia == "lista" else "tarjetas",
        densidad=densidad_final,
        modo=modo_final,
        naturaleza=naturaleza_limpia,
        formato=formato_limpio,
        puntuacion=puntuacion_limpia,
        avisos=tuple(avisos),
    )


def _qs(filtros: Filtros, *, page: int, omitir: str | None = None) -> str:
    """Query string canónica: valores vacíos fuera, `page` SIEMPRE presente.

    `page=1` se escribe aunque sea la primera: así la URL canónica, el
    `HX-Push-Url` y la que abre un marcador son la misma cadena.
    """
    valores = {
        "q": filtros.q,
        "tradition": filtros.tradition,
        "genero": filtros.genero,
        "publisher_id": filtros.publisher_id,
        "character_id": filtros.character_id,
        "story_arc_id": filtros.story_arc_id,
        "author_id": filtros.author_id,
        "favoritos": "1" if filtros.favorito else "",
        "idioma": filtros.language,
        "edicion": filtros.edition_kind,
        "anio_desde": filtros.year_from,
        "anio_hasta": filtros.year_to,
        "etiquetas": filtros.etiquetas,
        "leido": filtros.leido,
        "orden": "" if filtros.orden == "titulo" else filtros.orden,
        "coleccion": filtros.coleccion,
        "vista": "lista" if filtros.vista == "lista" else "",
        "naturaleza": filtros.naturaleza,
        "formato": filtros.formato,
        "puntuacion": filtros.puntuacion,
        "densidad": "" if filtros.densidad == "intermedia" else filtros.densidad,
        "modo": "" if filtros.modo == "gestion" else filtros.modo,
    }
    if omitir:
        valores[omitir] = ""
    valores["page"] = str(page)
    return urlencode({clave: valor for clave, valor in valores.items() if valor})


#: BL-BIB5: presentación; es del dispositivo y no se guarda con la búsqueda (D-6).
_PRESENTACION = ("vista", "densidad", "modo")
#: Mismo tope que `MAX_VOLVER` (`web/retorno.py`).
MAX_CONSULTA = 4096


def forma_guardable(filtros: Filtros) -> str:
    """Filtros y orden como query, sin página ni presentación; `""` = Biblioteca entera."""
    base = replace(filtros, page=1, vista="tarjetas", densidad="intermedia", modo="gestion")
    completa = _qs(base, page=1)
    return "" if completa == "page=1" else completa.removesuffix("&page=1")


def _con_query(base: str, filtros: Filtros, *, page: int, omitir: str | None = None) -> str:
    return f"{base}?{_qs(filtros, page=page, omitir=omitir)}"


def _url_pagina(filtros: Filtros, *, page: int, omitir: str | None = None) -> str:
    return _con_query("/ui/biblioteca", filtros, page=page, omitir=omitir)


def _url_fragmento(filtros: Filtros, *, page: int, omitir: str | None = None) -> str:
    return _con_query("/ui/biblioteca/resultados", filtros, page=page, omitir=omitir)


def _filtros_activos(filtros: Filtros, nombres: dict[str, str | None]) -> list[FiltroActivo]:
    """Chips visibles: qué filtra, con nombre legible y su retirada individual."""
    activos: list[FiltroActivo] = []

    def _anadir(clave: str, etiqueta: str) -> None:
        activos.append(FiltroActivo(
            clave=clave,
            etiqueta=etiqueta,
            url_quitar=_url_pagina(filtros, page=1, omitir=clave),
            url_quitar_fragmento=(
                _url_fragmento(filtros, page=1, omitir=clave) + f"&quitar={clave}"
            ),
        ))

    if filtros.q:
        _anadir("q", f"Búsqueda: «{filtros.q}»")
    if filtros.tradition:
        _anadir("tradition", f"Tradición: {_TRADICION_LABEL[ComicTradition(filtros.tradition)]}")
    if filtros.genero:
        _anadir("genero", f"Género: {filtros.genero}")
    if filtros.publisher_id:
        _anadir("publisher_id", f"Editorial: {nombres.get('publisher') or 'desconocida'}")
    if filtros.character_id:
        _anadir("character_id", f"Personaje: {nombres.get('character') or 'desconocido'}")
    if filtros.story_arc_id:
        _anadir("story_arc_id", f"Saga: {nombres.get('story_arc') or 'desconocida'}")
    if filtros.author_id:
        _anadir("author_id", f"Autor: {nombres.get('author') or 'desconocido'}")
    if filtros.favorito:
        _anadir("favoritos", "Solo favoritas")
    if filtros.language:
        _anadir("idioma", f"Idioma: {dict(IDIOMAS).get(filtros.language, filtros.language)}")
    if filtros.puntuacion:
        _anadir("puntuacion", {
            "con": "Con valoración", "sin": "Sin valorar", "4-5": "Puntuación 4–5",
        }[filtros.puntuacion])
    if filtros.naturaleza:
        _anadir("naturaleza", f"Naturaleza: {_NATURALEZA_LABEL[filtros.naturaleza]}")
    if filtros.formato:
        _anadir("formato", f"Formato: {_FORMATO_LABEL[filtros.formato]}")
    if filtros.edition_kind:
        _anadir("edicion", f"Edición: {filtros.edition_kind}")
    if filtros.year_from:
        _anadir("anio_desde", f"Desde el año {filtros.year_from}")
    if filtros.year_to:
        _anadir("anio_hasta", f"Hasta el año {filtros.year_to}")
    if filtros.leido:
        _anadir("leido", {"si": "Leídos", "no": "Sin leer", "leyendo": "Leyendo"}[filtros.leido])
    if filtros.coleccion:
        _anadir("coleccion", {
            "completa": "Completas",
            "faltan": "Te faltan números",
            "no_calculable": "No se puede calcular",
            "no_completar": "No la vas a completar",
        }[filtros.coleccion])
    return activos


def _expresion_con(filtros: Filtros, token: str) -> str:
    """Añade o cambia el signo de un token, conservando el resto."""
    partes = filtros.etiquetas.split()
    nombre = token.lstrip("-")
    partes = [p for p in partes if p.lstrip("-") != nombre]
    partes.append(token)
    return " ".join(partes)


def _url_con_etiqueta(filtros: Filtros, token: str) -> str:
    return _url_pagina(replace(filtros, etiquetas=_expresion_con(filtros, token)), page=1)


def _url_fragmento_con_etiqueta(filtros: Filtros, token: str) -> str:
    return _url_fragmento(replace(filtros, etiquetas=_expresion_con(filtros, token)), page=1)


def _texto_recuento_etiquetas(total: int, activas: list[dict]) -> str | None:
    """Frase exacta de AC-06 cuando hay etiquetas; None si no hay."""
    positivas = [a["nombre"] for a in activas if not a["negativa"]]
    negativas = [a["nombre"] for a in activas if a["negativa"]]
    if not positivas and not negativas:
        return None
    base = "1 serie" if total == 1 else f"{total} series"
    if positivas:
        if len(positivas) == 1:
            base += f" con {positivas[0]}"
        elif len(positivas) == 2:
            base += f" con {positivas[0]} y {positivas[1]}"
        else:
            base += " con " + ", ".join(positivas[:-1]) + f" y {positivas[-1]}"
    if negativas:
        base += ". No se muestran las de " + ", ".join(negativas)
    return base + "."


def _texto_recuento(total: int, con_filtros: bool) -> str:
    if total == 0:
        return (
            "Ninguna serie coincide con estos filtros."
            if con_filtros
            else "Tu biblioteca todavía no tiene series."
        )
    if total == 1:
        return "1 serie coincide con estos filtros." if con_filtros else "1 serie catalogada."
    serie = "series"
    if con_filtros:
        return f"{total} {serie} coinciden con estos filtros."
    return f"{total} {serie} catalogadas."


def url_chip(filtros: Filtros, clave: str, valor: str) -> str:
    """URL de página con UN filtro añadido, conservando el resto."""
    campos = {"tradition": "tradition", "publisher_id": "publisher_id",
              "author_id": "author_id", "character_id": "character_id",
              "story_arc_id": "story_arc_id", "anio_desde": "year_from",
              "anio_hasta": "year_to", "naturaleza": "naturaleza", "formato": "formato"}
    campo = campos.get(clave)
    if campo is None or not valor:
        return _url_pagina(filtros, page=1)
    return _url_pagina(replace(filtros, **{campo: valor, "page": 1}), page=1)


async def _contexto(
    db: AsyncSession, filtros: Filtros, publisher_conocido: str | None = None,
) -> dict:
    """Consulta la página y prepara TODO lo que pinta el fragmento.

    `publisher_conocido`: la página ya trae la lista de editoriales; pasar el
    nombre evita un SELECT extra por el chip (BL-IT01, AC-08: ≤5 por página).
    """
    service = SeriesService(db)
    nombres: dict[str, str | None] = {}
    if publisher_conocido is not None:
        nombres["publisher"] = publisher_conocido
    avisos = list(filtros.avisos)
    total = 0
    items = []
    pagina = filtros.page
    error = False
    etiquetas_activas: list[dict] = []
    facetas: list[dict] = []
    expresion: ExpresionEtiquetas = parse_expresion(filtros.etiquetas)
    positivas: tuple[str, ...] = ()
    negativas: tuple[str, ...] = ()

    try:
        resueltas = await resolver_etiquetas(
            db, list(expresion.positivas) + list(expresion.negativas))
        for normalizado in list(expresion.positivas) + list(expresion.negativas):
            if normalizado not in resueltas:
                avisos.append(
                    f"No conocemos la etiqueta «{normalizado}». Búscala en la lista de etiquetas."
                )
        positivas = tuple(n for n in expresion.positivas if n in resueltas)
        negativas = tuple(n for n in expresion.negativas if n in resueltas)
        for normalizado in list(expresion.positivas) + list(expresion.negativas):
            if normalizado in resueltas:
                negativa = normalizado in expresion.negativas
                sin = " ".join(
                    p for p in filtros.etiquetas.split()
                    if p.lstrip("-") != normalizado
                )
                sin_filtros = replace(filtros, etiquetas=sin)
                etiquetas_activas.append({
                    "nombre": resueltas[normalizado].name,
                    "negativa": negativa,
                    "url_quitar": _url_pagina(sin_filtros, page=1),
                    "url_quitar_fragmento": (
                        _url_fragmento(sin_filtros, page=1) + "&quitar=etiquetas"),
                })
        items, total, pagina = await service.list_series_paginado(
            page=pagina,
            page_size=_PAGE_SIZE,
            tradition=filtros.tradition or None,
            kind=filtros.naturaleza or None,
            format=filtros.formato or None,
            puntuacion=filtros.puntuacion or None,
            search=filtros.q or None,
            publisher_id=filtros.uuid("publisher_id"),
            genre=filtros.genero or None,
            character_id=filtros.uuid("character_id"),
            story_arc_id=filtros.uuid("story_arc_id"),
            author_id=filtros.uuid("author_id"),
            solo_favoritas=filtros.favorito,
            language=filtros.language or None,
            edition_kind=filtros.edition_kind or None,
            year_from=int(filtros.year_from) if filtros.year_from else None,
            year_to=int(filtros.year_to) if filtros.year_to else None,
            etiquetas_positivas=positivas,
            etiquetas_negativas=negativas,
            leido=filtros.leido or None,
            orden=filtros.orden,
            coleccion=filtros.coleccion or None,
        )
        if pagina != filtros.page and total:
            avisos.append("La página pedida no existe; se muestra la última.")
        if not error and (positivas or negativas):
            facetas = [
                {
                    "nombre": tag.name,
                    "total": cantidad,
                    "url_anadir": _url_con_etiqueta(filtros, tag.name),
                    "url_excluir": _url_con_etiqueta(filtros, "-" + tag.name),
                }
                for tag, cantidad in await facetas_etiquetas(db, positivas)
            ]
        if any((filtros.publisher_id, filtros.character_id,
                filtros.story_arc_id, filtros.author_id)):
            try:
                nombres.update(await service.nombres_de_filtros(
                    publisher_id=None if publisher_conocido is not None
                    else filtros.uuid("publisher_id"),
                    character_id=filtros.uuid("character_id"),
                    story_arc_id=filtros.uuid("story_arc_id"),
                    author_id=filtros.uuid("author_id"),
                ))
            except SQLAlchemyError as exc:
                # Los resultados ya están; un fallo al leer solo los nombres no
                # debe borrarlos. El chip sale sin nombre, pero se puede quitar.
                logger.warning("biblioteca.nombres_filtros_fallidos", error=type(exc).__name__)
                with contextlib.suppress(Exception):
                    await db.rollback()
                avisos.append(
                    "No se pudieron leer los nombres de los filtros; se muestran sin nombre."
                )
    except SQLAlchemyError as exc:
        # Solo la clase del error: nunca valores del coleccionista (CLAUDE.md §5.4).
        logger.warning("biblioteca.consulta_fallida", error=type(exc).__name__)
        with contextlib.suppress(Exception):
            await db.rollback()
        error = True
        items = []
        total = 0
        pagina = 1

    paginas = (total + _PAGE_SIZE - 1) // _PAGE_SIZE if total else 0
    recuento_lectura_texto = None
    if filtros.leido:
        # Denominador y numerador REALES con el resto de filtros, no la página actual.
        base = dict(
            page=1, page_size=1, tradition=filtros.tradition or None,
            search=filtros.q or None, publisher_id=filtros.uuid("publisher_id"),
            genre=filtros.genero or None,
            character_id=filtros.uuid("character_id"), story_arc_id=filtros.uuid("story_arc_id"),
            etiquetas_positivas=positivas,
            etiquetas_negativas=negativas, con_issues=True,
            coleccion=filtros.coleccion or None)
        try:
            total_sin = (await service.list_series_paginado(**base))[1]
            if filtros.leido == "leyendo":
                con = (await service.list_series_paginado(**base, leido="leyendo"))[1]
                recuento_lectura_texto = f"{con} de {total_sin} series con algún número en lectura."
            elif filtros.leido == "no":
                con = (await service.list_series_paginado(**base, leido="si"))[1]
                recuento_lectura_texto = (
                    f"{total_sin - con} de {total_sin} series sin ningún número leído.")
            else:
                con = (await service.list_series_paginado(**base, leido="si"))[1]
                recuento_lectura_texto = f"{con} de {total_sin} series con algún número leído."
        except SQLAlchemyError:
            recuento_lectura_texto = None
    filtros_finales = Filtros(
        q=filtros.q,
        tradition=filtros.tradition,
        genero=filtros.genero,
        publisher_id=filtros.publisher_id,
        character_id=filtros.character_id,
        story_arc_id=filtros.story_arc_id,
        author_id=filtros.author_id,
        favorito=filtros.favorito,
        language=filtros.language,
        edition_kind=filtros.edition_kind,
        year_from=filtros.year_from,
        year_to=filtros.year_to,
        etiquetas=filtros.etiquetas,
        leido=filtros.leido,
        orden=filtros.orden,
        coleccion=filtros.coleccion,
        page=pagina,
        vista=filtros.vista,
        naturaleza=filtros.naturaleza,
        formato=filtros.formato,
        puntuacion=filtros.puntuacion,
        densidad=filtros.densidad,
        modo=filtros.modo,
        avisos=tuple(avisos),
    )
    activos = _filtros_activos(filtros_finales, nombres)
    num_filtros = sum(bool(v) for v in (
        filtros_finales.q, filtros_finales.tradition, filtros_finales.genero,
        filtros_finales.publisher_id,
        filtros_finales.character_id, filtros_finales.story_arc_id,
        filtros_finales.author_id, filtros_finales.favorito,
        filtros_finales.language, filtros_finales.edition_kind,
        filtros_finales.year_from, filtros_finales.year_to,
        filtros_finales.leido, filtros_finales.coleccion,
        filtros_finales.naturaleza, filtros_finales.formato,
        filtros_finales.puntuacion)) + len(etiquetas_activas)
    recuento = (_texto_recuento_etiquetas(total, etiquetas_activas)
                or _texto_recuento(total, bool(activos) or bool(etiquetas_activas)))
    if error:
        contador_corto = "—"
        contador_largo = "No se pudo cargar el contador."
    else:
        contador_corto = f"{total} serie" if total == 1 else f"{total} series"
        contador_largo = recuento
        if recuento_lectura_texto:
            contador_largo = f"{contador_largo} {recuento_lectura_texto}"
    url_canonica = _url_pagina(filtros_finales, page=pagina)
    return {
        "items": items,
        "total": total,
        "page": pagina,
        "pages": paginas,
        "error": error,
        "avisos": avisos,
        "filtros": filtros_finales,
        "tradiciones": [(t.value, _TRADICION_LABEL[t]) for t in ComicTradition],
        "ordenes": (
            ("titulo", "A-Z"), ("titulo_desc", "Z-A"),
            ("anio_desc", "Recientes"), ("anio_asc", "Antiguas"),
            ("reciente", "Añadidas"),
            ("valoracion", "Valoración"), ("leido_ultimo", "Leídas recientemente"),
        ),
        "vista": filtros_finales.vista,
        "naturaleza": filtros_finales.naturaleza,
        "formato": filtros_finales.formato,
        "puntuacion": filtros_finales.puntuacion,
        "naturalezas": [(v, _NATURALEZA_LABEL[v]) for v in _NATURALEZA_LABEL],
        "formatos": [(v, _FORMATO_LABEL[v]) for v in _FORMATO_LABEL],
        "densidad": filtros_finales.densidad,
        "modo": filtros_finales.modo,
        "url_densidad_grande": _url_pagina(
            replace(filtros_finales, densidad="grande"), page=pagina),
        "url_densidad_intermedia": _url_pagina(
            replace(filtros_finales, densidad="intermedia"), page=pagina),
        "url_densidad_compacta": _url_pagina(
            replace(filtros_finales, densidad="compacta"), page=pagina),
        "url_densidad_grande_fragmento": _url_fragmento(
            replace(filtros_finales, densidad="grande"), page=pagina),
        "url_densidad_intermedia_fragmento": _url_fragmento(
            replace(filtros_finales, densidad="intermedia"), page=pagina),
        "url_densidad_compacta_fragmento": _url_fragmento(
            replace(filtros_finales, densidad="compacta"), page=pagina),
        "filtros_activos": activos,
        "etiquetas_activas": etiquetas_activas,
        "facetas": facetas,
        "hay_filtros": bool(activos) or bool(etiquetas_activas),
        "coleccion": filtros.coleccion,
        "recuento": recuento,
        "num_filtros": num_filtros,
        "contador_corto": contador_corto,
        "contador_largo": contador_largo,
        "url_canonica": url_canonica,
        "forma_guardable": consulta_guardable(forma_guardable(filtros_finales)) or "",
        "url_chip": lambda clave, valor: url_chip(filtros_finales, clave, valor),
        "url_serie": lambda series_id: url_de_ficha(series_id, url_canonica),
        "url_pagina": lambda p: _url_pagina(filtros_finales, page=p),
        "url_fragmento": lambda p: _url_fragmento(filtros_finales, page=p),
        "recuento_lectura": recuento_lectura_texto,
        "url_reintento": url_canonica,
        "url_reintento_fragmento": _url_fragmento(filtros_finales, page=pagina),
        "publisher_conocido": nombres.get("publisher"),
        "url_vista_tarjetas": _url_pagina(replace(filtros_finales, vista="tarjetas"), page=pagina),
        "url_vista_lista": _url_pagina(replace(filtros_finales, vista="lista"), page=pagina),
        "url_vista_tarjetas_fragmento": _url_fragmento(
            replace(filtros_finales, vista="tarjetas"), page=pagina),
        "url_vista_lista_fragmento": _url_fragmento(
            replace(filtros_finales, vista="lista"), page=pagina),
        "url_limpiar": _url_pagina(replace(
            filtros_finales, q="", tradition="", genero="", publisher_id="", character_id="",
            story_arc_id="", author_id="", favorito="", language="",
            edition_kind="", year_from="", year_to="", etiquetas="", leido="",
            coleccion=""), page=1),
        "url_limpiar_fragmento": _url_fragmento(
            replace(filtros_finales, q="", tradition="", genero="", publisher_id="",
                    character_id="", story_arc_id="", author_id="", favorito="", language="",
                    edition_kind="", year_from="", year_to="", etiquetas="",
                    leido="", coleccion=""), page=1)
            + "&quitar=todos",
    }


async def _respuesta_fragmento(
        request: Request, ctx: dict, db: AsyncSession | None = None) -> Response:
    """Fragmento HTMX: la URL que se empuja es siempre la de la PÁGINA completa.

    `HX-Push-Url` evita que recargar o marcar deje HTML sin layout (riesgo alto
    del benchmark BL-IT01). `no-store` evita mezclar filtros con el botón Atrás.
    """
    ctx["es_fragmento"] = True
    if request.headers.get("HX-Request") == "true" and db is not None:
        try:
            ctx["publishers"] = await SeriesService(db).list_publishers_with_series()
        except Exception:  # noqa: BLE001 — el panel ya tiene su OOB mínimo
            ctx["publishers"] = []
        if ctx.get("filtros") and ctx["filtros"].publisher_id and not ctx.get("publisher_conocido"):
            nombre = next((p.name for p in ctx["publishers"]
                           if str(p.id) == ctx["filtros"].publisher_id), None)
            if nombre:
                ctx["publisher_conocido"] = nombre
    respuesta = templates.TemplateResponse(request, "_rejilla_biblioteca.html", ctx)
    respuesta.headers["HX-Push-Url"] = ctx["url_canonica"]
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


def _respuesta_auxiliar(request: Request, plantilla: str, ctx: dict) -> Response:
    """Parcial de los buscadores de personaje/saga: sin caché, como el resto."""
    respuesta = templates.TemplateResponse(request, plantilla, ctx)
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.get("/etiquetas/sugerir", response_class=HTMLResponse)
async def sugerir_etiquetas(
    request: Request, etiquetas: str = "", q: str = "", tradition: str = "",
    publisher_id: str = "", character_id: str = "", story_arc_id: str = "",
    vista: str = "", coleccion: str = "", author_id: str = "",
    favoritos: str = "", anio_desde: str = "", anio_hasta: str = "",
    idioma: str = "", edicion: str = "", densidad: str = "", modo: str = "",
    naturaleza: str = "", formato: str = "", puntuacion: str = "", genero: str = "",
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    filtros = _leer_filtros(
        1, q, tradition, publisher_id, character_id, story_arc_id, vista, etiquetas,
        coleccion=coleccion, author_id=author_id, favoritos=favoritos,
        idioma=idioma, edicion=edicion, anio_desde=anio_desde, anio_hasta=anio_hasta,
        densidad=densidad, modo=modo, naturaleza=naturaleza, formato=formato,
        puntuacion=puntuacion, genero=genero)
    tokens = etiquetas.strip().split()
    prefijo = tokens[-1].lstrip("-") if tokens else ""
    sin_prefijo = replace(filtros, etiquetas=" ".join(tokens[:-1]))
    sugerencias = []
    if len(prefijo) >= 2:
        sugerencias = await sugerencias_filtro(db, prefijo)
    aplicadas = set(parse_expresion(" ".join(tokens[:-1])).positivas) | set(
        parse_expresion(" ".join(tokens[:-1])).negativas)
    datos = [
        {"nombre": tag.name, "total": total,
         "url_anadir": _url_con_etiqueta(sin_prefijo, tag.name),
         "url_excluir": _url_con_etiqueta(sin_prefijo, "-" + tag.name)}
        for tag, total in sugerencias
        if tag.name_norm not in aplicadas
    ]
    respuesta = templates.TemplateResponse(
        request, "_sugerencias_etiquetas.html",
        {"sugerencias": datos},
    )
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.get("/comicinfo", response_class=HTMLResponse)
async def comicinfo_accion(request: Request, offset: int = 0,
                           db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    cbz, cbr = await archivos_para_leer(db)
    respuesta = templates.TemplateResponse(
        request, "comicinfo_accion.html",
        {"textos": TEXTOS_COMICINFO, "cbz": cbz, "cbr": cbr,
         "offset": max(0, offset), "resultado": None})
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.post("/comicinfo", response_class=HTMLResponse)
async def comicinfo_ejecutar(request: Request, offset: int = Form(default=0),
                             db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    resultado = await leer_archivos_vinculados(db, offset=max(0, offset))
    respuesta = templates.TemplateResponse(
        request, "comicinfo_accion.html",
        {"textos": TEXTOS_COMICINFO, "cbz": resultado.total, "cbr": resultado.cbr,
         "resultado": resultado})
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.get("/sugerencias", response_class=HTMLResponse)
async def sugerencias_escaparate(request: Request, offset: int = 0,
                                 db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """#1101: rota sugerencias sin escribir (determinista por offset)."""
    datos = await escaparate.sugerencias(db, offset=max(0, offset))
    respuesta = templates.TemplateResponse(
        request, "_sugerencias_escaparate.html",
        {**datos, "actualizado": True})
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.get("", response_class=HTMLResponse)
async def index(
    request: Request, page: str = "1", tradition: str = "", publisher_id: str = "",
    character_id: str = "", story_arc_id: str = "", q: str = "",
    vista: str = "", etiquetas: str = "", leido: str = "", orden: str = "",
    coleccion: str = "", author_id: str = "", favoritos: str = "",
    anio_desde: str = "", anio_hasta: str = "", idioma: str = "", edicion: str = "",
    densidad: str = "", modo: str = "", naturaleza: str = "", formato: str = "",
    puntuacion: str = "", genero: str = "", foco: str = "",
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    filtros = _leer_filtros(
        page, q, tradition, publisher_id, character_id, story_arc_id, vista, etiquetas,
        leido, orden, coleccion, author_id=author_id, favoritos=favoritos,
        idioma=idioma, edicion=edicion, anio_desde=anio_desde, anio_hasta=anio_hasta,
        densidad=densidad, modo=modo, naturaleza=naturaleza, formato=formato,
        puntuacion=puntuacion, genero=genero)
    publishers: list = []
    editoriales_error = False
    try:
        publishers = await SeriesService(db).list_publishers_with_series()
    except _SIN_CONEXION:
        raise
    except SQLAlchemyError as exc:
        logger.warning("biblioteca.editoriales_fallidas", error=type(exc).__name__)
        editoriales_error = True
    publisher_conocido = None
    if filtros.publisher_id:
        publisher_conocido = next(
            (p.name for p in publishers if str(p.id) == filtros.publisher_id), ""
        )
    ctx = await _contexto(db, filtros, publisher_conocido)
    if filtros.modo == "escaparate":
        try:
            datos = await escaparate.contexto(db)
            ctx.update(datos)
            # U33: el filtro y el Escaparate usan listas distintas. El panel
            # de filtros necesita `tradiciones` con valores; los accesos
            # rápidos necesitan el conteo con nombre.
            ctx["tradiciones_escaparate"] = datos.get("tradiciones", [])
        except SQLAlchemyError as exc:
            logger.warning("biblioteca.escaparate_fallido", error=type(exc).__name__)
            ctx["modo"] = "gestion"
    if editoriales_error and not ctx["error"]:
        ctx["avisos"].append("No se pudieron cargar las editoriales; puedes seguir filtrando.")
    # `foco` es transporte del retorno (no estado): se valida aquí sin lanzar
    # y solo enfoca si la serie está en esta página; si no, respaldo en #rejilla.
    foco_uuid = ""
    if foco:
        try:
            foco_uuid = str(UUID(foco))
        except (ValueError, TypeError):
            foco_uuid = ""
    en_pagina = bool(foco_uuid) and any(
        str(serie.id) == foco_uuid for serie in ctx["items"])
    ctx.update({
        "publishers": publishers,
        "tradiciones": [(t.value, _TRADICION_LABEL[t]) for t in ComicTradition],
        # BL-REDESC1: sin IA configurada no se enseña nada de ella (ADR 0031).
        "ia_redescubrir": ia_ajustes.ia_configurada(get_settings()),
        "foco_tarjeta": foco_uuid if en_pagina else "",
        "foco_ausente": (bool(foco) and not en_pagina
                         and filtros.modo != "escaparate"),
    })
    respuesta = templates.TemplateResponse(request, "biblioteca.html", ctx)
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@router.get("/resultados", response_class=HTMLResponse)
async def resultados(
    request: Request, page: str = "1", tradition: str = "", publisher_id: str = "",
    character_id: str = "", story_arc_id: str = "", q: str = "",
    vista: str = "", etiquetas: str = "", leido: str = "", orden: str = "",
    coleccion: str = "", author_id: str = "", favoritos: str = "",
    anio_desde: str = "", anio_hasta: str = "", idioma: str = "", edicion: str = "",
    densidad: str = "", modo: str = "", naturaleza: str = "", formato: str = "",
    puntuacion: str = "", genero: str = "",
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    filtros = _leer_filtros(
        page, q, tradition, publisher_id, character_id, story_arc_id, vista, etiquetas,
        leido, orden, coleccion, author_id=author_id, favoritos=favoritos,
        idioma=idioma, edicion=edicion, anio_desde=anio_desde, anio_hasta=anio_hasta,
        densidad=densidad, modo=modo, naturaleza=naturaleza, formato=formato,
        puntuacion=puntuacion, genero=genero)
    return await _respuesta_fragmento(request, await _contexto(db, filtros), db)


def _enlace_con_filtro(filtros: Filtros, clave: str, valor: str) -> str:
    """URL de página completa que añade/reemplaza `clave` y conserva el resto."""
    valores = {
        "q": filtros.q,
        "tradition": filtros.tradition,
        "genero": filtros.genero,
        "publisher_id": filtros.publisher_id,
        "character_id": filtros.character_id,
        "story_arc_id": filtros.story_arc_id,
        "author_id": filtros.author_id,
        "favoritos": "1" if filtros.favorito else "",
        "idioma": filtros.language,
        "edicion": filtros.edition_kind,
        "anio_desde": filtros.year_from,
        "anio_hasta": filtros.year_to,
        "etiquetas": filtros.etiquetas,
        "leido": filtros.leido,
        "orden": "" if filtros.orden == "titulo" else filtros.orden,
        "coleccion": filtros.coleccion,
        "vista": "lista" if filtros.vista == "lista" else "",
        "naturaleza": filtros.naturaleza,
        "formato": filtros.formato,
        clave: valor,
        "page": "1",
    }
    return "/ui/biblioteca?" + urlencode({k: v for k, v in valores.items() if v})


async def _buscar(filtros: Filtros, clave: str, encontrados: list) -> list[tuple[str, str]]:
    """Convierte los modelos del servicio en `(nombre, URL)`; la plantilla no decide URLs."""
    return [
        (nombre, _enlace_con_filtro(filtros, clave, str(objeto.id)))
        for objeto, nombre in encontrados
    ]


@router.get("/buscar-personaje", response_class=HTMLResponse)
async def buscar_personaje(
    request: Request, personaje: str = "", q: str = "", tradition: str = "",
    publisher_id: str = "", character_id: str = "", story_arc_id: str = "",
    vista: str = "", etiquetas: str = "", coleccion: str = "",
    author_id: str = "", favoritos: str = "", anio_desde: str = "", anio_hasta: str = "",
    idioma: str = "", edicion: str = "", densidad: str = "", modo: str = "",
    naturaleza: str = "", formato: str = "", puntuacion: str = "", genero: str = "",
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    texto = _texto_buscador(personaje)
    if not texto and q:
        # Compatibilidad con el contrato anterior (`?q=` era el texto del buscador).
        texto, q = _texto_buscador(q), ""
    filtros = _leer_filtros(
        1, q, tradition, publisher_id, character_id, story_arc_id, vista, etiquetas,
        coleccion=coleccion, author_id=author_id, favoritos=favoritos,
        idioma=idioma, edicion=edicion, anio_desde=anio_desde, anio_hasta=anio_hasta,
        densidad=densidad, modo=modo, naturaleza=naturaleza, formato=formato,
        puntuacion=puntuacion, genero=genero)
    service = SeriesService(db)
    encontrados: list = []
    try:
        if texto:
            encontrados = [(c, c.name) for c in await service.search_characters(texto)]
    except _SIN_CONEXION:
        raise
    except SQLAlchemyError as exc:
        logger.warning("biblioteca.busqueda_personaje_fallida", error=type(exc).__name__)
    return _respuesta_auxiliar(
        request,
        "_resultados_entidad.html",
        {"resultados": await _buscar(filtros, "character_id", encontrados), "texto": texto},
    )


@router.get("/buscar-saga", response_class=HTMLResponse)
async def buscar_saga(
    request: Request, saga: str = "", q: str = "", tradition: str = "",
    publisher_id: str = "", character_id: str = "", story_arc_id: str = "",
    vista: str = "", etiquetas: str = "", coleccion: str = "",
    author_id: str = "", favoritos: str = "", anio_desde: str = "", anio_hasta: str = "",
    idioma: str = "", edicion: str = "", densidad: str = "", modo: str = "",
    naturaleza: str = "", formato: str = "", puntuacion: str = "", genero: str = "",
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    texto = _texto_buscador(saga)
    if not texto and q:
        texto, q = _texto_buscador(q), ""
    filtros = _leer_filtros(
        1, q, tradition, publisher_id, character_id, story_arc_id, vista, etiquetas,
        coleccion=coleccion, author_id=author_id, favoritos=favoritos,
        idioma=idioma, edicion=edicion, anio_desde=anio_desde, anio_hasta=anio_hasta,
        densidad=densidad, modo=modo, naturaleza=naturaleza, formato=formato,
        puntuacion=puntuacion, genero=genero)
    service = SeriesService(db)
    encontrados: list = []
    try:
        if texto:
            encontrados = [(s, s.title) for s in await service.search_story_arcs(texto)]
    except _SIN_CONEXION:
        raise
    except SQLAlchemyError as exc:
        logger.warning("biblioteca.busqueda_saga_fallida", error=type(exc).__name__)
    return _respuesta_auxiliar(
        request,
        "_resultados_entidad.html",
        {"resultados": await _buscar(filtros, "story_arc_id", encontrados), "texto": texto},
    )


@router.get("/buscar-autor", response_class=HTMLResponse)
async def buscar_autor(
    request: Request, autor: str = "", q: str = "", tradition: str = "",
    publisher_id: str = "", character_id: str = "", story_arc_id: str = "",
    vista: str = "", etiquetas: str = "", coleccion: str = "",
    author_id: str = "", favoritos: str = "", anio_desde: str = "", anio_hasta: str = "",
    idioma: str = "", edicion: str = "", densidad: str = "", modo: str = "",
    naturaleza: str = "", formato: str = "", puntuacion: str = "", genero: str = "",
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    texto = _texto_buscador(autor)
    if not texto and q:
        texto, q = _texto_buscador(q), ""
    filtros = _leer_filtros(
        1, q, tradition, publisher_id, character_id, story_arc_id, vista, etiquetas,
        coleccion=coleccion, author_id=author_id, favoritos=favoritos,
        idioma=idioma, edicion=edicion, anio_desde=anio_desde, anio_hasta=anio_hasta,
        densidad=densidad, modo=modo, naturaleza=naturaleza, formato=formato,
        puntuacion=puntuacion, genero=genero)
    service = SeriesService(db)
    encontrados: list = []
    try:
        if texto:
            encontrados = [(c, c.name) for c in await service.search_creators(texto)]
    except _SIN_CONEXION:
        raise
    except SQLAlchemyError as exc:
        logger.warning("biblioteca.busqueda_autor_fallida", error=type(exc).__name__)
    return _respuesta_auxiliar(
        request,
        "_resultados_entidad.html",
        {"resultados": await _buscar(filtros, "author_id", encontrados), "texto": texto},
    )


#: Nombres de query que acepta la ruta GET de Biblioteca, derivados de FastAPI
#: (una sola fuente): incluye alias y el `foco` que esta historia añade.
_RUTA_INDEX = next(
    ruta for ruta in router.routes
    if ruta.path == "/ui/biblioteca" and "GET" in ruta.methods)
PARAMETROS_DE_BIBLIOTECA = frozenset(
    parametro.alias or parametro.name
    for parametro in _RUTA_INDEX.dependant.query_params)
_PARAMETROS_DE_ESTADO = PARAMETROS_DE_BIBLIOTECA - {"foco"}


def consulta_canonica_de_biblioteca(query: str) -> str | None:
    """Query canónica equivalente a `query`, o `None` si la ruta la corregiría.

    No repara: normaliza con `_leer_filtros` y re-emite con `_qs`; la
    comparación exacta vive en `web.retorno`. `foco` no es estado y lo valida
    allí aparte.
    """
    pares = parse_qsl(query, keep_blank_values=True)
    nombres = [nombre for nombre, _ in pares]
    if len(set(nombres)) != len(nombres) or any(not nombre for nombre in nombres):
        return None
    if set(nombres) - _PARAMETROS_DE_ESTADO:
        return None
    for nombre, valor in pares:
        if any(ord(caracter) < 32 or ord(caracter) == 127 for caracter in valor):
            return None
        if nombre in ("page", "anio_desde", "anio_hasta") and not re.fullmatch(r"[0-9]+", valor):
            return None
    valores = dict(pares)
    filtros = _leer_filtros(
        valores.get("page", "1"),
        valores.get("q", ""),
        valores.get("tradition", ""),
        valores.get("publisher_id", ""),
        valores.get("character_id", ""),
        valores.get("story_arc_id", ""),
        valores.get("vista", ""),
        valores.get("etiquetas", ""),
        valores.get("leido", ""),
        valores.get("orden", ""),
        valores.get("coleccion", ""),
        author_id=valores.get("author_id", ""),
        favoritos=valores.get("favoritos", ""),
        idioma=valores.get("idioma", ""),
        edicion=valores.get("edicion", ""),
        anio_desde=valores.get("anio_desde", ""),
        anio_hasta=valores.get("anio_hasta", ""),
        densidad=valores.get("densidad", ""),
        modo=valores.get("modo", ""),
        naturaleza=valores.get("naturaleza", ""),
        formato=valores.get("formato", ""),
        puntuacion=valores.get("puntuacion", ""),
        genero=valores.get("genero", ""),
    )
    return _qs(filtros, page=filtros.page)


def consulta_guardable(consulta: str) -> str | None:
    """`consulta` tal cual si es exactamente una forma guardable; si no, `None` (BL-BIB5 §2.1).

    No repara. Sirve igual para la cadena del formulario y para la leída de la BD.
    """
    if not consulta or len(consulta) > MAX_CONSULTA:
        return None
    completa = f"{consulta}&page=1"
    if consulta_canonica_de_biblioteca(completa) != completa:
        return None
    if {nombre for nombre, _ in parse_qsl(consulta)} & set(_PRESENTACION):
        return None
    return consulta


def _filtros_de_consulta(consulta: str) -> Filtros:
    """Filtros normalizados de una cadena cualquiera: lo desconocido se descarta. No lanza."""
    admitidos = _PARAMETROS_DE_ESTADO - {"page", *_PRESENTACION}
    valores = {
        nombre: valor for nombre, valor in parse_qsl(consulta[:MAX_CONSULTA])
        if nombre in admitidos and not any(ord(c) < 32 or ord(c) == 127 for c in valor)
    }
    return _leer_filtros(
        "1",
        valores.get("q", ""),
        valores.get("tradition", ""),
        valores.get("publisher_id", ""),
        valores.get("character_id", ""),
        valores.get("story_arc_id", ""),
        "",
        valores.get("etiquetas", ""),
        valores.get("leido", ""),
        valores.get("orden", ""),
        valores.get("coleccion", ""),
        author_id=valores.get("author_id", ""),
        favoritos=valores.get("favoritos", ""),
        idioma=valores.get("idioma", ""),
        edicion=valores.get("edicion", ""),
        anio_desde=valores.get("anio_desde", ""),
        anio_hasta=valores.get("anio_hasta", ""),
        naturaleza=valores.get("naturaleza", ""),
        formato=valores.get("formato", ""),
        puntuacion=valores.get("puntuacion", ""),
        genero=valores.get("genero", ""),
    )


def reconstruir_guardable(consulta: str) -> str:
    """Forma guardable con lo que aún vale de una cadena guardada (BL-BIB5 §2.6 b)."""
    return consulta_guardable(forma_guardable(_filtros_de_consulta(consulta))) or ""


def apertura_de_busqueda(consulta: str) -> tuple[str, bool]:
    """(URL de apertura, si hubo que descartar algo). La ruta es fija (R-7, R-8)."""
    vale = consulta_guardable(consulta)
    usada = vale if vale is not None else reconstruir_guardable(consulta)
    destino = f"{usada}&page=1" if usada else "page=1"
    return f"/ui/biblioteca?{destino}", vale is None


#: BL-BIB5 §2.3: sin nombres resueltos, para no gastar un SELECT por fila.
_ELEGIDOS = {
    "publisher_id": "Editorial elegida",
    "character_id": "Personaje elegido",
    "story_arc_id": "Saga elegida",
    "author_id": "Autor elegido",
}
_ORDEN_LABEL = {
    "titulo_desc": "Z-A", "anio_desc": "Recientes", "anio_asc": "Antiguas",
    "reciente": "Añadidas", "valoracion": "Valoración",
    "leido_ultimo": "Leídas recientemente",
}


def resumen_de_busqueda(consulta: str) -> list[str]:
    """Los filtros de una búsqueda guardada con las etiquetas de los chips."""
    filtros = _filtros_de_consulta(consulta)
    resumen = [_ELEGIDOS.get(f.clave, f.etiqueta) for f in _filtros_activos(filtros, {})]
    expresion = parse_expresion(filtros.etiquetas)
    resumen += [f"Etiqueta: {nombre}" for nombre in expresion.positivas]
    resumen += [f"Sin {nombre}" for nombre in expresion.negativas]
    if filtros.orden in _ORDEN_LABEL:
        resumen.append(f"Orden: {_ORDEN_LABEL[filtros.orden]}")
    return resumen
