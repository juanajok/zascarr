# Especificación — BL-LECUX14: sombra de pliegue entre las dos páginas en «Doble»

> **Estado: APROBADA por el PO el 2026-12-03** con todas las propuestas de §6 (tanda 1 del
> benchmark de YACReader). Siguiente paso: pruebas en rojo (SDD + TDD, CLAUDE.md §9).
> **Base contrastada:** `origin/main` `d9a0d030` (2026-12-03), rama `feat/lecux14-pliegue`.
> **Tarjeta:** [#1382](https://github.com/juanajok/zascarr/issues/1382). **Origen:** idea V8 de
> [`benchmark-yacreader-2026-12-02.md`](benchmark-yacreader-2026-12-02.md) §4.2.

## 0. Resumen

En «Doble», `.lector-paginas` muestra las dos imágenes con `gap: 4px` (`web.css:3016`): se ven
como dos fotos pegadas. YACReader (10.4.0) ofrece una sombra de pliegue. Se adapta como un
degradado CSS sobre el centro, solo cuando hay dos páginas visibles. Es un guiño de imprenta y
sigue sus reglas (CLAUDE.md §6): se apaga con contraste alto y colores forzados.

## 1. Alcance

**Entra:** `lector.js` (un atributo con el número de páginas visibles), `web.css` (la sombra y su
apagado), pruebas.
**No entra:** interruptor en «Opciones» (D-1), curvatura o efectos 3D.

## 2. Contrato

- `pinta()` fija `raiz.dataset.visibles` a `"1"` o `"2"` (páginas que se ven).
- CSS: con `[data-visibles="2"]`, `.lector-paginas` lleva un `::after` centrado, sin eventos de
  puntero (`pointer-events: none`), de ancho ≈ 48 px, con un degradado horizontal
  transparente → `rgba(0,0,0,.18)` → transparente, a la altura de las imágenes. Sin `gap` visible
  entre páginas en ese caso (las páginas se tocan, como en el papel).
- El degradado no cambia el orden ni el tamaño de las páginas (RTL incluido).
- En el bloque `@media (prefers-contrast: more), (forced-colors: active)` del final de `web.css`
  el pliegue se oculta (`display: none`), como las tramas.

## 3. Requisitos (EARS)

- **R-1** MIENTRAS se ven dos páginas, el lector mostrará la sombra de pliegue entre ellas.
- **R-2** MIENTRAS se ve una sola página (portada, apaisada, «Pantalla», «Ancho»), no habrá sombra.
- **R-3** SI el sistema pide contraste alto o colores forzados, ENTONCES no habrá sombra.
- **R-4** La sombra no intercepta clics, toques ni arrastres.

## 4. Criterios de aceptación

| CA | Dado | Entonces |
|---|---|---|
| CA-1 | «Doble», vista 2+3 | `data-visibles="2"` |
| CA-2 | «Doble», portada o apaisada sola; «Pantalla» | `data-visibles="1"` |
| CA-3 | `web.css` | Regla del `::after` bajo `[data-visibles="2"]` con `pointer-events: none` |
| CA-4 | `web.css` | El pliegue se apaga dentro del bloque de contraste alto/colores forzados (la prueba de tramas lo exige) |
| CA-5 | Regresión | Suite del lector y de CSS en verde |

## 5. Pruebas

`test_doble_pagina_marca_las_paginas_visibles` (CA-1, CA-2) en `test_lector_js.py`;
`test_pliegue_solo_con_dos_paginas_y_sin_punteros` (CA-3) y
`test_pliegue_se_apaga_con_contraste_alto` (CA-4) en `test_web_componentes.py` junto a
`test_las_tramas_se_apagan_con_contraste_alto`.
**Rojo esperado:** todas fallan hoy (no existe el atributo ni la regla).
**Verificación manual:** capturas en tema claro y oscuro, «Doble» con dos páginas y con una.

## 6. Decisiones para el PO

- **D-1 (propuesta: siempre activa, sin interruptor).** Es sutil; un interruptor más en
  «Opciones» cuesta más que lo que aporta. Si molesta en la prueba visual, se reconsidera.
- **D-2 (propuesta: páginas juntas, sin hueco).** El pliegue sustituye al hueco de 4 px.
- **D-3 (propuesta: P2).**

## 7. Datos que toca / 8. Seguridad

Ninguno; solo presentación. No toca §5.8.
