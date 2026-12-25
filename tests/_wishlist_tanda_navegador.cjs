// Ejecutar con node --test y Playwright disponible, desde la raíz del proyecto.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { join } = require("node:path");
const { after, before, test } = require("node:test");
const { chromium } = require("playwright");

const origen = "http://deseados.test";
let muestras;
let navegador;

before(async () => {
  const salida = execFileSync(process.env.PYTHON || "python", ["-m", "tests._wishlist_tanda_fixture"], { encoding: "utf8" });
  muestras = JSON.parse(salida.trimEnd().split("\n").at(-1));
  navegador = await chromium.launch({ executablePath: process.env.CHROME });
});
after(async () => navegador?.close());

async function abrir(t, muestra, width = 1280) {
  const pagina = await navegador.newPage({ viewport: { width, height: 800 } });
  t.after(() => pagina.close());
  const envios = [];
  await pagina.route("**/*", async ruta => {
    const url = new URL(ruta.request().url());
    if (url.origin !== origen) return ruta.abort();
    if (url.pathname === "/ui/wishlist") return ruta.fulfill({ contentType: "text/html", body: muestras[muestra] });
    if (url.pathname.startsWith("/static/")) return ruta.fulfill({ path: join("src/zascarr", url.pathname) });
    if (url.pathname === "/ui/wishlist/buscar-lote") {
      envios.push(new URLSearchParams(ruta.request().postData()).getAll("item_id"));
      return ruta.fulfill({ contentType: "text/html", body: "<p>Se buscó la tanda</p>" });
    }
    if (url.pathname === "/insertar" || url.pathname === "/reemplazar") {
      const body = url.pathname === "/insertar" ? muestras.fila : muestras.noSeleccionable;
      return ruta.fulfill({ contentType: "text/html", body });
    }
    return ruta.fulfill({ status: 204 });
  });
  await pagina.goto(origen + "/ui/wishlist");
  return {
    pagina, envios, casillas: pagina.locator("#wishlist-list input[name=item_id]"),
    marcadas: pagina.locator("#wishlist-list input[name=item_id]:checked"),
    aviso: pagina.locator("#estado-seleccion-lote"),
  };
}

test("test_marcado_masivo_respeta_filas_elegibles_y_marcas_previas", async t => {
  const corta = await abrir(t, "corta");
  await corta.pagina.getByRole("button", { name: "Marcar todos", exact: true }).click({ timeout: 3000 });
  assert.equal(await corta.marcadas.count(), 3);

  const { pagina, casillas, marcadas, aviso } = await abrir(t, "larga");
  const ultima = await casillas.nth(9).getAttribute("value");
  await casillas.nth(9).check();
  await pagina.getByRole("button", { name: "Marcar hasta 8" }).click();
  const esperados = await casillas.evaluateAll(filas => filas.slice(0, 7).map(fila => fila.value));
  assert.deepEqual(await marcadas.evaluateAll(filas => filas.map(fila => fila.value)), [...esperados, ultima]);
  await pagina.getByRole("button", { name: "Desmarcar todos" }).click();
  assert.equal(await marcadas.count(), 0);
  assert.match(await aviso.textContent(), /0 de 8 seleccionados/);
});

test("test_seleccion_manual_avisa_y_bloquea_la_novena", async t => {
  const { pagina, casillas, aviso } = await abrir(t, "larga", 320);
  for (let i = 0; i < 7; i++) await casillas.nth(i).check();
  await casillas.nth(7).focus();
  await pagina.keyboard.press("Space");
  assert.equal(await casillas.nth(8).isDisabled(), true);
  assert.equal(await casillas.nth(7).isEnabled(), true);
  assert.match(await aviso.textContent(), /8 de 8 seleccionados\. Has alcanzado el límite por tanda\./);
  assert.equal(await aviso.getAttribute("role"), "status");
  assert.equal(await pagina.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
  await pagina.keyboard.press("Space");
  assert.equal(await casillas.nth(8).isEnabled(), true);
  assert.match(await aviso.textContent(), /7 de 8 seleccionados/);
});

test("test_seleccion_se_actualiza_al_cambiar_filas_htmx", async t => {
  const vacia = await abrir(t, "vacia");
  await vacia.pagina.evaluate(() => htmx.ajax("GET", "/insertar", { target: "#wishlist-list", swap: "beforeend" }));
  await vacia.pagina.getByRole("button", { name: "Marcar todos", exact: true }).waitFor({ timeout: 3000 });

  const { pagina, casillas, marcadas, aviso } = await abrir(t, "larga");
  await pagina.getByRole("button", { name: "Marcar hasta 8" }).click();
  const fila = await casillas.first().evaluate(input => "#" + input.closest(".wishlist-row").id);
  await pagina.evaluate(target => htmx.ajax("GET", "/reemplazar", { target, swap: "outerHTML" }), fila);
  assert.equal(await marcadas.count(), 7);
  assert.equal(await casillas.last().isEnabled(), true);
  await pagina.evaluate(() => htmx.ajax("GET", "/insertar", { target: "#wishlist-list", swap: "beforeend" }));
  assert.equal(await casillas.count(), 10);
  assert.equal(await marcadas.count(), 7);
  const quitar = await marcadas.first().evaluate(input => "#" + input.closest(".wishlist-row").id);
  await pagina.evaluate(target => htmx.ajax("GET", "/reemplazar", { target, swap: "delete" }), quitar);
  assert.equal(await marcadas.count(), 6);
  assert.match(await aviso.textContent(), /6 de 8 seleccionados/);
});

test("test_solo_buscar_seleccionados_envia_las_marcas", async t => {
  const { pagina, envios, marcadas } = await abrir(t, "corta");
  await pagina.getByRole("button", { name: "Marcar todos", exact: true }).click({ timeout: 3000 });
  await pagina.getByRole("button", { name: "Desmarcar todos" }).click();
  await pagina.getByRole("button", { name: "Marcar todos", exact: true }).click();
  assert.deepEqual(envios, []);
  await pagina.getByRole("button", { name: "Buscar seleccionados" }).click();
  await pagina.getByText("Se buscó la tanda").waitFor();
  assert.deepEqual(envios, [await marcadas.evaluateAll(filas => filas.map(fila => fila.value))]);
});
