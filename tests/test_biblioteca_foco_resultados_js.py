"""U41: al buscar con Intro, el foco pasa a los resultados; con ratón o filtros, no."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).resolve().parents[1] / "src" / "zascarr" / "static" / "biblioteca-filtros.js"

HARNESS = r'''
const fs = require("fs");
const vm = require("vm");
const js = fs.readFileSync(process.argv[2], "utf8");
const escuchas = {};
const focos = [];
const desplazamientos = [];
let top = 900;
const rejilla = {
  getBoundingClientRect: () => ({ top }),
  scrollIntoView: (o) => desplazamientos.push(o),
  focus: (o) => focos.push(o || {}),
  setAttribute() {}, removeAttribute() {}, dataset: {},
};
const formulario = { addEventListener: (t, f) => { escuchas["form:" + t] = f; } };
const elementos = { filtros: formulario, rejilla };
const documento = {
  getElementById: (id) => elementos[id] || null,
  querySelector: (s) => (s === "#rejilla" ? rejilla : null),
  addEventListener: (t, f) => { escuchas[t] = f; },
  body: { addEventListener() {} },
  documentElement: { clientHeight: 640 },
};
const window = { htmx: { ajax() {} }, innerHeight: 640, addEventListener() {},
                 matchMedia: () => ({ matches: false }) };
vm.runInContext(js, vm.createContext({ document: documento, console, Element: class {}, window }));
const ctx = { target: rejilla, request: { action: "/ui/biblioteca/resultados" },
              response: { status: 200 } };
const salida = {};

// 1. Intro en la búsqueda: se desplaza y se enfoca la rejilla.
escuchas["form:keydown"]?.({ key: "Enter", target: { id: "f-q" } });
escuchas["form:submit"]({});
escuchas["htmx:after:swap"]({ detail: { ctx } });
salida.introEnfoca = focos.length === 1;
salida.introDesplaza = desplazamientos.length === 1;
escuchas["htmx:finally:request"]({ detail: { ctx } });

// 2. Botón Buscar: solo se desplaza, no se mueve el foco.
focos.length = 0; desplazamientos.length = 0;
escuchas["form:submit"]({});
escuchas["htmx:after:swap"]({ detail: { ctx } });
salida.botonNoEnfoca = focos.length === 0;
salida.botonDesplaza = desplazamientos.length === 1;
escuchas["htmx:finally:request"]({ detail: { ctx } });

// 3. Cambio de filtro u orden: ni desplaza ni enfoca.
escuchas["htmx:after:swap"]({ detail: { ctx } });
salida.filtroNoEnfoca = focos.length === 0 && desplazamientos.length === 1;

// 4. Búsqueda fallida/cancelada: la marca de Intro no se queda para el siguiente intercambio.
focos.length = 0; desplazamientos.length = 0;
escuchas["form:keydown"]?.({ key: "Enter", target: { id: "f-q" } });
escuchas["form:submit"]({});
escuchas["htmx:finally:request"]({ detail: { ctx } });
escuchas["htmx:after:swap"]({ detail: { ctx } });
salida.falloNoEnfoca = focos.length === 0;

console.log(JSON.stringify(salida));
'''


@pytest.mark.skipif(shutil.which("node") is None, reason="requiere Node para ejecutar el JS")
def test_buscar_con_intro_enfoca_los_resultados(tmp_path):
    harness = tmp_path / "harness.js"
    harness.write_text(HARNESS, encoding="utf-8")
    r = subprocess.run(["node", str(harness), str(JS)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    salida = json.loads(r.stdout.strip().splitlines()[-1])
    assert salida == {
        "introEnfoca": True,
        "introDesplaza": True,
        "botonNoEnfoca": True,
        "botonDesplaza": True,
        "filtroNoEnfoca": True,
        "falloNoEnfoca": True,
    }
