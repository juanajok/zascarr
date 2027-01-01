"""`listar_pendientes` (BL-IA10 §3): la cola de «Por revisar», sin rutas."""
from __future__ import annotations

from datetime import UTC
from uuid import UUID

from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from zascarr.models import File
from zascarr.services.review import ClavePendiente, ReviewService
from zascarr.tools.contrato import ArgumentosNoValidosError, Avisos, Entrada, Salida, ToolSpec
from zascarr.tools.saneado import MAX_NUMERO, Saneador
from zascarr.utils.naming import parse_comic_filename

MAX_CANDIDATAS = 5


class ListarPendientes(Entrada):
    limit: int = Field(20, ge=1, le=20)
    cursor: str | None = Field(None, max_length=100)


class Senales(Salida):
    serie: str | None
    numero: str | None
    anio: int | None
    volumen: int | None


class Candidata(Salida):
    series_id: str
    titulo: str | None
    anio: int | None


class Pendiente(Salida):
    id: str
    nombre: str | None
    senales: Senales
    candidatas: list[Candidata]


class Pendientes(Salida):
    pendientes: list[Pendiente]
    total: int
    siguiente: str | None


def _clave_completa(clave: ClavePendiente) -> bool:
    """Las que emite la herramienta llevan grupo y una fecha que la base puede representar."""
    try:
        clave.imported_at.astimezone(UTC)
    except OverflowError:
        return False
    return clave.grupo is not None


def _senales(nombre: str | None, saneador: Saneador) -> dict:
    """Se leen del nombre YA saneado, nunca de la ruta."""
    if nombre is None:
        return {"serie": None, "numero": None, "anio": None, "volumen": None}
    leido = parse_comic_filename(nombre)
    return {"serie": saneador.texto(leido.series),
            "numero": saneador.texto(leido.issue_number, MAX_NUMERO),
            "anio": leido.year, "volumen": leido.volume}


def _candidatas(metadata: object, saneador: Saneador) -> list[dict]:
    """Lee `metadata.candidates`; una entrada ilegible se omite, sin fallar."""
    crudas = metadata.get("candidates") if isinstance(metadata, dict) else None
    salida: list[dict] = []
    for cruda in crudas if isinstance(crudas, list) else []:
        try:
            ident = str(UUID(cruda["series_id"]))
            titulo = cruda["title"]
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        anio = cruda.get("start_year")
        salida.append({"series_id": ident, "titulo": saneador.texto(titulo),
                       "anio": anio if isinstance(anio, int) else None})
        if len(salida) == MAX_CANDIDATAS:
            break
    return salida


def _pendiente(archivo: File, saneador: Saneador) -> dict:
    nombre = saneador.nombre(archivo.file_name)
    return {"id": str(archivo.id), "nombre": nombre, "senales": _senales(nombre, saneador),
            "candidatas": _candidatas(archivo.metadata_, saneador)}


async def listar_pendientes(db: AsyncSession, entrada: ListarPendientes, avisos: Avisos) -> dict:
    despues = None
    if entrada.cursor is not None:
        despues = ClavePendiente.desde_texto(entrada.cursor)
        if despues is None or not _clave_completa(despues):
            raise ArgumentosNoValidosError
    pagina = await ReviewService(db).pagina_de_pendientes(despues=despues, limite=entrada.limit)
    saneador = Saneador(avisos)
    avisos.truncated = pagina.hay_siguiente
    return {"pendientes": [_pendiente(a, saneador) for a in pagina.archivos],
            "total": pagina.total,
            "siguiente": ClavePendiente.de(pagina.archivos[-1]).a_texto()
            if pagina.hay_siguiente else None}


HERRAMIENTAS = (
    ToolSpec(name="listar_pendientes", title="Tebeos por revisar",
             description="Archivos que ZascArr aún no ha asignado a un número.",
             input_model=ListarPendientes, output_model=Pendientes,
             scopes=frozenset({"pending:read"}), handler=listar_pendientes),
)
