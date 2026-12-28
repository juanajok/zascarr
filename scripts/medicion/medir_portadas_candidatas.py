#!/usr/bin/env python3
"""medir_portadas_candidatas.py — BL-PORT9: ¿separa un hash perceptual las portadas de número?

Contrato: `docs/design/especificacion-BL-PORT9-comparar-portadas-candidatas.md`, §6.

Lee, en una transacción de solo lectura, archivos ya vinculados a un número con identificador de
Comic Vine o Fandom y la URL de portada de ese número. Para una muestra reproducible, extrae la
portada local a un directorio temporal, descarga la portada del número tal como la guarda el
enriquecedor y compara huellas perceptuales (dHash de 64 bits). No escribe en la base ni en la
biblioteca, y la salida es un JSON con agregados: nunca nombres, rutas, títulos ni URL.

Uso en la Pi (ver `empaquetar.py`):

    python3 scripts/medicion/empaquetar.py medir_portadas_candidatas \\
        | ssh pi@… docker exec -i zascarr-orquestador python - --muestra 40 --semilla 20261228
"""
from __future__ import annotations

import argparse
import asyncio
import io
import json
import random
import sys
import tempfile
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

from PIL import Image

VERSION_ESQUEMA = 1
NOMBRE_DE_APLICACION = "zascarr-medicion-port9"
CODIGO_PARAMETROS = 64
CODIGO_ERROR = 1


# ── Funciones puras ─────────────────────────────────────────────────────────────────────────────

def huella_perceptual(datos: bytes) -> int | None:
    """dHash de 64 bits de una imagen, o `None` si no se puede leer. Sin dependencias nuevas."""
    try:
        with Image.open(io.BytesIO(datos)) as img:
            gris = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
            pixeles = gris.tobytes()
    except Exception:  # noqa: BLE001 — una imagen ilegible no es una medida
        return None
    bits = 0
    for fila in range(8):
        base = fila * 9
        for columna in range(8):
            bits = (bits << 1) | (pixeles[base + columna] < pixeles[base + columna + 1])
    return bits


def distancia(a: int, b: int) -> int:
    """Distancia de Hamming entre dos huellas."""
    return (a ^ b).bit_count()


def muestra_aleatoria(ids: Sequence[str], n: int, semilla: int) -> list[str]:
    """Muestra reproducible sin reemplazo; ordena antes de muestrear."""
    ordenados = sorted(ids)
    if len(ordenados) <= n:
        return list(ordenados)
    return random.Random(semilla).sample(ordenados, n)  # noqa: S311


def hist(distancias: Sequence[int]) -> dict[str, int]:
    cuenta = Counter(distancias)
    return {str(d): cuenta[d] for d in sorted(cuenta)}


def umbral_sin_falsos(correctas: Sequence[int], incorrectas: Sequence[int]) -> dict | None:
    """El menor umbral que alcanza el máximo de aciertos correctos con cero falsos positivos.

    Entre dos umbrales que aciertan lo mismo y no tienen falsos positivos se prefiere el más
    pequeño: deja más margen a las portadas incorrectas.
    """
    if not correctas or not incorrectas:
        return None
    mejor: dict | None = None
    for k in range(65):
        if any(d <= k for d in incorrectas):
            continue
        aciertos = sum(1 for d in correctas if d <= k)
        if aciertos and (mejor is None or aciertos > mejor["correctas"]):
            mejor = {"k": k, "correctas": aciertos, "falsos_positivos": 0}
    return mejor


# ── Fase de base de datos y portadas locales ────────────────────────────────────────────────────

def _parametros(argv: Sequence[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="medir_portadas_candidatas",
        description="Mide la separación de un dHash entre portadas locales y portadas de número.")
    p.add_argument("--muestra", type=int, default=40, help="issues a mirar (40)")
    p.add_argument("--semilla", type=int, default=20261228, help="semilla reproducible (20261228)")
    return p.parse_args(argv)


def _url_bd() -> str:
    from zascarr.database import database_url

    return database_url


async def _leer_muestra(n: int, semilla: int):
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from zascarr.models import RuntimeSetting
    from zascarr.services.runtime_settings import apply_overrides

    motor = create_async_engine(
        _url_bd(), poolclass=NullPool,
        connect_args={"server_settings": {"application_name": NOMBRE_DE_APLICACION,
                                         "default_transaction_read_only": "on"}})
    sesion_de = async_sessionmaker(motor, expire_on_commit=False)
    try:
        async with sesion_de() as s:
            fila = await s.get(RuntimeSetting, 1)
            if fila is not None:
                apply_overrides(dict(fila.values or {}))
        async with sesion_de() as s:
            filas = (await s.execute(text("""
                SELECT DISTINCT ON (i.id)
                       f.id::text, i.id::text, s.id::text, i.cover_url, f.file_format,
                       CASE WHEN s.comic_vine_id IS NOT NULL THEN 'comic_vine'
                            WHEN s.fandom_dc_slug IS NOT NULL THEN 'fandom_dc'
                            ELSE 'fandom_marvel' END
                  FROM files f
                  JOIN issues i ON i.id = f.issue_id
                  JOIN series s ON s.id = i.series_id
                 WHERE f.issue_id IS NOT NULL AND f.is_missing IS FALSE
                   AND i.cover_url IS NOT NULL
                   AND i.issue_number IS NOT NULL AND i.issue_number <> ''
                   AND (s.comic_vine_id IS NOT NULL OR s.fandom_dc_slug IS NOT NULL
                        OR s.fandom_marvel_slug IS NOT NULL)
                 ORDER BY i.id, f.id
            """))).all()
            poblacion = {fila[1]: fila for fila in filas}
            elegidos = muestra_aleatoria(list(poblacion), n, semilla)
            filas_elegidas = [poblacion[i] for i in elegidos]
            # La extracción local lee File y escribe SOLO en el directorio temporal; no escribe BD.
            from zascarr.config import get_settings
            from zascarr.services.portada_numero import ruta_previa_de_archivo

            with tempfile.TemporaryDirectory(prefix="zascarr-port9-") as tmp:
                ajustes = get_settings().model_copy(update={
                    "covers_cache_path": Path(tmp) / "covers"})
                locales: dict[str, int] = {}
                formatos = Counter()
                for file_id, issue_id, _series_id, _url, formato, _fuente in filas_elegidas:
                    formatos[formato or "?"] += 1
                    ruta = await ruta_previa_de_archivo(s, UUID(file_id), settings=ajustes)
                    if ruta is None or not ruta.is_file():
                        continue
                    try:
                        huella = huella_perceptual(ruta.read_bytes())
                    except OSError:
                        huella = None
                    if huella is not None:
                        locales[issue_id] = huella
        return {
            "poblacion": len(poblacion),
            "elegidas": filas_elegidas,
            "locales": locales,
            "formatos": dict(formatos),
        }
    finally:
        await motor.dispose()


# ── Fase de red: portadas del número tal como están guardadas en la base ────────────────────────

async def _descargar_fuentes(elegidas, tmp: Path) -> tuple[dict[str, int], Counter, list[str]]:
    from zascarr.utils.cover import fetch_and_cache_cover

    fuentes: dict[str, int] = {}
    motivos: Counter = Counter()
    fallos: list[str] = []
    for i, (_file_id, issue_id, _series_id, url, _formato, _fuente) in enumerate(elegidas):
        destino = tmp / f"fuente-{i}.jpg"
        motivo: list[str] = []
        try:
            ok = await fetch_and_cache_cover(url, destino, ancho=320, motivo_fallo=motivo)
        except Exception:  # noqa: BLE001 — se cuenta, no se tumba la medición
            ok = False
            motivo.append("error")
        if not ok or not destino.is_file():
            fallos.append(issue_id)
            motivos.update(motivo or ["sin_portada"])
            continue
        try:
            huella = huella_perceptual(destino.read_bytes())
        except OSError:
            huella = None
        if huella is None:
            fallos.append(issue_id)
            motivos.update(["ilegible"])
            continue
        fuentes[issue_id] = huella
    return fuentes, motivos, fallos


# ── Programa ────────────────────────────────────────────────────────────────────────────────────

def _registro_a_stderr() -> None:
    import structlog

    structlog.configure(logger_factory=structlog.PrintLoggerFactory(file=sys.stderr))


async def medir(muestra: int, semilla: int) -> dict:
    from zascarr.config import get_settings

    datos = await _leer_muestra(muestra, semilla)
    ajustes = get_settings()
    with tempfile.TemporaryDirectory(prefix="zascarr-port9-red-") as tmp:
        fuentes, motivos, fallos = await _descargar_fuentes(datos["elegidas"], Path(tmp))
    locales = datos["locales"]
    pares = sorted(set(locales) & set(fuentes))
    correctas = [distancia(locales[i], fuentes[i]) for i in pares]
    incorrectas: list[int] = []
    incorrectas_misma: list[int] = []
    incorrectas_otra: list[int] = []
    por_serie = {fila[1]: fila[2] for fila in datos["elegidas"]}
    for i in pares:
        for j in pares:
            if i == j:
                continue
            d = distancia(locales[i], fuentes[j])
            incorrectas.append(d)
            (incorrectas_misma if por_serie[i] == por_serie[j] else incorrectas_otra).append(d)
    return {
        "version": VERSION_ESQUEMA,
        "aplicacion": NOMBRE_DE_APLICACION,
        "poblacion_issues": datos["poblacion"],
        "muestra_pedida": muestra,
        "muestra_elegida": len(datos["elegidas"]),
        "por_fuente": dict(Counter(fila[5] for fila in datos["elegidas"])),
        "por_formato": datos["formatos"],
        "portadas_locales": {"con_huella": len(locales),
                             "sin_huella": len(datos["elegidas"]) - len(locales)},
        "portadas_fuente": {"con_huella": len(fuentes),
                            "sin_huella": len(datos["elegidas"]) - len(fuentes),
                            "motivos": dict(motivos)},
        "pares_correctos": len(correctas),
        "pares_incorrectos": len(incorrectas),
        "pares_incorrectos_misma_serie": len(incorrectas_misma),
        "pares_incorrectos_otra_serie": len(incorrectas_otra),
        "distancias_correctas": hist(correctas),
        "distancias_incorrectas": hist(incorrectas),
        "distancias_incorrectas_misma_serie": hist(incorrectas_misma),
        "distancias_incorrectas_otra_serie": hist(incorrectas_otra),
        "umbral_sin_falsos": umbral_sin_falsos(correctas, incorrectas),
        "lector_rar_enabled": bool(getattr(ajustes, "lector_rar_enabled", False)),
        "nota": ("Muestra de vínculos existentes; una portada variante o un vínculo incorrecto "
                 "aparece como distancia y no se corrige. Solo mide las fuentes con portada de "
                 "número en los archivos enlazados."),
    }


def main(argv: Sequence[str] | None = None) -> int:
    import structlog

    try:
        args = _parametros(list(argv or []))
    except SystemExit:
        return CODIGO_PARAMETROS
    anterior = structlog.get_config()
    _registro_a_stderr()
    try:
        resultado = asyncio.run(medir(args.muestra, args.semilla))
    except Exception as exc:  # noqa: BLE001 — el mensaje puede llevar URL o rutas; solo el tipo
        print(f"No se ha podido completar la medición ({type(exc).__name__}).", file=sys.stderr)
        return CODIGO_ERROR
    finally:
        structlog.configure(**anterior)
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
