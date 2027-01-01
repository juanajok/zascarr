# U32 — El contador de selección de Deseados no inventa un total de 8

Estado: aprobada por el PO al fusionar la PR #1663 (squash `bd922268`); desplegada en la Pi el 2026-12-29 (`bd92226`).

## Problema

En Deseados, con cuatro deseos y cuatro casillas, el contador decía «0 de 8 seleccionados».
Al marcar todos pasaba a «4 de 8». El 8 es el tope por tanda, no el número de deseos que hay:
cuando hay menos de ocho, el denominador hace creer que faltan deseos o que hay filas ocultas.
El tope de ocho sí es real y debe seguir explicado cuando haga falta.

## Contrato

- **U32-C01.** El contador usa como denominador el número de deseos seleccionables si es menor que
  el tope por tanda: con 4 deseos dice «0 de 4 seleccionados.»; con 10 dice «0 de 8 seleccionados.».
- **U32-C02.** El tope no cambia: el máximo por tanda sigue siendo 8, el botón sigue diciendo «Marcar
  hasta 8» cuando hay más de ocho y el aviso «Has alcanzado el límite por tanda» se conserva.
- **U32-C03.** No cambia el marcado, el envío de la tanda, la selección visual ni los datos. No se
  añade JavaScript nuevo: se corrige el existente `wishlist-tanda.js`.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U32-C01 | `tests/test_wishlist_contador.py::test_el_contador_usa_los_deseos_disponibles`: ejecuta el JavaScript real con un DOM mínimo en Node; con 4 casillas da «0 de 4 seleccionados.» y con 10 da «0 de 8 seleccionados.». |
| U32-C02 | La misma prueba comprueba «Marcar todos» con 4 y «Marcar hasta 8» con 10; la prueba de navegador `tests/_wishlist_tanda_navegador.cjs` mantiene el tope y la marca. |
| U32-C03 | `tests/test_web_wishlist_lote.py` y `tests/test_deseados_ux24.py`: mismos formularios, textos de tope y operaciones. |

## Fuera de alcance

- Subir o bajar el máximo por tanda.
- Cambiar el contador de deseos totales de la cabecera.
- Hacer que la selección se guarde entre recargas.

## Notas de implementación

- `wishlist-tanda.js`: el denominador del texto pasa a `Math.min(disponibles.length, maximo)`; el
  resto de la lógica (marcas, límite y envío) queda igual.
- La prueba de Node ejecuta el script con `vm` y elementos simulados; no necesita navegador ni
  dependencias nuevas.
