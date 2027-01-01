# Especificación BL-UX20: «Continuar leyendo» con varias lecturas

**Estado:** aprobada por el PO el 2026-12-22. Código de referencia: `main` en `9cdff696`.

## Historia

Como coleccionista, quiero ver en el Inicio todo lo que tengo a medias, no solo lo último, para retomar
cualquiera con una pulsación.

## Problema

El Inicio enseña solo la primera tarjeta de «Continuar leyendo» (BL-UX9, D2). El Escaparate ya enseña
hasta 6 de la misma lista, pero sin barra de progreso.

**Benchmark (§13):** el patrón es «Seguir viendo» de Netflix, que pidió el PO; el propio ya existe en el
Escaparate. Netflix no se ha comprobado en vivo y no se copia nada de su implementación. Lectores de
cómic: [mercado de lectores](benchmark-BL-LEC-mercado-lectores-2026.md) («construir sobre lo propio»).

## R1. Qué entra

La lista de `actividad.continuar_leyendo`, sin cambios: hasta 6, de la lectura más reciente a la más
antigua, una por serie, con el siguiente número si el último está terminado (BL-UX9) y solo con archivo
local.

## R2. Qué se ve en el Inicio

| Elementos | Pantalla |
|---|---|
| 0 | Sin bloque, como hoy |
| 1 | La tarjeta actual, sin cambios |
| 2 a 6 | Fila horizontal «Continuar leyendo» a todo el ancho; «Últimas actualizaciones» pasa a todo el ancho |

El bloque conserva su sitio: detrás de la losa, las cifras y la procedencia.

## R3. La tarjeta de la fila

De arriba abajo: portada de la serie, título, «#N», barra de progreso y texto. Un número sin numeración
(un tomo único) dice «Sin número», sin «#»; lo mismo la tarjeta única del Inicio.

| Caso | Texto | Barra |
|---|---|---|
| Página guardada > 1 y total conocido | «pág. 12 de 32» (la página nunca pasa del total) | Sí |
| Página guardada > 1 sin total | «pág. 12» | No |
| Sin empezar (página 0 o 1) | «Sin empezar» | No |

La barra es decorativa (`aria-hidden`): el dato lo da el texto. Sin botones dentro de la tarjeta.

## R4. Adónde lleva

La tarjeta entera es un enlace, con las reglas y textos para lector de pantalla de BL-UX4: al lector
(`/ui/leer/{archivo}`); a la ficha del número si hay que elegir edición o no hay archivo legible; a la
ficha de la serie si el destino no se pudo calcular.

En la fila no están los enlaces «Ver el número» ni «Ver la serie» de la tarjeta grande: se llega desde el
lector o la Biblioteca.

## R5. Fila

Se reutilizan el estilo y las flechas del Escaparate (`biblioteca-escaparate.js`): desplazamiento con
gesto, teclado (contenedor enfocable) y botones «Ver anteriores» / «Ver siguientes». Sin JavaScript, la
fila se desplaza igual. La fila no provoca desplazamiento horizontal de la página, tampoco a 320 px.
Ningún botón principal nuevo.

## R6. Escaparate

Usa la misma plantilla de tarjeta que el Inicio, así que gana la barra y los textos de R3.

## Datos que toca

Solo lectura. Sin migración ni dependencias. El Inicio pide los destinos de hasta 6 números en las dos
consultas de `anotar_destinos`.

## Errores

Si falla el cálculo de destinos, las tarjetas se pintan y enlazan a la serie (R4). No hay errores nuevos.

## Fuera

- «Quitar de la fila» (decisión del PO, 2026-12-22).
- Portada del número en lugar de la de la serie.
- Marcar como leído de forma automática (D-LEC-2).

## Pruebas (`tests/test_continuar_leyendo_ux20.py`)

| Regla | Prueba |
|---|---|
| R1 | `test_inicio_recibe_la_lista_completa_en_orden` |
| R2 | `test_inicio_sin_lecturas_no_pinta_bloque` · `test_inicio_con_una_conserva_la_tarjeta` · `test_inicio_con_varias_pinta_fila_a_todo_el_ancho` |
| R3 | `test_tarjeta_con_pagina_y_total` · `test_tarjeta_pagina_no_pasa_del_total` · `test_tarjeta_sin_total` · `test_tarjeta_sin_empezar` · `test_tarjeta_sin_numero_no_pinta_la_almohadilla` · `test_tarjeta_unica_sin_numero_no_pinta_la_almohadilla` |
| R4 | `test_tarjeta_enlaza_al_lector` · `test_tarjeta_elegir_va_a_la_ficha` · `test_tarjeta_sin_destino_va_a_la_serie` |
| R5 | `test_inicio_con_fila_carga_las_flechas`; `test_el_texto_oculto_no_desborda_la_pagina`; desplazamiento y 320 px, en el navegador |
| R6 | `test_escaparate_usa_la_misma_tarjeta` |

La tarjeta compartida vive en `_continuar_tarjeta.html`; `test_calidad_front.py` pasa a mirar ahí la carga
diferida de esa portada. Las pruebas de BL-UX4 y BL-UX9 no cambian.
