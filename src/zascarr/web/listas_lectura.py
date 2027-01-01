"""#1080: UI de listas de lectura curadas (números concretos)."""
from __future__ import annotations

import asyncio
import re
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException as StarletteHTTPException

from zascarr.core import cbl
from zascarr.database import get_db
from zascarr.models import ReadingList
from zascarr.services import listas_cbl
from zascarr.services import listas_lectura as servicio
from zascarr.web.routes import crear_templates

logger = structlog.get_logger()
router = APIRouter(prefix="/ui/listas", tags=["ui"])
templates = crear_templates()

SIN_FICHERO = "Elige un fichero CBL."
FICHERO_GRANDE = cbl.CblDemasiadoGrandeError.mensaje
DEMASIADOS_CAMPOS = ("La lista trae demasiados campos de una vez. "
                     "Divídela en partes más pequeñas.")
LISTA_BORRADA = "La lista ya no existe."
#: Un campo por entrada del fichero más los del destino; Starlette corta en 1.000 por defecto.
MAX_CAMPOS = cbl.MAX_ENTRADAS + 100
_CAMPO_ELEGIDO = re.compile(r"issue_([1-9][0-9]{0,3})")
PISTAS = {
    1: "Mismo número en Comic Vine",
    2: "Mismo número en Comic Vine",
    3: "Misma serie, año y número",
    4: "Misma serie y número; tu serie no tiene año",
    5: "Mismo nombre, escrito distinto",
}


def _respuesta(request: Request, plantilla: str, contexto: dict,
               status: int = 200) -> HTMLResponse:
    respuesta = templates.TemplateResponse(request, plantilla, contexto, status_code=status)
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


def _hecho(request: Request, destino: str):
    """HTMX no recarga: HX-Redirect; navegación normal: 303."""
    if request.headers.get("HX-Request") == "true":
        return Response(status_code=204, headers={"HX-Redirect": destino,
                                                  "Cache-Control": "no-store"})
    return RedirectResponse(destino, status_code=303)


def _uuid(valor: str) -> UUID | None:
    try:
        return UUID(valor)
    except ValueError:
        return None


def _contador(valor: str) -> int | None:
    """Entero acotado de la URL; cualquier otra cosa no pinta aviso."""
    if re.fullmatch(r"[0-9]{1,4}", valor or "") and int(valor) <= cbl.MAX_ENTRADAS:
        return int(valor)
    return None


def _aviso_importada(n: str, f: str) -> str:
    anadidos, fuera = _contador(n), _contador(f)
    if anadidos is None or fuera is None:
        return ""
    aviso = ("Lista importada: 1 número añadido." if anadidos == 1
             else f"Lista importada: {anadidos} números añadidos.")
    if fuera == 1:
        aviso += " 1 no estaba en tu biblioteca y no se añadió."
    elif fuera:
        aviso += f" {fuera} no estaban en tu biblioteca y no se añadieron."
    return aviso


async def _indice(request: Request, db: AsyncSession, *, aviso: str = "", error: str = "",
                  destino: str = "", abrir: str = "",
                  status: int = 200) -> HTMLResponse:
    identificador = _uuid(destino)
    return _respuesta(request, "listas.html", {
        "listas": await servicio.listar(db), "aviso": aviso, "error": error,
        "destino": str(identificador) if identificador else "", "abrir": abrir}, status=status)


@router.get("", response_class=HTMLResponse)
async def indice(request: Request, guardado: str = "", destino: str = "",
                 abrir: str = "", db: AsyncSession = Depends(get_db)):
    return await _indice(request, db, destino=destino, abrir=abrir, aviso={
        "creada": "Lista creada.",
        "guardada": "Lista guardada.",
        "borrada": "Lista borrada. Los números siguen en tu biblioteca.",
    }.get(guardado, ""))


async def _leer_acotado(fichero: UploadFile) -> bytes | None:
    """El contenido, o `None` si pasa del tope. Nunca un `read()` sin tope."""
    trozos: list[bytes] = []
    total = 0
    while trozo := await fichero.read(65536):
        total += len(trozo)
        if total > cbl.MAX_BYTES:
            return None
        trozos.append(trozo)
    return b"".join(trozos)


@router.post("/importar", response_class=HTMLResponse)
async def importar(request: Request, fichero: UploadFile | None = File(None),
                   destino: str = Form(""), db: AsyncSession = Depends(get_db)):
    """Vista previa: no escribe en la BD ni en disco (R-1)."""
    async def _rechazo(texto: str, motivo: str) -> HTMLResponse:
        logger.info("listas.cbl_rechazado", motivo=motivo)
        return await _indice(request, db, error=texto, destino=destino, status=400)

    if fichero is None:
        return await _rechazo(SIN_FICHERO, "sin_fichero")
    datos = await _leer_acotado(fichero)
    if datos is None:
        return await _rechazo(FICHERO_GRANDE, "grande")
    if not datos:
        return await _rechazo(SIN_FICHERO, "vacio")
    lista_destino = None
    if destino:
        identificador = _uuid(destino)
        lista_destino = (await db.get(ReadingList, identificador)) if identificador else None
        if lista_destino is None:
            destino = ""
            return await _rechazo(LISTA_BORRADA, "destino")
    try:
        leida = await asyncio.to_thread(cbl.leer_cbl, datos)
    except cbl.CblError as exc:
        return await _rechazo(exc.mensaje, type(exc).__name__)
    resultado = await listas_cbl.vista_previa(db, leida.entradas)
    grupos = {estado: [c for c in resultado if c.estado == estado]
              for estado in (listas_cbl.ENCONTRADO, listas_cbl.CONFIRMAR,
                             listas_cbl.FALTA, listas_cbl.REPETIDO)}
    # Solo recuentos: ni el nombre del fichero ni su contenido (CLAUDE.md §5.4).
    logger.info("listas.cbl_leido", entradas=len(resultado),
                **{estado: len(casos) for estado, casos in grupos.items()})
    return _respuesta(request, "lista_importar.html", {
        "total": len(resultado), "grupos": grupos, "pistas": PISTAS,
        "nombre": leida.nombre[:servicio.NOMBRE_MAX], "destino": lista_destino,
        "listas": [] if lista_destino else await servicio.listar(db)})


@router.post("/importar/confirmar", response_class=HTMLResponse)
async def confirmar_importacion(request: Request, db: AsyncSession = Depends(get_db)):
    """Campos leídos por su nombre (R1); cualquier otro se ignora."""
    try:
        form = await request.form(max_fields=MAX_CAMPOS)
    except StarletteHTTPException as exc:
        if exc.status_code != 400 or "Too many fields" not in str(exc.detail):
            raise
        return _respuesta(request, "lista_importar.html",
                          {"solo_error": DEMASIADOS_CAMPOS}, status=400)

    def _campo(nombre: str) -> str:
        valor = form.get(nombre, "")
        return valor if isinstance(valor, str) else ""

    elegidos = sorted(
        (int(m.group(1)), valor) for clave, valor in form.items()
        if (m := _CAMPO_ELEGIDO.fullmatch(clave)) and isinstance(valor, str) and valor)
    destino = _campo("destino") or "nueva"
    if destino == "existente":
        destino = _campo("lista")
    no_estan = _campo("no_estan")
    fuera = min(int(no_estan), cbl.MAX_ENTRADAS) if re.fullmatch(r"[0-9]{1,9}", no_estan) else 0

    async def _error(texto: str) -> HTMLResponse:
        await db.rollback()
        if texto == LISTA_BORRADA:
            return await _indice(request, db, error=texto, status=400)
        return _respuesta(request, "lista_importar.html", {"solo_error": texto}, status=400)

    identificador = None
    if destino != "nueva":
        identificador = _uuid(destino)
        if identificador is None:
            return await _error(LISTA_BORRADA)
    try:
        hecho = await listas_cbl.confirmar(
            db, [valor for _, valor in elegidos], destino=identificador,
            nombre=_campo("name"), descripcion=_campo("description"))
    except servicio.ListaInvalidaError as exc:
        return await _error(str(exc))
    await db.commit()
    total_fuera = min(fuera + hecho.saltados, cbl.MAX_ENTRADAS)
    return _hecho(request, f"/ui/listas/{hecho.lista_id}?guardado=importada"
                           f"&n={hecho.anadidos}&f={total_fuera}")


def _nombre_de_descarga(nombre: str) -> str:
    """Lista blanca: sin comillas, `;` ni saltos en la cabecera (R-11)."""
    limpio = re.sub(r"[^A-Za-z0-9 _-]", "", nombre).strip()[:80].strip()
    return f"{limpio or 'lista-zascarr'}.cbl"


@router.get("/{lista_id}/exportar.cbl")
async def exportar(request: Request, lista_id: UUID, db: AsyncSession = Depends(get_db)):
    datos = await listas_cbl.libros_de_lista(db, lista_id)
    if datos is None:
        return _respuesta(request, "lista_detalle.html", {
            "lista": None, "items": [], "total": 0, "leidos": 0,
            "aviso": "", "error": LISTA_BORRADA}, status=404)
    lista, libros = datos
    contenido = await asyncio.to_thread(cbl.escribir_cbl, lista.name, libros)
    return Response(contenido, media_type="application/xml; charset=utf-8", headers={
        "Cache-Control": "no-store",
        "Content-Disposition": f'attachment; filename="{_nombre_de_descarga(lista.name)}"'})


@router.post("/nueva")
async def nueva(request: Request, name: str = Form(""), description: str = Form(""),
                db: AsyncSession = Depends(get_db)):
    try:
        lista = await servicio.crear(db, name, description)
    except servicio.ListaInvalidaError as exc:
        return _respuesta(request, "listas.html", {
            "listas": await servicio.listar(db), "aviso": "", "error": str(exc),
            "valores": {"name": name, "description": description}}, status=400)
    await db.commit()
    return _hecho(request, f"/ui/listas/{lista.id}?guardado=creada")


@router.post("/anadir")
async def anadir_a_lista(request: Request, lista_id: str = Form(""),
                         issue_id: str = Form(""), db: AsyncSession = Depends(get_db)):
    try:
        await servicio.anadir(db, UUID(lista_id), UUID(issue_id))
        await db.commit()
    except (ValueError, servicio.ListaInvalidaError):
        return _hecho(request, "/ui/series?guardado=error") if not issue_id else _hecho(
            request, f"/ui/listas/{lista_id}?error=duplicado")
    return _hecho(request, f"/ui/listas/{lista_id}?guardado=anadido")


@router.get("/opciones/{serie_id}/{issue_id}", response_class=HTMLResponse)
async def opciones(request: Request, issue_id: UUID, serie_id: UUID,
                   db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    """#1080: fragmento perezoso de «Añadir a lista» desde la ficha del número."""
    return _respuesta(request, "_lista_opciones.html", {
        "listas": await servicio.listar(db), "issue_id": str(issue_id),
        "serie_id": str(serie_id)})


@router.get("/{lista_id}", response_class=HTMLResponse)
async def detalle(request: Request, lista_id: UUID, guardado: str = "",
                  error: str = "", n: str = "", f: str = "", db: AsyncSession = Depends(get_db)):
    datos = await servicio.detalle(db, lista_id)
    if datos is None:
        return _respuesta(request, "lista_detalle.html", {
            "lista": None, "items": [], "total": 0, "leidos": 0,
            "aviso": "", "error": "La lista ya no existe."}, status=404)
    return _respuesta(request, "lista_detalle.html", {
        **datos,
        "aviso": {
            "creada": "Lista creada.",
            "guardada": "Lista guardada.",
            "anadido": "Número añadido a la lista.",
            "quitado": "Número quitado de la lista.",
            "movido": "Orden actualizado.",
            "importada": _aviso_importada(n, f),
        }.get(guardado, ""),
        "error": {
            "duplicado": "Ese número ya está en la lista.",
        }.get(error, ""),
    })


@router.post("/{lista_id}/editar")
async def editar(request: Request, lista_id: UUID, name: str = Form(""),
                 description: str = Form(""), db: AsyncSession = Depends(get_db)):
    try:
        await servicio.renombrar(db, lista_id, name, description)
        await db.commit()
    except servicio.ListaInvalidaError as exc:
        datos = await servicio.detalle(db, lista_id)
        if datos is None:
            return _respuesta(request, "lista_detalle.html", {"lista": None},
                              status=404)
        return _respuesta(request, "lista_detalle.html", {
            **datos, "aviso": "", "error": str(exc),
            "valores": {"name": name, "description": description}}, status=400)
    return _hecho(request, f"/ui/listas/{lista_id}?guardado=guardada")


@router.get("/{lista_id}/borrar", response_class=HTMLResponse)
async def confirmar_borrado(request: Request, lista_id: UUID,
                            db: AsyncSession = Depends(get_db)):
    """U50: borrar una lista no se puede deshacer; se pregunta antes."""
    datos = await servicio.detalle(db, lista_id)
    if datos is None:
        return _respuesta(request, "lista_detalle.html", {"lista": None}, status=404)
    return _respuesta(request, "lista_borrar.html", datos)


@router.post("/{lista_id}/borrar")
async def borrar(request: Request, lista_id: UUID, db: AsyncSession = Depends(get_db)):
    await servicio.borrar(db, lista_id)
    await db.commit()
    return _hecho(request, "/ui/listas?guardado=borrada")


@router.post("/{lista_id}/quitar/{issue_id}")
async def quitar(request: Request, lista_id: UUID, issue_id: UUID,
                 db: AsyncSession = Depends(get_db)):
    await servicio.quitar(db, lista_id, issue_id)
    await db.commit()
    return _hecho(request, f"/ui/listas/{lista_id}?guardado=quitado")


@router.post("/{lista_id}/mover/{issue_id}/{direccion}")
async def mover(request: Request, lista_id: UUID, issue_id: UUID, direccion: str,
                db: AsyncSession = Depends(get_db)):
    await servicio.mover(db, lista_id, issue_id, direccion)
    await db.commit()
    return _hecho(request, f"/ui/listas/{lista_id}?guardado=movido")
