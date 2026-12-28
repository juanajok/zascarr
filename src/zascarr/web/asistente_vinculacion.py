# ruff: noqa: E501
"""Asistente «Elegir la serie de una carpeta», segundo tramo (#119, MIT-M3-US02): revisar la selección y los números.

Es la interfaz de `VistaPreviaDeVinculacion` (2c): **no tiene reglas propias** de numeración ni de deduplicación y no
crea otro asistente. Muestra lo que calcula el servicio —estados, motivos, `marcado` / `marcable` /
`incluido_en_token`, totales, páginas y token— y recoge las decisiones EXPLÍCITAS de la persona (archivos marcados y
números escritos).

Qué hace y qué NO hace:
- **Abrir** exige un grupo y una serie LOCAL que existe; una candidata de búsqueda no la sustituye. Todo empieza sin marcar.
- **Cada cambio** (marcar, escribir un número, cambiar de página) vuelve a pedir la vista previa; el token de la
  vista anterior no se reutiliza (la página muestra la revisión como pendiente mientras se renueva).
- **Páginas:** la selección, los números y el token valen solo para la página evaluada. Lo marcado y escrito en otras
  páginas se conserva como **borrador** en el propio formulario (sin base de datos, sin sesión: no sobrevive a recargar la
  página ni a un reinicio), y solo se vuelve a evaluar cuando se regresa a esa página.
- **Revisar no confirma nada**: ni vincula, ni crea la serie, ni mueve archivos. La salida es la vista revisada y, si el
  servicio la emite, el token del subconjunto ejecutable de la página.
- **Confirmar (#120)** es una acción APARTE y explícita (`POST /confirmar`): envía al servicio el token de esa página, y solo
  ese, muestra el informe que devuelve y, si falla, dice qué se sabe y qué no. Vincula en su sitio: no mueve ni renombra
  archivos, no crea la serie y no resuelve nada por la persona. Reutiliza `ejecutar_vinculacion` (la misma traducción de
  fallos que `POST /api/revision/vinculacion`) y la recuperación ya fusionada (#116/#117): repetir el mismo token devuelve
  el mismo informe.

- **Marcar y desmarcar todos (U20)**: son DOS acciones de `POST /revisar` (`accion=marcar_todos|desmarcar_todos`). El
  servidor evalúa la página, marca SOLO los archivos que el servicio dice que se pueden marcar —nunca los bloqueados, nunca
  los de otras páginas— y no elige entre números repetidos: los que comparten número con otro se dejan sin marcar y se
  cuentan. El recuento sale de ese cálculo, no del navegador. No hay JavaScript propio (ADR 0005, decisión 3).

Los fallos recuperables se pintan dentro de la página con 200 (htmx no sustituye una respuesta 4xx).
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from urllib.parse import urlencode
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.api.revision import ejecutar_vinculacion
from zascarr.config import get_settings
from zascarr.database import get_db
from zascarr.models import Series
from zascarr.services.borradores_revision import (
    BorradoresRevision,
    BorradorNoValidoError,
    formato_de_borrador,
)
from zascarr.services.descubrimiento_grupo import GrupoNoEncontradoError
from zascarr.services.ficha_numero import FORMATOS_LEGIBLES
from zascarr.services.tokens_revision import (
    MAX_CLAVE_GRUPO,
    MAX_TOKEN_VINCULACION,
    NUMERO_FUERA_DE_LA_FUENTE,
    TTL_SEGUNDOS,
    contexto_de_alcance,
    crear_referencia_de_resultado,
    separar_alcance,
    verificar_referencia_de_resultado,
    verificar_token_eleccion,
    verificar_token_vinculacion,
)
from zascarr.services.vinculacion import (
    RETENCION_HORAS,
    InformeDeOtraSerieError,
    VinculacionDeArchivos,
)
from zascarr.services.vinculacion_previa import (
    LIMITE_ARCHIVOS,
    LIMITE_CURSOR,
    ArchivoAjenoError,
    CursorNoValidoError,
    NumeroNoValidoError,
    RespuestaVinculacion,
    SerieElegidaNoExisteError,
    VistaPreviaDeVinculacion,
    elegibles_para_marcar_todos,
    elegibles_por_titulo,
    propuesta_inicial,
)
from zascarr.web.contexto_carpetas import ContextoCarpetas
from zascarr.web.routes import crear_templates

templates = crear_templates()
logger = structlog.get_logger()

router = APIRouter(prefix="/ui/pendientes/carpetas/asistente/vinculacion", tags=["ui"])

RUTA = "/ui/pendientes/carpetas/asistente/vinculacion"

#: Cursor de la primera página en el formulario (el servicio no tiene cursor para ella). Un cursor real es base64 de un
#: dato que empieza por el byte 1 o 2 («A…» / «Ag…») o, el formato anterior, por «[» («WyI…»): ninguno puede coincidir con
#: esta palabra.
INICIO = "inicio"
MAX_PAGINAS_CON_BORRADOR = 100
MAX_IDS_POR_BORRADOR = 1000

MENSAJE_SIN_CLAVE = "ZascArr no tiene clave para firmar lo que ves: reinícialo e inténtalo de nuevo."
MENSAJE_SERIE_NO_VALIDA = ("Hace falta una serie de tu biblioteca para preparar la vinculación. Elige o crea la serie "
                           "primero: una candidata de búsqueda no basta.")
MENSAJE_SERIE_NO_EXISTE = "La serie elegida ya no existe en tu biblioteca. Vuelve a elegirla."
MENSAJE_GRUPO_NO_EXISTE = "Esa carpeta ya no tiene pendientes: puede que se hayan vinculado o descartado."
#: BL-ALTA1: con alcance «un archivo».
MENSAJE_ARCHIVO_NO_PENDIENTE = "Ese archivo ya no está pendiente."


def _archivo_valido(archivo: str | None) -> str | None:
    """El id canónico del archivo, `""` si no hay alcance de archivo o `None` si lo que llegó no es un id."""
    texto = (archivo or "").strip()
    if not texto:
        return ""
    try:
        return str(UUID(texto))
    except ValueError:
        return None
MENSAJE_BORRADOR_NO_VALE = ("No se ha podido reconstruir lo que habías marcado y escrito en esa página, así que se muestra "
                            "sin ello. Ese borrador no cuenta como una revisión válida.")


#: Lectura del resultado guardado (U19, ficha §7.2). Tres textos, tres estados; ninguno inventa éxito ni reintento.
MENSAJE_REFERENCIA_NO_VALE = "Esta referencia no es válida. No se ha cambiado nada."
MENSAJE_RESULTADO_VENCIDO = (
    "Ha vencido el plazo para consultar este resultado. Que ya no se muestre no deshace la vinculación: revisa la "
    "carpeta para ver su estado actual.")
MENSAJE_RESULTADO_NO_ENCONTRADO = (
    "No se encuentra el resultado de esta vinculación. No se sabe si se aplicó: no lo des por hecho ni por fallido. "
    "Revisa la carpeta para ver qué hay vinculado.")


def reloj() -> float:
    """El instante actual. Una función aparte para poder fijarlo en las pruebas del vencimiento."""
    return time.time()


ACCIONES = ("marcar_todos", "desmarcar_todos", "marcar_titulo")

#: BL-INT12 R8: por qué un archivo que se puede marcar no entró con los de su serie. Se dice el primero que se cumpla.
POR_QUE_QUEDA_FUERA: dict[str, str] = {
    "titulo_distinto": "Su título no es el de la serie.",
    "anio_discrepa": "Su año no cuadra con la serie.",
    "calificador_de_carpeta": "La carpeta dice algo que la serie no recoge.",
    NUMERO_FUERA_DE_LA_FUENTE: "Su número no figura en la lista de Comic Vine.",
}
OTRO_VOLUMEN = "Dice otro volumen."

#: Los impedimentos del servicio (códigos) dichos en llano, para «Otros motivos». Un código que no esté aquí NO se enseña:
#: nunca sale un identificador interno (U20, criterio 4).
MOTIVOS_LEGIBLES: dict[str, str] = {
    "ya_vinculado": "ya está vinculado a una serie",
    "en_curso": "tiene una asignación en curso",
    "origen_no_encontrado": "no hay ningún archivo en su ruta registrada",
    "origen_no_verificable": "no se pudo comprobar el archivo",
    "requiere_numero": "falta el número",
    "numero_repetido_en_el_grupo": "otro archivo marcado tiene el mismo número",
    "colision_de_edicion": "ese número ya existe como otra edición",
    "numero_ambiguo": "la serie tiene más de un número así",
    "numero_ya_existe": "ese número ya tiene un archivo vinculado",
    "es_pack": "es un pack de varios números",
    "es_especial": "es una publicación especial sin número de grapa",
}


TRADICIONES_ES = {
    "american": "Grapa americana", "franco_belgian": "Franco-belga (BD)", "manga": "Manga",
    "tebeo": "Tebeo español", "fumetti": "Fumetti", "manhwa": "Manhwa",
    "manhua": "Manhua", "british": "Británico", "other": "Otra",
}
FUENTES_ES = {
    "comic_vine": "Comic Vine", "anilist": "AniList", "tebeosfera": "Tebeosfera",
    "gcd": "GCD", "comicinfo_xml": "ComicInfo del archivo", "manual": "Alta a mano",
}


def motivos_legibles(codigos: list[str]) -> list[str]:
    return [MOTIVOS_LEGIBLES[c] for c in codigos if c in MOTIVOS_LEGIBLES]


#: El formato de una publicación (`IssueFormat`) dicho como lo dice el coleccionista. El texto del servicio lo cita por
#: su valor interno («otra edición (single_issue)»); aquí se traduce, no se cambia el contrato.

_FORMATO_EN_TEXTO = re.compile(r"\b(" + "|".join(FORMATOS_LEGIBLES) + r")\b")


def texto_legible(texto: str | None) -> str:
    """El texto del servicio sin identificadores internos de formato. El resto del texto no se toca."""
    return _FORMATO_EN_TEXTO.sub(lambda m: FORMATOS_LEGIBLES[m.group(1)], texto or "")


def texto_de_la_pagina(pagina) -> str | None:
    """El detalle de la paginación, dicho aquí con los números del servicio. No se usa `pagina.texto` del servicio:
    es un texto del contrato (también lo lee la API) y habla del «token»."""
    if not (pagina.hay_mas or pagina.cursor):
        return None
    return (f"Este grupo tiene {pagina.en_el_grupo} archivos; esta página muestra del {pagina.desde} al "
            f"{pagina.hasta} (máximo {pagina.maximo} por página, por nombre). Lo que marques y los números que "
            "escribas valen solo para esos archivos.")


def _plural(n: int, uno: str, varios: str) -> str:
    return f"{n} {uno if n == 1 else varios}"


SIN_NADA_QUE_MARCAR = "No hay ningún archivo más que se pueda marcar en esta página."


def _frase_marcados(n: int) -> str:
    return "Se marcó 1 archivo que se puede vincular." if n == 1 else f"Se marcaron {n} archivos que se pueden vincular."


def _frase_repetidos(n: int) -> str:
    if n == 1:
        return "1 archivo comparte el número con otro y no se marcó: decide tú cuál de los dos."
    return f"{n} archivos comparten el número con otro y no se marcaron: marca tú el que quieras de cada grupo."


def _frase_cambiados(n: int) -> str:
    if n == 1:
        return "1 archivo marcado cambió al revisarlo y ya no se puede vincular: mira su motivo."
    return f"{n} archivos marcados cambiaron al revisarlos y ya no se pueden vincular: mira el motivo de cada uno."


@dataclass
class Borrador:
    """Lo que la persona ha marcado y escrito en UNA página. Solo decisiones suyas: el servicio las valida cada vez."""
    marcados: list[str] = field(default_factory=list)
    numeros: dict[str, str] = field(default_factory=dict)
    desde: int = 0
    hasta: int = 0
    #: BL-ASIS1: formato elegido para la revisión; vacío, según el nombre de cada archivo.
    formato: str = ""

    def vacio(self) -> bool:
        return not self.marcados and not self.numeros

    def a_json(self) -> dict:
        datos = {"marcados": self.marcados, "numeros": self.numeros, "desde": self.desde, "hasta": self.hasta}
        if self.formato:
            datos["formato"] = self.formato
        return datos


def _es_uuid(valor: object) -> bool:
    try:
        UUID(str(valor))
        return True
    except ValueError:
        return False


def leer_propuestos(crudo: str) -> list[str]:
    """Lee identificadores informativos sin darles autoridad sobre la vinculación."""
    try:
        datos = json.loads(crudo)
    except (ValueError, TypeError):
        return []
    if not isinstance(datos, list) or len(datos) > MAX_IDS_POR_BORRADOR:
        return []
    return list(dict.fromkeys(i for i in datos if isinstance(i, str) and _es_uuid(i)))


def leer_borradores(crudo: str) -> dict[str, Borrador]:
    """El campo oculto `borradores`. Se lee con desconfianza: lo que no tenga la forma exacta se descarta entero (un
    borrador perdido es preferible a uno inventado), y lo que quede solo son ids y textos que el servicio revalida."""
    if not crudo:
        return {}
    try:
        datos = json.loads(crudo)
    except ValueError:
        return {}
    if not isinstance(datos, dict) or len(datos) > MAX_PAGINAS_CON_BORRADOR:
        return {}
    salida: dict[str, Borrador] = {}
    for clave, b in datos.items():
        if not isinstance(clave, str) or not isinstance(b, dict):
            continue
        marcados, numeros = b.get("marcados"), b.get("numeros")
        desde, hasta = b.get("desde", 0), b.get("hasta", 0)
        if not (isinstance(marcados, list) and isinstance(numeros, dict)):
            continue
        if len(marcados) > MAX_IDS_POR_BORRADOR or len(numeros) > MAX_IDS_POR_BORRADOR:
            continue
        if not all(isinstance(i, str) and _es_uuid(i) for i in marcados):
            continue
        if not all(isinstance(k, str) and _es_uuid(k) and isinstance(v, str) for k, v in numeros.items()):
            continue
        if not all(isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in (desde, hasta)):
            continue
        salida[clave] = Borrador(sorted(set(marcados)), dict(numeros), desde, hasta,
                                 formato_de_borrador(b.get("formato")))
    return salida


def leer_estado_de_la_pagina(formulario) -> Borrador:
    """Lo que la persona ha dejado en la página que ve: los archivos marcados y SOLO los números que ha tocado.

    Un número cuenta como suyo si el campo ya venía de ella (`numero_origen = persona`) o si ha cambiado respecto de
    lo que se le propuso (`numero_base`). Lo demás es la propuesta del nombre y no se reenvía como si lo hubiera
    escrito: así no cambia su origen en la vista siguiente. Vaciar el campo lo elimina de la propuesta."""
    marcados = sorted({v for v in formulario.getlist("marcar") if isinstance(v, str) and _es_uuid(v)})
    numeros: dict[str, str] = {}
    for nombre in formulario:
        if not nombre.startswith("numero:"):
            continue
        fid = nombre[len("numero:"):]
        if not _es_uuid(fid):
            continue
        valor = str(formulario.get(nombre, "")).strip()
        base = str(formulario.get(f"numero_base:{fid}", "")).strip()
        origen = str(formulario.get(f"numero_origen:{fid}", ""))
        if origen == "persona" or valor != base:
            numeros[fid] = valor
    # Se lee tal cual: si no está en la lista, `_revisar` lo dice y no deja token.
    return Borrador(marcados, numeros, formato=str(formulario.get("formato", ""))[:40])


def separar_numeros_no_validos(numeros: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """(números que el servicio aceptará, ids con un número que no cumple su regla). Se usa la regla del servicio, no
    una copia: un número demasiado largo o con saltos de línea no se aplica y se avisa, sin perder el resto."""
    buenos: dict[str, str] = {}
    malos: list[str] = []
    for fid, valor in numeros.items():
        try:
            VistaPreviaDeVinculacion._numero_valido(valor)
        except NumeroNoValidoError:
            malos.append(fid)
        else:
            buenos[fid] = valor
    return buenos, malos


MENSAJE_FORMATO_NO_VALE = "Ese formato no es válido: elige uno de la lista."


def _sin_cache(resp: HTMLResponse) -> HTMLResponse:
    resp.headers["Cache-Control"] = "no-store"
    return resp


def por_que_queda_fuera(r: RespuestaVinculacion) -> dict[str, str]:
    """BL-INT12 R8: id → motivo, solo para los archivos que tienen uno."""
    grupo = getattr(r, "_titulo_del_grupo", None)
    salida: dict[str, str] = {}
    for a in r.archivos:
        codigos = {c.codigo for c in a.conflictos if c.severidad == "conflicto"}
        motivo = next((texto for codigo, texto in POR_QUE_QUEDA_FUERA.items() if codigo in codigos), None)
        if motivo is None and grupo is not None and grupo.otro_volumen(a.id):
            motivo = OTRO_VOLUMEN
        if motivo:
            salida[a.id] = motivo
    return salida


def _contexto_de_la_revision(r: RespuestaVinculacion, cursor_actual: str, otros: dict[str, Borrador],
                             avisos: list[str], accion: dict | None = None,
                             borrador_guardado=None, formato: str = "") -> dict:
    por_id = {a.id: a for a in r.archivos}
    pendientes = [
        {"clave": k, "desde": b.desde, "hasta": b.hasta, "n_marcados": len(b.marcados), "n_numeros": len(b.numeros)}
        for k, b in sorted(otros.items(), key=lambda kv: (kv[1].desde, kv[0])) if not b.vacio()]
    incluidos = [a for a in r.archivos if a.incluido_en_token]
    excluidos = [a for a in r.archivos if a.marcado and not a.marcable]
    return {
        "r": r, "cursor_actual": cursor_actual or INICIO, "inicio": INICIO, "avisos": avisos,
        "nombres_de": lambda ids: [por_id[i].nombre for i in ids if i in por_id],
        "borradores_json": json.dumps({k: b.a_json() for k, b in otros.items() if not b.vacio()}, ensure_ascii=False),
        "pendientes": pendientes, "incluidos": incluidos, "excluidos": excluidos, "limite": LIMITE_ARCHIVOS,
        "archivos_por_id": {a.id: a for a in r.archivos},
        "n_marcados": sum(1 for a in r.archivos if a.marcado),
        "n_incluidos": len(incluidos),
        "n_bloqueados": sum(1 for a in r.archivos if a.marcado and not a.marcable),
        "motivos_legibles": motivos_legibles, "texto_de_la_pagina": texto_de_la_pagina(r.pagina), "accion": accion,
        "formatos": FORMATOS_LEGIBLES, "tradiciones": TRADICIONES_ES, "fuentes": FUENTES_ES,
        "url_reabrir_vista": RUTA,
        "texto_legible": texto_legible,
        "hay_que_marcar": any(a.marcable and not a.marcado for a in r.archivos),
        "hay_marcados": any(a.marcado for a in r.archivos),
        "borrador_guardado": borrador_guardado,
        "formato": formato,
        "por_titulo": elegibles_por_titulo(r), "titulo_del_grupo": getattr(r, "_titulo_del_grupo", None),
        "por_que_fuera": por_que_queda_fuera(r),
    }


async def _revisar(request: Request, db: AsyncSession, clave: str, series_id: str, *, estado: Borrador,
                   cursor: str, otros: dict[str, Borrador], avisos: list[str], pagina_completa: bool,
                   accion: str = "", borrador_guardado=None, preparar: bool = False,
                   vista: str = "resumen", foco: str = "", propuestos: list[str] | None = None,
                   enfocar_resumen: bool = False, archivo: str = "") -> HTMLResponse:
    """Pide la vista previa al servicio y la pinta. Un fallo recuperable se explica; nunca deja un token a la vista.
    `archivo` acota la revisión y el contexto firmado a un solo archivo de la carpeta.
    """
    secreto = get_settings().secret_key
    plantilla = "asistente_vinculacion.html" if pagina_completa else "_vinculacion_revision.html"
    id_ = _archivo_valido(archivo)
    base = {"clave": clave, "archivo": id_ or "", "series_id": series_id}
    if not secreto:
        return _sin_cache(templates.TemplateResponse(request, plantilla, {**base, "r": None, "error": MENSAJE_SIN_CLAVE}))
    if not clave or not _es_uuid(series_id):
        return _sin_cache(templates.TemplateResponse(
            request, plantilla, {**base, "r": None, "error": MENSAJE_SERIE_NO_VALIDA}))
    contexto = contexto_de_alcance(clave, id_ or None)
    if id_ is None or len(contexto) > MAX_CLAVE_GRUPO:
        return _sin_cache(templates.TemplateResponse(
            request, plantilla, {**base, "archivo": "x", "r": None, "error": MENSAJE_ARCHIVO_NO_PENDIENTE}))
    # Sin borradores en el alcance de un archivo: no hay otras páginas ni nada guardado que mezclar.
    if id_:
        otros, borrador_guardado = {}, None
    servicio = VistaPreviaDeVinculacion(db, secret=secreto)
    numeros, malos = separar_numeros_no_validos(estado.numeros)
    avisos = list(avisos)
    if malos:
        avisos.append(f"{len(malos)} número(s) no se han aplicado: tienen más de 20 caracteres o saltos de línea.")
        # Una actualización incompleta no puede mostrar un formulario de confirmación.
        vista = "editor"
    resultado_accion: dict | None = None
    propuesta_original = {}
    formato = formato_de_borrador(estado.formato)
    formato_malo = bool(estado.formato) and not formato
    if formato_malo:
        avisos.append(MENSAJE_FORMATO_NO_VALE)
        vista = "editor"
    try:
        r = None
        if preparar and not id_ and not cursor and not borrador_guardado:
            r = await servicio.previsualizar(
                contexto, UUID(series_id), numeros=numeros, marcados=set(estado.marcados), cursor=None,
                formato=formato)
            if not r.pagina.hay_mas and r.pagina.en_el_grupo <= LIMITE_ARCHIVOS:
                propuestos = propuesta_inicial(r)
                if propuestos:
                    propuesta_original = servicio.instantanea_de_propuesta(r, set(propuestos))
                    estado.marcados = list(propuestos)
                    r = None
        if accion == "desmarcar_todos":
            quitadas = len(estado.marcados)
            estado.marcados = []
            resultado_accion = {"accion": accion, "n": quitadas, "tipo": "info" if quitadas else "nota", "texto": (
                f"Se quitaron las marcas de {_plural(quitadas, 'archivo', 'archivos')} de esta página."
                if quitadas else "No había ningún archivo marcado en esta página.")}
        elif accion in ("marcar_todos", "marcar_titulo"):
            # Se evalúa la página como está y se marca solo lo que el servicio da por marcable (ni bloqueados ni otras
            # páginas); después se vuelve a evaluar con esas marcas, que es lo que se pinta.
            antes = await servicio.previsualizar(
                contexto, UUID(series_id), numeros=numeros, marcados=set(estado.marcados), cursor=cursor or None,
                formato=formato)
            elegidos, repetidos = ((elegibles_por_titulo(antes), 0) if accion == "marcar_titulo"
                                   else elegibles_para_marcar_todos(antes))
            estado.marcados = sorted(set(estado.marcados) | set(elegidos))
        if r is None:
            opciones_propuesta = {"propuesta_original": propuesta_original} if propuesta_original else {}
            r = await servicio.previsualizar(
                contexto, UUID(series_id), numeros=numeros, marcados=set(estado.marcados), cursor=cursor or None,
                formato=formato, **opciones_propuesta)
        if accion == "marcar_titulo":
            # BL-INT12 R6 y R10: el resumen ya dice cuántos hay listos; aquí solo se avisa de lo que no salió.
            perdidas = len(set(elegidos) - {a.id for a in r.archivos if a.incluido_en_token})
            if not elegidos:
                avisos.append(SIN_NADA_QUE_MARCAR)
            elif perdidas:
                avisos.append(_frase_cambiados(perdidas))
        if accion == "marcar_todos":
            # El recuento sale de la evaluación FINAL del servicio, no de lo que se pretendía marcar: una marca que
            # acabara bloqueada no se cuenta como «se pueden vincular» ni se deja caer en silencio.
            vinculables = {a.id for a in r.archivos if a.incluido_en_token}
            logradas = [i for i in elegidos if i in vinculables]
            perdidas = len(elegidos) - len(logradas)
            partes = [_frase_marcados(len(logradas)) if logradas
                      else SIN_NADA_QUE_MARCAR]
            if repetidos:
                partes.append(_frase_repetidos(repetidos))
            if perdidas:
                partes.append(_frase_cambiados(perdidas))
            resultado_accion = {"accion": accion, "n": len(logradas), "repetidos": repetidos,
                                "tipo": "ok" if logradas and not perdidas else "amber" if perdidas else "info",
                                "texto": " ".join(partes)}
    except GrupoNoEncontradoError:
        return _sin_cache(templates.TemplateResponse(
            request, plantilla, {**base, "r": None,
                                 "error": MENSAJE_ARCHIVO_NO_PENDIENTE if id_ else MENSAJE_GRUPO_NO_EXISTE}))
    except SerieElegidaNoExisteError:
        return _sin_cache(templates.TemplateResponse(
            request, plantilla, {**base, "r": None, "error": MENSAJE_SERIE_NO_EXISTE}))
    except (ArchivoAjenoError, CursorNoValidoError):
        # Lo que había en esa página ya no encaja con el grupo (se vinculó, se movió…): se muestra la página limpia y
        # se dice. El borrador no se presenta como una revisión válida.
        try:
            r = await servicio.previsualizar(contexto, UUID(series_id), formato=formato)
        except (GrupoNoEncontradoError, SerieElegidaNoExisteError):
            return _sin_cache(templates.TemplateResponse(
                request, plantilla, {**base, "r": None,
                                     "error": MENSAJE_ARCHIVO_NO_PENDIENTE if id_ else MENSAJE_GRUPO_NO_EXISTE}))
        avisos.append(MENSAJE_BORRADOR_NO_VALE)
        cursor = ""
        resultado_accion = None            # la página que se pidió ya no vale: no se cuenta una acción sobre otra
    if formato_malo:
        # BL-ASIS1 R4: se enseña la revisión según el nombre, pero sin nada que confirmar.
        r = r.model_copy(update={
            "token": None, "motivo_sin_token": MENSAJE_FORMATO_NO_VALE,
            "archivos": [a.model_copy(update={"incluido_en_token": False}) for a in r.archivos]})
    ctx = _contexto_de_la_revision(r, cursor, otros, avisos, resultado_accion, borrador_guardado, formato)
    # Un propuesto que se fue a otra página sigue visible con su motivo; los marcados de otras
    # páginas sin relación con esta preparación no se mezclan en el resumen.
    archivos_pagina = [a for a in r.archivos
                       if a.estado != "fuera_de_la_pagina" or a.id in propuesta_original]
    ids_pagina = {a.id for a in archivos_pagina}
    propuestos = [i for i in (propuestos or []) if i in ids_pagina and _es_uuid(i)]
    fuera = [a for a in archivos_pagina if a.id in propuestos and a.marcable and not a.marcado
             and not a.incluido_en_token]
    fuera_ids = {a.id for a in fuera}
    dudas = [a for a in archivos_pagina if not a.incluido_en_token and a.id not in fuera_ids]
    ctx.update({"vista": vista if vista == "editor" else "resumen", "foco": foco if foco in ids_pagina else "",
                "enfocar_resumen": enfocar_resumen, "propuestos_json": json.dumps(propuestos),
                "fuera": fuera, "dudas": dudas,
                "ausentes_preparacion": getattr(r, "_ausentes_preparacion", set()),
                "numeros_invalidos": {i: estado.numeros[i] for i in malos},
                "numeros_nuevos": sum(not a.issue_existente and not a.issue_id_elegida
                                       for a in ctx["incluidos"])})
    return _sin_cache(templates.TemplateResponse(request, plantilla, {**base, **ctx, "error": None}))


BORRADOR_NO_LEIDO = object()


async def _leer_borrador(db: AsyncSession, clave: str, series_id: str):
    """Distingue la ausencia de borrador de un fallo al comprobar si lo hay."""
    try:
        return await BorradoresRevision(db).obtener(clave=clave, series_id=series_id)
    except Exception as exc:  # noqa: BLE001 — un adorno no puede romper el asistente
        logger.warning("asistente.borrador_ilegible", error=type(exc).__name__)
        return BORRADOR_NO_LEIDO


@router.get("", response_class=HTMLResponse)
async def abrir(
    request: Request,
    clave: str = Query(..., min_length=1, max_length=MAX_CLAVE_GRUPO),
    series_id: str = Query(default="", max_length=64),
    cursor: str = Query(default="", max_length=LIMITE_CURSOR),
    preparar: bool = Query(default=False),
    formato: str = Query(default="", max_length=40),
    archivo: str = Query(default="", max_length=64),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Abre la preparación para un grupo y una serie LOCAL. Todo empieza sin marcar; no escribe nada. `cursor` (opcional)
    es la posición de la página a la que se vuelve tras una confirmación: un cursor que no vale da la primera página.
    Con `archivo` (BL-ALTA1) la revisión es solo de ese archivo y no hay borradores.
    """
    guardado = None if archivo.strip() else await _leer_borrador(db, clave, series_id)
    ilegible = guardado is BORRADOR_NO_LEIDO
    avisos = ["No se pudo comprobar si hay una revisión guardada. Inténtalo de nuevo antes de preparar otra."] if ilegible else []
    return await _revisar(request, db, clave, series_id, estado=Borrador(formato=formato), cursor=cursor, otros={},
                          avisos=avisos, pagina_completa=True,
                          borrador_guardado=None if ilegible else guardado,
                          preparar=preparar and not ilegible, archivo=archivo,
                          vista="editor" if archivo.strip() else "resumen")


@router.get("/reabrir", response_class=HTMLResponse)
async def reabrir(
    request: Request,
    clave: str = Query(..., min_length=1, max_length=MAX_CLAVE_GRUPO),
    series_id: str = Query(..., min_length=1, max_length=64),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Carga el borrador guardado y lo reevalúa; no vincula nada."""
    guardado = await _leer_borrador(db, clave, series_id)
    if guardado is None or guardado is BORRADOR_NO_LEIDO:
        aviso = ("No se pudo leer la revisión guardada. Inténtalo de nuevo."
                 if guardado is BORRADOR_NO_LEIDO else "No hay un borrador guardado o ha caducado.")
        return await _revisar(request, db, clave, series_id, estado=Borrador(), cursor="", otros={},
                              avisos=[aviso],
                              pagina_completa="hx-request" not in request.headers)
    otros = leer_borradores(json.dumps(guardado.paginas, ensure_ascii=False))
    cursor = guardado.cursor if guardado.cursor in otros else (next(iter(otros), ""))
    estado = otros.pop(cursor, Borrador())
    return await _revisar(request, db, clave, series_id, estado=estado, cursor=cursor, otros=otros,
                          avisos=["Revisión reanudada. Nada se vincula hasta que lo confirmes."],
                          pagina_completa="hx-request" not in request.headers,
                          borrador_guardado=guardado, vista="editor")


@router.post("/guardar", response_class=HTMLResponse)
async def guardar_borrador(request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    """Guarda marcas y números para después. No evalúa ni vincula nada."""
    f = await request.form()
    clave = str(f.get("clave", ""))
    series_id = str(f.get("series_id", ""))
    cursor_actual = str(f.get("cursor_actual", INICIO))
    cursor = "" if cursor_actual == INICIO else cursor_actual
    otros = leer_borradores(str(f.get("borradores", "")))
    estado = leer_estado_de_la_pagina(f)
    estado.desde, estado.hasta = _entero(f.get("pagina_desde")), _entero(f.get("pagina_hasta"))
    otros.pop(cursor, None)
    if not estado.vacio() or formato_de_borrador(estado.formato):
        otros[cursor] = estado
    paginas = {k: v.a_json() for k, v in otros.items()}
    salir = str(f.get("salir", "")) == "1"
    if salir:
        destino = ContextoCarpetas.desde(request).url("/ui/pendientes/carpetas")
        try:
            await BorradoresRevision(db).guardar(clave=clave, series_id=series_id,
                                                cursor=cursor or INICIO, paginas=paginas)
            await db.commit()
        except BorradorNoValidoError:
            return await _revisar(request, db, clave, series_id, estado=estado, cursor=cursor, otros=otros,
                                  avisos=["No se pudo guardar el borrador: los datos de esta página no son válidos."],
                                  pagina_completa=True)
        if request.headers.get("hx-request"):
            return Response(status_code=204, headers={"HX-Redirect": destino})
        return RedirectResponse(destino, status_code=303)
    try:
        guardado = await BorradoresRevision(db).guardar(
            clave=clave, series_id=series_id, cursor=cursor or INICIO, paginas=paginas)
        await db.commit()
    except BorradorNoValidoError:
        return await _revisar(request, db, clave, series_id, estado=estado, cursor=cursor, otros=otros,
                              avisos=["No se pudo guardar el borrador: los datos de esta página no son válidos."],
                              pagina_completa=True)
    aviso = (f"Borrador guardado ({guardado.total_marcados} marcado"
             f"{'s' if guardado.total_marcados != 1 else ''}). Al volver podrás reanudarlo.")
    return await _revisar(request, db, clave, series_id, estado=estado, cursor=cursor, otros=otros,
                          avisos=[aviso], pagina_completa="hx-request" not in request.headers,
                          propuestos=leer_propuestos(str(f.get("propuestos", ""))))


@router.post("/descartar", response_class=HTMLResponse)
async def descartar_borrador(request: Request, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    f = await request.form()
    clave = str(f.get("clave", ""))
    series_id = str(f.get("series_id", ""))
    try:
        await BorradoresRevision(db).borrar(clave=clave, series_id=series_id)
        await db.commit()
    except Exception as exc:  # noqa: BLE001
        logger.warning("asistente.borrador_no_borrado", error=type(exc).__name__)
        await db.rollback()
        plantilla = "_vinculacion_revision.html" if "hx-request" in request.headers else "asistente_vinculacion.html"
        return _sin_cache(templates.TemplateResponse(request, plantilla, {
            "clave": clave, "series_id": series_id, "r": None,
            "error": "No se pudo descartar el borrador. Vuelve a abrir la revisión e inténtalo de nuevo.",
        }))
    return await _revisar(request, db, clave, series_id, estado=Borrador(), cursor="", otros={},
                          avisos=["Borrador descartado."], pagina_completa="hx-request" not in request.headers)


@router.post("/revisar", response_class=HTMLResponse)
async def revisar(request: Request, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """Renueva la vista previa tras un cambio (marcar, escribir un número, cambiar de página). No confirma nada."""
    f = await request.form()
    clave = str(f.get("clave", ""))
    archivo = str(f.get("archivo", ""))
    series_id = str(f.get("series_id", ""))
    cursor_actual = str(f.get("cursor_actual", INICIO))
    cursor_actual = "" if cursor_actual == INICIO else cursor_actual
    otros = leer_borradores(str(f.get("borradores", "")))
    estado = leer_estado_de_la_pagina(f)
    estado.desde, estado.hasta = _entero(f.get("pagina_desde")), _entero(f.get("pagina_hasta"))
    quitar = str(f.get("quitar", ""))
    if _es_uuid(quitar):
        estado.marcados = [i for i in estado.marcados if i != quitar]

    # Una acción masiva vale para la página que se ve; si a la vez se cambia de página, no se aplica.
    accion = str(f.get("accion", ""))
    accion = accion if accion in ACCIONES and not f.get("ir_a") else ""
    destino = str(f.get("ir_a", "")) or (cursor_actual or INICIO)
    destino = "" if destino == INICIO else destino
    if destino != cursor_actual:
        # Se cambia de página: lo de esta queda como borrador y se recupera el de la de destino, si lo hay.
        if not estado.vacio():
            otros[cursor_actual] = estado
        else:
            otros.pop(cursor_actual, None)
        formato = estado.formato
        estado = otros.pop(destino, Borrador())
        estado.formato = formato
    else:
        otros.pop(cursor_actual, None)
    # Sin htmx (un envío normal del formulario) se devuelve la página entera, no un fragmento suelto.
    vista = str(f.get("vista", "resumen"))
    if accion:
        vista = "resumen" if accion == "marcar_titulo" else "editor"
    return await _revisar(request, db, clave, series_id, estado=estado, cursor=destino, otros=otros, avisos=[],
                          pagina_completa="hx-request" not in request.headers, accion=accion, vista=vista,
                          foco=str(f.get("foco", "")), propuestos=leer_propuestos(str(f.get("propuestos", ""))),
                          enfocar_resumen=vista != "editor", archivo=archivo)


@router.post("/elegir", response_class=HTMLResponse)
async def elegir_publicacion(request: Request, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """H1 (#183): elección explícita de una publicación local. No vincula ni crea nada.

    Reutiliza el mismo formulario que `/revisar`: conserva marcas, números, borradores y página.
    """
    f = await request.form()
    clave = str(f.get("clave", ""))
    archivo = str(f.get("archivo", ""))
    series_id = str(f.get("series_id", ""))
    cursor_actual = str(f.get("cursor_actual", INICIO))
    cursor_actual = "" if cursor_actual == INICIO else cursor_actual
    otros = leer_borradores(str(f.get("borradores", "")))
    estado = leer_estado_de_la_pagina(f)
    estado.desde, estado.hasta = _entero(f.get("pagina_desde")), _entero(f.get("pagina_hasta"))
    crudo = str(f.get("eleccion", ""))
    token, _, candidate_id = crudo.rpartition("|")
    accion_eleccion = str(f.get("accion_eleccion", ""))
    if accion_eleccion:
        objetivo = accion_eleccion.split(":", 1)[1] if ":" in accion_eleccion else accion_eleccion
        token = str(f.get(f"token_eleccion:{objetivo}", ""))
        if accion_eleccion.startswith("quitar:"):
            candidate_id = "__quitar__"
        else:
            candidate_id = str(f.get(f"candidata:{objetivo}", ""))
    secreto = get_settings().secret_key
    error = None
    aviso = None
    contexto = verificar_token_eleccion(token, secreto) if token and secreto else None
    if contexto is None:
        error = "La vista previa ha caducado. Vuelve a abrirla; no se ha cambiado nada."
    elif not candidate_id:
        error = "No se ha indicado qué publicación elegir."
    else:
        servicio = VistaPreviaDeVinculacion(db, secret=secreto)
        try:
            if candidate_id == "__quitar__":
                resultado = await servicio.quitar_eleccion(token=token)
                estado.marcados = [x for x in estado.marcados if x != contexto.file_id]
                aviso = "Se ha quitado la elección; la fila vuelve a estar como antes."
            else:
                resultado = await servicio.elegir_publicacion(token=token, candidate_id=candidate_id)
                estado.marcados = sorted(set(estado.marcados) | {contexto.file_id})
                aviso = ("Esa publicación ya estaba elegida." if resultado["estado"] == "ya_elegida"
                         else "Publicación elegida. La vinculación sigue siendo un paso aparte.")
        except ValueError as exc:
            motivos = {
                "vista_caducada": "La vista previa ha caducado. Vuelve a abrirla; no se ha cambiado nada.",
                "candidata_desaparecida": "La publicación ya no existe. Vuelve a abrir la vista previa y elige otra vez. No se ha cambiado nada.",
                "candidata_cambiada": "La publicación cambió desde que viste la vista previa. No se ha cambiado nada.",
                "candidata_no_ofrecida": "Esa publicación no estaba entre las que viste. No se ha cambiado nada.",
                "archivo_ya_vinculado": "Ese archivo ya se vinculó. La elección no se ha guardado; recarga la vista previa.",
                "archivo_no_encontrado": "El archivo ya no está. No se ha cambiado nada.",
            }
            error = motivos.get(str(exc), "No se pudo guardar la elección. No se ha cambiado nada; vuelve a intentarlo.")
    if contexto is not None:
        de_la_carpeta, del_archivo = separar_alcance(contexto.clave)
        return await _revisar(request, db, clave or de_la_carpeta, series_id or contexto.series_id,
                              estado=estado, cursor=cursor_actual, otros=otros,
                              avisos=[x for x in (aviso, error) if x],
                              pagina_completa="hx-request" not in request.headers, vista="editor",
                              propuestos=leer_propuestos(str(f.get("propuestos", ""))),
                              archivo=archivo or del_archivo or "")
    consulta = {"clave": clave, "series_id": series_id, "archivo": archivo}
    if cursor_actual:
        consulta["cursor"] = cursor_actual
    url_reabrir = RUTA + "?" + urlencode({k: v for k, v in consulta.items() if v})
    respuesta = templates.TemplateResponse(
        request, "_vinculacion_revision.html",
        {"r": None, "error": error, "url_reabrir": url_reabrir})
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


def _entero(valor: object) -> int:
    try:
        n = int(str(valor))
    except ValueError:
        return 0
    return n if n >= 0 else 0


# ── Confirmar (#120) ─────────────────────────────────────────────────────────────────────────────

#: Qué pasó con cada archivo omitido y qué se puede hacer con lo que el contrato ofrece (revisar de nuevo). El servicio
#: devuelve solo el CÓDIGO; el texto es presentación. Un código que no esté aquí no se inventa: sale con su código.
TEXTO_DE_MOTIVO: dict[str, str] = {
    "archivo_inexistente": "El archivo ya no existe: puede que se haya borrado o vinculado desde otro sitio.",
    "descartado": "Lo descartaste de la bandeja de pendientes, así que no se vincula.",
    "ya_vinculado_a_otro": "Ya estaba vinculado a otro número: no se cambia por ti.",
    "en_curso": "Tiene una asignación en curso: espera a que termine y revísalo de nuevo.",
    "origen_no_encontrado": "En la ruta registrada ya no hay ningún archivo. Si el disco no está montado, no es que haya desaparecido.",
    "origen_no_verificable": "No se pudo comprobar el archivo (permisos, lectura o disco). No significa que haya desaparecido.",
    "cambio_desde_la_vista_previa": "Cambió (tamaño o fecha) mientras revisabas: revísalo de nuevo para ver su estado actual.",
    "colision_de_edicion": "Ese número ya existe en la serie como otra edición: no se elige una por ti.",
    "numero_ambiguo": "La serie tiene más de un número así (volúmenes distintos): no se elige uno por ti.",
    "numero_ya_existe": "Ese número ya tiene un archivo vinculado en la serie: no se pisa.",
}
TEXTO_DE_MOTIVO_DESCONOCIDO = "No se pudo vincular. Revísalo de nuevo para ver su estado actual."

#: El texto de cada fallo de la confirmación, EN LLANO y por código. Los mensajes del contrato (`token`, «operación»…) son
#: de la API y no se enseñan aquí. Cada texto dice qué se sabe y qué no, y no afirma «no se ha cambiado nada» donde
#: no consta. Un código que no esté aquí sale con el texto genérico, sin su identificador.
MENSAJES_DE_FALLO: dict[str, str] = {
    "token_caducado": "La preparación caducó y no llegó a aplicarse: no se ha vinculado nada. Vuelve a revisar los "
                      "archivos y prepárala de nuevo.",
    "token_invalido": "Esta preparación no es válida, así que no se ha vinculado nada. Vuelve a revisar los archivos.",
    "la_serie_ya_no_existe": "La serie ya no existe en tu biblioteca, así que no se ha vinculado nada. Vuelve a "
                             "elegir la serie.",
    "conflicto_de_bloqueo": "Otra operación coincidió con esta y no se ha vinculado nada todavía. Puedes reintentarlo.",
    "resultado_incierto": "No se sabe si se llegó a vincular: no lo des por hecho ni por fallido. Pulsa «Comprobar el "
                          "resultado»: si ya se vinculó, verás el mismo resultado y no se duplica nada; si no, se "
                          "vinculará ahora.",
    "error_inesperado": "No se pudo completar y no se ha cambiado nada. Inténtalo de nuevo.",
}
MENSAJE_DE_FALLO_DESCONOCIDO = "No se pudo vincular. Vuelve a revisar los archivos para ver su estado actual."
MENSAJE_CADUCADO_SIN_INFORME = (
    "La preparación caducó y ya no se conserva su resultado: no se sabe si llegó a vincularse. Vuelve a revisar los "
    "archivos para ver su estado actual antes de decidir nada.")

#: Un fallo de la confirmación → (título, ¿es definitivo?, ¿se puede repetir con el MISMO token sin riesgo?). «Resultado
#: desconocido» (`resultado_incierto`) y «definitivo» se distinguen; nunca se dice que se completó sin que el servicio lo
#: haya confirmado. Repetir el mismo token es seguro: si ya se aplicó devuelve el mismo informe, si no, lo aplica.
FALLOS: dict[str, tuple[str, bool, bool]] = {
    "resultado_incierto": ("No se sabe si se llegó a vincular", False, True),
    "conflicto_de_bloqueo": ("Otra operación coincidió y no se vinculó nada todavía", False, True),
    "error_inesperado": ("No se pudo completar y no se ha cambiado nada", False, True),
    "token_caducado": ("La preparación caducó", True, False),
    "token_invalido": ("La preparación no es válida", True, False),
    "la_serie_ya_no_existe": ("La serie ya no existe", True, False),
}


def _contexto_de_la_confirmacion(token: str) -> dict:
    """Serie y grupo SALEN DEL TOKEN firmado (no de campos que reenvíe el navegador). Con el token inválido no hay nada."""
    secreto = get_settings().secret_key
    firmado = verificar_token_vinculacion(token, secreto, ignorar_caducidad=True) if secreto else None
    if firmado is None:
        return {"clave": "", "archivo": "", "series_id": ""}
    clave, archivo = separar_alcance(firmado.clave)      # con alcance «un archivo» (BL-ALTA1) el token lleva los dos
    return {"clave": clave, "archivo": archivo or "", "series_id": firmado.series_id}


async def _titulo_de_la_serie(db: AsyncSession, series_id: str) -> str | None:
    if not _es_uuid(series_id):
        return None
    fila = (await db.execute(select(Series.title, Series.start_year).where(Series.id == UUID(series_id)))).first()
    if fila is None:
        return None
    return f"{fila[0]} ({fila[1]})" if fila[1] else fila[0]


@router.post("/confirmar", response_class=HTMLResponse)
async def confirmar(
    request: Request,
    token: str = Form(..., min_length=1, max_length=MAX_TOKEN_VINCULACION),
    cursor_actual: str = Form(default=INICIO, max_length=LIMITE_CURSOR),
    pagina_desde: str = Form(default="", max_length=10),
    pagina_hasta: str = Form(default="", max_length=10),
    formato: str = Form(default="", max_length=40),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Confirma el lote de UNA página con SU token. Es la única acción de este asistente que escribe, y solo ocurre
    aquí: abrir, revisar o paginar no la ejecutan. El token se envía tal cual al servicio: no se reconstruye nada."""
    contexto = _contexto_de_la_confirmacion(token)
    base = {**contexto, "cursor_actual": cursor_actual, "inicio": INICIO,
            "pagina": f"{_entero(pagina_desde)}–{_entero(pagina_hasta)}" if _entero(pagina_hasta) else None,
            # BL-ASIS1: solo para volver a la revisión; lo que se vincula lleva su formato firmado en el token.
            "formato": formato_de_borrador(formato)}
    es_htmx = "hx-request" in request.headers
    plantilla = "asistente_vinculacion.html" if not es_htmx else "_vinculacion_resultado.html"
    base["titulo_serie"] = await _titulo_de_la_serie(db, contexto["series_id"])
    base.update({"oob_cabecera": es_htmx, "foco_resultado": es_htmx})
    def pagina_de_fallo(codigo: str, mensaje: str) -> HTMLResponse:
        titulo, definitivo, repetible = FALLOS.get(codigo, ("No se pudo vincular", True, False))
        return _sin_cache(templates.TemplateResponse(request, plantilla, {
            **base, "resultado": True, "fallo": {"codigo": codigo, "titulo": titulo, "mensaje": mensaje,
                                                   "definitivo": definitivo, "repetible": repetible}, "token": token,
            "r": None, "error": None}))

    try:
        r = await ejecutar_vinculacion(db, token)
    except HTTPException as e:
        d = e.detail if isinstance(e.detail, dict) else {"codigo": "error_inesperado", "mensaje": str(e.detail)}
        codigo = str(d.get("codigo", "error_inesperado"))
        mensaje = (MENSAJE_CADUCADO_SIN_INFORME if codigo == "token_caducado" and d.get("puede_haberse_aplicado")
                   else MENSAJES_DE_FALLO.get(codigo, MENSAJE_DE_FALLO_DESCONOCIDO))
        if codigo not in MENSAJES_DE_FALLO:
            logger.warning("vinculacion.fallo_sin_texto", codigo=codigo)
        return pagina_de_fallo(codigo, mensaje)
    try:
        secreto = get_settings().secret_key
        firmado = verificar_token_vinculacion(token, secreto, ignorar_caducidad=True) if secreto else None
        ref = None
        if firmado is not None:
            # El plazo cuenta desde la FIRMA del token de vinculación, no desde ahora: repetir la confirmación emite la
            # misma referencia con el mismo vencimiento (no reinicia las 24 horas).
            ref = crear_referencia_de_resultado(
                firmado.clave, firmado.series_id, firmado.operacion, firma=firmado.caduca - TTL_SEGUNDOS,
                plazo_s=RETENCION_HORAS * 3600, secret=secreto)
        return _sin_cache(templates.TemplateResponse(request, plantilla, {
            **base, "resultado": True, "fallo": None, "r": r, **_contexto_del_informe(r), "error": None,
            "token": token, "ref": ref, "ruta_resultado": RUTA + "/resultado",
            "oob_cabecera": "hx-request" in request.headers}))
    except Exception as e:
        # B-1 (#116): el `commit` YA se hizo y falló preparar o pintar el informe. No se sabe qué llegó a la persona, y
        # no se puede decir «no se ha cambiado nada»: es el mismo «resultado incierto» de siempre, repetible con el
        # mismo token (devuelve el informe guardado, no duplica). Al registro, solo el tipo; a la página, nada de la excepción.
        logger.error("vinculacion.presentacion_fallida", tipo=type(e).__name__)
        return pagina_de_fallo("resultado_incierto", MENSAJES_DE_FALLO["resultado_incierto"])


def _contexto_del_informe(r) -> dict:
    """El informe guardado, agrupado y dicho en llano (lo comparten el resultado inmediato y su lectura posterior)."""
    informe = r.resultado
    nombres = r.presentacion.nombres_actuales
    grupos: dict[str, list[dict]] = {"vinculado": [], "ya_estaba_vinculado": [], "omitido": []}
    for a in informe.archivos:
        grupos[a.estado].append({
            "id": a.id, "nombre": nombres.get(a.id, "(archivo que ya no está en la lista)"), "numero": a.numero,
            "motivo": a.motivo, "creado": a.issue_creado,
            "texto": (TEXTO_DE_MOTIVO.get(a.motivo, TEXTO_DE_MOTIVO_DESCONOCIDO)
                      if a.estado == "omitido" and a.motivo else None)})
        if a.estado == "omitido" and a.motivo and a.motivo not in TEXTO_DE_MOTIVO:
            logger.warning("vinculacion.motivo_sin_texto", motivo=a.motivo)
    return {"informe": informe, "grupos": grupos}


@router.get("/resultado", response_class=HTMLResponse)
async def resultado_guardado(
    request: Request, ref: str = Query(..., min_length=1, max_length=2 * MAX_TOKEN_VINCULACION),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Vuelve a mostrar el resultado de una vinculación YA hecha, SOLO LEYENDO (U19, ficha §7.2): nunca confirma, reintenta,
    purga, escribe ni emite una referencia nueva. Orden de las comprobaciones (se corta en la primera que aplica):
    1) integridad y contexto de la referencia, sin reloj ni base; 2) vencimiento (`ahora >= vence`), haya o no fila;
    3) solo si sigue vigente, el comprobante: encontrado, de otra serie o ausente."""
    # Excepción del PO (§6.4): este resultado se puede reabrir desde un enlace de 24 h sin la
    # lista delante; el filtro no forma parte de él y sus vueltas no deben propagar el contexto,
    # aunque la URL traiga esos parámetros.
    request.state.sin_contexto_carpetas = True
    secreto = get_settings().secret_key
    referencia = verificar_referencia_de_resultado(ref, secreto) if secreto else None
    plantilla = "asistente_resultado_guardado.html"
    if referencia is None:
        return _sin_cache(templates.TemplateResponse(request, plantilla, {
            "estado": "no_valida", "mensaje": MENSAJE_REFERENCIA_NO_VALE, "clave": None, "series_id": None}))
    clave_de_la_referencia, archivo_de_la_referencia = separar_alcance(referencia.clave)   # BL-ALTA1: carpeta y, si lo hay, archivo
    contexto = {"clave": clave_de_la_referencia, "archivo": archivo_de_la_referencia or "", "series_id": referencia.series_id}
    if reloj() >= referencia.vence:
        return _sin_cache(templates.TemplateResponse(request, plantilla, {
            "estado": "vencido", "mensaje": MENSAJE_RESULTADO_VENCIDO, **contexto}))
    servicio = VinculacionDeArchivos(db, secret=secreto)
    try:
        r = await servicio.leer_resultado(UUID(referencia.operacion), UUID(referencia.series_id))
    except InformeDeOtraSerieError:
        return _sin_cache(templates.TemplateResponse(request, plantilla, {
            "estado": "no_valida", "mensaje": MENSAJE_REFERENCIA_NO_VALE, "clave": None, "series_id": None}))
    if r is None:
        return _sin_cache(templates.TemplateResponse(request, plantilla, {
            "estado": "no_encontrado", "mensaje": MENSAJE_RESULTADO_NO_ENCONTRADO, **contexto}))
    base = {**contexto, "cursor_actual": INICIO, "inicio": INICIO, "pagina": None,
            "titulo_serie": await _titulo_de_la_serie(db, referencia.series_id)}
    plantilla_ok = "asistente_vinculacion.html" if "hx-request" not in request.headers else "_vinculacion_resultado.html"
    return _sin_cache(templates.TemplateResponse(request, plantilla_ok, {
        **base, "resultado": True, "fallo": None, "r": r, **_contexto_del_informe(r), "error": None, "token": None,
        "ref": ref, "ruta_resultado": RUTA + "/resultado"}))
