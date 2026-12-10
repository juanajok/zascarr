# Especificación BL-UX7: el índice de la ficha de serie, siempre a mano

**Estado:** aprobada el 2026-12-10 por delegación del PO: el PO dejó trabajar sin pedirle autorización
mientras dure la sesión. Se puede revocar en la revisión de la PR. Origen: hallazgo F5 (corregido el
2026-12-10) y lote 10 de la [revisión UX del 2026-12-09](revision-ux-coleccionista-2026-12-09.md). Código
de referencia: `main` en `e2e8dfb5`.

**Benchmark (§13 de CLAUDE.md):** no aplica. Es un ajuste de CSS sobre un índice que ya existe, sin
comportamiento nuevo.

## Problema

La ficha de serie ya tiene un índice: `<nav class="ficha-nav">` (`series_detail.html:141-152`), con hasta
diez anclas en el orden de la página. Le pasan dos cosas:

- **En el escritorio**, el índice se queda arriba: al bajar hasta «Completitud» o «Archivos por número»,
  hay que volver a subir para saltar a otra sección.
- **En el móvil**, los diez botones se reparten en varias filas (`flex-wrap: wrap`, `web.css:873`).
  Empujan el primer bloque hacia abajo justo en la pantalla donde menos sitio hay.

## R1. En el escritorio, el índice acompaña (más de 860 px)

- `.ficha-nav` es `position: sticky; top: 0`, con el fondo del papel (`var(--paper)`), un canto inferior
  con el grosor de los paneles y un relleno vertical. Así el contenido no se transparenta al pasar por
  debajo.
- Va por encima del contenido de la ficha y por debajo de los paneles y diálogos que ya existen: un
  `z-index` menor que el de cualquier `position: fixed` de `web.css` que se pinte encima (`z-index` mayor que 0;
  el fondo de trama del `body` está en 0, por debajo de todo).
- **El foco no queda tapado (WCAG 2.4.11):** en la ficha de serie, `html` lleva un `scroll-padding-top`
  mayor que el alto del índice. Así ni un salto de ancla ni el tabulador dejan una sección o un control
  debajo del índice. Se pide con `html:has(.ficha-nav)`, dentro del mismo `@media`.
- El salto de 860 px es el mismo en el que la barra lateral pasa a ser la barra superior del móvil
  (`web.css:366`).

## R2. En el móvil, una sola fila (860 px o menos)

- `.ficha-nav` deja de partirse en filas: `flex-wrap: nowrap` y `overflow-x: auto`. Lo que no cabe se
  desplaza en horizontal.
- La barra de desplazamiento queda visible y fina (`scrollbar-width: thin`). Sin flechas, es la única
  pista de que hay más enlaces; el Escaparate la oculta porque tiene sus propios botones.
- **No es sticky:** en el móvil ya hay una barra superior fija y otra inferior, y una tercera taparía
  demasiado.
- Cada enlace conserva su texto entero (`white-space: nowrap`) y su alto mínimo de 40 px.

**En el escritorio sigue partiéndose en filas** (decidido el 2026-12-10, tras comprobarlo en el
navegador). Una sola fila también en el escritorio salió peor por dos caminos:
- Sin más, su ancho ensanchaba la columna `1fr` de `.app` y la página desbordaba 35 px a 1280 px.
- Con `contain: inline-size`, el índice pasaba a medir lo que midiera el resto de la ficha (`.content`
  centrado se ajusta a su contenido) y obligaba a desplazarse en horizontal.

Partido en filas, mide como mucho 102 px (dos filas) entre 861 y 1280 px y 58 px a 1600 px. Por eso el
`scroll-padding-top` de R1 es de **7,5 rem (120 px)**.

## R3. Lo que no cambia

El marcado, el orden de las anclas, sus textos y sus condiciones (`otras_publicaciones`,
`archivos_por_numero`) no cambian. Es solo CSS.

## Datos que toca

Ninguno. Solo `web.css`. Sin JS, sin consultas y sin migración.

## Pruebas

| Regla | Prueba |
|---|---|
| R1 | `test_indice_sticky_solo_en_escritorio` · `test_indice_tiene_fondo_y_canto` · `test_indice_por_debajo_de_los_fijos` · `test_scroll_padding_evita_tapar_el_foco` |
| R2 | `test_indice_una_fila_desplazable_en_movil` · `test_indice_se_parte_en_filas_en_escritorio` · `test_indice_no_es_sticky_en_movil` · `test_enlaces_del_indice_no_se_parten` |
| R3 | `test_la_barra_sigue_el_orden_de_la_pagina_y_no_lleva_completar_datos` (ya existe y no cambia) |

Comprobación en el navegador:

- A 1280 px, que el índice se queda pegado arriba al desplazarse, que mide menos que el `scroll-padding-top`
  y que, tras saltar a una sección, su título queda por debajo del índice. Puede no hacerlo si algún contenedor
  tiene `overflow` distinto de `visible`. Que saltar a «Archivos» y tabular por la sección no deja nada
  debajo del índice.
- A 375 y a 320 px, que el índice es una sola fila desplazable y no desborda la página.

## Fuera de alcance

- Marcar la sección visible en el índice (`aria-current` al desplazarse), porque necesita JS (V4).
- Reordenar o agrupar las secciones de la ficha.
- Índices en otras fichas (número, colección).
