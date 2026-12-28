# Especificación BL-UX33: la primera página del lector y la ayuda junto a su botón

**Estado:** aprobada por el PO el 2026-12-27, con D1-A y D2-A. Referencia: `main` en `7df8cecc`.
Nivel de benchmark: no aplica (arreglo de estilos y de orden en la página, sin comportamiento nuevo).
Cierra E8 y E9 de la [revisión UX](revision-ux-coleccionista-2026-12-17.md), los dos hallazgos que quedaban abiertos.

## Historia

Como coleccionista, quiero que el lector no me enseñe una flecha que no sirve y que la explicación de un botón esté
pegada a él, para saber de un vistazo qué puedo hacer.

## Problema

Reproducido el 2026-12-27 en un Chrome sin interfaz, con datos inventados y los estilos de `main`.

1. **Lector, primera página, ratón fuera de la página.** La flecha de atrás se ve atenuada (opacidad 0,25) y la de
   avanzar no se ve (opacidad 0). Con el ratón encima: atrás 0,25 y avanzar 1. La causa: la regla
   `.lector-flecha[aria-disabled="true"]:not(:focus-visible) { opacity: .25 }` no exige que el ratón esté encima, y
   las demás flechas sí. En pantallas táctiles y en ventanas de 700 px o menos no hay flechas: no les afecta.
2. **Ficha de serie.** La explicación de «Añadir números del disco» va detrás de toda la fila de acciones: a 56 px de
   su botón en 1280 × 800 y a 164 px en 375 × 812, debajo de «Marcar como favorita» y «Quiero leerla», así que
   parece de esos.

## Decisiones que hay que aprobar

### D1. Qué hace la flecha que no sirve

- **A (recomendada):** aparece y desaparece a la vez que la otra. Con el ratón encima de la página se ve atenuada,
  como hoy; sin él no se ve.
- **B:** no se ve nunca, salvo con el foco del teclado. Con el ratón encima solo aparecería la de avanzar.

A es una sola regla de estilo y conserva la pista de que no hay página anterior.

### D2. Dónde va la explicación

- **A (recomendada):** «Añadir números del disco» ocupa su propia línea, con la explicación justo debajo; las demás
  acciones van en una fila a continuación. Cambia para este botón la decisión de
  [maquetación de la ficha](https://github.com/juanajok/zascarr/pull/1217) («las acciones en una fila»). La prueba
  `test_las_acciones_van_en_una_fila_y_la_principal_primero` se reescribe.
- **B:** la maquetación no cambia y la explicación nombra su botón: «"Añadir números del disco" abre sus carpetas
  pendientes. No mueve ni renombra archivos.». Se entiende de quién es, pero sigue a 56 y 164 px.

## Contrato (con D1-A y D2-A)

### Lector

- Sin ratón encima de la página y sin foco de teclado en una flecha, no se ve ninguna flecha.
- Con el ratón encima: la flecha que sirve se ve entera; la que no sirve, atenuada (0,25) y sin responder al clic.
- Con el foco del teclado, la flecha enfocada se ve entera, sirva o no (como hoy).
- Vale para los dos sentidos de lectura. En la última página no cambia nada: el avance sigue siendo «Ver el final».
- No cambian los atajos, los gestos, la barra, la página de fin ni el JavaScript.

### Ficha de serie

- Orden: botón «Añadir números del disco», su explicación y después «Editar la ficha», «Completar datos»,
  «Descargar la serie al dispositivo», favorita y «Quiero leerla», como hoy.
- El botón y la explicación van seguidos, sin ningún otro control entre los dos.
- Textos sin cambios. El botón sigue siendo principal solo si no hay nada que leer, y conserva
  `aria-describedby="series-garantia"`.
- A 320, 375 y 1280 px no hay desplazamiento horizontal.

Datos que toca: ninguno. Sin migraciones, rutas ni textos nuevos.

## Pruebas

| Criterio | Prueba |
|---|---|
| Ninguna flecha se ve sin ratón ni foco | `test_ninguna_flecha_se_ve_sin_puntero_ni_foco` (estilos) |
| La que no sirve sigue atenuada con el ratón encima y no responde al clic | `test_la_flecha_sin_uso_se_atenua_con_el_puntero_encima` (estilos) |
| La explicación va seguida de su botón, antes que las demás acciones | `test_la_ayuda_va_pegada_a_su_boton` (HTML pintado) |
| La principal sigue siendo única y primera | `test_las_acciones_van_en_una_fila_y_la_principal_primero`, reescrita |
| La cabecera sigue dentro de su presupuesto de texto (≤ 24 palabras) | `test_presupuesto_de_la_accion_nueva`, ajustada a la nueva estructura |

Además, se repite la medición en el navegador (flechas en la primera página; separación entre botón y explicación de
8 px como mucho a 375 y 1280 px; sin desplazamiento horizontal a 320 px) y se anota en la PR. Tras desplegar, se mira
la ficha en la Pi; el lector no se abre allí, porque abrir un tebeo guarda el progreso de lectura.
