#!/usr/bin/env python3
# ruff: noqa: E501
"""BL-IA08b, E4-2b: piloto 2 de solo lectura (numeraciones irregulares) de Comic Vine y Tebeosfera.

Solicitud y especificación: `docs/design/solicitud-E4-2b-piloto2-BL-IA08b.md` y `docs/design/especificacion-E4-2b-ejecutor.md`
(0 € de IA; sin BD ni biblioteca). Solo viajan identificadores públicos (id de volumen, slug de colección).
Cada salto HTTP pasa por `_enviar` (tope máximo 60, redirecciones y reintentos incluidos). Respeta los interruptores de Ajustes (ADR 0013).
La aprobación va ligada al SHA-256 del fichero de objetivos. No guarda URLs, claves ni cabeceras ni HTML de Tebeosfera.

    python e4_2b_ia08b.py --objetivos objetivos.json --aprobado-sha256 HASH --salida DIR [--capturas e4-2.json] [--tope 60]
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cap_a_ia08 import (  # noqa: E402
    CODIGO_SIN_ACCION,
    CODIGO_TOPE,
    Limitador,
    Registro,
    TopeAlcanzado,
    escribir_privado,
    instalar,
    recargar_ajustes,
)
from e4_2_ia08b import validar_objetivos as _validar_basicos  # noqa: E402

TOPE_PILOTO = 60                       # máximo duro autorizado por el PO (2026-12-18)
PAGINA_CV = 100                        # tamaño de página de Comic Vine
_NOMBRE_HTTP = {"comic_vine": "comicvine", "tebeosfera": "tebeosfera"}
_ENTERO = re.compile(r"\d+")
_NUMERO = re.compile(r"(\d+(?:\.\d+)?)(.*)")
REGLAS = ("R-a", "R-b", "R-c", "R-d1", "R-d2")
__all__ = ["CODIGO_TOPE", "CODIGO_SIN_ACCION"]


# ───────────────────────────── objetivos y plan ─────────────────────────────

def validar_objetivos(objetivos: Any) -> dict[str, Any]:
    """Ids de Comic Vine, slugs de Tebeosfera, slugs a reanalizar sin red y páginas extra (0–2, solo para ids del plan)."""
    if not isinstance(objetivos, dict) or not objetivos or set(objetivos) - {"comic_vine", "tebeosfera", "reanalizar_sin_red", "paginas_extra_comic_vine"}:
        raise ValueError("objetivos: claves no admitidas")
    limpio: dict[str, Any] = {}
    basicos = {k: objetivos[k] for k in ("comic_vine", "tebeosfera") if k in objetivos}
    if basicos:
        limpio.update(_validar_basicos(basicos))
    if "reanalizar_sin_red" in objetivos:
        limpio["reanalizar_sin_red"] = _validar_basicos({"tebeosfera": objetivos["reanalizar_sin_red"]})["tebeosfera"]
    if "paginas_extra_comic_vine" in objetivos:
        extra = objetivos["paginas_extra_comic_vine"]
        ids = {str(i) for i in limpio.get("comic_vine", [])}
        if not isinstance(extra, dict):
            raise ValueError("paginas_extra_comic_vine: debe ser un objeto")
        for clave, n in extra.items():
            if clave not in ids or isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= 2:
                raise ValueError("paginas_extra_comic_vine: solo ids del plan y de 0 a 2 páginas")
        limpio["paginas_extra_comic_vine"] = dict(extra)
    if not limpio:
        raise ValueError("objetivos: vacíos")
    return limpio


def peticiones_previstas(objetivos: dict[str, Any]) -> int:
    """Dos por volumen de Comic Vine, las páginas extra pedidas y una por colección de Tebeosfera (el reanálisis no cuenta)."""
    return (2 * len(objetivos.get("comic_vine", [])) + sum(objetivos.get("paginas_extra_comic_vine", {}).values())
            + len(objetivos.get("tebeosfera", [])))


def comprobar_plan(objetivos: dict[str, Any], tope: int, ya_consumidas: int = 0) -> None:
    """El tope pedido más lo ya consumido en ejecuciones anteriores no puede superar el máximo autorizado."""
    if isinstance(tope, bool) or isinstance(ya_consumidas, bool) or tope < 1 or ya_consumidas < 0:
        raise ValueError("el tope debe ser positivo y las peticiones ya consumidas no pueden ser negativas")
    if tope + ya_consumidas > TOPE_PILOTO:
        raise ValueError(f"el máximo autorizado es {TOPE_PILOTO} en total (tope {tope} + ya consumidas {ya_consumidas})")
    if peticiones_previstas(objetivos) > tope:
        raise ValueError(f"el plan ({peticiones_previstas(objetivos)}) supera el tope ({tope})")


def extremo_de_comic_vine(valor: Any) -> str | None:
    """`first_issue`/`last_issue` llegan como diccionarios: solo se conserva su `issue_number` (nada de `name` ni URL)."""
    if isinstance(valor, dict):
        valor = valor.get("issue_number")
    return None if valor is None else str(valor)


def extremo_completo(valor: Any) -> dict[str, Any] | None:
    """Extremo declarado por Comic Vine: id público y literal original del número (nada de `name` ni URL)."""
    if isinstance(valor, dict):
        literal = valor.get("issue_number")
        return None if literal is None else {"id": valor.get("id"), "literal": str(literal)}
    return None if valor is None else {"id": None, "literal": str(valor)}


def cargar_objetivos(ruta: Path, esperado: str) -> dict[str, Any]:
    """Hash y contenido salen de los MISMOS bytes: lo aprobado es lo que se ejecuta."""
    datos = Path(ruta).read_bytes()
    if hashlib.sha256(datos).hexdigest() != (esperado or "").lower():
        raise ValueError("el fichero de objetivos no es el aprobado (SHA-256 distinto)")
    return validar_objetivos(json.loads(datos.decode("utf-8")))


def verificar_hash(ruta: Path, esperado: str) -> None:
    """La aprobación del PO está ligada al contenido exacto del fichero de objetivos."""
    if hashlib.sha256(ruta.read_bytes()).hexdigest() != (esperado or "").lower():
        raise ValueError("el fichero de objetivos no es el aprobado (SHA-256 distinto)")


# ───────────────────────────── paginación (E1) ─────────────────────────────

def clave_numerica(literal: Any) -> tuple[Decimal, str] | None:
    """Clave exacta de un número literal (`Decimal` y sufijo): sin coma flotante, para decimales y sufijos."""
    m = _NUMERO.fullmatch(str(literal).strip()) if literal is not None else None
    return (Decimal(m.group(1)), m.group(2).strip().lower()) if m else None


def _ext(valor: Any) -> dict[str, Any] | None:
    return valor if isinstance(valor, dict) else extremo_completo(valor)


def evaluar_paginacion(*, total_declarado: int | None, paginas: list[list[dict]], primero: Any, ultimo: Any) -> dict[str, Any]:
    """Registra lo recibido por página, los únicos, los duplicados y los extremos; nunca infiere exhaustividad editorial."""
    vistos: dict[Any, dict[str, Any]] = {}
    recibidos = 0
    for pagina in paginas:
        for r in pagina:
            recibidos += 1
            vistos.setdefault(r.get("id"), {"id": r.get("id"), "literal": str(r.get("issue_number")), "fecha": r.get("cover_date") or None})
    unicos = len(vistos)
    pendientes = None if total_declarado is None else max(0, total_declarado - unicos)
    registros = list(vistos.values())
    con_clave = [(clave_numerica(r["literal"]), r) for r in registros]
    con_clave = [(k, r) for k, r in con_clave if k is not None]
    menor = min(con_clave, key=lambda t: t[0])[1] if con_clave else None
    mayor = max(con_clave, key=lambda t: t[0])[1] if con_clave else None
    con_fecha = [r for r in registros if r["fecha"]]
    corto = lambda r: None if r is None else {"id": r["id"], "literal": r["literal"]}      # noqa: E731
    por_fecha = {"primero": None, "ultimo": None}
    if con_fecha:
        por_fecha = {"primero": {**corto(min(con_fecha, key=lambda r: r["fecha"])), "fecha": min(con_fecha, key=lambda r: r["fecha"])["fecha"]},
                     "ultimo": {**corto(max(con_fecha, key=lambda r: r["fecha"])), "fecha": max(con_fecha, key=lambda r: r["fecha"])["fecha"]}}
    dec_p, dec_u = _ext(primero), _ext(ultimo)
    coinciden = equivalentes = None
    if menor and mayor and dec_p and dec_u:
        coinciden = dec_p["literal"].strip() == menor["literal"] and dec_u["literal"].strip() == mayor["literal"]
        equivalentes = (clave_numerica(dec_p["literal"]) is not None and clave_numerica(dec_p["literal"]) == clave_numerica(menor["literal"])
                        and clave_numerica(dec_u["literal"]) == clave_numerica(mayor["literal"]))
    return {"total_declarado": total_declarado, "por_pagina": [len(p) for p in paginas], "recibidos": recibidos, "unicos": unicos,
            "duplicados_entre_paginas": recibidos - unicos, "pendientes": pendientes,
            "extremos_coinciden": coinciden, "extremos_equivalencia_numerica": equivalentes,
            "extremos": {"declarados": {"primero": dec_p, "ultimo": dec_u}, "observados": {"menor": corto(menor), "mayor": corto(mayor)},
                         "recibidos": {"primero": corto(registros[0]) if registros else None, "ultimo": corto(registros[-1]) if registros else None},
                         "por_fecha": por_fecha},
            "cobertura": "agotada_sin_pendientes" if pendientes == 0 else "parcial",
            "exhaustividad_editorial": False, "literales": [r["literal"] for r in registros]}


# ───────────────────────── clasificación por regla (E2, E3) ─────────────────────────

def _regla(dictamen: str, via: str | None = None, senales: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"dictamen": dictamen, "via": via, "senales": list(senales)}


def clasificar(h: dict[str, Any]) -> dict[str, Any]:
    """Dictamen individual de R-a, R-b, R-c, R-d1 y R-d2, con resumen por objetivo.

    Un contraejemplo se acredita por contradicción directa o por dos señales independientes; una señal indirecta sola
    es `no_concluyente`.
    """
    lit = [str(x) for x in h.get("literales") or []]
    formas = h.get("formas_dudosas") or []
    cantidad = h.get("cantidad_declarada")
    reglas: dict[str, dict[str, Any]] = {}

    clases = set(h.get("clases_no_ordinarias") or []) | ({"desconocida"} if formas else set())
    if clases & {"variante", "extra", "especial"}:                   # niega «registros = números ordinarios»; no prueba que falten entregas
        reglas["R-a"] = _regla("contraejemplo_acreditado", "contradiccion_directa", ("variante_extra_o_especial",))
    elif clases:                                                     # sin literal, compuesto o desconocida: no se sabe qué son
        reglas["R-a"] = _regla("no_concluyente")
    elif cantidad is not None and lit and cantidad == len(lit):
        reglas["R-a"] = _regla("sin_contraejemplo")
    else:
        reglas["R-a"] = _regla("no_concluyente")

    ext = h.get("extremos_coinciden")
    if clases & {"sin_literal", "compuesto", "desconocida"}:         # el extremo declarado puede ser justo un registro sin literal
        ext = None
    reglas["R-b"] = (_regla("contraejemplo_acreditado", "dos_senales", ("extremos_declarados", "extremos_enumerados")) if ext is False
                     else _regla("sin_contraejemplo") if ext is True else _regla("no_concluyente"))

    rec = h.get("recuento_coincide")
    if clases & {"sin_literal", "compuesto", "desconocida"}:
        rec = None
    if h.get("cierre") is True and (ext is False or rec is False):
        reglas["R-c"] = _regla("contraejemplo_acreditado", "dos_senales", ("coleccion_cerrada", "discrepancia_de_recuento_o_extremos"))
    elif h.get("cierre") is True and (ext is True or rec is True):
        reglas["R-c"] = _regla("sin_contraejemplo")
    else:
        reglas["R-c"] = _regla("no_concluyente")

    enteros = [int(x) for x in lit if _ENTERO.fullmatch(x)]
    if any(not _ENTERO.fullmatch(x) for x in lit):
        reglas["R-d1"] = _regla("contraejemplo_acreditado", "contradiccion_directa", ("literal_no_entero",))
    elif not enteros or clases & {"sin_literal", "compuesto", "desconocida"}:      # otro sistema de numeración posible
        reglas["R-d1"] = _regla("no_concluyente")
    elif set(range(min(enteros), max(enteros) + 1)) == set(enteros):
        reglas["R-d1"] = _regla("sin_contraejemplo")
    elif cantidad is not None and cantidad == len(set(enteros)):
        reglas["R-d1"] = _regla("contraejemplo_acreditado", "dos_senales", ("huecos_enteros", "cantidad_igual_a_observados"))
    else:
        reglas["R-d1"] = _regla("no_concluyente")

    claves = [k for k in (clave_numerica(x) for x in lit) if k is not None]
    if not claves or clases & {"sin_literal", "compuesto", "desconocida"}:
        reglas["R-d2"] = _regla("no_concluyente")
    elif min(claves)[0] != 1:
        reglas["R-d2"] = _regla("contraejemplo_acreditado", "contradiccion_directa", ("primer_numero_distinto_de_1",))
    else:
        reglas["R-d2"] = _regla("sin_contraejemplo")

    dictamenes = {r["dictamen"] for r in reglas.values()}
    resumen = ("contraejemplo_acreditado" if "contraejemplo_acreditado" in dictamenes
               else "sin_contraejemplo" if dictamenes == {"sin_contraejemplo"} else "no_concluyente")
    return {"reglas": reglas, "resumen": resumen}


# ───────────────────────────── Tebeosfera ─────────────────────────────

def _booleano(consistencia: Any) -> bool | None:
    valor = getattr(consistencia, "value", consistencia)
    return True if valor == "coincide" else False if valor == "discrepa" else None


def resumen_observacion(obs: Any, cerrada: bool | None = None) -> dict[str, Any]:
    """Agregado de la observación de una colección: sin HTML ni URL; solo identificadores públicos y literales."""
    declarado = obs.declarado
    return {"literales": [n.literal for n in obs.numeros], "formas_dudosas": list(obs.formas_dudosas),
            "otros": [{"clase": o.clase.value, "literal": o.literal, "cifras": list(o.cifras)} for o in obs.otros],
            "enlaces": list(obs.enlaces), "ajenos": list(obs.ajenos),
            "incidencias": {i.codigo: i.cantidad for i in obs.incidencias}, "cobertura": obs.cobertura.value,
            "consistencia_extremos": obs.consistencia_extremos.value, "consistencia_recuento": obs.consistencia_recuento.value,
            "declarado": None if declarado is None else {"inicio": declarado.inicio, "fin": declarado.fin, "cantidad": declarado.cantidad},
            "cierre": cerrada}


def _hechos_de_resumen(r: dict[str, Any]) -> dict[str, Any]:
    declarado = r.get("declarado") or {}
    return {"literales": r.get("literales", []), "formas_dudosas": r.get("formas_dudosas", []),
            "clases_no_ordinarias": sorted({o["clase"] for o in r.get("otros", [])}),
            "cantidad_declarada": declarado.get("cantidad"), "cierre": r.get("cierre"),
            "extremos_coinciden": _booleano(r.get("consistencia_extremos")), "recuento_coincide": _booleano(r.get("consistencia_recuento"))}


def reanalizar(slugs: list[str], ruta_capturas: Path) -> list[dict[str, Any]]:
    """Reanaliza capturas locales de un piloto anterior: sin red, sin consumir tope."""
    from zascarr.services.tebeosfera import _parse_collection

    datos = json.loads(Path(ruta_capturas).read_text(encoding="utf-8"))
    cuerpos = {o["objetivo"]: (o.get("respuestas") or [{}])[0].get("cuerpo") for o in datos.get("objetivos", []) if o.get("fuente") == "tebeosfera"}
    salida = []
    for slug in slugs:
        if not cuerpos.get(slug):
            raise ValueError("falta la captura local de un objetivo a reanalizar")
        c = _parse_collection(cuerpos[slug], slug)
        if c is None or c.observacion is None:
            raise ValueError("la captura local no se puede leer")
        resumen = resumen_observacion(c.observacion, None if c.anio is None else c.anio_fin is not None)
        salida.append({"fuente": "captura_local", "objetivo": slug, "estado": "ok", "saltos": 0, "resumen_observacion": resumen,
                       "clasificacion": clasificar(_hechos_de_resumen(resumen))})
    return salida


# ───────────────────────────── ejecución ─────────────────────────────

async def _volumen_cv(vid: int, plan: dict[str, Any], volumen, pagina) -> dict[str, Any]:
    datos = await volumen(vid)
    detalle = (datos or {}).get("volumen")
    total = (datos or {}).get("lista_total")
    paginas = [(datos or {}).get("lista") or []]
    notas: list[str] = []
    extra = plan.get("paginas_extra_comic_vine", {}).get(str(vid), 0)
    if isinstance(total, int) and total > PAGINA_CV:
        for k in range(1, extra + 1):
            if PAGINA_CV * k >= total:
                break
            paginas.append(await pagina(vid, PAGINA_CV * k))
        if sum(len(p) for p in paginas) < total:
            notas.append("lista_truncada")
    if not detalle and not paginas[0]:
        return {"volumen": None}
    pag = evaluar_paginacion(total_declarado=total, paginas=paginas, primero=(detalle or {}).get("primero"), ultimo=(detalle or {}).get("ultimo"))
    cantidad = (detalle or {}).get("cantidad")
    completa = pag["pendientes"] == 0
    ext_ok = None if pag["extremos_coinciden"] is None else bool(pag["extremos_coinciden"] or pag["extremos_equivalencia_numerica"])
    hechos = {"literales": pag["literales"], "formas_dudosas": [], "clases_no_ordinarias": [], "cantidad_declarada": cantidad, "cierre": None,
              "extremos_coinciden": ext_ok if completa else None,
              "recuento_coincide": (pag["unicos"] == cantidad) if completa and cantidad is not None else None}
    pag.pop("literales")
    return {"volumen": detalle, "paginacion": pag, "notas": notas, "clasificacion": clasificar(hechos)}


async def ejecutar(objetivos: dict[str, Any], salida: Path, tope: int = TOPE_PILOTO, *, volumen, pagina, coleccion,
                   capturas: Path | None = None, activas: dict[str, bool] | None = None, ya_consumidas: int = 0) -> int:
    objetivos = validar_objetivos(objetivos)
    comprobar_plan(objetivos, tope, ya_consumidas)
    pedidas = [f for f in ("comic_vine", "tebeosfera") if objetivos.get(f)]
    if activas is not None and any(not activas.get(f, False) for f in pedidas):
        print("Hay una fuente pedida apagada en Ajustes: no se envía nada.", file=sys.stderr)
        return CODIGO_SIN_ACCION
    reanalisis: list[dict[str, Any]] = []
    if objetivos.get("reanalizar_sin_red"):
        if capturas is None:
            raise ValueError("falta la captura local para el reanálisis sin red")
        reanalisis = reanalizar(objetivos["reanalizar_sin_red"], capturas)      # antes de enviar nada: si falta una captura, no se pierde la ejecución
    salida.mkdir(mode=0o700, parents=True, exist_ok=False)     # carpeta nueva; nunca se reutiliza
    os.chmod(salida, 0o700)
    limitador, registro = Limitador(tope, gcd_hora=25), Registro()
    restaurar = instalar(limitador, registro)
    resultado: dict[str, Any] = {"version": 1, "tope": tope, "ya_consumidas": ya_consumidas, "previstas": peticiones_previstas(objetivos), "objetivos": [], "parada": None}
    ruta = salida / "e4-2b.json"
    codigo = 0
    fuente, clave = "", None
    try:
        for fuente in ("comic_vine", "tebeosfera"):
            for clave in objetivos.get(fuente, []):
                registro.actual = []
                antes = limitador.por_fuente.get(_NOMBRE_HTTP[fuente], 0)
                extra: dict[str, Any] = {}
                try:
                    if fuente == "comic_vine":
                        datos = await _volumen_cv(clave, objetivos, volumen, pagina)
                        vacio = not datos.get("volumen")
                        extra = {k: datos[k] for k in ("paginacion", "notas", "clasificacion") if k in datos}
                    else:
                        datos = await coleccion(clave)
                        c = (datos or {}).get("coleccion") if isinstance(datos, dict) else None
                        vacio = not c
                        if c:
                            extra = {"resumen_observacion": c, "clasificacion": clasificar(_hechos_de_resumen(c))}
                    estado = "sin_datos" if vacio else "ok"
                    if vacio and any((r.get("codigo") or 0) >= 400 and r.get("codigo") != 404 for r in registro.actual):
                        estado = "error_http"
                except TopeAlcanzado:
                    raise
                except Exception as exc:                          # un fallo de una petición no detiene las demás
                    estado = "error"
                    extra = {"error": type(exc).__name__}
                resultado["objetivos"].append({"fuente": fuente, "objetivo": clave, "estado": estado,
                                               "saltos": limitador.por_fuente.get(_NOMBRE_HTTP[fuente], 0) - antes, **extra})
                registro.actual = None
                escribir_privado(ruta, resultado)
        resultado["objetivos"].extend(reanalisis)
    except TopeAlcanzado as tope_alcanzado:
        resultado["parada"] = tope_alcanzado.motivo
        codigo = CODIGO_TOPE
        resultado["objetivos"].append({"fuente": fuente, "objetivo": clave, "estado": "cortada_por_tope", "saltos": 0})
    finally:
        restaurar()
        resultado["saltos"] = {"total": limitador.total, **limitador.por_fuente}
        escribir_privado(ruta, resultado)
    print(f"E4-2b total={limitador.total} por_fuente={limitador.por_fuente} parada={resultado['parada']}")
    return codigo


async def _real(objetivos: dict[str, Any], salida: Path, tope: int, capturas: Path | None, ya_consumidas: int = 0) -> int:
    from zascarr.services.comic_vine import ComicVineClient
    from zascarr.services.tebeosfera import TebeosferaClient

    activas = await recargar_ajustes()
    print("FUENTES_ACTIVAS", activas)
    pedidas = [f for f in ("comic_vine", "tebeosfera") if objetivos.get(f)]
    if any(not activas.get(f, False) for f in pedidas):
        print("Hay una fuente pedida apagada en Ajustes: no se envía nada.", file=sys.stderr)
        return CODIGO_SIN_ACCION
    async with ComicVineClient() as cv, TebeosferaClient() as teb:
        async def _lista(vid: int, offset: int) -> dict[str, Any]:
            return await cv._get("/issues/", {"filter": f"volume:{int(vid)}", "field_list": "id,issue_number,cover_date",
                                              "sort": "issue_number:asc", "limit": PAGINA_CV, "offset": int(offset)})

        async def volumen(vid: int) -> dict[str, Any]:
            detalle = await cv.get_volume(vid)
            lista = await _lista(vid, 0)
            return {"volumen": None if detalle is None else {
                        "cantidad": detalle.count_of_issues, "primero": extremo_completo(detalle.first_issue),
                        "ultimo": extremo_completo(detalle.last_issue)},
                    "lista_total": lista.get("number_of_total_results"),
                    "lista": [{"id": i.get("id"), "issue_number": i.get("issue_number"), "cover_date": i.get("cover_date")} for i in (lista.get("results") or [])]}

        async def pagina(vid: int, offset: int) -> list[dict]:
            lista = await _lista(vid, offset)
            return [{"id": i.get("id"), "issue_number": i.get("issue_number"), "cover_date": i.get("cover_date")} for i in (lista.get("results") or [])]

        async def coleccion(slug: str) -> dict[str, Any]:
            c = await teb.get_collection(slug)
            if c is None or c.observacion is None:
                return {"coleccion": None}
            return {"coleccion": resumen_observacion(c.observacion, None if c.anio is None else c.anio_fin is not None)}

        return await ejecutar(objetivos, salida, tope, volumen=volumen, pagina=pagina, coleccion=coleccion, capturas=capturas, activas=activas, ya_consumidas=ya_consumidas)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--objetivos", required=True, type=Path)
    p.add_argument("--aprobado-sha256", required=True)
    p.add_argument("--salida", required=True, type=Path)
    p.add_argument("--capturas", type=Path)
    p.add_argument("--tope", type=int, default=TOPE_PILOTO)
    p.add_argument("--ya-consumidas", type=int, default=0, help="peticiones ya gastadas en ejecuciones anteriores del piloto")
    a = p.parse_args(argv)
    try:
        objetivos = cargar_objetivos(a.objetivos, a.aprobado_sha256)
        comprobar_plan(objetivos, a.tope, a.ya_consumidas)
        if objetivos.get("reanalizar_sin_red") and a.capturas is None:
            raise ValueError("falta --capturas para el reanálisis sin red")
    except (ValueError, OSError) as exc:
        print(f"objetivos no válidos: {exc}", file=sys.stderr)
        return CODIGO_SIN_ACCION
    return asyncio.run(_real(objetivos, a.salida, a.tope, a.capturas, a.ya_consumidas))


if __name__ == "__main__":
    raise SystemExit(main())
