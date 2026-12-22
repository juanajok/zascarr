# ruff: noqa: E501
"""BL-INT7b: lo que solo se puede decidir viendo juntos los nombres de una carpeta.

Módulo puro y EXPERIMENTAL, como `numeracion_resuelta`: sin BD, red, disco ni modelo de lenguaje, y sin conectar a nada.
Es lo único que puede dar una lectura `preferida`, que sigue siendo una hipótesis: el sistema informa, la persona decide.
Especificación: `docs/design/especificacion-BL-INT7b.md` (§6.3 y §6.4) y `docs/design/especificacion-BL-INT7b-2.md` (`RS-D*`).
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace

from zascarr.core.interpretaciones import _norm
from zascarr.core.numeracion_resuelta import (
    Ambito,
    Decision,
    Evidencia,
    Funcion,
    Incertidumbre,
    NumeracionResuelta,
    Resolucion,
    _Borrador,
    _Caso,
    _caso,
    _cerrar,
    _derivar,
    _Entorno,
    _ordinal,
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


# ── Cifras descartadas por su forma (BL-INT7b-2) ─────────────────────────────────────────────────

#: Lo que queda de «nº» tras un error de codificación de causa conocida (y los dos signos sanos). Lista cerrada.
_SIGNOS = ("º", "°", "║", "░", "Âº", "Â°", "\ufffd")
#: Palabras que ya declaran la función de la cifra que las sigue (X4).
_OTROS_MARCADORES = frozenset({"tomo", "vol", "volumen", "volume", "parte", "part", "libro", "book"})
#: Última palabra del título que hace de la cifra un tomo de la recopilación (P-6).
_DE_TOMO = "integral"
MIN_PARALELAS = 3


@dataclass(frozen=True)
class _Ranura:
    """La cifra que ocupa el sitio del número en un nombre: justo detrás del título, o del título y el volumen."""

    titulo: str
    volumen: str
    prefijo: str
    marca: str                                          # lo que separa la cifra: «n», «t», «_», «.», « » o nada
    numero: str
    tramo: tuple[int, int]
    revisable: bool                                     # clase C2a; las de clase A solo respaldan a sus hermanas
    contradiccion: str | None                           # X2…X6: solo afecta a este archivo


@dataclass(frozen=True)
class Forma:
    """Una forma que la carpeta puede respaldar. Son excluyentes: el orden no decide."""

    id: str
    condicion: Callable[[_Ranura], bool]
    funcion: Funcion = Funcion.NUMERO_EDITORIAL


FORMAS: tuple[Forma, ...] = (
    Forma("RS-D1", lambda r: r.marca == " " and bool(r.prefijo)),
    Forma("RS-D2", lambda r: r.marca == " " and bool(r.volumen) and not r.prefijo),
    Forma("RS-D3", lambda r: r.marca in ("_", ".")),
    Forma("RS-D4", lambda r: r.marca == "n"),
    Forma("RS-D5", lambda r: r.marca == "t" and len(r.numero) <= 3, Funcion.TOMO),
)


def _separar_marca(previo: str) -> tuple[str, str]:
    """El texto anterior a la cifra, sin su marcador, y qué marcador era."""
    texto = previo.removesuffix(" ")
    for signo in _SIGNOS:
        resto = texto.removesuffix(signo)
        if resto != texto and resto[-1:].lower() == "n" and not resto[-2:-1].isalnum():
            return resto[:-1], "n"
    if previo[-1:].lower() == "t" and not previo[-2:-1].isalnum():
        return previo[:-1], "t"
    return previo, previo[-1:] if previo[-1:] in ("_", ".", " ") else ""


def _contradiccion_propia(nombre: str, c: _Caso, previo: str, tramo: tuple[int, int]) -> str | None:
    """X2…X6 (§4). X9 no aparece: 7a protege esas cifras antes de llegar aquí."""
    detras, entorno = _norm(nombre[tramo[1]:]).split(), _Entorno(nombre, ())
    otra_cifra = any(b.lectura.fuente == "observada" and (b.lectura.inicio or 0) >= tramo[1] and any(x.isdigit() for x in b.lectura.literal)
                     and not nombre[(b.lectura.inicio or 0) - 1].isalpha() and entorno.grupo(b.lectura) is None for b in c.borradores)
    return next((x for x, si in (
        ("X4", _norm(previo).rpartition(" ")[2] in _OTROS_MARCADORES),
        ("X5", not nombre[slice(*tramo)].isdigit()),
        ("X6", any(e.detalle.get("valor") in ("anual", "especial") for e in c.contexto)),
        ("X2", detras[:1] == ["usa"] or detras[:2] == ["edicion", "original"]),
        ("X3", otra_cifra)) if si), None)


def _ranura(nombre: str, c: _Caso) -> _Ranura | None:
    parser = next((b for b in c.borradores if b.lectura.fuente == "parser_actual"), None)
    if parser is None or parser.motivo not in ("cifra_revisable", "misma_evidencia"):
        return None
    a, b = parser.lectura.detalle["posicion_inferida"]
    antes = [x for x in c.borradores if x.lectura.fuente == "observada" and x.lectura.inicio is not None and (x.lectura.fin or 0) <= a]
    prefijo = next((x.lectura for x in antes if x.lectura.evidencias[0].regla.startswith("POS-")), None)
    volumen = next((x.lectura for x in reversed(antes) if x.regla == "RS-F1"), None)
    desde = prefijo.fin or 0 if prefijo else 0
    previo = nombre[volumen.fin if volumen else desde:a]
    resto, marca = _separar_marca(previo)
    titulo = _norm(nombre[desde:volumen.inicio] if volumen else resto)
    if not titulo or volumen and _norm(resto):
        return None                                     # sin título, o con palabras entre el volumen y la cifra
    return _Ranura(titulo, valor(_ordinal(volumen.literal)) if volumen else "", valor(_ordinal(prefijo.literal)) if prefijo else "", marca, nombre[a:b], (a, b),
                   parser.motivo == "cifra_revisable", _contradiccion_propia(nombre, c, previo, (a, b)))


def _contradiccion_del_grupo(grupo: Sequence[_Ranura], titulos_con_prefijo: set[str]) -> str | None:
    """X1: prefijo y cifra avanzan a la vez. X8: con un solo título no se sabe cuál de las dos es el orden."""
    parejas = {(int(r.prefijo), int(r.numero)) for r in grupo if r.prefijo.isdigit() and r.numero.isdigit()}
    if len(parejas) >= MIN_PARALELAS and len({p - n for p, n in parejas}) == 1:
        return "X1"
    return "X8" if parejas and len(titulos_con_prefijo) < 2 else None


def _respaldar_por_forma(nombres: Sequence[str], casos: Sequence[_Caso]) -> None:
    """`RS-D1`…`RS-D5`: elige la cifra que 7a descartó si sus hermanas llevan, en el mismo sitio, una serie correlativa."""
    ranuras = [(nombre, c, r) for nombre, c in zip(nombres, casos, strict=True) if (r := _ranura(nombre, c))]
    con_prefijo = {r.titulo for _, _, r in ranuras if r.prefijo}
    grupos: dict[tuple[str, str], list[tuple[str, _Caso, _Ranura]]] = {}
    for x in ranuras:
        grupos.setdefault((x[2].titulo, x[2].volumen), []).append(x)
    for grupo in grupos.values():
        del_grupo = _contradiccion_del_grupo([r for _, _, r in grupo], con_prefijo)
        prefijos: dict[str, set[str]] = {}
        for _, _, r in grupo:
            prefijos.setdefault(valor(r.numero), set()).update({r.prefijo} - {""})
        causas = [r.contradiccion or del_grupo or ("X7" if len(prefijos[valor(r.numero)]) > 1 else None) for _, _, r in grupo]
        serie = _correlativa(r.numero for (_, _, r), causa in zip(grupo, causas, strict=True) if not causa)
        for (nombre, c, r), causa in zip(grupo, causas, strict=True):
            forma = next((f for f in FORMAS if f.condicion(r)), None) if r.revisable else None
            if forma is None or c.resolucion is not Resolucion.INDETERMINADA:
                continue
            if causa:
                for b in c.con_regla("RS-V1"):
                    if (b.lectura.inicio, b.lectura.fin) == r.tramo:
                        b.lectura.detalle["contradiccion"] = causa
            elif serie:
                funcion = Funcion.TOMO if r.titulo.rpartition(" ")[2] == _DE_TOMO else forma.funcion
                c.borradores.append(_derivar(nombre, *r.tramo, funcion, forma.id, "patron_de_carpeta", Ambito.PUBLICACION, {}))
                c.dudas.discard(Incertidumbre.SOLO_PARSER_ACTUAL)
                _preferir(c, forma.id)


def resolver_carpeta(nombres: Sequence[str], *, titulo_catalogo: str | None = None) -> tuple[NumeracionResuelta, ...]:
    """Los nombres hermanos de una carpeta, juntos: es lo único que puede dar una lectura `preferida`."""
    if isinstance(nombres, str):
        raise TypeError("se espera una secuencia de nombres")
    return _resolver_casos(nombres, [_caso(x, None, None, None) for x in nombres], titulo_catalogo)


def _resolver_casos(nombres: Sequence[str], casos: Sequence[_Caso], titulo_catalogo: str | None = None) -> tuple[NumeracionResuelta, ...]:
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
    _respaldar_por_forma(nombres, casos)
    return tuple(map(_cerrar, casos))
