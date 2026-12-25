#!/usr/bin/env python3
"""medir_busqueda_fuentes.py — BL-IA01b: qué resolvería un agente que busca en las fuentes (G0-b).

Contrato: `docs/design/especificacion-BL-IA01b.md`. **Sin IA.**

Para los pendientes sin serie candidata o sin título (clasificador de BL-IA01), toma una
muestra reproducible, saca un título del nombre del archivo o, si no hay, de la carpeta
inmediata, y lo busca de forma determinista en el catálogo y en las fuentes de metadatos que
el coleccionista tenga encendidas (`DiscoveryService.buscar_en`, con su cortesía). Clasifica
cada caso en lo que resolvería un botón sin IA, lo que queda para un agente y lo que no
aparece, y da el veredicto de G0-b con intervalos de Wilson.

Fase 1: la base de datos, en una transacción `REPEATABLE READ, READ ONLY` que se cierra ANTES
de salir a la red. Fase 2: las búsquedas. La salida es un JSON solo con agregados: ni nombres,
ni carpetas, ni títulos, ni resultados de las fuentes, ni identificadores.

Uso en la Pi (ver `empaquetar.py`):

    python3 scripts/medicion/empaquetar.py medir_ambiguedad_cola medir_busqueda_fuentes \\
        | ssh pi@… docker exec -i zascarr-orquestador python - --muestra 100 --semilla 1299
"""
from __future__ import annotations

import json
import math
import random
import sys
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Any

import medir_ambiguedad_cola as ia01

VERSION_ESQUEMA = 1
NOMBRE_DE_APLICACION = "zascarr-medicion-g0b"

#: Clases de origen (BL-IA01) que forman la población Q.
CLASES_ORIGEN = ("no_ambiguo:sin_candidatos", "no_ambiguo:sin_titulo")
#: Fuentes de búsqueda de series que entran en la medición (§3.3).
FUENTES = ("comic_vine", "anilist", "tebeosfera", "gcd")
_INTERRUPTOR = {"comic_vine": "comicvine_enabled", "anilist": "anilist_enabled",
                "tebeosfera": "tebeosfera_enabled", "gcd": "gcd_enabled"}

CLASES = ("en_catalogo", "claro", "varios_plausibles", "solo_parecidos", "nada",
          "sin_senal", "no_evaluable")
#: Estados de una fuente que no son una respuesta («no hay» sí lo es).
ESTADOS_SIN_RESPUESTA = frozenset({"fallo_transitorio", "limite_de_cortesia", "tope_de_tiempo",
                                   "configuracion_incompleta", "fuente_apagada"})
_Z95 = 1.959963984540054


@dataclass(frozen=True)
class Senal:
    titulo: str
    anio: int | None
    origen: str          # «nombre» o «carpeta»


@dataclass(frozen=True)
class ResultadoFuente:
    estado: str
    resultados: list[tuple[str, int | None]] = field(default_factory=list)


BuscarEn = Callable[[str, str], Awaitable[ResultadoFuente]]


# ── Funciones puras ─────────────────────────────────────────────────────────────────────────────

def poblacion(metas: Mapping[str, dict], vigentes: Mapping[str, object]) -> list[str]:
    """Los pendientes sin serie candidata o sin título, según el clasificador de BL-IA01."""
    return sorted(i for i, m in metas.items() if ia01.clasificar(m, vigentes) in CLASES_ORIGEN)


def muestra(ids: Sequence[str], n: int, semilla: int) -> list[str]:
    """Aleatoria simple sin reemplazo y reproducible; toda la población si cabe."""
    ordenados = sorted(ids)
    if len(ordenados) <= n:
        return ordenados
    # Muestreo reproducible, no criptográfico: la semilla fija es el requisito.
    return random.Random(semilla).sample(ordenados, n)  # noqa: S311


def senal(file_name: str, carpeta: str | None) -> Senal | None:
    from zascarr.core.carpetas import analizar_carpeta, es_contenedor
    from zascarr.utils.naming import parse_comic_filename

    del_nombre = parse_comic_filename(file_name)
    if del_nombre.series.strip():
        return Senal(del_nombre.series.strip(), del_nombre.year, "nombre")
    if carpeta and not es_contenedor(carpeta):
        limpia = analizar_carpeta(carpeta)
        if limpia.titulo.strip():
            return Senal(limpia.titulo.strip(), limpia.anio, "carpeta")
    return None


def coincide(titulo: str, anio: int | None, otro_titulo: str, otro_anio: int | None) -> bool:
    """Título normalizado igual y, si los dos tienen año, a ±1 (criterio del enricher)."""
    from zascarr.core.matcher import normalize_title

    norma = normalize_title(titulo or "")
    if not norma or norma != normalize_title(otro_titulo or ""):
        return False
    return anio is None or otro_anio is None or abs(anio - otro_anio) <= 1


def en_catalogo(senal_: Senal, catalogo: Sequence[tuple[str, int | None]]) -> int:
    return sum(1 for titulo, anio in catalogo if coincide(senal_.titulo, senal_.anio, titulo, anio))


def clasificar_elemento(senal_: Senal | None, n_catalogo: int,
                        por_fuente: Mapping[str, ResultadoFuente]) -> str:
    """Una sola clase, en el orden de precedencia de la especificación (§3.4)."""
    if senal_ is None:
        return "sin_senal"
    if n_catalogo == 1:
        return "en_catalogo"
    respondieron = [r for r in por_fuente.values() if r.estado not in ESTADOS_SIN_RESPUESTA]
    if not respondieron:
        return "no_evaluable"
    exactas = [sum(1 for t, a in r.resultados if coincide(senal_.titulo, senal_.anio, t, a))
               for r in respondieron]
    if any(e >= 2 for e in exactas):
        return "varios_plausibles"
    if any(e == 1 for e in exactas):
        return "claro"
    if any(r.resultados for r in respondieron):
        return "solo_parecidos"
    return "nada"


def wilson(k: int, n: int) -> tuple[float, float]:
    """Intervalo de Wilson al 95 % para k éxitos de n."""
    if n <= 0:
        return 0.0, 1.0
    p = k / n
    z2 = _Z95 * _Z95
    centro = (p + z2 / (2 * n)) / (1 + z2 / n)
    margen = _Z95 * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    inf = 0.0 if k == 0 else max(0.0, centro - margen)
    sup = 1.0 if k == n else min(1.0, centro + margen)
    return inf, sup


def veredicto_g0b(*, tamano_q: int, total_cola: int, inf_min: float, sup_max: float,
                  umbral_numero: int, umbral_porcentaje: int) -> str:
    """Umbral D-6 sobre la cola completa, con la estimación por abajo y por arriba."""
    a_min = math.floor(tamano_q * inf_min + 1e-9)
    a_max = math.ceil(tamano_q * sup_max - 1e-9)
    if ia01._cumple(a_min, total_cola, umbral_numero, umbral_porcentaje):
        return "alcanzado"
    if not ia01._cumple(a_max, total_cola, umbral_numero, umbral_porcentaje):
        return "no_alcanzado"
    return "no_evaluable"


# ── Búsquedas (fase 2, sin base de datos) ───────────────────────────────────────────────────────

async def buscar(elementos: Sequence[Senal | None], fuentes: Sequence[str], buscar_en: BuscarEn, *,
                 tope_s: float, reloj: Callable[[], float] = time.monotonic,
                 tiempos: dict[str, float] | None = None) -> list[dict[str, ResultadoFuente]]:
    """Una consulta por fuente y elemento, en serie (la cortesía la pone cada cliente)."""
    inicio = reloj()
    resultados: list[dict[str, ResultadoFuente]] = []
    for senal_ in elementos:
        por_fuente: dict[str, ResultadoFuente] = {}
        if senal_ is not None:
            for fuente in fuentes:
                if reloj() - inicio >= tope_s:
                    por_fuente[fuente] = ResultadoFuente("tope_de_tiempo")
                    continue
                antes = reloj()
                try:
                    por_fuente[fuente] = await buscar_en(fuente, senal_.titulo)
                except Exception:  # noqa: BLE001 — una fuente rota no tumba la medición
                    por_fuente[fuente] = ResultadoFuente("fallo_transitorio")
                if tiempos is not None:
                    tiempos[fuente] = tiempos.get(fuente, 0.0) + (reloj() - antes)
        resultados.append(por_fuente)
    return resultados


def _fuentes_encendidas() -> list[str]:
    from zascarr.config import get_settings

    ajustes = get_settings()
    return [f for f in FUENTES if getattr(ajustes, _INTERRUPTOR[f], False)]


def _buscar_en_por_defecto() -> BuscarEn:
    """`DiscoveryService.buscar_en` tal cual: interruptor, clave, cortesía y errores."""
    from zascarr.models import MetadataSource
    from zascarr.services.discovery import DiscoveryService

    servicio = DiscoveryService(None)  # buscar_en no usa la base de datos

    async def buscar_en(fuente: str, titulo: str) -> ResultadoFuente:
        busqueda = await servicio.buscar_en(MetadataSource(fuente), titulo, limit=10)
        return ResultadoFuente(
            busqueda.fuentes.get(fuente, "fallo_transitorio"),
            [(r.title, r.start_year) for r in busqueda.resultados if r.source.value == fuente])

    return buscar_en


def _url_de_la_base() -> str:
    return ia01._url_de_la_base()


# ── Fase 1: base de datos ───────────────────────────────────────────────────────────────────────

@dataclass
class _Foto:
    garantias: dict[str, Any]
    alembic: str | None
    total_cola: int
    origen: dict[str, str]                           # id → clase de origen (solo Q)
    elegidos: list[tuple[str, str, str | None]]      # (clase de origen, file_name, carpeta)
    catalogo: list[tuple[str, int | None]]
    ajustes: dict[str, Any]


async def _leer_foto(url: str, n: int, semilla: int) -> _Foto:
    from sqlalchemy import select, text
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    from zascarr.models import File, RuntimeSetting
    from zascarr.services import runtime_settings
    from zascarr.services.review import ReviewService

    motor = create_async_engine(url, poolclass=NullPool, connect_args={
        "timeout": 10, "server_settings": {"application_name": NOMBRE_DE_APLICACION}})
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
                    .where(*ReviewService._condiciones_pendientes()))).all()
                series = (await conexion.execute(
                    text("SELECT id::text, tradition::text, title, start_year FROM series"))).all()
                vigentes = {i: t for i, t, _, _ in series}
                metas: dict[str, dict] = {}
                for fid, notas, candidatos, devuelto in filas:
                    meta: dict[str, Any] = {}
                    if notas is not None:
                        meta["notes"] = notas
                    if candidatos is not None:
                        meta["candidates"] = candidatos
                    if devuelto:
                        meta["match_status_previo"] = True
                    metas[str(fid)] = meta
                q = poblacion(metas, vigentes)
                origen = {i: ia01.clasificar(metas[i], vigentes) for i in q}
                ids = muestra(q, n, semilla)
                rutas = {str(i): (nombre, ruta) for i, nombre, ruta in (await conexion.execute(
                    select(File.id, File.file_name, File.file_path)
                    .where(File.id.in_(ids)))).all()} if ids else {}
                elegidos = [(origen[i], rutas[i][0], PurePosixPath(rutas[i][1]).parent.name or None)
                            for i in ids]
                ajustes = (await conexion.execute(
                    select(RuntimeSetting.values)
                    .where(RuntimeSetting.id == runtime_settings._SETTINGS_ROW_ID))).scalar()
                alembic = (await conexion.execute(
                    text("SELECT version_num FROM alembic_version"))).scalar()
    finally:
        await motor.dispose()
    garantias = {"solo_lectura": solo_lectura == "on", "aislamiento": aislamiento}
    catalogo = [(t, a) for _, _, t, a in series]
    return _Foto(garantias, alembic, len(filas), origen, elegidos, catalogo, dict(ajustes or {}))


# ── Medición ────────────────────────────────────────────────────────────────────────────────────

def _proporcion(k: int, n: int) -> dict[str, Any]:
    inf, sup = wilson(k, n)
    return {"k": k, "p": round(k / n, 4) if n else 0.0, "inf": round(inf, 4), "sup": round(sup, 4)}


async def medir(url: str, *, muestra: int = 100, semilla: int = 1299, tope_minutos: int = 45,
                umbral_numero: int = 100, umbral_porcentaje: int = 15,
                _buscar_en: BuscarEn | None = None) -> dict[str, Any]:
    from zascarr.services.runtime_settings import apply_overrides

    foto = await _leer_foto(url, muestra, semilla)        # la base queda cerrada aquí
    if foto.ajustes:
        apply_overrides(foto.ajustes)
    fuentes = _fuentes_encendidas()
    senales = [senal(nombre, carpeta) for _, nombre, carpeta in foto.elegidos]
    tiempos: dict[str, float] = {}
    por_elemento = await buscar(senales, fuentes, _buscar_en or _buscar_en_por_defecto(),
                                tope_s=tope_minutos * 60, tiempos=tiempos)

    por_clase = dict.fromkeys(CLASES, 0)
    por_clase_origen = {o: dict.fromkeys(CLASES, 0) for o in CLASES_ORIGEN}
    por_origen_senal = {o: dict.fromkeys(CLASES, 0) for o in ("nombre", "carpeta", "ninguna")}
    por_fuente = {f: {"consultas": 0, "estados": {}, "segundos": round(tiempos.get(f, 0.0), 1)}
                  for f in fuentes}
    catalogo_varias = 0
    tope_alcanzado = False
    filas = zip(foto.elegidos, senales, por_elemento, strict=True)
    for (origen, _, _), senal_, resultados in filas:
        n_cat = en_catalogo(senal_, foto.catalogo) if senal_ is not None else 0
        catalogo_varias += n_cat >= 2
        clase = clasificar_elemento(senal_, n_cat, resultados)
        por_clase[clase] += 1
        por_clase_origen[origen][clase] += 1
        por_origen_senal[senal_.origen if senal_ else "ninguna"][clase] += 1
        for fuente, r in resultados.items():
            tope_alcanzado |= r.estado == "tope_de_tiempo"
            if r.estado != "tope_de_tiempo":
                por_fuente[fuente]["consultas"] += 1
            estados = por_fuente[fuente]["estados"]
            estados[r.estado] = estados.get(r.estado, 0) + 1

    n = len(foto.elegidos)
    tamano_q = len(foto.origen)
    k_min = por_clase["varios_plausibles"] + por_clase["solo_parecidos"]
    k_max = k_min + por_clase["sin_senal"] + por_clase["no_evaluable"]
    k_sin_ia = por_clase["claro"] + por_clase["en_catalogo"]
    agente_min, agente_max, sin_ia = (_proporcion(k, n) for k in (k_min, k_max, k_sin_ia))
    return {
        "version_esquema": VERSION_ESQUEMA,
        "fecha_utc": datetime.now(UTC).replace(microsecond=0).isoformat(),
        "sha_desplegado": ia01._sha_desplegado(),
        "alembic": foto.alembic or "desconocido",
        "garantias": foto.garantias,
        "semilla": semilla,
        "total_cola": foto.total_cola,
        "tamano_q": tamano_q,
        "n_muestra": n,
        "fuentes_encendidas": fuentes,
        "tope_minutos": tope_minutos,
        "tope_alcanzado": tope_alcanzado,
        "umbral": {"numero": umbral_numero, "porcentaje": umbral_porcentaje},
        "por_clase": por_clase,
        "por_clase_origen": por_clase_origen,
        "por_origen_senal": por_origen_senal,
        "catalogo_varias": catalogo_varias,
        "por_fuente": por_fuente,
        "proporciones": {"agente_min": agente_min, "agente_max": agente_max, "sin_ia": sin_ia},
        "estimacion_en_q": {
            "agente_min": [math.floor(tamano_q * agente_min["inf"] + 1e-9),
                           math.ceil(tamano_q * agente_min["sup"] - 1e-9)],
            "agente_max": [math.floor(tamano_q * agente_max["inf"] + 1e-9),
                           math.ceil(tamano_q * agente_max["sup"] - 1e-9)],
            "sin_ia": [math.floor(tamano_q * sin_ia["inf"] + 1e-9),
                       math.ceil(tamano_q * sin_ia["sup"] - 1e-9)],
        },
        "veredicto_g0b": veredicto_g0b(
            tamano_q=tamano_q, total_cola=foto.total_cola, inf_min=agente_min["inf"],
            sup_max=agente_max["sup"], umbral_numero=umbral_numero,
            umbral_porcentaje=umbral_porcentaje),
    }


# ── Línea de órdenes ────────────────────────────────────────────────────────────────────────────

def _parametros(argv: list[str]):
    analizador = ia01._Analizador(
        description="Mide qué resolvería un agente que busca en las fuentes (G0-b).")
    analizador.add_argument("--muestra", type=int, default=100)
    analizador.add_argument("--semilla", type=int, default=1299)
    analizador.add_argument("--tope-minutos", type=int, default=45)
    analizador.add_argument("--umbral-numero", type=int, default=100)
    analizador.add_argument("--umbral-porcentaje", type=int, default=15)
    args = analizador.parse_args(argv)
    if args.muestra < 1:
        raise ia01._ParametrosError("--muestra debe ser al menos 1")
    if args.tope_minutos < 1:
        raise ia01._ParametrosError("--tope-minutos debe ser al menos 1")
    if args.umbral_numero < 0:
        raise ia01._ParametrosError("--umbral-numero no puede ser negativo")
    if not 0 <= args.umbral_porcentaje <= 100:
        raise ia01._ParametrosError("--umbral-porcentaje debe estar entre 0 y 100")
    return args


async def main_async(argv: list[str]) -> int:
    try:
        args = _parametros(argv)
    except ia01._ParametrosError as exc:
        print(f"Parámetro no válido: {exc}", file=sys.stderr)
        return ia01.CODIGO_PARAMETROS
    try:
        resultado = await medir(
            _url_de_la_base(), muestra=args.muestra, semilla=args.semilla,
            tope_minutos=args.tope_minutos, umbral_numero=args.umbral_numero,
            umbral_porcentaje=args.umbral_porcentaje, _buscar_en=_buscar_en_por_defecto())
    except Exception as exc:  # noqa: BLE001 — el texto puede llevar la URL o datos: nunca se muestra
        if ia01._es_error_de_estructura(exc):
            print(ia01.MENSAJE_ESTRUCTURA, file=sys.stderr)
            return ia01.CODIGO_ESTRUCTURA
        print(ia01.MENSAJE_SIN_CONEXION, file=sys.stderr)
        return ia01.CODIGO_SIN_CONEXION
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0


def _registro_a_stderr() -> None:
    """Los avisos de structlog (p. ej. de las fuentes) van a stderr: stdout es el JSON."""
    import structlog

    structlog.configure(logger_factory=structlog.PrintLoggerFactory(file=sys.stderr))


def main(argv: list[str]) -> int:
    import asyncio

    import structlog

    anterior = structlog.get_config()
    _registro_a_stderr()
    try:
        return asyncio.run(main_async(argv))
    finally:
        structlog.configure(**anterior)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
