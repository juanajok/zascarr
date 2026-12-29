# U41 — Al buscar con teclado, el foco pasa a los resultados

Estado: aprobada por el PO al fusionar la PR #1663 (squash `bd922268`); desplegada en la Pi el 2026-12-29 (`bd92226`).

## Problema

En Biblioteca, tras escribir una búsqueda y pulsar Intro, el foco se queda en el campo de
búsqueda. Desde ahí hay 18 paradas de tabulación hasta el primer resultado (botón, filtros,
orden, vistas, búsquedas guardadas, otras pantallas y chips). El desplazamiento de
`biblioteca-filtros.js` de UXA-08c ya pone los resultados a la vista, pero no mueve el foco.
La decisión de no moverlo era para poder seguir afinando la búsqueda con el ratón; con
teclado el coste es llegar al resultado veinte pulsaciones después.

## Contrato

- **U41-C01.** Si la búsqueda se envía con Intro desde el campo `#f-q` y la rejilla se
  intercambia, el foco pasa a `#rejilla` (que ya tiene `tabindex="-1"` y nombre accesible por
  `aria-labelledby`). El desplazamiento de UXA-08c se conserva.
- **U41-C02.** Si la búsqueda se envía con el botón «Buscar» o si se cambia un filtro u orden,
  no se mueve el foco: se conserva el comportamiento actual de UXA-08c. Una búsqueda que falla
  o se cancela no deja la marca puesta para el siguiente intercambio.
- **U41-C03.** No se añade un script nuevo ni dependencias; `biblioteca-filtros.js` sigue
  dentro de la lista cerrada de ADR 0033 y de su tope de 150 líneas. Sin JavaScript, la
  búsqueda sigue funcionando como formulario normal.
- **U41-C04.** No cambian la URL, los filtros, el orden, la petición ni las escrituras.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U41-C01 | `tests/test_biblioteca_foco_resultados_js.py::test_intro_enfoca_los_resultados`: un DOM mínimo con Node dispara `keydown` Intro en `#f-q`, `submit` y `htmx:after:swap`; se llama a `rejilla.focus()` una vez y se conserva el `scrollIntoView` existente. |
| U41-C02 | `tests/test_biblioteca_foco_resultados_js.py::test_boton_o_filtro_no_mueven_el_foco`: sin `keydown` en `#f-q` no se llama a `focus`; un fallo/cancelación resetea la marca. |
| U41-C03 | `tests/test_lista_scripts_ux13.py` sigue en verde; el registro de `static/README.md` se actualiza si cambia el recuento. |
| U41-C04 | Las pruebas existentes de Biblioteca y de UXA-08c siguen en verde. |

## Fuera de alcance

- Mover el foco en cada navegación completa; requiere una decisión global de navegación y,
  si procede, ADR.
- Cambiar el foco al cerrar el panel de filtros o al aplicar filtros: se conserva lo que ya
  hacen los scripts actuales.

## Notas de implementación

- `biblioteca-filtros.js` marca que el último envío vino de Intro en `#f-q`; tras el
  intercambio de `#rejilla` enfoca la rejilla con `preventScroll` si el navegador lo admite y
  mantiene el desplazamiento actual. La marca se limpia en `htmx:finally:request`.
- Se acortan comentarios para no pasar de 150 líneas; no se cambia la estructura de los
  tres bloques del script.
