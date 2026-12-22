# Especificación BL-UX18: ficha de serie, cifras y cabecera en el móvil (lote 15 de la revisión del 2026-12-17)

**Estado:** aprobada por el PO el 2026-12-22, con las decisiones A, B y C como se recomendaban. Origen: hallazgos H3 y H5 de la
[revisión UX del 2026-12-17](revision-ux-coleccionista-2026-12-17.md) (lote 15 de su tabla).

**Benchmark (§13 de CLAUDE.md):** no aplica. Textos, maquetación y plegado de una pantalla de solo lectura; sin
modelo de datos, sin ficheros del usuario, sin seguridad ni ciclo de búsqueda.

## Problema

**H3, «dos cifras para lo mismo»: no es una discrepancia de datos, es una etiqueta mal puesta.** En la ficha de
Batman Vol 1 la cabecera dice «407 en tu biblioteca, 310 te faltan» y los desplegables, «Ver los 377 números que
tienes» y «Ver los 280 números que faltan». 407 − 30 = 377 y 310 − 30 = 280: el 30 es `limite` (`series_detail.html`,
`{% set limite = 30 %}`): se enseñan los 30 primeros y el desplegable cuenta **los que quedan**, pero lo llama «los N
números que tienes/faltan», como si fuera el total. Una frase que parece contradecir a la cabecera, con razón.

**H5, la cabecera en el móvil** (medida en la Pi a 375 px, Batman Vol 1, 716 números):

1. **Solape.** El botón «Continuar el #428» (326–370 px) pisa 6 px la línea «716 números en total» (empieza en 364).
   Causa probable, **por verificar en el navegador antes de tocar el CSS**: `.series-leer` es un `<p>` con un botón en
   línea de `min-height: 44px`; la línea del párrafo es más baja que el botón y este se sale por abajo.
2. **Objetivos táctiles.** Los números del listado son chips de 29 px de alto (< 44 px, la regla del proyecto en
   pantallas estrechas). El índice «Números · Sagas · Datos…» (`.ficha-nav .btn`) fija 40 px.
3. **Demasiado antes del índice.** Una acción principal, cuatro botones y dos desplegables preceden al índice.
4. **Peso.** 10 777 px de página y 2 557 controles, casi todos chips de números: 407 «tienes» + 310 «faltan» + el resto.

## Alcance

`series_detail.html` (títulos y desplegables de «Números de la serie», el `<p class="series-leer">`) y `web.css`
(`.series-leer`, `.chip-enlace`, `.ficha-nav .btn`, reglas de pantalla estrecha). **Sin** URL nuevas ni cambiadas, sin
cambios en los contratos HTMX de las previas de número (`hx-get` de `numero_presente`), sin modelo ni migración, sin
tocar la cabecera de escritorio.

## Decisiones propuestas para el PO (la recomendación va primero)

- **A. Plegar «En tu biblioteca» por defecto: sí, cuando haya más de 30 números** (recomendada). Lo accionable es
  «Te faltan»; lo que ya tienes se consulta. Con 30 o menos números se enseña entero, como hoy. Alternativa: plegar solo
  en el móvil (más reglas, dos comportamientos).
- **B. Chips de 44 px solo en pantalla estrecha o táctil** (`max-width: 640px` o `pointer: coarse`)
  (recomendada). En escritorio con ratón, los chips de hoy no cambian. Alternativa: 44 px en todas partes (el listado
  de una serie larga crece mucho en escritorio).
- **C. Reordenar la cabecera móvil para acercar el índice: no en esta historia** (recomendada). No hay medición que
  diga qué moverlo ni cuánto; se mide al terminar R1–R4 y, si sigue siendo largo, es otra historia (ver Límites).

## R1. Una cifra por concepto (H3)

- Los encabezados llevan el total: «**Te faltan (310)**» y «**En tu biblioteca (407)**». La cifra de la cabecera
  («407 en tu biblioteca, 310 te faltan») y la de los encabezados salen de la misma cuenta (`present|length`,
  `missing|length`), no de dos sitios.
- Los desplegables dicen lo que cuentan: «**Ver los 377 números restantes**» (antes, «…que tienes» / «…que faltan»).
  «Publicaciones sin número» y «Tomos y especiales» ya dicen «más» y no cambian.
- Cuando se pliega todo (R3), el desplegable lleva el total: «**Ver los 407 números que tienes**».

## R2. El botón principal no se solapa (H5.1)

- `.series-leer` pasa a `display: flex` (el botón fija la altura de su fila); sin alturas fijas en el párrafo.
- La causa se confirma primero en el navegador a 375 px; si es otra, se corrige esta sección antes de programar.

## R3. «En tu biblioteca» plegado por defecto (decisión A)

- Si `present|length > limite`, la lista de números que tienes va **entera** dentro de un `<details class="ficha-mas">`
  cerrado, con el encabezado «En tu biblioteca (N)» visible fuera. Con `limite` o menos, se enseña entera, sin
  desplegable. «Te faltan» sigue enseñando sus 30 primeros y plegando el resto.
- El contenido plegado sigue en el HTML (no se pide a demanda): reducir el DOM queda fuera (ver Límites).

## R4. Objetivos de 44 px (H5.2, decisión B)

- En `max-width: 640px` o `pointer: coarse`, `.chip-enlace` mide **al menos 44 × 44 px** (la zona pulsable, no el
  dibujo del chip) y el hueco entre chips no baja de 7 px.
- En esas mismas condiciones, `.ficha-nav .btn` pasa de 40 a **44 px**.

## Pruebas (una por criterio, escritas antes que el código)

| Criterio | Prueba |
|---|---|
| R1: los encabezados llevan el total y coincide con la cabecera | `test_ux18_los_titulos_llevan_el_total_y_cuadran_con_la_cabecera` |
| R1: los desplegables dicen «restantes» y su cifra es total − límite | `test_ux18_los_desplegables_dicen_restantes` |
| R1: nunca «que tienes/que faltan» con la cifra de lo que queda | `test_ux18_ningun_desplegable_llama_total_a_lo_que_queda` |
| R2: `.series-leer` es flex y no fija altura | `test_ux18_el_boton_principal_no_se_sale_de_su_parrafo` |
| R3: con más de 30 números, «En tu biblioteca» va plegado y con el total | `test_ux18_en_tu_biblioteca_va_plegado_si_hay_mas_de_treinta` |
| R3: con 30 o menos se enseña entero, sin desplegable | `test_ux18_con_treinta_o_menos_se_enseña_entero` |
| R3: «Te faltan» sigue visible (30 primeros) | `test_ux18_te_faltan_sigue_a_la_vista` |
| R4: chips de 44 px en estrecho/táctil y no en escritorio | `test_ux18_chips_de_numero_44px_solo_en_estrecho_o_tactil` |
| R4: índice de la ficha a 44 px en estrecho/táctil | `test_ux18_el_indice_mide_44px_en_estrecho` |
| Sin regresión: previa de número (`hx-get`) y chips «leído»/«leyendo» | `test_ux18_los_chips_conservan_la_previa_y_el_estado_de_lectura` |

Pruebas existentes que **cambian** (se ajustan en el commit `test:`, con su motivo): `tests/test_web_series.py`
(`…números que faltan` / `…que tienes` → «restantes», líneas ~1409–1411, y el recuento de `ficha-mas`),
`tests/test_ficha_serie_maquetacion.py` (el bloque con `ficha-mas`) y `tests/test_web_series_sin_numero.py`
(`<h2>En tu biblioteca</h2>` pasa a llevar la cifra). Una prueba del CSS por criterio de R2 y R4 (como en BL-UX17); la
comprobación visual va en el navegador.

## Lo que no se toca

La cabecera de escritorio, las acciones y su garantía, el orden de las secciones, las previas de número, la lógica de
huecos (`huecos`, `missing`, `present`) y los textos de la cabecera.

## Límites

- **Medición:** la Pi está en solo lectura y por tanda; la revisión del 2026-12-17 ya midió 375 px. Para esta historia
  se mide **en local** (render con datos de prueba de una serie de 700 números, a 375 px) antes y después, y en la Pi
  tras el despliegue si el PO lo autoriza.
- **El peso de la página no baja con R3**: lo plegado sigue en el HTML (2 557 controles). Pedirlo al abrir (como ya
  hace «Elegir portada» con `toggle`) es otra historia con su propio riesgo (previas, foco, pruebas).
- **Acercar el índice** (H5.3) no se ataca aquí (decisión C): se mide tras R1–R4 antes de mover nada.
- El listado más largo en el móvil por los chips de 44 px (R4) se compensa con el plegado de R3; en una serie de pocos
  números no se nota.
