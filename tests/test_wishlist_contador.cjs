// Ejecutar con: node --test tests/test_wishlist_contador.cjs
// Ejercita el JavaScript real de Deseados con un DOM mínimo.
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

const raiz = join(__dirname, "..");
const codigo = readFileSync(join(raiz, "src/zascarr/static/wishlist-tanda.js"), "utf8");

function ejecutar(n) {
  const añadir = (nombre, fn) => { (nombre.__eventos ??= []).push(fn); };
  const nodo = (extra = {}) => {
    const elemento = {
      dataset: {}, hidden: false, textContent: "", disabled: false,
      __eventos: [],
      addEventListener(nombre, fn) { añadir(elemento, fn); },
      ...extra,
    };
    return elemento;
  };
  const inputs = Array.from({ length: n }, () => ({ checked: false, disabled: false }));
  const lista = nodo({ id: "wishlist-list" });
  lista.querySelectorAll = () => inputs;
  const formulario = nodo({ id: "form-lote", dataset: { maxLote: "8" } });
  const busqueda = nodo({ id: "busqueda-lote" });
  const controles = nodo({ id: "seleccion-lote" });
  const marcar = nodo({ id: "marcar-lote" });
  const desmarcar = nodo({ id: "desmarcar-lote" });
  const estado = nodo({ id: "estado-seleccion-lote" });
  const porId = {
    "wishlist-list": lista,
    "form-lote": formulario,
    "busqueda-lote": busqueda,
    "seleccion-lote": controles,
    "marcar-lote": marcar,
    "desmarcar-lote": desmarcar,
    "estado-seleccion-lote": estado,
  };
  const document = { getElementById: (id) => porId[id] };
  const window = { addEventListener() {} };
  class MutationObserver {
    constructor() {}
    observe() {}
  }
  vm.runInNewContext(codigo, { document, window, MutationObserver, console });
  return { inputs, estado, marcar, formulario, busqueda };
}

test("con cuatro deseos el contador no inventa un total de ocho", () => {
  const { estado, marcar } = ejecutar(4);
  assert.equal(estado.textContent, "0 de 4 seleccionados.");
  assert.equal(marcar.textContent, "Marcar todos");
});

test("con más de ocho el tope sigue siendo ocho", () => {
  const { estado, marcar } = ejecutar(10);
  assert.equal(estado.textContent, "0 de 8 seleccionados.");
  assert.equal(marcar.textContent, "Marcar hasta 8");
});
