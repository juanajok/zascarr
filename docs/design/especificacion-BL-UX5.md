# Especificación BL-UX5: Biblioteca coherente («Explorar» y «Escaparate»)

**Identificador:** era BL-UX4 hasta el 2026-12-10; se renumeró porque la PR #1463 («Continuar leyendo») tomó BL-UX4 al ceder BL-UX3 a la #1459.

**Estado:** aprobada por el PO el 2026-12-10. D4 («Explorar») está aprobada por el PO desde el
2026-12-10. Origen: hallazgos V2, V3 y V5 y lote 7 de la
[revisión UX del 2026-12-09](revision-ux-coleccionista-2026-12-09.md). Código de referencia: `main` en
`6cfe2ae0`.

**Benchmark (§13 de CLAUDE.md):** no aplica. Es un cambio de aspecto y de texto sin comportamiento
nuevo. La referencia es Primer, *SegmentedControl*, ya contrastada en la revisión: los segmentos que
cambian la URL son enlaces y lo elegido se marca con `aria-current`.

## Problema

- **V2.** El selector de modo de la Biblioteca (`biblioteca.html:13-16`) pinta el modo actual con
  `.primary`, el amarillo de «la acción que hace avanzar la tarea». Pero ahí no marca ninguna acción,
  sino un estado. Además, en la misma pantalla, el control Tarjetas/Lista (`_control_vista.html`)
  resuelve lo mismo con otro aspecto: hay dos selectores distintos juntos.
- **V3.** «Gestión» no es una palabra de coleccionista y no está en el glosario (§14).
- **V5.** La lista de Colecciones usa la clase de las sagas, `arcos-lista` (`colecciones.html:25`). Si
  cambia el aspecto de una de las dos listas, cambia también el de la otra sin que nadie lo quiera.

## R1. El selector de modo usa el patrón del control de vista

El bloque `.modo-biblioteca` pasa a ser un grupo con el mismo marcado y aspecto que `_control_vista`:

- Un contenedor `role="group"` con `aria-label="Modo de la biblioteca"` y las clases `barra-vista` y
  `barra-modo`.
- Dos enlaces con la clase `barra-vista-opcion`. El del modo actual lleva además
  `barra-vista-opcion-actual` y `aria-current="page"`.
- **Ningún** `.primary` ni `.btn` en el selector, y desaparece la clase `selector-modo` y sus reglas
  (`web.css:3327-3328`).
- El selector vive en un parcial propio, `_selector_modo.html`, que incluye `biblioteca.html`.
- Los destinos no cambian: `/ui/biblioteca?modo=gestion` y `/ui/biblioteca?modo=escaparate`.

**En el móvil:** a 480 px o menos, el control de vista oculta su texto y deja solo el icono
(`web.css:2679-2680`). El selector de modo no tiene icono, así que la regla `.barra-modo` debe mantener
el texto y el ancho natural de cada opción. A 320 px se leen enteras «Explorar» y «Escaparate», sin
desbordar la pantalla, y cada opción mide al menos 44 px de alto.

## R2. «Gestión» pasa a llamarse «Explorar» (D4)

- El texto visible del primer modo es **«Explorar»**. «Gestión» desaparece de la superficie: ni en
  etiquetas ni en textos.
- **El valor de la URL no cambia** (`modo=gestion`), igual que ningún otro valor persistido o de URL
  (§14.3). Los enlaces guardados por la persona siguen funcionando.
- Antes del código, el glosario (§14.1 de CLAUDE.md) gana la fila **«modos de la Biblioteca»**:
  - **Qué es:** las dos formas de ver `/ui/biblioteca`. «Explorar» sirve para buscar, filtrar y
    ordenar todas las series; «Escaparate» muestra bloques de portadas (seguir leyendo, recientes y
    redescubrir).
  - **Texto en la UI:** «Explorar», «Escaparate».
  - **NO usar:** «Gestión», «Gestionar», «Catálogo».
  - **Dónde:** `biblioteca.html`, `web/library.py`.

  Además, `gestion` y `escaparate` se añaden a la lista de valores de URL de §14.3.
- Los comentarios de código que dicen «Gestión» para referirse al modo pasan a decir «Explorar»
  (`_biblioteca_auxiliar.html:17`). Los identificadores (`modo`, `"gestion"`) se quedan como están.

## R3. Colecciones con su propia clase (V5)

- La lista de `colecciones.html` usa la clase **`colecciones-lista`**, con su propia regla en `web.css`.
  Hoy tiene el mismo aspecto que `arcos-lista`, así que no debe cambiar nada visible.
- `arcos-lista` se queda en las sagas y en las pantallas que ya la usan (búsquedas guardadas, previa de
  saga). Separar también esas queda fuera de alcance.

## Datos que toca

Ninguno: solo plantillas, CSS, textos y el glosario. Sin consultas nuevas, sin migración y sin JS.

## Pruebas

| Regla | Prueba |
|---|---|
| R1 | `test_selector_de_modo_es_un_grupo_con_aria_current` · `test_selector_de_modo_no_usa_primary` · `test_selector_de_modo_conserva_los_destinos` · `test_css_barra_modo_no_oculta_el_texto_en_movil` · `test_sin_reglas_de_selector_modo` |
| R2 | `test_el_modo_se_llama_explorar` · `test_gestion_no_aparece_en_la_superficie` (texto visible de la Biblioteca en los dos modos) · `test_url_modo_gestion_sigue_funcionando` · `test_glosario_define_los_modos_de_la_biblioteca` |
| R3 | `test_colecciones_usa_su_propia_clase` · `test_css_colecciones_lista_tiene_regla` |

Comprobación en el navegador, a 1280 y a 375 px: la Biblioteca en los dos modos. Además, a 320 px, el
selector entero a la vista, sin cortes.

Cambian pruebas ya fijadas, por R2:

- `tests/test_escaparate_1101.py:29` y `tests/test_escaparate_pg.py:77` buscan «Gestión»: pasan a
  buscar «Explorar».
- `tests/test_escaparate_1101.py:39` exige la clase `selector-modo` en `biblioteca.html`: pasa a exigir
  `barra-modo` en el parcial del selector.
- `tests/test_biblioteca_barra.py:245` cuenta los `barra-vista-opcion` de **toda** la página (esperaba 2,
  los de Tarjetas/Lista). Con el selector de modo son 4: la prueba pasa a contar solo dentro de
  `#control-vista`, que es lo que quería comprobar.
- El índice del glosario (`governance/glossary.md`) gana la fila «modos de la Biblioteca», como exige
  `tests/test_sdd_gobernanza.py` para cada concepto de §14.1.
- `tests/test_web_navegacion.py:488` excluye `selector-modo`. La exclusión de `barra-vista-opcion` ya
  cubre el selector nuevo, y la mención a `selector-modo` se retira.

## Fuera de alcance

- Cambiar el modo por defecto, que sigue siendo Explorar.
- Que el selector de modo cambie sin recargar la página (hx-get), como el de vista.
- Separar `arcos-lista` de búsquedas guardadas y de la previa de saga.
- Colecciones «ver antes que crear»: eso es BL-UX5 (lote 8), que se programa después de esta historia
  porque toca la misma plantilla.

## Decisiones del PO

- **D4 (aprobada el 2026-12-10).** El modo de buscar, filtrar y ordenar se llama «Explorar».
