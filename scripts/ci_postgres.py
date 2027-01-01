#!/usr/bin/env python3
# ruff: noqa: E501
"""Apoyo del job «Pruebas con Postgres real» de la CI (`.github/workflows/ci.yml`).

    ci_postgres.py esperar            espera a que TEST_DATABASE_URL conteste (y falla si no está definida)
    ci_postgres.py parte N DE         lista los ficheros de la parte N (1…DE) del reparto
    ci_postgres.py junit FICHERO.xml  falla si el informe no demuestra que las pruebas SE EJECUTARON
        [--parte N --de DE]           y que cada fichero de esa parte ejecutó alguna prueba
    ci_postgres.py cobertura CARPETA --de DE
                                      falla si la unión de los informes `pg-*.xml` no cubre todos los ficheros

La suite de Postgres se reparte en partes paralelas (matriz del job), cada una con su servidor. El reparto
equilibra por los segundos medidos de `ci_postgres_pesos.json`; un fichero sin medida entra igual, con
un peso estimado. Los pesos solo afectan al equilibrio, nunca a qué se ejecuta.

Existe porque las pruebas de Postgres se SALTAN solas sin `TEST_DATABASE_URL`: un job que olvidara la
variable (o cuyo servicio no arrancara) quedaría verde sin haber probado nada. Aquí «verde» exige:
la variable definida, el servidor respondiendo, un mínimo de pruebas ejecutadas y **cero** saltadas,
con fallos o con errores. Solo stdlib + asyncpg (ya dependencia de la aplicación).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

#: Suelo de pruebas que deben ejecutarse (hoy 159). Bajarlo es una decisión consciente, no un descuido.
MINIMO_DE_PRUEBAS = 150

RAIZ = Path(__file__).resolve().parents[1]
#: Peso de un fichero sin medida: segundos por prueba (media de la suite al medirla).
SEGUNDOS_POR_PRUEBA = 0.66


def ficheros_postgres(raiz: Path = RAIZ) -> list[str]:
    """Ficheros de `tests/` que usan Postgres: los que nombran `TEST_DATABASE_URL` (sin los de apoyo)."""
    return sorted(
        f"tests/{f.name}" for f in (raiz / "tests").glob("*.py")
        if f.name not in ("conftest.py", "_pg.py") and "TEST_DATABASE_URL" in f.read_text(encoding="utf-8"))


def cargar_pesos(raiz: Path = RAIZ) -> dict[str, float]:
    return json.loads((raiz / "scripts" / "ci_postgres_pesos.json").read_text(encoding="utf-8"))


def peso(fichero: str, pesos: dict[str, float], raiz: Path = RAIZ) -> float:
    if fichero in pesos:
        return pesos[fichero]
    texto = (raiz / fichero).read_text(encoding="utf-8")
    return len(re.findall(r"^\s*(?:async )?def test_", texto, re.MULTILINE)) * SEGUNDOS_POR_PRUEBA


def repartir(ficheros: list[str], partes: int, pesos: dict[str, float], raiz: Path = RAIZ) -> list[list[str]]:
    """Reparto determinista: de más a menos pesado, cada fichero a la parte que menos lleva."""
    cargas = [0.0] * partes
    reparto: list[list[str]] = [[] for _ in range(partes)]
    for segundos, fichero in sorted(((peso(f, pesos, raiz), f) for f in ficheros), key=lambda x: (-x[0], x[1])):
        i = cargas.index(min(cargas))
        cargas[i] += segundos
        reparto[i].append(fichero)
    return [sorted(p) for p in reparto]


def parte(numero: int, de: int) -> list[str]:
    return repartir(ficheros_postgres(), de, cargar_pesos())[numero - 1]


def pruebas_por_fichero(ruta: str) -> Counter[str]:
    """Casos del informe por fichero, a partir del `classname` (`tests.test_x.TestY`)."""
    cuenta: Counter[str] = Counter()
    for caso in ET.parse(ruta).getroot().iter("testcase"):
        trozos = caso.get("classname", "").split(".")
        if len(trozos) >= 2:
            cuenta[f"{trozos[0]}/{trozos[1]}.py"] += 1
    return cuenta


def comprobar_parte(ruta: str, ficheros: list[str]) -> list[str]:
    """Motivos por los que el informe no es el de una ejecución de esos ficheros."""
    ejecutados = set(pruebas_por_fichero(ruta))
    motivos = []
    if faltan := sorted(set(ficheros) - ejecutados):
        motivos.append(f"ficheros de la parte sin ejecutar: {', '.join(faltan)}")
    if sobran := sorted(ejecutados - set(ficheros)):
        motivos.append(f"ficheros que no son de la parte: {', '.join(sobran)}")
    return motivos


def comprobar_cobertura(carpeta: str, de: int) -> list[str]:
    """Motivos por los que la unión de los informes `pg-*.xml` no acredita la suite entera."""
    informes = sorted(Path(carpeta).rglob("pg-*.xml"))
    motivos = []
    if len(informes) != de:
        motivos.append(f"hay {len(informes)} informes y se esperaban {de}")
    veces: Counter[str] = Counter()
    for informe in informes:
        motivos += [f"{informe.name}: {m}" for m in comprobar_informe(str(informe), minimo=1)]
        veces.update(set(pruebas_por_fichero(str(informe))))
    if (total := sum(contar(str(i))["tests"] for i in informes)) < MINIMO_DE_PRUEBAS:
        motivos.append(f"solo {total} pruebas entre todas las partes (mínimo {MINIMO_DE_PRUEBAS})")
    if faltan := sorted(set(ficheros_postgres()) - set(veces)):
        motivos.append(f"ficheros sin ejecutar: {', '.join(faltan)}")
    if repetidos := sorted(f for f, n in veces.items() if n > 1):
        motivos.append(f"ficheros ejecutados en más de una parte: {', '.join(repetidos)}")
    return motivos


def contar(ruta: str) -> dict[str, int]:
    raiz = ET.parse(ruta).getroot()
    suites = [raiz] if raiz.tag == "testsuite" else list(raiz.iter("testsuite"))
    total = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    for s in suites:
        for clave in total:
            total[clave] += int(s.get(clave, 0))
    return total


def comprobar_informe(ruta: str, minimo: int = MINIMO_DE_PRUEBAS) -> list[str]:
    """Motivos por los que el informe NO acredita una ejecución real (vacío = acredita)."""
    c = contar(ruta)
    motivos = []
    if c["tests"] < minimo:
        motivos.append(f"solo {c['tests']} pruebas en el informe (mínimo {minimo})")
    for clave, texto in (("skipped", "saltadas"), ("failures", "con fallos"), ("errors", "con error")):
        if c[clave]:
            motivos.append(f"{c[clave]} pruebas {texto}")
    return motivos


async def _conectar(url: str, intentos: int, pausa: float) -> str | None:
    import asyncpg

    ultimo = None
    for _ in range(intentos):
        try:
            conexion = await asyncpg.connect(url.replace("postgresql+asyncpg://", "postgresql://"), timeout=5)
            try:
                return await conexion.fetchval("SELECT version()")
            finally:
                await conexion.close()
        except Exception as exc:  # noqa: BLE001 — se reintenta y se informa del último
            ultimo = f"{type(exc).__name__}: {exc}"
            await asyncio.sleep(pausa)
    print(f"Postgres no contesta tras {intentos} intentos: {ultimo}", file=sys.stderr)
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    esperar = sub.add_parser("esperar")
    esperar.add_argument("--intentos", type=int, default=30)
    esperar.add_argument("--pausa", type=float, default=2.0)
    orden_parte = sub.add_parser("parte")
    orden_parte.add_argument("numero", type=int)
    orden_parte.add_argument("de", type=int)
    cobertura = sub.add_parser("cobertura")
    cobertura.add_argument("carpeta")
    cobertura.add_argument("--de", type=int, required=True)
    junit = sub.add_parser("junit")
    junit.add_argument("fichero")
    junit.add_argument("--minimo", type=int, default=MINIMO_DE_PRUEBAS)
    junit.add_argument("--parte", type=int)
    junit.add_argument("--de", type=int)
    args = ap.parse_args(argv)

    if args.orden == "esperar":
        url = os.environ.get("TEST_DATABASE_URL", "")
        if not url:
            print("TEST_DATABASE_URL no está definida: sin ella las pruebas de Postgres se saltan "
                  "y el job quedaría verde sin probar nada.", file=sys.stderr)
            return 2
        version = asyncio.run(_conectar(url, args.intentos, args.pausa))
        if version is None:
            return 3
        print(version)
        return 0

    if args.orden == "parte":
        ficheros = parte(args.numero, args.de) if 1 <= args.numero <= args.de else []
        if not ficheros:
            # Una lista vacía haría que pytest ejecutara TODO el repositorio.
            print(f"La parte {args.numero} de {args.de} no existe o está vacía.", file=sys.stderr)
            return 2
        print("\n".join(ficheros))
        return 0

    if args.orden == "cobertura":
        motivos = comprobar_cobertura(args.carpeta, args.de)
        total = sum(contar(str(f))["tests"] for f in Path(args.carpeta).rglob("pg-*.xml"))
        print(f"{total} pruebas en los informes; {len(ficheros_postgres())} ficheros de Postgres")
    else:
        motivos = comprobar_informe(args.fichero, args.minimo)
        if args.parte is not None:
            motivos += comprobar_parte(args.fichero, parte(args.parte, args.de))
        print(f"informe: {contar(args.fichero)}")
    if motivos:
        print("El job NO acredita haber ejecutado las pruebas de Postgres: " + "; ".join(motivos),
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
