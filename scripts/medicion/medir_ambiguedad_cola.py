#!/usr/bin/env python3
"""medir_ambiguedad_cola.py — BL-IA01 (#1299): pendientes que el emparejador deja ambiguos (G0).

Contrato: `docs/design/especificacion-BL-IA01.md` (ADR 0031, punto 12).

Solo lectura: toda la medición corre en UNA transacción `REPEATABLE READ, READ ONLY`, de modo que
Postgres rechaza cualquier escritura aunque el script se equivocara. Nunca lee `file_path`,
`file_name` ni `root_id`, y la salida es un JSON solo con agregados: ni nombres, ni rutas, ni
títulos, ni identificadores.

«Ambiguo» se decide por el MOTIVO que registró el emparejador al no decidir (la primera nota con un
prefijo conocido), no por la diferencia de puntuaciones: un empate con al menos dos candidatos que
siguen existiendo, o candidatos por debajo del umbral con al menos uno vigente. Las guardas de
seguridad, «sin título» y «sin número» no son dudas que una IA deba resolver con candidatos ya
calculados.

Uso en la Pi, dentro del contenedor de la app (usa su conexión a la base y su `BUILD_SHA`):

    docker exec -i zascarr-orquestador python - --umbral-numero 100 --umbral-porcentaje 15 \\
        < scripts/medicion/medir_ambiguedad_cola.py
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Awaitable, Callable, Iterable, Mapping
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

VERSION_ESQUEMA = 2

#: Prefijo de la nota que deja cada motivo (`core/matcher.py`, `services/importer.py`). El orden no
#: importa: ningún prefijo es comienzo de otro.
PREFIJOS: dict[str, str] = {
    "empate": "empate ambiguo:",
    "bajo_umbral": "ningún candidato supera umbral",
    "sin_titulo": "sin título/número tras capas 0-1",
    "sin_numero": "sin número en el nombre",
    "anual_sin_serie": "parece un anual y no hay una serie anual",
    "guarda_volumen": "volumen distinto:",
    "guarda_anio": "año incompatible:",
    "guarda_edicion": "número '",
    "guarda_coleccion": "el número '",
    "guarda_especial": "parece un especial",
    "numero_no_creado": "no se pudo crear el número al importar",
}
#: Motivos cuyo prefijo es genérico: además deben contener uno de estos fragmentos fijos.
_FRAGMENTOS_POR_MOTIVO: dict[str, tuple[str, ...]] = {
    "guarda_edicion": ("compartido entre ediciones",),
    "guarda_coleccion": ("mezcla varias", "ya tiene archivos con"),
}
#: Revisión 2 (§4.8 a): notas de una decisión que ELIGIÓ serie (`DIRECT`/`FUZZY`).
#: Cada una con el fragmento que debe contener además, si hace falta.
PREFIJOS_SERIE_ELEGIDA: tuple[tuple[str, str | None], ...] = (
    ("alias local aprendido", None),
    ("serie alternativa exacta:", None),
    ("desempatado por la carpeta:", None),
    ("desempatado por el número:", None),
    ("issue '", "no registrado en serie"),
)
FRAGMENTOS: tuple[str, ...] = (
    *(f for fs in _FRAGMENTOS_POR_MOTIVO.values() for f in fs),
    *(p for p, _ in PREFIJOS_SERIE_ELEGIDA),
    *(f for _, f in PREFIJOS_SERIE_ELEGIDA if f),
)

AMBIGUO_EMPATE = "ambiguo:empate"
AMBIGUO_BAJO_UMBRAL = "ambiguo:bajo_umbral"
SIN_DATOS = "no_evaluable:sin_datos"
DEVUELTO = "no_evaluable:devuelto"
MOTIVO_DESCONOCIDO = "no_evaluable:motivo_desconocido"
OBSOLETO = "no_evaluable:obsoleto"
SIN_CANDIDATOS = "no_ambiguo:sin_candidatos"
SUGERENCIA_ACTUAL = "no_ambiguo:sugerencia_actual"
DESFASADO = "no_evaluable:desfasado"
#: Clase intermedia de `clasificar`: la resuelve `clase_sin_titulo` con la ruta (§4.8 b).
SIN_TITULO_INTERMEDIA = "no_ambiguo:sin_titulo"
FALTA_TITULO_Y_NUMERO = "no_ambiguo:falta_titulo_y_numero"
FALTA_TITULO = "no_ambiguo:falta_titulo"
FALTA_NUMERO = "no_ambiguo:falta_numero"

CLASES: tuple[str, ...] = (
    AMBIGUO_EMPATE, AMBIGUO_BAJO_UMBRAL, SIN_CANDIDATOS, SUGERENCIA_ACTUAL,
    FALTA_TITULO_Y_NUMERO, FALTA_TITULO, FALTA_NUMERO,
    *(f"no_ambiguo:{clave}" for clave in PREFIJOS
      if clave not in ("empate", "bajo_umbral", "sin_titulo")),
    SIN_DATOS, DEVUELTO, MOTIVO_DESCONOCIDO, OBSOLETO, DESFASADO,
)

#: Agregado por tarea de G0-b (§4.8 c); lo que no está aquí va a `fuera_de_g0b`.
TAREAS: dict[str, tuple[str, ...]] = {
    "elegir_edicion": (AMBIGUO_EMPATE, AMBIGUO_BAJO_UMBRAL, "no_ambiguo:guarda_volumen",
                       "no_ambiguo:guarda_anio", "no_ambiguo:guarda_edicion"),
    "encontrar_edicion": (SIN_CANDIDATOS, FALTA_TITULO, FALTA_TITULO_Y_NUMERO),
    "identificar_numero": (FALTA_NUMERO,),
}

TRAMOS_DIFERENCIA: tuple[str, ...] = (
    "menos_de_0,05", "0,05_a_0,10", "0,10_a_0,15", "0,15_o_mas", "un_solo_candidato")

CODIGO_SIN_CONEXION = 2
CODIGO_ESTRUCTURA = 3
CODIGO_PARAMETROS = 64

MENSAJE_SIN_CONEXION = ("No se pudo conectar con la base de datos de ZascArr. "
                        "¿Está en marcha el contenedor?")
MENSAJE_ESTRUCTURA = ("La base de datos no tiene la estructura esperada; "
                      "actualiza ZascArr antes de medir.")


# ── Clasificación (función pura) ────────────────────────────────────────────────────────────────

def _uuid_normalizado(valor: object) -> str | None:
    if not isinstance(valor, str):
        return None
    try:
        return str(UUID(valor))
    except ValueError:
        return None


def _candidato_valido(candidato: object) -> bool:
    if not isinstance(candidato, dict) or _uuid_normalizado(candidato.get("series_id")) is None:
        return False
    score = candidato.get("score")
    return isinstance(score, int | float) and not isinstance(score, bool) and 0 <= score <= 1


def _motivo(notas: Iterable[object]) -> str | None:
    """La clave de la primera nota con un prefijo conocido (y sus fragmentos, si los exige)."""
    for nota in notas:
        if not isinstance(nota, str):
            continue
        for clave, prefijo in PREFIJOS.items():
            if not nota.startswith(prefijo):
                continue
            fragmentos = _FRAGMENTOS_POR_MOTIVO.get(clave)
            if fragmentos is None or any(f in nota for f in fragmentos):
                return clave
    return None


def _serie_elegida(notas: Iterable[object]) -> bool:
    for nota in notas:
        if not isinstance(nota, str):
            continue
        for prefijo, fragmento in PREFIJOS_SERIE_ELEGIDA:
            if nota.startswith(prefijo) and (fragmento is None or fragmento in nota):
                return True
    return False


def clasificar(meta: object, vigentes: Mapping[str, object]) -> str:
    """Una sola clase por pendiente, en el orden de precedencia de la especificación (§4.3).

    `vigentes` tiene como claves los `series.id` que existen hoy (en texto)."""
    if not isinstance(meta, dict) or not isinstance(meta.get("notes"), list):
        return SIN_DATOS
    candidatos = meta.get("candidates", [])
    if candidatos is None:
        candidatos = []
    if not isinstance(candidatos, list) or not all(_candidato_valido(c) for c in candidatos):
        return SIN_DATOS
    if "match_status_previo" in meta:
        return DEVUELTO
    ids = [_uuid_normalizado(c["series_id"]) for c in candidatos]
    n_vigentes = sum(1 for i in ids if i in vigentes)
    hay_obsoletos = n_vigentes < len(ids)
    motivo = _motivo(meta["notes"])
    if motivo is None:
        # Revisión 2: sin motivo de «no decidir», ¿eligió serie? (los motivos de no decidir mandan)
        if _serie_elegida(meta["notes"]) or (not meta["notes"] and ids):
            if n_vigentes >= 1:
                return SUGERENCIA_ACTUAL
            if ids:
                return OBSOLETO
        return MOTIVO_DESCONOCIDO
    if motivo == "empate":
        if n_vigentes >= 2:
            return AMBIGUO_EMPATE
        return OBSOLETO if hay_obsoletos else SIN_DATOS
    if motivo == "bajo_umbral":
        if n_vigentes >= 1:
            return AMBIGUO_BAJO_UMBRAL
        return OBSOLETO if ids else SIN_CANDIDATOS
    return f"no_ambiguo:{motivo}"


def clase_sin_titulo(file_path: str) -> str:
    """Qué falta de verdad en un «sin título» (§4.8 b): el mismo análisis que el importador.

    `parsear_nombre` usa el nombre y las dos carpetas inmediatas; no abre el archivo."""
    from pathlib import Path

    from zascarr.services import importer

    analizado, _aplicada = importer.parsear_nombre(Path(file_path), None)
    titulo = (analizado.series or "").strip()
    numero = (analizado.issue_number or "").strip()
    if not titulo and not numero:
        return FALTA_TITULO_Y_NUMERO
    if not titulo:
        return FALTA_TITULO
    if not numero:
        return FALTA_NUMERO
    return DESFASADO


def por_tarea(por_clase: Mapping[str, int]) -> dict[str, int]:
    """Recuento por tarea de G0-b; el resto, en `fuera_de_g0b`. Suma lo mismo que `por_clase`."""
    resultado = {tarea: sum(por_clase.get(c, 0) for c in clases)
                 for tarea, clases in TAREAS.items()}
    resultado["fuera_de_g0b"] = sum(por_clase.values()) - sum(resultado.values())
    return resultado


# ── Veredicto y porcentajes (funciones puras) ──────────────────────────────────────────────────

def _cumple(a: int, total: int, umbral_numero: int, umbral_porcentaje: int) -> bool:
    """Umbral D-6 con enteros: `a ≥ N` o `100·a ≥ Q·total` (sin cola no hay porcentaje)."""
    return a >= umbral_numero or (total > 0 and 100 * a >= umbral_porcentaje * total)


def veredicto_g0(*, ambiguos: int, no_evaluables: int, total: int,
                 umbral_numero: int, umbral_porcentaje: int) -> str:
    if _cumple(ambiguos, total, umbral_numero, umbral_porcentaje):
        return "alcanzado"
    if not _cumple(ambiguos + no_evaluables, total, umbral_numero, umbral_porcentaje):
        return "no_alcanzado"
    return "no_evaluable"


def porcentaje(a: int, total: int) -> str:
    """Un decimal, redondeo a la mitad hacia arriba, coma decimal. Solo para mostrar."""
    if total <= 0:
        return "0,0"
    valor = (Decimal(a) * 100 / Decimal(total)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"{valor}".replace(".", ",")


def _tramo(diferencia: float) -> str:
    d = round(diferencia, 9)
    if d < 0.05:
        return TRAMOS_DIFERENCIA[0]
    if d < 0.10:
        return TRAMOS_DIFERENCIA[1]
    if d < 0.15:
        return TRAMOS_DIFERENCIA[2]
    return TRAMOS_DIFERENCIA[3]


def agregar(metas: Iterable[dict], vigentes: Mapping[str, str | None],
            clases: Iterable[str] | None = None) -> dict[str, Any]:
    """Recuentos por clase y descriptivo de los ambiguos. Solo enteros."""
    por_clase = dict.fromkeys(CLASES, 0)
    diferencia = dict.fromkeys(TRAMOS_DIFERENCIA, 0)
    tradicion: dict[str, int] = {}
    metas = list(metas)
    clases = list(clases) if clases is not None else [clasificar(m, vigentes) for m in metas]
    for meta, clase in zip(metas, clases, strict=True):
        por_clase[clase] = por_clase.get(clase, 0) + 1
        if not clase.startswith("ambiguo:"):
            continue
        puntuaciones = sorted(
            ((c["score"], _uuid_normalizado(c["series_id"])) for c in meta.get("candidates") or []
             if _uuid_normalizado(c["series_id"]) in vigentes),
            key=lambda par: par[0], reverse=True)
        if len(puntuaciones) >= 2:
            diferencia[_tramo(puntuaciones[0][0] - puntuaciones[1][0])] += 1
        else:
            diferencia[TRAMOS_DIFERENCIA[4]] += 1
        trad = vigentes.get(puntuaciones[0][1]) or "desconocida"
        tradicion[trad] = tradicion.get(trad, 0) + 1
    return {"por_clase": por_clase,
            "descriptivo": {"diferencia": diferencia, "tradicion": dict(sorted(tradicion.items()))}}


# ── Lectura de la base de datos ─────────────────────────────────────────────────────────────────

def _url_de_la_base() -> str:
    """La misma URL que usa la app: en Compose, `database.py` la compone con la contraseña."""
    import zascarr.database

    return zascarr.database.database_url


def _sha_desplegado() -> str:
    from zascarr.config import get_settings

    return get_settings().build_sha.strip() or "desconocido"


async def medir(url: str, *, umbral_numero: int = 100, umbral_porcentaje: int = 15,
                _durante: Callable[[Any], Awaitable[None]] | None = None) -> dict[str, Any]:
    """Lee la foto en una transacción REPEATABLE READ READ ONLY y devuelve el resultado."""
    from sqlalchemy import select, text
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    from zascarr.models import File
    from zascarr.services.review import ReviewService

    motor = create_async_engine(url, poolclass=NullPool, connect_args={"timeout": 10})
    try:
        async with motor.connect() as base:
            conexion = await base.execution_options(
                isolation_level="REPEATABLE READ", postgresql_readonly=True)
            async with conexion.begin():
                solo_lectura = (await conexion.execute(
                    text("SELECT current_setting('transaction_read_only')"))).scalar_one()
                aislamiento = (await conexion.execute(
                    text("SELECT current_setting('transaction_isolation')"))).scalar_one()
                filas = (await conexion.execute(
                    select(File.id, File.metadata_["notes"], File.metadata_["candidates"],
                           File.metadata_.has_key("match_status_previo"))
                    .where(*ReviewService._condiciones_pendientes())
                )).all()
                vigentes = {str(i): t for i, t in (await conexion.execute(
                    text("SELECT id::text, tradition::text FROM series"))).all()}
                metas: list[dict[str, Any]] = []
                for _fid, notas, candidatos, devuelto in filas:
                    meta: dict[str, Any] = {}
                    if notas is not None:
                        meta["notes"] = notas
                    if candidatos is not None:
                        meta["candidates"] = candidatos
                    if devuelto:
                        meta["match_status_previo"] = True
                    metas.append(meta)
                clases = [clasificar(m, vigentes) for m in metas]
                # Revisión 2 (§4.8 b): solo de los «sin título», y solo `file_path`, en memoria.
                sin_titulo = [str(f[0]) for f, c in zip(filas, clases, strict=True)
                              if c == SIN_TITULO_INTERMEDIA]
                rutas = {str(i): r for i, r in (await conexion.execute(
                    select(File.id, File.file_path).where(File.id.in_(sin_titulo)))).all()
                         } if sin_titulo else {}
                alembic = (await conexion.execute(
                    text("SELECT version_num FROM alembic_version"))).scalar()
                if _durante is not None:
                    await _durante(conexion)
    finally:
        await motor.dispose()

    clases = [clase_sin_titulo(rutas[str(f[0])]) if c == SIN_TITULO_INTERMEDIA else c
              for f, c in zip(filas, clases, strict=True)]
    agregado = agregar(metas, vigentes, clases)
    por_clase = agregado["por_clase"]
    total = len(metas)
    ambiguos = por_clase[AMBIGUO_EMPATE] + por_clase[AMBIGUO_BAJO_UMBRAL]
    no_evaluables = sum(v for k, v in por_clase.items() if k.startswith("no_evaluable:"))
    return {
        "version_esquema": VERSION_ESQUEMA,
        "fecha_utc": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "sha_desplegado": _sha_desplegado(),
        "alembic": alembic or "desconocido",
        "garantias": {"solo_lectura": solo_lectura == "on", "aislamiento": aislamiento},
        "umbral": {"numero": umbral_numero, "porcentaje": umbral_porcentaje},
        "total": total,
        "por_clase": por_clase,
        "por_tarea": por_tarea(por_clase),
        "ambiguos": ambiguos,
        "no_evaluables": no_evaluables,
        "cotas": {"min": ambiguos, "max": ambiguos + no_evaluables,
                  "pct_min": porcentaje(ambiguos, total),
                  "pct_max": porcentaje(ambiguos + no_evaluables, total)},
        "veredicto_g0": veredicto_g0(ambiguos=ambiguos, no_evaluables=no_evaluables, total=total,
                                     umbral_numero=umbral_numero,
                                     umbral_porcentaje=umbral_porcentaje),
        "descriptivo": agregado["descriptivo"],
    }


# ── Línea de órdenes ────────────────────────────────────────────────────────────────────────────

class _ParametrosError(Exception):
    pass


class _Analizador(argparse.ArgumentParser):
    def error(self, message: str):  # noqa: D401 — argparse llama aquí ante un parámetro mal escrito
        raise _ParametrosError(message)


def _parametros(argv: list[str]) -> argparse.Namespace:
    analizador = _Analizador(
        description="Mide cuántos pendientes deja ambiguos el emparejador (G0).")
    analizador.add_argument("--umbral-numero", type=int, default=100)
    analizador.add_argument("--umbral-porcentaje", type=int, default=15)
    args = analizador.parse_args(argv)
    if args.umbral_numero < 0:
        raise _ParametrosError("--umbral-numero no puede ser negativo")
    if not 0 <= args.umbral_porcentaje <= 100:
        raise _ParametrosError("--umbral-porcentaje debe estar entre 0 y 100")
    return args


#: SQLSTATE de «falta una tabla, una columna o un esquema»: la base no está migrada.
_SQLSTATE_ESTRUCTURA = frozenset({"42P01", "42703", "3F000"})


def _es_error_de_estructura(exc: BaseException) -> bool:
    """Por el SQLSTATE, que viaja en el error del adaptador; el nombre de la clase no sirve."""
    origen = getattr(exc, "orig", None)
    codigo = getattr(origen, "sqlstate", None) or getattr(origen, "pgcode", None)
    return codigo in _SQLSTATE_ESTRUCTURA


async def main_async(argv: list[str]) -> int:
    try:
        args = _parametros(argv)
    except _ParametrosError as exc:
        print(f"Parámetro no válido: {exc}", file=sys.stderr)
        return CODIGO_PARAMETROS
    try:
        resultado = await medir(_url_de_la_base(), umbral_numero=args.umbral_numero,
                                umbral_porcentaje=args.umbral_porcentaje)
    except Exception as exc:  # noqa: BLE001 — el texto puede llevar la URL o datos: nunca se muestra
        if _es_error_de_estructura(exc):
            print(MENSAJE_ESTRUCTURA, file=sys.stderr)
            return CODIGO_ESTRUCTURA
        print(MENSAJE_SIN_CONEXION, file=sys.stderr)
        return CODIGO_SIN_CONEXION
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str]) -> int:
    return asyncio.run(main_async(argv))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
