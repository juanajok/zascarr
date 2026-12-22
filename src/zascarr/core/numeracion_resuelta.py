# ruff: noqa: E501
"""BL-INT7b-1: resolver qué representa cada número de un nombre, con qué evidencia y qué queda sin saber.

Módulo puro y EXPERIMENTAL: sin BD, red, disco ni modelo de lenguaje, y sin conectar a nada. Consume lo que observa
BL-INT7a (no vuelve a buscar cifras en el nombre) y la hipótesis del parser vigente. Ninguna salida acredita una
numeración: el sistema informa, la persona decide. Especificación: `docs/design/especificacion-BL-INT7b.md`.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from enum import IntEnum, StrEnum
from typing import Any

from zascarr.core.compatibilidad_numerica import (
    Compatibilidad,
    FuncionNumero,
    NumeroDeArchivo,
    Resultado,
)
from zascarr.core.compatibilidad_numerica import Sistema as SistemaE4
from zascarr.core.interpretaciones import Origen, _norm
from zascarr.core.numeracion import Estado, Expresion, NumeracionObservada, observar_numeracion
from zascarr.utils.naming import ParsedComicName, parse_comic_filename

Funcion = StrEnum("Funcion", {x.upper(): x for x in (
    "numero_editorial", "numero_propio", "volumen", "parte", "posicion_lectura", "rango", "numero_edicion_original", "rango_contenidos",
    "numeracion_alternativa", "anio", "tomo", "tomo_unico", "descartada", "candidato")})
Sistema = StrEnum("Sistema", {x.upper(): x for x in ("portada", "acumulada", "de_etapa", "desconocido", "no_aplica")})
Ambito = StrEnum("Ambito", {x.upper(): x for x in ("publicacion", "edicion_original", "recopilatorio", "no_aplica")})
Resolucion = StrEnum("Resolucion", {x.upper(): x for x in ("unica", "preferida", "indeterminada")})
Decision = StrEnum("Decision", {x.upper(): x for x in ("elegida", "alternativa", "descartada", "conservada")})
Incertidumbre = StrEnum("Incertidumbre", {x.upper(): x for x in (
    "numero_o_posicion", "numero_o_volumen", "rango_sin_extremo_individual", "sufijo_sin_funcion", "sistema_desconocido",
    "discrepancia_con_parser_actual", "numero_propio_o_serie", "titulo_o_rango", "edicion_original_sin_numero_editorial",
    "composicion_recopilatorio", "sin_numero", "solo_parser_actual")})
Precedencia = IntEnum("Precedencia", ["FIRME", "MARCADOR", "ESTRUCTURA", "FORMA"])  # menor = manda (§6.4, punto 4)

MOTIVOS = frozenset({
    "unica_candidata", "extremo_de_rango", "es_volumen", "es_parte", "es_posicion", "es_anio", "es_aniversario", "es_numero_propio",
    "es_tomo", "es_rango", "otra_numeracion", "otra_edicion", "contenidos_recopilados", "parser_actual_sin_respaldo", "misma_evidencia",
    "desacuerdo_sin_regla", "protegida", "cifra_revisable", "sin_atribuir", "sin_lectura_numerica", "patron_de_carpeta",
    "titulo_y_numero", "tomo_de_coleccion", "orden_interno"})


@dataclass(frozen=True)
class Evidencia:
    regla: str
    tipo: str
    sentido: str
    fragmento: tuple[int, int] | None
    fuentes: tuple[str, ...]


@dataclass(frozen=True)
class Lectura:
    id: str
    literal: str
    inicio: int | None
    fin: int | None
    origen: str
    fuente: str
    funcion: Funcion
    sistema: Sistema
    ambito: Ambito
    estado: Estado
    evidencias: tuple[Evidencia, ...]
    detalle: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Razon:
    lectura_id: str
    decision: Decision
    regla: str
    motivo: str


@dataclass(frozen=True)
class NumeracionResuelta:
    serie: str
    lecturas: tuple[Lectura, ...]
    principal: Lectura | None
    alternativas: tuple[Lectura, ...]
    descartadas: tuple[Lectura, ...]
    resolucion: Resolucion
    incertidumbres: tuple[Incertidumbre, ...]
    razones: tuple[Razon, ...]
    contexto: tuple[Expresion, ...] = ()

    def a_dict(self) -> dict[str, Any]:
        """Serializable a JSON; sin el nombre ni la carpeta (I-7). Las listas de lecturas van por id."""
        def lectura(x: Lectura) -> dict[str, Any]:
            evidencias = [{**vars(v), "fragmento": list(v.fragmento) if v.fragmento else None, "fuentes": list(v.fuentes)} for v in x.evidencias]
            return {**{k: str(v) if isinstance(v, StrEnum) else v for k, v in vars(x).items()}, "evidencias": evidencias}
        return {"serie": self.serie, "resolucion": str(self.resolucion), "principal": self.principal.id if self.principal else None,
                "alternativas": [x.id for x in self.alternativas], "descartadas": [x.id for x in self.descartadas],
                "incertidumbres": [str(x) for x in self.incertidumbres], "lecturas": [lectura(x) for x in self.lecturas],
                "razones": [{k: str(v) for k, v in vars(z).items()} for z in self.razones], "contexto": [e.a_dict() for e in self.contexto]}


# ── Reglas declarativas (§6): identificador, precedencia, condición y efecto ─────────────────────

@dataclass(frozen=True)
class _Entorno:
    """Lo que una condición puede mirar: el nombre alrededor de una expresión ya observada y las demás expresiones."""

    nombre: str
    expresiones: tuple[Expresion, ...]
    vigente: str = ""                                   # el número que da el parser vigente

    def antes(self, e: Expresion) -> str:
        return _norm(self.nombre[:e.inicio]).rpartition(" ")[2]

    def hay(self, funcion: str) -> bool:
        return any(e.funcion_candidata == funcion for e in self.expresiones)

    def grupo(self, e: Expresion) -> str | None:
        """El contenido del paréntesis o corchete que encierra la expresión, si lo hay."""
        for abre, cierra in ("()", "[]"):
            a, b = self.nombre.rfind(abre, 0, e.inicio), self.nombre.find(cierra, e.fin)
            if a >= 0 and b >= 0 and cierra not in self.nombre[a:e.inicio] and abre not in self.nombre[e.fin:b]:
                return self.nombre[a + 1:b]
        return None

    def original(self, e: Expresion) -> bool:
        g = _norm(self.grupo(e) or "")
        return e.origen == Origen.NOMBRE and ("usa" in g.split() or "edicion original" in g)


@dataclass(frozen=True)
class Efecto:
    funcion: Funcion
    motivo: str
    ambito: Ambito = Ambito.NO_APLICA
    estado: Estado | None = None


@dataclass(frozen=True)
class Regla:
    id: str
    precedencia: Precedencia
    condicion: Callable[[_Entorno, Expresion], bool]
    efecto: Efecto
    #: Añade otra lectura del mismo fragmento en vez de decidir su función.
    adicional: bool = False


_FIRMES = {"aniversario": "es_aniversario", "resolucion": "protegida", "paginas": "protegida", "token-con-mas": "protegida",
           "codificacion-url": "protegida", "codificacion-url-doble": "protegida", "anio-en-titulo": "es_anio"}
_F, _M, _E, _S = Precedencia.FIRME, Precedencia.MARCADOR, Precedencia.ESTRUCTURA, Precedencia.FORMA
_PUB, _HIP, _SIN = Ambito.PUBLICACION, Estado.HIPOTESIS, Estado.SIN_ATRIBUIR


def _es(*funciones: str) -> Callable[[_Entorno, Expresion], bool]:
    return lambda _n, e: e.funcion_candidata in funciones


def _de_regla(prefijo: str) -> Callable[[_Entorno, Expresion], bool]:
    return lambda _n, e: e.funcion_candidata == "candidato" and e.regla.startswith(prefijo)


def _n_de_m(condicion: Callable[[_Entorno, Expresion], bool]) -> Callable[[_Entorno, Expresion], bool]:
    return lambda n, e: e.regla == "D11-N-DE-M" and e.detalle["parte"] is not None and condicion(n, e)


_parte_n_de_m = _n_de_m(lambda n, e: n.antes(e) in ("parte", "part"))


def _con_tomo(n: _Entorno, e: Expresion) -> bool:
    return any(x.funcion_candidata == "tomo" and x.inicio == e.inicio for x in n.expresiones)


def _v_de_original(n: _Entorno, e: Expresion) -> bool:
    return (e.detalle.get("motivo") == "cifra-pegada-a-letra" and n.nombre[:e.inicio][-1:].lower() == "v" and n.original(e)
            and any(x.funcion_candidata in ("rango", "numero_escrito") and x.inicio >= e.fin and n.grupo(x) == n.grupo(e) for x in n.expresiones))


def _tras_anio_en_titulo(n: _Entorno, e: Expresion) -> bool:  # «2001_07»: ¿número, mes o posición? (§12.8)
    return (e.regla == "D3-SUELTO" and e.funcion_candidata == "numero_escrito" and not (n.vigente and valor(n.vigente) == valor(e.literal))
            and any(x.detalle.get("motivo") == "anio-en-titulo" and x.fin <= e.inicio and not _norm(n.nombre[x.fin:e.inicio]) for x in n.expresiones))


REGLAS: tuple[Regla, ...] = (
    Regla("RS-P1", _F, _es("anio"), Efecto(Funcion.ANIO, "es_anio")),
    Regla("RS-P2", _F, lambda _n, e: e.detalle.get("motivo") in _FIRMES, Efecto(Funcion.DESCARTADA, "protegida")),
    Regla("RS-EDICION", _M, lambda n, e: _es("numero_escrito")(n, e) and n.original(e),
          Efecto(Funcion.NUMERO_EDICION_ORIGINAL, "otra_edicion", Ambito.EDICION_ORIGINAL)),
    Regla("RS-EDICION-V", _M, _v_de_original, Efecto(Funcion.VOLUMEN, "otra_edicion", Ambito.EDICION_ORIGINAL, _HIP), adicional=True),
    Regla("RS-RANGO-CONT", _M, lambda n, e: _es("rango")(n, e) and n.original(e),
          Efecto(Funcion.RANGO_CONTENIDOS, "contenidos_recopilados", Ambito.RECOPILATORIO)),
    Regla("RS-ANIO-N", _M, _tras_anio_en_titulo, Efecto(Funcion.CANDIDATO, "sin_atribuir", estado=_SIN)),
    Regla("RS-TOMO", _M, _es("tomo"), Efecto(Funcion.TOMO, "es_tomo", estado=_HIP)),
    Regla("RS-TOMO-TOTAL", _M, _n_de_m(_con_tomo), Efecto(Funcion.CANDIDATO, "sin_atribuir", estado=_SIN)),
    Regla("RS-F2c", _M, _n_de_m(lambda n, e: n.nombre[:e.inicio].rstrip().endswith("#")), Efecto(Funcion.NUMERO_EDITORIAL, "unica_candidata", _PUB)),
    Regla("RS-F2d", _M, _n_de_m(lambda n, e: n.antes(e) in ("vol", "volumen", "volume")), Efecto(Funcion.VOLUMEN, "es_volumen")),
    Regla("RS-F2b", _M, lambda n, e: e.regla == "D11-PARTE" or _parte_n_de_m(n, e) and not n.hay("numero_escrito"), Efecto(Funcion.PARTE, "es_parte")),
    Regla("RS-F2f", _M, lambda n, e: _parte_n_de_m(n, e) and n.hay("numero_escrito"), Efecto(Funcion.PARTE, "es_parte")),
    Regla("RS-F2e", _E, _n_de_m(lambda n, e: n.hay("numero_escrito")), Efecto(Funcion.CANDIDATO, "sin_atribuir", estado=_SIN)),
    Regla("RS-F2a", _S, _n_de_m(lambda n, e: True), Efecto(Funcion.NUMERO_EDITORIAL, "unica_candidata", _PUB, _HIP)),
    Regla("RS-F1", _E, _es("volumen"), Efecto(Funcion.VOLUMEN, "es_volumen", _PUB)),
    Regla("RS-F3", _E, _es("posicion_lectura"), Efecto(Funcion.POSICION_LECTURA, "es_posicion")),
    Regla("RS-F4", _E, _de_regla("POS-"), Efecto(Funcion.CANDIDATO, "sin_atribuir")),
    Regla("RS-R4", _E, _es("rango"), Efecto(Funcion.RANGO, "es_rango", _PUB)),
    Regla("RS-R5a", _E, lambda n, e: _es("numero_propio")(n, e) and n.hay("numero_escrito"), Efecto(Funcion.NUMERO_PROPIO, "es_numero_propio")),
    Regla("RS-R5b", _E, lambda n, e: _es("numero_propio")(n, e) and not n.hay("numero_escrito"), Efecto(Funcion.NUMERO_PROPIO, "es_numero_propio")),
    Regla("RS-N1", _E, _es("numeraciones_secundarias"), Efecto(Funcion.NUMERACION_ALTERNATIVA, "otra_numeracion")),
    Regla("RS-NUM", _E, _es("numero_escrito"), Efecto(Funcion.NUMERO_EDITORIAL, "unica_candidata", _PUB)),
    Regla("RS-S3", _S, _de_regla("CAND-CIFRA-LETRA"), Efecto(Funcion.CANDIDATO, "sin_atribuir")),
    Regla("RS-N4", _S, _de_regla("CAND-DECIMAL"), Efecto(Funcion.CANDIDATO, "sin_atribuir")),
    Regla("RS-T2", _S, _de_regla("CAND-PUNTO"), Efecto(Funcion.CANDIDATO, "sin_atribuir")),
    Regla("RS-V1", _S, _es("descartado"), Efecto(Funcion.DESCARTADA, "cifra_revisable")),
    Regla("RS-A1", _S, lambda n, e: _es("descartado")(n, e) and n.antes(e) == "ano", Efecto(Funcion.CANDIDATO, "sin_atribuir", estado=_SIN), adicional=True),
)

#: Lo que ninguna regla reconoce se conserva sin atribuir (nunca se pierde).
SIN_REGLA = Regla("RS-SIN", _S, lambda _n, _e: True, Efecto(Funcion.CANDIDATO, "sin_atribuir", estado=_SIN))


@dataclass(frozen=True)
class ReglaContextual:
    """Regla sobre varias lecturas a la vez: aquí consta su identidad; la aplica la función del mismo nombre."""
    id: str


#: Todo lo que una `Razon` puede citar.
CATALOGO: tuple[Regla | ReglaContextual, ...] = (
    *REGLAS, SIN_REGLA, *map(ReglaContextual, ("PA-ISSUE", "RS-C1", "RS-T1", "RS-TIT1", "RS-COL1", "RS-COL2")))


def valor(literal: str) -> str:
    """Clave para comparar dos números escritos: sin ceros a la izquierda ni mayúsculas. No es un número canónico."""
    entero = literal.strip().lower().lstrip("0")
    return entero if entero[:1].isdigit() else "0" + entero


def _ordinal(literal: str) -> str:
    """Las primeras cifras de una expresión ya observada («3 de 12» → «3»; «Vol 02» → «02»)."""
    desde = next((i for i, c in enumerate(literal) if c.isdigit()), len(literal))
    hasta = next((i for i in range(desde, len(literal)) if not literal[i].isdigit()), len(literal))
    return literal[desde:hasta]


# ── Lecturas ─────────────────────────────────────────────────────────────────────────────────────

@dataclass
class _Borrador:
    """Una lectura mientras se decide; no sale de este módulo."""

    lectura: Lectura
    regla: str
    motivo: str
    decision: Decision = Decision.CONSERVADA

    def numeros(self) -> set[str]:
        """Los números que representa: es lo que se compara con el parser vigente, que no da posición."""
        x, d = self.lectura, self.lectura.detalle
        partes = {c["funcion"]: c["literal"] for c in d.get("componentes", ())}
        xs = [d.get("numero", x.literal), *(d[k] for k in ("inicio", "fin") if k in d)]
        xs += [_ordinal(x.literal)] if x.funcion in (Funcion.VOLUMEN, Funcion.PARTE) else []
        xs += [partes["base"]] if "base" in partes and "decimal" not in partes else []
        return {valor(n) for n in xs}


@dataclass
class _Caso:
    serie: str
    borradores: list[_Borrador]
    contexto: tuple[Expresion, ...]
    titulo: str                                         # lo escrito antes de la primera cifra
    par: tuple[str, str] | None = None                  # «[título] N - M» (RS-TIT1)
    coleccion: tuple[str, str] | None = None            # «[serie] N - [arco]» (RS-COL1)
    resolucion: Resolucion = Resolucion.INDETERMINADA
    dudas: set[Incertidumbre] = field(default_factory=set)

    def con_regla(self, *reglas: str) -> list[_Borrador]:
        return [b for b in self.borradores if b.regla in reglas]


_CON_SISTEMA = (Funcion.NUMERO_EDITORIAL, Funcion.NUMERO_EDICION_ORIGINAL, Funcion.NUMERACION_ALTERNATIVA)
_COMPETIDORAS = frozenset(Funcion) - {Funcion.POSICION_LECTURA, Funcion.ANIO, Funcion.DESCARTADA}


def _leer(e: Expresion, regla: Regla, n: _Entorno) -> _Borrador:
    ef, d, reglas = regla.efecto, dict(e.detalle), [e.regla]
    sistema = Sistema.DESCONOCIDO if ef.funcion in _CON_SISTEMA else Sistema.NO_APLICA
    if e.regla == "D11-N-DE-M":
        d |= {"total_declarado": d["total"]} | ({"numero": _ordinal(e.literal)} if d["parte"] is not None else {})
    for x in n.expresiones:
        if e.funcion_candidata == "numero_escrito" and x.funcion_candidata in _COMPONENTES and e.inicio <= x.inicio and x.fin <= e.fin:
            d.setdefault("componentes", []).append({**x.a_dict(), "funcion": x.funcion_candidata})
        elif e.regla == "D13-ALT" and x.funcion_candidata == "numeracion_editorial_alternativa" and x.fin <= e.inicio:
            sistema, reglas = Sistema(x.detalle["valor"].replace("de_portada", "portada")), [e.regla, x.regla]
        elif e.funcion_candidata == "tomo" and x.regla == "D11-N-DE-M" and x.inicio == e.inicio:
            d["total_declarado"] = x.detalle["total"]
    if regla.id == "RS-V1":
        d["revisable"] = True
    motivo = _FIRMES.get(d.get("motivo", ""), ef.motivo) if regla.precedencia is _F else ef.motivo
    evidencias = tuple(Evidencia(x, "textual", "a_favor", (e.inicio, e.fin), ("7a",)) for x in reglas)
    fuente = "observada" if e.origen == Origen.NOMBRE else "pista_carpeta"
    return _Borrador(Lectura("", e.literal, e.inicio, e.fin, str(e.origen), fuente, ef.funcion, sistema, ef.ambito, ef.estado or e.estado, evidencias, d),
                     regla.id, motivo)


def _derivar(nombre: str, inicio: int, fin: int, funcion: Funcion, regla: str, motivo: str, ambito: Ambito, detalle: dict[str, Any]) -> _Borrador:
    """Otra lectura, siempre hipótesis, de un fragmento que 7a ya observó."""
    evidencia = Evidencia(regla, "forma", "a_favor", (inicio, fin), ("7a",))
    sistema = Sistema.DESCONOCIDO if funcion in _CON_SISTEMA else Sistema.NO_APLICA
    return _Borrador(Lectura("", nombre[inicio:fin], inicio, fin, str(Origen.NOMBRE), "observada", funcion, sistema, ambito, _HIP, (evidencia,), detalle),
                     regla, motivo)


def _titulo_o_rango(c: _Caso, n: _Entorno, parser: ParsedComicName) -> None:
    """`RS-TIT1`: «[título] N - M» si la serie del parser termina en N y su número es M (§12.7, punto 1)."""
    cifra, xs = c.serie.rpartition(" ")[2], [e for e in n.expresiones if e.origen == Origen.NOMBRE]
    for e in xs:
        rango = e.funcion_candidata == "rango"
        a = e.detalle["inicio"] if rango else e.literal
        if a != cifra or not cifra.isdigit() or not _norm(n.nombre[:e.inicio]):
            continue
        s = e if rango else next((x for x in xs if x.funcion_candidata in ("numero_escrito", "candidato") and x.inicio >= e.fin), None)
        if s is None or n.nombre[e.inicio + len(a):s.fin].strip(" -–") != (m := e.detalle["fin"] if rango else s.literal) or valor(m) != valor(parser.issue_number):
            continue
        c.par, c.titulo = (a, m), _norm(n.nombre[:e.inicio])
        if s.funcion_candidata == "numero_escrito":
            return                                      # «99 - 99»: 7a ya da el número, no hay ambigüedad
        c.borradores.append(_derivar(n.nombre, s.fin - len(m), s.fin, Funcion.NUMERO_EDITORIAL, "RS-TIT1", "titulo_y_numero", _PUB, {"lectura": "titulo_y_numero"}))
        c.borradores = [b for b in c.borradores if b.regla != "RS-R4"]
        c.borradores.append(_derivar(n.nombre, e.inicio, s.fin, Funcion.RANGO, "RS-R4", "es_rango", _PUB, {"inicio": a, "fin": m, **(e.detalle if rango else {}), "lectura": "rango"}))
        return


def _coleccion(c: _Caso, n: _Entorno, parser: ParsedComicName) -> None:
    """`RS-COL1` y `RS-COL2`: «[serie] N - [arco] M» o «[serie] N - año». Un nombre solo da candidatos."""
    xs = [e for e in n.expresiones if e.origen == Origen.NOMBRE]
    for e in xs:
        primera = e.regla == "D3-SUELTO" and e.funcion_candidata == "numero_escrito" or e.detalle.get("motivo") == "cifra-en-titulo"
        s = next((x for x in xs if x.inicio >= e.fin and (x.regla, x.funcion_candidata) in (("D3-SUELTO", "numero_escrito"), ("P1-SUELTO", "anio"))), None)
        if not primera or s is None or not n.nombre[e.fin:].startswith(" - ") or not _norm(n.nombre[:e.inicio]):
            continue
        arco, es_anio = _norm(n.nombre[e.fin:s.inicio]), s.funcion_candidata == "anio"
        if bool(arco) == es_anio or not es_anio and valor(s.literal) == valor(parser.issue_number):
            # hacen falta palabras de título o, sin ellas, un año; y si ambos parsers dan la última cifra no hay duda (S-6)
            return
        c.coleccion, c.titulo = (e.literal, arco or s.literal), _norm(n.nombre[:e.inicio])
        c.borradores.append(_derivar(n.nombre, e.inicio, e.fin, Funcion.TOMO, "RS-COL1", "tomo_de_coleccion", _PUB, {}))
        if not es_anio:
            c.borradores.append(_derivar(n.nombre, s.inicio, s.fin, Funcion.CANDIDATO, "RS-COL2", "orden_interno", Ambito.NO_APLICA, {"papel": "orden_interno"}))
        for b in c.borradores:
            if b.lectura.funcion is Funcion.ANIO:
                b.lectura.detalle["papel"] = "posible_titulo" if b.lectura.inicio == s.inicio else "anio_de_edicion"
        return


#: Qué dice del número del parser la lectura de 7a con la que coincide; manda la primera.
_SEGUN_FUNCION = (
    (Funcion.VOLUMEN, "es_volumen"), (Funcion.PARTE, "es_parte"), (Funcion.NUMERO_PROPIO, "es_numero_propio"), (Funcion.TOMO, "es_tomo"),
    (Funcion.RANGO, "extremo_de_rango"), (Funcion.NUMERACION_ALTERNATIVA, "otra_numeracion"), (Funcion.POSICION_LECTURA, "es_posicion"),
    (Funcion.DESCARTADA, "cifra_revisable"), (Funcion.CANDIDATO, "parser_actual_sin_respaldo"))
_RIVALES = ("cifra_revisable", "parser_actual_sin_respaldo")


def _hipotesis_del_parser(c: _Caso, parser: ParsedComicName) -> _Borrador | None:
    if not parser.issue_number:
        return None
    iguales = [b for b in c.borradores if b.lectura.fuente == "observada" and valor(parser.issue_number) in b.numeros()]
    editorial = next((b for b in iguales if b.lectura.funcion is Funcion.NUMERO_EDITORIAL), None)
    ajena = next((b for b in iguales if b.lectura.ambito in (Ambito.EDICION_ORIGINAL, Ambito.RECOPILATORIO)), None)
    firme = next((b for b in iguales if b.regla in ("RS-P1", "RS-P2")), None)
    resto = [(b, m) for f, m in _SEGUN_FUNCION for b in iguales if b.lectura.funcion is f and b.regla not in ("RS-COL1", "RS-P2")]
    regla, decision, ambito = "PA-ISSUE", Decision.ALTERNATIVA, _PUB
    if editorial:
        igual, motivo = editorial, "titulo_y_numero" if editorial.regla == "RS-TIT1" else "misma_evidencia"
        decision = Decision.ALTERNATIVA if editorial.regla == "RS-TIT1" else Decision.CONSERVADA
    elif ajena:
        igual, motivo, ambito = ajena, "otra_edicion", ajena.lectura.ambito
    elif firme and not resto:
        igual, motivo, regla, decision = firme, firme.motivo, firme.regla, Decision.DESCARTADA
    else:
        igual, motivo = resto[0] if resto else (None, "parser_actual_sin_respaldo")
    detalle: dict[str, Any] = {k: True for k in ("is_annual", "is_special", "is_pack") if getattr(parser, k)}
    if igual:
        detalle["posicion_inferida"] = [igual.lectura.inicio, igual.lectura.fin]
    evidencia = Evidencia("PA-ISSUE", "textual", "a_favor", tuple(detalle["posicion_inferida"]) if igual else None, ("parser_actual",))
    return _Borrador(Lectura("", parser.issue_number, None, None, "parser_actual", "parser_actual", Funcion.NUMERO_EDITORIAL, Sistema.DESCONOCIDO, ambito, _HIP,
                             (evidencia,), detalle), regla, motivo, decision)


# ── Resolución (§5.2) ────────────────────────────────────────────────────────────────────────────

_COMPONENTES = ("base", "sufijo", "decimal")


def _analizar(nombre: str, o: NumeracionObservada, parser: ParsedComicName) -> _Caso:
    unicas = {(e.origen, e.inicio, e.fin, e.funcion_candidata): e
              for e in sorted(o.expresiones, key=lambda e: (e.origen != Origen.NOMBRE, e.inicio, e.fin, e.funcion_candidata, e.regla), reverse=True)}
    n = _Entorno(nombre, tuple(reversed(unicas.values())), parser.issue_number or "")
    escritos = [e for e in n.expresiones if e.funcion_candidata == "numero_escrito"]
    propias = [e for e in n.expresiones if e.origen == Origen.NOMBRE]
    c = _Caso(parser.series or o.serie, [], tuple(e for e in n.expresiones if not any(x.isdigit() for x in e.literal) and e.funcion_candidata not in _COMPONENTES),
              _norm(nombre[:min((e.inicio for e in propias), default=0)]))
    for e in n.expresiones:
        suelta = not any(x.inicio <= e.inicio and e.fin <= x.fin for x in escritos)
        if e in c.contexto or e.funcion_candidata in _COMPONENTES and not suelta:
            continue
        cumplen = [r for r in REGLAS if r.condicion(n, e)]
        principal = min((r for r in cumplen if not r.adicional), key=lambda r: (r.precedencia, r.id), default=SIN_REGLA)
        c.borradores += [_leer(e, r, n) for r in (principal, *sorted((r for r in cumplen if r.adicional), key=lambda r: r.id))]
    _titulo_o_rango(c, n, parser)
    _coleccion(c, n, parser)
    _competir(c, _hipotesis_del_parser(c, parser))
    return c


def _competir(c: _Caso, parser: _Borrador | None) -> None:
    def hay(*funciones: Funcion, ambito: Ambito | None = None) -> bool:
        return any(b.lectura.funcion in funciones and ambito in (None, b.lectura.ambito) for b in propias)
    propias = [b for b in c.borradores if b.lectura.fuente == "observada"]
    editoriales = [b for b in propias if b.lectura.funcion is Funcion.NUMERO_EDITORIAL and b.regla != "RS-TIT1"]
    ambigua = bool(c.con_regla("RS-TIT1"))
    anual = any(e.detalle.get("valor") == "anual" for e in c.contexto) and not hay(Funcion.NUMERO_PROPIO)
    alternativa = parser is not None and parser.decision is Decision.ALTERNATIVA
    rival = alternativa and parser is not None and parser.motivo in _RIVALES
    # «Anual #19 … 5»: una cifra suelta no gana al número propio que el parser vigente da por bueno (§12.7, punto 16)
    propio = parser is not None and parser.motivo == "es_numero_propio" and any(b.lectura.evidencias[0].regla == "D3-SUELTO" for b in editoriales)
    if parser:
        c.borradores.append(parser)
    if len(editoriales) == 1 and not (ambigua or c.coleccion or anual or rival or propio):
        c.resolucion, b = Resolucion.UNICA, editoriales[0]
        b.decision = Decision.ELEGIDA
        if parser and parser.motivo == "misma_evidencia":
            x = b.lectura
            b.lectura = replace(x, evidencias=(*x.evidencias, Evidencia("RS-C1", "textual", "a_favor", (x.inicio or 0, x.fin or 0), ("7a", "parser_actual"))))
    for b in propias:
        if b.lectura.funcion is Funcion.DESCARTADA:
            b.decision = Decision.DESCARTADA
        elif b.lectura.funcion is Funcion.NUMERACION_ALTERNATIVA or c.resolucion is not Resolucion.UNICA and b.lectura.funcion in _COMPETIDORAS:
            b.decision = Decision.ALTERNATIVA
            b.motivo = "desacuerdo_sin_regla" if b in editoriales else b.motivo
    sin_numero = not hay(*_COMPETIDORAS - {Funcion.CANDIDATO}) and not alternativa
    if sin_numero and not hay(Funcion.CANDIDATO):
        c.borradores.append(_Borrador(Lectura("", "", None, None, "ausencia", "observada", Funcion.TOMO_UNICO, Sistema.NO_APLICA, Ambito.NO_APLICA, _SIN,
                                              (Evidencia("RS-T1", "ausencia", "a_favor", None, ("7a",)),)), "RS-T1", "sin_lectura_numerica", Decision.ALTERNATIVA))
    sufijo = any(b.lectura.detalle.get("sufijo") or b.lectura.detalle.get("sufijo_fin") or any(x["funcion"] == "sufijo" for x in b.lectura.detalle.get("componentes", ()))
                 for b in propias)
    ajena, inc = hay(Funcion.NUMERO_EDICION_ORIGINAL, Funcion.RANGO_CONTENIDOS), Incertidumbre
    c.dudas = {d for d, si in {
        inc.NUMERO_O_POSICION: bool(c.con_regla("RS-F4", "RS-ANIO-N")), inc.SUFIJO_SIN_FUNCION: sufijo, inc.TITULO_O_RANGO: ambigua,
        inc.NUMERO_O_VOLUMEN: not editoriales and (hay(Funcion.TOMO) or any(b.lectura.funcion is Funcion.VOLUMEN and b.lectura.ambito != Ambito.EDICION_ORIGINAL for b in propias)),
        inc.RANGO_SIN_EXTREMO_INDIVIDUAL: hay(Funcion.RANGO) and not ambigua and not editoriales,
        inc.SISTEMA_DESCONOCIDO: hay(Funcion.NUMERACION_ALTERNATIVA) or bool(c.coleccion),
        inc.DISCREPANCIA_CON_PARSER_ACTUAL: bool(editoriales) and (parser is None or parser.motivo != "misma_evidencia"),
        inc.NUMERO_PROPIO_O_SERIE: not editoriales and hay(Funcion.NUMERO_PROPIO) or bool(editoriales) and (anual or propio),
        inc.EDICION_ORIGINAL_SIN_NUMERO_EDITORIAL: ajena and not editoriales, inc.COMPOSICION_RECOPILATORIO: hay(Funcion.RANGO_CONTENIDOS),
        inc.SOLO_PARSER_ACTUAL: alternativa and not editoriales and parser is not None and parser.motivo not in ("extremo_de_rango", "titulo_y_numero", "otra_edicion"),
        inc.SIN_NUMERO: sin_numero}.items() if si}
    if c.resolucion is not Resolucion.UNICA and not c.dudas:
        c.dudas = {inc.SIN_NUMERO}


def _cerrar(c: _Caso) -> NumeracionResuelta:
    orden = sorted(c.borradores, key=lambda b: (b.lectura.fuente == "parser_actual", b.lectura.fuente != "observada", b.lectura.inicio or 0, b.lectura.fin or 0,
                                              list(Funcion).index(b.lectura.funcion), b.regla))
    pares = [(replace(b.lectura, id=f"L{i}"), b) for i, b in enumerate(orden, 1)]
    por = {d: tuple(x for x, b in pares if b.decision is d) for d in Decision}
    return NumeracionResuelta(c.serie, tuple(x for x, _ in pares), next(iter(por[Decision.ELEGIDA]), None), por[Decision.ALTERNATIVA], por[Decision.DESCARTADA],
                              c.resolucion, tuple(d for d in Incertidumbre if d in c.dudas), tuple(Razon(x.id, b.decision, b.regla, b.motivo) for x, b in pares), c.contexto)


def _caso(nombre: str, carpeta: str | None, observada: NumeracionObservada | None, parser: ParsedComicName | None) -> _Caso:
    for dato, tipo in ((nombre, str), (carpeta, (str, type(None))), (observada, (NumeracionObservada, type(None))), (parser, (ParsedComicName, type(None)))):
        if not isinstance(dato, tipo):
            raise TypeError(f"tipo no admitido: {type(dato).__name__}")
    o = observada if observada is not None else observar_numeracion(nombre, carpeta=carpeta)
    if any(e.origen == Origen.NOMBRE and nombre[e.inicio:e.fin] != e.literal for e in o.expresiones):
        raise ValueError("la numeración observada no corresponde a este nombre")
    return _analizar(nombre, o, parser if parser is not None else parse_comic_filename(nombre))


def resolver_numeracion(nombre: str, *, carpeta: str | None = None, observada: NumeracionObservada | None = None,
                        parser: ParsedComicName | None = None) -> NumeracionResuelta:
    """Qué representa cada número de UN nombre. Nunca devuelve `preferida`: eso exige ver la carpeta."""
    return _cerrar(_caso(nombre, carpeta, observada, parser))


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


# ── Contrato con E4 (§8) ─────────────────────────────────────────────────────────────────────────

_A_E4 = {Funcion.VOLUMEN: FuncionNumero.VOLUMEN, Funcion.PARTE: FuncionNumero.PARTE_TITULO, Funcion.ANIO: FuncionNumero.ANIO,
         Funcion.POSICION_LECTURA: FuncionNumero.POSICION_LECTURA}


def a_numeros_de_archivo(r: NumeracionResuelta) -> tuple[NumeroDeArchivo, ...]:
    """Lo no descartado, con el literal escrito. Un número editorial va como `desconocida`: E4 no descarta con 7b (D-7)."""
    fuera = {x.id for x in r.descartadas}
    return tuple(NumeroDeArchivo(str(x.detalle.get("numero", x.literal)), _A_E4.get(x.funcion, FuncionNumero.DESCONOCIDA),
                                 SistemaE4.DESCONOCIDO if x.sistema is Sistema.NO_APLICA else SistemaE4(x.sistema.value))
                 for x in r.lecturas if x.id not in fuera)


def agregar_veredictos(resultados: Sequence[Resultado]) -> tuple[Compatibilidad, tuple[str, ...]]:
    """Un veredicto para varias lecturas (§8.4) y los números que impiden descartar."""
    if any(x.compatibilidad is Compatibilidad.COMPATIBLE for x in resultados):
        return Compatibilidad.COMPATIBLE, ()
    dudosos = tuple(x.numero for x in resultados if x.compatibilidad is not Compatibilidad.INCOMPATIBLE)
    misma = len({(x.fundamento, x.fuentes) for x in resultados}) == 1
    return (Compatibilidad.INCOMPATIBLE if misma and not dudosos else Compatibilidad.INDETERMINADA), dudosos


def fuerza(lecturas: Iterable[Lectura]) -> int:
    """Fragmentos independientes que respaldan unas lecturas (§5.0 bis): varias lecturas del mismo trozo cuentan una vez."""
    tramos = sorted({v.fragmento for x in lecturas for v in x.evidencias if v.fragmento})
    total, hasta = 0, -1
    for a, b in tramos:
        total, hasta = total + (a >= hasta), max(hasta, b)
    return total
