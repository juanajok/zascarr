# U27 — Leer y continuar sin paradas que sobren ni etiquetas opuestas

Estado: implementada y probada en la corrección de la ronda (2026-12-20); pendiente de revisión del PO antes de fusionar.

## Problema

La lectura tiene tres entradas que no dicen lo mismo:

- En Inicio, «Seguir con este número» abre la ficha del número, no el lector, aunque la ficha de
  la serie sí lleva directo al lector. La sección «Continuar leyendo» queda por debajo del
  asistente y de las métricas (tres desplazamientos a 390×844).
- En la ficha de un número con progreso, el botón dice «Continuar (pág. N)» mientras la leyenda
  de los archivos dice «El botón «Leer» abrirá…».
- En el lector táctil, al abrir solo se ve una flecha sin texto; el rótulo «Controles» se desvanece
  a los 6 s aunque no haya habido interacción y no hay pista visible de que se pasa de página
  tocando los lados o deslizando. El gesto existe en `lector.js`; el problema es descubrirlo.
- La tarjeta de Biblioteca muestra «0% leído · 0 de 2» con una lectura en curso; la vista Lista
  enseña «Números 3» para la misma serie, sin aclarar que uno cuenta terminados y el otro el
  total de la fuente.

## Contrato

- **U27-C01.** Cuando en Inicio hay una lectura en curso y el número tiene un archivo por defecto
  inequívoco, «Seguir con este número» abre `/ui/leer/<archivo>` en la página guardada. Si hay
  varias ediciones sin preferida ni progreso, conserva el destino actual a la ficha del número
  para que la persona elija. La ficha de serie y la ficha del número usan la misma regla.
- **U27-C02.** La leyenda de los archivos de un número y el botón de lectura usan la misma
  palabra: si el botón dice «Continuar», la leyenda dice «Continuar»; si dice «Leer», dice «Leer».
  No puede haber una leyenda que anuncie «Leer» junto a una acción de «Continuar».
- **U27-C03.** En el lector táctil, el botón de controles ocultos muestra la palabra «Controles»
  hasta la primera interacción y no se desvanece solo por tiempo. En la primera apertura del
  lector en una sesión del navegador se muestra una pista breve de avance («Toca los lados o
  desliza para pasar de página»), que no tapa la página y no vuelve a repetirse en esa sesión.
  En escritorio no se añade la pista táctil.
- **U27-C04.** En Biblioteca, una serie con un número en estado «Leyendo» muestra «En curso» y el
  contador de la tarjeta dice «X de Y terminados». En la vista Lista, el encabezado «Números»
  aclara que es el total de la fuente; el número en tu biblioteca se muestra aparte o como
  «Números: 2 de 3» cuando el dato exista. Ninguna cifra se presenta con un denominador ambiguo.
- **U27-C05.** No se cambia el orden de los bloques de Inicio: el asistente de primeros pasos
  sigue teniendo prioridad. No se cambia el lector en escritorio, la lectura en sí, el progreso
  guardado ni el esquema.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U27-C01 | `tests/test_continuar_leyendo_ux4.py::test_inicio_continuar_abre_el_lector_en_su_archivo` y `::test_varias_ediciones_sin_preferida_llevan_a_la_ficha_del_numero`; `tests/test_web_dashboard.py::test_continuar_leyendo_con_archivo_claro_abre_el_lector`. |
| U27-C02 | `tests/test_lector.py::test_la_leyenda_de_archivos_anuncia_la_misma_accion_que_el_boton`: con progreso, la leyenda dice «Continuar»; sin progreso, «Leer»; no aparecen las dos palabras para la misma acción. |
| U27-C03 | `tests/test_lector.py::TestUatp03AsaYFoco::test_el_lector_tiene_la_pista_de_avance_tactil_sin_tapar_la_pagina` y `::test_el_asa_sale_del_centro_y_el_rotulo_no_caduca_por_tiempo`; `tests/test_lector_js.py::test_lector_js_fullscreen_doble_y_teclado`: la pista solo aparece en táctil y una vez por sesión; el rótulo no desaparece sin interacción. En escritorio, no se añade la pista. |
| U27-C04 | `tests/test_web_progreso_lectura.py::test_la_tarjeta_dice_terminados_y_marca_lectura_en_curso` y `::test_la_lista_dice_que_el_total_es_de_la_fuente`; `tests/test_ultima_lectura_1081_pg.py::test_la_tarjeta_distingue_lectura_en_curso_de_terminados`: tarjeta con «En curso» y «X de Y terminados»; cifra de Lista etiquetada. |
| U27-C05 | Pruebas de `test_web_dashboard.py`, `test_web_series.py`, `test_lector.py` y `test_lector_js.py`: sin cambios en orden de pasos, progreso, escritura ni esquema. |

## Fuera de alcance

- Mover «Continuar leyendo» por delante del asistente: se propone no hacerlo sin una prueba con
  personas y sin decisión de producto (el asistente guía la puesta en marcha).
- Rediseñar el lector, el gesto de swipe o la pantalla de fin.
- Cambiar los cálculos de progreso; solo su presentación y el destino directo.

## Notas de implementación

- Al integrar con `main` se conserva BL-UX4: `ContinuarLeyendo.destino` lleva al lector y la
  tarjeta del Inicio ya lo usa; no se reintroduce el `archivo_id` de la rama. La ficha usa la
  acción real, el rótulo «Controles» no caduca por tiempo y la pista táctil se muestra una vez
  por sesión en pantallas táctiles.
- Biblioteca marca «En curso» y «X de Y terminados»; la vista Lista separa «Números (fuente)» y
  «En tu biblioteca».
- Pruebas: `tests/test_continuar_leyendo_ux4.py`, `tests/test_web_dashboard.py`,
  `tests/test_lector.py`, `tests/test_lector_js.py`, `tests/test_web_progreso_lectura.py`,
  `tests/test_ultima_lectura_1081_pg.py` y `tests/test_web_library.py`.
