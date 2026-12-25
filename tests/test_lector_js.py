# ruff: noqa: E501
"""Pruebas de comportamiento del JS del lector (BL-LEC2), con un DOM mínimo en Node."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
JS = RAIZ / "src" / "zascarr" / "static" / "lector.js"

HARNESS = r'''
const fs = require("fs");
const vm = require("vm");
const js = fs.readFileSync(process.argv[2], "utf8");
function E(id) {
  this.id = id; this.dataset = {}; this.attrs = {}; this.listeners = {};
  this.hidden = false; this.disabled = false; this.complete = true;
  this.naturalWidth = 800; this.naturalHeight = 1200; this.writes = 0; this._text = "";
  this._src = null; this.style = {}; this.clientWidth = 1000; this.clientHeight = 800;
}
Object.defineProperty(E.prototype, "textContent", {
  get() { return this._text; }, set(value) { this._text = value; this.writes += 1; },
});
E.prototype.contains = function (other) { return other === this || other?.parent === this; };
E.prototype.closest = function () { return this.interactivo ? this : null; };
E.prototype.querySelector = function () { return this.control; };
E.prototype.addEventListener = function (t, f) { (this.listeners[t] ||= []).push(f); };
E.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
E.prototype.getAttribute = function (k) {
  return k === "src" ? this._src : (this.attrs[k] ?? null);
};
E.prototype.removeAttribute = function (k) {
  if (k === "src") this._src = null; else delete this.attrs[k];
};
function run(conPantalla, opciones = {}) {
  const els = {};
  const root = new E("root");
  root.dataset = { total: "8", pagina: "1", sentido: "ltr",
    paginaUrl: "/p/", progresoUrl: "/prog", sentidoUrl: "/sent",
    volver: "/volver" };
  const modos = ["ancho", "pantalla", "doble"].map((m) => {
    const b = new E(m); b.dataset.modo = m; return b;
  });
  els["lector-pantalla-completa"] = new E("lector-pantalla-completa");
  els["lector-pantalla-completa"].hidden = true;
  const doc = {
    querySelector: (sel) => (sel === "[data-lector]" ? root : null),
    // Como el DOM real: la raíz también lleva data-modo, así que «[data-modo]» a secas la incluye.
    querySelectorAll: (sel) => (sel === "button[data-modo]" ? modos
      : sel === "[data-modo]" ? [root, ...modos] : []),
    getElementById: (id) => (els[id] ||= new E(id)),
    addEventListener: (t, f) => { (doc.listeners[t] ||= []).push(f); },
    listeners: {}, documentElement: new E("html"), fullscreenElement: null, body: new E("body"),
  };
  const get = doc.getElementById;
  const menu = get("lector-menu");
  const menuButton = get("lector-menu-boton");
  menu.hidden = true;
  menu.parent = get("lector-barra");
  menuButton.parent = get("lector-barra");
  menuButton.focus = () => { doc.activeElement = menuButton; };
  if (conPantalla) {
    doc.documentElement.requestFullscreen = () => {
      doc.fullscreenElement = doc.documentElement; return Promise.resolve();
    };
    doc.exitFullscreen = () => {
      doc.fullscreenElement = null; return Promise.resolve();
    };
  }
  const sandbox = {
    document: doc,
    window: { localStorage: { getItem: () => null, setItem: () => {} },
              sessionStorage: opciones.sessionStorage
                || { getItem: () => null, setItem: () => {} },
              matchMedia: opciones.tactil
                ? () => ({ matches: true }) : () => ({ matches: false }),
              location: { assign: () => {} } },
    URLSearchParams, fetch: () => Promise.resolve({ ok: true }),
    HTMLInputElement: function () {}, HTMLTextAreaElement: function () {}, console,
  };
  vm.createContext(sandbox);
  vm.runInContext(js, sandbox);
  const fire = (el, tipo, ev = {}) => (el.listeners[tipo] || []).forEach((f) => f(ev));
  return { root, els, modos, doc, fire };
}
const con = run(true);
const sin = run(false);
const salida = {
  fullscreenConApi: con.els["lector-pantalla-completa"].hidden === false,
  fullscreenSinApi: sin.els["lector-pantalla-completa"].hidden === true,
  fullscreenOcultaBarra: (() => {
    con.els["lector-menu"].hidden = false;
    con.fire(con.els["lector-pantalla-completa"], "click");
    (con.doc.listeners.fullscreenchange || []).forEach((f) => f({}));
    const oculta = con.root.dataset.chrome === "oculto" &&
      con.els["lector-menu"].hidden === true;
    con.doc.fullscreenElement = null;
    (con.doc.listeners.fullscreenchange || []).forEach((f) => f({}));
    return oculta && con.root.dataset.chrome === "";
  })(),
  // BL-LECUX7 (D-1): la portada va sola; la pareja se comprueba en la página 2.
  dobleActiva: (() => {
    con.fire(con.modos[2], "click");
    const tecla = { key: "ArrowRight", target: con.els["lector-lienzo"], preventDefault: () => {} };
    con.doc.listeners.keydown.forEach((f) => f(tecla));
    return con.root.dataset.modo === "doble" && con.els["lector-pagina-b"].hidden === false;
  })(),
  avanzaConFlecha: (() => {
    const tecla = { key: "ArrowRight", target: con.els["lector-lienzo"], preventDefault: () => {} };
    con.doc.listeners.keydown.forEach((f) => f(tecla));
    return con.root.dataset.pagina !== "1";
  })(),
  fSinApiNoRompe: (() => {
    try {
      const tecla = { key: "f", target: sin.els["lector-lienzo"], preventDefault: () => {} };
      sin.doc.listeners.keydown.forEach((f) => f(tecla));
      return true;
    } catch (_) { return false; }
  })(),
  hAlternaChrome: (() => {
    const tecla = { key: "h", target: con.els["lector-lienzo"], preventDefault: () => {} };
    con.doc.listeners.keydown.forEach((f) => f(tecla));
    const oculto = con.root.dataset.chrome === "oculto";
    con.doc.listeners.keydown.forEach((f) => f(tecla));
    return oculto && con.root.dataset.chrome === "";
  })(),
};
const teclado = run(true);
const get = teclado.doc.getElementById;
let interceptada = false;
const tecla = (key, target) => {
  interceptada = false;
  teclado.fire(teclado.doc, "keydown", {
    key, target, preventDefault: () => { interceptada = true; },
  });
  return interceptada;
};
salida.espacioNativo = !tecla(" ", get("lector-menu-boton")) && teclado.root.dataset.pagina === "1";
salida.atajoFuera = !tecla("f", get("lector-menu-boton")) && !teclado.doc.fullscreenElement;
salida.limiteConFoco = get("lector-anterior").getAttribute("aria-disabled") === "true"
  && !get("lector-anterior").disabled;
teclado.fire(get("lector-menu-boton"), "click");
const input = {parent: get("lector-menu"), tagName: "INPUT"};
teclado.doc.activeElement = input;
salida.escapeDesdeOpciones = tecla("Escape", input) && get("lector-menu").hidden
  && teclado.doc.activeElement === get("lector-menu-boton");
teclado.fire(get("lector-menu-boton"), "click");
teclado.fire(teclado.doc, "focusout", {target: input, relatedTarget: get("lector-lienzo")});
salida.tabFueraCierra = get("lector-menu").hidden;
// #1118: el cierre propio del panel devuelve el foco al disparador y no toca página ni modo.
teclado.fire(get("lector-menu-boton"), "click");
const paginaAntes = teclado.root.dataset.pagina, modoAntes = teclado.root.dataset.modo;
teclado.doc.activeElement = get("lector-menu-cerrar");
teclado.fire(get("lector-menu-cerrar"), "click");
salida.cerrarDelPanel = get("lector-menu").hidden && teclado.doc.activeElement === get("lector-menu-boton")
  && get("lector-menu-boton").attrs["aria-expanded"] === "false"
  && teclado.root.dataset.pagina === paginaAntes && teclado.root.dataset.modo === modoAntes;
// La raíz no es un botón de modo: ni escucha clics (cerraba Opciones al abrirla) ni recibe aria-pressed.
salida.raizNoEsBotonDeModo = !(teclado.root.listeners.click || []).length
  && teclado.root.attrs["aria-pressed"] === undefined;
// #1119 (WCAG 2.1.4): + − 0 solo actúan con el foco en la zona de lectura, no con el foco en el
// cuerpo ni en otro control; con el foco en ella siguen funcionando.
const zoomTexto = () => get("lector-zoom-valor").textContent;
const pulsarZoom = (key, target) => teclado.fire(teclado.doc, "keydown", { key, target, preventDefault: () => {} });
const zoom0 = zoomTexto();
pulsarZoom("=", teclado.doc.body);
pulsarZoom("-", get("lector-brillo"));
pulsarZoom("0", teclado.doc.body);
salida.zoomSinFocoNoActua = zoomTexto() === zoom0;
pulsarZoom("=", get("lector-lienzo"));
salida.zoomConFocoActua = zoomTexto() !== zoom0;
pulsarZoom("0", get("lector-lienzo"));
const contador = get("lector-contador");
const escrituras = contador.writes;
teclado.fire(get("lector-pagina"), "load");
teclado.fire(teclado.modos[1], "click");
salida.contadorSinDuplicados = escrituras === 1 && contador.writes === escrituras;
const acciones = get("fin-acciones");
get("fin").hidden = false;
teclado.doc.activeElement = {parent: acciones};
teclado.fire(teclado.doc, "htmx:before:swap", {detail: {tasks: [{target: acciones}]}});
teclado.doc.activeElement = teclado.doc.body;
acciones.control = new E("deshacer");
acciones.control.dataset.lectorLeido = "true";
acciones.control.focus = () => { teclado.doc.activeElement = acciones.control; };
teclado.fire(acciones, "htmx:after:swap", {target: acciones});
salida.focoYAnuncioTrasGuardar = teclado.doc.activeElement === acciones.control &&
  get("lector-resultado").textContent === "Guardado: Leído.";
const tactil = run(true);
const lienzoTactil = tactil.els['lector-lienzo'];
lienzoTactil.getBoundingClientRect = () => ({left: 0, width: 1000});
tactil.root.dataset.chrome = 'oculto';
const tocar = (x, finX = x) => {
  tactil.fire(tactil.doc, 'pointerdown', {pointerType: 'touch', target: lienzoTactil});
  tactil.fire(lienzoTactil, 'touchstart', {target: lienzoTactil, touches: [{clientX: x, clientY: 100}]});
  tactil.fire(lienzoTactil, 'touchend', {target: lienzoTactil, touches: [], changedTouches: [{clientX: finX, clientY: 100}], preventDefault: () => {}});
};
tocar(850);
salida.toqueAvanzaSinBarras = tactil.root.dataset.pagina === '2' && tactil.root.dataset.chrome === 'oculto';
tocar(150);
salida.toqueRetrocedeSinBarras = tactil.root.dataset.pagina === '1' && tactil.root.dataset.chrome === 'oculto';
tocar(800, 200);
salida.deslizarSinBarras = tactil.root.dataset.pagina === '2' && tactil.root.dataset.chrome === 'oculto';
tocar(500);
salida.centroMuestra = tactil.root.dataset.chrome === '';
tocar(500);
salida.centroOculta = tactil.root.dataset.chrome === 'oculto';
const botonFin = new E('fin-boton'); botonFin.interactivo = true;
let cancelado = false;
tactil.fire(lienzoTactil, 'touchstart', {target: botonFin, touches: [{clientX: 850, clientY: 100}]});
tactil.fire(lienzoTactil, 'touchend', {target: botonFin, touches: [], changedTouches: [{clientX: 850, clientY: 100}], preventDefault: () => { cancelado = true; }});
salida.controlesTactilesNativos = !cancelado && tactil.root.dataset.pagina === '2';
tactil.fire(lienzoTactil, 'click', {target: lienzoTactil, button: 0, clientX: 500});
salida.clicCentralMuestra = tactil.root.dataset.chrome === '';
const escritorio = run(true);
escritorio.root.dataset.chrome = 'oculto';
escritorio.fire(escritorio.doc, 'mousemove', {pointerType: 'mouse', target: escritorio.els['lector-lienzo']});
escritorio.fire(escritorio.doc, 'keydown', {key: 'ArrowRight', target: escritorio.els['lector-lienzo'], preventDefault: () => {}});
salida.ratonYTeclaSinBarras = escritorio.root.dataset.pagina === '2' && escritorio.root.dataset.chrome === 'oculto';
const paginaBarra = teclado.root.dataset.pagina;
salida.flechaEnBarra = tecla("ArrowRight", get("lector-menu-boton"))
  && teclado.root.dataset.pagina !== paginaBarra;
const paginaInput = teclado.root.dataset.pagina;
const brillo = get("lector-brillo");
brillo.interactivo = true; brillo.parent = get("lector-barra");
salida.inputEnBarraNoAvanza = !tecla("ArrowRight", brillo)
  && teclado.root.dataset.pagina === paginaInput;
// U27: la pista de avance se muestra en tactil una vez por sesion y no tapa la pagina.
const almacenAvance = (() => {
  const datos = {};
  return { getItem: (k) => (k in datos ? datos[k] : null),
           setItem: (k, v) => { datos[k] = String(v); } };
})();
const primeraAyuda = run(true, { tactil: true, sessionStorage: almacenAvance });
const ayuda = primeraAyuda.els["lector-ayuda-avance"];
salida.ayudaTactilVisible = ayuda && ayuda.hidden === false;
primeraAyuda.fire(primeraAyuda.root, "pointerdown", {});
salida.ayudaTactilSeOculta = ayuda && ayuda.hidden === true;
const segundaAyuda = run(true, { tactil: true, sessionStorage: almacenAvance });
salida.ayudaTactilNoSeRepite = segundaAyuda.els["lector-ayuda-avance"].hidden === true;
const ayudaEscritorio = run(true, { tactil: false });
salida.ayudaEscritorioOculta = ayudaEscritorio.els["lector-ayuda-avance"].hidden === true;
process.stdout.write(JSON.stringify(salida));
'''


@pytest.mark.skipif(shutil.which("node") is None, reason="requiere Node para ejecutar el JS")
def test_lector_js_fullscreen_doble_y_teclado(tmp_path):
    harness = tmp_path / "harness.js"
    harness.write_text(HARNESS, encoding="utf-8")
    r = subprocess.run(["node", str(harness), str(JS)], capture_output=True, text=True,
                       timeout=30, check=True)
    datos = json.loads(r.stdout)
    assert datos == {
        "fullscreenConApi": True, "fullscreenSinApi": True,
        "fullscreenOcultaBarra": True,
        "dobleActiva": True, "avanzaConFlecha": True, "fSinApiNoRompe": True,
        "hAlternaChrome": True, "espacioNativo": True, "atajoFuera": True,
        "limiteConFoco": True, "escapeDesdeOpciones": True, "tabFueraCierra": True,
        "cerrarDelPanel": True, "raizNoEsBotonDeModo": True,
        "zoomSinFocoNoActua": True, "zoomConFocoActua": True,
        "contadorSinDuplicados": True, "focoYAnuncioTrasGuardar": True,
        "toqueAvanzaSinBarras": True, "toqueRetrocedeSinBarras": True,
        "deslizarSinBarras": True, "ratonYTeclaSinBarras": True,
        "centroMuestra": True, "centroOculta": True,
        "controlesTactilesNativos": True, "clicCentralMuestra": True,
        "flechaEnBarra": True, "inputEnBarraNoAvanza": True,
        "ayudaTactilVisible": True, "ayudaTactilSeOculta": True,
        "ayudaTactilNoSeRepite": True, "ayudaEscritorioOculta": True,
    }


HARNESS_ESTADO = r"""
const fs = require("fs");
const vm = require("vm");
const js = fs.readFileSync(process.argv[2], "utf8");
function E(id) {
  this.id = id; this.dataset = {}; this.attrs = {}; this.listeners = {};
  this.hidden = false; this.textContent = ""; this.value = "";
}
E.prototype.addEventListener = function (t, f) { (this.listeners[t] ||= []).push(f); };
E.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
const elementos = {};
const espera = { dataset: { estadoUrl: "/estado" } };
if (process.env.ERROR_INICIAL) espera.dataset.errorInicial = "";
let recargas = 0;
let consultas = 0;
const respuestas = JSON.parse(process.env.RESPUESTAS || '["preparando"]');
const timers = new Map();
let timerId = 0;
const sandbox = {
  document: {
    querySelector: (sel) => (sel === "[data-estado-url]" ? espera : null),
    getElementById: (id) => (elementos[id] ||= new E(id)),
    addEventListener: () => {},
  },
  window: { location: { reload: () => { recargas += 1; } },
            localStorage: { getItem: () => null, setItem: () => {} } },
  URLSearchParams,
  fetch: () => {
    const estado = respuestas[Math.min(consultas, respuestas.length - 1)];
    consultas += 1;
    return Promise.resolve({ json: () => Promise.resolve({ estado, motivo: "RAR cifrado" }) });
  },
  setTimeout: (fn) => { timers.set(++timerId, fn); return timerId; },
  clearTimeout: (id) => timers.delete(id),
  HTMLInputElement: function () {}, HTMLTextAreaElement: function () {}, console,
};
vm.createContext(sandbox);
vm.runInContext(js, sandbox);
const flush = () => new Promise((r) => setTimeout(r, 20));
(async () => {
  await flush();
  const inicial = { recargas, consultas, timers: timers.size };
  if (process.env.REINTENTO_TEMPRANO || process.env.ERROR_INICIAL) {
    elementos["lector-reintentar"].listeners.click.forEach((f) => f({}));
    await flush();
    process.stdout.write(JSON.stringify({ inicial, pendientes: timers.size, consultas, recargas }));
    return;
  }
  if (timers.size) {
    const [id, siguiente] = timers.entries().next().value;
    timers.delete(id);
    siguiente();
    await flush();
  }
  const trasError = {
    recargas, consultas, timers: timers.size,
    error: (elementos["lector-error"] || {}).textContent || "",
    errorVisible: !(elementos["lector-error"] || {}).hidden,
  };
  const boton = elementos["lector-reintentar"];
  if (boton && boton.listeners.click) boton.listeners.click.forEach((f) => f({}));
  await flush();
  const trasReintentar = { recargas, consultas, errorVisible: !(elementos["lector-error"] || {}).hidden };
  process.stdout.write(JSON.stringify({ inicial, trasError, trasReintentar }));
})();
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="requiere Node para ejecutar el JS")
def test_el_sondeo_de_preparando_se_detiene_y_reintenta(tmp_path):
    harness = tmp_path / "estado.js"
    harness.write_text(HARNESS_ESTADO, encoding="utf-8")
    entorno = {**__import__("os").environ, "RESPUESTAS": '["preparando", "error", "error"]'}
    r = subprocess.run(["node", str(harness), str(JS)], capture_output=True, text=True,
                       timeout=30, check=True, env=entorno)
    datos = json.loads(r.stdout)
    assert datos["inicial"]["consultas"] == 1
    assert datos["inicial"]["timers"] == 1
    assert datos["trasError"]["recargas"] == 0
    assert datos["trasError"]["error"] == "RAR cifrado"
    assert datos["trasError"]["errorVisible"] is True
    assert datos["trasError"]["timers"] == 0
    # BL-LEC8, D3 (CA5): «Reintentar» recarga la página (relanza la preparación); no vuelve a consultar.
    assert datos["trasReintentar"]["consultas"] == 2
    assert datos["trasReintentar"]["recargas"] == 1


@pytest.mark.skipif(shutil.which("node") is None, reason="requiere Node para ejecutar el JS")
def test_el_preparando_carga_una_vez_cuando_esta_listo(tmp_path):
    harness = tmp_path / "estado-listo.js"
    harness.write_text(HARNESS_ESTADO, encoding="utf-8")
    entorno = {**__import__("os").environ, "RESPUESTAS": '["listo"]'}
    r = subprocess.run(["node", str(harness), str(JS)], capture_output=True, text=True,
                       timeout=30, check=True, env=entorno)
    datos = json.loads(r.stdout)
    assert datos["inicial"]["recargas"] == 1
    assert datos["inicial"]["timers"] == 0


@pytest.mark.skipif(shutil.which("node") is None, reason="requiere Node para ejecutar el JS")
@pytest.mark.parametrize(("opcion", "previas"), [("REINTENTO_TEMPRANO", 1), ("ERROR_INICIAL", 0)])
def test_reintentar_recarga_la_pagina(tmp_path, monkeypatch, opcion, previas):
    """BL-LEC8, D3 y CA5: con el sondeo en marcha o tras el error inicial, «Reintentar» para el sondeo y recarga."""
    harness = tmp_path / "estado-reintento.js"
    harness.write_text(HARNESS_ESTADO, encoding="utf-8")
    monkeypatch.setenv(opcion, "1")
    r = subprocess.run(["node", str(harness), str(JS)], capture_output=True, text=True,
                       timeout=30, check=True)
    datos = json.loads(r.stdout)
    assert datos["inicial"]["consultas"] == previas
    assert datos["consultas"] == previas
    assert datos["pendientes"] == 0
    assert datos["recargas"] == 1


# ── BL-LEC8 (D1, D2): la espera dura lo que dice el servidor y se espacia ─────────────────────────────
HARNESS_ESPERA = r"""
const fs = require("fs");
const vm = require("vm");
const js = fs.readFileSync(process.argv[2], "utf8");
function E(id) { this.id = id; this.dataset = {}; this.listeners = {}; this.hidden = false; this.textContent = ""; }
E.prototype.addEventListener = function (t, f) { (this.listeners[t] ||= []).push(f); };
const elementos = {};
const espera = { dataset: { estadoUrl: "/estado" } };
if (process.env.ESPERA_S !== undefined) espera.dataset.esperaS = process.env.ESPERA_S;
const respuestas = JSON.parse(process.env.RESPUESTAS || '["preparando"]');
let consultas = 0, recargas = 0, timerId = 0;
const timers = new Map();
const esperas = [];
const sandbox = {
  document: {
    querySelector: (sel) => (sel === "[data-estado-url]" ? espera : null),
    getElementById: (id) => (elementos[id] ||= new E(id)),
    addEventListener: () => {},
  },
  window: { location: { reload: () => { recargas += 1; } } },
  fetch: () => {
    const estado = respuestas[Math.min(consultas, respuestas.length - 1)];
    consultas += 1;
    return Promise.resolve({ json: () => Promise.resolve({ estado, motivo: "" }) });
  },
  setTimeout: (fn, ms) => { esperas.push(ms); timers.set(++timerId, fn); return timerId; },
  clearTimeout: (id) => timers.delete(id),
  console,
};
vm.createContext(sandbox);
vm.runInContext(js, sandbox);
const flush = () => new Promise((r) => setImmediate(r));
(async () => {
  for (let i = 0; i < 5; i++) await flush();
  for (let vuelta = 0; vuelta < 1000 && timers.size; vuelta++) {
    const [id, siguiente] = timers.entries().next().value;
    timers.delete(id);
    siguiente();
    for (let i = 0; i < 5; i++) await flush();
  }
  process.stdout.write(JSON.stringify({
    consultas, recargas, esperas, pendientes: timers.size,
    aviso: (elementos["lector-preparando"] || {}).textContent || "",
  }));
})();
"""


def _espera(tmp_path, monkeypatch, respuestas, espera_s=None):
    harness = tmp_path / "espera.js"
    harness.write_text(HARNESS_ESPERA, encoding="utf-8")
    monkeypatch.setenv("RESPUESTAS", json.dumps(respuestas))
    if espera_s is None:
        monkeypatch.delenv("ESPERA_S", raising=False)
    else:
        monkeypatch.setenv("ESPERA_S", espera_s)
    r = subprocess.run(["node", str(harness), str(JS)], capture_output=True, text=True,
                       timeout=60, check=True)
    return json.loads(r.stdout)


@pytest.mark.skipif(shutil.which("node") is None, reason="requiere Node para ejecutar el JS")
def test_el_sondeo_sigue_mientras_el_servidor_prepara(tmp_path, monkeypatch):
    """CA1: 15 «preparando» y luego «listo» → 16 consultas y una recarga, sin pulsar nada."""
    datos = _espera(tmp_path, monkeypatch, ["preparando"] * 15 + ["listo"], espera_s="390")
    assert datos["consultas"] == 16
    assert datos["recargas"] == 1
    assert datos["pendientes"] == 0


@pytest.mark.skipif(shutil.which("node") is None, reason="requiere Node para ejecutar el JS")
def test_el_sondeo_espacia_las_consultas(tmp_path, monkeypatch):
    """CA2 (D2): 1,5 s y luego ×1,5 hasta un máximo de 5 s."""
    datos = _espera(tmp_path, monkeypatch, ["preparando"] * 6 + ["listo"], espera_s="390")
    assert datos["esperas"] == [1500, 2250, 3375, 5000, 5000, 5000]
    assert datos["recargas"] == 1


@pytest.mark.skipif(shutil.which("node") is None, reason="requiere Node para ejecutar el JS")
def test_el_sondeo_para_al_agotar_la_espera_del_servidor(tmp_path, monkeypatch):
    """CA3 (R5): con 10 s, programa 1500+2250+3375+5000 (= 12,1 s ≥ 10 s) y para tras la quinta consulta."""
    datos = _espera(tmp_path, monkeypatch, ["preparando"], espera_s="10")
    assert datos["esperas"] == [1500, 2250, 3375, 5000]
    assert datos["consultas"] == 5
    assert datos["pendientes"] == 0
    assert datos["recargas"] == 0
    assert datos["aviso"] == "El tebeo sigue preparándose; puedes reintentar cuando quieras."


@pytest.mark.skipif(shutil.which("node") is None, reason="requiere Node para ejecutar el JS")
@pytest.mark.parametrize("espera_s", [None, "", "abc", "0", "-5"])
def test_sin_espera_del_servidor_el_presupuesto_es_390_s(tmp_path, monkeypatch, espera_s):
    """CA4 (R2): sin `data-espera-s` (o sin un número positivo), el presupuesto es 390 s."""
    datos = _espera(tmp_path, monkeypatch, ["preparando"], espera_s=espera_s)
    total = sum(datos["esperas"])
    assert total >= 390_000 and total - datos["esperas"][-1] < 390_000
    assert datos["consultas"] == len(datos["esperas"]) + 1
    assert datos["pendientes"] == 0


HARNESS_IMAGEN = r'''
const fs = require("fs");
const vm = require("vm");
const js = fs.readFileSync(process.argv[2], "utf8");
function E(id) {
  this.id = id; this.dataset = {}; this.attrs = {}; this.listeners = {};
  this.hidden = false; this.disabled = false; this.complete = true;
  this.naturalWidth = 800; this.naturalHeight = 1200; this.textContent = "";
  this.value = "0"; this.checked = false; this.style = {}; this._src = null;
}
E.prototype.contains = function (other) { return other === this || other?.parent === this; };
E.prototype.addEventListener = function (t, f) { (this.listeners[t] ||= []).push(f); };
E.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
E.prototype.getAttribute = function (k) { return k === "src" ? this._src : (this.attrs[k] ?? null); };
E.prototype.removeAttribute = function (k) { if (k === "src") this._src = null; else delete this.attrs[k]; };
function run(conStorage) {
  const els = {};
  const root = new E("root");
  root.dataset = { total: "8", pagina: "1", sentido: "ltr", paginaUrl: "/p/",
    progresoUrl: "/prog", sentidoUrl: "/sent", volver: "/volver" };
  const store = new Map();
  const doc = {
    querySelector: (sel) => (sel === "[data-lector]" ? root : null),
    querySelectorAll: () => [],
    getElementById: (id) => (els[id] ||= new E(id)),
    addEventListener: () => {},
    documentElement: new E("html"),
    fullscreenElement: null,
  };
  const storage = {
    getItem: (k) => { if (!conStorage) throw new Error("sin storage"); return store.get(k) || null; },
    setItem: (k, v) => { if (!conStorage) throw new Error("sin storage"); store.set(k, String(v)); },
    removeItem: (k) => { if (!conStorage) throw new Error("sin storage"); store.delete(k); },
  };
  const sandbox = {
    document: doc,
    window: { localStorage: storage, location: { assign: () => {} } },
    URLSearchParams, fetch: () => Promise.resolve({ ok: true }),
    HTMLInputElement: function () {}, HTMLTextAreaElement: function () {}, console,
  };
  vm.createContext(sandbox);
  vm.runInContext(js, sandbox);
  const fire = (el, tipo) => (el.listeners[tipo] || []).forEach((f) => f({ target: el }));
  return { els, root, store, fire };
}
const con = run(true);
con.els["lector-brillo"].value = "20";
con.fire(con.els["lector-brillo"], "input");
const conBrillo = con.els["lector-paginas"].style.filter;
con.els["lector-sepia"].checked = true;
con.fire(con.els["lector-sepia"], "change");
const conSepia = con.els["lector-paginas"].style.filter;
const guardado = JSON.parse(con.store.get("zascarr.lector.imagen"));
con.fire(con.els["lector-imagen-reset"], "click");
const trasReset = con.els["lector-paginas"].style.filter;
const sin = run(false);
const sinStorage = sin.els["lector-paginas"].style.filter;
process.stdout.write(JSON.stringify({conBrillo, conSepia, guardado, trasReset, sinStorage}));
'''

@pytest.mark.skipif(shutil.which("node") is None, reason="requiere Node para ejecutar el JS")
def test_lector_ajustes_de_imagen_dom(tmp_path):
    harness = tmp_path / "imagen.js"
    harness.write_text(HARNESS_IMAGEN, encoding="utf-8")
    r = subprocess.run(["node", str(harness), str(JS)], capture_output=True, text=True,
                       timeout=30, check=True)
    datos = json.loads(r.stdout)
    assert datos["conBrillo"] == "brightness(1.2)"
    assert datos["conSepia"] == "brightness(1.2) sepia(1)"
    assert datos["guardado"] == {"brillo": 20, "contraste": 0, "sepia": True, "invertir": False}
    assert datos["trasReset"] == "none"
    assert datos["sinStorage"] == "none"


HARNESS_PRECARGA = r'''
const fs = require("fs");
const vm = require("vm");
const js = fs.readFileSync(process.argv[2], "utf8");
const pedidas = [];
function E(id) {
  this.id = id; this.dataset = {}; this.attrs = {}; this.listeners = {};
  this.hidden = false; this.disabled = false; this.complete = true;
  this.naturalWidth = 800; this.naturalHeight = 1200; this.textContent = "";
  this.value = "0"; this.checked = false; this.style = {}; this._src = null;
}
E.prototype.contains = function (other) { return other === this || other?.parent === this; };
E.prototype.addEventListener = function (t, f) { (this.listeners[t] ||= []).push(f); };
E.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
E.prototype.getAttribute = function (k) { return k === "src" ? this._src : (this.attrs[k] ?? null); };
E.prototype.removeAttribute = function (k) { if (k === "src") this._src = null; else delete this.attrs[k]; };
function Img() { this._src = null; }
Object.defineProperty(Img.prototype, "src", {
  set(v) { this._src = v; pedidas.push(v); },
  get() { return this._src; },
});
const els = {};
const root = new E("root");
root.dataset = { total: "8", pagina: "1", sentido: "ltr", paginaUrl: "/p/",
  progresoUrl: "/prog", sentidoUrl: "/sent", volver: "/volver" };
const doc = {
  querySelector: (sel) => (sel === "[data-lector]" ? root : null),
  querySelectorAll: () => [],
  getElementById: (id) => (els[id] ||= new E(id)),
  addEventListener: (t, f) => { (doc.listeners[t] ||= []).push(f); },
  listeners: {}, documentElement: new E("html"), fullscreenElement: null,
};
const sandbox = {
  document: doc, Image: Img,
  window: { localStorage: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
            location: { assign: () => {} } },
  URLSearchParams, fetch: () => Promise.resolve({ ok: true }),
  HTMLInputElement: function () {}, HTMLTextAreaElement: function () {}, console,
};
vm.createContext(sandbox); vm.runInContext(js, sandbox);
const antes = pedidas.slice();
const tecla = (key) => ({ key, target: els["lector-lienzo"], preventDefault: () => {} });
doc.listeners.keydown.forEach((f) => f(tecla("ArrowRight")));
const trasAvance = pedidas.slice();
doc.listeners.keydown.forEach((f) => f(tecla("End")));
const trasFinal = pedidas.slice();
const fueraDeRango = pedidas.filter((u) => Number.parseInt(u.split("/").pop(), 10) > 8);
const duplicados = pedidas.filter((u, i) => pedidas.indexOf(u) !== i);
process.stdout.write(JSON.stringify({ antes, trasAvance, trasFinal, fueraDeRango, duplicados }));
'''

@pytest.mark.skipif(shutil.which("node") is None, reason="requiere Node para ejecutar el JS")
def test_lector_precarga_la_siguiente_sin_salirse_de_rango(tmp_path):
    harness = tmp_path / "precarga.js"
    harness.write_text(HARNESS_PRECARGA, encoding="utf-8")
    r = subprocess.run(["node", str(harness), str(JS)], capture_output=True, text=True,
                       timeout=30, check=True)
    datos = json.loads(r.stdout)
    assert datos["antes"] == ["/p/2"]
    assert datos["trasAvance"] == ["/p/2", "/p/3"]
    assert datos["fueraDeRango"] == []
    assert datos["duplicados"] == []


# BL-LEC3 decisión D (#826): el final del lector es una PÁGINA que solo se abre con intención de
# avanzar desde la última página; al llegar no se muestra nada y la vuelta no cambia el contador.
HARNESS_FIN = r'''
const fs = require("fs");
const vm = require("vm");
const js = fs.readFileSync(process.argv[2], "utf8");
function E(id) {
  this.id = id; this.dataset = {}; this.attrs = {}; this.listeners = {};
  this.hidden = false; this.disabled = false; this.complete = true;
  this.naturalWidth = 800; this.naturalHeight = 1200; this.textContent = ""; this.style = {};
  this._src = null; this.clientWidth = 1000; this.clientHeight = 800;
}
Object.defineProperty(E.prototype, "src", {
  get() { return this._src; }, set(v) { this._src = v; },
});
E.prototype.contains = function (other) { return other === this || other?.parent === this; };
E.prototype.closest = function () { return this.interactivo ? this : null; };
E.prototype.querySelector = function () { return this.control; };
E.prototype.appendChild = function (hijo) { (this.hijos ||= []).push(hijo); };
E.prototype.addEventListener = function (t, f) { (this.listeners[t] ||= []).push(f); };
E.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
E.prototype.getAttribute = function (k) {
  return k === "src" ? this._src : (this.attrs[k] ?? null);
};
E.prototype.removeAttribute = function (k) {
  if (k === "src") this._src = null; else delete this.attrs[k];
};
function run(op) {
  op = op || {};
  const total = op.total || 4;
  const pagina = op.pagina || 1;
  const els = {};
  const llamadas = [];
  const navegaciones = [];
  const root = new E("root");
  root.dataset = { total: String(total), pagina: String(pagina),
    sentido: op.sentido || "ltr", paginaUrl: "/p/", progresoUrl: "/prog",
    sentidoUrl: "/sent", volver: "/volver" };
  const modos = ["ancho", "pantalla", "doble"].map((m) => {
    const b = new E(m); b.dataset.modo = m; return b;
  });
  const doc = {
    querySelector: (sel) => (sel === "[data-lector]" ? root : null),
    querySelectorAll: (sel) => (sel === "button[data-modo]" ? modos : []),
    getElementById: (id) => (els[id] ||= new E(id)),
    createElement: (tag) => new E(tag),
    addEventListener: (t, f) => { (doc.listeners[t] ||= []).push(f); },
    listeners: {}, documentElement: new E("html"), fullscreenElement: null, body: new E("body"),
    activeElement: undefined,
  };
  if (op.pantalla) {
    doc.documentElement.requestFullscreen = () => {
      doc.fullscreenElement = doc.documentElement; return Promise.resolve();
    };
    doc.exitFullscreen = () => { doc.fullscreenElement = null; return Promise.resolve(); };
  }
  const get = doc.getElementById;
  // Como el servidor: la página de fin y el panel de Opciones llegan ocultos; las páginas, visible.
  get("fin").hidden = true;
  get("lector-menu").hidden = true;
  get("lector-paginas").hidden = false;
  const lienzo = get("lector-lienzo");
  lienzo.focus = () => { doc.activeElement = lienzo; };
  lienzo.getBoundingClientRect = () => ({ left: 0, width: 1000 });
  const fin = get("fin");
  fin.getBoundingClientRect = () => ({ left: 0, width: 1000 });
  const finTitulo = get("fin-titulo");
  finTitulo.focus = () => { doc.activeElement = finTitulo; };
  finTitulo.parent = fin;
  const finQuedarme = get("fin-quedarme");
  finQuedarme.focus = () => { doc.activeElement = finQuedarme; };
  finQuedarme.parent = fin;
  const finPortada = get("fin-portada");
  let marcoPortada = null;
  if (op.portada) {
    marcoPortada = new E("portada");
    finPortada.control = marcoPortada;
    finPortada.dataset.portadaUrl = "/portada.jpg";
  }
  const almacen = { getItem: (k) => (k === "zascarr.lector.modo" ? (op.modo || null) : null),
                    setItem: () => {}, removeItem: () => {} };
  const sandbox = {
    document: doc,
    window: { localStorage: almacen,
              location: { assign: (url) => navegaciones.push(url) },
              addEventListener: () => {} },
    URLSearchParams,
    fetch: (url) => { llamadas.push(url); return Promise.resolve({ ok: true }); },
    HTMLInputElement: function () {}, HTMLTextAreaElement: function () {}, console,
  };
  vm.createContext(sandbox);
  vm.runInContext(js, sandbox);
  const fire = (el, tipo, ev = {}) => (el.listeners[tipo] || []).forEach((f) => f(ev));
  return { root, els, modos, doc, fire, llamadas, navegaciones, fin, lienzo,
           paginas: get("lector-paginas"), finTitulo, finQuedarme, finPortada, marcoPortada };
}
const tecla = (banco, key, target, extra = {}) => {
  let interceptada = false;
  banco.fire(banco.doc, "keydown", { key, target: target || banco.lienzo,
    preventDefault: () => { interceptada = true; }, ...extra });
  return interceptada;
};
const salida = {};

// AC-1: llegar a la última página no abre nada ni mueve el foco; se ve la página y el contador N/N.
const camino = run({ total: 4, pagina: 3 });
camino.lienzo.focus();
tecla(camino, "ArrowRight");
camino.fire(camino.els["lector-pagina"], "load");
salida.finOcultoAlLlegar = camino.fin.hidden === true
  && camino.paginas.hidden === false && camino.lienzo.hidden === false
  && camino.root.dataset.pagina === "4"
  && camino.els["lector-contador"].textContent === "Página 4 de 4"
  && camino.doc.activeElement === camino.lienzo
  && camino.llamadas.length === 1;   // solo el POST /progreso del pase de página

// La página de fin oculta la barra que tapaba el título en móvil y la restaura al volver.
const barra = run({ total: 4, pagina: 4, modo: "ancho" });
barra.root.dataset.chrome = "";
barra.fire(barra.els["lector-siguiente"], "click");
const barraOculta = barra.root.dataset.chrome === "oculto";
barra.fire(barra.finQuedarme, "click");
salida.finOcultaYRestauraLaBarra = barraOculta && barra.root.dataset.chrome === "";

// El avance en la última página sigue disponible y se anuncia como «Ver el final».
const disponible = run({ total: 4, pagina: 4 });
salida.avanceDisponibleEnUltima = disponible.els["lector-siguiente"].getAttribute("aria-disabled") === "false"
  && disponible.els["lector-siguiente"].getAttribute("aria-label") === "Ver el final"
  && disponible.els["lector-anterior"].getAttribute("aria-label") === "Página anterior";

// AC-2: avanzar abre la página de fin completa, foco en el h2, anuncio y contador intacto.
const avance = run({ total: 4, pagina: 4 });
const peticionesAntesDeAbrir = avance.llamadas.length;
avance.fire(avance.els["lector-siguiente"], "click");
salida.avanzarAbreFin = avance.fin.hidden === false
  && avance.doc.activeElement === avance.finTitulo
  && avance.paginas.hidden === true
  && avance.lienzo.hidden === true
  && avance.els["lector-resultado"].textContent === "Fin del número.";
// En la última página no hay página siguiente: avanzar abre el final y no pasa página ni guarda.
salida.siguienteNoDisponibleEnUltima = avance.root.dataset.pagina === "4"
  && avance.els["lector-contador"].textContent === "Página 4 de 4";
salida.avanzarNoPideNiGuarda = avance.llamadas.length === peticionesAntesDeAbrir;

// Teclado y gesto: →, espacio, PageDown y el deslizamiento de avance abren la página de fin.
const porIntencion = run({ total: 4, pagina: 4 });
tecla(porIntencion, "ArrowRight");
const conFlecha = porIntencion.fin.hidden === false && porIntencion.doc.activeElement === porIntencion.finTitulo;
tecla(porIntencion, "Escape", porIntencion.finTitulo);
const cerrada = porIntencion.fin.hidden === true;
tecla(porIntencion, " ");
const conEspacio = porIntencion.fin.hidden === false;
tecla(porIntencion, "Escape", porIntencion.finTitulo);
tecla(porIntencion, "PageDown");
const conPageDown = porIntencion.fin.hidden === false;
tecla(porIntencion, "Escape", porIntencion.finTitulo);
porIntencion.fire(porIntencion.lienzo, "touchstart",
  { target: porIntencion.lienzo, touches: [{ clientX: 800, clientY: 200 }], preventDefault: () => {} });
porIntencion.fire(porIntencion.lienzo, "touchend",
  { target: porIntencion.lienzo, touches: [], changedTouches: [{ clientX: 200, clientY: 200 }], preventDefault: () => {} });
const conGesto = porIntencion.fin.hidden === false;
salida.avanzarPorIntencion = conFlecha && cerrada && conEspacio && conPageDown && conGesto;

// AC-3: avanzar estando en la página de fin no hace nada (ni petición ni foco ni página).
const quieto = run({ total: 4, pagina: 4 });
quieto.fire(quieto.els["lector-siguiente"], "click");
const focoAntes = quieto.doc.activeElement;
const peticionesQuieto = quieto.llamadas.length;
tecla(quieto, "ArrowRight", quieto.finTitulo);
tecla(quieto, "PageDown", quieto.finTitulo);
tecla(quieto, " ", quieto.finTitulo);
salida.avanzarEnFinNoHaceNada = quieto.fin.hidden === false
  && quieto.doc.activeElement === focoAntes
  && quieto.root.dataset.pagina === "4"
  && quieto.llamadas.length === peticionesQuieto
  && quieto.els["lector-resultado"].textContent === "Fin del número.";

// AC-4/AC-5: «Quedarme», ←/PageUp/Shift+Espacio, deslizamiento contrario y Escape vuelven a la
// última página sin recargar ni cambiar el contador; Escape no cierra el lector.
const quedarme = run({ total: 4, pagina: 4 });
quedarme.fire(quedarme.els["lector-siguiente"], "click");
quedarme.fire(quedarme.finQuedarme, "click");
salida.volverConQuedarme = quedarme.fin.hidden === true
  && quedarme.doc.activeElement === quedarme.lienzo
  && quedarme.els["lector-resultado"].textContent === "Página 4 de 4."
  && quedarme.root.dataset.pagina === "4";
const vuelta = run({ total: 4, pagina: 4 });
vuelta.fire(vuelta.els["lector-siguiente"], "click");
const imagenAntes = vuelta.els["lector-pagina"].getAttribute("src");
tecla(vuelta, "ArrowLeft", vuelta.finTitulo);
salida.volverConAnterior = vuelta.fin.hidden === true
  && vuelta.paginas.hidden === false && vuelta.lienzo.hidden === false
  && vuelta.doc.activeElement === vuelta.lienzo
  && vuelta.els["lector-resultado"].textContent === "Página 4 de 4."
  && vuelta.root.dataset.pagina === "4"
  && vuelta.els["lector-pagina"].getAttribute("src") === imagenAntes;
const escape = run({ total: 4, pagina: 4 });
escape.fire(escape.els["lector-siguiente"], "click");
tecla(escape, "Escape", escape.finTitulo);
const escapeCierra = escape.fin.hidden === true && escape.navegaciones.length === 0;
escape.fire(escape.els["lector-siguiente"], "click");
escape.doc.activeElement = escape.doc.body;
tecla(escape, "Escape", escape.doc.body);
salida.volverConEscape = escapeCierra && escape.fin.hidden === true;
const gestoVuelta = run({ total: 4, pagina: 4 });
gestoVuelta.fire(gestoVuelta.els["lector-siguiente"], "click");
gestoVuelta.fire(gestoVuelta.fin, "touchstart",
  { target: gestoVuelta.fin, touches: [{ clientX: 100, clientY: 300 }], preventDefault: () => {} });
gestoVuelta.fire(gestoVuelta.fin, "touchend",
  { target: gestoVuelta.fin, touches: [], changedTouches: [{ clientX: 300, clientY: 300 }], preventDefault: () => {} });
salida.volverConGesto = gestoVuelta.fin.hidden === true
  && gestoVuelta.root.dataset.pagina === "4";

// FR-8: reentrada, una intención = una transición.
const reentrada = run({ total: 4, pagina: 4 });
reentrada.fire(reentrada.els["lector-siguiente"], "click");
const primera = reentrada.fin.hidden === false;
reentrada.fire(reentrada.finQuedarme, "click");
tecla(reentrada, "ArrowRight");
salida.reentrada = primera && reentrada.fin.hidden === false
  && reentrada.root.dataset.pagina === "4";

// FR-6: repintar (carga de imagen, cambio de modo) ni abre ni cierra la página de fin.
const repintar = run({ total: 4, pagina: 4 });
repintar.fire(repintar.els["lector-pagina"], "load");
const noSeAbreSolo = repintar.fin.hidden === true;
repintar.fire(repintar.els["lector-siguiente"], "click");
repintar.fire(repintar.els["lector-pagina"], "load");
repintar.fire(repintar.modos[2], "click");
salida.repintarNoAbreNiCierraFin = noSeAbreSolo && repintar.fin.hidden === false
  && repintar.root.dataset.pagina === "4";

// AC-11: en modo doble, avanzar con la última pareja visible abre la página de fin sin cambiar
// `data-pagina` y la vuelta deja la misma pareja. BL-LECUX7 (D-1): con la portada sola, en 7
// páginas la última pareja es 6+7.
const doble = run({ total: 7, pagina: 6, modo: "doble" });
const parejaAntes = doble.els["lector-pagina-b"].hidden === false;
doble.fire(doble.els["lector-siguiente"], "click");
const abiertaEnPareja = doble.fin.hidden === false && doble.root.dataset.pagina === "6";
tecla(doble, "Escape", doble.finTitulo);
salida.dobleUltimaParejaAbreFin = parejaAntes && abiertaEnPareja
  && doble.fin.hidden === true && doble.root.dataset.pagina === "6"
  && doble.els["lector-pagina-b"].hidden === false;

// AC-12: en RTL el avance es la flecha izquierda y la vuelta, la derecha.
const rtl = run({ total: 4, pagina: 4, sentido: "rtl" });
const avanceRtl = rtl.els["lector-anterior"];
const etiquetaRtl = avanceRtl.getAttribute("aria-label") === "Ver el final"
  && avanceRtl.getAttribute("aria-disabled") === "false";
rtl.fire(avanceRtl, "click");
const abiertaRtl = rtl.fin.hidden === false;
tecla(rtl, "ArrowRight", rtl.finTitulo);
salida.rtlAvanceYVuelta = etiquetaRtl && abiertaRtl && rtl.fin.hidden === true
  && rtl.root.dataset.pagina === "4";

// AC-13: con zoom, el gesto mueve la imagen y no abre la página de fin; la tecla sí la abre y el
// zoom se conserva al volver.
const zoom = run({ total: 4, pagina: 4 });
for (let i = 0; i < 4; i += 1) tecla(zoom, "+", zoom.lienzo);
const conZoom = zoom.root.dataset.zoom === "200";
zoom.fire(zoom.lienzo, "touchstart",
  { target: zoom.lienzo, touches: [{ clientX: 800, clientY: 200 }], preventDefault: () => {} });
zoom.fire(zoom.lienzo, "touchend",
  { target: zoom.lienzo, touches: [], changedTouches: [{ clientX: 200, clientY: 200 }], preventDefault: () => {} });
const gestoNoAbre = zoom.fin.hidden === true;
tecla(zoom, "ArrowRight", zoom.lienzo);
const teclaAbre = zoom.fin.hidden === false;
tecla(zoom, "Escape", zoom.finTitulo);
salida.zoomNoAbreFinConGestoYSiConTecla = conZoom && gestoNoAbre && teclaAbre
  && zoom.root.dataset.zoom === "200";

// AC-14: la pantalla completa no se pierde al abrir la página de fin, y Esc en pantalla completa
// no la cierra (es del navegador).
const pantalla = run({ total: 4, pagina: 4, pantalla: true });
pantalla.fire(pantalla.els["lector-pantalla-completa"], "click");
(pantalla.doc.listeners.fullscreenchange || []).forEach((f) => f({}));
const enPantalla = pantalla.doc.fullscreenElement === pantalla.doc.documentElement;
pantalla.fire(pantalla.els["lector-siguiente"], "click");
const abiertaEnPantalla = pantalla.fin.hidden === false
  && pantalla.doc.fullscreenElement === pantalla.doc.documentElement;
tecla(pantalla, "Escape", pantalla.finTitulo);
const sigueAbierta = pantalla.fin.hidden === false;
pantalla.doc.fullscreenElement = null;
(pantalla.doc.listeners.fullscreenchange || []).forEach((f) => f({}));
const barraNoParpadea = pantalla.root.dataset.chrome === "oculto";
tecla(pantalla, "Escape", pantalla.finTitulo);
salida.pantallaCompletaNoCierraFin = enPantalla && abiertaEnPantalla && sigueAbierta
  && barraNoParpadea && pantalla.fin.hidden === true;

// AC-15: en la página de fin Home/End y el avance no actúan; Espacio sobre un control no se
// intercepta (actúa de forma nativa).
const teclado = run({ total: 4, pagina: 4 });
teclado.fire(teclado.els["lector-siguiente"], "click");
teclado.finQuedarme.interactivo = true;
const home = tecla(teclado, "Home", teclado.finTitulo);
const end = tecla(teclado, "End", teclado.finTitulo);
const espacioControl = tecla(teclado, " ", teclado.finQuedarme);
salida.tecladoEnFin = !home && !end && !espacioControl
  && teclado.root.dataset.pagina === "4"
  && teclado.fin.hidden === false
  && teclado.doc.activeElement === teclado.finTitulo;

// FR-12: la portada del siguiente no se pide al llegar; se hidrata al abrir una sola vez y un
// error deja el marcador (imagen oculta), nunca una imagen rota.
const portada = run({ total: 4, pagina: 4, portada: true });
const sinPortadaAntes = (portada.marcoPortada.hijos || []).length === 0;
portada.fire(portada.els["lector-siguiente"], "click");
const hijos = portada.marcoPortada.hijos || [];
const unaPortada = hijos.length === 1 && hijos[0].getAttribute("src") === "/portada.jpg"
  && hijos[0].alt === "";
portada.fire(portada.finQuedarme, "click");
portada.fire(portada.els["lector-siguiente"], "click");
const unaSolaVez = (portada.marcoPortada.hijos || []).length === 1;
(hijos[0]?.listeners.error || []).forEach((f) => f({}));
salida.portadaSeHidrataAlAbrirYSoloUnaVez = sinPortadaAntes && unaPortada && unaSolaVez
  && hijos[0]?.hidden === true && hijos[0]?.getAttribute("src") === null;

// FR-15: tras «Añadir a Deseados» la página sigue abierta, el foco no se queda en el body y el
// resultado se anuncia por la región viva, sin borrar la vuelta.
const deseo = run({ total: 4, pagina: 4 });
deseo.fire(deseo.els["lector-siguiente"], "click");
const finDeseo = deseo.doc.getElementById("fin-deseo");
finDeseo.parent = deseo.els["fin-acciones"];
deseo.doc.activeElement = deseo.doc.body;
finDeseo.textContent = "Añadido a Deseados.";
deseo.fire(deseo.els["fin-acciones"], "htmx:after:swap", { target: finDeseo });
salida.deseoMantieneLaVueltaYAnuncia = deseo.fin.hidden === false
  && deseo.doc.activeElement === deseo.finQuedarme
  && deseo.els["lector-resultado"].textContent === "Añadido a Deseados.";

process.stdout.write(JSON.stringify(salida));
'''


@pytest.mark.skipif(shutil.which("node") is None, reason="requiere Node para ejecutar el JS")
def test_lector_js_pagina_de_fin_bajo_intencion(tmp_path):
    """BL-LEC3 decisión D: el final es una página que se abre al avanzar, no una tarjeta automática."""
    harness = tmp_path / "harness-fin.js"
    harness.write_text(HARNESS_FIN, encoding="utf-8")
    r = subprocess.run(["node", str(harness), str(JS)], capture_output=True, text=True,
                       timeout=30, check=True)
    datos = json.loads(r.stdout)
    assert datos == {
        "finOcultoAlLlegar": True,
        "finOcultaYRestauraLaBarra": True,
        "avanceDisponibleEnUltima": True,
        "avanzarAbreFin": True,
        "siguienteNoDisponibleEnUltima": True,
        "avanzarNoPideNiGuarda": True,
        "avanzarPorIntencion": True,
        "avanzarEnFinNoHaceNada": True,
        "volverConQuedarme": True,
        "volverConAnterior": True,
        "volverConEscape": True,
        "volverConGesto": True,
        "reentrada": True,
        "repintarNoAbreNiCierraFin": True,
        "dobleUltimaParejaAbreFin": True,
        "rtlAvanceYVuelta": True,
        "zoomNoAbreFinConGestoYSiConTecla": True,
        "pantallaCompletaNoCierraFin": True,
        "tecladoEnFin": True,
        "portadaSeHidrataAlAbrirYSoloUnaVez": True,
        "deseoMantieneLaVueltaYAnuncia": True,
    }


HARNESS_UATP03 = r'''
const fs = require("fs");
const vm = require("vm");
const js = fs.readFileSync(process.argv[2], "utf8");
let DOC = null;
function E(id) {
  this.id = id; this.dataset = {}; this.attrs = {}; this.listeners = {};
  this.hidden = false; this.parent = null; this.style = {}; this.textContent = "";
  this.complete = true; this.naturalWidth = 800; this.naturalHeight = 1200;
  this.offsetParent = {}; this.clientWidth = 1000; this.clientHeight = 800;
}
E.prototype.addEventListener = function (t, f) { (this.listeners[t] ||= []).push(f); };
E.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
E.prototype.getAttribute = function (k) { return this.attrs[k] ?? null; };
Object.defineProperty(E.prototype, "parent", {
  get() { return this.parentElement; },
  set(valor) { this.parentElement = valor; },
});
E.prototype.removeAttribute = function (k) { delete this.attrs[k]; };
E.prototype.contains = function (o) { for (let n = o; n; n = n.parent) if (n === this) return true; return false; };
E.prototype.closest = function (sel) {
  // Suficiente para el arnés: los controles interactivos se marcan con `.interactivo`.
  if (this.interactivo) return this;
  if (this.parent && this.parent.interactivo) return this.parent;
  return null;
};
E.prototype.focus = function () { DOC.activeElement = this; };
E.prototype.getBoundingClientRect = function () { return { left: 0, width: 1000 }; };
function montar(sentido) {
  const els = {};
  const body = new E("body");
  const doc = {
    activeElement: body, body, documentElement: new E("html"), fullscreenElement: null,
    listeners: {},
    addEventListener: (t, f) => { (doc.listeners[t] ||= []).push(f); },
    getElementById: (id) => (els[id] ||= new E(id)),
    querySelector: (sel) => (sel === "[data-lector]" ? root : null),
    querySelectorAll: () => [],
  };
  DOC = doc;
  const root = new E("root");
  root.dataset = { total: "8", pagina: "1", sentido: sentido || "ltr",
    paginaUrl: "/p/", progresoUrl: "/prog", sentidoUrl: "/sent", volver: "/volver" };
  doc.querySelector = (sel) => (sel === "[data-lector]" ? root : null);
  const barra = doc.getElementById("lector-barra"); barra.parent = root;
  const volver = new E("volver"); volver.parent = barra; volver.interactivo = true;
  const menuBoton = doc.getElementById("lector-menu-boton"); menuBoton.parent = barra;
  const menu = doc.getElementById("lector-menu"); menu.parent = barra; menu.hidden = true;
  const menuCerrar = doc.getElementById("lector-menu-cerrar"); menuCerrar.parent = menu;
  const asa = doc.getElementById("lector-asa"); asa.parent = root; asa.hidden = true;
  const lienzo = doc.getElementById("lector-lienzo"); lienzo.parent = root;
  lienzo.getBoundingClientRect = () => ({ left: 0, width: 1000 });
  doc.getElementById("lector-pagina").parent = lienzo;
  doc.getElementById("lector-paginas").parent = lienzo;
  const fin = doc.getElementById("fin"); fin.parent = root; fin.hidden = true;
  const finTitulo = doc.getElementById("fin-titulo"); finTitulo.parent = fin;
  const finQuedarme = doc.getElementById("fin-quedarme"); finQuedarme.parent = fin;
  const orden = [volver, menuBoton, menuCerrar, asa, lienzo, finQuedarme];
  root.querySelectorAll = () => orden;
  barra.querySelectorAll = () => [volver, menuBoton];
  const sandbox = {
    document: doc, URLSearchParams, console,
    window: { localStorage: { getItem: () => null, setItem: () => {} },
              location: { assign: () => {} } },
    fetch: () => Promise.resolve({ ok: true }),
    HTMLInputElement: function () {}, HTMLTextAreaElement: function () {},
  };
  vm.createContext(sandbox);
  vm.runInContext(js, sandbox);
  const fire = (el, tipo, ev = {}) => (el.listeners[tipo] || []).forEach((f) => f(ev));
  return { root, doc, fire, asa, volver, barra, menu, menuBoton, menuCerrar, lienzo, pc: null };
}
const salida = {};
const inicial = montar("ltr");
salida.asaVisibleInicial = inicial.root.dataset.chrome === "oculto" && inicial.asa.hidden === false;
salida.sinFocoInicial = inicial.doc.activeElement === inicial.doc.body;
inicial.fire(inicial.asa, "click", { target: inicial.asa });
salida.asaRevelaYEnfoca = inicial.root.dataset.chrome === "" && inicial.asa.hidden === true
  && inicial.doc.activeElement === inicial.volver;
const tabBody = montar("ltr");
let cancelado = false;
tabBody.fire(tabBody.doc, "keydown", { key: "Tab", target: tabBody.doc.body,
  preventDefault: () => { cancelado = true; } });
salida.tabEntraEnBarra = cancelado && tabBody.root.dataset.chrome === ""
  && tabBody.doc.activeElement === tabBody.volver;
const ciclo = montar("ltr");
ciclo.root.dataset.chrome = "";
ciclo.doc.activeElement = ciclo.lienzo;
let c1 = false;
ciclo.fire(ciclo.doc, "keydown", { key: "Tab", target: ciclo.lienzo, preventDefault: () => { c1 = true; } });
const trasUltimo = ciclo.doc.activeElement === ciclo.volver;
ciclo.doc.activeElement = ciclo.volver;
let c2 = false;
ciclo.fire(ciclo.doc, "keydown", { key: "Tab", shiftKey: true, target: ciclo.volver,
  preventDefault: () => { c2 = true; } });
salida.tabCicla = c1 && trasUltimo && c2 && ciclo.doc.activeElement === ciclo.lienzo;
const opciones = montar("ltr");
opciones.fire(opciones.menuBoton, "click", { target: opciones.menuBoton });
const texto = new E("texto"); texto.parent = opciones.menu;
let pd = false;
opciones.fire(opciones.menu, "pointerdown", { target: texto,
  preventDefault: () => { pd = true; } });
opciones.doc.activeElement = opciones.menuBoton;
opciones.fire(opciones.doc, "focusout", { target: opciones.menuBoton,
  relatedTarget: opciones.doc.body });
salida.textoNoCierra = pd && !opciones.menu.hidden
  && opciones.doc.activeElement !== opciones.doc.body;
opciones.doc.activeElement = opciones.menuCerrar;
const paginaAntes = opciones.root.dataset.pagina;
opciones.fire(opciones.menuCerrar, "click", { target: opciones.menuCerrar });
salida.cerrarDevuelveFoco = opciones.menu.hidden
  && opciones.doc.activeElement === opciones.menuBoton
  && opciones.menuBoton.attrs["aria-expanded"] === "false"
  && opciones.root.dataset.pagina === paginaAntes;
const franja = montar("ltr");
franja.root.dataset.chrome = "oculto";
const evInicio = { target: franja.lienzo, touches: [{ clientX: 500, clientY: 10 }] };
const evFin = { target: franja.lienzo, touches: [], changedTouches: [{ clientX: 500, clientY: 10 }],
  preventDefault: () => {} };
franja.fire(franja.lienzo, "touchstart", evInicio);
franja.fire(franja.lienzo, "touchend", evFin);
salida.franjaRevelaSinPagina = franja.root.dataset.chrome === ""
  && franja.root.dataset.pagina === "1";
const rtl = montar("rtl");
rtl.root.dataset.chrome = "oculto";
const tocar = (x) => {
  rtl.fire(rtl.lienzo, "touchstart", { target: rtl.lienzo,
    touches: [{ clientX: x, clientY: 100 }] });
  rtl.fire(rtl.lienzo, "touchend", { target: rtl.lienzo, touches: [],
    changedTouches: [{ clientX: x, clientY: 100 }], preventDefault: () => {} });
};
tocar(150);
const izqAvanza = rtl.root.dataset.pagina === "2";
tocar(850);
salida.rtlToca = izqAvanza && rtl.root.dataset.pagina === "1";
const deslizar = (run, x1, x2) => {
  run.fire(run.lienzo, "touchstart", { target: run.lienzo,
    touches: [{ clientX: x1, clientY: 100 }] });
  run.fire(run.lienzo, "touchend", { target: run.lienzo, touches: [],
    changedTouches: [{ clientX: x2, clientY: 100 }], preventDefault: () => {} });
};
const rtlSwipe = montar("rtl");
rtlSwipe.root.dataset.chrome = "oculto";
deslizar(rtlSwipe, 200, 800);
const swipeAvanza = rtlSwipe.root.dataset.pagina === "2";
deslizar(rtlSwipe, 800, 200);
salida.rtlDesliza = swipeAvanza && rtlSwipe.root.dataset.pagina === "1";
const rtlTeclas = montar("rtl");
const tecla = (run, key) => run.fire(run.doc, "keydown", {
  key, target: run.lienzo, preventDefault: () => {} });
tecla(rtlTeclas, "ArrowLeft");
const teclaIzqAvanza = rtlTeclas.root.dataset.pagina === "2";
tecla(rtlTeclas, "ArrowRight");
salida.rtlTeclas = teclaIzqAvanza && rtlTeclas.root.dataset.pagina === "1";
const finTab = montar("ltr");
finTab.root.dataset.chrome = "oculto";
finTab.menuBoton.parent = finTab.barra;
const fin = finTab.doc.getElementById("fin"); fin.hidden = false;
const titulo = finTab.doc.getElementById("fin-titulo");
finTab.doc.activeElement = titulo;
let interceptado = false;
finTab.fire(finTab.doc, "keydown", { key: "Tab", target: titulo,
  preventDefault: () => { interceptado = true; } });
salida.finTabNativo = !interceptado && finTab.doc.activeElement === titulo
  && finTab.root.dataset.chrome === "oculto";
const asaRaton = montar("ltr");
asaRaton.fire(asaRaton.doc, "pointermove", { target: asaRaton.asa, clientY: 10 });
const asaSigueVisible = asaRaton.root.dataset.chrome === "oculto"
  && asaRaton.asa.hidden === false;
asaRaton.fire(asaRaton.asa, "click", { target: asaRaton.asa });
salida.asaRatonActiva = asaSigueVisible && asaRaton.root.dataset.chrome === ""
  && asaRaton.doc.activeElement === asaRaton.volver;
const trayectoria = montar("ltr");
const moverRaton = (y) => trayectoria.fire(trayectoria.doc, "pointermove", {
  pointerType: "mouse", target: trayectoria.lienzo, clientY: y });
moverRaton(300);
const antesDeLlegar = trayectoria.root.dataset.chrome === "oculto"
  && trayectoria.asa.hidden === false;
moverRaton(90);
moverRaton(22);
const sigueVisibleAlLlegar = trayectoria.root.dataset.chrome === "oculto"
  && trayectoria.asa.hidden === false;
trayectoria.fire(trayectoria.asa, "click", { target: trayectoria.asa });
salida.asaRatonTrayectoria = antesDeLlegar && sigueVisibleAlLlegar
  && trayectoria.root.dataset.chrome === ""
  && trayectoria.doc.activeElement === trayectoria.volver;
process.stdout.write(JSON.stringify(salida));
'''

@pytest.mark.skipif(shutil.which("node") is None, reason="requiere Node para ejecutar el JS")
def test_uatp03_asa_foco_tab_y_opciones(tmp_path):
    harness = tmp_path / "uatp03.js"
    harness.write_text(HARNESS_UATP03, encoding="utf-8")
    r = subprocess.run(["node", str(harness), str(JS)], capture_output=True, text=True,
                       timeout=30, check=True)
    datos = json.loads(r.stdout)
    assert datos == {
        "asaVisibleInicial": True, "sinFocoInicial": True,
        "asaRevelaYEnfoca": True, "tabEntraEnBarra": True, "tabCicla": True,
        "textoNoCierra": True, "cerrarDevuelveFoco": True,
        "franjaRevelaSinPagina": True, "rtlToca": True,
        "rtlDesliza": True, "rtlTeclas": True,
        "finTabNativo": True, "asaRatonActiva": True,
        "asaRatonTrayectoria": True,
    }


# BL-LECUX7 (#1364): doble página estable. Arnés con cargas de imagen simuladas: asignar `src`
# encola un `load` con las dimensiones de esa página (vertical 600×900, apaisada 1200×900);
# `drenar` despacha la cola y, si no se vacía antes de TOPE eventos, el lector está en bucle.
# Así la prueba reproduce el mecanismo del fallo sin navegador.
HARNESS_DOBLE = r'''
const fs = require("fs");
const vm = require("vm");
const js = fs.readFileSync(process.argv[2], "utf8");
const op = JSON.parse(process.argv[3]);
const TOPE = 100;
const cola = [];
const apaisadas = new Set(op.apaisadas || []);
function E(id) {
  this.id = id; this.dataset = {}; this.attrs = {}; this.listeners = {};
  this.hidden = false; this.disabled = false; this.complete = true;
  this.naturalWidth = 0; this.naturalHeight = 0; this.textContent = ""; this.style = {};
  this._src = null; this.clientWidth = 1000; this.clientHeight = 800;
}
Object.defineProperty(E.prototype, "src", {
  get() { return this._src; },
  set(v) {
    this._src = v; this.complete = false;
    if (this.cargable && v && !(this.precarga && op.precargaSinCarga)) cola.push({ el: this, src: v });
  },
});
E.prototype.contains = function (other) { return other === this || other?.parent === this; };
E.prototype.closest = function () { return this.interactivo ? this : null; };
E.prototype.querySelector = function () { return this.control; };
E.prototype.appendChild = function (hijo) { (this.hijos ||= []).push(hijo); };
E.prototype.addEventListener = function (t, f) { (this.listeners[t] ||= []).push(f); };
E.prototype.setAttribute = function (k, v) { if (k === "src") this.src = String(v); else this.attrs[k] = String(v); };
E.prototype.getAttribute = function (k) { return k === "src" ? this._src : (this.attrs[k] ?? null); };
E.prototype.removeAttribute = function (k) { if (k === "src") this._src = null; else delete this.attrs[k]; };
const numero = (src) => { const m = /\/p\/(\d+)$/.exec(src || ""); return m ? Number(m[1]) : null; };
const cargar = (el) => {
  const n = numero(el._src);
  const ancha = apaisadas.has(n);
  el.naturalWidth = ancha ? 1200 : 600; el.naturalHeight = 900; el.complete = true;
  (el.listeners.load || []).forEach((f) => f({ target: el }));
  if (typeof el.onload === "function") el.onload({ target: el });
};

const total = op.total || 10;
const pagina = op.pagina || 1;
const els = {};
const posts = [];
const root = new E("root");
root.dataset = { total: String(total), pagina: String(pagina), sentido: op.sentido || "ltr",
  paginaUrl: "/p/", progresoUrl: "/prog", sentidoUrl: "/sent", volver: "/volver" };
const modos = ["ancho", "pantalla", "doble"].map((m) => { const b = new E(m); b.dataset.modo = m; return b; });
const doc = {
  querySelector: (sel) => (sel === "[data-lector]" ? root : null),
  querySelectorAll: (sel) => (sel === "button[data-modo]" ? modos : []),
  getElementById: (id) => (els[id] ||= new E(id)),
  createElement: (tag) => new E(tag),
  addEventListener: (t, f) => { (doc.listeners[t] ||= []).push(f); },
  listeners: {}, documentElement: new E("html"), fullscreenElement: null, body: new E("body"),
  activeElement: undefined,
};
const get = doc.getElementById;
get("fin").hidden = true;
get("lector-menu").hidden = true;
get("lector-pagina-b").hidden = true;
const lienzo = get("lector-lienzo");
lienzo.focus = () => { doc.activeElement = lienzo; };
lienzo.getBoundingClientRect = () => ({ left: 0, width: 1000 });
get("fin").getBoundingClientRect = () => ({ left: 0, width: 1000 });
for (const id of ["fin-titulo", "fin-quedarme"]) {
  get(id).focus = () => { doc.activeElement = get(id); };
  get(id).parent = get("fin");
}
const imagen = get("lector-pagina");
const imagenB = get("lector-pagina-b");
imagen.cargable = true; imagenB.cargable = true;
// BL-LECUX15: la zona desplazable de «Ancho». `op.alto` es el alto de la página pintada; como en el
// navegador, la posición se acota y cada cambio emite `scroll`.
const zona = get("lector-paginas");
let posicion = 0;
zona.clientHeight = 800; zona.scrollHeight = op.alto || 800;
Object.defineProperty(zona, "scrollTop", {
  get: () => posicion,
  set: (v) => {
    const n = Math.max(0, Math.min(zona.scrollHeight - zona.clientHeight, v));
    if (n === posicion) return;
    posicion = n;
    (zona.listeners.scroll || []).forEach((f) => f({ target: zona }));
  },
});
// Como el servidor: la imagen A llega con la página guardada y el navegador la carga.
imagen.src = "/p/" + pagina;
function Image() { const e = new E("precarga"); e.cargable = true; e.precarga = true; return e; }
const almacen = { getItem: (k) => (k === "zascarr.lector.modo" ? (op.modo || "doble") : null),
                  setItem: () => {}, removeItem: () => {} };
const respuestas = [...(op.respuestas || [])];
const ventana = { localStorage: almacen, location: { assign: () => {} }, listeners: {},
  addEventListener: (t, f) => { (ventana.listeners[t] ||= []).push(f); } };
doc.visibilityState = "visible";
// BL-LECUX11: reloj controlado para la pausa entre pasos de rueda.
let reloj = 10000;
const sandbox = {
  document: doc, Image, Date: { now: () => reloj },
  window: ventana,
  URLSearchParams,
  // BL-LECUX9: cada `POST` de progreso anota su cuerpo y si lleva `keepalive`; `op.respuestas` dice,
  // en orden, cómo contesta el servidor («ok», «falla» o «pendiente», que nunca responde).
  fetch: (url, init) => {
    if (url !== "/prog") return Promise.resolve({ ok: true });
    posts.push({ ...Object.fromEntries(new URLSearchParams(String(init?.body || ""))),
      keepalive: init?.keepalive === true });
    const respuesta = respuestas.length ? respuestas.shift() : "ok";
    if (respuesta === "falla") return Promise.reject(new Error("red"));
    if (respuesta === "pendiente") return new Promise(() => {});
    return Promise.resolve({ ok: true });
  },
  HTMLInputElement: function () {}, HTMLTextAreaElement: function () {}, console,
};
vm.createContext(sandbox);
vm.runInContext(js, sandbox);

const vista = () => {
  const a = numero(imagen._src);
  const b = imagenB.hidden ? null : numero(imagenB._src);
  return b ? `${a}+${b}` : String(a);
};
const drenar = (vistas) => {
  let eventos = 0;
  while (cola.length && eventos < TOPE) {
    const { el, src } = cola.shift();
    if (el._src !== src) continue;  // el navegador cancela la carga de un src sustituido
    eventos += 1;
    cargar(el);
    const v = vista();
    if (vistas[vistas.length - 1] !== v) vistas.push(v);
  }
  return { eventos, bucle: cola.length > 0 };
};
// BL-LECUX8: la barra y sus controles. `contains` del arnés mira solo al padre directo, así que los
// botones del menú cuelgan de la barra; `interactivo` hace que `closest()` los trate como controles
// con uso nativo de las teclas (deslizador, `summary`).
const barra = get("lector-barra");
for (const id of ["lector-menu-boton", "lector-volver", "lector-menu", "lector-brillo", "lector-ayuda"]) {
  get(id).parent = barra;
}
get("lector-brillo").interactivo = true;
get("lector-ayuda").interactivo = true;
for (const b of modos) b.parent = barra;
const focos = { doble: modos[2] };
let interceptada = false;
const tecla = (key, target, shiftKey = false) => {
  interceptada = false;
  (doc.listeners.keydown || []).forEach((f) => f({
    key, target: target || lienzo, preventDefault: () => { interceptada = true; }, shiftKey }));
};
const rtl = (op.sentido || "ltr") === "rtl";
const acciones = {
  nada: () => {},
  avanzar: () => tecla(rtl ? "ArrowLeft" : "ArrowRight"),
  retroceder: () => tecla(rtl ? "ArrowRight" : "ArrowLeft"),
  inicio: () => tecla("Home"),
  fin: () => tecla("End"),
  desplazar: () => (get("lector-desplazar").listeners.click || []).forEach((f) => f({})),
  pantalla: () => (modos[1].listeners.click || []).forEach((f) => f({})),
  doble: () => (modos[2].listeners.click || []).forEach((f) => f({})),
  quedarme: () => (get("fin-quedarme").listeners.click || []).forEach((f) => f({})),
  // Un `load` repetido de la página A ya cargada (el navegador lo emite, p. ej., al reasignar).
  recargar: () => { cargar(imagen); },
  abrirMenu: () => (get("lector-menu-boton").listeners.click || []).forEach((f) => f({})),
  ancho: () => (modos[0].listeners.click || []).forEach((f) => f({})),
  ampliar: () => tecla("+"),
  escribirIr: () => (get("lector-ir-numero").listeners.input || []).forEach((f) => f({})),
  ocultar: () => {
    doc.visibilityState = "hidden";
    (doc.listeners.visibilitychange || []).forEach((f) => f({}));
  },
  descargar: () => (ventana.listeners.pagehide || []).forEach((f) => f({})),
};
// Una acción también puede ser `{tecla, foco}`: la tecla con el foco en ese elemento.
// BL-LECUX10: `{ir: "15"}` escribe ese valor en «Ir a la página» y envía el formulario.
// BL-LECUX11: `{rueda: deltaY, lineas?, ms?, ctrl?}` espera `ms` y gira la rueda sobre el lienzo.
const campoIr = get("lector-ir-numero");
campoIr.focus = () => { doc.activeElement = campoIr; };
const ejecutar = (accion) => {
  if (typeof accion === "string") { interceptada = false; acciones[accion](); return; }
  if (accion.rueda !== undefined) {
    interceptada = false;
    reloj += accion.ms ?? 1000;
    (lienzo.listeners.wheel || []).forEach((f) => f({
      deltaY: accion.rueda, deltaX: 0, deltaMode: accion.lineas ? 1 : 0, ctrlKey: !!accion.ctrl,
      metaKey: false, shiftKey: false, target: accion.sobre ? get(accion.sobre) : lienzo,
      preventDefault: () => { interceptada = true; } }));
    return;
  }
  // BL-LECUX15: `{desplaza: px}` es la persona (o la inercia) moviendo la zona; `{toque: [x, y, dx, dy]}`
  // es un dedo sobre la página, y `durante` desplaza la zona mientras el dedo sigue apoyado.
  if (accion.desplaza !== undefined) {
    interceptada = false;
    reloj += accion.ms ?? 1000;
    zona.scrollTop += accion.desplaza;
    return;
  }
  if (accion.toque !== undefined) {
    interceptada = false;
    reloj += accion.ms ?? 1000;
    const [x, y, dx = 0, dy = 0] = accion.toque;
    const emitir = (tipo, ev) => (lienzo.listeners[tipo] || []).forEach((f) => f({
      target: imagen, preventDefault: () => { interceptada = true; }, ...ev }));
    emitir("touchstart", { touches: [{ clientX: x, clientY: y }] });
    if (accion.durante) zona.scrollTop += accion.durante;
    emitir("touchend", { touches: [], changedTouches: [{ clientX: x + dx, clientY: y + dy }] });
    return;
  }
  if (accion.ir !== undefined) {
    interceptada = false;
    campoIr.value = accion.ir;
    doc.activeElement = campoIr;
    (get("lector-ir").listeners.submit || []).forEach((f) => f({
      target: get("lector-ir"), preventDefault: () => { interceptada = true; } }));
    return;
  }
  tecla(accion.tecla, focos[accion.foco] || get(accion.foco), !!accion.shift);
};
const traza = [];
(async () => {
for (const nombre of ["nada", ...(op.acciones || [])]) {
  await new Promise((r) => setImmediate(r));  // deja contestar a los `fetch` ya resueltos
  const antesPosts = posts.length;
  const vistas = [];
  ejecutar(nombre);
  const intercepto = interceptada;
  vistas.push(vista());
  const { eventos, bucle } = drenar(vistas);
  traza.push({ accion: nombre, vista: vista(), vistas, eventos, bucle, interceptada: intercepto,
    menuAbierto: get("lector-menu").hidden === false,
    visibles: root.dataset.visibles ?? null,
    focoEnLienzo: doc.activeElement === lienzo, valorIr: campoIr.value,
    anuncio: get("lector-resultado").textContent,
    ayudaIr: get("lector-ir-ayuda").textContent, campoInvalido: campoIr.attrs["aria-invalid"] ?? null,
    pagina: root.dataset.pagina, contador: get("lector-contador").textContent,
    posicion: zona.scrollTop, chrome: root.dataset.chrome ?? "",
    fin: get("fin").hidden === false, posts: posts.slice(antesPosts) });
}
process.stdout.write(JSON.stringify(traza));
})();
'''


def _doble(tmp_path, **op):
    """Ejecuta el arnés de doble página y devuelve la traza (una entrada por acción)."""
    harness = tmp_path / "harness-doble.js"
    harness.write_text(HARNESS_DOBLE, encoding="utf-8")
    r = subprocess.run(["node", str(harness), str(JS), json.dumps(op)], capture_output=True,
                       text=True, timeout=30, check=True)
    return json.loads(r.stdout)


def _recorrido(traza):
    """Las vistas al final de cada acción que cambia de página, sin repetir la última."""
    vistas = []
    for paso in traza:
        if not vistas or vistas[-1] != paso["vista"]:
            vistas.append(paso["vista"])
    return vistas


def _sin_bucle(traza):
    return [p for p in traza if p["bucle"]] == []


requiere_node = pytest.mark.skipif(shutil.which("node") is None, reason="requiere Node para ejecutar el JS")

# §2.3 de la especificación: vistas al avanzar desde la 1 con todas las formas ya conocidas.
EJEMPLOS_NORMATIVOS = [
    (10, [], 0, "1 · 2+3 · 4+5 · 6+7 · 8+9 · 10"),
    (10, [4], 0, "1 · 2+3 · 4 · 5+6 · 7+8 · 9+10"),
    (10, [5], 0, "1 · 2+3 · 4 · 5 · 6+7 · 8+9 · 10"),
    (10, [3], 0, "1 · 2 · 3 · 4+5 · 6+7 · 8+9 · 10"),
    (10, [2], 0, "1 · 2 · 3+4 · 5+6 · 7+8 · 9+10"),
    (10, [10], 0, "1 · 2+3 · 4+5 · 6+7 · 8+9 · 10"),
    (10, [4, 5], 0, "1 · 2+3 · 4 · 5 · 6+7 · 8+9 · 10"),
    (10, [], 1, "1 · 2 · 3+4 · 5+6 · 7+8 · 9+10"),
    (1, [], 0, "1"),
    (2, [], 0, "1 · 2"),
    (3, [], 0, "1 · 2+3"),
]


@requiere_node
@pytest.mark.parametrize(("total", "apaisadas", "desplazamiento", "esperado"), EJEMPLOS_NORMATIVOS)
def test_doble_pagina_vistas_de_los_ejemplos_normativos(tmp_path, total, apaisadas, desplazamiento, esperado):
    """CA-1, CA-3–CA-5, CA-8, CA-15: una pasada hacia atrás desde la última aprende todas las formas
    (sin abrir la página de fin, que bloquearía Inicio); la pasada hacia delante desde la 1 es la que vale."""
    n = len(esperado.split(" · "))
    acciones = ["retroceder"] * total + (["desplazar"] if desplazamiento else []) + ["avanzar"] * (n - 1)
    traza = _doble(tmp_path, total=total, pagina=total, apaisadas=apaisadas, acciones=acciones)
    segunda = traza[total + desplazamiento:]
    assert _sin_bucle(traza)
    assert " · ".join(p["vista"] for p in segunda) == esperado


@requiere_node
def test_doble_pagina_apaisada_impar_no_reempareja_en_bucle(tmp_path):
    """CA-1, regresión del fallo: la apaisada en la 5 dejaba la 6 alternando con 5+6 sin fin."""
    traza = _doble(tmp_path, total=10, apaisadas=[5], acciones=["avanzar"] * 6)
    assert _sin_bucle(traza), [p["accion"] for p in traza if p["bucle"]]
    assert all(p["eventos"] <= 10 for p in traza)
    assert [p["vista"] for p in traza] == ["1", "2+3", "4", "5", "6+7", "8+9", "10"]


@requiere_node
def test_doble_pagina_retroceder_por_apaisada_impar_no_entra_en_bucle(tmp_path):
    """CA-2 (revisión R1): abriendo en la 10 sin formas conocidas, retroceder no se salta la 5."""
    traza = _doble(tmp_path, total=10, pagina=10, apaisadas=[5], acciones=["retroceder"] * 6)
    assert _sin_bucle(traza)
    assert [p["vista"] for p in traza] == ["10", "8+9", "6+7", "5", "4", "2+3", "1"]


@requiere_node
def test_doble_pagina_apaisada_en_tercera_no_entra_en_bucle(tmp_path):
    """CA-3."""
    traza = _doble(tmp_path, total=10, apaisadas=[3], acciones=["avanzar"] * 6)
    assert _sin_bucle(traza)
    assert [p["vista"] for p in traza] == ["1", "2", "3", "4+5", "6+7", "8+9", "10"]


@requiere_node
def test_doble_pagina_apaisada_par_va_sola(tmp_path):
    """CA-4."""
    traza = _doble(tmp_path, total=10, apaisadas=[4], acciones=["avanzar"] * 5)
    assert _sin_bucle(traza)
    assert [p["vista"] for p in traza] == ["1", "2+3", "4", "5+6", "7+8", "9+10"]


@requiere_node
def test_doble_pagina_portada_va_sola(tmp_path):
    """CA-5: en «Doble», la página 1 se ve sola y el contador lo dice."""
    traza = _doble(tmp_path, total=10)
    assert traza[0]["vista"] == "1"
    assert traza[0]["contador"] == "Página 1 de 10"
    assert traza[0]["pagina"] == "1"


@requiere_node
def test_doble_pagina_forma_nueva_repinta_una_sola_vez(tmp_path):
    """CA-6: sin precarga útil, 6+7 pasa a 6 cuando la 7 resulta apaisada, una vez; luego va la 7."""
    traza = _doble(tmp_path, total=10, apaisadas=[7], precargaSinCarga=True, acciones=["avanzar"] * 4)
    assert _sin_bucle(traza)
    paso = traza[3]
    assert paso["vistas"] == ["6+7", "6"]
    assert paso["vista"] == "6" and paso["contador"] == "Página 6 de 10"
    assert traza[4]["vista"] == "7"


@requiere_node
def test_doble_pagina_load_de_pagina_conocida_no_cambia_nada(tmp_path):
    """CA-7: un `load` repetido de una página ya conocida no cambia la vista ni pide ni guarda."""
    traza = _doble(tmp_path, total=10, apaisadas=[5], acciones=["avanzar", "avanzar", "recargar", "recargar"])
    assert _sin_bucle(traza)
    for paso in traza[3:]:
        assert paso["vistas"] == ["4"] and paso["eventos"] == 0 and paso["posts"] == []


@requiere_node
def test_doble_pagina_desplazar_alterna_y_vuelve(tmp_path):
    """CA-8: 2+3 pasa a 2 sola, las siguientes son 3+4 y 5+6; al volver a pulsar, regresa a 2+3."""
    traza = _doble(tmp_path, total=10, acciones=["avanzar", "desplazar", "avanzar", "avanzar",
                                                   "inicio", "avanzar", "desplazar"])
    assert _sin_bucle(traza)
    assert [p["vista"] for p in traza[1:5]] == ["2+3", "2", "3+4", "5+6"]
    assert traza[-1]["vista"] == "2+3"


@requiere_node
def test_doble_pagina_abre_en_la_vista_que_contiene_el_progreso(tmp_path):
    """CA-9: con el progreso en la 3 se abre en 2+3 y `data-pagina` es 2."""
    traza = _doble(tmp_path, total=10, pagina=3)
    assert traza[0]["vista"] == "2+3"
    assert traza[0]["pagina"] == "2"
    assert traza[0]["contador"] == "Páginas 2–3 de 10"


@requiere_node
def test_doble_pagina_inicio_y_fin(tmp_path):
    """CA-10: Fin muestra la vista con la última página; Inicio, la portada sola."""
    traza = _doble(tmp_path, total=9, pagina=4, acciones=["fin", "inicio"])
    assert _sin_bucle(traza)
    assert traza[1]["vista"] == "8+9"
    assert traza[2]["vista"] == "1"


@requiere_node
def test_doble_pagina_ultima_vista_abre_la_pagina_de_fin(tmp_path):
    """CA-11: avanzar en la vista con la última página abre el fin sin cambiar `data-pagina`."""
    traza = _doble(tmp_path, total=7, pagina=6, acciones=["avanzar", "quedarme"])
    assert traza[0]["vista"] == "6+7"
    assert traza[1]["fin"] is True and traza[1]["pagina"] == "6"
    assert traza[2]["fin"] is False and traza[2]["vista"] == "6+7" and traza[2]["pagina"] == "6"


@requiere_node
def test_doble_pagina_precarga_aprende_la_forma_de_la_siguiente(tmp_path):
    """CA-12: la precarga desde 2+3 aprende que la 4 es apaisada; al avanzar, 4 sola sin paso intermedio."""
    traza = _doble(tmp_path, total=10, apaisadas=[4], acciones=["avanzar", "avanzar"])
    assert traza[1]["vista"] == "2+3"
    assert traza[2]["vistas"] == ["4"]


@requiere_node
def test_doble_pagina_repintar_no_guarda_progreso(tmp_path):
    """CA-13: el re-pintado de CA-6 no envía progreso; el avance, uno, con la página pedida."""
    traza = _doble(tmp_path, total=10, apaisadas=[7], precargaSinCarga=True, acciones=["avanzar"] * 4)
    assert traza[0]["posts"] == []
    assert [p["pagina"] for p in traza[3]["posts"]] == ["6"]  # BL-LECUX9 añade `keepalive` al registro


@requiere_node
def test_doble_pagina_cambiar_de_modo_conserva_las_formas(tmp_path):
    """CA-14: de 6+7 a «Pantalla» se ve la 6; al volver a «Doble», 6+7 sin paso intermedio."""
    traza = _doble(tmp_path, total=10, acciones=["avanzar"] * 3 + ["pantalla", "doble"])
    assert traza[3]["vista"] == "6+7"
    assert traza[4]["vista"] == "6"
    assert traza[5]["vistas"] == ["6+7"]


@requiere_node
def test_doble_pagina_rtl_mismas_vistas(tmp_path):
    """CA-16: en RTL las vistas son las mismas; el orden en pantalla lo invierte el CSS."""
    traza = _doble(tmp_path, total=10, apaisadas=[5], sentido="rtl", acciones=["avanzar"] * 6)
    assert _sin_bucle(traza)
    assert [p["vista"] for p in traza] == ["1", "2+3", "4", "5", "6+7", "8+9", "10"]


# --- BL-LECUX8: Inicio y Fin con el foco en la barra (especificacion-BL-LECUX8-inicio-fin-barra.md)

def _barra(tmp_path, *acciones, **op):
    """Lector en «Pantalla» (salvo que se diga otro modo), 6 páginas, abierto en la 3."""
    op.setdefault("modo", "pantalla")
    op.setdefault("total", 6)
    op.setdefault("pagina", 3)
    return _doble(tmp_path, acciones=list(acciones), **op)


@requiere_node
def test_inicio_y_fin_con_foco_en_la_barra_cambian_de_pagina(tmp_path):
    """CA-1, CA-2 (regresión): Home/End no estaban entre las teclas que atraviesan la barra."""
    traza = _barra(tmp_path, {"tecla": "Home", "foco": "lector-menu-boton"},
                   {"tecla": "End", "foco": "lector-menu-boton"})
    assert traza[1]["pagina"] == "1" and traza[1]["interceptada"]
    assert traza[2]["pagina"] == "6" and traza[2]["interceptada"]


@requiere_node
def test_fin_con_foco_en_el_enlace_volver_va_a_la_ultima(tmp_path):
    """CA-3: el enlace «Volver al número» es de la barra; Fin lleva a la última página."""
    traza = _barra(tmp_path, {"tecla": "End", "foco": "lector-volver"})
    assert traza[1]["pagina"] == "6" and traza[1]["interceptada"]


@requiere_node
def test_inicio_con_el_menu_abierto_no_lo_cierra(tmp_path):
    """CA-4: con «Opciones» abierto y el foco en «Doble página», Inicio va a la 1 y el menú sigue."""
    traza = _barra(tmp_path, "abrirMenu", {"tecla": "Home", "foco": "doble"})
    assert traza[1]["menuAbierto"]
    assert traza[2]["pagina"] == "1" and traza[2]["menuAbierto"]


@requiere_node
def test_inicio_y_fin_en_la_barra_respetan_la_vista_doble(tmp_path):
    """CA-5: en «Doble», Fin y luego Inicio desde la barra muestran la vista de la 10 y la 1."""
    traza = _barra(tmp_path, {"tecla": "End", "foco": "lector-menu-boton"},
                   {"tecla": "Home", "foco": "lector-menu-boton"}, modo="doble", total=10, pagina=4)
    assert _sin_bucle(traza)
    assert traza[1]["vista"] == "10"
    assert traza[2]["vista"] == "1"


@requiere_node
def test_inicio_y_fin_en_un_deslizador_son_nativos(tmp_path):
    """CA-6: en el control de brillo, Inicio/Fin no se interceptan y la página no cambia."""
    traza = _barra(tmp_path, {"tecla": "Home", "foco": "lector-brillo"},
                   {"tecla": "End", "foco": "lector-brillo"})
    assert [(p["pagina"], p["interceptada"]) for p in traza[1:]] == [("3", False), ("3", False)]


@requiere_node
def test_fin_en_el_resumen_de_ayuda_es_nativo(tmp_path):
    """CA-7: en el `summary` «Cómo leer», Fin no se intercepta."""
    traza = _barra(tmp_path, {"tecla": "End", "foco": "lector-ayuda"})
    assert traza[1]["pagina"] == "3" and not traza[1]["interceptada"]


@requiere_node
def test_espacio_en_la_barra_activa_el_boton_y_no_pasa_pagina(tmp_path):
    """CA-8: Espacio con el foco en «Opciones» no se intercepta ni cambia de página."""
    traza = _barra(tmp_path, {"tecla": " ", "foco": "lector-menu-boton"})
    assert traza[1]["pagina"] == "3" and not traza[1]["interceptada"]


@requiere_node
def test_inicio_en_la_barra_con_sentido_rtl_va_a_la_primera(tmp_path):
    """CA-9: el sentido no cambia Inicio: va a la página 1."""
    traza = _barra(tmp_path, {"tecla": "Home", "foco": "lector-menu-boton"}, sentido="rtl")
    assert traza[1]["pagina"] == "1"


# --- BL-LECUX11: la rueda pasa página (especificacion-BL-LECUX11-rueda-pasa-pagina.md)

def _rueda(tmp_path, *acciones, **op):
    op.setdefault("modo", "pantalla")
    op.setdefault("total", 10)
    op.setdefault("pagina", 3)
    return _doble(tmp_path, acciones=list(acciones), **op)


@requiere_node
def test_rueda_pasa_pagina_en_pantalla(tmp_path):
    """CA-1: con zoom 1× en «Pantalla», 100 px de rueda abajo pasan una página y se cancela el evento."""
    traza = _rueda(tmp_path, {"rueda": 100})
    assert traza[1]["pagina"] == "4" and traza[1]["interceptada"]


@requiere_node
def test_rueda_acumula_hasta_el_umbral(tmp_path):
    """CA-2: cinco giros de 20 px seguidos pasan una sola página, al superar 50."""
    traza = _rueda(tmp_path, *[{"rueda": 20, "ms": 10}] * 5)
    assert [p["pagina"] for p in traza[1:]] == ["3", "3", "4", "4", "4"]


@requiere_node
def test_rueda_espera_entre_pasos(tmp_path):
    """CA-3: dos giros a 100 ms pasan una página; a 300 ms, dos."""
    assert _rueda(tmp_path, {"rueda": 100}, {"rueda": 100, "ms": 100})[2]["pagina"] == "4"
    assert _rueda(tmp_path, {"rueda": 100}, {"rueda": 100, "ms": 300})[2]["pagina"] == "5"


@requiere_node
def test_rueda_en_doble_pasa_la_vista(tmp_path):
    """CA-4: en «Doble», desde 2+3 la rueda lleva a 4+5; hacia arriba vuelve."""
    traza = _rueda(tmp_path, {"rueda": 100}, {"rueda": -100}, modo="doble", pagina=2)
    assert [p["vista"] for p in traza] == ["2+3", "4+5", "2+3"]


@requiere_node
def test_rueda_en_ancho_es_nativa(tmp_path):
    """CA-5: en «Ancho» la rueda no cambia de página ni se cancela."""
    traza = _rueda(tmp_path, {"rueda": 100}, modo="ancho")
    assert traza[1]["pagina"] == "3" and not traza[1]["interceptada"]


@requiere_node
def test_rueda_con_zoom_desplaza_la_imagen(tmp_path):
    """CA-6: con zoom > 1× la rueda desplaza la imagen como hoy, sin pasar página."""
    traza = _rueda(tmp_path, "ampliar", {"rueda": 100})
    assert traza[2]["pagina"] == "3" and traza[2]["interceptada"]


@requiere_node
def test_rueda_no_abre_la_pagina_de_fin(tmp_path):
    """CA-7: en la última página la rueda abajo no abre la página de fin."""
    traza = _rueda(tmp_path, {"rueda": 100}, pagina=10)
    assert traza[1]["pagina"] == "10" and not traza[1]["fin"]


@requiere_node
def test_rueda_en_rtl_abajo_es_siguiente(tmp_path):
    """CA-8: en derecha a izquierda, rueda abajo también es la página siguiente."""
    assert _rueda(tmp_path, {"rueda": 100}, sentido="rtl")[1]["pagina"] == "4"


@requiere_node
def test_rueda_normaliza_lineas_a_pixeles(tmp_path):
    """CA-9: en líneas (×16 px), 3 líneas (48 px) no pasan; 4 (64 px) sí."""
    assert _rueda(tmp_path, {"rueda": 3, "lineas": True})[1]["pagina"] == "3"
    assert _rueda(tmp_path, {"rueda": 4, "lineas": True})[1]["pagina"] == "4"


# --- BL-LECUX10: ir a una página por su número (especificacion-BL-LECUX10-ir-a-pagina.md)

@requiere_node
def test_ir_a_pagina_salta_y_cierra_el_menu(tmp_path):
    """CA-1: un número válido salta, cierra «Opciones», devuelve el foco y guarda el progreso."""
    traza = _doble(tmp_path, modo="pantalla", total=20, pagina=3, acciones=["abrirMenu", {"ir": "15"}])
    paso = traza[2]
    assert paso["pagina"] == "15" and paso["interceptada"]
    assert not paso["menuAbierto"] and paso["focoEnLienzo"]
    assert [p["pagina"] for p in paso["posts"]] == ["15"]


@requiere_node
def test_ir_a_pagina_en_doble_muestra_la_vista_que_la_contiene(tmp_path):
    """CA-2: en «Doble», ir a la 7 muestra la vista 6+7."""
    traza = _doble(tmp_path, modo="doble", total=10, pagina=1, acciones=["abrirMenu", {"ir": "7"}])
    assert traza[2]["vista"] == "6+7"


@requiere_node
@pytest.mark.parametrize("valor", ["0", "21", "abc", "", "4.5"])
def test_ir_a_pagina_rechaza_valores_fuera_de_rango(tmp_path, valor):
    """CA-3: un valor que no es una página válida no salta y lo explica."""
    traza = _doble(tmp_path, modo="pantalla", total=20, pagina=3, acciones=["abrirMenu", {"ir": valor}])
    paso = traza[2]
    assert paso["pagina"] == "3" and paso["menuAbierto"] and paso["posts"] == []
    assert paso["anuncio"] == "Escribe un número de página entre 1 y 20."


@requiere_node
def test_ir_a_pagina_muestra_la_actual_al_abrir_opciones(tmp_path):
    """CA-4: al abrir «Opciones», el campo vale la página actual."""
    traza = _doble(tmp_path, modo="pantalla", total=20, pagina=9, acciones=["abrirMenu"])
    assert traza[1]["valorIr"] == "9"


@requiere_node
def test_ir_a_la_misma_pagina_no_guarda(tmp_path):
    """CA-5: ir a la página en la que ya se está cierra el menú sin guardar nada."""
    traza = _doble(tmp_path, modo="pantalla", total=20, pagina=3, acciones=["abrirMenu", {"ir": "3"}])
    assert traza[2]["pagina"] == "3" and traza[2]["posts"] == [] and not traza[2]["menuAbierto"]


@requiere_node
def test_ir_a_pagina_error_visible_se_limpia_al_escribir(tmp_path):
    """R1 (CA-3, CA-7): el aviso se ve en la ayuda del campo, lo marca no válido y se limpia al escribir."""
    traza = _doble(tmp_path, modo="pantalla", total=20, pagina=3,
                   acciones=["abrirMenu", {"ir": "25"}, "escribirIr"])
    error, limpio = traza[2], traza[3]
    assert error["ayudaIr"] == "Escribe un número de página entre 1 y 20."
    assert error["campoInvalido"] == "true"
    assert limpio["ayudaIr"] == "De 1 a 20." and limpio["campoInvalido"] is None


# --- BL-LECUX9: guardar el progreso al cerrar u ocultar (especificacion-BL-LECUX9-progreso-keepalive.md)

def _progreso(tmp_path, *acciones, respuestas=()):
    """Lector en «Pantalla», 10 páginas, abierto en la 3; devuelve los `POST` de cada acción."""
    traza = _doble(tmp_path, modo="pantalla", total=10, pagina=3, acciones=list(acciones),
                   respuestas=list(respuestas))
    return [p["posts"] for p in traza[1:]]


@requiere_node
def test_guardar_progreso_usa_keepalive(tmp_path):
    """CA-1: pasar página envía el progreso con `keepalive`."""
    assert _progreso(tmp_path, "avanzar") == [[{"pagina": "4", "keepalive": True}]]


@requiere_node
def test_ocultar_la_pestana_reenvia_la_pagina_sin_confirmar(tmp_path):
    """CA-2 (regresión): sin confirmar el guardado, ocultar la pestaña lo envía otra vez."""
    posts = _progreso(tmp_path, "avanzar", "ocultar", respuestas=["pendiente"])
    assert posts[1] == [{"pagina": "4", "keepalive": True}]


@requiere_node
def test_ocultar_con_la_pagina_confirmada_no_envia_nada(tmp_path):
    """CA-3, CA-4: con la página confirmada (o recién abierta) ocultar no envía nada."""
    assert _progreso(tmp_path, "avanzar", "ocultar")[1] == []
    assert _progreso(tmp_path, "ocultar") == [[]]


@requiere_node
def test_ocultar_y_descargar_seguidos_envian_una_vez(tmp_path):
    """CA-5: `visibilitychange` oculto y `pagehide` seguidos envían un solo guardado más."""
    posts = _progreso(tmp_path, "avanzar", "ocultar", "descargar", respuestas=["pendiente", "pendiente"])
    assert len(posts[1]) + len(posts[2]) == 1


@requiere_node
def test_ocultar_tras_un_guardado_fallido_lo_reintenta(tmp_path):
    """CA-6: si el guardado falló, ocultar la pestaña lo reintenta."""
    posts = _progreso(tmp_path, "avanzar", "ocultar", respuestas=["falla"])
    assert posts[1] == [{"pagina": "4", "keepalive": True}]


# --- BL-LECUX14: sombra de pliegue (especificacion-BL-LECUX14-sombra-de-pliegue.md)

@requiere_node
def test_doble_pagina_marca_las_paginas_visibles(tmp_path):
    """CA-1, CA-2: `data-visibles` es 2 con pareja y 1 con portada, apaisada o «Pantalla»."""
    traza = _doble(tmp_path, total=10, apaisadas=[5], pagina=1, acciones=["avanzar", "avanzar", "avanzar", "pantalla"])
    assert [(p["vista"], p["visibles"]) for p in traza] == [
        ("1", "1"), ("2+3", "2"), ("4", "1"), ("5", "1"), ("5", "1")]


# --- BL-LECUX12: ajustes de imagen por serie (especificacion-BL-LECUX12-imagen-por-serie.md)

HARNESS_IMAGEN_SERIE = HARNESS_IMAGEN.split("const con = run(true);", 1)[0].replace(
    'function run(conStorage) {', 'function run(conStorage, serie, previo) {').replace(
    '    progresoUrl: "/prog", sentidoUrl: "/sent", volver: "/volver" };\n  const store = new Map();',
    '    progresoUrl: "/prog", sentidoUrl: "/sent", volver: "/volver" };\n'
    '  if (serie) root.dataset.serie = serie;\n'
    '  const store = new Map(Object.entries(previo || {}));') + r"""
const op = JSON.parse(process.argv[3]);
const l = run(true, op.serie, op.store);
for (const [accion, valor] of op.acciones || []) {
  if (accion === "reset") l.fire(l.els["lector-imagen-reset"], "click");
  else { l.els["lector-" + accion].value = String(valor); l.fire(l.els["lector-" + accion], "input"); }
}
process.stdout.write(JSON.stringify({
  brillo: l.els["lector-brillo"].value, contraste: l.els["lector-contraste"].value,
  filtro: l.els["lector-paginas"].style.filter, store: Object.fromEntries(l.store) }));
"""

GENERAL = "zascarr.lector.imagen"


def _clave(serie):
    return f"zascarr.lector.imagen.serie.{serie}"


def _ajustes(brillo=0, contraste=0, sepia=False, invertir=False):
    return json.dumps({"brillo": brillo, "contraste": contraste, "sepia": sepia, "invertir": invertir})


def _imagen(tmp_path, serie="A", store=None, acciones=()):
    harness = tmp_path / "imagen-serie.js"
    harness.write_text(HARNESS_IMAGEN_SERIE, encoding="utf-8")
    op = {"serie": serie, "store": store or {}, "acciones": [list(a) for a in acciones]}
    r = subprocess.run(["node", str(harness), str(JS), json.dumps(op)], capture_output=True,
                       text=True, timeout=30, check=True)
    return json.loads(r.stdout)


@requiere_node
def test_imagen_se_recuerda_por_serie(tmp_path):
    """CA-1: los ajustes guardados de la serie se aplican al abrir."""
    r = _imagen(tmp_path, store={_clave("A"): _ajustes(brillo=20)})
    assert r["brillo"] == "20" and "brightness(1.2)" in r["filtro"]


@requiere_node
def test_imagen_sin_ajustes_de_serie_usa_los_generales(tmp_path):
    """CA-2: sin ajustes de la serie, valen los generales heredados."""
    r = _imagen(tmp_path, serie="B", store={GENERAL: _ajustes(contraste=-10)})
    assert r["contraste"] == "-10"


@requiere_node
def test_cambiar_imagen_escribe_solo_la_serie(tmp_path):
    """CA-3: un cambio se guarda en la clave de la serie y la general no cambia."""
    general = _ajustes(contraste=-10)
    r = _imagen(tmp_path, serie="B", store={GENERAL: general}, acciones=[("brillo", 15)])
    assert json.loads(r["store"][_clave("B")])["brillo"] == 15
    assert r["store"][GENERAL] == general


@requiere_node
def test_imagen_de_otra_serie_no_se_aplica(tmp_path):
    """CA-4: los ajustes de la serie A no se aplican a la B."""
    r = _imagen(tmp_path, serie="B", store={_clave("A"): _ajustes(brillo=20)})
    assert r["brillo"] == "0" and r["filtro"] == "none"


@requiere_node
def test_restablecer_imagen_deja_la_serie_neutra(tmp_path):
    """CA-5: «Restablecer imagen» deja la serie neutra aunque haya ajustes generales."""
    r = _imagen(tmp_path, serie="B", store={GENERAL: _ajustes(sepia=True)}, acciones=[("reset", None)])
    assert r["filtro"] == "none"
    assert json.loads(r["store"][_clave("B")]) == json.loads(_ajustes())
    reabierto = _imagen(tmp_path, serie="B", store=r["store"])
    assert reabierto["filtro"] == "none"


@requiere_node
def test_imagen_de_serie_se_acota(tmp_path):
    """CA-6: un brillo guardado fuera de rango se acota a 40."""
    r = _imagen(tmp_path, store={_clave("A"): _ajustes(brillo=999)})
    assert r["brillo"] == "40"


# --- BL-LECUX15: «Ajustar al ancho» (especificacion-BL-LECUX15-ajustar-al-ancho.md)

CSS = RAIZ / "src" / "zascarr" / "static" / "web.css"
PLANTILLA = RAIZ / "src" / "zascarr" / "web" / "templates" / "lector.html"


def _reglas(selector):
    """Declaraciones de todas las reglas de `web.css` cuyo selector es exactamente `selector`."""
    css = re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.S)
    declaraciones = {}
    for selectores, cuerpo in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if selector not in [" ".join(s.split()) for s in selectores.split(",")]:
            continue
        for trozo in cuerpo.split(";"):
            propiedad, _, valor = trozo.partition(":")
            if valor:
                declaraciones[propiedad.strip()] = valor.strip()
    return declaraciones


def test_ancho_css_ocupa_el_ancho_y_desplaza():
    """CA-1: en «Ancho» la página no tiene tope de alto y la zona de páginas se desplaza."""
    pagina = _reglas('.lector-escena[data-modo="ancho"] .lector-pagina')
    assert pagina.get("width") == "100%" and pagina.get("max-height") == "none"
    assert pagina.get("height") == "auto" and pagina.get("margin-block") == "auto"
    zona = _reglas('.lector-escena[data-modo="ancho"] .lector-paginas')
    assert zona.get("overflow-y") == "auto" and zona.get("overflow-x") == "hidden"
    assert zona.get("overscroll-behavior") == "contain"
    assert zona.get("touch-action") == "pan-y pinch-zoom"
    assert zona.get("align-items") == "flex-start"
    # La segunda imagen, oculta fuera de «Doble», no puede ocupar sitio al medir el 100 %.
    assert _reglas('.lector-escena .lector-pagina[hidden]').get("display") == "none"
    assert "calc(" in _reglas('.lector-escena[data-modo="ancho"] .lector-flecha-siguiente').get("right", "")


def test_ancho_css_no_toca_pantalla_ni_doble():
    """CA-2: «Pantalla», «Doble» y el recorte del lienzo siguen como estaban."""
    tope = {"max-height": "100dvh"}
    assert _reglas('.lector-escena[data-modo="pantalla"] .lector-pagina') == {"max-width": "100%", **tope}
    assert _reglas('.lector-escena[data-modo="doble"] .lector-pagina') == {"max-width": "49%", **tope}
    assert _reglas(".lector-lienzo").get("overflow") == "hidden"


def _ancho(tmp_path, *acciones, **op):
    op.setdefault("modo", "ancho")
    op.setdefault("alto", 2000)  # 800 visibles: 1200 px por debajo
    return _rueda(tmp_path, *acciones, **op)


def _tecla(tecla, foco="lector-lienzo", **extra):
    return {"tecla": tecla, "foco": foco, **extra}


@requiere_node
@pytest.mark.parametrize("cambio", [
    "avanzar", "retroceder", "inicio", "fin", {"ir": "7"},
    {"toque": [900, 400]}, {"toque": [500, 400, -200, 0]},
])
def test_ancho_cada_pagina_empieza_arriba(tmp_path, cambio):
    """CA-3: cualquier cambio de página deja la zona arriba."""
    traza = _ancho(tmp_path, {"desplaza": 600}, cambio)
    assert traza[1]["posicion"] == 600
    assert traza[2]["pagina"] != "3" and traza[2]["posicion"] == 0


@requiere_node
def test_ancho_entrar_y_volver_del_fin_empieza_arriba(tmp_path):
    """CA-4: entrar en «Ancho» y volver de la página de fin dejan la zona arriba."""
    entrar = _ancho(tmp_path, {"desplaza": 600}, "pantalla", "ancho")
    assert entrar[3]["posicion"] == 0
    vuelta = _ancho(tmp_path, {"desplaza": 1200}, _tecla(" "), "quedarme", pagina=10)
    assert vuelta[2]["fin"] and not vuelta[3]["fin"] and vuelta[3]["posicion"] == 0


@requiere_node
def test_ancho_repintar_conserva_la_posicion(tmp_path):
    """CA-5: volver a cargar la imagen o abrir Opciones no mueve la posición."""
    traza = _ancho(tmp_path, {"desplaza": 600}, "recargar", "abrirMenu")
    assert [p["posicion"] for p in traza[1:]] == [600, 600, 600]


@requiere_node
def test_ancho_rueda_abajo_del_todo_no_pasa(tmp_path):
    """CA-6: abajo del todo, la rueda sigue siendo nativa y no cambia de página."""
    traza = _ancho(tmp_path, {"desplaza": 1200}, {"rueda": 500}, {"rueda": 500})
    assert traza[3]["pagina"] == "3" and not traza[3]["interceptada"] and not traza[3]["fin"]


@requiere_node
@pytest.mark.parametrize("flecha", ["lector-anterior", "lector-siguiente"])
def test_ancho_rueda_sobre_la_flecha_desplaza(tmp_path, flecha):
    """CA-7: las flechas cuelgan del lienzo; la rueda sobre ellas también baja por la página."""
    traza = _ancho(tmp_path, {"rueda": 100, "sobre": flecha})
    assert traza[1]["posicion"] == 100 and traza[1]["pagina"] == "3" and traza[1]["interceptada"]


@requiere_node
@pytest.mark.parametrize("foco", ["lector-lienzo", "lector-paginas", "lector-siguiente"])
def test_ancho_flechas_verticales_desplazan(tmp_path, foco):
    """CA-8: ↓ y ↑ desplazan un 15 % del alto visible y nunca cambian de página."""
    traza = _ancho(tmp_path, _tecla("ArrowDown", foco), _tecla("ArrowDown", foco),
                   _tecla("ArrowUp", foco), _tecla("ArrowUp", foco), _tecla("ArrowUp", foco))
    assert [p["posicion"] for p in traza[1:]] == [120, 240, 120, 0, 0]
    assert all(p["pagina"] == "3" and p["interceptada"] for p in traza[1:])


@requiere_node
@pytest.mark.parametrize("tecla", [" ", "PageDown"])
def test_ancho_espacio_y_avpag_desplazan_y_luego_avanzan(tmp_path, tecla):
    """CA-9: bajan un 90 % y solo abajo del todo avanzan; en la última, abren la página de fin."""
    traza = _ancho(tmp_path, _tecla(tecla), _tecla(tecla), _tecla(tecla))
    assert [(p["pagina"], p["posicion"]) for p in traza[1:]] == [("3", 720), ("3", 1200), ("4", 0)]
    ultima = _ancho(tmp_path, {"desplaza": 1199}, _tecla(tecla), pagina=10)  # 2 px de holgura
    assert ultima[2]["fin"]
    entera = _ancho(tmp_path, _tecla(tecla), alto=800)
    assert entera[1]["pagina"] == "4"


@requiere_node
@pytest.mark.parametrize("accion", [_tecla(" ", shift=True), _tecla("PageUp")])
def test_ancho_retroceso_desplaza_y_luego_retrocede(tmp_path, accion):
    """CA-10: lo mismo hacia arriba; la página anterior empieza arriba."""
    traza = _ancho(tmp_path, {"desplaza": 1000}, accion, accion, accion)
    assert [(p["pagina"], p["posicion"]) for p in traza[2:]] == [("3", 280), ("3", 0), ("2", 0)]


@requiere_node
@pytest.mark.parametrize("sentido", ["ltr", "rtl"])
def test_ancho_flechas_horizontales_cambian_de_pagina(tmp_path, sentido):
    """CA-11: ← →, Inicio y Fin cambian de página aunque no se esté abajo."""
    traza = _ancho(tmp_path, "avanzar", "retroceder", "fin", "inicio", sentido=sentido)
    assert [p["pagina"] for p in traza[1:]] == ["4", "3", "10", "1"]


@requiere_node
def test_ancho_gestos_pasan_pagina(tmp_path):
    """CA-12: deslizar en horizontal y tocar un lateral pasan página; arrastrar en vertical no."""
    traza = _ancho(tmp_path, {"toque": [500, 600, 10, -300], "durante": 300},
                   {"toque": [500, 400, -200, 20]}, {"toque": [100, 400]}, {"toque": [500, 400]})
    assert [p["pagina"] for p in traza[1:]] == ["3", "4", "3", "3"]
    assert traza[4]["chrome"] != traza[3]["chrome"]


@requiere_node
def test_ancho_toque_que_frena_no_pasa(tmp_path):
    """CA-13: un toque justo después de desplazarse (inercia) o mientras se desplaza no hace nada."""
    traza = _ancho(tmp_path, {"desplaza": 300}, {"toque": [900, 400], "ms": 100},
                   {"toque": [500, 400], "durante": 5}, {"toque": [900, 400], "ms": 200})
    assert [p["pagina"] for p in traza[2:]] == ["3", "3", "4"]
    assert traza[3]["chrome"] == traza[1]["chrome"]
    # El regreso arriba al pasar página lo hace el lector: no cuenta como inercia.
    seguidos = _ancho(tmp_path, {"desplaza": 300}, {"toque": [900, 400]}, {"toque": [900, 400], "ms": 50})
    assert seguidos[3]["pagina"] == "5"


@requiere_node
@pytest.mark.parametrize("modo", ["pantalla", "doble"])
def test_pantalla_y_doble_teclado_sin_cambios(tmp_path, modo):
    """CA-14: fuera de «Ancho», Espacio y AvPág avanzan al momento y ↑/↓ no se interceptan."""
    traza = _ancho(tmp_path, _tecla("ArrowDown"), _tecla("ArrowUp"), _tecla(" "), _tecla("PageDown"),
                   modo=modo, alto=800)
    assert not traza[1]["interceptada"] and not traza[2]["interceptada"]
    assert int(traza[1]["pagina"]) < int(traza[3]["pagina"]) < int(traza[4]["pagina"])


@requiere_node
def test_ancho_con_zoom_como_hoy(tmp_path):
    """CA-15: ampliada, ↑/↓ no se interceptan, Espacio avanza y la rueda mueve la imagen."""
    traza = _ancho(tmp_path, "ampliar", _tecla("ArrowDown"), {"rueda": 100}, _tecla(" "))
    assert not traza[2]["interceptada"] and traza[2]["posicion"] == 0
    assert traza[3]["interceptada"] and traza[3]["posicion"] == 0
    assert traza[4]["pagina"] == "4"


def test_ancho_ayuda_explica_el_desplazamiento():
    """CA-16: «Cómo leer» dice cómo se baja por la página en «Ajustar al ancho»."""
    texto = " ".join(PLANTILLA.read_text(encoding="utf-8").split())
    assert ("En «Ajustar al ancho», recorre la página con la rueda, el dedo o las teclas <kbd>↑</kbd> y "
            "<kbd>↓</kbd>; el espacio avanza por la página y, al llegar al final, pasa a la siguiente.") in texto
