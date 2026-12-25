// Ensayo de teclado local: app con datos sintéticos, red interna y sin dependencias nuevas.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');

async function comprobarSeleccionSinDesplazamiento(page, base, serie) {
  await page.goto(`${base}/ui/pendientes/carpetas/asistente/vinculacion?clave=Flash-scroll&series_id=${serie}`);
  await page.getByRole('button', { name: 'Cambiar selección' }).click();
  const casillas = page.getByRole('checkbox');
  const primera = casillas.nth(10);
  const siguiente = casillas.nth(11);
  await primera.evaluate(elemento => elemento.scrollIntoView({ block: 'center', behavior: 'instant' }));
  const posicion = await page.evaluate(() => window.scrollY);
  assert.ok(posicion > 0, 'La lista debe requerir desplazamiento');
  const revisiones = [];
  page.on('request', request => {
    if (new URL(request.url()).pathname.endsWith('/vinculacion/revisar')) revisiones.push(request);
  });
  await primera.check();
  assert.equal(await page.evaluate(() => window.scrollY), posicion);
  assert.equal(await siguiente.evaluate(elemento => {
    const { top, bottom } = elemento.getBoundingClientRect();
    return top >= 0 && bottom <= window.innerHeight;
  }), true, 'La siguiente casilla debe seguir a la vista');
  await siguiente.focus();
  await page.keyboard.press('Space');
  assert.equal(await page.evaluate(() => window.scrollY), posicion);
  assert.equal(await siguiente.evaluate(elemento => elemento === document.activeElement), true);
  assert.equal(await primera.isChecked(), true);
  assert.equal(await siguiente.isChecked(), true);
  assert.equal(revisiones.length, 0, 'Marcar casillas no vuelve a pedir la revisión');
  await page.getByRole('button', { name: 'Actualizar propuesta' }).click();
  await page.getByRole('button', { name: 'Vincular 2 archivos' }).waitFor();
  assert.equal(revisiones.length, 1);
}

(async () => {
  const base = process.env.ZASCARR_RD1_BROWSER_URL || 'http://rd1-app:8000';
  let fixture;
  for (let intento = 0; intento < 60; intento++) {
    try {
      const respuesta = await fetch(`${base}/_fixture`);
      if (respuesta.ok) { fixture = await respuesta.json(); break; }
    } catch (_) { /* El servidor aún no está listo. */ }
    await new Promise(resolve => setTimeout(resolve, 500));
  }
  assert.ok(fixture, 'El servidor sintético no respondió');
  const browser = await chromium.launch({ headless: true, executablePath: process.env.ZASCARR_RD1_CHROME });
  try {
    for (const ancho of [360, 1280]) {
      const page = await browser.newPage({ viewport: { width: ancho, height: 800 } });
      await comprobarSeleccionSinDesplazamiento(page, base, fixture.series_id);
      await page.goto(`${base}/ui/pendientes/carpetas/asistente/vinculacion?clave=Flash&series_id=${fixture.series_id}`);
      // Intro dentro del número no debe activar el primer botón masivo ni añadir una marca.
      await page.getByRole('button', { name: 'Revisar Flash 01.cbz' }).click();
      const numeroSinMarcar = page.locator(`#n-${fixture.file_id}`);
      await numeroSinMarcar.waitFor();
      const marca = page.locator(`#marca-${fixture.file_id}`);
      assert.equal(await marca.isChecked(), false);
      assert.equal(await page.getByText('En la última revisión:', { exact: false }).isVisible(), true);
      assert.equal(await page.getByText('los recuentos y las etiquetas, la última revisión', { exact: false }).isVisible(), true);
      await marca.check();
      await page.getByRole('button', { name: 'Desmarcar todos' }).click();
      await page.locator('[data-accion="desmarcar_todos"]').waitFor();
      assert.equal(await marca.isChecked(), false);
      await numeroSinMarcar.fill('2');
      await numeroSinMarcar.press('Enter');
      await page.locator('#vinc-resumen').waitFor();
      assert.equal(await page.locator('#revision input[name="token"]').count(), 0,
        'Intro en un número sin marcar no debe preparar una vinculación');
      await page.getByRole('button', { name: 'Revisar Flash 01.cbz' }).focus();
      await page.keyboard.press('Enter');
      await page.locator(`#marca-${fixture.file_id}`).waitFor();
      await page.waitForFunction(id => document.activeElement?.id === `marca-${id}`, fixture.file_id);
      await page.keyboard.press('Space');
      await page.locator('button.btn[name="vista"][value="resumen"]').focus();
      await page.keyboard.press('Enter');
      await page.getByRole('button', { name: 'Vincular 1 archivo' }).waitFor();
      await page.waitForFunction(() => document.activeElement?.id === 'vinc-resumen');
      assert.ok(await page.locator('#revision [role="status"]').count());
      await page.getByRole('button', { name: 'Cambiar selección' }).focus();
      await page.keyboard.press('Enter');
      const numero = page.locator(`#n-${fixture.file_id}`);
      await numero.waitFor();
      await page.waitForFunction(() => document.activeElement?.id === 'vinc-contexto');
      await numero.fill('999');
      await page.locator('button.btn[name="vista"][value="resumen"]').focus();
      await page.keyboard.press('Enter');
      await page.getByRole('alert').waitFor();
      await page.waitForFunction(() => document.activeElement?.getAttribute('role') === 'alert');
      assert.equal(await page.locator('#revision input[name="token"]').count(), 0);
      await page.goto(`${base}/ui/pendientes/carpetas/asistente/vinculacion?clave=Flash&series_id=${fixture.series_id}&preparar=1`);
      await page.getByRole('button', { name: 'Vincular 1 archivo' }).waitFor();
      await page.route('**/vinculacion/revisar', route => route.abort());
      const interrumpida = page.waitForEvent('requestfailed');
      await page.getByRole('button', { name: 'Cambiar selección' }).click();
      await interrumpida;
      await page.waitForFunction(() => document.querySelector('#revision')?.classList.contains('pendiente'), null, { timeout: 3000 });
      assert.equal(await page.locator('#revision .lote-listo').isVisible(), false,
        'Una revisión interrumpida no puede dejar visible la confirmación anterior');
      assert.equal(await page.getByText('No se pudo actualizar la revisión.', { exact: false }).isVisible(), true);
      console.log(`Teclado y foco: ${ancho}px OK`);
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
