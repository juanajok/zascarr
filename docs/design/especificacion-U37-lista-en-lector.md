# U37 — La barra del lector muestra la lista desde la que se lee

Estado: aprobada por el PO al fusionar la PR #1663 (squash `bd922268`); desplegada en la Pi el 2026-12-29 (`bd92226`).

## Problema

Al abrir un número desde una lista de lectura, el lector conserva la lista en la URL y la usa
para proponer el siguiente número al final (BL-LEC9), pero durante la lectura no dice de qué
lista viene. La persona solo descubre la lista al llegar al final o al mirar la URL; si quiere
volver a la lista antes, tiene que recordar el nombre y buscarla en el menú.

## Contrato

- **U37-C01.** Si el lector se abre con un contexto `lista` válido y el número pertenece a esa
  lista, la barra superior muestra un enlace a la lista con su nombre («Lista «Nombre»»),
  antes de llegar al final y también cuando no hay siguiente (último número).
- **U37-C02.** Si no hay lista, el parámetro no es válido o la lista no contiene el número, no
  se añade el enlace. La lectura sigue igual y el enlace de fin de lista, si procede, se
  conserva.
- **U37-C03.** No cambia el orden del resto de controles, el siguiente de la lista, las URL ni
  las escrituras. No se añade JavaScript ni se cambia el lector de la lista de fin.
- **U37-C04.** El enlace usa el enlace de vuelta existente de la barra, es alcanzable con
  teclado y no ocupa una fila adicional de controles en escritorio.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U37-C01 | `tests/test_lector.py::test_lector_con_lista_muestra_la_lista_en_la_barra`: el encabezado de la barra contiene `href="/ui/listas/{id}"` con el texto «Lista «Crisis»». |
| U37-C01 | `tests/test_lector.py::test_lector_con_lista_muestra_la_barra_en_el_ultimo_numero`: con `siguientes=()` el enlace sigue en la barra. |
| U37-C02 | `tests/test_lector.py::test_lector_sin_lista_no_muestra_la_barra_de_lista`: sin `lista`, el encabezado no contiene el enlace. |
| U37-C03 | Las pruebas existentes de BL-LEC9 y el lector (Python/JS) siguen en verde. |
| U37-C04 | El enlace usa la clase `lector-volver` existente; la prueba de la barra del lector y `test_lector_js` no cambian de orden. |

## Fuera de alcance

- Mostrar la saga desde la que se lee (BL-SAGA1 ya tiene su contexto al final).
- Cambiar la barra, los controles o el diseño del lector.
- Recordar la última lista en próximas aperturas.

## Notas de implementación

- `siguiente.lista` ya existe en el contexto del lector cuando el parámetro es válido y el
  número está en la lista. La plantilla solo añade un enlace condicional después de «Volver al
  número».
- El enlace reutiliza `.back-link .lector-volver`; no hay CSS ni JS nuevos.
