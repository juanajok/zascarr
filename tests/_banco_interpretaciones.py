# ruff: noqa: E501
"""Banco sintético de BL-INT1 (§6): nombres inventados, semilla fija, verdad por fila.

Sin nada de la biblioteca real. `medir` separa calidad del motor (catálogo completo) de cobertura.
"""
from __future__ import annotations

import random
from uuid import NAMESPACE_URL, uuid5

from zascarr.core.interpretaciones import V, evaluar, informe_agregado
from zascarr.core.matcher import MatchResult, MatchStatus

PALABRAS_FICTICIAS = frozenset(
    ["Zorvak", "Quendel", "Bramilo", "Tavira", "Olmeque", "Fendrix", "Uloma", "Karsten", "Pelagio", "Nuvrel", "Dostaki", "Imbrel", "Valdomar", "Yenko", "Sarpedon", "Grumel", "Aldaba", "Ixtren", "Vorlan", "Mepsia", "Cobalto", "Tirnan", "Eskarda", "Lumbre", "Hexel", "Dravia", "Pomelo", "Urdan", "Kestral", "Binora", "Taluma", "Orquel", "Safiro", "Gandeza", "Mirlo", "Zenit", "Corvel", "Alvedro", "Nimbra", "Quilate"])
EDITORIAL_ESPANOLA, EDITORIAL_ORIGINAL = "Panini", "Editorial Original"
CON_SERIE = (V.CANDIDATA, V.COPIA_DISTINTA)


def generar_banco(semilla: int) -> list[dict]:
    rng = random.Random(semilla)
    palabras = sorted(PALABRAS_FICTICIAS)
    titulos: list[str] = []
    while len(titulos) < 90:
        t = " ".join(rng.sample(palabras, 2))
        if t not in titulos:
            titulos.append(t)
    it = iter(titulos)
    filas: list[dict] = []

    def fila(titulo, nombre, carpeta, esperado, publisher=None):
        filas.append({"titulo": titulo, "nombre": nombre, "carpeta": carpeta,
                      "esperado": esperado.value, "publisher": publisher})

    for _ in range(40):  # caso base: carpeta homogénea
        t = next(it)
        for n in (1, 2, 3, 4, 5, 6):
            fila(t, f"{t} #{n:02d}.cbz", t, V.CANDIDATA)
    for _ in range(10):  # dos copias del mismo número
        t = next(it)
        fila(t, f"{t} #05 [Grupo Escaneo].cbz", f"{t} copias", V.COPIA_DISTINTA)
        fila(t, f"{t} #05 [Otro Grupo].cbz", f"{t} copias", V.COPIA_DISTINTA)
    for _ in range(10):  # traducción de aficionados
        t = next(it)
        fila(t, f"{t} #03 [Traducción Aficionados].cbz", f"{t} fan", V.RETENIDA_TRADUCCION)
    for _ in range(5):  # edición cuya serie solo es el original
        t = next(it)
        fila(t, f"{t} 03.cbz", f"{t} ({EDITORIAL_ESPANOLA})", V.EDICION_SIN_SERIE_PROPIA,
             EDITORIAL_ORIGINAL)
    for _ in range(5):  # edición con serie propia
        t = next(it)
        fila(t, f"{t} 03.cbz", f"{t} ({EDITORIAL_ESPANOLA})", V.CANDIDATA, EDITORIAL_ESPANOLA)
    for _ in range(10):  # tomo recopilatorio
        t = next(it)
        fila(t, f"{t} Volumen 1 (01-07).cbz", f"{t} tomos", V.RECOPILATORIO)
    for _ in range(5):  # número ilegible
        t = next(it)
        fila(t, f"{t} 12 34.cbz", f"{t} raros", V.ILEGIBLE)
    for _ in range(5):  # obra sin número
        t = next(it)
        fila(t, f"{t}.cbz", f"{t} unica", V.SIN_NUMERO)
    return filas


def _catalogo_completo(banco: list[dict]) -> dict[str, dict]:
    return {f["titulo"]: {"id": uuid5(NAMESPACE_URL, f["titulo"]),
                          "publisher": f["publisher"] or EDITORIAL_ORIGINAL} for f in banco}


def catalogo_parcial(banco: list[dict], fraccion: float, semilla: int) -> dict[str, dict]:
    completo = _catalogo_completo(banco)
    claves = sorted(completo)
    random.Random(semilla).shuffle(claves)
    return {k: completo[k] for k in claves[: round(len(claves) * fraccion)]}


def decidir_con(catalogo: dict[str, dict]):
    def decidir(_nombre, interp):
        s = catalogo.get(interp.titulo)
        if s is None:
            return MatchResult(MatchStatus.UNSORTED, notes=["sin candidato"])
        return MatchResult(MatchStatus.DIRECT, s["id"], uuid5(s["id"], interp.numero or ""), 1.0)
    return decidir


def _esperado(fila: dict, en_catalogo: bool) -> str:
    e = fila["esperado"]
    if not en_catalogo and V(e) in (V.CANDIDATA, V.COPIA_DISTINTA, V.EDICION_SIN_SERIE_PROPIA):
        return V.ABSTENCION.value
    return e


def medir(banco: list[dict], catalogo: dict[str, dict], informe: bool = False) -> dict:
    por_carpeta: dict[str, list[dict]] = {}
    for f in banco:
        por_carpeta.setdefault(f["carpeta"], []).append(f)
    exactos = equivocadas = total = 0
    for carpeta, filas in por_carpeta.items():
        vs = evaluar([f["nombre"] for f in filas], carpeta=carpeta, decidir=decidir_con(catalogo),
                     publisher_de=lambda sid: next(
                         (s["publisher"] for s in catalogo.values() if s["id"] == sid), None),
                     editoriales=frozenset({EDITORIAL_ESPANOLA}))
        for f, v in zip(filas, vs, strict=True):
            total += 1
            exactos += v.veredicto.value == _esperado(f, f["titulo"] in catalogo)
            if v.veredicto in CON_SERIE and v.destino[0] != uuid5(NAMESPACE_URL, f["titulo"]):
                equivocadas += 1
    base = {"total": total, "veredicto_exacto": exactos, "candidata_equivocada": equivocadas}
    if not informe:
        return base
    series = len({f["titulo"] for f in banco})
    return {"calidad_del_motor": medir(banco, _catalogo_completo(banco)),
            "cobertura_del_catalogo": {"fraccion": len(catalogo) / series, **base}}


# --- BL-INT2: editorial escrita en forma corta ------------------------------------------------------
CATALOGO_EDITORIALES = frozenset({"Zaltec Comics", "Norvak Ediciones", "Norvak Italia", "Grupo Norte",
                                  "Panini Comics", "Editorial Original"})
N_TRAMPAS = 5  # filas con «(Grupo)»: etiqueta que es prefijo único de «Grupo Norte» (falso freno conocido)


def generar_banco_editorial(semilla: int) -> list[dict]:
    rng = random.Random(semilla)
    palabras = sorted(PALABRAS_FICTICIAS)
    titulos: list[str] = []
    while len(titulos) < 35:
        t = " ".join(rng.sample(palabras, 2))
        if t not in titulos:
            titulos.append(t)
    it = iter(titulos)
    filas: list[dict] = []

    def fila(etiqueta: str, publisher: str, esperado: V, n: int, trampa: bool = False):
        for _ in range(n):
            t = next(it)
            filas.append({"titulo": t, "nombre": f"{t} 03.cbz", "carpeta": f"{t} ({etiqueta})",
                          "esperado": esperado.value, "publisher": publisher, "trampa": trampa})

    fila("Zaltec", "Zaltec Comics", V.CANDIDATA, 10)                    # corta, misma casa
    fila("Zaltec", "Editorial Original", V.EDICION_SIN_SERIE_PROPIA, 10)  # corta, otra casa
    fila("Norvak", "Editorial Original", V.CANDIDATA, 5)                # ambigua: sin resolver
    fila("Panini Comics España", "Editorial Original", V.CANDIDATA, 5)  # más larga que el catálogo
    fila("Grupo", "Editorial Original", V.CANDIDATA, N_TRAMPAS, trampa=True)  # trampa de prefijo único
    return filas


def medir_editorial(banco: list[dict]) -> dict:
    """Cuenta por separado las `CANDIDATA` equivocadas y los falsos frenos (y cuántos son trampas declaradas)."""
    candidata_equivocada = falsos_frenos = falsos_frenos_trampa = exactos = 0
    for f in banco:
        titulo_id = uuid5(NAMESPACE_URL, f["titulo"])
        [v] = evaluar([f["nombre"]], carpeta=f["carpeta"],
                      decidir=lambda _n, i, tid=titulo_id: MatchResult(
                          MatchStatus.DIRECT, tid, uuid5(tid, i.numero or ""), 1.0),
                      publisher_de=lambda sid, p=f["publisher"]: p,
                      editoriales=CATALOGO_EDITORIALES)
        exactos += v.veredicto.value == f["esperado"]
        if v.veredicto in CON_SERIE and V(f["esperado"]) is V.EDICION_SIN_SERIE_PROPIA:
            candidata_equivocada += 1
        if v.veredicto is V.EDICION_SIN_SERIE_PROPIA and V(f["esperado"]) is not V.EDICION_SIN_SERIE_PROPIA:
            falsos_frenos += 1
            falsos_frenos_trampa += f["trampa"]
    return {"total": len(banco), "veredicto_exacto": exactos, "candidata_equivocada": candidata_equivocada,
            "falsos_frenos": falsos_frenos, "falsos_frenos_trampa": falsos_frenos_trampa}


# --- BL-INT3: la editorial de una carpeta superior es una pista --------------------------------------
def generar_banco_pista(semilla: int) -> list[dict]:
    """Contextos de carpeta superior (cada carpeta es UN contexto, con varios archivos)."""
    rng = random.Random(semilla)
    palabras = sorted(PALABRAS_FICTICIAS)
    titulos: list[str] = []
    while len(titulos) < 25:
        t = " ".join(rng.sample(palabras, 2))
        if t not in titulos:
            titulos.append(t)
    it = iter(titulos)
    filas: list[dict] = []

    def contexto(n_ctx, archivos, sufijo_nombre, publisher, esperado, vinculable, acreditada):
        for _ in range(n_ctx):
            t = next(it)
            for n in range(1, archivos + 1):
                filas.append({"titulo": t, "nombre": f"{t} {n:02d}{sufijo_nombre}.cbz",
                              "carpeta": f"Raiz (Zaltec)/{t}", "esperado": esperado.value,
                              "publisher": publisher, "vinculable": vinculable, "acreditada": acreditada})

    contexto(5, 3, "", "Editorial Original", V.EDICION_POR_CONFIRMAR, False, False)   # pista sola
    contexto(5, 3, " (Zaltec)", "Editorial Original", V.EDICION_SIN_SERIE_PROPIA, False, True)  # corroborada
    contexto(5, 3, "", "Zaltec Comics", V.CANDIDATA, True, False)                     # misma casa
    contexto(4, 3, "", None, V.CANDIDATA, True, False)                                 # sin contraste
    contexto(4, 3, " [Traducción Aficionados]", "Editorial Original", V.RETENIDA_TRADUCCION, False, False)
    return filas


def medir_pista(banco: list[dict]) -> dict:
    """Contadores separados: retenciones injustificadas, motivos editoriales incorrectos, pistas sin contraste."""
    por_carpeta: dict[tuple[str, str], list[dict]] = {}
    for f in banco:
        por_carpeta.setdefault((f["carpeta"], f["titulo"]), []).append(f)
    exactos = injustificadas = motivos_incorrectos = 0
    vs_todos = []
    for (carpeta, titulo), filas in por_carpeta.items():
        tid = uuid5(NAMESPACE_URL, titulo)
        vs = evaluar([f["nombre"] for f in filas], carpeta=carpeta,
                     decidir=lambda _n, i, tid=tid: MatchResult(
                         MatchStatus.DIRECT, tid, uuid5(tid, i.numero or ""), 1.0),
                     publisher_de=lambda sid, p=filas[0]["publisher"]: p,
                     editoriales=CATALOGO_EDITORIALES)
        vs_todos += vs
        for f, v in zip(filas, vs, strict=True):
            exactos += v.veredicto.value == f["esperado"]
            retenida = v.veredicto in (V.EDICION_POR_CONFIRMAR, V.EDICION_SIN_SERIE_PROPIA, V.RETENIDA_TRADUCCION)
            injustificadas += retenida and f["vinculable"]
            motivos_incorrectos += v.veredicto is V.EDICION_SIN_SERIE_PROPIA and not f["acreditada"]
    agg = informe_agregado(vs_todos)
    return {"archivos": len(banco), "contextos": len(por_carpeta), "veredicto_exacto": exactos,
            "retenciones_injustificadas": injustificadas,
            "motivos_editoriales_incorrectos": motivos_incorrectos,
            "pistas_sin_contraste": agg.get("pista_sin_contraste", 0)}
