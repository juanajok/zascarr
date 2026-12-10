const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const js = fs.readFileSync('src/zascarr/static/tema.js', 'utf8');
function iniciar(valor, bloqueado = false) {
  const attrs = {}; const eventos = {}; const select = { value: '', hidden: true, addEventListener: (n, f) => eventos[n] = f };
  const wrapper = { hidden: true, querySelector: () => select };
  const root = { setAttribute: (n, v) => attrs[n] = v, removeAttribute: n => delete attrs[n] };
  const localStorage = { getItem: () => { if (bloqueado) throw Error(); return valor; }, setItem: (_, v) => { if (bloqueado) throw Error(); valor = v; }, removeItem: () => { if (bloqueado) throw Error(); valor = null; } };
  const document = { documentElement: root, addEventListener: (_, f) => f(), querySelectorAll: () => [wrapper] };
  vm.runInNewContext(js, { document, localStorage });
  return { attrs, select, wrapper, cambiar(v) { select.value = v; eventos.change(); }, guardado: () => valor };
}
test('la elección guardada se aplica antes de mostrar la página', () => { const s = iniciar('oscuro'); assert.equal(s.attrs['data-tema'], 'oscuro'); assert.equal(s.select.value, 'oscuro'); assert.equal(s.wrapper.hidden, false); });
test('cambiar tema se guarda y el modo dispositivo elimina la elección', () => { const s = iniciar(null); s.cambiar('claro'); assert.equal(s.attrs['data-tema'], 'claro'); assert.equal(s.guardado(), 'claro'); s.cambiar('auto'); assert.equal(s.attrs['data-tema'], undefined); assert.equal(s.guardado(), null); });
test('el bloqueo de almacenamiento no impide cambiar de tema', () => { const s = iniciar(null, true); s.cambiar('oscuro'); assert.equal(s.attrs['data-tema'], 'oscuro'); });
test('valores guardados desconocidos vuelven al modo dispositivo', () => { const s = iniciar('invalido'); assert.equal(s.attrs['data-tema'], undefined); assert.equal(s.select.value, 'auto'); });
