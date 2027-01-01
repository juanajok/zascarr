#!/usr/bin/env python3
# ruff: noqa: E501
"""BL-IA08a, MA: V4 con las fichas ACTUALES frente a V4 con las ENRIQUECIDAS, sobre la captura CAP-A.

Especificación: `docs/design/especificacion-BL-IA08.md` §6.2. Las dos ramas ven las mismas respuestas de las
fuentes (congeladas en CAP-A) y el mismo prompt «4»; solo cambia la ficha que se construye de cada respuesta.
Una consulta del modelo que no figure en la captura NO sale a ninguna fuente: se registra y se responde
«sin coincidencias» en ambas ramas. Tope de gasto obligatorio, comprobado antes de cada llamada.

    python ma_ia08.py ejecutar --expediente E --anotacion A --captura C --textos T --tope-eur 0.98 --salida S
    python ma_ia08.py informe --resultado S --anotacion A [--anotadas CSV] [--salida I]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections import defaultdict
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import eb_ia07

TAREA = eb_ia07.TAREA
RAMAS = ("antiguas", "enriquecidas")
CODIGO_SIN_ACCION = 64
CODIGO_NO_DISPONIBLE = 69
CODIGO_PARADA = 75
SIN_COINCIDENCIA = "consultada_sin_coincidencia"
CON_RESULTADOS = "consultada_con_resultados"


def orden_ramas(indice: int) -> tuple[str, ...]:
    """Alterna por caso para que ninguna rama vaya siempre primera."""
    return RAMAS if indice % 2 == 0 else tuple(reversed(RAMAS))


def tabla_de_captura(captura: Mapping[str, Any], textos: Sequence[str]) -> dict[tuple[str, str], list[Any]]:
    """(fuente, texto) → `DiscoveryResult` de esa consulta, tal como salieron de la fuente."""
    from zascarr.models import MetadataSource
    from zascarr.services.discovery import DiscoveryResult

    tabla: dict[tuple[str, str], list[Any]] = {}
    for q in captura["consultas"]:
        if q.get("estado") == "cortada_por_tope":
            continue
        tabla[(q["fuente"], textos[q["texto_n"]])] = [
            DiscoveryResult(
                source=MetadataSource(r["fuente"]), external_id=str(r["external_id"]), title=r["title"],
                start_year=r["start_year"], description=None, cover_url=None, site_url=None, kind=r["kind"],
                editorial=r["editorial"], pais=r["pais"], idioma=r["idioma"], anio_fin=r["anio_fin"],
                numeros_declarados=r["numeros_declarados"], editorial_catalogo=r["editorial_catalogo"])
            for r in q["resultados"]]
    return tabla


def _ficha(rama: str, r: Any) -> Any:
    from zascarr.services.ia_mensaje import Ficha

    nueva = Ficha.desde_resultado(r)
    if rama == "enriquecidas":
        return nueva
    return replace(nueva, anio_fin=None, numeros_declarados=None, editorial=r.editorial)


def buscador(rama: str, tabla: Mapping[tuple[str, str], list[Any]], no_capturadas: list[list[str]]):
    """La búsqueda del contexto, sustituida por la captura. Nunca toca la red."""
    async def buscar(fuente: str, texto: str):
        clave = (fuente, texto)
        if clave not in tabla:
            if [fuente, texto] not in no_capturadas:
                no_capturadas.append([fuente, texto])
            return SIN_COINCIDENCIA, []
        rs = tabla[clave]
        return (CON_RESULTADOS if rs else SIN_COINCIDENCIA), [_ficha(rama, r) for r in rs]
    return buscar


async def correr_ma(fotos: Mapping[str, Mapping[str, Any]], tabla: Mapping[tuple[str, str], list[Any]], *,
                    tope_eur: Decimal, crear_contexto: Callable[[], Any],
                    recargar_ajustes: Callable[[], Awaitable[None]], version: str = "4",
                    version_recorte: str | None = "5a.1") -> dict[str, Any]:
    import g0b

    from zascarr.services import investigar_pendiente as ip
    from zascarr.services.ia_mensaje import entrada_desde_foto

    tope = g0b.LibroConTope(tope_eur)
    ejecuciones: dict[str, dict[str, Any]] = {}
    secuencia: list[list[str]] = []
    parada: str | None = None
    gasto = Decimal("0")
    try:
        for indice, (caso, foto) in enumerate(fotos.items()):
            por_rama: dict[str, Any] = {}
            for posicion, rama in enumerate(orden_ramas(indice), start=1):
                await recargar_ajustes()
                contexto = crear_contexto()
                no_capturadas: list[list[str]] = []
                vistas: dict[str, dict[str, Any]] = {}
                base = buscador(rama, tabla, no_capturadas)

                async def buscar(fuente, texto, _base=base, _vistas=vistas):
                    estado, fichas = await _base(fuente, texto)
                    for f in fichas:
                        _vistas[f"{f.fuente}:{f.external_id}"] = {"titulo": f.titulo, "anio": f.anio_inicio,
                                                                  "editorial": f.editorial}
                    return estado, fichas

                contexto.buscar = buscar
                contexto.version_prompt, contexto.version_recorte = version, version_recorte
                tope.libro = contexto.libro
                resultado = await ip.investigar(entrada_desde_foto(foto, TAREA), contexto=replace(contexto, libro=tope))
                if tope.tope_superado:
                    raise g0b.ParadaEvaluacionError("tope_ejecucion")
                if resultado.motivo in g0b._MOTIVOS_DE_PARADA:
                    raise g0b.ParadaEvaluacionError(resultado.motivo)
                if tope.excedida:
                    raise g0b.ParadaEvaluacionError("excedida")
                gasto += resultado.coste_reservado
                secuencia.append([caso, rama])
                diag = [dict(d) for d in resultado.diagnostico]
                por_rama[rama] = {
                    "estado": resultado.estado, "motivo": resultado.motivo, "llamadas": resultado.llamadas,
                    "coste_reservado": str(resultado.coste_reservado), "edicion": resultado.edicion,
                    "numero": resultado.numero, "explicacion": resultado.texto_modelo,
                    "consultas_modelo": [c.texto for c in resultado.consultas if c.origen == "modelo"],
                    "no_capturadas": no_capturadas, "fichas_vistas": vistas,
                    "huella_primera": diag[0].get("huella_datos") if diag else None,
                    "diagnostico": diag, "orden": posicion}
            ejecuciones[caso] = por_rama
    except g0b.ParadaEvaluacionError as e:
        parada = e.motivo
    return {"version": 1, "ramas": list(RAMAS), "prompt": version, "version_recorte": version_recorte,
            "incompleto": parada is not None, "parada": parada, "ejecuciones": ejecuciones,
            "secuencia": secuencia, "gasto": str(gasto), "gasto_real": str(tope.acumulado)}


def comparabilidad(por_rama: Mapping[str, Mapping[str, Any]], aceptables: set[str]) -> str:
    """Una de cuatro clases: la edición esperada debe verse en las dos ramas (C14) y el modelo preguntar lo mismo."""
    xs = [por_rama[r] for r in RAMAS]
    if any(eb_ia07._tecnico(x) for x in xs):
        return "no_comparable"
    if all(x["llamadas"] == 0 for x in xs):
        return "sin_modelo"
    if aceptables and any(not (aceptables & set(x["fichas_vistas"])) for x in xs):
        return "no_comparable"
    if len({tuple(sorted(x["consultas_modelo"])) for x in xs}) > 1:
        return "investigaciones_distintas"
    return "misma_investigacion"


def informe_ma(resultado: Mapping[str, Any], anotaciones: Mapping[str, Any],
               anotadas: Mapping[tuple[str, str], str] | None = None) -> dict[str, Any]:
    import g0b

    ejec = resultado["ejecuciones"]
    anot = {c: anotaciones[c] for c in ejec if c in anotaciones}
    ramas: dict[str, Any] = {}
    for r in RAMAS:
        propuestas = {c: g0b.Propuesta(caso=c, edicion=ejec[c][r].get("edicion"), numero=ejec[c][r].get("numero"),
                                       motivo=ejec[c][r].get("motivo")) for c in anot}
        m = g0b.medidas(TAREA, anot, propuestas)
        clases: dict[str, int] = defaultdict(int)
        for c in anot:
            clases[eb_ia07.clasificar_resultado(ejec[c][r], anot[c], (anotadas or {}).get((c, r)))] += 1
        ramas[r] = {"historico": {"n": m.n, "aciertos": m.aciertos, "aciertos_edicion": m.aciertos_edicion,
                                  "propuestas_concretas": m.propuestas_concretas, "errores": m.errores,
                                  "abstenciones": m.n - m.propuestas_concretas},
                    "clasificacion": dict(clases), **eb_ia07._medidas_de([ejec[c][r] for c in anot]),
                    "consultas_no_capturadas": sum(len(ejec[c][r]["no_capturadas"]) for c in anot)}
    comp = {c: comparabilidad(ejec[c], {anot[c].edicion, *anot[c].equivalentes}
                              if anot[c].edicion not in g0b.ESPECIALES else set()) for c in anot}
    ref, cand = RAMAS
    regresiones = [c for c in anot if eb_ia07._acierta(ejec[c][ref], anot[c]) and not eb_ia07._acierta(ejec[c][cand], anot[c])]
    mejoras = [c for c in anot if eb_ia07._acierta(ejec[c][cand], anot[c]) and not eb_ia07._acierta(ejec[c][ref], anot[c])]
    anadidos = [c for c in anot if eb_ia07._error(ejec[c][cand], anot[c]) and not eb_ia07._error(ejec[c][ref], anot[c])]
    return {"ramas": ramas, "comparabilidad": comp,
            "conteo_comparabilidad": {k: sum(1 for x in comp.values() if x == k)
                                      for k in ("sin_modelo", "no_comparable", "investigaciones_distintas", "misma_investigacion")},
            "regresiones": regresiones, "regresiones_estrictas": [c for c in regresiones if comp[c] == "misma_investigacion"],
            "mejoras": mejoras, "errores_anadidos": anadidos,
            "sin_errores_anadidos": not anadidos}


def _analizador() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="orden", required=True)
    e = sub.add_parser("ejecutar")
    for n in ("expediente", "anotacion", "captura", "textos", "salida"):
        e.add_argument(f"--{n}", required=True)
    e.add_argument("--tope-eur", help="gasto máximo de la ejecución (obligatorio)")
    e.add_argument("--explicaciones")
    i = sub.add_parser("informe")
    i.add_argument("--resultado", required=True)
    i.add_argument("--anotacion", required=True)
    i.add_argument("--anotadas")
    i.add_argument("--salida")
    return p


async def _ejecutar(args: argparse.Namespace, tope: Decimal) -> int:
    import g0b
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from zascarr.services import investigar_pendiente as ip
    from zascarr.services.ia_ajustes import ia_configurada

    fotos = g0b.cargar_expediente(args.expediente)["tareas"][TAREA]["foto"]
    anot = eb_ia07._anotaciones(args.anotacion)
    if [c for c in fotos if c not in anot]:
        print("Hay casos del expediente sin anotación.", file=sys.stderr)
        return CODIGO_SIN_ACCION
    captura = json.loads(Path(args.captura).read_text("utf-8"))
    tabla = tabla_de_captura(captura, json.loads(Path(args.textos).read_text("utf-8")))
    url = g0b._url_de_la_base()
    await g0b._recargar_ajustes(url)
    ajustes = g0b._ajustes_de_la_instalacion()
    if not getattr(ajustes, "ia_enabled", False) or not ia_configurada(ajustes):
        print("La IA no está activada o le falta configuración en Ajustes.", file=sys.stderr)
        return CODIGO_NO_DISPONIBLE
    motor = create_async_engine(url, poolclass=NullPool, connect_args={"timeout": 10})
    fabrica = async_sessionmaker(motor, expire_on_commit=False)
    try:
        resultado = await correr_ma(fotos, tabla, tope_eur=tope,
                                    crear_contexto=lambda: ip.contexto_produccion(fabrica, url),
                                    recargar_ajustes=lambda: g0b._recargar_ajustes(url))
    finally:
        await motor.dispose()
    for caso, por_rama in resultado["ejecuciones"].items():
        for x in por_rama.values():
            x["acierto"] = eb_ia07._acierta(x, anot[caso])
    destino = Path(args.salida)
    fd = os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(resultado, ensure_ascii=False, indent=1, sort_keys=True))
    if args.explicaciones:
        eb_ia07.escribir_explicaciones(
            {"ejecuciones": resultado["ejecuciones"]}, args.explicaciones)
    print(f"MA incompleto={resultado['incompleto']} parada={resultado['parada']} gasto_reservado={resultado['gasto']} gasto_real={resultado['gasto_real']}")
    return CODIGO_PARADA if resultado["incompleto"] else 0


def main(argv: list[str] | None = None) -> int:
    import structlog

    args = _analizador().parse_args(argv)
    if args.orden == "informe":
        resultado = json.loads(Path(args.resultado).read_text("utf-8"))
        anotadas = None
        if args.anotadas:
            import g0b
            anotadas = {(f["caso"], f["variante"]): f["respaldada"] for f in g0b._leer_csv(args.anotadas)
                        if f.get("respaldada") in ("si", "parcial", "no")}
        texto = json.dumps(informe_ma(resultado, eb_ia07._anotaciones(args.anotacion), anotadas),
                           ensure_ascii=False, indent=1, sort_keys=True)
        if args.salida:
            fd = os.open(args.salida, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(texto)
        else:
            print(texto)
        return 0
    tope = eb_ia07._tope(args.tope_eur)
    if tope is None:
        print("Hace falta --tope-eur: un importe mayor que 0 y dentro del máximo de Ajustes.", file=sys.stderr)
        return CODIGO_SIN_ACCION
    structlog.configure(logger_factory=structlog.PrintLoggerFactory(file=sys.stderr))
    return asyncio.run(_ejecutar(args, tope))


if __name__ == "__main__":
    raise SystemExit(main())
