# ruff: noqa: E501
"""Vista previa de la vinculación (rebanada 2c): qué pasaría si estos archivos se vincularan a esta serie, SIN hacerlo.

Contrato: `docs/design/rebanada-2-elegir-serie-y-vincular.md`, bloque C («Implementación 2c») y ADR 0007.
Vincular conserva el nombre y la ruta de cada archivo, así que aquí **no hay destino que calcular ni proponer**.

Qué hace: recibe el grupo, la serie elegida y las modificaciones EXPLÍCITAS de la persona (números editados y
archivos marcados), evalúa cada registro y devuelve, por archivo, su número, su edición, su ruta actual, las señales
de la rebanada 1 recalculadas contra ESA serie y su estado (con todos los motivos de bloqueo, no solo uno). Si hay
al menos un archivo marcado y ejecutable emite el token `vincular` con lo que se vio.

Qué NO hace: no escribe nada (ni `Issue`, ni `files`, ni alias), no lee el contenido de los archivos (solo `stat`:
metadatos), no calcula hashes, no usa la red, no consulta fuentes y **no marca nada por su cuenta**.

Orden de precedencia cuando un registro tiene varios impedimentos (el primero que se cumple es su `estado`; todos
van en `motivos`):
`ya_vinculado` > `en_curso` > `origen_no_encontrado` > `origen_no_verificable` > `requiere_numero` >
`numero_repetido_en_el_grupo` > `colision_de_edicion` > `numero_ya_existe`. Sin impedimentos: `con_conflicto_de_carpeta`
(se puede marcar, con las señales a la vista) o `se_vincularia`. Fuera de la página: `fuera_de_la_pagina`, sin evaluar.

Páginas: como mucho `LIMITE_ARCHIVOS` (100) archivos evaluados por petición, en orden determinista (nombre e id) y
con un **cursor** explícito (`cursor` / `siguiente`): se puede llegar a cualquier archivo del grupo aunque los de la
primera página estén bloqueados. La selección, los números editados y el token valen solo para los archivos de la página.

Números repetidos: la vista los identifica todos (`repetido_con`), pero **no bloquean por sí solos**: lo que no puede
haber es dos archivos MARCADOS y ejecutables con el mismo número. Marcar solo uno permite vincularlo y deja el otro
pendiente; nada elige, fusiona ni elimina una copia.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
import re
import stat as _stat
import zlib
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, PrivateAttr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.config import get_settings
from zascarr.core.carpetas import analizar_carpeta
from zascarr.core.numero_para_revisar import numero_para_revisar
from zascarr.core.volumen import volumen_explicito, volumen_para_la_guarda
from zascarr.models import (
    ASIGNACION_ESTADOS_VIVOS,
    EDITION_KIND_A_FORMAT,
    AsignacionOperacion,
    File,
    Imprint,
    Issue,
    IssueFormat,
    Publisher,
    Series,
)
from zascarr.services.descubrimiento_grupo import GrupoNoEncontradoError, SerieLocal
from zascarr.services.numeros_fuente import numero_entero
from zascarr.services.revision_carpetas import RevisionCarpetas, Senal, senales_contra_serie
from zascarr.services.series import lista_fiable, numeros_poseidos
from zascarr.services.tokens_revision import (
    MAX_NUMERO,
    NUMERO_FUERA_DE_LA_FUENTE,
    ArchivoFirmado,
    EleccionFirmada,
    VinculacionFirmada,
    clave_de_numero,
    crear_token_eleccion,
    crear_token_vinculacion,
    verificar_token_eleccion,
)
from zascarr.utils.naming import es_titulo_de_anual, parse_comic_filename

#: Hipótesis inicial conservadora (D8): no validada ni garantía de duración. Acota los `stat` y, en 2d, la transacción.
LIMITE_ARCHIVOS = 100

#: Longitud máxima, en caracteres, del cursor que acepta la petición (`cursor` en la API y en el asistente web). Lo que se
#: EMITE cabe siempre aquí por construcción (ver `_cursor_de`); no se sube el límite para acomodar cursores mayores.
LIMITE_CURSOR = 2000

#: Impedimentos, por orden de precedencia. Un registro con cualquiera de ellos NO se puede marcar.
BLOQUEOS = ("ya_vinculado", "en_curso", "es_pack", "es_especial",
            "origen_no_encontrado", "origen_no_verificable", "requiere_numero",
            "numero_repetido_en_el_grupo", "colision_de_edicion", "numero_ambiguo", "numero_ya_existe")
EstadoArchivo = Literal["ya_vinculado", "en_curso", "es_pack", "es_especial",
                        "origen_no_encontrado", "origen_no_verificable",
                        "requiere_numero", "numero_repetido_en_el_grupo", "colision_de_edicion",
                        "numero_ambiguo", "numero_ya_existe", "con_conflicto_de_carpeta", "se_vincularia", "fuera_de_la_pagina"]
#: Prefijo de orden de lectura del coleccionista («047.- »). No es el número.
_PREFIJO_ORDEN_LECTURA = re.compile(r"^\s*(\d{1,3})[a-zA-Z]?\.?\s*-\s*")
Causa = Literal["permiso", "error_de_lectura", "biblioteca_no_accesible", "no_es_un_archivo", "fecha_anterior_a_1970"]

TEXTOS: dict[str, str] = {
    "ya_vinculado": "Ya está vinculado a una serie.",
    "en_curso": "Tiene una asignación en curso: espera a que termine.",
    "origen_no_encontrado": "Registro pendiente de verificar: en la ruta registrada no hay ningún archivo.",
    "requiere_numero": "Falta el número: escríbelo para poder vincularlo.",
    "es_pack": "Es un pack de varios números: no se puede vincular como una sola grapa. Queda en Pendientes.",
    "es_especial": "Es una publicación especial sin número de grapa: no se vincula por el masivo. Queda en Pendientes para el flujo de especial.",
    "con_conflicto_de_carpeta": "Se puede vincular, pero hay señales que lo contradicen: revísalas antes de marcarlo.",
    "se_vincularia": "Se vincularía en su sitio: conservará su nombre y su carpeta.",
    "numero_repetido_en_el_grupo": "Otro archivo marcado tiene el mismo número: marca solo uno de los dos.",
    "numero_ambiguo": "La serie tiene más de un número así (volúmenes distintos): no se elige uno por ti.",
    "fuera_de_la_pagina": f"Este archivo no está en esta página (máximo {LIMITE_ARCHIVOS} por página): "
                          "ábrela con su cursor para poder marcarlo.",
}
#: BL-INT9 (R12 y R13). Hablan de la lista, no de la edición: que un número no figure no demuestra que no exista.
NUMERO_EN_LA_LISTA = "El número figura en la lista de Comic Vine de esta serie."
NUMERO_FUERA_DE_LA_LISTA = "El número no figura en la lista de Comic Vine. Comprueba la edición y la numeración."
#: El número que sale del NOMBRE no cumple la regla del número (como mucho `MAX_NUMERO` caracteres, sin saltos de línea):
#: se trata como ausente, no se trunca ni se firma. No se enseña entero (puede ser larguísimo).
TEXTO_NUMERO_DEL_NOMBRE_NO_VALIDO = (
    f"El número que sale del nombre tiene más de {MAX_NUMERO} caracteres o no es válido, así que no se puede usar: "
    "escríbelo para poder vincularlo.")
#: «No se pudo verificar» NO afirma que el archivo haya desaparecido: solo que la comprobación falló.
TEXTOS_NO_VERIFICABLE: dict[str, str] = {
    "permiso": "No se pudo comprobar el archivo: no hay permiso para leer su carpeta. No significa que haya desaparecido.",
    "error_de_lectura": "No se pudo comprobar el archivo por un error de lectura del disco. No significa que haya desaparecido.",
    "biblioteca_no_accesible": "No se pudo comprobar el archivo: la carpeta de la biblioteca no está disponible (¿disco desmontado?). No significa que haya desaparecido.",
    "no_es_un_archivo": "La ruta registrada existe pero no es un archivo: no se puede vincular.",
    # No enseña la fecha: solo que es anterior a 1970 (el token no admite fechas negativas, #142).
    "fecha_anterior_a_1970": "La fecha de modificación del archivo es anterior a 1970 y no se puede comprobar. No significa que haya "
                             "desaparecido: actualiza su fecha (por ejemplo, volviendo a copiarlo) y repite la vista previa.",
}


class SerieElegidaNoExisteError(LookupError):
    """La serie elegida no existe (se borró, o el identificador es de otra instalación)."""


class ArchivoAjenoError(ValueError):
    """Se pidió modificar o marcar un archivo que no es de este grupo (ni está ya vinculado)."""

    def __init__(self, cuantos: int):
        super().__init__(f"{cuantos} archivo(s) no pertenecen a este grupo")
        self.cuantos = cuantos


class CursorNoValidoError(ValueError):
    """El cursor de página no se puede interpretar."""


class NumeroNoValidoError(ValueError):
    """Un número editado no cabe en `Issue.issue_number` o no es un texto razonable."""


# ── Contrato de salida ───────────────────────────────────────────────────────────────────────────

class FormatoNoValidoError(ValueError):
    """BL-ASIS1: el formato pedido para la revisión no es un `IssueFormat`."""


def formato_elegido(valor: str | None) -> str | None:
    """BL-ASIS1: el formato que la persona eligió para toda la revisión. `None` o vacío: manda el nombre de cada
    archivo."""
    if not valor:
        return None
    try:
        return IssueFormat(valor).value
    except ValueError:
        raise FormatoNoValidoError("Ese formato no es válido: elige uno de la lista.") from None


class CandidataPublicacion(BaseModel):
    """H1 (#183): una publicación local con la que se puede identificar el archivo."""
    candidate_id: str
    issue_id: str
    series_id: str
    serie_titulo: str
    serie_anio: int | None
    numero: str
    formato: str
    volumen: int | None
    editorial: str | None
    sello: str | None
    tradicion: str
    source: str | None
    external_id: str | None
    url_ficha: str | None
    con_archivos: int
    snapshot: str
    elegible: bool
    motivo: str | None = None
    nivel_editorial: str = "numero"


class OcupanteDelNumero(BaseModel):
    """UXA-12 (#1129): qué hay ya en el número que un archivo quiere ocupar (solo lectura)."""
    issue_id: str
    #: Nombres de los archivos ya vinculados a ese número (los primeros; el resto se cuenta).
    nombres: list[str]
    total: int


class ArchivoVinculacion(BaseModel):
    id: str
    nombre: str
    #: Relativa a la biblioteca; absoluta (y `fuera_de_la_biblioteca`) si el registro apunta fuera de ella.
    ruta_actual: str
    fuera_de_la_biblioteca: bool
    formato: str | None
    numero: str | None
    numero_del_nombre: str | None
    #: `recuperado` (BL-INT7b-4): se enseña y se puede marcar a mano, pero nunca se preselecciona.
    numero_origen: Literal["nombre", "recuperado", "persona", "ninguno"]
    estado: EstadoArchivo
    #: TODOS los impedimentos, por orden de precedencia (el primero es `estado`).
    motivos: list[str]
    texto: str
    causa: Causa | None
    marcado: bool
    marcable: bool
    incluido_en_token: bool
    #: Existe en la serie un `Issue` con ese número y edición (sin archivo): se reutilizaría, no es un impedimento.
    issue_existente: bool
    #: Ids de los OTROS archivos de esta página con el mismo número (sin distinguir mayúsculas). Informativo: no
    #: bloquea mientras no se marquen dos a la vez.
    repetido_con: list[str]
    conflictos: list[Senal]
    #: H1: candidatas locales cuando el estado es `numero_ambiguo`; vacío en el resto.
    candidatas: list[CandidataPublicacion] = []
    #: H1: elección vigente guardada en `File.metadata_`, si la hay y sigue siendo válida.
    eleccion: dict | None = None
    #: H1: token firmado para elegir entre las candidatas de este archivo (no se muestra).
    token_eleccion: str | None = None
    #: H2: publicación que el token de vinculación debe consumir.
    issue_id_elegida: str | None = None
    #: BL-INT9 (R12 y R13): si el número figura en la lista de Comic Vine de la serie; `None`, si no se puede decir.
    aviso_de_la_fuente: str | None = None
    #: UXA-12 (#1129): con `numero_ya_existe` o `colision_de_edicion`, el número ocupado y sus archivos.
    ocupante: OcupanteDelNumero | None = None


class PaginaOut(BaseModel):
    """Posición de esta vista en el grupo (orden por nombre e id). `siguiente` es el cursor de la página posterior."""
    maximo: int
    en_el_grupo: int
    tratados: int
    desde: int
    hasta: int
    cursor: str | None
    siguiente: str | None
    hay_mas: bool
    texto: str | None


class TotalesVinculacion(BaseModel):
    marcados: int
    a_vincular: int
    marcados_bloqueados: int
    sin_marcar: int
    numeros_repetidos: int
    por_estado: dict[str, int]


@dataclass(frozen=True)
class TituloDelGrupo:
    """BL-INT12 R2: el título que comparten los archivos y lo que hace falta para marcarlos de una vez."""
    titulo: str
    #: Falso si los nombres dicen otro título que la serie: la pantalla lo avisa antes de marcar (R7).
    es_el_de_la_serie: bool
    archivos: frozenset[str]
    #: Volumen que declara cada archivo de la página, si declara alguno (el del matcher, BL-MATCH1).
    volumenes: dict[str, int]
    volumen_de_la_serie: int | None

    def otro_volumen(self, fid: str) -> bool:
        return (self.volumen_de_la_serie is not None
                and self.volumenes.get(fid, self.volumen_de_la_serie) != self.volumen_de_la_serie)


class RespuestaVinculacion(BaseModel):
    # Solo para comparar dos lecturas del mismo servicio; no se serializa ni se acepta del cliente.
    _origenes_internos: dict = PrivateAttr(default_factory=dict)
    _ausentes_preparacion: set[str] = PrivateAttr(default_factory=set)
    # BL-INT12: solo para el asistente; la API no lo devuelve.
    _titulo_del_grupo: TituloDelGrupo | None = PrivateAttr(default=None)

    clave: str
    serie: SerieLocal
    pagina: PaginaOut
    archivos: list[ArchivoVinculacion]
    totales: TotalesVinculacion
    avisos_de_grupo: list[Senal]
    token: str | None
    motivo_sin_token: str | None


def propuesta_inicial(r: RespuestaVinculacion) -> list[str]:
    """Propone solo archivos inequívocos, sin decidir entre publicaciones o duplicados.

    Ocurre sin ninguna acción de la persona, así que es más estricta que «Marcar todos»:
    solo número del nombre, ninguna publicación pendiente de elegir, ningún repetido en la
    página (esté marcado o no) y ninguna señal de conflicto, ni del archivo ni del grupo.
    """
    if any(s.severidad == "conflicto" for s in r.avisos_de_grupo):
        return []
    return [a.id for a in r.archivos if a.marcable and a.numero_origen == "nombre"
            and (not a.issue_existente or a.eleccion is not None)
            and not a.repetido_con
            and not any(s.severidad == "conflicto" for s in a.conflictos)]


def elegibles_para_marcar_todos(r: RespuestaVinculacion) -> tuple[list[str], int]:
    """Respeta la selección explícita: admite números escritos y duplicados bloqueados.

    «Marcar todos» es una decisión de la persona en esa página: un número que ella escribió
    manda aunque haya conflicto, y un número repetido con un archivo que no se marcaría no
    impide marcar el otro. La propuesta inicial, en cambio, no decide por ella.
    """
    ya = {a.id for a in r.archivos if a.marcado}
    candidatos = [a for a in r.archivos if a.marcable and not a.marcado
                  and not (a.numero_origen != "persona"
                           and any(c.severidad == "conflicto" for c in a.conflictos))]
    conjunto = ya | {a.id for a in candidatos}
    elegidos = []
    repetidos = 0
    for a in candidatos:
        if any(otro in conjunto for otro in a.repetido_con):
            repetidos += 1
        else:
            elegidos.append(a.id)
    return elegidos, repetidos


def elegibles_por_titulo(r: RespuestaVinculacion) -> list[str]:
    """BL-INT12 R1-R5: los archivos sin marcar que son del título del grupo, o ninguno si son menos de dos.

    Es una acción explícita de la persona, que ve el título antes de pulsar: por eso la falta de año o volumen no los
    deja fuera. Cualquier otra señal en contra, sí. No la usa ninguna selección automática.
    """
    grupo: TituloDelGrupo | None = getattr(r, "_titulo_del_grupo", None)
    if grupo is None:
        return []
    admitidas = {"titulo_exacto_sin_corroboracion"} | (set() if grupo.es_el_de_la_serie else {"titulo_distinto"})
    ya = {a.id for a in r.archivos if a.marcado}
    candidatos = [
        a for a in r.archivos if a.id in grupo.archivos and a.marcable and not a.marcado
        and (a.numero_origen == "persona"
             or (not grupo.otro_volumen(a.id)
                 and all(c.codigo in admitidas for c in a.conflictos if c.severidad == "conflicto")))]
    if grupo.volumen_de_la_serie is None and len({grupo.volumenes[a.id] for a in candidatos
                                                  if a.id in grupo.volumenes}) > 1:
        return []
    conjunto = ya | {a.id for a in candidatos}
    elegidos = [a.id for a in candidatos if not any(otro in conjunto for otro in a.repetido_con)]
    return elegidos if len(elegidos) > 1 else []


# ── Comprobación de los orígenes (solo `stat`) ───────────────────────────────────────────────────

@dataclass(frozen=True)
class _Origen:
    estado: Literal["ok", "no_encontrado", "no_verificable"]
    tamano: int = 0
    mtime_ns: int = 0
    causa: Causa | None = None


@dataclass(frozen=True)
class _Instantanea:
    """Lo que la primera lectura vio de un propuesto, sin exponer la tupla al router."""
    ruta: str | None
    nombre: str
    numero: str | None
    origen: str
    formato: str | None
    issue_existente: bool
    issue_id_elegida: str | None
    origen_fisico: _Origen | None
    eleccion_snapshot: str | None
    fila: ArchivoVinculacion = field(compare=False)


def _comprobar_origenes(rutas: dict[str, str], biblioteca: Path, estadistica: Callable[[str], os.stat_result]
                        ) -> dict[str, _Origen]:
    """`stat` de cada ruta (sin abrir ni leer nada). Síncrono: se llama dentro de `asyncio.to_thread`.

    Distingue «no hay archivo» de «no se pudo comprobar»: un `FileNotFoundError` con la carpeta de la biblioteca
    inaccesible es un volumen que no responde, no un archivo que desapareció."""
    raiz_inaccesible: bool | None = None

    def biblioteca_inaccesible() -> bool:
        nonlocal raiz_inaccesible
        if raiz_inaccesible is None:
            try:
                raiz_inaccesible = not _stat.S_ISDIR(estadistica(str(biblioteca)).st_mode)
            except OSError:
                raiz_inaccesible = True
        return raiz_inaccesible

    salida: dict[str, _Origen] = {}
    for fid, ruta in rutas.items():
        try:
            st = estadistica(ruta)
        except (FileNotFoundError, NotADirectoryError):
            dentro = _dentro_de(ruta, biblioteca)
            salida[fid] = (_Origen("no_verificable", causa="biblioteca_no_accesible")
                           if dentro and biblioteca_inaccesible() else _Origen("no_encontrado"))
        except PermissionError:
            salida[fid] = _Origen("no_verificable", causa="permiso")
        except OSError:
            salida[fid] = _Origen("no_verificable", causa="error_de_lectura")
        else:
            if not _stat.S_ISREG(st.st_mode):
                salida[fid] = _Origen("no_verificable", causa="no_es_un_archivo")
            elif st.st_mtime_ns < 0:
                # El token firma `mtime_ns` y el verificador exige `>= 0`: un archivo anterior a 1970 no se podría
                # confirmar y arrastraría todo el lote (#142). Se defiende la vista previa; el verificador no cambia.
                salida[fid] = _Origen("no_verificable", causa="fecha_anterior_a_1970")
            else:
                salida[fid] = _Origen("ok", st.st_size, st.st_mtime_ns)
    return salida


def _dentro_de(ruta: str, biblioteca: Path) -> bool:
    try:
        PurePosixPath(ruta).relative_to(PurePosixPath(str(biblioteca)))
        return True
    except ValueError:
        return False


# ── Servicio ─────────────────────────────────────────────────────────────────────────────────────

# ── Cursor de página ─────────────────────────────────────────────────────────────────────────────

# El cursor es la posición `(nombre, id)` del último archivo de la página, en el orden estable del grupo. Es solo una
# posición: no autoriza nada ni va firmada. Formato actual (binario, en Base64 URL):
#
#     versión (1 byte) · id del archivo (16 bytes, el UUID) · huella CRC-32 (4 bytes) · nombre en UTF-8 (resto)
#
# Por qué binario: el formato anterior era JSON en Base64, y JSON escribe cada carácter de control con seis bytes
# (`\u0001`). Un nombre válido de 255 bytes de control daba 2.100 caracteres: el sistema emitía un cursor que él mismo
# rechazaba (`max_length=2000`, #143). En bruto el nombre ocupa lo que ocupa (≤ 255 bytes en Linux, ≤ 500·4 en la
# columna): el cursor mide ≈ 4/3·(21 + bytes del nombre), y SIEMPRE entra: por encima de `_MAX_NOMBRE_EN_CURSOR` bytes
# no se incluye el nombre y la posición se resuelve por el id (versión 2), lo que da un error explícito si ese archivo
# ya no está pendiente. La huella detecta truncamientos y alteraciones del contenido, y solo se acepta la cadena
# canónica que el sistema emitiría; no es una firma (la posición no autoriza nada).
#
# El cursor del formato anterior (`[nombre, id]` en JSON) se sigue aceptando: es la misma posición. Si uno de ellos
# superó 2.000 caracteres ya no se puede enviar (lo rechaza la validación de la petición, con 422).
_CURSOR_CON_NOMBRE = 1
_CURSOR_POR_ID = 2
_MAX_NOMBRE_EN_CURSOR = 1024


def _huella(cabecera_y_nombre: bytes) -> bytes:
    return zlib.crc32(cabecera_y_nombre).to_bytes(4, "big")


def _cursor_de(a) -> str:
    """Cursor de la página POSTERIOR a `a` (su último archivo). Acotado por diseño: ver arriba."""
    ident = UUID(a.id).bytes
    nombre = a.nombre.encode("utf-8")
    if len(nombre) <= _MAX_NOMBRE_EN_CURSOR:
        cabeza = bytes([_CURSOR_CON_NOMBRE]) + ident
        crudo = cabeza + _huella(cabeza + nombre) + nombre
    else:
        cabeza = bytes([_CURSOR_POR_ID]) + ident
        crudo = cabeza + _huella(cabeza)
    cursor = base64.urlsafe_b64encode(crudo).decode()
    if len(cursor) > LIMITE_CURSOR:      # imposible por construcción: 4/3·(21 + 1024) ≈ 1.394
        raise ValueError("Cursor de paginación más largo que el límite.")
    return cursor


def _leer_cursor(cursor: str) -> tuple[str | None, str]:
    """→ `(nombre, id)`. `nombre` es `None` si el cursor solo lleva el id (nombre demasiado largo para incluirlo).
    Cualquier cosa que no sea un cursor íntegro es `CursorNoValidoError`: nunca se interpreta algo a medias."""
    try:
        crudo = base64.b64decode(cursor.encode("ascii"), altchars=b"-_", validate=True)
        # Representación canónica: Base64 admite varias cadenas para los mismos bytes (los bits de relleno del último
        # bloque). Solo vale la que el sistema habría emitido, así que cualquier cadena distinta es un error.
        if base64.urlsafe_b64encode(crudo).decode() != cursor:
            raise ValueError
        if crudo[:1] == b"[":                                  # formato anterior: JSON
            nombre, ident = json.loads(crudo.decode())
            if not isinstance(nombre, str) or not isinstance(ident, str):
                raise ValueError
            UUID(ident)
            return nombre, ident
        version, ident, huella, nombre = crudo[0], crudo[1:17], crudo[17:21], crudo[21:]
        if len(crudo) < 21 or version not in (_CURSOR_CON_NOMBRE, _CURSOR_POR_ID):
            raise ValueError
        if huella != _huella(crudo[:17] + nombre):
            raise ValueError
        if version == _CURSOR_POR_ID:
            if nombre:
                raise ValueError
            return None, str(UUID(bytes=ident))
        return nombre.decode("utf-8"), str(UUID(bytes=ident))
    except (ValueError, TypeError, UnicodeError, IndexError):
        raise CursorNoValidoError("El cursor de la página no es válido.") from None


def _posicion(cursor: str, todos: list) -> tuple[str, str]:
    """La clave de orden `(nombre, id)` a la que apunta el cursor. Con nombre incluido es exacta aunque el archivo ya
    no esté pendiente (por ejemplo, porque se acaba de vincular); sin nombre (poco probable) hace falta que siga en el
    grupo, y si no está se dice."""
    nombre, ident = _leer_cursor(cursor)
    if nombre is not None:
        return nombre, ident
    for a in todos:
        if a.id == ident:
            return a.nombre, a.id
    raise CursorNoValidoError(
        "La posición de la página ya no existe (ese archivo ya no está pendiente). Vuelve a la primera página.")


class VistaPreviaDeVinculacion:
    def __init__(self, db: AsyncSession, *, secret: str, biblioteca: Path | str | None = None,
                 estadistica: Callable[[str], os.stat_result] | None = None, ahora: float | None = None):
        self._db = db
        self._secret = secret
        self._biblioteca = Path(str(biblioteca or get_settings().library_path))
        # Enlace tardío: lo que se llama es `os.stat` en el momento de usarlo (las pruebas lo observan).
        self._estadistica = estadistica or (lambda ruta: os.stat(ruta))
        self._ahora = ahora

    def instantanea_de_propuesta(self, r: RespuestaVinculacion,
                                ids: set[str]) -> dict[str, _Instantanea]:
        """Instantánea privada de la primera lectura; el router no conoce su estructura."""
        origenes = getattr(r, "_origenes_internos", {})
        return {
            a.id: _Instantanea(a.ruta_actual, a.nombre, a.numero, a.numero_origen,
                               getattr(a, "formato", None), a.issue_existente, a.issue_id_elegida,
                               origenes.get(a.id), (a.eleccion or {}).get("snapshot"), a)
            for a in r.archivos if a.id in ids
        }

    async def previsualizar(self, clave: str, series_id: UUID, *, numeros: dict[str, str] | None = None,
                            marcados: set[str] | None = None, cursor: str | None = None,
                            propuesta_original: dict | None = None,
                            formato: str | None = None) -> RespuestaVinculacion:
        elegido = formato_elegido(formato)
        numeros = {k: self._numero_valido(v) for k, v in (numeros or {}).items()}
        marcados = set(marcados or ())
        db = self._db

        grupo = await RevisionCarpetas(db, self._biblioteca).archivos_del_grupo(clave)
        if grupo is None:
            raise GrupoNoEncontradoError(clave)
        div, todos = grupo
        serie = (await db.execute(select(Series).where(Series.id == series_id))).scalar_one_or_none()
        if serie is None:
            raise SerieElegidaNoExisteError(str(series_id))

        # La página: los `LIMITE_ARCHIVOS` primeros DESPUÉS del cursor (clave de orden estable: aunque otros archivos
        # se vinculen entre petición y petición, el cursor sigue señalando el mismo punto).
        # La posición se resuelve y se valida UNA vez por petición, antes de filtrar: dentro de la comprensión, la búsqueda
        # por id (cursor de un nombre fuera de rango) recorrería el grupo entero por cada archivo (coste cuadrático).
        if cursor:
            posicion = _posicion(cursor, todos)
            despues = [a for a in todos if (a.nombre, a.id) > posicion]
        else:
            despues = todos
        tratados, resto = despues[:LIMITE_ARCHIVOS], despues[LIMITE_ARCHIVOS:]
        antes = len(todos) - len(despues)
        en_grupo = {a.id for a in todos}
        pedidos = set(numeros) | marcados
        ajenos = pedidos - en_grupo
        # Solo IDs procedentes de la primera evaluación interna reciben una fila de aviso.
        desaparecidos = ajenos & set(propuesta_original or {})
        ajenos -= desaparecidos
        ya_vinculados = await self._ya_vinculados(ajenos)
        if len(ya_vinculados) != len(ajenos):
            raise ArchivoAjenoError(len(ajenos) - len(ya_vinculados))
        en_pagina = {a.id for a in tratados}
        fuera = [a for a in todos if a.id in pedidos and a.id not in en_pagina]

        # ── Lecturas de BD (constantes: no dependen del número de archivos) ──
        ids = [UUID(a.id) for a in tratados] + [UUID(i) for i in ya_vinculados]
        filas_archivo = (await db.execute
                         (select(File.id, File.file_path, File.metadata_).where(File.id.in_(ids)))).all()
        rutas = {str(i): r for i, r, _m in filas_archivo}
        metadatas = {str(i): (m or {}) for i, _r, m in filas_archivo}
        en_curso = {str(f) for (f,) in (await db.execute(select(AsignacionOperacion.file_id).where(
            AsignacionOperacion.file_id.in_(ids), AsignacionOperacion.estado.in_(ASIGNACION_ESTADOS_VIVOS)))).all()}

        # ── Número y edición de cada archivo: del nombre, salvo lo que la persona haya editado ──
        propuesta: dict[str, tuple[str | None, str | None, str, str, bool, bool]] = {}
        volumenes: dict[str, int] = {}
        grapas: dict[str, int] = {}          # número de los archivos que se pueden buscar en la lista de Comic Vine
        descartados: set[str] = set()        # archivos cuyo número del nombre no cumple la regla (se trata como ausente)
        for a in tratados + fuera:
            p = parse_comic_filename(a.nombre)
            leido = numero_para_revisar(a.nombre, p)
            volumen = volumen_para_la_guarda(Path(*a.carpetas, a.nombre), serie.title, p.volume, p.volumen_es_el_numero)
            if volumen is not None:
                volumenes[a.id] = volumen
            del_nombre, descartado = self._numero_del_nombre(leido.numero)
            if descartado and a.id not in numeros:
                descartados.add(a.id)
            formato = elegido or EDITION_KIND_A_FORMAT.get(p.edition_kind, IssueFormat.SINGLE_ISSUE).value
            if a.id in numeros:
                numero, origen = numeros[a.id] or None, "persona"
            else:
                numero, origen = del_nombre, leido.procedencia if del_nombre else "ninguno"
            propuesta[a.id] = (numero, del_nombre, formato, origen, p.is_pack, p.is_special)
            entero = numero_entero(numero)
            if (entero is not None and formato == IssueFormat.SINGLE_ISSUE.value and not p.is_pack and not p.is_special
                    and (not p.is_annual or es_titulo_de_anual(serie.title))):
                grapas[a.id] = entero

        existentes = await self._issues_de_la_serie(serie.id, {n for n, *_ in propuesta.values() if n})
        ocupantes = await self._ocupantes(serie.id, {n for n, *_ in propuesta.values() if n})
        origenes = await asyncio.to_thread(
            _comprobar_origenes, {a.id: rutas[a.id] for a in tratados if a.id in rutas},
            self._biblioteca, self._estadistica)
        repetidos = self._repetidos([(a.id, propuesta[a.id][0]) for a in tratados])      # id → otros con ese número

        # ── Señales de la rebanada 1 contra la serie elegida (todo el grupo, no solo lo tratado) ──
        carpeta = analizar_carpeta(div.contextual) if div.contextual else None
        senales = senales_contra_serie(todos, carpeta, serie.title, serie.start_year, tiene_contexto=bool(div.contextual))
        de_grupo = [s for s in senales if not s.archivos]
        lista = lista_fiable(serie, await numeros_poseidos(db, serie.id)) if grapas else None

        salida: list[ArchivoVinculacion] = []
        evaluar = {}
        for a in tratados:
            numero, del_nombre, formato, origen_n, es_pack, es_especial = propuesta[a.id]
            conflictos = [s for s in senales if a.id in s.archivos]
            aviso = None
            if lista is not None and a.id in grapas and clave_de_numero(numero) not in existentes:
                aviso = NUMERO_EN_LA_LISTA if grapas[a.id] in lista else NUMERO_FUERA_DE_LA_LISTA
                if aviso == NUMERO_FUERA_DE_LA_LISTA:
                    conflictos.append(Senal(codigo=NUMERO_FUERA_DE_LA_FUENTE, severidad="conflicto",
                                            texto=aviso, archivos=[a.id]))
            evaluar[a.id] = dict(
                fid=a.id, nombre=a.nombre, ruta=rutas.get(a.id), numero=numero, del_nombre=del_nombre, formato=formato,
                origen_n=origen_n, origen=origenes.get(a.id), en_curso=a.id in en_curso,
                es_pack=es_pack, es_especial=es_especial,
                repetido_con=repetidos.get(a.id, []), existentes=existentes, ocupantes=ocupantes,
                conflictos=conflictos, aviso_de_la_fuente=aviso, marcado=a.id in marcados,
                numero_del_nombre_descartado=a.id in descartados)
            salida.append(self._evaluar(**evaluar[a.id], repetido_en_seleccion=False))
        # Lo que no puede haber es dos archivos MARCADOS y ejecutables con el mismo número: se bloquean ambos (nada
        # elige por la persona). Un duplicado sin marcar, o marcado solo él, no se bloquea.
        por_numero: dict[str, list[str]] = defaultdict(list)
        for f in salida:
            if f.marcado and not f.motivos and f.numero:
                por_numero[clave_de_numero(f.numero)].append(f.id)
        en_conflicto = {i for ids_ in por_numero.values() if len(ids_) > 1 for i in ids_}
        salida = [self._evaluar(**evaluar[f.id], repetido_en_seleccion=True) if f.id in en_conflicto else f for f in salida]
        for a in fuera:
            numero, del_nombre, formato, origen_n, _es_pack, _es_especial = propuesta[a.id]
            salida.append(self._fuera_de_la_pagina(a.id, a.nombre, numero, del_nombre, formato, origen_n, a.id in marcados))
        for fid, (nombre, ruta) in ya_vinculados.items():
            salida.append(self._ya_vinculado(fid, nombre, ruta, fid in marcados))
        for fid in sorted(desaparecidos):
            anterior = propuesta_original[fid].fila
            salida.append(anterior.model_copy(update={
                "marcado": False, "marcable": False, "incluido_en_token": False,
                "estado": "origen_no_verificable", "candidatas": [], "eleccion": None,
                "token_eleccion": None, "issue_id_elegida": None, "repetido_con": [],
                "texto": "El archivo salió de esta carpeta durante la preparación. Revísalo de nuevo.",
            }))

        # ── H1/H2 (#183): candidatas y elección explícita ──
        actualizadas: list[ArchivoVinculacion] = []
        for f in salida:
            if f.id in desaparecidos:
                actualizadas.append(f)
                continue
            unica = bool(f.issue_existente and not f.motivos)
            if (f.estado != "numero_ambiguo" and not unica) or not f.numero:
                actualizadas.append(f)
                continue
            candidatas = await self._candidatas(serie, f.numero)
            eleccion = (metadatas.get(f.id) or {}).get("publicacion_identificada") or None
            elegida = None
            if eleccion:
                elegida = next((c for c in candidatas
                                if c.issue_id == eleccion.get("issue_id")
                                and c.snapshot == eleccion.get("snapshot")
                                and c.elegible), None)
            token_eleccion = None
            if candidatas:
                token_eleccion = crear_token_eleccion(EleccionFirmada(
                    clave, str(serie.id), f.id, f.numero,
                    tuple((c.issue_id, c.snapshot) for c in candidatas)),
                    self._secret, ahora=self._ahora)
            cambios = {"candidatas": candidatas, "eleccion": eleccion if elegida else None,
                       "token_eleccion": token_eleccion, "issue_id_elegida": elegida.issue_id if elegida else None}
            if elegida is not None:
                cambios.update({
                    "estado": "se_vincularia", "motivos": [], "marcable": True,
                    "incluido_en_token": f.marcado,
                    "texto": "Publicación elegida: esta es la que se usará cuando confirmes la vinculación.",
                })
            elif unica:
                cambios.update({
                    "marcable": False, "incluido_en_token": False,
                    "texto": "Confirma cuál es la publicación antes de vincularla; no se elige sola.",
                })
            actualizadas.append(f.model_copy(update=cambios))
        salida = actualizadas

        # Una propuesta automática solo firma candidatos que siguen siendo los mismos.
        # La instantánea viene exclusivamente de la primera lectura en el servidor.
        if propuesta_original:
            conflicto_grupo = any(s.severidad == "conflicto" for s in de_grupo)
            pagina_multiple = bool(resto) or len(todos) > LIMITE_ARCHIVOS
            revisadas = []
            for f in salida:
                if f.id in propuesta_original and f.id not in desaparecidos:
                    actual = _Instantanea(
                        f.ruta_actual, f.nombre, f.numero, f.numero_origen, f.formato,
                        f.issue_existente, f.issue_id_elegida, origenes.get(f.id),
                        (f.eleccion or {}).get("snapshot"), f,
                    )
                    cambio = (actual != propuesta_original[f.id] or conflicto_grupo or pagina_multiple
                              or f.repetido_con
                              or f.numero_origen != "nombre" or not f.marcable
                              or (f.issue_existente and f.eleccion is None)
                              or any(s.severidad == "conflicto" for s in f.conflictos))
                    if cambio:
                        f = f.model_copy(update={
                            "marcado": False, "marcable": False, "incluido_en_token": False,
                            "texto": ("La carpeta ocupa varias páginas. Revísalas antes de vincular."
                                      if pagina_multiple else
                                      "El archivo o su destino cambió durante la preparación. Revísalo de nuevo."),
                        })
                revisadas.append(f)
            salida = revisadas

        # ── Token: solo si hay una selección ejecutable ──
        incluidos = [f for f in salida if f.incluido_en_token]
        token = None
        if incluidos:
            firmados = tuple(
                ArchivoFirmado(f.id, f.numero or "", f.formato or "", origenes[f.id].tamano, origenes[f.id].mtime_ns,
                               tuple(sorted({s.codigo for s in f.conflictos if s.severidad == "conflicto"})),
                               f.issue_id_elegida)
                for f in incluidos)
            token = crear_token_vinculacion(
                VinculacionFirmada(clave, str(serie.id), str(uuid4()), firmados), self._secret, ahora=self._ahora)
        n_marcados = sum(1 for f in salida if f.marcado)
        motivo = None
        if token is None:
            motivo = ("No has marcado ningún archivo." if n_marcados == 0 else
                      "Ninguno de los archivos marcados se puede vincular: mira el motivo de cada uno.")

        avisos = list(de_grupo)
        if tratados and all(o.estado == "no_encontrado" for o in origenes.values()) and len(origenes) >= 5:
            avisos.append(Senal(
                codigo="ningun_origen_encontrado", severidad="aviso",
                texto="Ningún archivo de este grupo se encuentra en su ruta registrada. Si el disco no está "
                      "montado, no es que hayan desaparecido: comprueba el disco antes de dar por perdidos los registros."))
        respuesta = RespuestaVinculacion(
            clave=clave, serie=SerieLocal(series_id=str(serie.id), titulo=serie.title, anio=serie.start_year,
                                          tradicion=serie.tradition.value),
            pagina=PaginaOut(
                maximo=LIMITE_ARCHIVOS, en_el_grupo=len(todos), tratados=len(tratados),
                desde=antes + 1 if tratados else 0, hasta=antes + len(tratados), cursor=cursor or None,
                siguiente=_cursor_de(tratados[-1]) if resto and tratados else None, hay_mas=bool(resto),
                texto=None if not resto and not antes else
                f"Este grupo tiene {len(todos)} archivos pendientes; esta página muestra del {antes + 1} al "
                f"{antes + len(tratados)} (máximo {LIMITE_ARCHIVOS} por página, por nombre). Lo que marques, los "
                "números que edites y el token valen solo para los archivos de esta página."),
            archivos=salida,
            totales=TotalesVinculacion(
                marcados=n_marcados, a_vincular=len(incluidos),
                marcados_bloqueados=sum(1 for f in salida if f.marcado and not f.marcable),
                sin_marcar=sum(1 for f in salida if not f.marcado),
                numeros_repetidos=sum(1 for f in salida if f.repetido_con),
                por_estado=dict(Counter(f.estado for f in salida))),
            avisos_de_grupo=avisos, token=token, motivo_sin_token=motivo)
        respuesta._origenes_internos = origenes
        respuesta._ausentes_preparacion = desaparecidos
        respuesta._titulo_del_grupo = self._titulo_del_grupo(serie, todos, senales, volumenes)
        return respuesta

    @staticmethod
    def _titulo_del_grupo(serie: Series, todos: list, senales: list[Senal],
                          volumenes: dict[str, int]) -> TituloDelGrupo | None:
        """BL-INT12 R2: el de la serie si algún archivo lo lleva; si no, el único que haya en toda la carpeta."""
        distintos = {i for s in senales if s.codigo == "titulo_distinto" for i in s.archivos}
        suyos = frozenset(a.id for a in todos if a.id not in distintos)
        titulo = serie.title
        if not suyos:
            patron = RevisionCarpetas._patron(todos)
            if patron.titulos_distintos != 1:
                return None
            titulo = patron.titulo_dominante
        return TituloDelGrupo(titulo, bool(suyos), suyos or frozenset(a.id for a in todos if a.titulo_norm),
                              volumenes, volumen_explicito(serie.volume, serie.title))

    # ── Piezas ───────────────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _numero_del_nombre(valor: str | None) -> tuple[str | None, bool]:
        """(número utilizable o `None`, descartado). El número que sale del nombre pasa por la MISMA regla que el que
        escribe la persona (`_numero_valido`): si no la cumple se trata como AUSENTE (el archivo pasa a «requiere
        número»), nunca se trunca. Sin esto, la vista previa lo firmaba y el verificador (≤ `MAX_NUMERO` caracteres)
        rechazaba el token ENTERO. El parser no acota el número y no se toca."""
        v = (valor or "").strip()
        if not v:
            return None, False
        try:
            return VistaPreviaDeVinculacion._numero_valido(v) or None, False
        except NumeroNoValidoError:
            return None, True

    @staticmethod
    def _numero_valido(valor: str) -> str:
        v = (valor or "").strip()
        if len(v) > MAX_NUMERO or any(c in v for c in "\n\r\t\x00"):
            raise NumeroNoValidoError("El número no es válido (máximo 20 caracteres, sin saltos de línea).")
        return v

    async def _ya_vinculados(self, ids: set[str]) -> dict[str, tuple[str, str]]:
        """De los ids ajenos al grupo, los que ya tienen serie: se muestran como `ya_vinculado`. Los demás son errores."""
        if not ids:
            return {}
        filas = (await self._db.execute(
            select(File.id, File.file_name, File.file_path).where(
                File.id.in_([UUID(i) for i in ids]), File.issue_id.is_not(None)))).all()
        return {str(i): (nombre, ruta) for i, nombre, ruta in filas}

    async def _issues_de_la_serie(self, series_id, numeros: set[str]) -> dict[str, list[tuple[IssueFormat, int]]]:
        """clave de número (sin distinguir mayúsculas) → [(edición, archivos ya vinculados)] de los `Issue` de la
        serie con esos números. Más de uno por clave (volúmenes distintos, o `volume` NULL) = ambiguo."""
        if not numeros:
            return {}
        claves = {clave_de_numero(n) for n in numeros}
        filas = (await self._db.execute(select(Issue.id, Issue.issue_number, Issue.format).where(
            Issue.series_id == series_id, func.lower(Issue.issue_number).in_(claves)))).all()
        if not filas:
            return {}
        cuenta = dict((await self._db.execute(
            select(File.issue_id, func.count()).where(File.issue_id.in_([f[0] for f in filas])).group_by(File.issue_id))).all())
        salida: dict[str, list[tuple[IssueFormat, int]]] = defaultdict(list)
        for iid, n, fmt in filas:
            salida[clave_de_numero(n)].append((fmt or IssueFormat.SINGLE_ISSUE, cuenta.get(iid, 0)))
        return dict(salida)

    async def _ocupantes(self, series_id, numeros: set[str]) -> dict[str, OcupanteDelNumero]:
        """clave de número → archivos ya vinculados al `Issue` de ese número (UXA-12, #1129).

        Solo lectura y solo cuando hay UN `Issue` con esa clave (con varios es `numero_ambiguo` y se elige
        entre candidatas). Dos consultas para todos los números de la página, no una por archivo."""
        if not numeros:
            return {}
        claves = {clave_de_numero(n) for n in numeros}
        issues = (await self._db.execute(select(Issue.id, Issue.issue_number).where(
            Issue.series_id == series_id, func.lower(Issue.issue_number).in_(claves)))).all()
        por_clave: dict[str, list] = defaultdict(list)
        for iid, n in issues:
            por_clave[clave_de_numero(n)].append(iid)
        unicos = {c: ids[0] for c, ids in por_clave.items() if len(ids) == 1}
        if not unicos:
            return {}
        filas = (await self._db.execute(
            select(File.issue_id, File.file_name).where(File.issue_id.in_(list(unicos.values())))
            .order_by(File.file_name))).all()
        nombres: dict = defaultdict(list)
        for iid, nombre in filas:
            nombres[iid].append(nombre)
        return {c: OcupanteDelNumero(issue_id=str(iid), nombres=nombres[iid][:3], total=len(nombres[iid]))
                for c, iid in unicos.items() if nombres[iid]}

    @staticmethod
    def _repetidos(pares: list[tuple[str, str | None]]) -> dict[str, list[str]]:
        """id → ids de los OTROS archivos con el mismo número (sin distinguir mayúsculas). Solo los que se repiten."""
        por_numero: dict[str, list[str]] = defaultdict(list)
        for fid, numero in pares:
            if numero:
                por_numero[clave_de_numero(numero)].append(fid)
        return {fid: sorted(i for i in por_numero[clave_de_numero(numero)] if i != fid)
                for fid, numero in pares if numero and len(por_numero[clave_de_numero(numero)]) > 1}

    async def _candidatas(self, serie: Series, numero: str) -> list[CandidataPublicacion]:
        """Candidatas locales reales para una clave de número; no inventa ni crea nada."""
        filas = (await self._db.execute(
            select(Issue, Publisher.name, Imprint.name)
            .select_from(Issue)
            .join(Series, Issue.series_id == Series.id)
            .outerjoin(Publisher, Series.publisher_id == Publisher.id)
            .outerjoin(Imprint, Series.imprint_id == Imprint.id)
            .where(Issue.series_id == serie.id,
                   func.lower(Issue.issue_number) == clave_de_numero(numero))
            .order_by(Issue.issue_number, Issue.format, Issue.id))).all()
        conteo = {
            iid: n for iid, n in (await self._db.execute(
                select(File.issue_id, func.count()).where(
                    File.issue_id.in_([f[0].id for f in filas])).group_by(File.issue_id))).all()
        } if filas else {}
        candidatas: list[CandidataPublicacion] = []
        for issue, editorial, sello in filas:
            external = str(issue.comic_vine_id) if issue.comic_vine_id else None
            datos = {
                "numero": issue.issue_number or "", "formato": (issue.format or IssueFormat.SINGLE_ISSUE).value,
                "volumen": issue.volume, "editorial": editorial, "sello": sello,
                "tradicion": serie.tradition.value, "source": issue.metadata_source, "external_id": external,
            }
            snapshot = hashlib.sha256(
                json.dumps(datos, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
            candidatas.append(CandidataPublicacion(
                candidate_id=f"local:{issue.id}", issue_id=str(issue.id), series_id=str(serie.id),
                serie_titulo=serie.title, serie_anio=serie.start_year, numero=datos["numero"],
                formato=datos["formato"], volumen=issue.volume, editorial=editorial, sello=sello,
                tradicion=datos["tradicion"], source=issue.metadata_source, external_id=external,
                url_ficha=None, con_archivos=int(conteo.get(issue.id, 0)), snapshot=snapshot,
                elegible=True))
        # Indistinguibles = mismo snapshot: se muestran, pero ninguna se puede elegir.
        vistos: dict[str, int] = Counter(c.snapshot for c in candidatas)
        return [c.model_copy(update={
            "elegible": vistos[c.snapshot] == 1,
            "motivo": None if vistos[c.snapshot] == 1 else
            "No se puede distinguir de las demás con estos datos.",
        }) for c in candidatas]

    async def elegir_publicacion(self, *, token: str, candidate_id: str) -> dict:
        """H1: revalida y guarda SOLO `File.metadata_["publicacion_identificada"]`.

        No vincula: no toca `File.issue_id`, ni `Issue`, ni `Series`. Devuelve el estado para la fila.
        """
        verificado = verificar_token_eleccion(token, self._secret, ahora=self._ahora)
        if verificado is None:
            raise ValueError("vista_caducada")
        candidata_id = next((i for i, _s in verificado.candidatas if f"local:{i}" == candidate_id), None)
        if candidata_id is None:
            raise ValueError("candidata_no_ofrecida")
        grupo = await RevisionCarpetas(self._db, self._biblioteca).archivos_del_grupo(verificado.clave)
        if grupo is None or verificado.file_id not in {a.id for a in grupo[1]}:
            raise ValueError("archivo_no_encontrado")
        fila = (await self._db.execute(
            select(File).where(File.id == UUID(verificado.file_id)).with_for_update())).scalar_one_or_none()
        if fila is None:
            raise ValueError("archivo_no_encontrado")
        if fila.issue_id is not None:
            raise ValueError("archivo_ya_vinculado")
        issues = (await self._db.execute(
            select(Issue).where(Issue.id == UUID(candidata_id),
                                Issue.series_id == UUID(verificado.series_id)))).scalar_one_or_none()
        if issues is None:
            raise ValueError("candidata_desaparecida")
        serie = (await self._db.execute(
            select(Series).where(Series.id == UUID(verificado.series_id)))).scalar_one_or_none()
        if serie is None:
            raise ValueError("candidata_desaparecida")
        candidatas = await self._candidatas(serie, verificado.numero)
        actual = next((c for c in candidatas if c.issue_id == candidata_id), None)
        if actual is None or clave_de_numero(actual.numero) != clave_de_numero(verificado.numero):
            raise ValueError("candidata_cambiada")
        firmada = next((s for i, s in verificado.candidatas if i == candidata_id), None)
        if firmada != actual.snapshot:
            raise ValueError("candidata_cambiada")
        if not actual.elegible:
            raise ValueError("candidata_cambiada")
        existente = (fila.metadata_ or {}).get("publicacion_identificada") or {}
        if existente.get("issue_id") == candidata_id and existente.get("snapshot") == actual.snapshot:
            return {"estado": "ya_elegida", "eleccion": existente}
        eleccion = {
            "version": 1, "series_id": str(serie.id), "issue_id": candidata_id,
            "candidate_id": candidate_id, "serie_titulo": serie.title,
            "serie_anio": serie.start_year, "numero": actual.numero, "formato": actual.formato,
            "volumen": actual.volumen, "editorial": actual.editorial, "sello": actual.sello,
            "tradicion": actual.tradicion, "source": actual.source, "external_id": actual.external_id,
            "elegida_en": datetime.now(UTC).isoformat(timespec="seconds"),
            "operacion_id": verificado.file_id, "origen": "vinculacion_asistente",
            "snapshot": actual.snapshot,
        }
        fila.metadata_ = {**(fila.metadata_ or {}), "publicacion_identificada": eleccion}
        await self._db.flush()
        return {"estado": "elegida", "eleccion": eleccion}

    async def quitar_eleccion(self, *, token: str) -> dict:
        verificado = verificar_token_eleccion(token, self._secret, ahora=self._ahora)
        if verificado is None:
            raise ValueError("vista_caducada")
        grupo = await RevisionCarpetas(self._db, self._biblioteca).archivos_del_grupo(verificado.clave)
        if grupo is None or verificado.file_id not in {a.id for a in grupo[1]}:
            raise ValueError("archivo_no_encontrado")
        fila = (await self._db.execute(
            select(File).where(File.id == UUID(verificado.file_id)).with_for_update())).scalar_one_or_none()
        if fila is None:
            raise ValueError("archivo_no_encontrado")
        if fila.issue_id is not None:
            raise ValueError("archivo_ya_vinculado")
        meta = dict(fila.metadata_ or {})
        if meta.pop("publicacion_identificada", None) is None:
            return {"estado": "sin_eleccion"}
        fila.metadata_ = meta
        await self._db.flush()
        return {"estado": "quitada"}

    def _evaluar(self, fid, nombre, ruta, numero, del_nombre, formato, origen_n, origen: _Origen | None, en_curso: bool,
                 repetido_con: list[str], existentes, conflictos: list[Senal], marcado: bool,
                 repetido_en_seleccion: bool, numero_del_nombre_descartado: bool = False,
                 es_pack: bool = False, es_especial: bool = False,
                 ocupantes: dict[str, OcupanteDelNumero] | None = None,
                 aviso_de_la_fuente: str | None = None) -> ArchivoVinculacion:
        motivos: list[str] = []
        causa: str | None = None
        if en_curso:
            motivos.append("en_curso")
        if es_pack:
            motivos.append("es_pack")
        if es_especial:
            motivos.append("es_especial")
        if origen is None or origen.estado == "no_encontrado":
            motivos.append("origen_no_encontrado")
        elif origen.estado == "no_verificable":
            motivos.append("origen_no_verificable")
            causa = origen.causa
        if not numero:
            motivos.append("requiere_numero")
        elif repetido_en_seleccion:
            motivos.append("numero_repetido_en_el_grupo")
        lista = existentes.get(clave_de_numero(numero)) if numero else None
        existente = lista[0] if lista and len(lista) == 1 else None
        texto_extra = ""
        if lista and len(lista) > 1:
            motivos.append("numero_ambiguo")
        elif existente is not None:
            fmt_existente, con_archivos = existente
            if fmt_existente.value != formato:
                motivos.append("colision_de_edicion")
                texto_extra = f"El número {numero} ya existe en la serie como otra edición ({fmt_existente.value})."
            elif con_archivos:
                motivos.append("numero_ya_existe")
                texto_extra = f"El número {numero} ya tiene {con_archivos} archivo(s) vinculado(s) en la serie."
        motivos.sort(key=BLOQUEOS.index)
        if motivos:
            estado = motivos[0]
            if estado == "origen_no_verificable":
                texto = TEXTOS_NO_VERIFICABLE[causa or "error_de_lectura"]
            elif estado in ("colision_de_edicion", "numero_ya_existe"):
                texto = texto_extra
            elif estado == "numero_ambiguo":
                texto = TEXTOS["numero_ambiguo"]
            elif estado == "numero_repetido_en_el_grupo":
                texto = f"Otro archivo marcado tiene el mismo número ({numero}): marca solo uno de los dos."
            elif estado == "requiere_numero" and numero_del_nombre_descartado:
                texto = TEXTO_NUMERO_DEL_NOMBRE_NO_VALIDO
            else:
                texto = TEXTOS[estado]
                if estado in ("requiere_numero", "es_pack", "es_especial"):
                    prefijo = _PREFIJO_ORDEN_LECTURA.match(nombre)
                    if prefijo:
                        texto += (
                            f" El {prefijo.group(1)} inicial es orden de lectura, "
                            "no el número del cómic.")
        else:
            estado = "con_conflicto_de_carpeta" if any(s.severidad == "conflicto" for s in conflictos) else "se_vincularia"
            texto = TEXTOS[estado]
            if repetido_con:
                texto += f" Comparte el número {numero} con otro archivo: se puede vincular uno, no los dos a la vez."
        marcable = not motivos
        ocupante = (ocupantes or {}).get(clave_de_numero(numero)) if (
            numero and estado in ("numero_ya_existe", "colision_de_edicion")) else None
        return ArchivoVinculacion(
            id=fid, nombre=nombre, **self._ruta(ruta), formato=formato, numero=numero, numero_del_nombre=del_nombre,
            numero_origen=origen_n, estado=estado, motivos=motivos, texto=texto, causa=causa, marcado=marcado,
            marcable=marcable, incluido_en_token=marcado and marcable,
            issue_existente=bool(existente and not motivos), repetido_con=repetido_con, conflictos=conflictos,
            aviso_de_la_fuente=aviso_de_la_fuente, ocupante=ocupante)

    def _fuera_de_la_pagina(self, fid, nombre, numero, del_nombre, formato, origen_n, marcado) -> ArchivoVinculacion:
        return ArchivoVinculacion(
            id=fid, nombre=nombre, ruta_actual="", fuera_de_la_biblioteca=False, formato=formato, numero=numero,
            numero_del_nombre=del_nombre, numero_origen=origen_n, estado="fuera_de_la_pagina", motivos=["fuera_de_la_pagina"],
            texto=TEXTOS["fuera_de_la_pagina"], causa=None, marcado=marcado, marcable=False, incluido_en_token=False,
            issue_existente=False, repetido_con=[], conflictos=[])

    def _ya_vinculado(self, fid, nombre, ruta, marcado) -> ArchivoVinculacion:
        return ArchivoVinculacion(
            id=fid, nombre=nombre, **self._ruta(ruta), formato=None, numero=None, numero_del_nombre=None,
            numero_origen="ninguno", estado="ya_vinculado", motivos=["ya_vinculado"], texto=TEXTOS["ya_vinculado"],
            causa=None, marcado=marcado, marcable=False, incluido_en_token=False, issue_existente=False,
            repetido_con=[], conflictos=[])

    def _ruta(self, ruta: str | None) -> dict:
        if not ruta:
            return {"ruta_actual": "", "fuera_de_la_biblioteca": False}
        try:
            return {"ruta_actual": str(PurePosixPath(ruta).relative_to(PurePosixPath(str(self._biblioteca)))),
                    "fuera_de_la_biblioteca": False}
        except ValueError:
            return {"ruta_actual": ruta, "fuera_de_la_biblioteca": True}


def numero_del_archivo_pendiente(archivo: File) -> tuple[str | None, bool]:
    """El número utilizable del archivo y si solo es el número leído por confirmar.

    Aplica la misma lectura y validación que BL-ALTA1 R5 (`_numero_del_nombre`): un número vacío, un
    paquete o un especial no dan número. No comprueba que el archivo siga pendiente: eso lo hace
    quien lo llama. Solo lee los datos del `File`.
    """
    p = parse_comic_filename(archivo.file_name)
    leido = numero_para_revisar(archivo.file_name, p)
    numero, _ = VistaPreviaDeVinculacion._numero_del_nombre(leido.numero)
    if not numero or p.is_pack or p.is_special:
        return None, False
    return numero, leido.recuperado


async def estado_del_numero_de_un_archivo(
    db: AsyncSession, archivo_id: str | UUID | None,
) -> Literal["acreditado", "por_comprobar", "sin_acreditar"] | None:
    """BL-ALTA1 (R5) y BL-INT7b-4 (E5): qué vale el número de este archivo pendiente. `acreditado` si sale del nombre con la
    misma regla que usa la revisión de vinculación (`_numero_del_nombre`: pasa la validación del número) y el archivo no es
    un paquete ni una publicación especial; `por_comprobar` si es un número recuperado: solo lo confirma la persona en la
    revisión. `None` si el archivo ya no existe o ya no está pendiente. Solo lee."""
    try:
        fid = UUID(str(archivo_id))
    except (ValueError, TypeError):
        return None
    archivo = await db.get(File, fid)
    if archivo is None or archivo.issue_id is not None or archivo.review_dismissed:
        return None
    numero, recuperado = numero_del_archivo_pendiente(archivo)
    if numero is None:
        return "sin_acreditar"
    return "por_comprobar" if recuperado else "acreditado"


async def numero_acreditado_de_un_archivo(
    db: AsyncSession, archivo_id: str | UUID | None,
) -> bool | None:
    """¿El número de este archivo pendiente está ACREDITADO? `None` si ya no está pendiente."""
    estado = await estado_del_numero_de_un_archivo(db, archivo_id)
    return None if estado is None else estado == "acreditado"
