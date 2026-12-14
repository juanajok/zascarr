# Especificación BL-UX14: el aviso de tareas no empuja la lista en el móvil

**Estado:** propuesta, pendiente de aprobación del PO (2026-12-14). Nace de la comprobación de BL-UX10 en la Pi
([PR #1537](https://github.com/juanajok/zascarr/pull/1537)).

**Benchmark (§13 de CLAUDE.md):** no aplica. Es un arreglo de CSS de colocación, sin datos, ficheros, seguridad ni
ciclo de búsqueda.

## Problema (medido en la Pi, 375 × 812, `/ui/pendientes`, con «1 tarea»)

| Elemento | Posición (px, desde arriba) |
|---|---|
| Cabecera `.side` (sticky) | 0–121 |
| `.tareas-fuera` (chip «1 tarea», en el flujo) | 121–165 |
| `main.content` | empieza en 173 |
| Barra inferior `.nav` | 749–812 |
| Botón «Ver antes de organizar» de la primera tarjeta | 738–782 |

El chip ocupa 44 px **más** su margen en el flujo del documento y empuja todo el contenido: la acción propuesta del
primer pendiente queda a 738–782 px y la barra inferior empieza en 749, así que se tapan unos 33 de sus 44 px. Sin
tarea en marcha (`#tareas-hay[hidden]`) el botón queda a 688–732 y se ve entero. El criterio de BL-UX10 R4 («se ven
sin desplazar el nombre del primer pendiente y su acción propuesta») solo se cumplía sin tareas en marcha. Lo mismo
vale para la primera acción de cualquier pantalla.

## Alcance

CSS del bloque `.tareas-fuera` en pantallas estrechas (`max-width: 860px`, el mismo corte que la barra inferior).
**Sin cambios** de servicios, rutas, datos, textos ni de la plantilla `base.html` (los identificadores `tareas-*`,
`role="status"` y el sondeo cada 10 s no se tocan). Escritorio (> 860 px) queda **igual**.

**Fuera de alcance:** la altura de la cabecera sticky (121 px con sesión; es otra deuda de móvil), el contenido del
panel de tareas y el lector (ya oculta el bloque con `body:has(.lector-escena)`).

## R1. El chip no ocupa sitio en el flujo (≤ 860 px)

`.tareas-fuera` pasa a `position: fixed`, anclado **a la derecha y justo encima de la barra inferior**
(`right: var(--space-2)`; `bottom` = alto de la barra + `var(--space-2)`), con `width: auto`, sin margen en el flujo
y por debajo de la barra y de su panel «Más» (`z-index` menor que el de `.nav`, 40, y mayor que el contenido).
Consecuencia: `main.content` empieza donde empezaría sin chip, haya o no tareas.

*Por qué abajo y no arriba:* la cabecera sticky ya está llena (marca, tema y «Cerrar sesión» en dos filas) y el
chip no cabe sin ensancharla; la zona del pulgar, además, es la que más se toca. Descartado: dejarlo en el flujo y
añadir más hueco (empuja aún más la lista) y volcarlo en «Más» (cambia la estructura de la barra, que la prueba F4
no midió).

## R2. Objetivo táctil y lectura intactos

El chip sigue con **≥ 44 px** de alto, el mismo texto («N tareas», «Ahora»), `tabular-nums` y el foco visible
(`.tareas-panel > summary:focus-visible`). El anuncio `#tareas-anuncio` (`role="status"`) no cambia. Nada de la
página queda inaccesible: el chip tapa como mucho 74 × 44 px de la esquina inferior derecha, y el hueco inferior de
`main.content` (112 px) deja llegar a todo lo que hay debajo con el desplazamiento.

## R3. El panel abierto crece hacia arriba y cabe

Con el `<details>` abierto, el panel se despliega **encima** del chip (anclado abajo, `bottom: 0` de su caja), con
`width: min(360px, calc(100vw - var(--space-4)))` y `max-height: min(60vh, 520px)` con desplazamiento interno, de
modo que no pasa de la cabecera ni se sale por los lados a 320 px.

## R4. El lector y el escritorio no cambian

`body:has(.lector-escena) .tareas-fuera { display: none }` sigue mandando. Para > 860 px las reglas actuales de
`.tareas-fuera`/`.tareas-panel` no se tocan (el chip sigue arriba a la derecha, en el flujo).

## Criterios de aceptación y pruebas

Una prueba por criterio, en `tests/test_tareas_chip_movil_ux14.py` (lectura estática de `web.css`, como las pruebas
de BL-UX12; sin navegador). Escritas **antes** del CSS y en rojo.

| Criterio | Prueba |
|---|---|
| R1: a ≤ 860 px `.tareas-fuera` es `position: fixed` | `test_ux14_chip_fijo_en_movil` |
| R1: anclado a la derecha y encima de la barra, sin margen en el flujo | `test_ux14_chip_anclado_sobre_la_barra` |
| R1: `z-index` por debajo de `.nav` (40) | `test_ux14_chip_por_debajo_de_la_barra` |
| R2: el chip mantiene `min-height: 44px` | `test_ux14_chip_conserva_44px` |
| R3: panel abierto con `max-height` y desplazamiento, ancho acotado al viewport | `test_ux14_panel_abierto_acotado` |
| R4: fuera del bloque ≤ 860 px, `.tareas-fuera` sigue en el flujo | `test_ux14_escritorio_no_cambia` |
| R4: el lector sigue ocultándolo | `test_ux14_lector_lo_oculta` |
| Plantilla intacta (ids `tareas-*`, `role="status"`) | `test_ux14_base_html_sin_cambios_de_contrato` |

**Comprobación visual (no automática), en la PR:** a 375 × 812 con una tarea en marcha, en `/ui/pendientes`: el botón
«Ver antes de organizar» de la primera tarjeta queda por encima de la barra (y < 749) y el chip no lo tapa; con el
panel abierto y a 320 px no hay desborde lateral. Si el chip tapase una acción primaria en alguna pantalla, se
reabre esta especificación (no se parchea en el CSS).

## Lo que no se toca

`base.html`, `static/tareas*.js` si existiera, rutas `/ui/_tareas`, y los textos del glosario. `web.css` solo
cambia dentro del bloque de «Tareas» (cerca de `.tareas-fuera`) y del `@media (max-width: 860px)`; el conteo de
`font-size` de `test_web_css_tokens` no varía.

## Límites

- Una esquina de 74 × 44 px queda tapada **mientras hay una tarea en marcha**, en cualquier pantalla móvil. Es el
  precio de no mover el contenido; se mide en la comprobación visual.
- No se prueba con personas: es un ajuste de colocación con criterio medible.

## Cómo se trabaja: SDD + TDD

(1) Esta especificación, aprobada antes de programar; (2) `test:` pruebas en rojo, rojo acreditado en la PR;
(3) CSS mínimo hasta el verde; (4) `refactor:` con todo en verde. Una PR con todo lo desplegable de la historia,
BACKLOG actualizado a «Hecho» con el mecanismo y, tras el despliegue, comprobación en la Pi.
