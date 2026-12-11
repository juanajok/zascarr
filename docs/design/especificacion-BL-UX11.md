# Especificación BL-UX11: buscar en tu biblioteca desde cualquier pantalla

**Estado:** aprobada por el PO el 2026-12-11. D5 aprobada el 2026-12-11 (buscador global, solo sobre la biblioteca; las fuentes siguen en Descubrir). Lote 9 de la [revisión UX del 2026-12-09](revision-ux-coleccionista-2026-12-09.md), hallazgo F2.

**Benchmark (§13 de CLAUDE.md):** no aplica. Es un formulario `GET` hacia una pantalla que ya filtra por `q`; no toca datos, ficheros ni seguridad.

## Problema

Para buscar una serie que ya tienes hay que ir primero a Biblioteca. Desde Inicio, el único campo de búsqueda va a las fuentes externas («No busca entre lo que ya tienes»), así que quien teclea ahí un título que posee no lo encuentra.

## R1. Campo en la navegación

Un formulario `<form method="get" action="/ui/biblioteca" role="search">` con un `<input type="search" name="q">` y una etiqueta «Buscar en tu biblioteca».

- **Escritorio:** en la barra lateral, entre el selector de tema y el menú.
- **Móvil:** como primer elemento del panel «Más». La barra inferior no cambia.
- Como las entradas secundarias del menú, sale dos veces en el DOM y CSS muestra solo una por tamaño; los `id` son distintos (`q-nav` y `q-nav-mas`).
- Sin JavaScript nuevo. `maxlength="200"`, igual que el resto de buscadores de la app.
- **No se pinta en `/ui/biblioteca`**: allí ya está su propio buscador y habría dos campos `q`.
- Enviar con el campo vacío no hace nada (`required`).

## R2. Inicio

Antes del bloque de las fuentes, un bloque «Buscar en tu biblioteca» con el mismo formulario (`id="q-inicio-biblioteca"`) y una frase de entrada de ≤ 20 palabras. El bloque de las fuentes conserva su título y su formulario; solo cambia la frase que lo acota: «No busca entre lo que ya tienes: para eso, «Buscar en tu biblioteca».» (sin «arriba»: una indicación de posición no es accesible, y `test_igualar_referencias` G2 la prohíbe)

## R3. Lo que no cambia

- La Biblioteca filtra por `q` como hoy; no se toca su servicio ni sus filtros.
- El atajo `/` o `Ctrl+K` sigue solo en Biblioteca (`biblioteca-atajo.js`). Hacerlo global depende de V4 (ADR de JavaScript) y queda fuera.
- Descubrir y las fuentes de metadatos no cambian.
- Sin migraciones, sin datos nuevos, sin dependencias.

## R4. Aspecto y accesibilidad

Texto a 14 px como mínimo; objetivo táctil de al menos 44 px; el foco visible usa el anillo de siempre; la etiqueta es `label` real (clase `sr` en la barra, visible en Inicio). Sin trama ni sombra dura (no es un botón principal). Sin amarillo: el botón «Buscar» de la barra es neutro.

## Pruebas (una por criterio)

| # | Criterio | Prueba |
|---|---|---|
| T1 | R1: el formulario existe, es `GET` a `/ui/biblioteca`, con `role="search"`, `name="q"` y etiqueta | `test_barra_lateral_tiene_buscador_de_biblioteca` |
| T2 | R1: dos instancias con `id` distintos (barra y «Más») | `test_buscador_sale_en_barra_y_en_mas_con_ids_distintos` |
| T3 | R1: no sale en `/ui/biblioteca` | `test_no_hay_buscador_global_en_la_propia_biblioteca` |
| T4 | R1: sin JavaScript nuevo (ni `<script>` ni fichero en `static/`) | `test_buscador_global_no_anade_javascript` |
| T5 | R2: Inicio lo pone antes del bloque de fuentes | `test_inicio_busca_en_la_biblioteca_antes_que_en_las_fuentes` |
| T6 | R2: la frase del bloque de fuentes remite al campo de arriba | `test_inicio_fuentes_remite_al_buscador_de_biblioteca` |
| T7 | R3: `GET /ui/biblioteca?q=` filtra (ya existe) | trazado a la prueba vigente de la Biblioteca |
| T8 | R4: tamaño de texto y objetivo táctil en el CSS | `test_web_css_contraste` y una aserción nueva de 44 px |

## Límites conocidos

- Busca por título, como el campo de Biblioteca; no busca en editoriales, personajes ni notas.
- En el móvil queda a un toque de «Más». Ponerlo siempre visible exigiría una cabecera que hoy no existe.
