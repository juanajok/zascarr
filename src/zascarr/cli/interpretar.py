# ruff: noqa: E501
"""CLI de BL-INT1 (piloto, solo lectura): cómo se podrían leer los nombres de una carpeta.

    zascarr-interpretar --banco banco.json     # nombres sintéticos de un fichero JSON
    zascarr-interpretar --carpeta RUTA         # lista los nombres, sin abrir ningún archivo
    zascarr-interpretar --registrados --sombra [--casos RUTA]   # por qué no se identifica cada pendiente (BL-INT8)

No hay opción para aplicar ni deshacer: no vincula, no mueve, no escribe. Lee el catálogo en una transacción de solo
lectura y de instantánea estable (`REPEATABLE READ`) que termina en `ROLLBACK`. La salida son contadores:
ni rutas, ni nombres, ni títulos. Especificación: `docs/design/especificacion-BL-INT1.md` y, para la
fidelidad con el importador, las decisiones por archivo y los errores, `docs/design/especificacion-BL-INT4.md`. `--casos` escribe un fichero privado
nuevo con identificadores internos, sin nombres ni rutas.
"""
from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from zascarr.core.cohort import detectar_ordenes_de_lectura
from zascarr.core.interpretaciones import (
    K_MAXIMO,
    TEXTO_CANDIDATA_SIN_NUMERO,
    TEXTO_ENTRADA,
    TEXTO_HUECO,
    TEXTO_PIE,
    TEXTOS,
    TEXTOS_ABSTENCION,
    Decisiones,
    MotivoAbstencion,
    Tipo,
    V,
    Veredicto,
    contraste_agregado,
    evaluar,
    huecos_de_carpeta,
    informe_agregado,
    lectura_de,
)
from zascarr.services.decision_interpretacion import MedicionIncompleta, decidir_archivo
from zascarr.services.importer import parsear_nombre

#: R14: la primera sentencia de la transacción; todos los archivos ven el mismo estado del catálogo.
SENTENCIA_INSTANTANEA = "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"

#: Frases de la consola que no salen de `TEXTOS` (BL-INT4 §2.4). Sin vocabulario técnico (A2/U20).
TEXTOS_CONSOLA = {
    "comprobados": "Se han comprobado {ok} de {total} archivos.",
    "catalogo": "Catálogo: {s} series, {i} números, {f} archivos.",
    "incompleta": ("La medición está INCOMPLETA: se perdió la conexión con el catálogo. "
                   "Estas cifras no son definitivas."),
    "formas": "Formas de leer: {g} generadas, {c} conservadas, {s} elegidas.",
    "consultadas": "Se ha consultado al catálogo con {q} de ellas.",
    "descartadas": "Descartadas: {e} por empate, {ne} por no ser la mejor y {k} por el límite de {K}.",
    "varias_formas": "{n} nombres se pueden leer de más de una forma.",
    "clave_compartida": "{n} nombres comparten título y número con otro de su carpeta.",
    "senales_propias": "{n} nombres llevan señales propias (anual, especial, formato, volumen…).",
    "lecturas_propias": "{n} nombres se han leído de una forma distinta a la que usa la importación.",
    "coinciden": "  {n} dan el mismo resultado con las dos formas.",
    "serie_distinta": "  {n} llevan a otra serie.",
    "numero_distinto": "  {n} llevan a la misma serie, pero a otro número.",
    "solo_piloto": "  {n} solo se resuelven con la forma elegida aquí.",
    "solo_importador": "  {n} solo se resuelven con la forma de la importación.",
    "no_comparadas": "  {n} no se han podido comparar.",
    "contraste_cabecera": "Contraste con lo que hay ahora en la biblioteca. Coincidir no prueba que esté bien.",
    "asignados": "{n} nombres ya tienen un número asignado.",
    "asig_coinciden": "  {n} coinciden con la asignación actual.",
    "asig_otra_serie": "  {n} apuntan a otra serie.",
    "asig_otro_numero": "  {n} apuntan a la misma serie, pero a otro número.",
    "asig_sin_destino": "  {n} no tienen destino con esta lectura.",
    "pendientes": "{n} nombres están pendientes de asignar.",
    "pend_destino": "  {n} tienen destino con número.",
    "pend_sin_numero": "  {n} tienen serie candidata, pero falta el número en el catálogo.",
    "pend_sin_destino": "  {n} siguen sin destino.",
    "sin_fila": "{n} nombres no están registrados.",
}


class _Parser(argparse.ArgumentParser):
    def parse_args(self, args=None, namespace=None):
        ns = super().parse_args(args, namespace)
        if ns.contrastar and not ns.carpeta:
            self.error("--contrastar solo se usa con --carpeta")
        if ns.registrados != ns.sombra:
            self.error("--registrados y --sombra se usan juntos")
        if ns.registrados and ns.detalle:
            self.error("--detalle no se usa con --registrados")
        if ns.casos and not ns.sombra:
            self.error("--casos solo se usa con --registrados --sombra")
        return ns


def construir_parser() -> argparse.ArgumentParser:
    p = _Parser(
        prog="zascarr-interpretar",
        description="Muestra, sin cambiar nada, cómo se podrían leer los nombres de una carpeta.")
    origen = p.add_mutually_exclusive_group(required=True)
    origen.add_argument("--banco", type=Path, help="JSON con filas {nombre, carpeta} sintéticas")
    origen.add_argument("--carpeta", type=Path, help="carpeta cuyos nombres se leen (sin abrirlos)")
    origen.add_argument("--registrados", action="store_true", help="los archivos registrados en la biblioteca, sin tocar el disco")
    p.add_argument("--sombra", action="store_true",
                   help="con --registrados: repite la decisión de hoy y cuenta por qué no se identifica cada pendiente")
    p.add_argument("--casos", type=Path, help="con --sombra: fichero nuevo y privado con un caso por pendiente, sin nombres")
    p.add_argument("--detalle", action="store_true",
                   help="una línea por archivo (ordinal alfabético y veredicto), sin nombres")
    p.add_argument("--contrastar", action="store_true",
                   help="con --carpeta: contrasta cada nombre con lo que hay ahora en la biblioteca (solo lectura)")
    return p


def lineas_de_detalle(veredictos) -> list[str]:
    """Una línea por archivo, sin nombre ni ruta: ordinal, veredicto, número leído, serie propuesta y códigos."""
    lineas = []
    for n, v in enumerate(veredictos, 1):
        serie = str(v.resultado.series_id)[:8] if getattr(v.resultado, "series_id", None) else "-"
        linea = (f"{n:>3} {v.veredicto.value} tipo={v.interpretacion.tipo.value} "
                 f"numero={v.interpretacion.numero or '-'} serie={serie}")
        if v.motivo is not None:
            linea += f" motivo={v.motivo.value}"
        if v.formas is not None:
            linea += f" formas={v.formas.generadas}/{v.formas.conservadas}/{v.formas.consultadas}"
        if v.coincidencia is not None:
            linea += f" coincidencia={v.coincidencia}"
        lineas.append(linea)
    return lineas


# Resumen propio cuando el texto cortado en el primer «{» no se entiende (BL-INT3 R9).
RESUMENES = {V.EDICION_POR_CONFIRMAR: "La carpeta superior menciona una editorial. Falta confirmar la edición."}


def lineas_de_resumen(agg: dict[str, int]) -> list[str]:
    """Una línea por veredicto presente y, para la abstención, una por motivo presente (BL-INT4 §2.4)."""
    lineas = []
    for v in V:
        if v in (V.ABSTENCION, V.ERROR_EVALUACION):
            continue
        n = agg.get(v.value, 0) - (agg.get("candidata_sin_numero_en_catalogo", 0) if v is V.CANDIDATA else 0)
        if n:
            lineas.append(f"{n:>6}  {RESUMENES.get(v) or TEXTOS[v].split('{')[0].rstrip(' (:')}")
    for motivo in MotivoAbstencion:
        if agg.get(f"abstencion_{motivo.value}"):
            lineas.append(f"{agg[f'abstencion_{motivo.value}']:>6}  {TEXTOS_ABSTENCION[motivo]}")
    if agg.get("candidata_sin_numero_en_catalogo"):
        lineas.append(f"{agg['candidata_sin_numero_en_catalogo']:>6}  {TEXTO_CANDIDATA_SIN_NUMERO}")
    if agg.get(V.ERROR_EVALUACION.value):
        lineas.append(f"{agg[V.ERROR_EVALUACION.value]:>6}  {TEXTOS[V.ERROR_EVALUACION]}")
    return lineas


def lineas_de_formas(agg: dict[str, int]) -> list[str]:
    t = TEXTOS_CONSOLA
    lineas = [
        t["formas"].format(g=agg["formas_generadas"], c=agg["formas_conservadas"], s=agg["formas_seleccionadas"]),
        t["consultadas"].format(q=agg["formas_consultadas"]),
        t["descartadas"].format(e=agg["formas_descartadas_por_empate"], ne=agg["formas_no_elegidas"],
                                k=agg["formas_descartadas_por_limite"], K=K_MAXIMO)]
    for clave, texto in (("nombres_con_varias_formas", "varias_formas"), ("nombres_con_clave_compartida", "clave_compartida"),
                         ("nombres_con_senales_propias", "senales_propias"), ("lecturas_propias", "lecturas_propias")):
        if agg.get(clave):
            lineas.append(t[texto].format(n=agg[clave]))
    if agg.get("lecturas_propias"):
        for clave, texto in (("decisiones_coincidentes", "coinciden"), ("serie_distinta", "serie_distinta"),
                             ("numero_distinto", "numero_distinto"), ("solo_piloto_resuelve", "solo_piloto"),
                             ("solo_importador_resuelve", "solo_importador"), ("comparacion_no_posible", "no_comparadas")):
            if agg.get(clave):
                lineas.append(t[texto].format(n=agg[clave]))
    return lineas


#: (contador del grupo, texto del grupo, hijos [(contador, texto)]) de R13, en el orden en que se imprimen.
_GRUPOS_DE_CONTRASTE = (
    ("vinculados_actuales", "asignados", (("vinculado_reproduce", "asig_coinciden"),
                                          ("vinculado_contradice_serie", "asig_otra_serie"),
                                          ("vinculado_contradice_numero", "asig_otro_numero"),
                                          ("vinculado_sin_resolver", "asig_sin_destino"))),
    ("pendientes_actuales", "pendientes", (("pendiente_con_destino", "pend_destino"),
                                           ("pendiente_serie_sin_numero", "pend_sin_numero"),
                                           ("pendiente_sin_destino", "pend_sin_destino"))),
    ("sin_fila", "sin_fila", ()),
)


def lineas_de_contraste(c: dict[str, int]) -> list[str]:
    t = TEXTOS_CONSOLA
    lineas = [t["contraste_cabecera"]]
    for clave, texto, hijos in _GRUPOS_DE_CONTRASTE:
        if c[clave]:
            lineas.append(t[texto].format(n=c[clave]))
            lineas += [t[h].format(n=c[k]) for k, h in hijos if c[k]]
    return lineas


def _nombres(args) -> dict[str, list[str]]:
    """R10: siempre ordenado, por carpeta y por nombre, venga del JSON o del disco."""
    if args.banco:
        filas = json.loads(args.banco.read_text(encoding="utf-8"))
        por: dict[str, list[str]] = {}
        for f in filas:
            por.setdefault(f["carpeta"], []).append(f["nombre"])
        return {c: sorted(ns) for c, ns in sorted(por.items())}
    with os.scandir(args.carpeta) as it:
        return {str(args.carpeta): sorted(e.name for e in it if e.is_file())}


@dataclass
class Medicion:
    veredictos: list[Veredicto] = field(default_factory=list)
    agg: dict[str, int] = field(default_factory=dict)
    huecos: list[int] = field(default_factory=list)
    detalle: list[str] = field(default_factory=list)
    contraste: dict[str, int] | None = None
    catalogo: tuple[int, int, int] = (0, 0, 0)
    incompleta: bool = False
    sin_comprobar: int = 0


async def medir(args) -> Medicion:
    from sqlalchemy import text

    from zascarr.core.matcher import SeriesMatcher
    from zascarr.database import async_session_factory

    carpetas = _nombres(args)
    m = Medicion()
    vinculos: dict[str, tuple[Any, Any]] = {}
    async with async_session_factory() as db:
        await db.execute(text(SENTENCIA_INSTANTANEA))
        matcher = SeriesMatcher(db)
        m.catalogo = tuple((await db.execute(text(
            "SELECT (SELECT count(*) FROM series), (SELECT count(*) FROM issues), (SELECT count(*) FROM files)"))).one())
        editoriales = frozenset(r[0] for r in (await db.execute(text("SELECT name FROM publishers"))))
        publishers = {str(r[0]): r[1] for r in (await db.execute(text(
            "SELECT s.id, p.name FROM series s JOIN publishers p ON p.id = s.publisher_id")))}
        pendientes_de = [len(ns) for ns in carpetas.values()]
        try:
            for carpeta_n, (carpeta, nombres) in enumerate(carpetas.items(), 1):
                pistas = detectar_ordenes_de_lectura(nombres)
                parseds = {n: parsear_nombre(Path(carpeta) / n, pistas.get(n))[0] for n in nombres}
                decisiones, coincidencias = Decisiones(), {}
                for n in nombres:  # `decide()` es asíncrono: se precalcula y `evaluar` sigue puro
                    i = lectura_de(n, carpeta, editoriales, parseds[n]).elegidas[0]
                    if i.tipo is Tipo.NUMERADO:
                        r = await decidir_archivo(db, matcher, Path(carpeta) / n, i, parseds[n])
                        decisiones.registrar(carpeta, n, i, r.decision)
                        if r.coincidencia is not None:
                            coincidencias[n] = r.coincidencia
                vs = [dataclasses.replace(v, coincidencia=coincidencias.get(v.nombre)) for v in evaluar(
                    nombres, carpeta=carpeta, editoriales=editoriales, decidir=decisiones.de(carpeta),
                    publisher_de=lambda sid: publishers.get(str(sid)), parseds=parseds)]
                m.veredictos += vs
                if args.detalle:
                    m.detalle += [f"[{carpeta_n}]"] + lineas_de_detalle(vs)
                m.huecos += huecos_de_carpeta([v.interpretacion for v in vs])
                pendientes_de[carpeta_n - 1] = 0
                if args.contrastar:
                    rutas = {str(Path(carpeta) / n): n for n in nombres}
                    filas = await db.execute(text(
                        "SELECT f.file_path, i.series_id, f.issue_id FROM files f "
                        "LEFT JOIN issues i ON i.id = f.issue_id WHERE f.file_path = ANY(:rutas)"), {"rutas": list(rutas)})
                    for ruta, serie, issue in filas:
                        vinculos[rutas[ruta]] = (serie, issue)
        except MedicionIncompleta:
            m.incompleta = True
            m.sin_comprobar = sum(pendientes_de)
        await db.rollback()
    m.agg = informe_agregado(m.veredictos, m.sin_comprobar)
    if args.contrastar:
        m.contraste = contraste_agregado(m.veredictos, vinculos)
    return m


def imprimir(m: Medicion) -> None:
    t, agg = TEXTOS_CONSOLA, m.agg
    print(TEXTO_ENTRADA)
    print(f"{agg['total']} nombres leídos.")
    print(t["comprobados"].format(ok=agg["archivos_evaluados"], total=agg["total"]))
    if m.incompleta:
        print(t["incompleta"])
    print(t["catalogo"].format(s=m.catalogo[0], i=m.catalogo[1], f=m.catalogo[2]))
    for linea in [*lineas_de_resumen(agg), *lineas_de_formas(agg), *m.detalle]:
        print(linea)
    if m.contraste is not None:
        for linea in lineas_de_contraste(m.contraste):
            print(linea)
    for n in m.huecos:
        print(TEXTO_HUECO.format(n=n))
    print(TEXTO_PIE)


#: Etiquetas del informe de BL-INT8 que no salen tal cual del código (tildes).
_ETIQUETAS_SOMBRA = {"titulo_quiza_mal_leido": "título quizá mal leído", "numeracion_incompatible": "numeración incompatible",
                     "serie_sin_ese_numero": "serie sin ese número", "informacion_insuficiente": "información insuficiente",
                     "sin_funcion": "sin función acreditada", "sin_titulo": "sin título", "sin_numero": "sin número",
                     "sin_numeros": "sin números", "numero_ocupado": "número con archivos de otro título", "error": "error técnico"}


def lineas_de_sombra(r: dict[str, Any]) -> list[str]:
    """El informe de BL-INT8 en recuentos: ni nombres, ni rutas, ni títulos."""
    def n(x: dict[str, int]) -> str:
        return f"{x['archivos']} archivos en {x['carpetas']} carpetas"

    def lista(xs: dict[str, dict[str, int]]) -> list[str]:
        return [f"  {': '.join(_ETIQUETAS_SOMBRA.get(x, x.replace('_', ' ')) for x in k.split('/'))}: {n(v)}" for k, v in xs.items() if v["archivos"]]
    c, b, a = r["cabecera"], r["beneficio"], r["altas"]
    una = a["homogenea"]
    lineas = [
        "Por qué no se identifican los archivos registrados. No se ha cambiado nada.", f"Huella de los archivos {c['huella_ids'][:12]} y de los módulos {c['sha_modulos'][:12]}.",
        TEXTOS_CONSOLA["catalogo"].format(s=c["series"], i=c["numeros"], f=c["archivos"]),
        f"Pendientes: {n(r['pendientes'])}. Asignados: {n(r['vinculados'])}. Se mira solo el nombre, no el interior."]
    if r["inestables"]["archivos"] or r["vinculados_inestables"]["archivos"]:
        lineas.append(f"ATENCIÓN: la decisión cambia al repetirla en {n(r['inestables'])} pendientes y en {n(r['vinculados_inestables'])} "
                      "asignados. Quedan fuera de lo que sigue.")
    else:
        lineas.append("La decisión de hoy no cambia al repetirla en otro orden.")
    lineas.append(f"Títulos con más de cinco series igual de parecidas: {r['corte_empatado']['titulos']} ({r['corte_empatado']['archivos']} archivos).")
    lineas += ["Por qué no se identifican. «Sin serie candidata» significa que no se ha encontrado, no que no exista.", *lista(r["causas"]),
               "Con más detalle:", *lista(r["subcausas"]), f"  posible obra entera, sin número: {n(r['obra_entera_posible'])}",
               "Qué se ganaría con otra lectura del número:",
               f"  {b['adicional']} de {b['pendientes']} pendientes la tienen; {b['ya_en_interfaz']} ya se ven en «Por revisar» y {b['restantes']} no.",
               f"  Como máximo se identificarían {b['alcanzable']}, en {b['grupos_alcanzables']} grupos independientes.",
               f"Carpetas sin serie candidata, con {a['titulos_distintos']} títulos distintos. Es una estimación: el mismo título no prueba la misma serie.",
               f"  Un solo título: {n(una)}. Por tamaño, sin repetir archivos:", *(f"  {x}" for x in lista(una["tramos"])),
               "  Acumulado (los tramos se incluyen unos a otros: no se suman):", *(f"  {x}" for x in lista(una["acumulado"])),
               f"  Con tres o más archivos, serían {una['titulos_3+']} títulos. Numeración:", *(f"  {x}" for x in lista(una["numeracion"])),
               f"  Un título con señales contradictorias: {n(a['senales_contradictorias'])}.",
               f"  Mezcladas: {n(a['mezclada'])}; dentro hay {a['mezclada']['grupos_de_3_o_mas']['grupos']} grupos de tres o más con "
               f"{a['mezclada']['grupos_de_3_o_mas']['archivos']} archivos.",
               TEXTOS_CONSOLA["contraste_cabecera"]]
    for grupo, titulo in (("a_mano", "Asignados a mano"), ("resto", "Asignados de otra forma")):
        x = r["contraste"][grupo]
        lineas.append(f"  {titulo}: {x['mismo_numero']} coinciden, {x['otro_numero']} van a otro número, {x['otra_serie']} a otra serie "
                      f"y {x['sin_destino']} no tienen destino.")
    return [*lineas, TEXTO_PIE]


def _casos(m: Any) -> dict[str, Any]:
    """Un caso por pendiente. El grupo es un ordinal: la carpeta no sale."""
    pendientes = [f for f in m.fichas if not f.vinculado]
    grupo = {c: i for i, c in enumerate(sorted({f.carpeta for f in pendientes}), 1)}
    return {"cabecera": m.informe["cabecera"], "casos": [
        {"id": f.id, "causa": f.causa.value, "subcausa": f.sub.value if f.sub else None, "estable": f.estable,
         "lectura_adicional": f.adicional, "en_interfaz": f.en_interfaz, "grupo": grupo[f.carpeta]} for f in pendientes]}


async def _ejecutar_sombra(args) -> int:
    from sqlalchemy import text

    from zascarr.config import get_settings
    from zascarr.database import async_session_factory
    from zascarr.services import identificacion_sombra

    if args.casos and os.path.lexists(args.casos):
        print("El fichero de casos ya existe. Elige otro nombre: no se sobrescribe.", file=sys.stderr)
        return 2
    async with async_session_factory() as db:
        await db.execute(text(SENTENCIA_INSTANTANEA))
        try:
            m = await identificacion_sombra.medir(db, biblioteca=get_settings().library_path)
        except MedicionIncompleta:
            print(TEXTOS_CONSOLA["incompleta"])
            return 2
        finally:
            await db.rollback()
    if args.casos:
        with os.fdopen(os.open(args.casos, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
            json.dump(_casos(m), f, ensure_ascii=False, indent=1)
    print("\n".join(lineas_de_sombra(m.informe)))
    return 0


async def ejecutar(args) -> int:
    if args.sombra:
        return await _ejecutar_sombra(args)
    m = await medir(args)
    imprimir(m)
    return 2 if m.incompleta else 0


def main(argv: list[str] | None = None) -> int:
    return asyncio.run(ejecutar(construir_parser().parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
