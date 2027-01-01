"""BL-UX13: prueba estática de la lista cerrada de scripts (ADR 0033).

Especificación: docs/design/especificacion-BL-UX13.md. Es análisis de texto sobre ficheros del repositorio:
no arranca la app, no usa navegador ni base de datos.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from tests import _lista_scripts as ls

RAIZ = Path(__file__).resolve().parent.parent / "src" / "zascarr"
STATIC = RAIZ / "static"
PLANTILLAS = RAIZ / "web" / "templates"

README = (STATIC / "README.md").read_text(encoding="utf-8")
REGISTRO = ls.leer_registro(README)
ESTATICOS = sorted(p.name for p in STATIC.glob("*.js"))
SCRIPTS = {n: (STATIC / n).read_text(encoding="utf-8") for n in ESTATICOS if n != "lector.js"}
HTML = {p.name: p.read_text(encoding="utf-8") for p in PLANTILLAS.rglob("*.html")}


def _sin(infracciones: list[str]) -> None:
    assert infracciones == [], "\n".join(infracciones)


# ── R1. El registro es el de static/README.md ────────────────────────────────────────────


def test_el_registro_se_lee_de_readme_y_no_esta_vacio():
    assert REGISTRO, "static/README.md no tiene filas de scripts"
    assert all(n.endswith(".js") and "/" not in n for n in REGISTRO)
    assert "lector.js" not in REGISTRO


def test_el_lector_de_filas_ignora_lo_que_no_es_una_fila_de_script():
    tabla = "| Fichero | x |\n|---|---|\n| `a.js` | 1 |\nTexto con `b.js` suelto\n| otra | `c.js` |\n"
    assert ls.leer_registro(tabla) == ["a.js"]


# ── R2. La lista cerrada ─────────────────────────────────────────────────────────────────


def test_los_scripts_de_static_son_exactamente_los_registrados():
    _sin(ls.infracciones_de_lista(set(ESTATICOS), REGISTRO))


def test_un_js_sin_fila_o_una_fila_sin_fichero_fallan_con_el_camino():
    sobra = ls.infracciones_de_lista({"lector.js", "a.js", "nuevo.js"}, ["a.js"])
    assert len(sobra) == 1 and "nuevo.js" in sobra[0]
    assert "ADR 0033" in sobra[0] and "static/README.md" in sobra[0]
    falta = ls.infracciones_de_lista({"lector.js"}, ["fantasma.js"])
    assert len(falta) == 1 and "fantasma.js" in falta[0] and "static/README.md" in falta[0]


def test_no_hay_scripts_propios_fuera_de_static_ni_en_subcarpetas_salvo_vendor():
    fuera = [str(p.relative_to(RAIZ)) for p in STATIC.rglob("*.js")
             if p.parent != STATIC and "vendor" not in p.relative_to(STATIC).parts]
    assert fuera == []
    assert ls.infracciones_de_lista({"lector.js", "sub/otro.js"}, [])  # un .js en subcarpeta se señala


# ── R3. Reglas de cada script ────────────────────────────────────────────────────────────


@pytest.mark.parametrize("trozo", ["fetch('/x')", "new XMLHttpRequest()", "new WebSocket(u)", "new EventSource(u)",
                                   "navigator.sendBeacon(u)", "importScripts(u)", "import('./x.js')"])
def test_la_red_se_detecta(trozo):
    malas = ls.infracciones_de_script("x.js", f"const a = 1;\n{trozo};\n")
    assert any("red" in m for m in malas) and all("ADR 0033" in m for m in malas)


def test_ningun_script_de_la_lista_usa_red():
    _sin([m for n, t in SCRIPTS.items() for m in ls.infracciones_de_script(n, t) if "red" in m])


@pytest.mark.parametrize("trozo", ["eval('1')", "new Function('return 1')"])
def test_la_evaluacion_se_detecta(trozo):
    assert any("evalúa" in m for m in ls.infracciones_de_script("x.js", trozo + ";"))


def test_ningun_script_de_la_lista_evalua_codigo():
    _sin([m for n, t in SCRIPTS.items() for m in ls.infracciones_de_script(n, t) if "evalúa" in m])


def test_el_tope_de_150_lineas_se_detecta_en_151_y_no_en_150():
    assert not any("líneas" in m for m in ls.infracciones_de_script("x.js", "a;\n" * 150))
    assert any("líneas" in m for m in ls.infracciones_de_script("x.js", "a;\n" * 151))


def test_ningun_script_de_la_lista_pasa_de_150_lineas():
    _sin([m for n, t in SCRIPTS.items() for m in ls.infracciones_de_script(n, t) if "líneas" in m])


def test_el_almacenamiento_se_detecta_fuera_de_tema_y_sus_claves_se_cuentan():
    for trozo in ("localStorage.getItem('a')", "sessionStorage.x", "indexedDB.open('a')", "document.cookie = 'a'"):
        assert any("almacenamiento" in m for m in ls.infracciones_de_script("otro.js", trozo + ";"))
    assert not ls.infracciones_de_script("tema.js", 'const clave = "zascarr-tema"; localStorage.getItem(clave);')
    dos = ls.infracciones_de_script("tema.js", 'const a = "zascarr-tema", b = "zascarr-otra"; localStorage.x;')
    assert any("clave" in m for m in dos)


def test_solo_tema_js_usa_almacenamiento_y_con_una_sola_clave():
    _sin([m for n, t in SCRIPTS.items() for m in ls.infracciones_de_script(n, t)
          if "almacenamiento" in m or "clave" in m])
    assert "localStorage" in SCRIPTS["tema.js"]


def test_los_comentarios_no_cuentan_como_infraccion():
    texto = "// no usa fetch( ni eval(\n/* localStorage y\n new Function */\nconst u = 'http://x'; // eval(\n"
    assert ls.infracciones_de_script("otro.js", texto) == []


# ── R4. Cómo se cargan ───────────────────────────────────────────────────────────────────


def test_las_plantillas_solo_cargan_scripts_registrados():
    _sin(ls.infracciones_de_carga(HTML, REGISTRO))
    malas = ls.infracciones_de_carga({"p.html": '<script src="/static/raro.js" defer></script>'}, REGISTRO)
    assert any("raro.js" in m and "static/README.md" in m for m in malas)


def test_los_scripts_de_la_lista_van_con_defer_salvo_tema():
    sin_defer = ls.infracciones_de_carga({"p.html": '<script src="/static/visor-portada.js"></script>'}, ["visor-portada.js"])
    assert any("defer" in m for m in sin_defer)
    con_defer_tema = ls.infracciones_de_carga({"base.html": '<script src="/static/tema.js" defer></script>'}, ["tema.js"])
    assert any("tema.js" in m and "defer" in m for m in con_defer_tema)
    assert not [m for m in ls.infracciones_de_carga(HTML, REGISTRO) if "defer" in m]


def test_tema_js_solo_se_carga_en_base_y_el_atajo_solo_en_biblioteca():
    mal = ls.infracciones_de_carga({"otra.html": '<script src="/static/tema.js"></script>',
                                    "x.html": '<script src="/static/biblioteca-atajo.js" defer></script>'},
                                   ["tema.js", "biblioteca-atajo.js"])
    assert any("tema.js" in m and "base.html" in m for m in mal)
    assert any("biblioteca-atajo.js" in m and "biblioteca.html" in m for m in mal)


def test_todo_script_registrado_se_carga_desde_alguna_plantilla():
    assert not [m for m in ls.infracciones_de_carga(HTML, REGISTRO) if "ninguna plantilla" in m]
    huerfano = ls.infracciones_de_carga({"p.html": "<p>nada</p>"}, ["solo.js"])
    assert any("solo.js" in m and "ninguna plantilla" in m for m in huerfano)


# ── R5. Scripts en línea ─────────────────────────────────────────────────────────────────


def test_solo_hay_dos_scripts_en_linea_y_ambos_en_estado():
    assert ls.scripts_en_linea(HTML) == {"estado.html": 2}
    otro = {"estado.html": "<script>a</script><script>b</script>", "c.html": "<script>x</script>"}
    assert any("c.html" in m for m in ls.infracciones_de_carga(otro, []))
    tres = {"estado.html": "<script>a</script><script>b</script><script>c</script>"}
    assert any("estado.html" in m for m in ls.infracciones_de_carga(tres, []))
    assert not [m for m in ls.infracciones_de_carga(HTML, REGISTRO) if "en línea" in m]


# ── R6. Mensajes de fallo ────────────────────────────────────────────────────────────────


def test_los_mensajes_de_fallo_nombran_la_regla_y_el_camino():
    mensajes = [*ls.infracciones_de_lista({"lector.js", "nuevo.js"}, []),
                *ls.infracciones_de_script("x.js", "fetch(1); eval(1); localStorage.a;" + "\n" * 200),
                *ls.infracciones_de_carga({"p.html": '<script src="/static/raro.js"></script>'}, [])]
    assert len(mensajes) >= 5
    assert all("ADR 0033" in m for m in mensajes)
    assert any("static/README.md" in m for m in mensajes)
