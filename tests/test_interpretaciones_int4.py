# ruff: noqa: E501
"""BL-INT4 (fase test:, tandas 1 y 2): lectura, formas, motivos, equivalencia de señales, orden y errores.

Especificación: `docs/design/especificacion-BL-INT4.md` (§2, §4). Nombres SINTÉTICOS. Cada prueba lleva en su
comentario el criterio (C1…C37) que acredita. Las pruebas de API nueva acceden a ella como atributo de
módulo, de modo que en rojo fallan una a una (API sin implementar) y no por un error de importación del fichero.
"""
from __future__ import annotations

import ast
import asyncio
import json
import random
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests._int4_fakes import FakeDb, FakeMatcher, abstiene, directo, instalar, uid
from zascarr.cli import interpretar as cli
from zascarr.core import interpretaciones as itp
from zascarr.core.matcher import MatchResult, MatchStatus
from zascarr.services import importer
from zascarr.utils.naming import ParsedComicName

RAIZ = Path(__file__).resolve().parents[1]
SRC = RAIZ / "src" / "zascarr"
CARPETA = "Coleccion Alfa"
PROHIBIDAS = ("veredicto", "interpretación", "interpretacion", "pista", "token", "lote")


def sin_publisher(_sid):
    return None


def numerada(titulo: str, numero: str, **kw) -> itp.Interpretacion:
    return itp.Interpretacion(itp.Tipo.NUMERADO, titulo=titulo, numero=numero, **kw)


def correr(monkeypatch, tmp_path, filas: list[tuple[str, str]], comportamiento, *extra: str,
           db: FakeDb | None = None) -> tuple[FakeDb, type[FakeMatcher], int]:
    """Ejecuta el CLI real con `--banco` y dobles; devuelve (sesión, matcher, código de salida)."""
    db = db or FakeDb()
    matcher = instalar(monkeypatch, db, comportamiento)
    banco = tmp_path / "banco.json"
    banco.write_text(json.dumps([{"carpeta": c, "nombre": n} for c, n in filas]), encoding="utf-8")
    return db, matcher, cli.main(["--banco", str(banco), *extra])


def por_numero(**destinos):
    """Comportamiento de `decide()`: el número extraído elige el resultado (`n5=directo(1, 5)`…)."""
    def decide(_triage, extractor, _kw):
        ex = extractor(_triage.path.name)
        if ex is None:
            return abstiene("sin título/número tras capas 0-1")
        return destinos.get("n" + ex[1], directo(1, int(ex[1]) if ex[1].isdigit() else None))
    return decide


def forzar_lectura_propia(monkeypatch):
    """Hoy el parseo del importador y la mejor lectura coinciden siempre; se fuerza una distinta para probar R1b–R1c."""
    original = itp.lectura_de

    def lectura(nombre, carpeta=None, editoriales=frozenset(), parsed=None):
        if nombre.startswith("Titulo 3 4"):
            return itp.Lectura((numerada("Otro Titulo", "9"),), 1)
        return original(nombre, carpeta, editoriales, parsed)

    monkeypatch.setattr(itp, "lectura_de", lectura)
    monkeypatch.setattr(cli, "lectura_de", lectura)


def serie_del_detalle(salida: str) -> list[str]:
    return re.findall(r"serie=(\S+)", salida)


# ── C1, C2: cada archivo, su decisión ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("orden", ["1990_primero", "2005_primero"])
def test_clave_de_decision_incluye_el_archivo_no_solo_titulo_y_numero(monkeypatch, tmp_path, capsys, orden):  # C1
    """Igual título y número, distinto año: con la caché por (título, número) gana el ÚLTIMO y el primero recibe su decisión."""
    anios = ("1990", "2005") if orden == "1990_primero" else ("2005", "1990")
    nombres = [f"Serie Alfa #5 [A] ({anios[0]}).cbz", f"Serie Alfa #5 [B] ({anios[1]}).cbz"]  # el orden alfabético manda
    carpeta = tmp_path / CARPETA
    carpeta.mkdir()
    for n in nombres:
        (carpeta / n).write_bytes(b"")

    def segun_anio(triage, extractor, _kw):
        anio = extractor(triage.path.name)[2]
        return directo(serie={1990: 1, 2005: 2}[anio], issue=5)

    db = FakeDb()
    instalar(monkeypatch, db, segun_anio)
    assert cli.main(["--carpeta", str(carpeta), "--detalle"]) == 0
    series = serie_del_detalle(capsys.readouterr().out)
    esperado = [str(uid(1))[:8] if "1990" in n else str(uid(2))[:8] for n in sorted(nombres)]
    assert series == esperado


def test_mismo_titulo_numero_y_anio_distinto_nombre_decisiones_independientes(monkeypatch, tmp_path, capsys):  # C2
    carpeta = tmp_path / CARPETA
    carpeta.mkdir()
    nombres = ["Serie Alfa #5 [Grupo Uno].cbz", "Serie Alfa #5 [Grupo Dos].cbz"]
    for n in nombres:
        (carpeta / n).write_bytes(b"")

    def segun_nombre(triage, _extractor, _kw):
        return directo(serie=1 if "Uno" in triage.path.name else 2, issue=5)

    instalar(monkeypatch, FakeDb(), segun_nombre)
    assert cli.main(["--carpeta", str(carpeta), "--detalle"]) == 0
    # orden alfabético: «Grupo Dos» antes que «Grupo Uno»
    assert serie_del_detalle(capsys.readouterr().out) == [str(uid(2))[:8], str(uid(1))[:8]]


def test_evaluar_rechaza_una_decision_que_no_corresponde_a_la_lectura():  # C3
    decisiones = itp.Decisiones()
    decisiones.registrar(CARPETA, "Serie Alfa #5.cbz", numerada("Otro Titulo", "9"), directo())
    with pytest.raises(ValueError) as e:
        itp.evaluar(["Serie Alfa #5.cbz"], carpeta=CARPETA, decidir=decisiones.de(CARPETA), publisher_de=sin_publisher)
    msg = str(e.value)
    assert "Serie Alfa" not in msg and CARPETA not in msg and ".cbz" not in msg


def test_cli_y_evaluar_comparten_la_lectura_evaluada():  # C4 (estática)
    fuente = (SRC / "cli" / "interpretar.py").read_text(encoding="utf-8")
    assert "[:1]" not in fuente and "interpretar(" not in fuente.replace("def interpretar", "")
    assert "lectura_de" in (SRC / "core" / "interpretaciones.py").read_text(encoding="utf-8")
    ev = ast.get_source_segment(
        (SRC / "core" / "interpretaciones.py").read_text(encoding="utf-8"),
        next(n for n in ast.parse((SRC / "core" / "interpretaciones.py").read_text(encoding="utf-8")).body
             if isinstance(n, ast.FunctionDef) and n.name == "evaluar"))
    assert "lectura_de(" in ev and "interpretar(" not in ev


def test_el_piloto_no_llama_a_decide_ni_construye_sus_argumentos():  # C5 (estática)
    for ruta in (SRC / "cli" / "interpretar.py", SRC / "services" / "decision_interpretacion.py"):
        fuente = ruta.read_text(encoding="utf-8")
        assert ".decide(" not in fuente, ruta.name
        assert "formato_esperado" not in fuente and "volumen_es_el_numero" not in fuente, ruta.name
    assert "decidir_por_nombre" in (SRC / "services" / "decision_interpretacion.py").read_text(encoding="utf-8")


# ── C6, C7, C8: equivalencia de señales con el importador ────────────────────────────────────────

BATERIA = ["Serie Alfa Annual #3.cbz", "Serie Alfa Especial #2.cbz", "Serie Alfa Tomo 2.cbz",
           "Serie Alfa Omnigold 1.cbz", "Serie Alfa Vol 2 #5.cbz", "Serie Alfa - Subtitulo #4.cbz",
           "Serie Alfa #6 (1990).cbz", "Serie Alfa #7.cbz"]


def test_senales_de_decide_del_piloto_equivalen_a_las_del_importador(monkeypatch, tmp_path):  # C6
    db, matcher, codigo = correr(monkeypatch, tmp_path, [(CARPETA, n) for n in BATERIA], lambda *_a: directo())
    assert codigo == 0
    del_piloto = {c["nombre"]: (c["kwargs"], c["extraido"]) for c in matcher.llamadas}
    assert set(del_piloto) == set(BATERIA)
    # El camino del importador: parsear_nombre + decidir_por_nombre (sin pista de cohorte).
    FakeMatcher.llamadas = []
    FakeMatcher.comportamiento = staticmethod(lambda *_a: directo())
    ref = FakeMatcher(db)
    for n in BATERIA:
        ruta = Path(CARPETA) / n
        parsed, _ = importer.parsear_nombre(ruta, None)
        tr = SimpleNamespace(path=ruta, strong_candidate=False, comic_info=None)
        asyncio.run(importer.decidir_por_nombre(ref, tr, parsed))
    del_importador = {c["nombre"]: (c["kwargs"], c["extraido"]) for c in FakeMatcher.llamadas}
    assert del_piloto == del_importador


def test_el_anio_de_carpeta_no_llega_a_decide(monkeypatch, tmp_path):  # C7
    db, matcher, _ = correr(monkeypatch, tmp_path, [("Serie Alfa (1990)", "Serie Alfa #5.cbz")], lambda *_a: directo())
    assert [c["extraido"][2] for c in matcher.llamadas] == [None]


def test_se_interpreta_el_nombre_sin_prefijo_de_cohorte_y_se_informa_el_original(monkeypatch, tmp_path, capsys):  # C8
    nombres = [f"{n:02d} Serie Beta Heroe #3.cbz" for n in (1, 2, 3, 4, 5)]
    db, matcher, _ = correr(monkeypatch, tmp_path, [(CARPETA, n) for n in nombres], lambda *_a: directo(), "--detalle")
    assert {c["extraido"][0] for c in matcher.llamadas} == {"Serie Beta Heroe"}
    from zascarr.core.cohort import detectar_ordenes_de_lectura
    pistas = detectar_ordenes_de_lectura(nombres)
    parseds = {n: importer.parsear_nombre(Path(CARPETA) / n, pistas.get(n))[0] for n in nombres}
    vs = itp.evaluar(nombres, carpeta=CARPETA, decidir=lambda _n, _i: directo(), publisher_de=sin_publisher, parseds=parseds)
    assert [v.nombre for v in vs] == nombres and {v.interpretacion.titulo for v in vs} == {"Serie Beta Heroe"}


def test_interpretar_sin_parsed_se_comporta_como_en_bl_int1_a_3():  # C9
    i = itp.interpretar("Serie Alfa #5 (1990).cbz", carpeta=CARPETA)[0]
    assert (i.titulo, i.numero, i.anio) == ("Serie Alfa", "5", 1990)
    parsed = ParsedComicName(series="Otra Serie", issue_number="8", original_filename="Serie Alfa #5.cbz")
    j = itp.interpretar("Serie Alfa #5.cbz", carpeta=CARPETA, parsed=parsed)[0]
    assert (j.titulo, j.numero) == ("Otra Serie", "8")


# ── C10, C11, C12, C26, C27: formas de leer ──────────────────────────────────────────────────────

def test_lectura_registra_cuantas_se_generaron_antes_del_tope():  # C10
    lec = itp.lectura_de("Titulo Ficticio 3 4 5 6.cbz", CARPETA, frozenset())
    assert (lec.generadas, len(lec.elegidas)) == (5, 3)
    assert lec.elegidas[0].tipo is itp.Tipo.ILEGIBLE
    uno = itp.lectura_de("Serie Alfa #5.cbz", CARPETA, frozenset())
    assert (uno.generadas, len(uno.elegidas)) == (1, 1)


def test_motivos_de_descarte_de_las_formas_y_solo_se_selecciona_la_primera(monkeypatch):  # C11
    f = itp.formas_de(itp.lectura_de("Titulo Ficticio 3 4 5 6.cbz", CARPETA, frozenset()))
    assert (f.generadas, f.conservadas, f.seleccionadas, f.consultadas) == (5, 3, 1, 0)
    assert sorted(f.descartes) == sorted([itp.MotivoDescarte.EMPATE] * 2 + [itp.MotivoDescarte.LIMITE] * 2)
    monkeypatch.setattr(itp, "MARGEN_EMPATE", 0.05)  # sin empate: la mejor se elige y el resto «no es la mejor»
    g = itp.formas_de(itp.lectura_de("Titulo Ficticio 3 4 5 6.cbz", CARPETA, frozenset()))
    assert (g.generadas, g.conservadas, g.seleccionadas, g.consultadas) == (4, 3, 1, 1)
    assert sorted(g.descartes) == sorted([itp.MotivoDescarte.NO_ELEGIDA] * 2 + [itp.MotivoDescarte.LIMITE])


CASOS_FORMAS = ["Serie Alfa #5.cbz", "Titulo Ficticio 3 4 5 6.cbz", "Titulo 3 4.cbz", "Obra Inventada Volumen 1 (01-07).cbz",
                "Serie Sin Numero.cbz", "Serie 1 2 3.cbz", "Serie Alfa Vol 2 #5.cbz"]


def test_formas_generadas_conservadas_seleccionadas_consultadas_y_descartadas_cuadran(monkeypatch):  # C26
    for margen in (0.15, 0.05):
        monkeypatch.setattr(itp, "MARGEN_EMPATE", margen)
        for n in CASOS_FORMAS:
            f = itp.formas_de(itp.lectura_de(n, CARPETA, frozenset()))
            cuenta = {m: f.descartes.count(m) for m in itp.MotivoDescarte}
            assert f.seleccionadas == 1 and f.consultadas <= f.seleccionadas and f.conservadas <= f.generadas
            assert f.generadas == f.seleccionadas + sum(cuenta.values()), n


def test_registrar_formas_no_cambia_ningun_veredicto():  # C12
    from tests._banco_interpretaciones import _catalogo_completo, decidir_con, generar_banco
    filas = generar_banco(1)
    catalogo = _catalogo_completo(filas)
    por_carpeta: dict[str, list[str]] = {}
    for f in filas:
        por_carpeta.setdefault(f["carpeta"], []).append(f["nombre"])
    for carpeta, nombres in por_carpeta.items():
        vs = itp.evaluar(nombres, carpeta=carpeta, decidir=decidir_con(catalogo), publisher_de=sin_publisher)
        for n, v in zip(nombres, vs, strict=True):
            assert v.interpretacion == itp.interpretar(n, carpeta=carpeta)[0]
            assert v.formas is not None and v.formas.seleccionadas == 1


def test_forma_ilegible_se_selecciona_pero_no_se_consulta_al_matcher(monkeypatch, tmp_path):  # C27
    nombres = ["Titulo Ficticio 3 4 5 6.cbz", "Obra Inventada Volumen 1 (01-07).cbz", "Serie Sin Numero.cbz", "Serie Alfa #5.cbz"]
    db, matcher, _ = correr(monkeypatch, tmp_path, [(CARPETA, n) for n in nombres], lambda *_a: directo())
    m = asyncio.run(cli.medir(cli.construir_parser().parse_args(["--banco", str(tmp_path / "banco.json")])))
    assert len(matcher.llamadas) == 2 * 1  # las dos corridas (CLI + medir) consultan solo «Serie Alfa #5»
    assert m.agg["formas_consultadas"] == 1 and m.agg["formas_seleccionadas"] == 4


# ── C13–C15, C21: motivos de abstención ──────────────────────────────────────────────────────────

NOTAS = {
    "sin_serie": [["sin título/número tras capas 0-1"], ["ningún candidato supera umbral"],
                  ["parece un anual y no hay una serie anual que coincida: no se enlaza a la serie madre"]],
    "ambigua": [["empate ambiguo: ['Serie A', 'Serie B']"],
                ["número '5' compartido entre ediciones en 'Serie A': no se enlaza sin poder verificar el formato"]],
    "falta_numero": [["parece un especial y la serie «Serie A» no tiene el número «E5»: no se enlaza a la grapa 5"]],
    "contradiccion": [["volumen distinto: el archivo dice vol. 2 y «Serie A» es vol. 1"],
                      ["el número '5' de 'Serie A' mezcla varias colecciones; no se añade nada hasta revisarlo"],
                      ["el número '5' de 'Serie A' ya tiene archivos con otro título: no se enlaza sin revisarlo (¿otra colección?)"]],
}


def test_motivo_de_abstencion_por_cada_nota_del_matcher():  # C13
    for motivo, listas in NOTAS.items():
        for notas in listas:
            res = MatchResult(MatchStatus.UNSORTED, notes=notas)
            assert itp.motivo_de_abstencion(res) == itp.MotivoAbstencion(motivo), notas
    con_revision = MatchResult(MatchStatus.UNSORTED, notes=["volumen distinto: x"], motivo_revision="El archivo dice vol. 2")
    assert itp.motivo_de_abstencion(con_revision) == itp.MotivoAbstencion.CONTRADICCION
    assert itp.motivo_de_abstencion(MatchResult(MatchStatus.UNSORTED)) == itp.MotivoAbstencion.SIN_SERIE


def test_nota_desconocida_es_sin_clasificar():  # C14
    for notas in (["algo que el matcher no decía antes"], ["empate ambiguo"]):
        assert itp.motivo_de_abstencion(MatchResult(MatchStatus.UNSORTED, notes=notas)) == itp.MotivoAbstencion.SIN_CLASIFICAR


def test_abstencion_total_es_la_suma_de_los_motivos():  # C15
    distintas = [n for ls in NOTAS.values() for n in ls] + [["nota desconocida"]]
    cuerpo = {f"Serie Alfa #{k}.cbz": MatchResult(MatchStatus.UNSORTED, notes=n) for k, n in enumerate(distintas, 1)}
    vs = itp.evaluar(list(cuerpo), carpeta=CARPETA, decidir=lambda n, _i: cuerpo[n], publisher_de=sin_publisher)
    agg = itp.informe_agregado(vs)
    motivos = [k for k in agg if k.startswith("abstencion_")]
    assert agg["abstencion"] == len(distintas) == sum(agg[k] for k in motivos)
    assert {"abstencion_sin_serie", "abstencion_ambigua", "abstencion_falta_numero", "abstencion_contradiccion",
            "abstencion_sin_clasificar"} <= set(motivos)


def test_todas_las_notas_unsorted_del_matcher_estan_clasificadas():  # C21 (estática)
    arbol = ast.parse((SRC / "core" / "matcher.py").read_text(encoding="utf-8"))
    notas: list[str] = []
    for nodo in ast.walk(arbol):
        if (isinstance(nodo, ast.Call) and getattr(nodo.func, "id", "") == "MatchResult" and nodo.args
                and ast.unparse(nodo.args[0]) == "MatchStatus.UNSORTED"):
            for kw in nodo.keywords:
                if kw.arg == "notes" and isinstance(kw.value, ast.List):
                    for elt in kw.value.elts:
                        texto = "".join(p.value if isinstance(p, ast.Constant) else "X"
                                        for p in (elt.values if isinstance(elt, ast.JoinedStr) else [elt]))
                        notas.append(texto)
    assert len(notas) >= 8, "el análisis estático debe encontrar las notas de UNSORTED"
    sin_cubrir = [n[:30] for n in notas if not itp.nota_conocida(n)]
    assert sin_cubrir == []


# ── C16, C17, C18: orden ─────────────────────────────────────────────────────────────────────────

def test_huecos_no_dependen_del_orden_en_un_empate_de_titulos():  # C16
    alfa = [numerada("Alfa", str(n)) for n in (1, 2, 3, 4, 6)]
    beta = [numerada("Beta", str(n)) for n in (20, 21, 22, 24, 25)]
    assert itp.huecos_de_carpeta(alfa + beta) == itp.huecos_de_carpeta(beta + alfa) == [5]


NOMBRES_ORDEN = ["Serie Alfa #1.cbz", "Serie Alfa #2.cbz", "Serie Alfa #5 [Grupo Uno].cbz", "Serie Alfa #5 [Grupo Dos].cbz",
                 "Serie Alfa Vol 1 (01-07).cbz", "Serie Sin Numero.cbz", "Titulo Ficticio 3 4 5 6.cbz",
                 "Serie Alfa #7 [Traducción Aficionados].cbz", "Serie Alfa #9.cbz"]


def _decide_orden(_nombre, i):
    return directo(serie=len(i.titulo) % 3 + 1, issue=int(i.numero)) if i.numero and i.numero.isdigit() else abstiene()


def test_el_orden_de_archivos_y_carpetas_no_altera_los_resultados():  # C17
    carpetas = {"Uno": list(NOMBRES_ORDEN), "Dos": ["Serie Alfa #1.cbz", "Otra Serie #3.cbz", "Serie Alfa #3.cbz"]}

    def medir_en(orden_carpetas, ordenes):
        por_archivo, todos = {}, []
        for c in orden_carpetas:
            vs = itp.evaluar(ordenes[c], carpeta=c, decidir=_decide_orden, publisher_de=sin_publisher)
            por_archivo.update({(c, v.nombre): (v.veredicto, v.destino) for v in vs})
            todos += vs
        return por_archivo, itp.informe_agregado(todos)

    base = medir_en(list(carpetas), carpetas)
    for semilla in range(20):
        r = random.Random(semilla)
        ordenes = {c: r.sample(ns, len(ns)) for c, ns in carpetas.items()}
        assert medir_en(r.sample(list(carpetas), len(carpetas)), ordenes) == base, semilla


def test_banco_se_ordena_igual_que_carpeta(monkeypatch, tmp_path, capsys):  # C18
    filas = [(c, f"Serie Alfa #{n}.cbz") for c in ("Uno", "Dos") for n in (3, 1, 2)]
    salidas = []
    for orden in (filas, list(reversed(filas))):
        correr(monkeypatch, tmp_path, orden, por_numero(), "--detalle")
        salidas.append(capsys.readouterr().out)
    assert salidas[0] == salidas[1]
    nums = re.findall(r"numero=(\d+)", salidas[0])
    assert nums == ["1", "2", "3", "1", "2", "3"]


# ── C19, C20a, C22–C25e: textos y consola ────────────────────────────────────────────────────────

TEXTOS_D6 = {
    "sin_serie": "No se ha encontrado una serie que coincida con este archivo.",
    "falta_numero": "La serie está en tu catálogo, pero falta este número.",
}
TEXTO_CAND = "Hay una serie candidata. Falta confirmar el número en el catálogo."
TEXTO_ERROR = "No se ha podido comprobar este archivo."


def test_textos_de_abstencion_y_registro_exactos_y_sin_terminos_prohibidos():  # C19
    ta = {k.value: v for k, v in itp.TEXTOS_ABSTENCION.items()}
    assert ta["sin_serie"] == TEXTOS_D6["sin_serie"] and ta["falta_numero"] == TEXTOS_D6["falta_numero"]
    assert ta["sin_clasificar"] == "No hay una serie clara para este archivo."
    assert ta["ambigua"] == "Hay varias series posibles para este archivo."
    assert ta["contradiccion"] == "Lo que dice el archivo no cuadra con lo que ya hay. Revísalo tú."
    assert itp.TEXTO_CANDIDATA_SIN_NUMERO == TEXTO_CAND and itp.TEXTOS[itp.V.ERROR_EVALUACION] == TEXTO_ERROR
    for t in [*ta.values(), TEXTO_CAND, TEXTO_ERROR, *cli.TEXTOS_CONSOLA.values()]:
        assert len(t.split()) <= 20, t
        assert not any(p in t.lower() for p in PROHIBIDAS), t


def test_consola_imprime_motivos_de_abstencion_y_registro_de_formas(monkeypatch, tmp_path, capsys):  # C20a
    comportamiento = por_numero(
        n2=abstiene("ningún candidato supera umbral"),
        n3=abstiene("parece un especial y la serie «Serie A» no tiene el número «E3»: no se enlaza a la grapa 3"),
        n4=directo(1, None))
    nombres = [(CARPETA, f"Serie Alfa #{k}.cbz") for k in (1, 2, 3, 4)]
    correr(monkeypatch, tmp_path, nombres, comportamiento)
    lineas = capsys.readouterr().out.splitlines()
    esperado = [
        itp.TEXTO_ENTRADA, "4 nombres leídos.", "Se han comprobado 4 de 4 archivos.",
        "Catálogo: 3 series, 10 números, 20 archivos.",
        "     1  Se puede organizar como el número",
        "     1  " + TEXTOS_D6["sin_serie"], "     1  " + TEXTOS_D6["falta_numero"], "     1  " + TEXTO_CAND,
        "Formas de leer: 4 generadas, 4 conservadas, 4 elegidas.", "Se ha consultado al catálogo con 4 de ellas.",
        "Descartadas: 0 por empate, 0 por no ser la mejor y 0 por el límite de 3.", itp.TEXTO_PIE]
    assert lineas == esperado
    assert not any("Hay varias series" in ln or "Lo que dice el archivo" in ln for ln in lineas)  # solo motivos presentes


def test_detalle_con_motivo_formas_y_coincidencia_sin_nombres(monkeypatch, tmp_path, capsys):  # C22
    forzar_lectura_propia(monkeypatch)
    nombres = [(CARPETA, "Serie Alfa #1.cbz"), (CARPETA, "Serie Alfa #2.cbz"), (CARPETA, "Titulo 3 4.cbz")]
    correr(monkeypatch, tmp_path, nombres, por_numero(n2=abstiene("ningún candidato supera umbral")), "--detalle")
    salida = capsys.readouterr().out
    detalle = [ln for ln in salida.splitlines() if "tipo=" in ln]
    assert len(detalle) == 3
    assert "motivo=sin_serie" in detalle[1] and "motivo=" not in detalle[0]
    assert all(re.search(r"formas=\d+/\d+/\d+", ln) for ln in detalle)
    assert "coincidencia=numero_distinto" in detalle[2] and "coincidencia=" not in detalle[0]
    assert "Serie" not in "\n".join(detalle) and ".cbz" not in "\n".join(detalle)


def test_informe_agregado_bl_int4_sin_nombres_ni_rutas():  # C23
    nombres = ["Serie Alfa #1.cbz", "Serie Alfa #2.cbz", "Titulo Ficticio 3 4 5 6.cbz"]
    vs = itp.evaluar(nombres, carpeta="/ruta/Privada", decidir=_decide_orden, publisher_de=sin_publisher)
    agg = itp.informe_agregado(vs)
    assert all(isinstance(v, int) for v in agg.values())
    texto = json.dumps(agg)
    assert "Serie" not in texto and "Privada" not in texto and ".cbz" not in texto
    for clave in ("archivos_evaluados", "formas_generadas", "formas_conservadas", "formas_seleccionadas", "formas_consultadas",
                  "formas_descartadas_por_empate", "formas_no_elegidas", "formas_descartadas_por_limite"):
        assert clave in agg
    assert agg["archivos_evaluados"] == agg["total"] == 3 and agg["nombres_con_varias_formas"] == 1


def test_piloto_sigue_siendo_solo_lectura(monkeypatch, tmp_path):  # C24
    db, _, _ = correr(monkeypatch, tmp_path, [(CARPETA, "Serie Alfa #1.cbz")], por_numero())
    sentencias = [s for s in db.sentencias if s not in ("SAVEPOINT", "RELEASE SAVEPOINT")]
    assert sentencias[-1] == "ROLLBACK" and "COMMIT" not in db.sentencias
    assert all(s.lower().startswith(("select", "set transaction", "rollback")) for s in sentencias)
    fuente = (SRC / "cli" / "interpretar.py").read_text(encoding="utf-8")
    # BL-INT8 (D-5): la única escritura es el fichero nuevo y privado de `--casos`; no se abre ningún otro.
    casos = 'os.fdopen(os.open(args.casos, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8")'
    assert fuente.count(casos) == 1 and "open(" not in fuente.replace(casos, "")
    assert "read_bytes" not in fuente and "--aplicar" not in fuente and "--deshacer" not in fuente
    with pytest.raises(SystemExit):
        cli.construir_parser().parse_args(["--banco", "x.json", "--aplicar"])


# ── C25a–e: lecturas propias (D4) ────────────────────────────────────────────────────────────────

PROPIA = numerada("Otro Titulo", "7")
PARSED = ParsedComicName(series="Titulo", issue_number="5", original_filename="Titulo #5.cbz")


@pytest.mark.parametrize("piloto,diagnostico,num_p,num_i,esperado", [
    (directo(1, 1), abstiene("x"), "7", "5", "solo_piloto_resuelve"),
    (abstiene("x"), directo(1, 1), "7", "5", "solo_importador_resuelve"),
    (directo(1, 1), directo(2, 1), "7", "5", "serie_distinta"),
    (directo(1, 1), directo(1, 2), "7", "5", "numero_distinto"),
    (directo(1, None), directo(1, None), "38b", "38", "numero_distinto"),
    (directo(1, 1), directo(1, 1), "7", "5", "decisiones_coincidentes"),
    (directo(1, None), directo(1, None), "07", "7", "decisiones_coincidentes"),
    (abstiene("x"), abstiene("y"), "7", "5", "decisiones_coincidentes_sin_destino"),
])
def test_comparacion_de_lecturas_clasifica_cada_caso_en_una_sola_categoria(piloto, diagnostico, num_p, num_i, esperado):  # C25a
    assert itp.clasificar_coincidencia(piloto, diagnostico, num_p, num_i) == esperado


def test_invariante_de_la_comparacion_cuadra():  # C25a (invariante de R1c)
    codigos = ["decisiones_coincidentes", "decisiones_coincidentes_sin_destino", "serie_distinta", "numero_distinto",
               "solo_piloto_resuelve", "solo_importador_resuelve", "comparacion_no_posible", "numero_distinto"]
    base = itp.evaluar(["Serie Alfa #5.cbz"], carpeta=CARPETA, decidir=lambda _n, _i: directo(), publisher_de=sin_publisher)[0]
    import dataclasses
    vs = [dataclasses.replace(base, coincidencia=c) for c in codigos] + [base]
    agg = itp.informe_agregado(vs)
    suma = sum(agg.get(k, 0) for k in ("decisiones_coincidentes", "serie_distinta", "numero_distinto", "solo_piloto_resuelve",
                                        "solo_importador_resuelve", "comparacion_no_posible"))
    assert agg["lecturas_propias"] == suma == len(codigos)
    assert agg["decisiones_coincidentes_sin_destino"] == 1 and agg["decisiones_coincidentes"] == 2


def _servicio():
    from zascarr.services import decision_interpretacion
    return decision_interpretacion


@pytest.mark.parametrize("clase", ["solo_piloto", "solo_importador", "serie_distinta", "numero_distinto", "coincidente"])
def test_el_resultado_diagnostico_no_influye_en_el_veredicto(clase):  # C25b
    servicio = _servicio()
    diagnosticos = {"solo_piloto": abstiene("x"), "solo_importador": directo(2, 9), "serie_distinta": directo(3, 1),
                    "numero_distinto": directo(1, 2), "coincidente": directo(1, 1)}
    llamadas = []

    async def decide(triage, *, extractor, **_kw):
        llamadas.append(extractor(triage.path.name))
        return directo(1, 1) if len(llamadas) == 1 else diagnosticos[clase]

    r = asyncio.run(servicio.decidir_archivo(FakeDb(), SimpleNamespace(decide=decide), Path(CARPETA) / "Serie Alfa #5.cbz", PROPIA, PARSED))
    assert r.decision == directo(1, 1)  # el principal, intacto
    vs = itp.evaluar(["Serie Alfa #5.cbz"], carpeta=CARPETA, decidir=lambda _n, _i: r.decision, publisher_de=sin_publisher)
    assert vs[0].veredicto is itp.V.CANDIDATA and vs[0].destino == (uid(1), uid(1))


def test_sin_lectura_propia_no_hay_consulta_diagnostica():  # C25c
    servicio = _servicio()
    llamadas = []

    async def decide(triage, *, extractor, **_kw):
        llamadas.append(1)
        return directo()

    matcher = SimpleNamespace(decide=decide)
    igual = numerada("Titulo", "5")
    asyncio.run(servicio.decidir_archivo(FakeDb(), matcher, Path(CARPETA) / "Titulo #5.cbz", igual, PARSED))
    assert len(llamadas) == 1
    asyncio.run(servicio.decidir_archivo(FakeDb(), matcher, Path(CARPETA) / "Titulo #5.cbz", PROPIA, PARSED))
    assert len(llamadas) == 3


def test_diagnostico_fallido_cuenta_comparacion_no_posible_sin_afectar_al_veredicto():  # C25d
    servicio = _servicio()
    n = []

    async def decide(triage, *, extractor, **_kw):
        n.append(1)
        if len(n) == 2:
            raise RuntimeError("fallo del diagnóstico")
        return directo()

    r = asyncio.run(servicio.decidir_archivo(FakeDb(), SimpleNamespace(decide=decide), Path(CARPETA) / "Titulo #5.cbz", PROPIA, PARSED))
    assert r.decision == directo() and r.coincidencia == "comparacion_no_posible"


def test_consola_de_lecturas_propias_texto_exacto(monkeypatch, tmp_path, capsys):  # C25e
    forzar_lectura_propia(monkeypatch)
    correr(monkeypatch, tmp_path, [(CARPETA, "Serie Alfa #1.cbz")], por_numero())
    assert "se han leído de una forma distinta" not in capsys.readouterr().out
    correr(monkeypatch, tmp_path, [(CARPETA, "Titulo 3 4.cbz")], por_numero())
    lineas = capsys.readouterr().out.splitlines()
    i = lineas.index("1 nombres se han leído de una forma distinta a la que usa la importación.")
    assert lineas[i + 1] == "  1 llevan a la misma serie, pero a otro número."
    assert not any(ln.endswith("dan el mismo resultado con las dos formas.") for ln in lineas)  # solo si > 0


# ── C28: candidata sin número ────────────────────────────────────────────────────────────────────

def test_candidata_sin_numero_no_dice_que_se_puede_organizar_y_conserva_su_destino(monkeypatch, tmp_path, capsys):  # C28
    vs = itp.evaluar(["Serie Alfa #4.cbz"], carpeta=CARPETA, decidir=lambda _n, _i: directo(1, None), publisher_de=sin_publisher)
    v = vs[0]
    assert v.veredicto is itp.V.CANDIDATA and v.destino == (uid(1), None) and v.sin_numero_en_catalogo is True
    assert itp.texto_de(v) == TEXTO_CAND
    agg = itp.informe_agregado(vs)
    assert agg["candidata"] == 1 and agg["candidata_sin_numero_en_catalogo"] == 1
    correr(monkeypatch, tmp_path, [(CARPETA, "Serie Alfa #4.cbz")], lambda *_a: directo(1, None))
    salida = capsys.readouterr().out
    assert TEXTO_CAND in salida and "Se puede organizar" not in salida


# ── C29–C32: errores técnicos ────────────────────────────────────────────────────────────────────

def _args(tmp_path, filas):
    banco = tmp_path / "banco.json"
    banco.write_text(json.dumps([{"carpeta": c, "nombre": n} for c, n in filas]), encoding="utf-8")
    return cli.construir_parser().parse_args(["--banco", str(banco)])


def _falla_en(numero: str, excepcion):
    def decide(triage, extractor, _kw):
        if extractor(triage.path.name)[1] == numero:
            raise excepcion
        return directo(1, int(extractor(triage.path.name)[1]))
    return decide


def test_excepcion_de_decide_es_error_evaluacion_y_no_abstencion(monkeypatch, tmp_path, capsys):  # C29
    filas = [(CARPETA, f"Serie Alfa #{k}.cbz") for k in (1, 2, 3)]
    instalar(monkeypatch, FakeDb(), _falla_en("2", ValueError("ruta secreta /mnt/x/Serie Alfa #2.cbz")))
    m = asyncio.run(cli.medir(_args(tmp_path, filas)))
    assert m.agg["error_evaluacion"] == 1 and m.agg.get("abstencion", 0) == 0 and m.agg.get("abstencion_sin_clasificar", 0) == 0
    cli.imprimir(m)
    salida = capsys.readouterr().out
    assert TEXTO_ERROR in salida and "ruta secreta" not in salida and "Serie Alfa" not in salida


def test_error_recuperable_continua_con_savepoint_y_sale_con_cero(monkeypatch, tmp_path):  # C30
    filas = [(CARPETA, f"Serie Alfa #{k}.cbz") for k in (1, 2, 3)]
    db = FakeDb()
    instalar(monkeypatch, db, _falla_en("2", RuntimeError("fallo SQL simulado")))
    banco = tmp_path / "banco.json"
    banco.write_text(json.dumps([{"carpeta": c, "nombre": n} for c, n in filas]), encoding="utf-8")
    assert cli.main(["--banco", str(banco)]) == 0
    assert db.sentencias.count("SAVEPOINT") == 3 and "ROLLBACK TO SAVEPOINT" in db.sentencias
    m = asyncio.run(cli.medir(_args(tmp_path, filas)))
    assert m.agg["candidata"] == 2 and m.agg["error_evaluacion"] == 1 and not m.incompleta


@pytest.mark.parametrize("modo", ["conexion_invalidada", "rollback_del_savepoint"])
def test_conexion_perdida_marca_la_medicion_incompleta_y_sale_con_dos(monkeypatch, tmp_path, capsys, modo):  # C31
    from sqlalchemy.exc import DBAPIError
    filas = [("Uno", "Serie Alfa #1.cbz"), ("Uno", "Serie Alfa #2.cbz"), ("Dos", "Serie Alfa #1.cbz"),
             ("Dos", "Serie Alfa #2.cbz"), ("Dos", "Serie Alfa #3.cbz")]
    if modo == "conexion_invalidada":
        excepcion, db = DBAPIError("SELECT 1", {}, Exception("conexión cerrada"), connection_invalidated=True), FakeDb()
    else:
        excepcion, db = RuntimeError("fallo"), FakeDb(fallo_rollback_savepoint=True)
    instalar(monkeypatch, db, _falla_en("2", excepcion))
    m = asyncio.run(cli.medir(_args(tmp_path, filas)))
    # «Dos» (alfabética) queda sin completar... pero «Dos» < «Uno»: se alcanza antes; falla en su 2.º archivo.
    assert m.incompleta and m.agg["total"] == 0 and m.agg["sin_comprobar"] == 5
    cli.imprimir(m)
    assert ("La medición está INCOMPLETA: se perdió la conexión con el catálogo. Estas cifras no son definitivas."
            in capsys.readouterr().out)
    banco = tmp_path / "banco.json"
    assert cli.main(["--banco", str(banco)]) == 2


def test_el_informe_distingue_archivos_comprobados_de_fallos_tecnicos(monkeypatch, tmp_path, capsys):  # C32
    filas = [(CARPETA, f"Serie Alfa #{k}.cbz") for k in (1, 2, 3)]
    instalar(monkeypatch, FakeDb(), _falla_en("3", RuntimeError("x")))
    m = asyncio.run(cli.medir(_args(tmp_path, filas)))
    assert m.agg["total"] == 3 and m.agg["archivos_evaluados"] == 2
    cli.imprimir(m)
    assert "Se han comprobado 2 de 3 archivos." in capsys.readouterr().out


# ── C33, C36, C37 ────────────────────────────────────────────────────────────────────────────────

def test_el_piloto_fija_repeatable_read_y_read_only_como_primera_sentencia(monkeypatch, tmp_path):  # C33
    db, _, _ = correr(monkeypatch, tmp_path, [(CARPETA, "Serie Alfa #1.cbz")], por_numero())
    assert db.sentencias[0] == "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
    assert db.sentencias[-1] == "ROLLBACK"


def test_contraste_clasifica_cada_archivo_una_sola_vez_y_no_escribe(monkeypatch, tmp_path):  # C36
    carpeta = tmp_path / CARPETA
    carpeta.mkdir()
    for k in range(1, 9):
        (carpeta / f"Serie Alfa #{k}.cbz").write_bytes(b"")

    def ruta(k):
        return str(carpeta / f"Serie Alfa #{k}.cbz")

    archivos = {ruta(1): (uid(1), uid(1)), ruta(2): (uid(1), uid(1)), ruta(3): (uid(1), uid(1)), ruta(4): (uid(1), uid(1)),
                ruta(5): (None, None), ruta(6): (None, None), ruta(7): (None, None)}
    db = FakeDb(archivos=archivos)
    instalar(monkeypatch, db, por_numero(n2=directo(2, 2), n3=directo(1, 3), n4=abstiene("ningún candidato supera umbral"),
                                         n5=directo(1, 5), n6=directo(1, None), n7=abstiene("ningún candidato supera umbral"),
                                         n8=directo(1, 8)))
    m = asyncio.run(cli.medir(cli.construir_parser().parse_args(["--carpeta", str(carpeta), "--contrastar"])))
    c = m.contraste
    assert (c["vinculados_actuales"], c["pendientes_actuales"], c["sin_fila"]) == (4, 3, 1)
    assert (c["vinculado_reproduce"], c["vinculado_contradice_serie"], c["vinculado_contradice_numero"],
            c["vinculado_sin_resolver"]) == (1, 1, 1, 1)
    assert (c["pendiente_con_destino"], c["pendiente_serie_sin_numero"], c["pendiente_sin_destino"]) == (1, 1, 1)
    assert c["vinculados_actuales"] + c["pendientes_actuales"] + c["sin_fila"] == 8
    assert all(s.lower().startswith(("select", "set transaction", "rollback", "savepoint", "release", "rollback to"))
               for s in db.sentencias)
    assert "Serie" not in json.dumps({k: v for k, v in c.items()}) and all(isinstance(v, int) for v in c.values())


def test_contrastar_exige_carpeta():  # R13
    assert cli.construir_parser().parse_args(["--carpeta", "x", "--contrastar"]).contrastar is True
    with pytest.raises(SystemExit):
        cli.construir_parser().parse_args(["--banco", "x.json", "--contrastar"])


def test_cabecera_con_recuentos_del_catalogo(monkeypatch, tmp_path, capsys):  # C37
    correr(monkeypatch, tmp_path, [(CARPETA, "Serie Alfa #1.cbz")], por_numero(), db=FakeDb(conteos=(7, 123, 456)))
    salida = capsys.readouterr().out
    assert "Catálogo: 7 series, 123 números, 456 archivos." in salida and "Serie Alfa" not in salida
