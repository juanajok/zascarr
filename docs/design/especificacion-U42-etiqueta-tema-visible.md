# U42 — El selector de tema muestra la palabra «Tema»

Estado: aprobada por el PO al fusionar la PR #1663 (squash `bd922268`); desplegada en la Pi el 2026-12-29 (`bd92226`).

## Problema

El selector de tema de la barra lateral tiene el icono y las opciones «Sistema», «Claro» y
«Oscuro», pero su etiqueta «Tema» está solo para lectores de pantalla (`class="sr"`). La
persona que ve la pantalla no sabe a qué corresponde el control antes de desplegarlo.

## Contrato

- **U42-C01.** El selector muestra visible la etiqueta «Tema» junto al icono y al desplegable,
  manteniendo la asociación `label for` con el `select`.
- **U42-C02.** El control sigue oculto hasta que `tema.js` lo muestra (sin JavaScript no
  aparece el selector), y sus opciones, orden y comportamiento no cambian.
- **U42-C03.** La etiqueta sigue siendo el nombre accesible del control; no se añade
  `aria-label` ni JavaScript nuevo.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U42-C01/C03 | `tests/test_tema_manual.py::test_el_selector_de_tema_tiene_etiqueta_visible`: la plantilla contiene `<label for="tema-{{ tema_id }}">Tema</label>` y no la oculta con `class="sr"`. |
| U42-C02 | `tests/test_tema_manual.py::test_selector_tema_con_node` y `tests/test_web_nombre_y_foco.py` siguen en verde; no cambia el JS. |

## Fuera de alcance

- Cambiar el icono, las opciones o la posición del selector.
- Hacer visible el tema como selector en el lector u otras pantallas con otro `tema_id`.

## Notas de implementación

- Se quita `class="sr"` de la etiqueta en `_selector_tema.html`; el CSS de `.tema-control` ya
  coloca los elementos en fila.
- No se toca `tema.js` ni los estilos.
