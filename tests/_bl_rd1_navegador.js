// Ensayo de teclado local: app con datos sintéticos, red interna y sin dependencias nuevas.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');

(async () => {
  const base = 'http://rd1-app:8000';
  let fixture;
  for (let intento = 0; intento < 60; intento++) {
    try {
      const respuesta = await fetch(`${base}/_fixture`);
      if (respuesta.ok) { fixture = await respuesta.json(); break; }
    } catch (_) { /* El servidor aún no está listo. */ }
    await new Promise(resolve => setTimeout(resolve, 500));
  }
  assert.ok(fixture, 'El servidor sintético no respondió');
  const browser = await chromium.launch({ headless: true });
  try {
    for (const ancho of [360, 1280]) {
      const page = await browser.newPage({ viewport: { width: ancho, height: 800 } });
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
