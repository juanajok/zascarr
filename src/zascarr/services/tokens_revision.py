# ruff: noqa: E501
"""Tokens firmados de la superficie de revisión (rebanada 2, D9).

Un formulario nunca reenvía datos sueltos: reenvía un token que el SERVIDOR firmó (HMAC, la misma clave que
firma la cookie de sesión, `auth.sign_token`). El patrón nació en Deseados (`orchestrator.crear_token_candidato`)
tras un hallazgo de revisión: un formulario manipulado podía colar cualquier dato.

Cada token lleva tres cosas, y verificarlo exige que coincidan las tres:
- un **propósito** (`candidata`, `alta` y, más adelante, `vincular`): un token de un paso no sirve en otro;
- un **contexto** (aquí, la `clave` del grupo): no se puede usar sobre otra carpeta;
- una **caducidad corta** (15 min).

IMPORTANTE: un token garantiza la INTEGRIDAD de lo que vio la persona, **no** que una URL externa sea
segura. Por eso la `cover_url` que lleve una candidata se valida aparte (H1, `utils/url_portada.py`), tanto
al emitir el token como al usarlo.
"""
from __future__ import annotations

import base64
import json
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from zascarr.models import ComicTradition, IssueFormat, MetadataSource
from zascarr.services.auth import sign_token, verify_token
from zascarr.services.discovery import CAMPO_ID_EXTERNO, CAMPOS_ID_DE_TEXTO, ProcedenciaTradicion
from zascarr.utils.texto_html import sinopsis_de_fuente
from zascarr.utils.url_portada import LONGITUD_MAXIMA_URL

TTL_SEGUNDOS = 15 * 60
#: Contexto firmado de las candidatas y altas que NO parten de un grupo de carpeta (Descubrir libre y el alta a mano, I1 de
#: #114). Tiene que ser un valor que **ninguna `clave` de grupo pueda tener**: la clave de un grupo es una ruta guardada en
#: `files.file_path` (Postgres no guarda el NUL en un `text`) y Linux no admite el NUL en una ruta; este valor lo lleva. Así
#: un token de un grupo no sirve sin grupo (el contexto no coincide) ni al revés, y el servicio puede distinguirlos. NO se
#: guarda nunca en la base (JSONB tampoco admite `\u0000`): la procedencia guarda `null` en `desde_grupo`.
CLAVE_SIN_GRUPO = "\x00sin-grupo"
PROPOSITO_CANDIDATA = "candidata"
PROPOSITO_ALTA = "alta"
PROPOSITO_VINCULAR = "vincular"
PROPOSITO_ELEGIR_PUBLICACION = "elegir_publicacion"
PROPOSITO_DESVINCULAR = "desvincular"
#: #129: propuesta de asociación de otra fuente (A no escribe; B la consumirá).
PROPOSITO_ASOCIAR = "asociar_fuente"
#: BL-SER1 (#303): retirar una serie de la biblioteca (sin tocar el disco).
PROPOSITO_RETIRAR = "retirar_serie"
#: BL-DUP1 (#264): apartar copias idénticas a cuarentena y deshacerlo.
PROPOSITO_APARTAR = "apartar_duplicados"
CONTEXTO_APARTADOS = "apartados"
PROPOSITO_MANTENER = "mantener_lo_mio"
#: La descripción que viaja en el token se recorta: no hace falta entera para dar de alta una serie.
MAX_DESCRIPCION = 1000

#: Cotas de los textos que viajan en los tokens de candidata y alta. No son arbitrarias: son lo que el alta puede
#: GUARDAR (`Series.title` y `Series.cover_url` son `String(500)`, `tebeosfera_slug` es `String(255)` y el año va en
#: una `SmallInteger`) y lo que la política de portadas ya admite (`LONGITUD_MAXIMA_URL`). Sin ellas el tamaño de un
#: token no tendría máximo: lo fijaría lo que devuelva una fuente externa.
MAX_TITULO = 500
MAX_ID_EXTERNO = 255
MAX_COVER_URL = LONGITUD_MAXIMA_URL
ANIO_MIN_FIRMABLE, ANIO_MAX_FIRMABLE = -32768, 32767
#: A cuántas series «parecidas» puede referirse un alta que CREA (van firmadas en `vistas`). Por encima de esto no
#: se emite token: ver `DemasiadasParecidasError`.
MAX_PARECIDAS_FIRMADAS = 100

_CONTROLES_PERMITIDOS = "\t\n\r"


def texto_firmable(texto: str) -> bool:
    """¿Se puede firmar este texto sin sorpresas? Dos clases de carácter no: los sustitutos sueltos de Unicode
    (`"\\ud800"` no se codifica en UTF-8: `crear_token` lanzaría `UnicodeEncodeError`) y los controles salvo
    tabulador y saltos de línea (Postgres no admite el NUL en un `text`, y JSON escribe cada control como seis
    bytes, lo que rompería la cota de tamaño de más abajo)."""
    for ch in texto:
        o = ord(ch)
        if 0xD800 <= o <= 0xDFFF or (o < 0x20 and ch not in _CONTROLES_PERMITIDOS):
            return False
    return True


def _depurar(texto: str) -> str:
    """El mismo texto con cada carácter no firmable sustituido por un espacio."""
    return "".join(ch if texto_firmable(ch) else " " for ch in texto)


def _textos_acotados(titulo: str, id_externo: str, descripcion: str | None, cover: str | None) -> bool:
    return (len(titulo) <= MAX_TITULO and len(id_externo) <= MAX_ID_EXTERNO
            and texto_firmable(titulo) and texto_firmable(id_externo)
            and (descripcion is None or (len(descripcion) <= MAX_DESCRIPCION and texto_firmable(descripcion)))
            and (cover is None or (len(cover) <= MAX_COVER_URL and texto_firmable(cover))))


#: BL-QUIERO1: el total de números que dio la fuente. Por encima no es un total creíble y no viaja.
MAX_TOTAL_FIRMABLE = 9999


def _total_firmable(total: object) -> bool:
    return total is None or (isinstance(total, int) and not isinstance(total, bool)
                             and 0 < total <= MAX_TOTAL_FIRMABLE)


def _anio_firmable(anio: object) -> bool:
    return anio is None or (isinstance(anio, int) and not isinstance(anio, bool)
                            and ANIO_MIN_FIRMABLE <= anio <= ANIO_MAX_FIRMABLE)


def crear_token(proposito: str, contexto: str, datos: dict, secret: str, *,
                ahora: float | None = None, ttl: int = TTL_SEGUNDOS) -> str:
    """Token firmado de `datos`, ligado a `proposito` y `contexto`. Sin clave no se firma nada: una firma con
    una clave vacía la puede falsificar cualquiera."""
    if not secret:
        raise ValueError("No hay clave del servidor con la que firmar")
    inicio = time.time() if ahora is None else ahora
    payload = {"p": proposito, "c": contexto, "d": datos, "exp": int(inicio + ttl)}
    crudo = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()
    return sign_token(base64.urlsafe_b64encode(crudo).decode(), secret)


def _verificar(token: str, proposito: str, contexto: str, secret: str, *,
               ahora: float | None = None, ignorar_caducidad: bool = False) -> tuple[dict, int] | None:
    """(datos, caducidad) de un token válido, o `None`. Nunca lanza con un token ausente o malformado.
    `ignorar_caducidad` solo sirve para LEER la operación de un token ya caducado (reproducir un informe
    guardado); la firma, el propósito y el contexto se comprueban igual."""
    if not token or not secret or not isinstance(token, str):
        return None
    crudo = verify_token(token, secret)
    if crudo is None:
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(crudo.encode()).decode())
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(payload, dict) or payload.get("p") != proposito or payload.get("c") != contexto:
        return None
    caduca = payload.get("exp")
    ahora_ = time.time() if ahora is None else ahora
    if not isinstance(caduca, int) or isinstance(caduca, bool) or (caduca < ahora_ and not ignorar_caducidad):
        return None
    datos = payload.get("d")
    return (datos, caduca) if isinstance(datos, dict) else None


def verificar_token(token: str, proposito: str, contexto: str, secret: str, *,
                    ahora: float | None = None) -> dict | None:
    """Los datos del token, o `None` si falta, está manipulado o no es de este propósito, de este contexto o
    ha caducado. Nunca lanza con un token ausente o malformado."""
    verificado = _verificar(token, proposito, contexto, secret, ahora=ahora)
    return verificado[0] if verificado else None


@dataclass(frozen=True)
class CandidataFirmada:
    """Lo que el servidor vio en una fuente y la persona eligió: es lo ÚNICO que se usará para dar de alta.

    `tradicion` y `procedencia` pueden faltar: una fuente no tiene por qué sugerir una tradición, y una sugerencia
    antigua no traía procedencia. No son datos de la obra, sino contexto para decidir; la tradición que se aplica
    al alta es siempre la que elige la persona.
    """
    fuente: str
    id_externo: str
    titulo: str
    anio: int | None
    tradicion: str | None
    descripcion: str | None
    cover_url: str | None
    procedencia: str | None = None
    #: BL-QUIERO1: cuántos números dice la fuente que tiene la serie (hoy, solo Comic Vine).
    total: int | None = None


def _tradicion_valida(tradicion: object) -> bool:
    return isinstance(tradicion, str) and bool(tradicion.strip()) and tradicion in {t.value for t in ComicTradition}


def _procedencia_valida(procedencia: object) -> bool:
    return isinstance(procedencia, str) and procedencia in {p.value for p in ProcedenciaTradicion}


def candidata_firmable(fuente: str, id_externo: object, titulo: str | None, anio: int | None,
                       tradicion: str | None, descripcion: str | None, cover_url: str | None,
                       procedencia: str | None = None,
                       total: int | None = None) -> CandidataFirmada | None:
    """La candidata TAL COMO se firmará, o `None` si no se puede dar de alta (su título o su identificador no caben
    en lo que la base guarda, o llevan caracteres no firmables). El resto se ajusta sin descartar: el título pierde
    controles y espacios sobrantes (el alta hace lo mismo), la descripción se depura y se recorta, la portada se
    omite si no cabe o no es firmable y un año fuera de la `SmallInteger` se ignora. Es lo que hace que el tamaño de
    un token tenga máximo (`MAX_TOKEN_CANDIDATA`), por mucho que devuelva una fuente."""
    ident = str(id_externo)
    if not ident.strip() or len(ident) > MAX_ID_EXTERNO or not texto_firmable(ident):
        return None
    limpio = " ".join(_depurar(titulo or "").split())
    if not limpio or len(limpio) > MAX_TITULO:
        return None
    if tradicion is not None and not _tradicion_valida(tradicion):
        return None
    if procedencia is not None and (not _procedencia_valida(procedencia) or tradicion is None):
        return None
    # BL-SINOP1 R2: se limpia ANTES de recortar; al revés, una etiqueta partida se lleva el texto.
    desc = _depurar(sinopsis_de_fuente(descripcion) or "")[:MAX_DESCRIPCION]
    desc = desc if desc.strip() else None
    cover = cover_url if cover_url and len(cover_url) <= MAX_COVER_URL and texto_firmable(cover_url) else None
    return CandidataFirmada(fuente, ident, limpio, anio if _anio_firmable(anio) else None, tradicion, desc, cover,
                            procedencia, total if _total_firmable(total) else None)


def crear_token_candidata(clave: str, c: CandidataFirmada, secret: str, *, ahora: float | None = None) -> str:
    datos = {
        "fuente": c.fuente, "id": c.id_externo, "titulo": c.titulo, "anio": c.anio,
        "descripcion": (c.descripcion or "")[:MAX_DESCRIPCION] or None, "cover_url": c.cover_url,
    }
    # Se omiten cuando faltan para que los tokens anteriores a #276 sigan teniendo exactamente la misma forma:
    # `verificar_token_candidata` los interpreta como «sin sugerencia» y «origen desconocido», respectivamente.
    if c.tradicion is not None:
        datos["tradicion"] = c.tradicion
    if c.procedencia is not None:
        datos["procedencia"] = c.procedencia
    if c.total is not None:
        datos["total"] = c.total
    return crear_token(PROPOSITO_CANDIDATA, clave, datos, secret, ahora=ahora)


def verificar_token_candidata(token: str, clave: str, secret: str, *,
                              ahora: float | None = None) -> CandidataFirmada | None:
    """La candidata firmada, o `None`. Además de la firma comprueba la FORMA de cada campo: el contenido de un
    token válido sigue sin darse por bueno si no tiene el tipo esperado. La tradición y su procedencia son
    opcionales (ausencia de sugerencia, o token anterior a #276), pero si aparecen tienen que ser válidas."""
    d = verificar_token(token, PROPOSITO_CANDIDATA, clave, secret, ahora=ahora)
    if d is None:
        return None
    # Cadenas REALES y no vacías (un `None` no puede convertirse en «None»), fuente dentro de su enumeración y el
    # resto de campos opcionales con su tipo. `tradicion` puede faltar; si está, también se valida.
    fuente, id_externo, titulo = d.get("fuente"), d.get("id"), d.get("titulo")
    if not all(isinstance(v, str) and v.strip() for v in (fuente, id_externo, titulo)):
        return None
    if fuente not in {f.value for f in MetadataSource}:
        return None
    tradicion = d.get("tradicion")
    if tradicion is not None and not _tradicion_valida(tradicion):
        return None
    procedencia = d.get("procedencia")
    if procedencia is not None and (not _procedencia_valida(procedencia) or tradicion is None):
        return None
    anio = d.get("anio")
    if anio is not None and (not isinstance(anio, int) or isinstance(anio, bool)):
        return None
    descripcion, cover = d.get("descripcion"), d.get("cover_url")
    if (descripcion is not None and not isinstance(descripcion, str)) or (
            cover is not None and not isinstance(cover, str)):
        return None
    # Las cotas de `MAX_TOKEN_CANDIDATA`: un token firmado por el servidor ya las cumple; se exigen igualmente.
    total = d.get("total")
    if not _anio_firmable(anio) or not _total_firmable(total):
        return None
    if not _textos_acotados(titulo, id_externo, descripcion, cover):
        return None
    return CandidataFirmada(fuente, id_externo, titulo, anio, tradicion, descripcion, cover, procedencia, total)


# ── Token del alta (2b) ──────────────────────────────────────────────────────────────────────────

MODOS_DE_ALTA = ("crear", "reutilizar")
CRITERIOS_DE_REUTILIZACION = ("identificador", "eleccion")
ORIGENES_DE_ALTA = ("descubrir", "manual")


@dataclass(frozen=True)
class AltaFirmada:
    """Lo que la persona vio en la vista previa del alta: es lo ÚNICO que ejecuta la confirmación.

    `modo`: `crear` una serie nueva o `reutilizar` una existente (sin tocarla). `vistas`: los ids de las series
    parecidas que la persona vio; si al confirmar aparecen OTRAS, el alta se rechaza. `operacion` identifica
    esta vista previa (idempotencia y deshacer); no es un identificador de sesión.
    """
    clave: str
    modo: str
    origen: str
    fuente: str | None
    id_externo: str | None
    titulo: str
    anio: int | None
    tradicion: str
    descripcion: str | None
    cover_url: str | None
    serie_id: str | None
    vistas: tuple[str, ...]
    operacion: str
    #: Solo con `modo == "reutilizar"`: `identificador` (la coincidencia exacta por id externo, que se REVALIDA al
    #: confirmar) o `eleccion` (la persona eligió una parecida: nunca se le atribuye una coincidencia por id).
    criterio: str | None = None
    #: Instante (época, segundos) hasta el que el token es válido: `exp` del propio token, ya verificado.
    caduca: int = 0
    #: BL-QUIERO1: el total de la candidata (opcional: los permisos ya emitidos no lo llevan).
    total: int | None = None


def crear_token_alta(a: AltaFirmada, secret: str, *, ahora: float | None = None) -> str:
    return crear_token(PROPOSITO_ALTA, a.clave, {
        "modo": a.modo, "origen": a.origen, "fuente": a.fuente, "id": a.id_externo, "titulo": a.titulo,
        "anio": a.anio, "tradicion": a.tradicion, "descripcion": (a.descripcion or "")[:MAX_DESCRIPCION] or None,
        "cover_url": a.cover_url, "serie_id": a.serie_id, "vistas": sorted(a.vistas), "operacion": a.operacion,
        "criterio": a.criterio,
        **({} if a.total is None else {"total": a.total}),
    }, secret, ahora=ahora)


def _contexto_del_token(token: str, secret: str) -> str | None:
    """El contexto que lleva un token YA firmado, para tokens cuya confirmación recibe solo el token. La firma,
    el propósito y la caducidad se comprueban después en `verificar_token`; esto solo lo lee."""
    if not token or not secret or not isinstance(token, str):
        return None
    crudo = verify_token(token, secret)
    if crudo is None:
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(crudo.encode()).decode())
    except (ValueError, UnicodeDecodeError):
        return None
    contexto = payload.get("c") if isinstance(payload, dict) else None
    return contexto if isinstance(contexto, str) and contexto else None


#: BL-ALTA1: el asistente puede trabajar con UN archivo de la carpeta. Su alcance se firma dentro del contexto del token:
#: `<clave>␀archivo=<id>`. Lleva un NUL, que ninguna ruta de carpeta puede tener, así que un token de un archivo no vale
#: para otro archivo ni para la carpeta, ni al revés. Nunca se guarda en la base (JSONB no admite el NUL).
SEPARADOR_DE_ALCANCE = "\x00archivo="


def contexto_de_alcance(clave: str, archivo: str | None = None) -> str:
    """El contexto que se firma: la `clave` del grupo, o la `clave` más el archivo si el alcance es «un archivo»."""
    return clave if not archivo else f"{clave}{SEPARADOR_DE_ALCANCE}{archivo}"


def separar_alcance(contexto: str) -> tuple[str, str | None]:
    """Lo contrario de `contexto_de_alcance`: (clave del grupo, id del archivo o `None`)."""
    clave, separador, archivo = contexto.partition(SEPARADOR_DE_ALCANCE)
    return (clave, archivo) if separador else (contexto, None)


def grupo_de_un_token(token: str, secret: str) -> str | None:
    """La clave del GRUPO de carpeta con la que se firmó un token (el de alta, el de candidata…), o `None` si no tiene
    grupo (`CLAVE_SIN_GRUPO`) o la firma no vale. Solo LEE el contexto firmado —no comprueba propósito ni caducidad—:
    sirve para decidir a dónde llevar a la persona tras una confirmación, nunca para autorizar nada."""
    contexto = _contexto_del_token(token, secret)
    return None if contexto is None or contexto == CLAVE_SIN_GRUPO else separar_alcance(contexto)[0]


def archivo_de_un_token(token: str, secret: str) -> str | None:
    """El id del archivo con el que se firmó un token (alcance «un archivo»), o `None` si es de una carpeta entera, no
    tiene grupo o la firma no vale. Como `grupo_de_un_token`, solo lee: no autoriza nada."""
    contexto = _contexto_del_token(token, secret)
    return None if contexto is None or contexto == CLAVE_SIN_GRUPO else separar_alcance(contexto)[1]


def _uuid_texto(v: object) -> bool:
    if not isinstance(v, str):
        return False
    try:
        return str(UUID(v)) == v
    except ValueError:
        return False


def verificar_token_alta(token: str, secret: str, *, ahora: float | None = None) -> AltaFirmada | None:
    """El alta firmada, o `None`. La confirmación recibe SOLO el token, así que el contexto (la `clave` del grupo
    desde el que se hizo la vista previa) se lee de dentro del token firmado; firma, propósito y caducidad se
    comprueban igual, y después la FORMA de cada campo (defensa de esquema: una firma válida no vale por sí sola)."""
    clave = _contexto_del_token(token, secret)
    if clave is None or len(clave) > MAX_CLAVE_GRUPO:
        return None
    verificado = _verificar(token, PROPOSITO_ALTA, clave, secret, ahora=ahora)
    if verificado is None:
        return None
    d, caduca = verificado
    modo, origen, titulo, tradicion = d.get("modo"), d.get("origen"), d.get("titulo"), d.get("tradicion")
    if not all(isinstance(v, str) and v.strip() for v in (modo, origen, titulo, tradicion)):
        return None
    if modo not in MODOS_DE_ALTA or origen not in ORIGENES_DE_ALTA:
        return None
    if tradicion not in {t.value for t in ComicTradition}:
        return None
    fuente, id_externo, serie_id = d.get("fuente"), d.get("id"), d.get("serie_id")
    if origen == "descubrir":
        if not (isinstance(fuente, str) and fuente in {f.value for f in CAMPO_ID_EXTERNO}
                and isinstance(id_externo, str) and id_externo.strip()):
            return None
    elif fuente is not None or id_externo is not None:
        return None
    criterio = d.get("criterio")
    if modo == "reutilizar":
        if serie_id is None or criterio not in CRITERIOS_DE_REUTILIZACION:
            return None
        if criterio == "identificador" and origen != "descubrir":
            return None
    elif criterio is not None:
        return None
    if serie_id is not None and not _uuid_texto(serie_id):
        return None
    anio = d.get("anio")
    if anio is not None and (not isinstance(anio, int) or isinstance(anio, bool)):
        return None
    descripcion, cover = d.get("descripcion"), d.get("cover_url")
    if (descripcion is not None and not isinstance(descripcion, str)) or (
            cover is not None and not isinstance(cover, str)):
        return None
    vistas, operacion = d.get("vistas"), d.get("operacion")
    if not isinstance(vistas, list) or not all(_uuid_texto(v) for v in vistas) or not _uuid_texto(operacion):
        return None
    # Las cotas de `MAX_TOKEN_ALTA`. `fuente` e `id` solo existen con origen `descubrir`, y entonces son cadenas.
    if len(vistas) > MAX_PARECIDAS_FIRMADAS or not _anio_firmable(anio):
        return None
    total = d.get("total")
    if not _textos_acotados(titulo, id_externo or "", descripcion, cover) or not _total_firmable(total):
        return None
    return AltaFirmada(clave, modo, origen, fuente, id_externo, titulo, anio, tradicion, descripcion, cover,
                       serie_id, tuple(vistas), operacion, criterio, caduca, total)


# ── Token de la vinculación (2c) ─────────────────────────────────────────────────────────────────

MAX_ARCHIVOS_FIRMADOS = 100
MAX_NUMERO = 20


@dataclass(frozen=True)
class ArchivoFirmado:
    """Lo que la persona vio de UN archivo: es lo que la confirmación (2d) comprobará de nuevo antes de vincular.
    `tamano` y `mtime_ns` son los de `stat` en la vista previa (no un hash: el contenido no se lee)."""
    id: str
    numero: str
    formato: str
    tamano: int
    mtime_ns: int
    #: Códigos de las señales de severidad «conflicto» que la persona VIO al marcar este archivo. `()` = ninguno.
    conflictos: tuple[str, ...] = ()
    #: H2 (#183): publicación elegida por la persona para este archivo, ya revalidada en la vista previa.
    issue_id_elegida: str | None = None


@dataclass(frozen=True)
class VinculacionFirmada:
    """La operación aprobada: serie, los archivos marcados Y ejecutables con su número y edición. El contexto del
    token es la `clave` del grupo; la `series_id` va firmada dentro (las dos son inseparables del token)."""
    clave: str
    series_id: str
    operacion: str
    archivos: tuple[ArchivoFirmado, ...]
    caduca: int = 0


#: Versión del esquema del token de vinculación. La 3 añade `issue_id_elegida` opcional (#183 H2); la 2 añadía
#: `conflictos` OBLIGATORIO por archivo. Las versiones anteriores se rechazan y exigen una vista previa nueva.
VERSION_TOKEN_VINCULAR = 3
MAX_CONFLICTOS = 20
MAX_CODIGO = 60


def clave_de_numero(numero: str) -> str:
    """UNA sola equivalencia de números en toda la operación (duplicados del token, claves y orden de candados,
    búsqueda de `Issue` y ocupación): sin distinguir mayúsculas. El texto presentado no cambia."""
    return numero.strip().lower()


def crear_token_vinculacion(v: VinculacionFirmada, secret: str, *, ahora: float | None = None) -> str:
    return crear_token(PROPOSITO_VINCULAR, v.clave, {
        "version": VERSION_TOKEN_VINCULAR, "serie_id": v.series_id, "operacion": v.operacion,
        "archivos": [{"id": a.id, "numero": a.numero, "formato": a.formato, "tamano": a.tamano,
                      "mtime_ns": a.mtime_ns, "conflictos": sorted(a.conflictos),
                      **({"issue_id_elegida": a.issue_id_elegida} if a.issue_id_elegida else {})}
                     for a in sorted(v.archivos, key=lambda a: a.id)],
    }, secret, ahora=ahora)


def verificar_token_vinculacion(token: str, secret: str, *, ahora: float | None = None,
                                ignorar_caducidad: bool = False) -> VinculacionFirmada | None:
    """La vinculación firmada, o `None`. Firma, propósito y caducidad como siempre; además el ESQUEMA (UUID
    canónicos, formatos de la enumeración, números no vacíos, enteros no booleanos, sin ids repetidos y a lo sumo
    `MAX_ARCHIVOS_FIRMADOS`; sin números repetidos, sin distinguir mayúsculas; `version` 2 y `conflictos` explícitos
    por archivo). El contexto (la `clave`) se lee del propio token: la confirmación recibe solo el token."""
    clave = _contexto_del_token(token, secret)
    if clave is None:
        return None
    verificado = _verificar(token, PROPOSITO_VINCULAR, clave, secret, ahora=ahora, ignorar_caducidad=ignorar_caducidad)
    if verificado is None:
        return None
    d, caduca = verificado
    version = d.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version != VERSION_TOKEN_VINCULAR:
        return None
    if not _uuid_texto(d.get("serie_id")) or not _uuid_texto(d.get("operacion")):
        return None
    crudos = d.get("archivos")
    if not isinstance(crudos, list) or not crudos or len(crudos) > MAX_ARCHIVOS_FIRMADOS:
        return None
    formatos = {f.value for f in IssueFormat}
    archivos: list[ArchivoFirmado] = []
    for a in crudos:
        if not isinstance(a, dict) or not _uuid_texto(a.get("id")):
            return None
        numero, formato, tamano, mtime = a.get("numero"), a.get("formato"), a.get("tamano"), a.get("mtime_ns")
        if not (isinstance(numero, str) and numero.strip() and numero == numero.strip() and len(numero) <= MAX_NUMERO):
            return None
        if formato not in formatos:
            return None
        if any(not isinstance(v, int) or isinstance(v, bool) or v < 0 for v in (tamano, mtime)):
            return None
        conflictos = a.get("conflictos")
        if (not isinstance(conflictos, list) or len(conflictos) > MAX_CONFLICTOS
                or not all(isinstance(c, str) and c.strip() and c == c.strip() and len(c) <= MAX_CODIGO
                           for c in conflictos) or len(set(conflictos)) != len(conflictos)):
            return None
        elegida = a.get("issue_id_elegida")
        if elegida is not None and not _uuid_texto(elegida):
            return None
        archivos.append(ArchivoFirmado(a["id"], numero, formato, tamano, mtime,
                                       tuple(conflictos), elegida))
    if len({a.id for a in archivos}) != len(archivos):
        return None
    if len({clave_de_numero(a.numero) for a in archivos}) != len(archivos):      # dos archivos, un mismo número
        return None
    return VinculacionFirmada(clave, d["serie_id"], d["operacion"], tuple(archivos), caduca)


# ── Token de elección de publicación (#183, H1) ───────────────────────────────────────────────────

@dataclass(frozen=True)
class EleccionFirmada:
    clave: str
    series_id: str
    file_id: str
    numero: str
    #: (issue_id, snapshot) de las candidatas que se mostraron; nadie puede elegir una que no estaba.
    candidatas: tuple[tuple[str, str], ...]
    caduca: int = 0


def crear_token_eleccion(e: EleccionFirmada, secret: str, *, ahora: float | None = None) -> str:
    return crear_token(PROPOSITO_ELEGIR_PUBLICACION, e.clave, {
        "version": 1, "series_id": e.series_id, "file_id": e.file_id, "numero": e.numero,
        "candidatas": [[i, s] for i, s in e.candidatas],
    }, secret, ahora=ahora)


def verificar_token_eleccion(token: str, secret: str, *, ahora: float | None = None) -> EleccionFirmada | None:
    clave = _contexto_del_token(token, secret)
    if clave is None:
        return None
    verificado = _verificar(token, PROPOSITO_ELEGIR_PUBLICACION, clave, secret, ahora=ahora)
    if verificado is None:
        return None
    d, caduca = verificado
    if d.get("version") != 1 or not all(_uuid_texto(d.get(k)) for k in ("series_id", "file_id")):
        return None
    numero = d.get("numero")
    if not (isinstance(numero, str) and numero.strip() and numero == numero.strip() and len(numero) <= MAX_NUMERO):
        return None
    crudas = d.get("candidatas")
    if not isinstance(crudas, list) or not crudas or len(crudas) > MAX_ARCHIVOS_FIRMADOS:
        return None
    candidatas: list[tuple[str, str]] = []
    for c in crudas:
        if (not isinstance(c, list) or len(c) != 2 or not _uuid_texto(c[0])
                or not isinstance(c[1], str) or not c[1]):
            return None
        candidatas.append((c[0], c[1]))
    return EleccionFirmada(clave, d["series_id"], d["file_id"], numero, tuple(candidatas), caduca)


# ── Referencia a un resultado de vinculación (U19, ficha §7.2) ───────────────────────────────────

PROPOSITO_RESULTADO_VINCULACION = "resultado_vinculacion"


@dataclass(frozen=True)
class ReferenciaDeResultado:
    """A qué resultado guardado apunta un enlace: la carpeta (contexto firmado), la serie y la operación. `vence` es el
    instante (época) en que deja de poder consultarse; NO es un permiso de acceso: lo da la autenticación."""
    clave: str
    series_id: str
    operacion: str
    vence: int


def crear_referencia_de_resultado(clave: str, series_id: str, operacion: str, *, firma: float, plazo_s: int,
                                  secret: str) -> str:
    """La referencia de un resultado de vinculación. Vence a `firma + plazo_s`, donde `firma` es el instante en que se firmó
    el token de VINCULACIÓN (no el de emitir esta referencia) y `plazo_s` la retención del informe: es una constante de la
    operación, así que volver a emitirla (repetir la confirmación) NO reinicia el plazo."""
    return crear_token(PROPOSITO_RESULTADO_VINCULACION, clave, {"series_id": series_id, "operacion": operacion},
                       secret, ahora=firma, ttl=plazo_s)


def verificar_referencia_de_resultado(ref: str, secret: str) -> ReferenciaDeResultado | None:
    """La referencia, o `None` si no es íntegra: firma, propósito, contexto (la `clave`, que se lee del propio token) y
    forma de los datos. **No mira el reloj**: una referencia vencida pero íntegra se devuelve igualmente, para poder
    distinguir «vencida» de «manipulada»; el vencimiento lo decide quien la lee comparando `vence`."""
    clave = _contexto_del_token(ref, secret)
    if clave is None:
        return None
    verificado = _verificar(ref, PROPOSITO_RESULTADO_VINCULACION, clave, secret, ignorar_caducidad=True)
    if verificado is None:
        return None
    d, vence = verificado
    if not _uuid_texto(d.get("series_id")) or not _uuid_texto(d.get("operacion")):
        return None
    return ReferenciaDeResultado(clave, d["series_id"], d["operacion"], vence)


# ── Token de deshacer una vinculación (BL-R1a, ADR 0014) ─────────────────────────────────────────

VERSION_TOKEN_DESVINCULAR = 1

#: BL-R1 (revisión de D9, 2026-10-23): el `vinculo_operacion` de un archivo SIN `metadata.vinculo` (importador, «Por revisar»,
#: «organizar», anteriores a 2d). No hay `operacion_id` que firmar: se firma el UUID nulo, que mantiene el esquema (UUID canónico),
#: la versión 1 y el tamaño fijo del token; los tokens ya emitidos siguen valiendo.
SIN_PROCEDENCIA = "00000000-0000-0000-0000-000000000000"


@dataclass(frozen=True)
class DesvinculacionFirmada:
    """Lo que la persona vio al pedir deshacer UN vínculo. El contexto firmado es el `file_id` (un token de un archivo no
    sirve en otro). `vinculo_operacion` es el `operacion_id` del vínculo que se verá deshecho (o `SIN_PROCEDENCIA` si no consta); `huella` es el SHA-256 de
    `(file_path, file_size_bytes, sha256_hash)` en la vista previa (no se firma la ruta: el token queda de tamaño fijo)."""
    file_id: str
    issue_id: str
    series_id: str
    vinculo_operacion: str
    huella: str
    operacion: str
    caduca: int = 0


def _hex64(v: object) -> bool:
    return isinstance(v, str) and len(v) == 64 and all(c in "0123456789abcdef" for c in v)


def crear_token_desvinculacion(d: DesvinculacionFirmada, secret: str, *, ahora: float | None = None) -> str:
    return crear_token(PROPOSITO_DESVINCULAR, d.file_id, {
        "version": VERSION_TOKEN_DESVINCULAR, "issue_id": d.issue_id, "serie_id": d.series_id,
        "vinculo_operacion": d.vinculo_operacion, "huella": d.huella, "operacion": d.operacion,
    }, secret, ahora=ahora)


def verificar_token_desvinculacion(token: str, secret: str, *, ahora: float | None = None,
                                   ignorar_caducidad: bool = False) -> DesvinculacionFirmada | None:
    """El deshacer firmado, o `None`. Firma, propósito (`desvincular`: no sirve para vincular ni dar de alta), contexto
    (el `file_id`, leído del propio token porque la confirmación recibe solo el token) y caducidad; además el ESQUEMA: UUID
    canónicos, `huella` de 64 hexadecimales y `version` 1."""
    file_id = _contexto_del_token(token, secret)
    if file_id is None or not _uuid_texto(file_id):
        return None
    verificado = _verificar(token, PROPOSITO_DESVINCULAR, file_id, secret, ahora=ahora, ignorar_caducidad=ignorar_caducidad)
    if verificado is None:
        return None
    d, caduca = verificado
    version = d.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version != VERSION_TOKEN_DESVINCULAR:
        return None
    if not all(_uuid_texto(d.get(k)) for k in ("issue_id", "serie_id", "vinculo_operacion", "operacion")):
        return None
    if not _hex64(d.get("huella")):
        return None
    return DesvinculacionFirmada(file_id, d["issue_id"], d["serie_id"], d["vinculo_operacion"], d["huella"],
                                 d["operacion"], caduca)


# ── Tamaño máximo del token de vinculación ───────────────────────────────────────────────────────

#: Longitud máxima de la `clave` de un grupo que acepta la vista previa (`max_length` de su petición).
MAX_CLAVE_GRUPO = 1000
#: El carácter que más pesa en el JSON del token **dentro de la `clave` del grupo**. La clave es la ruta de la carpeta
#: tal como está en `files.file_path` (`"/".join` de los nombres de carpeta, sin tocar: identifica al grupo y debe
#: conservar su significado), y un nombre de carpeta de Linux puede llevar cualquier byte salvo `/` y NUL, es decir,
#: controles. `json.dumps(..., ensure_ascii=False)` escribe los controles como `\u00XX`: **seis bytes**, más que los
#: cuatro de cualquier carácter UTF-8 (una prueba lo comprueba sobre todos los puntos de código). Los demás textos del
#: token pasan por `texto_firmable` y no pueden llevar esos controles. El NUL no puede estar: Postgres no lo guarda.
CARACTER_MAS_PESADO_DE_UNA_CLAVE = "\x01"

#: Los caracteres que pesan SEIS bytes en el JSON y que un **número** admite sin que `strip` los quite de los extremos:
#: los controles U+0001–U+0007 y U+000E–U+001B. `VistaPreviaDeVinculacion._numero_valido` solo rechaza `\n \r \t`, NUL y
#: más de `MAX_NUMERO` caracteres, y el verificador no mira el contenido; el número lo escribe la persona. Una prueba
#: deriva este conjunto del validador real y comprueba que coincide: si el validador cambia, el límite se recalcula.
CONTROLES_DE_SEIS_BYTES_EN_UN_NUMERO = tuple(chr(o) for o in (*range(0x01, 0x08), *range(0x0E, 0x1C)))

#: Cotas de lo que devuelve `stat` y se firma en cada archivo (`tamano`, `mtime_ns`). Ni el verificador ni el proyecto
#: las limitan: salen del ABI de Linux, que es la plataforma soportada (contenedor en la Pi). `st_size` es un `off_t`
#: con signo de 64 bits. `st_mtime` es un `time_t` con signo de 64 bits más una parte de nanosegundos menor que 10**9, y
#: Python lo expone como `sec * 10**9 + nsec`: hasta 28 dígitos, bastante más que los 2**63 - 1 (19 dígitos) que se
#: había supuesto. No es una conjetura: un archivo temporal en `tmpfs` conserva un `st_mtime_ns` de 10**19 (20 dígitos)
#: y otro de 10**27 (28 dígitos). Lo que alcance cada sistema de archivos depende de él; la cota es la del ABI.
#: No se recorta ni se rechaza ninguna fecha: es solo el número con el que se calcula el máximo.
MAX_TAMANO_STAT = 2**63 - 1
MAX_MTIME_NS_STAT = (2**63 - 1) * 10**9 + 999_999_999
#: BL-INT9 (R17): el número del archivo no está en la lista de Comic Vine de la serie.
NUMERO_FUERA_DE_LA_FUENTE = "numero_fuera_de_la_fuente"
#: Los códigos que la vista previa PUEDE firmar como conflicto: los de `RevisionCarpetas._senales` y el de arriba. Una
#: prueba comprueba que coinciden con los del código fuente: si se añade uno nuevo, el límite se recalcula solo.
CODIGOS_DE_SENAL = (
    "anio_discrepa", "calificador_de_carpeta", "candidatas_distintas", "titulo_distinto",
    "titulo_exacto_sin_corroboracion", "carpeta_de_autor_o_contenedor", "coincide_y_corrobora",
    "sin_contexto_de_carpeta", NUMERO_FUERA_DE_LA_FUENTE,
)


#: Instante usado al calcular el peor caso: una época de 11 dígitos (hasta el año 2286 bastan 10): la caducidad del
#: token (`exp`) no puede hacerlo más largo.
EPOCA_DEL_PEOR_CASO = 10**10


def _numero_de_peor_caso(i: int) -> str:
    """El i-ésimo número de `MAX_NUMERO` caracteres, todos de seis bytes y distintos entre sí (el verificador rechaza
    dos archivos con el mismo número): dos posiciones recorren los controles, el resto es `U+0001`."""
    n = len(CONTROLES_DE_SEIS_BYTES_EN_UN_NUMERO)
    return ("\x01" * (MAX_NUMERO - 2) + CONTROLES_DE_SEIS_BYTES_EN_UN_NUMERO[(i // n) % n]
            + CONTROLES_DE_SEIS_BYTES_EN_UN_NUMERO[i % n])


def _longitud_peor_caso_del_token_de_vinculacion() -> int:
    """Cota de la longitud de un token de vinculación válido, **calculada para la representación admitida y
    deliberadamente holgada** respecto al recorrido actual de la vista previa (no es «el mayor token que la vista previa
    emite»: reúne a la vez cosas que hoy ningún recorrido junta). Reúne: 100 archivos, cada uno con un número de 20
    controles de seis bytes (lo escribe la persona y la vista previa los admite), la edición de nombre más largo,
    `tamano` y `mtime_ns` en el máximo del ABI (`MAX_TAMANO_STAT`, `MAX_MTIME_NS_STAT`) y TODOS los códigos de señal como
    conflicto (hoy un archivo no da más de 4; se cuentan los 9 para no depender de las exclusiones entre señales), en un
    grupo cuya `clave` tiene 1000 caracteres de seis bytes (la ruta de la carpeta, tal cual). Sale de
    `crear_token_vinculacion`, es decir, de la serialización, la codificación y la firma reales."""
    ident = "00000000-0000-4000-8000-000000000000"
    formato = max((f.value for f in IssueFormat), key=len)
    archivos = tuple(
        ArchivoFirmado(f"{i:08d}-0000-4000-8000-000000000000", _numero_de_peor_caso(i), formato, MAX_TAMANO_STAT,
                       MAX_MTIME_NS_STAT, CODIGOS_DE_SENAL)
        for i in range(MAX_ARCHIVOS_FIRMADOS))
    token = crear_token_vinculacion(
        VinculacionFirmada(CARACTER_MAS_PESADO_DE_UNA_CLAVE * MAX_CLAVE_GRUPO, ident, ident, archivos), "x" * 32,
        ahora=EPOCA_DEL_PEOR_CASO)
    return len(token)


#: El límite del cuerpo de `POST /api/revision/vinculacion`: acotado, y IGUAL al peor caso emitible.
MAX_TOKEN_VINCULACION = _longitud_peor_caso_del_token_de_vinculacion()


# ── Tamaño máximo de los tokens de candidata y alta ──────────────────────────────────────────────

def _longitud_peor_caso_del_token_de_candidata(clave: str | None = None) -> int:
    """La longitud del MAYOR token de candidata que el servidor puede emitir y el verificador acepta (calculada, no
    elegida): cada texto en su cota y de caracteres de 4 bytes en UTF-8 (el máximo de cualquier texto firmable: el
    JSON se escribe con `ensure_ascii=False`, así que cada carácter pesa lo que su UTF-8; las comillas, las barras y
    los saltos de línea pesan dos), año de seis caracteres (`-32768`), la tradición y la procedencia más largas, una de las fuentes que
    el servidor emite (`CAMPO_ID_EXTERNO`: son las únicas que el alta puede procesar) y una `clave` de grupo de 1000
    controles de seis bytes. Sale de `crear_token_candidata`, es decir, de la serialización, la codificación y la
    firma reales. `clave` es el contexto del token; por defecto, el peor caso de un grupo (1000 controles de seis bytes);
    `CLAVE_SIN_GRUPO` da el máximo de una candidata sin grupo."""
    clave = CARACTER_MAS_PESADO_DE_UNA_CLAVE * MAX_CLAVE_GRUPO if clave is None else clave
    ch = "\U0001F600"
    fuente = max((m.value for m in CAMPO_ID_EXTERNO), key=len)
    tradicion = max((t.value for t in ComicTradition), key=len)
    procedencia = max((p.value for p in ProcedenciaTradicion), key=len)
    c = CandidataFirmada(fuente, ch * MAX_ID_EXTERNO, ch * MAX_TITULO, ANIO_MIN_FIRMABLE, tradicion,
                         ch * MAX_DESCRIPCION, ch * MAX_COVER_URL, procedencia, MAX_TOTAL_FIRMABLE)
    return len(crear_token_candidata(clave, c, "x" * 32, ahora=EPOCA_DEL_PEOR_CASO))


def _longitud_peor_caso_del_token_de_alta(clave: str | None = None) -> int:
    """Idem para el alta. El mayor es el que CREA y firma `MAX_PARECIDAS_FIRMADAS` series vistas; el que reutiliza
    lleva `serie_id` y `criterio` pero ninguna vista. Se calculan los dos y se toma el mayor. `clave`, como en la
    candidata."""
    clave = CARACTER_MAS_PESADO_DE_UNA_CLAVE * MAX_CLAVE_GRUPO if clave is None else clave
    ch = "\U0001F600"
    ident = "00000000-0000-4000-8000-000000000000"
    fuente = max((m.value for m in CAMPO_ID_EXTERNO), key=len)
    tradicion = max((t.value for t in ComicTradition), key=len)
    comunes = dict(clave=clave, origen="descubrir", fuente=fuente,
                   id_externo=ch * MAX_ID_EXTERNO, titulo=ch * MAX_TITULO, anio=ANIO_MIN_FIRMABLE, tradicion=tradicion,
                   descripcion=ch * MAX_DESCRIPCION, cover_url=ch * MAX_COVER_URL, operacion=ident,
                   total=MAX_TOTAL_FIRMABLE)
    vistas = tuple(f"{i:08d}-0000-4000-8000-000000000000" for i in range(MAX_PARECIDAS_FIRMADAS))
    crea = AltaFirmada(modo="crear", serie_id=None, vistas=vistas, **comunes)
    reutiliza = AltaFirmada(modo="reutilizar", criterio="identificador", serie_id=ident, vistas=(), **comunes)
    return max(len(crear_token_alta(a, "x" * 32, ahora=EPOCA_DEL_PEOR_CASO)) for a in (crea, reutiliza))


#: Los límites del cuerpo de `POST /api/revision/serie/previsualizar` (campo `candidata`) y de `POST
#: /api/revision/serie` (campo `token`): acotados e IGUALES al peor caso emitible, no un número redondo.
MAX_TOKEN_CANDIDATA = _longitud_peor_caso_del_token_de_candidata()
MAX_TOKEN_ALTA = _longitud_peor_caso_del_token_de_alta()

#: Lo mismo SIN grupo (I1 de #114): el contexto es `CLAVE_SIN_GRUPO` y no una ruta de hasta 1000 controles, así que el
#: máximo es menor. Se calcula con las mismas funciones reales, no se deduce restando. Ninguna ruta los usa todavía como
#: límite del cuerpo: un token sin grupo cabe siempre en los límites de arriba (una prueba lo exige), así que los
#: puntos de entrada que ya existen lo aceptan.
MAX_TOKEN_CANDIDATA_SIN_GRUPO = _longitud_peor_caso_del_token_de_candidata(CLAVE_SIN_GRUPO)
MAX_TOKEN_ALTA_SIN_GRUPO = _longitud_peor_caso_del_token_de_alta(CLAVE_SIN_GRUPO)


def _longitud_peor_caso_del_token_de_desvinculacion() -> int:
    """Cota de la longitud de un token `desvincular` válido: todos los campos son de tamaño fijo (UUID canónicos y una huella
    de 64 hexadecimales), así que sale de la serialización, la codificación y la firma reales con la época más larga."""
    ident = "00000000-0000-4000-8000-000000000000"
    return len(crear_token_desvinculacion(DesvinculacionFirmada(ident, ident, ident, ident, "f" * 64, ident), "x" * 32,
                                          ahora=EPOCA_DEL_PEOR_CASO))


#: El límite del cuerpo de `POST /api/revision/desvinculacion`: acotado e IGUAL al peor caso emitible.
MAX_TOKEN_DESVINCULACION = _longitud_peor_caso_del_token_de_desvinculacion()


# ── Token de devolver un lote de vínculos a «Por revisar» (BL-VINC2) ─────────────────────────────

PROPOSITO_DESVINCULAR_LOTE = "desvincular_lote"
VERSION_TOKEN_LOTE = 1
#: Tope de archivos de una confirmación (R8 de BL-VINC2): el token los lleva, así que su tamaño queda acotado.
MAX_ARCHIVOS_LOTE = 200


@dataclass(frozen=True)
class LoteFirmado:
    """Lo que la persona vio al pedir devolver UN lote a «Por revisar». El contexto firmado es el `serie_id` (un token de
    una serie no sirve en otra). `archivos` son los elegibles de la vista previa y `digest` el SHA-256 de su estado
    (vínculo, huella y procedencia de cada uno): la confirmación lo vuelve a calcular con las filas ya bloqueadas."""
    serie_id: str
    archivos: tuple[str, ...]
    digest: str
    operacion: str
    caduca: int = 0


def crear_token_lote(d: LoteFirmado, secret: str, *, ahora: float | None = None) -> str:
    return crear_token(PROPOSITO_DESVINCULAR_LOTE, d.serie_id, {
        "version": VERSION_TOKEN_LOTE, "archivos": list(d.archivos), "digest": d.digest, "operacion": d.operacion,
    }, secret, ahora=ahora)


def verificar_token_lote(token: str, secret: str, *, ahora: float | None = None,
                         ignorar_caducidad: bool = False) -> LoteFirmado | None:
    """El lote firmado, o `None`. Firma, propósito (`desvincular_lote`: no sirve para desvincular un archivo ni para vincular),
    contexto (el `serie_id`, leído del propio token porque la confirmación recibe solo el token) y caducidad; además el
    ESQUEMA: UUID canónicos, `digest` de 64 hexadecimales, `version` 1 y entre 1 y `MAX_ARCHIVOS_LOTE` archivos sin repetir."""
    serie_id = _contexto_del_token(token, secret)
    if serie_id is None or not _uuid_texto(serie_id):
        return None
    verificado = _verificar(token, PROPOSITO_DESVINCULAR_LOTE, serie_id, secret, ahora=ahora,
                            ignorar_caducidad=ignorar_caducidad)
    if verificado is None:
        return None
    d, caduca = verificado
    version = d.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version != VERSION_TOKEN_LOTE:
        return None
    if not _uuid_texto(d.get("operacion")) or not _hex64(d.get("digest")):
        return None
    archivos = d.get("archivos")
    if not isinstance(archivos, list) or not 1 <= len(archivos) <= MAX_ARCHIVOS_LOTE:
        return None
    if not all(_uuid_texto(a) for a in archivos) or len(set(archivos)) != len(archivos):
        return None
    return LoteFirmado(serie_id, tuple(archivos), d["digest"], d["operacion"], caduca)


def _longitud_peor_caso_del_token_de_lote() -> int:
    """Cota de la longitud de un token de lote válido: `MAX_ARCHIVOS_LOTE` UUID canónicos, una huella de 64 hexadecimales y
    la época más larga; sale de la serialización, la codificación y la firma reales."""
    ident = "00000000-0000-4000-8000-000000000000"
    archivos = tuple(f"{i:08d}-0000-4000-8000-000000000000" for i in range(MAX_ARCHIVOS_LOTE))
    return len(crear_token_lote(LoteFirmado(ident, archivos, "f" * 64, ident), "x" * 32, ahora=EPOCA_DEL_PEOR_CASO))


#: El límite del cuerpo de la confirmación de un lote: acotado e IGUAL al peor caso emitible.
MAX_TOKEN_LOTE = _longitud_peor_caso_del_token_de_lote()


# ── Token de retirar una serie de la biblioteca (BL-SER1, #303) ──────────────────────────────────

VERSION_TOKEN_RETIRAR = 1


@dataclass(frozen=True)
class RetiradaFirmada:
    """Lo que la persona vio al pedir retirar UNA serie. El contexto firmado es el `series_id` (un token de una serie no
    sirve en otra). `huella` es el SHA-256 del estado versionado que mostró la vista previa (serie, alias, números,
    archivos vinculados, deseados y bloqueos): NO se firman las listas — el token queda de tamaño fijo y la confirmación
    vuelve a calcular la huella con las filas ya bloqueadas."""
    series_id: str
    huella: str
    operacion: str
    caduca: int = 0


def crear_token_retirada(d: RetiradaFirmada, secret: str, *, ahora: float | None = None) -> str:
    return crear_token(PROPOSITO_RETIRAR, d.series_id, {
        "version": VERSION_TOKEN_RETIRAR, "serie_id": d.series_id, "huella": d.huella, "operacion": d.operacion,
    }, secret, ahora=ahora)


def verificar_token_retirada(token: str, secret: str, *, ahora: float | None = None,
                             ignorar_caducidad: bool = False) -> RetiradaFirmada | None:
    """La retirada firmada, o `None`. Firma, propósito (`retirar_serie`: no sirve para vincular, dar de alta ni
    desvincular), contexto (el `series_id`, leído del propio token porque la confirmación recibe solo el token) y
    caducidad; además el ESQUEMA: UUID canónicos, `huella` de 64 hexadecimales y `version` 1."""
    series_id = _contexto_del_token(token, secret)
    if series_id is None or not _uuid_texto(series_id):
        return None
    verificado = _verificar(token, PROPOSITO_RETIRAR, series_id, secret, ahora=ahora, ignorar_caducidad=ignorar_caducidad)
    if verificado is None:
        return None
    d, caduca = verificado
    version = d.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version != VERSION_TOKEN_RETIRAR:
        return None
    if not _uuid_texto(d.get("serie_id")) or not _uuid_texto(d.get("operacion")):
        return None
    if d["serie_id"] != series_id:
        return None
    if not _hex64(d.get("huella")):
        return None
    return RetiradaFirmada(d["serie_id"], d["huella"], d["operacion"], caduca)


def _longitud_peor_caso_del_token_de_retirada() -> int:
    """Cota de la longitud de un token `retirar_serie` válido: como el de desvinculación, todos los campos son de tamaño
    fijo (UUID canónicos y una huella de 64 hexadecimales), así que sale de la serialización, la codificación y la firma
    reales con la época más larga."""
    ident = "00000000-0000-4000-8000-000000000000"
    return len(crear_token_retirada(RetiradaFirmada(ident, "f" * 64, ident), "x" * 32, ahora=EPOCA_DEL_PEOR_CASO))


#: El límite del campo `token` de `POST /api/series/{id}/retirada` y de su formulario en la UI: acotado e IGUAL al peor
#: caso emitible.
MAX_TOKEN_RETIRADA = _longitud_peor_caso_del_token_de_retirada()


# ── Token de propuesta de asociación (#129 PR-S1) ───────────────────────────────────────────────

VERSION_TOKEN_ASOCIAR = 1
MAX_SITIO_URL = MAX_COVER_URL
ANIO_MIN_ASOCIACION, ANIO_MAX_ASOCIACION = ANIO_MIN_FIRMABLE, ANIO_MAX_FIRMABLE
MAX_ID_ASOCIACION = MAX_ID_EXTERNO


def id_canonico(fuente: str, id_externo: object) -> str | None:
    """Id canónico de una fuente (H17): entero positivo ASCII o slug de Tebeosfera acotado.

    Un id no canónico no se firma en A y B lo rechazará: `+1`, ` 1`, `001`, Unicode, 0,
    >2^63-1 o slug con `/`/`?`/`#`/controles no valen.
    """
    if isinstance(id_externo, bool):
        return None
    texto = str(id_externo) if id_externo is not None else ""
    if not texto:
        return None
    try:
        campo = CAMPO_ID_EXTERNO[MetadataSource(fuente)]
    except (ValueError, KeyError):
        return None
    if campo not in CAMPOS_ID_DE_TEXTO:
        if not re.fullmatch(r"[1-9][0-9]{0,18}", texto):
            return None
        numero = int(texto)
        if numero > 2**63 - 1:
            return None
        return str(numero)
    if len(texto) > MAX_ID_ASOCIACION or not texto_firmable(texto):
        return None
    if any(c.isspace() or c in "/?#" for c in texto):
        return None
    return texto


def normalizar_sitio_asociacion(url: object) -> str | None:
    """URL de ficha firmable: http(s), host, sin credenciales y <= MAX_SITIO_URL.

    Lo inválido o demasiado largo se omite (se firma `None`), nunca se trunca ni se firma para
    que el verificador lo rechace después.
    """
    if not isinstance(url, str) or not url or len(url) > MAX_SITIO_URL or not texto_firmable(url):
        return None
    try:
        from urllib.parse import urlsplit
        parte = urlsplit(url)
    except (ValueError, UnicodeError):
        return None
    if (parte.scheme not in ("http", "https") or not parte.hostname
            or parte.username or parte.password):
        return None
    return url


def normalizar_candidata_asociacion(*, fuente: str, id_externo: object, titulo: object,
                                    anio: object, sitio_url: object) -> dict | None:
    """Datos de una candidata que A puede firmar (H6/H17), o `None` si no es firmable.

    Valida ANTES de firmar: id canónico, título no vacío y acotado, año firmable y URL segura.
    La URL inválida/larga se normaliza a `None`; el resto de datos no válidos no producen token.
    Ningún texto con sustitutos Unicode llega a `json.dumps(...).encode()` (evita un 500).
    """
    canonico = id_canonico(fuente, id_externo)
    if canonico is None:
        return None
    if (not isinstance(titulo, str) or not titulo or len(titulo) > MAX_TITULO
            or not texto_firmable(titulo)):
        return None
    if not _anio_firmable(anio):
        return None
    return {"id_externo": canonico, "titulo": titulo, "anio": anio,
            "sitio_url": normalizar_sitio_asociacion(sitio_url)}


@dataclass(frozen=True)
class AsociacionFirmada:
    """Lo que A vio y la persona puede previsualizar. El contexto firmado es el `series_id`.

    `entidad` y `kind` van DENTRO del token y de la huella (H1): B rechaza cualquier cosa que no
    sea una serie/colección. `caduca` es el `exp` ya verificado.
    """
    version: int
    entidad: str
    kind: str | None
    fuente: str
    id_externo: str
    titulo: str
    anio: int | None
    sitio_url: str | None
    huella: str
    operacion: str
    serie_id: str
    caduca: int = 0


def crear_token_asociacion(d: AsociacionFirmada, secret: str, *,
                           ahora: float | None = None) -> str:
    normal = normalizar_candidata_asociacion(
        fuente=d.fuente, id_externo=d.id_externo, titulo=d.titulo, anio=d.anio,
        sitio_url=d.sitio_url)
    if normal is None:
        raise ValueError("La candidata no se puede firmar: id, título o año inválidos.")
    return crear_token(PROPOSITO_ASOCIAR, d.serie_id, {
        "version": d.version, "entidad": d.entidad, "kind": d.kind, "fuente": d.fuente,
        "id_externo": normal["id_externo"], "titulo": normal["titulo"], "anio": normal["anio"],
        "sitio_url": normal["sitio_url"], "huella": d.huella, "operacion": d.operacion,
        "serie_id": d.serie_id,
    }, secret, ahora=ahora)


def verificar_token_asociacion(token: str, secret: str, *, ahora: float | None = None,
                               ignorar_caducidad: bool = False) -> AsociacionFirmada | None:
    """Token de asociación válido, o `None`. Firma, propósito, contexto y esquema estricto."""
    serie_id = _contexto_del_token(token, secret)
    if serie_id is None or not _uuid_texto(serie_id):
        return None
    verificado = _verificar(token, PROPOSITO_ASOCIAR, serie_id, secret, ahora=ahora,
                            ignorar_caducidad=ignorar_caducidad)
    if verificado is None:
        return None
    d, caduca = verificado
    if d.get("version") != VERSION_TOKEN_ASOCIAR or isinstance(d.get("version"), bool):
        return None
    if d.get("entidad") != "serie":
        return None
    if d.get("kind") not in (None, "collection", "saga"):
        return None
    fuente = d.get("fuente")
    if not isinstance(fuente, str) or fuente not in {f.value for f in MetadataSource}:
        return None
    normal = normalizar_candidata_asociacion(
        fuente=fuente, id_externo=d.get("id_externo"), titulo=d.get("titulo"),
        anio=d.get("anio"), sitio_url=d.get("sitio_url"))
    if normal is None or normal["id_externo"] != d.get("id_externo"):
        return None
    titulo = normal["titulo"]
    anio = normal["anio"]
    sitio = normal["sitio_url"]
    if not _hex64(d.get("huella")) or not _uuid_texto(d.get("operacion")):
        return None
    if d.get("serie_id") != serie_id:
        return None
    return AsociacionFirmada(1, "serie", d.get("kind"), fuente, normal["id_externo"], titulo,
                             anio, sitio, d["huella"], d["operacion"], serie_id, caduca)


def _longitud_peor_caso_token_asociacion() -> int:
    """Peor token REAL: slug/título/URL con caracteres de 4 bytes y la URL válida más larga."""
    ident = "00000000-0000-4000-8000-000000000000"
    ch = "\U0001F600"  # 4 bytes UTF-8; ensure_ascii=False no lo escapa
    prefijo = "http://e.co/"
    url = prefijo + ch * (MAX_SITIO_URL - len(prefijo))
    caso = AsociacionFirmada(
        version=1, entidad="serie", kind="collection", fuente="tebeosfera",
        id_externo=ch * MAX_ID_ASOCIACION, titulo=ch * MAX_TITULO,
        anio=ANIO_MAX_ASOCIACION, sitio_url=url,
        huella="f" * 64, operacion=ident, serie_id=ident)
    return len(crear_token_asociacion(caso, "x" * 32, ahora=EPOCA_DEL_PEOR_CASO))


#: Cota exacta del campo `token` de previsualizar/asociar (#129 PR-S1, H6).
MAX_TOKEN_ASOCIACION = _longitud_peor_caso_token_asociacion()


# ── Token de «Mantener lo mío» (BL-R4, #233) ─────────────────────────────────────────────────────

VERSION_TOKEN_MANTENER = 1


@dataclass(frozen=True)
class MantenerFirmada:
    """Lo que la persona vio al abrir la confirmación de «Mantener lo mío». El contexto firmado es el
    `file_id` (un token de un archivo no sirve en otro). La relación vista se firma con su `issue_id`,
    `serie_id` y la operación del `metadata.vinculo` (o `SIN_PROCEDENCIA`), de modo que un cambio de
    vínculo desde que se abrió la ficha invalida la confirmación. La `clave` es la huella estable de
    ESA propuesta; el `operacion` UUID da idempotencia y comprobante."""
    file_id: str
    clave: str
    issue_id: str
    serie_id: str
    vinculo_operacion: str
    operacion: str
    caduca: int = 0


def crear_token_mantener(m: MantenerFirmada, secret: str, *, ahora: float | None = None) -> str:
    return crear_token(PROPOSITO_MANTENER, m.file_id, {
        "version": VERSION_TOKEN_MANTENER, "clave": m.clave, "issue_id": m.issue_id,
        "serie_id": m.serie_id, "vinculo_operacion": m.vinculo_operacion, "operacion": m.operacion,
    }, secret, ahora=ahora)


def verificar_token_mantener(token: str, secret: str, *, ahora: float | None = None,
                             ignorar_caducidad: bool = False) -> MantenerFirmada | None:
    """La confirmación firmada, o `None`. Firma, propósito (`mantener_lo_mio`: no sirve para vincular,
    dar de alta, desvincular ni retirar), contexto (el `file_id`, leído del propio token porque la
    confirmación recibe solo el token), caducidad y ESQUEMA: UUID canónicos, `clave` de 64
    hexadecimales y `version` 1."""
    file_id = _contexto_del_token(token, secret)
    if file_id is None or not _uuid_texto(file_id):
        return None
    verificado = _verificar(token, PROPOSITO_MANTENER, file_id, secret, ahora=ahora,
                            ignorar_caducidad=ignorar_caducidad)
    if verificado is None:
        return None
    d, caduca = verificado
    version = d.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version != VERSION_TOKEN_MANTENER:
        return None
    if not _hex64(d.get("clave")):
        return None
    if not all(_uuid_texto(d.get(k)) for k in ("issue_id", "serie_id", "vinculo_operacion", "operacion")):
        return None
    return MantenerFirmada(file_id, d["clave"], d["issue_id"], d["serie_id"], d["vinculo_operacion"],
                          d["operacion"], caduca)


def _longitud_peor_caso_del_token_de_mantener() -> int:
    """Cota de la longitud de un token `mantener_lo_mio` válido: todos los campos son de tamaño fijo
    (UUID canónicos y una clave de 64 hexadecimales), así que sale de la serialización, la codificación
    y la firma reales con la época más larga."""
    ident = "00000000-0000-4000-8000-000000000000"
    return len(crear_token_mantener(MantenerFirmada(ident, "f" * 64, ident, ident, ident, ident), "x" * 32,
                                    ahora=EPOCA_DEL_PEOR_CASO))


#: El límite del campo `token` de la confirmación de «Mantener lo mío»: acotado e IGUAL al peor caso emitible.
MAX_TOKEN_MANTENER = _longitud_peor_caso_del_token_de_mantener()

# ── Token de retirar una asociación de fuente (#129 C) ──────────────────────────────────────────

PROPOSITO_RETIRAR_ASOCIACION = "retirar_asociacion"
VERSION_TOKEN_RETIRAR_ASOCIACION = 1


@dataclass(frozen=True)
class RetirarAsociacionFirmada:
    version: int
    entidad: str
    fuente: str
    id_externo: str
    huella: str
    operacion: str
    serie_id: str
    caduca: int = 0


def crear_token_retirar_asociacion(d: RetirarAsociacionFirmada, secret: str, *,
                                   ahora: float | None = None) -> str:
    if d.entidad != "serie" or d.fuente not in {f.value for f in MetadataSource}:
        raise ValueError("La asociación no se puede firmar: entidad o fuente inválida.")
    canonico = id_canonico(d.fuente, d.id_externo)
    if canonico is None or canonico != d.id_externo or not _hex64(d.huella):
        raise ValueError("La asociación no se puede firmar: id o huella inválida.")
    return crear_token(PROPOSITO_RETIRAR_ASOCIACION, d.serie_id, {
        "version": d.version, "entidad": d.entidad, "fuente": d.fuente,
        "id_externo": canonico, "huella": d.huella, "operacion": d.operacion,
        "serie_id": d.serie_id,
    }, secret, ahora=ahora)


def verificar_token_retirar_asociacion(
        token: str, secret: str, *, ahora: float | None = None,
        ignorar_caducidad: bool = False) -> RetirarAsociacionFirmada | None:
    serie_id = _contexto_del_token(token, secret)
    if serie_id is None or not _uuid_texto(serie_id):
        return None
    verificado = _verificar(token, PROPOSITO_RETIRAR_ASOCIACION, serie_id, secret,
                            ahora=ahora, ignorar_caducidad=ignorar_caducidad)
    if verificado is None:
        return None
    d, caduca = verificado
    if d.get("version") != VERSION_TOKEN_RETIRAR_ASOCIACION or isinstance(d.get("version"), bool):
        return None
    if d.get("entidad") != "serie" or d.get("serie_id") != serie_id:
        return None
    fuente = d.get("fuente")
    if not isinstance(fuente, str) or fuente not in {f.value for f in MetadataSource}:
        return None
    id_externo = d.get("id_externo")
    if id_canonico(fuente, id_externo) != id_externo:
        return None
    if not _hex64(d.get("huella")) or not _uuid_texto(d.get("operacion")):
        return None
    return RetirarAsociacionFirmada(1, "serie", fuente, id_externo, d["huella"],
                                    d["operacion"], serie_id, caduca)


def _longitud_peor_caso_token_retirar_asociacion() -> int:
    ident = "00000000-0000-4000-8000-000000000000"
    ch = "\U0001F600"
    caso = RetirarAsociacionFirmada(
        version=1, entidad="serie", fuente="tebeosfera",
        id_externo=ch * MAX_ID_ASOCIACION, huella="f" * 64, operacion=ident,
        serie_id=ident)
    return len(crear_token_retirar_asociacion(caso, "x" * 32, ahora=EPOCA_DEL_PEOR_CASO))


MAX_TOKEN_RETIRAR_ASOCIACION = _longitud_peor_caso_token_retirar_asociacion()


# ── Token de conversión CBR→CBZ (#478, BL-CNV1) ─────────────────────────────────────────────────

PROPOSITO_CONVERTIR = "convertir_cbr"
VERSION_TOKEN_CONVERSION = 1


@dataclass(frozen=True)
class ConversionFirmada:
    """Lo que la persona vio en la vista previa de una conversión (o de su deshacer).

    El contexto es el `file_id`; la ruta/stat/hash y el método se firman para detectar cambios entre
    la vista previa y la confirmación. `accion` distingue convertir de deshacer.
    """
    file_id: str
    operacion: str
    ruta: str
    tamano: int
    mtime_ns: int
    sha256: str
    metodo: str
    accion: str
    caduca: int = 0


def crear_token_conversion(d: ConversionFirmada, secret: str, *, ahora: float | None = None) -> str:
    return crear_token(PROPOSITO_CONVERTIR, d.file_id, {
        "version": VERSION_TOKEN_CONVERSION, "file_id": d.file_id, "operacion": d.operacion,
        "ruta": d.ruta, "tamano": d.tamano, "mtime_ns": d.mtime_ns, "sha256": d.sha256,
        "metodo": d.metodo, "accion": d.accion,
    }, secret, ahora=ahora)


def verificar_token_conversion(token: str, secret: str, *, ahora: float | None = None,
                               ignorar_caducidad: bool = False) -> ConversionFirmada | None:
    file_id = _contexto_del_token(token, secret)
    if file_id is None or not _uuid_texto(file_id):
        return None
    verificado = _verificar(token, PROPOSITO_CONVERTIR, file_id, secret, ahora=ahora,
                            ignorar_caducidad=ignorar_caducidad)
    if verificado is None:
        return None
    d, caduca = verificado
    if d.get("version") != VERSION_TOKEN_CONVERSION or isinstance(d.get("version"), bool):
        return None
    if not all(_uuid_texto(d.get(k)) for k in ("file_id", "operacion")):
        return None
    if d.get("file_id") != file_id or d.get("accion") not in ("convertir", "deshacer"):
        return None
    if d.get("metodo") not in ("recomprimir", "renombrar_zip"):
        return None
    if not isinstance(d.get("ruta"), str) or not d["ruta"] or len(d["ruta"]) > 1000:
        return None
    for campo in ("tamano", "mtime_ns"):
        if not isinstance(d.get(campo), int) or isinstance(d.get(campo), bool) or d[campo] < 0:
            return None
    if not _hex64(d.get("sha256")):
        return None
    return ConversionFirmada(file_id, d["operacion"], d["ruta"], d["tamano"], d["mtime_ns"],
                             d["sha256"], d["metodo"], d["accion"], caduca)


#: Cota holgada: ruta de 1000 + hashes/UUIDs y la firma; el formulario la usa como máximo.
MAX_TOKEN_CONVERSION = 4096


# ── BL-DUP1 (#264): token de apartar/deshacer duplicados ─────────────────────────────────────

MAX_GRUPOS_APARTAR = 20
VERSION_TOKEN_APARTAR = 1


@dataclass(frozen=True)
class GrupoFirmado:
    """Un grupo idéntico firmado. No llevan rutas completas: solo su digest."""
    sha256: str
    rutas_digest: str
    keep_index: int
    n_rutas: int


@dataclass(frozen=True)
class ApartarFirmada:
    operacion: str
    accion: str
    grupos: tuple[GrupoFirmado, ...]
    caduca: int


def _hex_digest(valor: object) -> bool:
    return isinstance(valor, str) and re.fullmatch(r"[0-9a-f]{64}", valor) is not None


def crear_token_apartar(operacion: str | UUID, grupos: Sequence[GrupoFirmado], secret: str, *,
                        accion: str = "apartar", ahora: float | None = None) -> str:
    """Firma la intención de apartar (o deshacer) sin rutas completas."""
    if accion not in ("apartar", "deshacer"):
        raise ValueError("Acción de apartado desconocida")
    if not uuid_texto(str(operacion)):
        raise ValueError("Operación de apartado inválida")
    if len(grupos) > MAX_GRUPOS_APARTAR:
        raise ValueError("Demasiados grupos para una sola confirmación")
    datos = {
        "version": VERSION_TOKEN_APARTAR,
        "operacion": str(operacion),
        "accion": accion,
        "grupos": [
            {"sha256": g.sha256, "rutas_digest": g.rutas_digest,
             "keep_index": g.keep_index, "n_rutas": g.n_rutas}
            for g in grupos
        ],
    }
    return crear_token(PROPOSITO_APARTAR, CONTEXTO_APARTADOS, datos, secret, ahora=ahora)


def verificar_token_apartar(token: str, secret: str, *, ahora: float | None = None,
                            ignorar_caducidad: bool = False) -> ApartarFirmada | None:
    """Token válido de apartar/deshacer, o `None` si falta, manipuló o caducó."""
    verificado = _verificar(token, PROPOSITO_APARTAR, CONTEXTO_APARTADOS, secret,
                            ahora=ahora, ignorar_caducidad=ignorar_caducidad)
    if verificado is None:
        return None
    d, caduca = verificado
    if d.get("version") != VERSION_TOKEN_APARTAR or isinstance(d.get("version"), bool):
        return None
    if not uuid_texto(d.get("operacion")) or d.get("accion") not in ("apartar", "deshacer"):
        return None
    crudos = d.get("grupos")
    if not isinstance(crudos, list) or len(crudos) > MAX_GRUPOS_APARTAR:
        return None
    if d.get("accion") == "apartar" and not crudos:
        return None
    grupos = []
    for g in crudos:
        if not isinstance(g, dict):
            return None
        if not _hex_digest(g.get("sha256")) or not _hex_digest(g.get("rutas_digest")):
            return None
        keep, n = g.get("keep_index"), g.get("n_rutas")
        if not isinstance(keep, int) or isinstance(keep, bool) or not isinstance(n, int) or isinstance(n, bool):
            return None
        if n < 2 or not 0 <= keep < n:
            return None
        grupos.append(GrupoFirmado(g["sha256"], g["rutas_digest"], keep, n))
    return ApartarFirmada(d["operacion"], d["accion"], tuple(grupos), caduca)


#: Cota holgada para 20 grupos: 20 digests + UUID + firma; el formulario la usa como máximo.
MAX_TOKEN_APARTAR = 16_384


# ── BL-DUP2 (#265): enlazar copias idénticas con enlace duro ────────────────────────────────

PROPOSITO_ENLAZAR = "enlazar_duplicados"
CONTEXTO_ENLACES = "enlaces"
MAX_GRUPOS_ENLAZAR = MAX_GRUPOS_APARTAR
VERSION_TOKEN_ENLAZAR = 1


@dataclass(frozen=True)
class EnlaceFirmada:
    """Intención firmada de unir copias; mismas reglas de integridad que apartar."""
    operacion: str
    accion: str
    grupos: tuple[GrupoFirmado, ...]
    caduca: int


def crear_token_enlazar(operacion: str | UUID, grupos: Sequence[GrupoFirmado], secret: str, *,
                        accion: str = "enlazar", ahora: float | None = None) -> str:
    if accion not in ("enlazar", "deshacer"):
        raise ValueError("Acción de enlace desconocida")
    if not uuid_texto(str(operacion)):
        raise ValueError("Operación de enlace inválida")
    if len(grupos) > MAX_GRUPOS_ENLAZAR:
        raise ValueError("Demasiados grupos para una sola confirmación")
    return crear_token(PROPOSITO_ENLAZAR, CONTEXTO_ENLACES, {
        "version": VERSION_TOKEN_ENLAZAR,
        "operacion": str(operacion),
        "accion": accion,
        "grupos": [
            {"sha256": g.sha256, "rutas_digest": g.rutas_digest,
             "keep_index": g.keep_index, "n_rutas": g.n_rutas}
            for g in grupos
        ],
    }, secret, ahora=ahora)


def verificar_token_enlazar(token: str, secret: str, *, ahora: float | None = None,
                            ignorar_caducidad: bool = False) -> EnlaceFirmada | None:
    verificado = _verificar(token, PROPOSITO_ENLAZAR, CONTEXTO_ENLACES, secret,
                            ahora=ahora, ignorar_caducidad=ignorar_caducidad)
    if verificado is None:
        return None
    d, caduca = verificado
    if d.get("version") != VERSION_TOKEN_ENLAZAR or isinstance(d.get("version"), bool):
        return None
    if not uuid_texto(d.get("operacion")) or d.get("accion") not in ("enlazar", "deshacer"):
        return None
    crudos = d.get("grupos")
    if not isinstance(crudos, list) or len(crudos) > MAX_GRUPOS_ENLAZAR:
        return None
    if d.get("accion") == "enlazar" and not crudos:
        return None
    grupos = []
    for g in crudos:
        if not isinstance(g, dict):
            return None
        if not _hex_digest(g.get("sha256")) or not _hex_digest(g.get("rutas_digest")):
            return None
        keep, n = g.get("keep_index"), g.get("n_rutas")
        if not isinstance(keep, int) or isinstance(keep, bool) or not isinstance(n, int) or isinstance(n, bool):
            return None
        if n < 2 or not 0 <= keep < n:
            return None
        grupos.append(GrupoFirmado(g["sha256"], g["rutas_digest"], keep, n))
    return EnlaceFirmada(d["operacion"], d["accion"], tuple(grupos), caduca)


MAX_TOKEN_ENLAZAR = MAX_TOKEN_APARTAR


def uuid_texto(valor: object) -> bool:
    """UUID canónico en texto, sin importar mayúsculas ni guiones."""
    if not isinstance(valor, str):
        return False
    try:
        UUID(valor)
    except (ValueError, AttributeError, TypeError):
        return False
    return True
