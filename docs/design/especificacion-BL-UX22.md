# Especificación BL-UX22: tarjetas de la Biblioteca sin ruido (H8)

**Estado:** aprobada por el PO el 2026-12-23, con las decisiones A1, B y C como se recomendaban. Origen: hallazgo H8 de la
[revisión UX](revision-ux-coleccionista-2026-12-17.md), lote 17.

**Benchmark (§13 de CLAUDE.md):** no aplica. Es presentación de datos que la tarjeta ya tiene; sin modelo de datos,
ficheros del usuario, seguridad ni ciclo de descargas.

## Problema

Tarjeta de la vista «Explorar», a 375 px (en la Pi el 2026-12-17; vuelto a medir en local el 2026-12-22 con 8 series
de ejemplo y el CSS de `main@f43a1157`):

- **«0% leído · 0 de 100» y una barra vacía** en casi todas: 42 px por tarjeta para decir que no hay nada que decir.
- **El año y la tradición se escriben dos veces**, una encima de otra: «1940 · Grapa americana» y, debajo, las píldoras
  «1940» y «Grapa americana». El lector de pantalla también los dice dos veces.
- **Las píldoras miden 30 px de alto** (29 en la Pi); el mínimo del proyecto en pantalla táctil es 44.
- Con la densidad por defecto (Intermedia, dos columnas), cada tarjeta mide de 407 a 471 px de alto.

## Dependencia: PR #1576

La PR #1576 (otra línea de trabajo, abierta el 2026-12-22) modifica **esta misma tarjeta**: añade
`serie.lectura_en_curso`, el texto «En curso · N% leído · X de Y terminados» y `aria-label="{título}"` en el enlace.
BL-UX22 **se apoya en ello y no lo repite**: necesita `lectura_en_curso` para no esconder una lectura empezada con 0
números terminados. Los textos de esa PR no se cambian aquí.

## Alcance

`web/templates/_rejilla_biblioteca.html` (solo la rama de tarjetas), `static/web.css` y las pruebas. **Sin** ruta,
parámetro, consulta, modelo, migración ni JavaScript nuevos.

## Decisiones propuestas para el PO (la recomendación va primero)

- **A. Dónde quedan el año y la tradición.**
  - **A1 (recomendada): solo las píldoras**, de 44 px en pantalla estrecha o táctil; desaparece la línea de texto, en
    todas las anchuras. No se pierde ningún dato ni atajo, y hay una sola versión de la tarjeta.
  - A2: en el móvil, solo la línea de texto, sin píldoras. La tarjeta es más corta, pero en el móvil filtrar por año o
    tradición pasa a exigir abrir «Filtros».
- **B. Cuándo se enseña el progreso.** Recomendada: solo si hay algún número terminado o en curso. Alternativa: dejar
  siempre la barra y quitar solo el texto; sigue siendo una barra vacía en casi todas.
- **C. Orden con la PR #1576.** Recomendada: programar cuando esté fusionada. Alternativa: programar ya y resolver el
  conflicto en la segunda que se fusione; obliga a duplicar aquí la consulta de «en curso».

Medido en local con la densidad Intermedia (suma de las 8 tarjetas, alto de la rejilla). Las variantes se simularon con
CSS sobre la página actual, no con el código final:

| | 375 px | 320 px |
|---|---|---|
| Hoy | 1 840 px | 1 760 px |
| A1 + B | 1 669 px (−9 %) | 1 574 px (−11 %) |
| A2 + B | 1 447 px (−21 %) | 1 304 px (−26 %) |

En ningún caso hay desborde horizontal.

**Medido con el código final (2026-12-23, sobre `main@b3d3dec2`):** 1 706 px a 375 px (−7 %) y 1 618 px a 320 px (−8 %),
algo menos que la simulación: el texto «terminados» de la PR #1576 parte en dos líneas el progreso de las series con
lectura. Una fila sin lectura pasa de 449 a 393 px (375 px). Píldoras de 44 px o más; sin desborde a 375, 320 ni 1 280 px.

## R1. El progreso, solo si hay lectura

El bloque `.library-card-progreso` se pinta si `lectura_total > 0` **y** (`lectura_leidos > 0` **o**
`lectura_en_curso`). En otro caso no se pinta nada: ni barra ni texto. Una serie terminada sigue enseñando «100%».

## R2. Un dato, una vez

La tarjeta deja de pintar `.library-card-meta` y se retira su regla CSS. El año y la tradición quedan en
`.library-card-chips`, con sus etiquetas de siempre («Tebeo español», «Otra tradición»), sus enlaces y sus
`aria-label` («Filtrar por año: desde 1940»). Sin año ni tradición, el contenedor de píldoras no se pinta.

## R3. Píldoras de 44 px en pantalla estrecha o táctil

`.library-card-chips .chip-filtro` mide al menos 44 × 44 px con `(max-width: 640px), (pointer: coarse)`, la misma
condición que los números de la ficha (BL-UX18). Con ratón en escritorio no cambian. Las píldoras `.chip-filtro` de la
ficha de serie quedan fuera. El texto no baja de 14 px.

## R4. El nombre accesible no pierde el progreso

El `aria-label` del enlace sustituye a su contenido, así que con solo el título el progreso deja de oírse. Queda:

- sin lectura: «Thorgal»;
- con números terminados: «Thorgal, 3 de 8 números leídos»;
- con lectura en curso: «Thorgal, en curso, 0 de 2 números leídos».

El año y la tradición no se añaden: ya los dicen las píldoras. La barra interior pasa a `aria-hidden="true"`, sin
`role="progressbar"`: dentro de un enlace con nombre propio, repetiría lo mismo.

## R5. Lo que no cambia

La vista Lista, el Escaparate, el favorito, la lupa de la portada, las densidades, el foco al volver a una tarjeta
(`id="serie-…"`), `url_chip` y las consultas de la Biblioteca.

## Pruebas (una por criterio, escritas antes que el código)

En `tests/test_tarjetas_biblioteca_ux22.py`:

| Criterio | Prueba |
|---|---|
| R1: 0 leídos y nada en curso, sin barra ni «% leído» | `test_ux22_sin_lectura_no_hay_progreso` |
| R1: 3 de 8, con progreso | `test_ux22_con_lectura_se_ve_el_progreso` |
| R1: 0 leídos y uno en curso, con progreso | `test_ux22_una_lectura_en_curso_no_se_esconde` |
| R2: el año y la tradición se ven una sola vez por tarjeta | `test_ux22_anio_y_tradicion_una_sola_vez` |
| R2: sin año ni tradición no queda un contenedor vacío | `test_ux22_sin_datos_no_hay_pildoras` |
| R3: 44 px con la condición táctil, sin tocar la ficha (estática) | `test_ux22_pildoras_de_44_en_tactil` + medida en navegador a 375 y 320 px en la PR |
| R4: los tres nombres accesibles y la barra oculta | `test_ux22_nombre_accesible_con_progreso` |

Pruebas existentes que **cambian**, en el commit `test:` y con su motivo:

- `tests/test_web_library.py`: las cinco que leen `library-card-meta` (`test_la_tarjeta_dice_la_tradicion_como_el_filtro`,
  `test_tarjeta_tebeo_etiqueta_y_sin_valor_interno`, `test_tradicion_desconocida_tiene_fallback_y_no_deja_punto_colgando`,
  `test_tradicion_none_no_deja_punto_colgando`, `test_tradicion_none_sin_anio_deja_la_tarjeta_vacia`) pasan a mirar las
  píldoras. Lo que protegen se conserva: etiqueta en español, sin valor interno visible, sin «·» ni «None».
- `test_la_tarjeta_muestra_el_progreso_de_lectura` y `tests/test_web_progreso_lectura.py`: dejan de exigir
  `role="progressbar"` y `aria-valuenow` (R4); siguen exigiendo la cifra visible.

## Límites

- La mejora es de altura y claridad, **no de cuántas series caben enteras**: a 375 px, la portada sigue ocupando la
  mayor parte de la tarjeta.
- En «Intermedia» y «Compacta», «1940» y «Grapa americana» no caben en una línea y se apilan (100 px con A1).
  «Franco-belga (BD)» e «Hispanoamericano» se parten en dos líneas, como hoy.
- Una serie sin lectura ya no dice cuántos números tienes; ese dato sigue en su ficha.
- Las 8 series son de ejemplo y sin portada real. Tras el despliegue se mide en la Pi, solo lectura.
