# ruff: noqa: E501
"""BL-INT7b: lo que solo se puede decidir viendo juntos los nombres de una carpeta.

Módulo puro y EXPERIMENTAL, como `numeracion_resuelta`: sin BD, red, disco ni modelo de lenguaje, y sin conectar a nada.
Es lo único que puede dar una lectura `preferida`, que sigue siendo una hipótesis: el sistema informa, la persona decide.
Especificación: `docs/design/especificacion-BL-INT7b.md` (§6.3 y §6.4).
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import replace

from zascarr.core.interpretaciones import _norm
from zascarr.core.numeracion_resuelta import (
    Decision,
    Evidencia,
    Funcion,
    NumeracionResuelta,
    Resolucion,
    _Borrador,
    _Caso,
    _caso,
    _cerrar,
    valor,
)

# ── Carpeta (§6.3, §6.4): umbrales PROVISIONALES, sujetos a PM-10 y PM-11 ────────────────────────

MIN_VALORES, MIN_CONSECUTIVOS = 4, 3
#: Con más números en conflicto hay dos sistemas que no se pueden separar.
MAX_CONFLICTOS = 1


def _correlativa(cifras: Iterable[str]) -> bool:
    """≥ 4 valores distintos (luego ≥ 4 archivos: las copias no suman) y ≥ 3 seguidos."""
    xs = {int(x) for x in cifras if x.isdigit()}
    return len(xs) >= MIN_VALORES and any(all(x + i in xs for i in range(MIN_CONSECUTIVOS)) for x in xs)


def _marcas(c: _Caso) -> list[_Borrador]:
    """Lo que un nombre declara con marcador: tomo, volumen, parte, rango o `#`."""
    return [b for b in c.borradores if b.regla in ("RS-TOMO", "RS-F1", "RS-F2b", "RS-F2c", "RS-F2d", "RS-F2f", "RS-R4")
            or b.lectura.evidencias[0].regla == "D3-ALMOHADILLA"]


def _subtitulo(nombre: str, b: _Borrador) -> str:
    """El título escrito tras un marcador, sin extensión, etiquetas ni la cifra final."""
    texto = nombre[b.lectura.fin:]
    texto = texto[:-4] if texto[-4:].lower() in (".cbr", ".cbz", ".cb7", ".pdf") else texto
    return _norm(texto.partition("(")[0].partition("[")[0]).rstrip(" 0123456789")


def _coleccion_preferible(hermanos: Sequence[tuple[str, _Caso]]) -> set[str]:
    """Los N que `RS-COL1` puede preferir en un grupo con el mismo título (§6.4, condición 6 enmendada)."""
    formas = {(valor(c.coleccion[0]), c.coleccion[1], valor(b.lectura.literal) if (b := next(iter(c.con_regla("RS-COL2")), None)) else "")
              for _, c in hermanos if c.coleccion and not _se_contradice(c)}
    arcos: dict[str, set[str]] = {}
    for n, arco, _ in formas:
        arcos.setdefault(n, set()).add(arco)
    conflicto, rangos = {n for n, xs in arcos.items() if len(xs) > 1}, set()
    for nombre, b in ((nombre, b) for nombre, c in hermanos if not c.coleccion for b in _marcas(c)):
        declarados = b.numeros() & set(arcos)
        if b.lectura.funcion is Funcion.NUMERO_EDITORIAL:
            conflicto |= declarados
        elif b.lectura.funcion is Funcion.RANGO:
            a, z = b.lectura.detalle["inicio"], b.lectura.detalle["fin"]
            if a.isdigit() and z.isdigit():
                rangos.add((int(a), int(z), frozenset(n for n in arcos if n.isdigit() and int(a) <= int(n) <= int(z))))
        elif b.lectura.funcion in (Funcion.TOMO, Funcion.VOLUMEN) and (sub := _subtitulo(nombre, b)):
            conflicto |= {n for n in declarados if sub not in arcos[n]}
            if not any(sub in arcos[n] for n in declarados):
                conflicto |= {n for n, arco, interno in formas if arco == sub and interno in b.numeros()}
    abarcan = [ns for _, _, ns in rangos if ns]
    conflicto |= set().union(*abarcan) if len(abarcan) > 1 else set()
    libres = {(n, arco) for n, arco, _ in formas if n not in conflicto}
    cumple = _correlativa(n for n, _ in libres) and len({arco for _, arco in libres}) >= 2
    return {n for n, _ in libres} if cumple and len(conflicto) <= MAX_CONFLICTOS else set()


def _se_contradice(c: _Caso) -> bool:
    return c.coleccion is not None and any(valor(c.coleccion[0]) not in b.numeros() for b in _marcas(c))


def _preferir(c: _Caso, regla: str) -> None:
    for b in c.con_regla(regla):
        b.decision, b.motivo, c.resolucion = Decision.ELEGIDA, "patron_de_carpeta", Resolucion.PREFERIDA
        x = b.lectura
        b.lectura = replace(x, evidencias=(*x.evidencias, Evidencia(regla, "patron_de_carpeta", "a_favor", (x.inicio or 0, x.fin or 0), ("carpeta",))))


def resolver_carpeta(nombres: Sequence[str], *, titulo_catalogo: str | None = None) -> tuple[NumeracionResuelta, ...]:
    """Los nombres hermanos de una carpeta, juntos: es lo único que puede dar una lectura `preferida`."""
    if isinstance(nombres, str):
        raise TypeError("se espera una secuencia de nombres")
    casos = [_caso(x, None, None, None) for x in nombres]
    preferibles = {t: _coleccion_preferible([(x, h) for x, h in zip(nombres, casos, strict=True) if h.titulo == t])
                   for t in {c.titulo for c in casos if c.coleccion}}
    pares = [c for c in casos if c.par]
    unanime = len({(c.titulo, c.par[0]) for c in pares if c.par}) == 1 and _correlativa(c.par[1] for c in pares if c.par)
    for c in casos:
        hermanos = [h for h in casos if h.titulo == c.titulo]
        if c.par:
            en_contra = any(h.con_regla("RS-R4") and not h.par or h.par and h.par[0] != c.par[0] for h in hermanos)
            catalogo = titulo_catalogo is not None and _norm(titulo_catalogo) == f"{c.titulo} {c.par[0]}"
            if (unanime or catalogo) and not en_contra:
                _preferir(c, "RS-TIT1")
        elif c.coleccion and not _se_contradice(c) and valor(c.coleccion[0]) in preferibles[c.titulo]:
            _preferir(c, "RS-COL1")
    return tuple(map(_cerrar, casos))
