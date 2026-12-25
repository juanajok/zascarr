// BL-UX32, contrato 3 (E10): el script REAL de /estado no repinta lo que no cambia y no cierra lo abierto.
// Lo lanza tests/test_estado_ux32.py con `node --test` desde la raíz del repo.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const plantilla = fs.readFileSync('src/zascarr/web/templates/estado.html', 'utf8');
const script = [...plantilla.matchAll(/<script>([\s\S]*?)<\/script>/g)]
  .map((m) => m[1]).find((s) => s.includes('function renderHealth'));

class El {
  constructor(tag) {
    this.tag = tag; this.className = ''; this.children = []; this._texto = ''; this.open = false;
    const clases = new Set();
    this.classList = { add: (c) => clases.add(c), remove: (c) => clases.delete(c), contains: (c) => clases.has(c) };
  }
  set textContent(v) { this._texto = String(v); this.children = []; }
  get textContent() { return this._texto; }
  set innerHTML(v) { this._html = String(v); this.children = []; }
  get innerHTML() { return this._html || ''; }
  appendChild(c) { this.children.push(c); return c; }
  append(...cs) { this.children.push(...cs); }
}

function pagina() {
  const porId = {};
  const el = (id) => (porId[id] = porId[id] || new El(id));
  const contexto = {
    window: {}, URL, Date, JSON, Object, console,
    document: { getElementById: el, createElement: (t) => new El(t) },
    fetch: async () => { throw new Error('sin red'); },
    setInterval: () => 0,
  };
  contexto.window.location = { origin: 'http://prueba' };
  vm.createContext(contexto);
  // Sin el arranque: la prueba decide qué respuestas llegan.
  vm.runInContext(script.replace(/\n {2}poll\(\);[\s\S]*$/, '\n'), contexto);
  return { el, contexto, pintar: (d) => contexto.renderHealth(JSON.parse(JSON.stringify(d))) };
}

const SALUD = {
  status: 'degraded', version: '1.0',
  checks: { database: 'ok', transmission: 'ok', amule: 'ok', vpn: 'unknown', backup: 'ok', restore: 'no_record', disk: 'ok' },
  warnings: { vpn: 'fichero ausente', restore: 'sin registro' },
};
const detalle = (p, i) => p.el('warnings-list').children[i].children.find((c) => c.tag === 'details');

test('con la misma respuesta se conservan los nodos y lo abierto', () => {
  const p = pagina();
  p.pintar(SALUD);
  const [fila, aviso] = [p.el('checks').children[0], p.el('warnings-list').children[0]];
  detalle(p, 0).open = true;
  p.el('footer').textContent = 'vieja';
  p.pintar(SALUD);
  assert.equal(p.el('checks').children[0], fila);
  assert.equal(p.el('warnings-list').children[0], aviso);
  assert.equal(detalle(p, 0).open, true);
  assert.match(p.el('footer').textContent, /Última comprobación/);
});

test('con otra respuesta se repinta', () => {
  const p = pagina();
  p.pintar(SALUD);
  const fila = p.el('checks').children[0];
  p.pintar({ ...SALUD, checks: { ...SALUD.checks, disk: 'error' } });
  assert.notEqual(p.el('checks').children[0], fila);
  assert.match(p.el('checks').children[6].innerHTML, /Sin espacio suficiente/);
});

test('si cambia otra cosa, lo abierto sigue abierto y lo cerrado, cerrado', () => {
  const p = pagina();
  p.pintar(SALUD);
  detalle(p, 0).open = true;
  p.pintar({ ...SALUD, warnings: { ...SALUD.warnings, vpn: 'estado stale (412s sin refrescar)' } });
  assert.equal(detalle(p, 0).children[1].textContent, 'estado stale (412s sin refrescar)');
  assert.equal(detalle(p, 0).open, true);
  assert.equal(detalle(p, 1).open, false);
});

test('al volver de una actualización se quita «Actualizando…» aunque nada haya cambiado', () => {
  const p = pagina();
  p.pintar(SALUD);
  p.contexto.window.zascarrActualizando = () => true;
  p.pintar({ status: 'unreachable' });
  assert.equal(p.el('summary-label').textContent, 'Actualizando…');
  p.pintar(SALUD);
  assert.equal(p.el('summary-label').textContent, 'Atención');
});
