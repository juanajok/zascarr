# Especificación BL-UX13: prueba estática de la lista cerrada de scripts

**Estado:** aprobada por el PO el 2026-12-13 e implementada (PR #1515, `7243bfe6`). Desarrolla la «Verificación» de la
[ADR 0033](../adr/0033-javascript-propio-mejora-progresiva.md) (aceptada el 2026-12-13).

**Benchmark (§13 de CLAUDE.md):** no aplica. Es una prueba sobre ficheros del propio repositorio; no toca datos, red ni
comportamiento de la app.

## Problema

La ADR 0033 fija una lista cerrada de scripts propios y unas reglas (sin red, sin `eval`, ≤ 150 líneas, `defer`,
`localStorage` solo en `tema.js`), y las anota en `static/README.md`. Hoy nada impide que un script nuevo, o una
infracción en uno existente, entre sin pasar por la ADR:

- `test_buscador_global_ux11` lista `static/*.js`, pero para otra cosa (que el buscador no añada JavaScript) y con la
  lista escrita a mano: es un efecto colateral, no la regla.
- `test_cabeceras_seguridad` recorre los `.js` solo para buscar `<iframe>`.

Una comprobación de la lista y las reglas es barata (lee ficheros, sin navegador ni base de datos) y evita que la
norma vuelva a divergir del código, que fue lo que pasó con el 0021.

## Alcance

Un fichero nuevo, `tests/test_lista_scripts_ux13.py`, sin dependencias nuevas (`re`, `pathlib`). **No cambia código de
la app** ni los scripts: hoy todos cumplen (comprobado el 2026-12-13: 0 coincidencias de red o `eval` fuera del lector,
`localStorage` solo en `tema.js`, el mayor tiene 136 líneas).

## R1. El registro es el de `static/README.md`

La prueba lee la tabla de `src/zascarr/static/README.md` (filas con un nombre `*.js` en la primera columna, entre
comillas invertidas). `lector.js` no está en la tabla (lo cubre la ADR 0021) y se trata aparte.

## R2. La lista cerrada

- Los ficheros `static/*.js` (sin subcarpetas; `vendor/` queda fuera) son **exactamente** `lector.js` más los de la
  tabla. Un `.js` sin fila falla («falta su fila y una ADR»); una fila sin fichero falla («sobra la fila»).
- No hay `.js` en otras subcarpetas de `static/` salvo `vendor/` (htmx).

## R3. Reglas de cada script (todos menos `lector.js`)

- **Sin red:** no contiene `fetch(`, `XMLHttpRequest`, `WebSocket`, `EventSource`, `sendBeacon`, `importScripts` ni
  `import(`.
- **Sin evaluación:** no contiene `eval(` ni `new Function`.
- **Tope:** como máximo 150 líneas.
- **Almacenamiento:** `localStorage`, `sessionStorage`, `indexedDB` y `document.cookie` solo en `tema.js`, y `tema.js`
  usa una única clave, `zascarr-tema`.
- El comentario de un script puede nombrar esas palabras; se ignoran las líneas que son comentario (`//` y `/* … */`)
  para no dar falsos positivos.

## R4. Cómo se cargan

Recorriendo `web/templates/*.html`:

- Todo `<script src="/static/…">` apunta a un fichero registrado, a `lector.js` o a `vendor/htmx.min.js`.
- Todo script de la lista lleva `defer`, **salvo `tema.js`** (en `base.html`, sin `defer` por el destello del tema).
- `tema.js` se carga solo en `base.html`.
- Todo script registrado se carga desde alguna plantilla (no hay ficheros huérfanos); `biblioteca-atajo.js` se carga
  solo en `biblioteca.html` mientras el atajo global no sea una historia aprobada.

## R5. Scripts en línea (deuda reconocida)

Hay exactamente **2** `<script>` sin `src` (ambos en `estado.html`). La prueba falla si aparece uno más o en otra
plantilla; si se retiran, baja el tope en la misma PR. Los atributos `hx-on*` no cuentan (son HTMX).

## R6. Mensaje de fallo

Cada fallo dice qué regla de la ADR 0033 incumple y qué hacer («añade la fila en `static/README.md` y una ADR o
enmienda a la 0033»), para que quien lo lea sin haber visto la ADR sepa el camino.

## R7. Lo que no cambia

- No se prueba el comportamiento de los scripts (cada uno tiene sus pruebas, `test_*_js.py` y `test_tema_manual.cjs`).
- `test_buscador_global_ux11::test_buscador_global_no_anade_javascript` conserva la comprobación `"<script" not in
  _menu(…)` y **deja de repetir la lista de ficheros**, que pasa a esta prueba (una sola fuente de verdad).
- No se toca la CSP, ni los scripts en línea, ni el atajo global (historias aparte).

## Pruebas (una por criterio)

| Criterio | Prueba |
|---|---|
| R1 | `test_el_registro_se_lee_de_readme_y_no_esta_vacio` |
| R2 | `test_los_scripts_de_static_son_exactamente_los_registrados` |
| R2 | `test_no_hay_scripts_propios_fuera_de_static_ni_en_subcarpetas_salvo_vendor` |
| R3 | `test_ningun_script_de_la_lista_usa_red` |
| R3 | `test_ningun_script_de_la_lista_evalua_codigo` |
| R3 | `test_ningun_script_de_la_lista_pasa_de_150_lineas` |
| R3 | `test_solo_tema_js_usa_almacenamiento_y_con_una_sola_clave` |
| R3 | `test_los_comentarios_no_cuentan_como_infraccion` (prueba del propio ayudante, con texto de ejemplo) |
| R4 | `test_las_plantillas_solo_cargan_scripts_registrados` |
| R4 | `test_los_scripts_de_la_lista_van_con_defer_salvo_tema` |
| R4 | `test_tema_js_solo_se_carga_en_base_y_el_atajo_solo_en_biblioteca` |
| R4 | `test_todo_script_registrado_se_carga_desde_alguna_plantilla` |
| R5 | `test_solo_hay_dos_scripts_en_linea_y_ambos_en_estado` |
| R6 | `test_los_mensajes_de_fallo_nombran_la_regla_y_el_camino` (el ayudante devuelve mensajes con «ADR 0033» y «static/README.md») |
| R7 | `test_buscador_global_ux11` sigue en verde sin la lista de ficheros |

**Rojo acreditado:** cada regla debe fallar por la razón esperada. Como el código ya cumple, el rojo se consigue con
**casos negativos sobre el ayudante** (cadenas y ficheros temporales: un `.js` sin fila, un `fetch(`, 151 líneas, un
`<script>` sin `defer`, un tercer script en línea) que el ayudante debe señalar; y, antes de escribir el ayudante, todas
las pruebas fallan por `ModuleNotFoundError` del ayudante. El verde sobre el repositorio real demuestra que hoy se
cumple.

## Límites conocidos

- Es análisis de texto, no de sintaxis: un `fetch` construido por concatenación (`window["fe"+"tch"]`) no se detecta. La
  regla es una red contra descuidos, no una defensa contra quien quiera saltársela (misma lógica que las pruebas
  estáticas de CLAUDE.md §5.8).
- No impide un script cargado por una plantilla de otro tipo (`.txt`, respuesta generada por Python): solo mira
  `*.html`. Si aparece uno, esta prueba se amplía.
- No cubre `lector.js` más allá de que existe; sus reglas son las de la ADR 0021.
