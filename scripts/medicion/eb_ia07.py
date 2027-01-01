#!/usr/bin/env python3
# ruff: noqa: E501
"""BL-IA07: el ejecutor de E-B (regresión de V4 frente a 5a.1 sobre los casos de desarrollo de G0-b).

Especificación: `docs/design/especificacion-BL-IA07.md` §5.6. Dos órdenes:

    ejecutar   corre las variantes caso a caso con las búsquedas congeladas (misma información) y un tope
               de gasto por ejecución; guarda lo que decide el modelo. Local: no entra en el repositorio.
    informe    puntúa un resultado contra la anotación humana y, si se da, contra M1 (`respaldada`).

    python scripts/medicion/eb_ia07.py ejecutar --expediente e.json --anotacion a.csv \\
        --prompts 4,5a.1 --recorte-como 5a.1 --tope-eur 1.09 --salida resultado-eb.json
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
from decimal import Decimal, InvalidOperation
from pathlib import Path
from statistics import median_low
from typing import Any

CODIGO_SIN_ACCION = 64
CODIGO_NO_DISPONIBLE = 69
CODIGO_PARADA = 75
TAREA = "elegir_edicion"

#: Motivos con los que una ejecución no pudo completarse (no son una decisión del modelo).
MOTIVOS_TECNICOS = frozenset({
    "salida_cortada", "salida_no_valida", "cita_no_enviada", "gasto_no_apuntado", "ia_apagada",
    "mensaje_demasiado_grande", "proveedor_no_responde", "cancelada", "tiempo_agotado",
    "sin_configurar", "presupuesto_mensual", "otra_investigacion_en_curso"})
CLASES = ("sin_modelo", "no_comparable", "investigaciones_distintas", "misma_informacion")


# ── Búsquedas congeladas ────────────────────────────────────────────────────────────────────────

class MemoriaBusquedas:
    """Guarda la primera respuesta de cada `(caso, fuente, texto)` y se la repite a las demás variantes."""

    def __init__(self) -> None:
        self._datos: dict[tuple[str, str, str], tuple[str, Any]] = {}
        self._pedidas: dict[tuple[str, str], list[list[str]]] = defaultdict(list)
        self._vistas: dict[tuple[str, str], dict[str, dict[str, Any]]] = defaultdict(dict)
        self.reales = 0

    def envolver(self, buscar: Callable[[str, str], Awaitable[Any]], caso: str, variante: str):
        async def envuelta(fuente: str, texto: str):
            if [fuente, texto] not in self._pedidas[(caso, variante)]:
                self._pedidas[(caso, variante)].append([fuente, texto])
            clave = (caso, fuente, texto)
            if clave not in self._datos:
                self.reales += 1
                try:
                    self._datos[clave] = ("ok", await buscar(fuente, texto))
                except asyncio.CancelledError:
                    raise
                except Exception as error:  # noqa: BLE001 — se repite la misma falla a la otra variante
                    self._datos[clave] = ("error", error)
            tipo, valor = self._datos[clave]
            if tipo == "error":
                raise valor
            estado, fichas = valor
            for f in fichas:
                self._vistas[(caso, variante)][f"{f.fuente}:{f.external_id}"] = {
                    "titulo": f.titulo, "anio": f.anio_inicio, "editorial": f.editorial}
            return estado, list(fichas)
        return envuelta

    def vistas(self, caso: str, variante: str) -> dict[str, dict[str, Any]]:
        return dict(self._vistas[(caso, variante)])

    def no_congeladas(self, caso: str) -> dict[str, list[list[str]]]:
        """Las búsquedas que pidió una sola variante del caso."""
        por_variante = {v: self._pedidas[(c, v)] for (c, v) in list(self._pedidas) if c == caso}
        salida: dict[str, list[list[str]]] = {}
        for v, pedidas in por_variante.items():
            otras = [p for o, ps in por_variante.items() if o != v for p in ps]
            salida[v] = [p for p in pedidas if p not in otras]
        return salida


def orden_variantes(indice: int, versiones: Sequence[str]) -> tuple[str, ...]:
    """Alterna por caso: los pares empiezan con la primera variante, los impares con la última."""
    versiones = tuple(versiones)
    return versiones if indice % 2 == 0 else tuple(reversed(versiones))


# ── Ejecución ───────────────────────────────────────────────────────────────────────────────────

async def correr_eb(fotos: Mapping[str, Mapping[str, Any]], *, versiones: Sequence[str], tope_eur: Decimal,
                    crear_contexto: Callable[[], Any], recargar_ajustes: Callable[[], Awaitable[None]],
                    buscar: Callable[[str, str], Awaitable[Any]] | None = None,
                    version_recorte: str | None = "5a.1", tarea: str = TAREA) -> dict[str, Any]:
    """Recorre los casos; en cada uno, todas las variantes (en orden alterno) antes de pasar al siguiente.

    Antes de cada llamada, la reserva se compara con lo que queda del tope: si no cabe, se rechaza sin
    consumirla y la medición queda incompleta. El caso a medias no se publica. `buscar` sustituye la
    búsqueda del contexto (pruebas); sin él se congela la del propio contexto."""
    import g0b

    from zascarr.services import investigar_pendiente as ip
    from zascarr.services.ia_mensaje import VERSIONES_PROMPT, entrada_desde_foto

    for v in (*versiones, version_recorte):
        if v is not None and v not in VERSIONES_PROMPT:
            raise ValueError("Versión del mensaje de sistema desconocida.")
    memoria = MemoriaBusquedas()
    tope = g0b.LibroConTope(tope_eur)
    ejecuciones: dict[str, dict[str, Any]] = {}
    secuencia: list[list[str]] = []
    no_congeladas: dict[str, Any] = {}
    parada: str | None = None
    gasto = Decimal("0")
    try:
        for indice, (caso, foto) in enumerate(fotos.items()):
            por_version: dict[str, Any] = {}
            for posicion, version in enumerate(orden_variantes(indice, versiones), start=1):
                await recargar_ajustes()
                contexto = crear_contexto()
                contexto.buscar = memoria.envolver(buscar or contexto.buscar, caso, version)
                contexto.version_prompt, contexto.version_recorte = version, version_recorte
                tope.libro = contexto.libro
                resultado = await ip.investigar(entrada_desde_foto(foto, tarea),
                                                contexto=replace(contexto, libro=tope))
                if tope.tope_superado:
                    raise g0b.ParadaEvaluacionError("tope_ejecucion")
                if resultado.motivo in g0b._MOTIVOS_DE_PARADA:
                    raise g0b.ParadaEvaluacionError(resultado.motivo)
                if tope.excedida:
                    raise g0b.ParadaEvaluacionError("excedida")
                gasto += resultado.coste_reservado
                secuencia.append([caso, version])
                diag = [dict(d) for d in resultado.diagnostico]
                por_version[version] = {
                    "estado": resultado.estado, "motivo": resultado.motivo, "llamadas": resultado.llamadas,
                    "coste_reservado": str(resultado.coste_reservado), "edicion": resultado.edicion,
                    "numero": resultado.numero, "explicacion": resultado.texto_modelo,
                    "consultas_modelo": [c.texto for c in resultado.consultas if c.origen == "modelo"],
                    "fichas_vistas": memoria.vistas(caso, version),
                    "huella_primera": diag[0].get("huella_datos") if diag else None,
                    "diagnostico": diag, "orden": posicion}
            ejecuciones[caso] = por_version
            no_congeladas[caso] = memoria.no_congeladas(caso)
    except g0b.ParadaEvaluacionError as e:
        parada = e.motivo
    clases = {c: clasificar_comparabilidad(por_v, versiones) for c, por_v in ejecuciones.items()}
    return {"version": 1, "versiones": list(versiones), "version_recorte": version_recorte,
            "incompleto": parada is not None, "parada": parada, "ejecuciones": ejecuciones,
            "secuencia": secuencia, "comparabilidad": clases, "no_congeladas": no_congeladas,
            "gasto": str(gasto), "gasto_real": str(tope.acumulado), "busquedas_reales": memoria.reales}


# ── Comparabilidad y clasificación ──────────────────────────────────────────────────────────────

def _tecnico(x: Mapping[str, Any]) -> bool:
    return x["estado"] in ("parcial", "no_disponible") or x.get("motivo") in MOTIVOS_TECNICOS


def clasificar_comparabilidad(por_version: Mapping[str, Mapping[str, Any]], versiones: Sequence[str]) -> str:
    """Una de cuatro clases, por este orden (§5.6)."""
    xs = [por_version[v] for v in versiones]
    if any(x["llamadas"] == 0 and _tecnico(x) for x in xs):
        return "no_comparable"
    if all(x["llamadas"] == 0 for x in xs):
        return "sin_modelo"
    if any(x["llamadas"] == 0 for x in xs):
        return "no_comparable"
    if len({x.get("huella_primera") for x in xs}) > 1:
        return "no_comparable"
    if len({tuple(sorted(x["consultas_modelo"])) for x in xs}) > 1:
        return "investigaciones_distintas"
    return "misma_informacion"


def clasificar_resultado(ejecucion: Mapping[str, Any], anotacion: Any, respaldada: str | None = None) -> str:
    """La clasificación de seis resultados del PO (§5.6); `respaldada` es la anotación M1 (si/parcial/no)."""
    import g0b

    if _tecnico(ejecucion):
        return "error_tecnico"
    edicion = ejecucion.get("edicion")
    if edicion:
        if anotacion.edicion in g0b.ESPECIALES:
            return "sin_clasificar_indeterminable"
        if not g0b.es_acierto_edicion(edicion, anotacion):
            return "error_bibliografico"
        return {None: "acierto_sin_anotar", "si": "acierto_fundamentado",
                "parcial": "acierto_parcialmente_fundamentado", "no": "acierto_sin_respaldo"}[respaldada]
    if respaldada is None:
        return "abstencion_sin_anotar"
    return "abstencion_justificada" if respaldada == "si" else "abstencion_no_justificada"


def _acierta(x: Mapping[str, Any], anotacion: Any) -> bool:
    import g0b

    return g0b.es_acierto_edicion(x.get("edicion"), anotacion)


def _error(x: Mapping[str, Any], anotacion: Any) -> bool:
    return bool(x.get("edicion")) and not _acierta(x, anotacion)


def _medidas_de(ejecs: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    razon = [d["tokens_razonamiento"] for x in ejecs for d in x["diagnostico"]]
    lat = [d["duracion_ms"] for x in ejecs for d in x["diagnostico"]]
    cortes = sum(1 for x in ejecs if x.get("motivo") == "salida_cortada"
                 or any(d.get("motivo_fin") == "length" for d in x["diagnostico"]))
    return {"cortes": cortes, "llamadas": sum(x["llamadas"] for x in ejecs),
            "coste_reservado": str(sum((Decimal(x["coste_reservado"]) for x in ejecs), Decimal("0"))),
            "razonamiento_mediana": median_low(razon) if razon else None, "razonamiento_max": max(razon, default=None),
            "latencia_mediana_ms": median_low(lat) if lat else None, "latencia_max_ms": max(lat, default=None),
            "lentas_40s": sum(1 for v in lat if v >= 40_000)}


def informe_eb(resultado: Mapping[str, Any], anotaciones: Mapping[str, Any],
               anotadas: Mapping[tuple[str, str], str] | None = None) -> dict[str, Any]:
    """Puntúa el resultado contra la anotación humana, con las métricas históricas de G0-b y el desglose de M1."""
    import g0b

    versiones = list(resultado["versiones"])
    ejec = resultado["ejecuciones"]
    anot = {c: anotaciones[c] for c in ejec if c in anotaciones}
    variantes: dict[str, Any] = {}
    for v in versiones:
        propuestas = {c: g0b.Propuesta(caso=c, edicion=ejec[c][v].get("edicion"), numero=ejec[c][v].get("numero"),
                                       motivo=ejec[c][v].get("motivo")) for c in anot}
        m = g0b.medidas(TAREA, anot, propuestas)
        clases: dict[str, int] = defaultdict(int)
        for c in anot:
            clases[clasificar_resultado(ejec[c][v], anot[c], (anotadas or {}).get((c, v)))] += 1
        variantes[v] = {"historico": {"n": m.n, "aciertos": m.aciertos, "aciertos_edicion": m.aciertos_edicion,
                                      "propuestas_concretas": m.propuestas_concretas, "errores": m.errores,
                                      "abstenciones": m.n - m.propuestas_concretas,
                                      "tasa_acierto": m.tasa_acierto, "tasa_error": m.tasa_error},
                        "clasificacion": dict(clases), **_medidas_de([ejec[c][v] for c in anot])}
    clases_comp = {c: clasificar_comparabilidad(ejec[c], versiones) for c in ejec}
    conteo = {k: sum(1 for x in clases_comp.values() if x == k) for k in CLASES}
    ref, cand = versiones[0], versiones[1]
    regresiones = [c for c in anot if _acierta(ejec[c][ref], anot[c]) and not _acierta(ejec[c][cand], anot[c])]
    mejoras = [c for c in anot if _acierta(ejec[c][cand], anot[c]) and not _acierta(ejec[c][ref], anot[c])]
    anadidos = [c for c in anot if _error(ejec[c][cand], anot[c]) and not _error(ejec[c][ref], anot[c])]
    esperada_vista = {}
    for c, clase in clases_comp.items():
        if clase == "investigaciones_distintas" and c in anot:
            aceptables = {anot[c].edicion, *anot[c].equivalentes}
            esperada_vista[c] = {v: bool(aceptables & set(ejec[c][v]["fichas_vistas"])) for v in versiones}
    return {"versiones": versiones, "variantes": variantes, "comparabilidad": clases_comp,
            "conteo_comparabilidad": conteo, "esperada_vista": esperada_vista,
            "regresiones": regresiones,
            "regresiones_estrictas": [c for c in regresiones if clases_comp[c] == "misma_informacion"],
            "mejoras": mejoras, "errores_anadidos": anadidos,
            "cumple_criterio_de_regresion": not regresiones and not anadidos,
            "consultas_no_congeladas": resultado.get("no_congeladas", {})}


# ── Explicaciones para M1 ───────────────────────────────────────────────────────────────────────

COLUMNAS_EXPLICACIONES = ("caso", "variante", "acierto", "edicion", "numero", "explicacion", "respaldada")


def escribir_explicaciones(resultado: Mapping[str, Any], ruta: str | Path) -> None:
    """Una fila por caso y variante, con `respaldada` vacía: la rellena una persona (M1). Permisos 600."""
    import csv

    destino = Path(ruta)
    with destino.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS_EXPLICACIONES)
        w.writeheader()
        for caso, por_version in resultado["ejecuciones"].items():
            for version, x in por_version.items():
                w.writerow({"caso": caso, "variante": version, "acierto": x.get("acierto", ""),
                            "edicion": x.get("edicion") or "", "numero": x.get("numero") or "",
                            "explicacion": x.get("explicacion") or "", "respaldada": ""})
    os.chmod(destino, 0o600)


# ── Línea de órdenes ────────────────────────────────────────────────────────────────────────────

def _analizador() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="orden", required=True)
    e = sub.add_parser("ejecutar")
    e.add_argument("--expediente", required=True)
    e.add_argument("--anotacion", required=True)
    e.add_argument("--prompts", default="4,5a.1", help="versiones, separadas por comas")
    e.add_argument("--recorte-como", default="5a.1")
    e.add_argument("--tope-eur", help="gasto máximo de la ejecución (obligatorio)")
    e.add_argument("--salida", required=True)
    e.add_argument("--explicaciones", help="CSV para anotar si cada explicación está respaldada (M1)")
    i = sub.add_parser("informe")
    i.add_argument("--resultado", required=True)
    i.add_argument("--anotacion", required=True)
    i.add_argument("--anotadas", help="CSV con columnas caso, variante y respaldada (M1)")
    i.add_argument("--salida")
    return p


def _tope(valor: str | None) -> Decimal | None:
    from zascarr.services.ia_ajustes import TOPE_EUR

    try:
        tope = Decimal(valor) if valor else None
    except InvalidOperation:
        return None
    if tope is None or not tope.is_finite() or tope <= 0 or tope > TOPE_EUR:
        return None
    return tope


def _anotaciones(ruta: str) -> dict[str, Any]:
    import g0b

    return {a.caso: a for a in (g0b.anotacion_desde_fila(f) for f in g0b._leer_csv(ruta))}


def main(argv: list[str] | None = None) -> int:
    import structlog

    args = _analizador().parse_args(argv)
    if args.orden == "informe":
        return _informe(args)
    from zascarr.services.ia_mensaje import VERSIONES_PROMPT

    versiones = [v.strip() for v in args.prompts.split(",") if v.strip()]
    if len(versiones) < 2 or any(v not in VERSIONES_PROMPT for v in (*versiones, args.recorte_como)):
        print("Hacen falta al menos dos versiones conocidas: 4, 5a, 5a.1 o 5b.", file=sys.stderr)
        return CODIGO_SIN_ACCION
    tope = _tope(args.tope_eur)
    if tope is None:
        print("Hace falta --tope-eur: un importe mayor que 0 y dentro del máximo de Ajustes.", file=sys.stderr)
        return CODIGO_SIN_ACCION
    structlog.configure(logger_factory=structlog.PrintLoggerFactory(file=sys.stderr))
    return asyncio.run(_ejecutar(args, versiones, tope))


async def _ejecutar(args: argparse.Namespace, versiones: list[str], tope: Decimal) -> int:
    import g0b
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from zascarr.services import investigar_pendiente as ip
    from zascarr.services.ia_ajustes import ia_configurada

    fotos = g0b.cargar_expediente(args.expediente)["tareas"][TAREA]["foto"]
    anot = _anotaciones(args.anotacion)
    faltan = [c for c in fotos if c not in anot]
    if faltan:
        print("Hay casos del expediente sin anotación.", file=sys.stderr)
        return CODIGO_SIN_ACCION
    url = g0b._url_de_la_base()
    await g0b._recargar_ajustes(url)
    ajustes = g0b._ajustes_de_la_instalacion()
    if not getattr(ajustes, "ia_enabled", False) or not ia_configurada(ajustes):
        print("La IA no está activada o le falta configuración en Ajustes.", file=sys.stderr)
        return CODIGO_NO_DISPONIBLE
    motor = create_async_engine(url, poolclass=NullPool, connect_args={"timeout": 10})
    fabrica = async_sessionmaker(motor, expire_on_commit=False)
    try:
        resultado = await correr_eb(
            fotos, versiones=versiones, tope_eur=tope, version_recorte=args.recorte_como,
            crear_contexto=lambda: ip.contexto_produccion(fabrica, url),
            recargar_ajustes=lambda: g0b._recargar_ajustes(url))
    finally:
        await motor.dispose()
    for caso, por_version in resultado["ejecuciones"].items():
        for x in por_version.values():
            x["acierto"] = _acierta(x, anot[caso])
    destino = Path(args.salida)
    destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=1, sort_keys=True), "utf-8")
    os.chmod(destino, 0o600)
    if args.explicaciones:
        escribir_explicaciones(resultado, args.explicaciones)
    return CODIGO_PARADA if resultado["incompleto"] else 0


def _informe(args: argparse.Namespace) -> int:
    resultado = json.loads(Path(args.resultado).read_text("utf-8"))
    anotadas = None
    if args.anotadas:
        import g0b

        anotadas = {(f["caso"], f["variante"]): f["respaldada"] for f in g0b._leer_csv(args.anotadas)
                    if f.get("respaldada") in ("si", "parcial", "no")}
    texto = json.dumps(informe_eb(resultado, _anotaciones(args.anotacion), anotadas),
                       ensure_ascii=False, indent=1, sort_keys=True)
    if args.salida:
        Path(args.salida).write_text(texto, "utf-8")
        os.chmod(args.salida, 0o600)
    else:
        print(texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
