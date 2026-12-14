#!/usr/bin/env python3
# ruff: noqa: E501
"""BL-IA08a: análisis DETERMINISTA de la captura CAP-A (sin IA, sin red).

Reconstruye, por caso, las fichas antiguas y las enriquecidas desde la misma captura y mide cobertura,
capacidad de diferenciación, tamaño del mensaje y comparabilidad. Entradas y salida son locales (600):
la captura y las anotaciones son datos de la biblioteca y no entran en el repositorio.

    python analisis_cap_a_ia08.py --captura cap-a/cap-a.json --textos cap-a/textos.json \\
        --mapa cap-a/mapa-textos.json --expedientes e1.json,e2.json --anotacion anot.csv \\
        --eb ia07/resultado-eb.json --salida cap-a/analisis.json
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path
from typing import Any

TAREA = "elegir_edicion"
SIN_VALOR = (None, "")


def fichas_de(captura: dict, indices: set[int]) -> list[Any]:
    """Las `DiscoveryResult` únicas (fuente, id) de las consultas indicadas, en el orden de la captura."""
    from zascarr.models import MetadataSource
    from zascarr.services.discovery import DiscoveryResult

    vistas: dict[tuple[str, str], Any] = {}
    for q in captura["consultas"]:
        if q["texto_n"] not in indices:
            continue
        for r in q["resultados"]:
            clave = (r["fuente"], str(r["external_id"]))
            if clave not in vistas:
                vistas[clave] = DiscoveryResult(
                    source=MetadataSource(r["fuente"]), external_id=str(r["external_id"]), title=r["title"],
                    start_year=r["start_year"], description=None, cover_url=None, site_url=None,
                    kind=r["kind"], editorial=r["editorial"], pais=r["pais"], idioma=r["idioma"],
                    anio_fin=r["anio_fin"], numeros_declarados=r["numeros_declarados"],
                    editorial_catalogo=r["editorial_catalogo"])
    return list(vistas.values())


def ficha_antigua(r: Any) -> Any:
    from zascarr.services.ia_mensaje import Ficha
    return replace(Ficha.desde_resultado(r), anio_fin=None, numeros_declarados=None, editorial=r.editorial)


def ficha_nueva(r: Any) -> Any:
    from zascarr.services.ia_mensaje import Ficha
    return Ficha.desde_resultado(r)


def _visible(f: Any) -> tuple:
    """Lo que el modelo puede comparar de una ficha (sin identificadores)."""
    from zascarr.core.matcher import normalize_title
    return (f.fuente, normalize_title(f.titulo or ""), f.anio_inicio, f.anio_fin, f.editorial, f.volumen,
            f.numeros_declarados, f.pais, f.idioma, f.tipo)


def pares_competidores(fichas: list[Any]) -> list[tuple[int, int]]:
    """Pares de la misma fuente y mismo título normalizado: candidatas que compiten por la misma obra."""
    from zascarr.core.matcher import normalize_title
    por_clave: dict[tuple[str, str], list[int]] = defaultdict(list)
    for i, f in enumerate(fichas):
        por_clave[(f.fuente, normalize_title(f.titulo or ""))].append(i)
    return [(a, b) for idx in por_clave.values() for k, a in enumerate(idx) for b in idx[k + 1:]]


def analizar(captura: dict, textos: list[str], mapa: dict, fotos: dict, esperadas: dict[str, set[str]],
             vistas_eb: dict[str, set[str]]) -> dict[str, Any]:
    from zascarr.services import ia_mensaje as me

    ind_texto = {t: i for i, t in enumerate(textos)}
    # 1. Cobertura global por fuente (fichas únicas de toda la captura).
    todas = fichas_de(captura, set(range(len(textos))))
    por_fuente: dict[str, Counter] = defaultdict(Counter)
    for r in todas:
        c = por_fuente[r.source.value]
        c["fichas"] += 1
        c["editorial_antes"] += bool(r.editorial)
        c["editorial_catalogo"] += bool(r.editorial_catalogo)
        c["anio_fin"] += r.anio_fin is not None
        c["numeros_declarados"] += r.numeros_declarados is not None
        c["colecciones" if r.kind == "collection" else "otros"] += 1
    resumen: dict[str, Any] = {"cobertura": {f: dict(c) for f, c in por_fuente.items()}, "casos": {}}
    # 2. Por caso.
    ag = Counter()
    for caso, foto in fotos.items():
        textos_caso = {ind_texto[t] for t, m in mapa.items() if caso in m["casos"] and t in ind_texto}
        r = fichas_de(captura, textos_caso)
        antiguas, nuevas = [ficha_antigua(x) for x in r], [ficha_nueva(x) for x in r]
        esperada = esperadas.get(caso, set())
        pos_esp = [i for i, x in enumerate(r) if f"{x.source.value}:{x.external_id}" in esperada]
        pares = pares_competidores(nuevas)
        indist_antes = sum(_visible(antiguas[a]) == _visible(antiguas[b]) for a, b in pares)
        indist_despues = sum(_visible(nuevas[a]) == _visible(nuevas[b]) for a, b in pares)
        # La esperada frente a sus competidoras de la misma fuente y título.
        contra = [(a, b) for a, b in pares if a in pos_esp or b in pos_esp]
        esp_indist_antes = sum(_visible(antiguas[a]) == _visible(antiguas[b]) for a, b in contra)
        esp_indist_despues = sum(_visible(nuevas[a]) == _visible(nuevas[b]) for a, b in contra)
        # Mensaje: tamaño y fichas desplazadas.
        entrada = me.entrada_desde_foto(foto, TAREA)
        m_a = me.construir_mensaje(entrada, antiguas, [], 2, modelo="m", valores=frozenset(), version_recorte="5a.1")
        m_n = me.construir_mensaje(entrada, nuevas, [], 2, modelo="m", valores=frozenset(), version_recorte="5a.1")
        refs = {k: v for k, v in m_n.referencias.items() if k.startswith("r")}
        ref_de = {v: k for k, v in refs.items()}
        esp_ref = [ref_de.get(f"{r[i].source.value}:{r[i].external_id}") for i in pos_esp]
        esp_antes = any(x in m_a.enviadas for x in esp_ref if x)
        esp_despues = any(x in m_n.enviadas for x in esp_ref if x)
        caso_res = {
            "fichas": len(r), "esperada_en_captura": bool(pos_esp), "pares_competidores": len(pares),
            "pares_indistinguibles_antes": indist_antes, "pares_indistinguibles_despues": indist_despues,
            "pares_resueltos": indist_antes - indist_despues,
            "esperada_pares": len(contra), "esperada_indist_antes": esp_indist_antes,
            "esperada_indist_despues": esp_indist_despues,
            "recortado_antes": m_a.recortado, "recortado_despues": m_n.recortado,
            "enviadas_antes": len(m_a.enviadas), "enviadas_despues": len(m_n.enviadas),
            "desplazadas": len(m_a.enviadas - m_n.enviadas),
            "esperada_enviada_antes": esp_antes, "esperada_enviada_despues": esp_despues,
            "bytes_antes": len(m_a.cuerpo), "bytes_despues": len(m_n.cuerpo),
            "eb_vistas": len(vistas_eb.get(caso, ())),
            "eb_vistas_en_captura": len(vistas_eb.get(caso, set()) & {f"{x.source.value}:{x.external_id}" for x in r}),
        }
        caso_res["comparable"] = bool(pos_esp) and esp_antes == esp_despues is True and esp_despues
        resumen["casos"][caso] = caso_res
        for k in ("pares_competidores", "pares_indistinguibles_antes", "pares_indistinguibles_despues",
                  "pares_resueltos", "esperada_pares", "esperada_indist_antes", "esperada_indist_despues", "desplazadas"):
            ag[k] += caso_res[k]
        ag["casos_con_esperada"] += bool(pos_esp)
        ag["comparables"] += bool(caso_res["comparable"])
        ag["recortados_despues"] += m_n.recortado
        ag["esperada_resuelta"] += bool(contra) and esp_indist_antes > esp_indist_despues
    resumen["agregado"] = dict(ag)
    return resumen


def cargar(args: argparse.Namespace) -> tuple[Any, ...]:
    captura = json.loads(Path(args.captura).read_text(encoding="utf-8"))
    textos = json.loads(Path(args.textos).read_text(encoding="utf-8"))
    mapa = json.loads(Path(args.mapa).read_text(encoding="utf-8"))
    eb = json.loads(Path(args.eb).read_text(encoding="utf-8"))
    dev = set(eb["ejecuciones"])
    fotos: dict[str, Any] = {}
    for ruta in args.expedientes.split(","):
        try:
            x = json.loads(Path(ruta).read_text(encoding="utf-8"))
        except OSError:
            continue
        for caso, foto in x["tareas"][TAREA]["foto"].items():
            if caso in dev:
                fotos.setdefault(caso, foto)
    esperadas: dict[str, set[str]] = {}
    for fila in csv.DictReader(Path(args.anotacion).read_text(encoding="utf-8").splitlines()):
        if fila["caso"] in dev:
            ids = {e for e in re.split(r"[;,|\s]+", f"{fila.get('edicion', '')} {fila.get('equivalentes', '')}") if ":" in e}
            if ids:
                esperadas[fila["caso"]] = ids
    vistas_eb: dict[str, set[str]] = defaultdict(set)
    for caso, por in eb["ejecuciones"].items():
        for e in por.values():
            vistas_eb[caso] |= set(e["fichas_vistas"])
    return captura, textos, mapa, fotos, esperadas, vistas_eb


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    for n in ("captura", "textos", "mapa", "expedientes", "anotacion", "eb", "salida"):
        p.add_argument(f"--{n}", required=True)
    a = p.parse_args(argv)
    captura, textos, mapa, fotos, esperadas, vistas_eb = cargar(a)
    resumen = analizar(captura, textos, mapa, fotos, esperadas, vistas_eb)
    fd = os.open(a.salida, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(resumen, f, ensure_ascii=False, indent=1)
    print(json.dumps({"cobertura": resumen["cobertura"], "agregado": resumen["agregado"]}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
