# ruff: noqa: E501
"""Banco sintético de BL-INT1 (§6): nombres inventados, semilla fija, verdad por fila.

Sin nada de la biblioteca real. `medir` separa calidad del motor (catálogo completo) de cobertura.
"""
from __future__ import annotations

import random
from uuid import NAMESPACE_URL, uuid5

from zascarr.core.interpretaciones import V, evaluar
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
    def decidir(interp):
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
