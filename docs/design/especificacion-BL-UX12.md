# Especificación BL-UX12: distinguir colecciones, listas, sagas y búsquedas guardadas (F4, lote 11)

**Estado:** propuesta, pendiente de aprobación del PO (2026-12-14). Parte de la
[decisión F4](ui-u10/decision-agrupaciones-F4-2026-12-14.md): la prueba descartó la entrada «Agrupaciones» y
recomendó el menú actual **con frases** ([resultados](ui-u10/resultados-agrupaciones-F4.md)).

**Benchmark (§13 de CLAUDE.md):** no aplica. Son textos y enlaces sobre pantallas existentes, sin datos, ficheros,
seguridad ni ciclo de búsqueda; la evidencia es la prueba F4 (simulada, aceptada por el PO).

## Problema

Hay cuatro maneras de agrupar y el nombre sola no dice cuál es cuál. En la prueba, con el menú actual y sin frases,
**5 de 5** personas dudaron al buscar «Listas» frente a «Sagas en orden» (T1) y **5 de 5** al buscar «Colecciones»
(«¿qué es una colección aquí? yo tengo una colección entera», T3). Con las mismas frases a la vista (menú C) las
dudas bajaron de 13 a 4 de 15 y las cinco personas lo eligieron como el más claro.

Las pantallas ya explican qué son **una vez abiertas** (cada una tiene su subtítulo): lo que falta es la frase
**antes de elegir**, en el menú y en los dos enlaces de Biblioteca. Además, hoy hay un fallo de vocabulario:
el subtítulo de Sagas dice «Listas de lectura que cruzan series», justo el nombre que el glosario (§14) reserva
a las **listas**.

## Alcance

Textos, un campo nuevo en el menú y enlaces. **Sin URL nuevas ni cambiadas, sin modelo de datos ni migración, sin
entrada nueva en el menú** (la descarta F4) y sin tocar la barra inferior del móvil.

**Fuera de alcance (y por qué):**

- Reordenar el menú del móvil: la prueba no lo midió y la evidencia no lo justifica; si se quiere, historia aparte.
- Renombrar «Colecciones» o «Estado de la colección» (glosario §14): la frase la sitúa; un cambio de nombre es una
  decisión de glosario con su propia historia.
- Pantalla de entrada con las cuatro cosas: es la opción B, descartada.

## Las cuatro frases (texto canónico)

Son las que se probaron en F4; viven **una sola vez** en `web/menu.py` (`FRASES_AGRUPACIONES`) y se exponen a las
plantillas como ya se hace con `ENTRADAS`.

| Clave | Frase |
|---|---|
| `colecciones` | Grupos de series que tú armas; ZascArr busca solo lo que les falta. |
| `listas` | Números concretos en el orden en que quieres leerlos; pueden mezclar series. |
| `sagas` | Los números de una historia que cruza series, en el orden en que ocurre. |
| `busquedas` | Filtros de la Biblioteca guardados con un nombre; se recalculan cada vez que los abres. |

## R1. Menú: frase bajo «Colecciones» y «Listas»

- `Entrada` gana `ayuda: str | None = None`; solo `colecciones` y `listas` la llevan. Las demás entradas no.
- La macro `ui.menu` la pinta bajo la etiqueta, en `<span class="nav-ayuda">` **dentro del enlace**, en la barra
  lateral de escritorio y en el panel «Más» del móvil (ambos salen de la misma lista). Para el lector de pantalla
  se enlaza con `aria-describedby` (el nombre accesible del enlace sigue siendo «Colecciones» / «Listas»).
- La barra inferior del móvil no cambia (esas dos entradas no están en ella).
- Tamaño: 14 px como mínimo (`.875rem`, prueba `test_web_css_contraste`); la frase puede ocupar varias líneas.
  No se acorta: la que se probó es la completa.

## R2. Biblioteca: frase bajo «Sagas en orden» y «Búsquedas guardadas»

- `_biblioteca_auxiliar.html`: el botón «Sagas en orden» lleva debajo la frase de `sagas` (`.caption`, enlazada con
  `aria-describedby`). Los demás botones del grupo no cambian.
- «Búsquedas guardadas» aparece hoy de dos formas (`biblioteca.html` y `_busquedas_lista.html`): como `<details>`
  «Búsquedas guardadas (N)» cuando hay alguna y como enlace cuando falla la carga. En las dos lleva debajo la frase de
  `busquedas`. **Cuando no hay ninguna guardada sigue sin mostrarse nada** (no se inventa un hueco vacío).

## R3. Lista y saga se enlazan con la diferencia

- Subtítulo de Sagas (`arcos.html`): de «Listas de lectura que cruzan series, en el orden que marca cada arco.» a
  **«La historia de un arco, en el orden en que ocurre; puede cruzar series.»** (≤ 20 palabras). Se retira la
  palabra «lista» para sagas, como manda el glosario.
- Bajo ese subtítulo, un enlace en `.caption`: **«¿Quieres tu propio orden? Mira Listas.»** → `/ui/listas`.
- En Listas (`listas.html`), bajo el subtítulo: **«¿Buscas una historia que ya viene ordenada? Mira Sagas en orden.»**
  → `/ui/arcos`.
- El subtítulo de Listas no cambia («Agrupa números concretos en el orden en que quieres leerlos.»).

## R4. «No toca tus archivos» junto a las acciones que crean

Según §6 de CLAUDE.md (la garantía va junto a la acción con efecto), una línea en `.caption` bajo el botón que envía:

| Dónde | Texto |
|---|---|
| «Crear colección» (`colecciones.html`) | Crear una colección no mueve ni cambia ningún archivo. |
| «Crear lista» (`listas.html`) | Crear una lista no mueve ni cambia ningún archivo. |
| «Revisar el fichero» (importar CBL, `listas.html`) | Solo se lee el fichero; no se mueve ni se cambia ningún archivo tuyo. |

## R5. Glosario (§14 de CLAUDE.md)

Se añade, **antes de usar las frases en la interfaz**, una regla de contexto en §14.2: «Colección, lista, saga y
búsqueda guardada se distinguen con las cuatro frases de BL-UX12 (`web/menu.py::FRASES_AGRUPACIONES`); en
superficie, «lista» nunca nombra una saga.» y se actualiza la fila de **saga / arco** para decir que su pantalla
no la llama «lista».

## Lo que no se toca

URL, rutas, orden del menú, barra inferior, contadores, formularios y sus campos, modelo y servicios.

## Pruebas (una por criterio, escritas antes que el código)

| Criterio | Prueba |
|---|---|
| R1 solo `colecciones` y `listas` llevan ayuda | `test_menu_solo_colecciones_y_listas_llevan_frase` |
| R1 la frase sale en el menú renderizado, con el texto canónico | `test_menu_pinta_la_frase_de_colecciones_y_listas` |
| R1 el nombre accesible del enlace no cambia y la frase va por `aria-describedby` | `test_frase_del_menu_se_enlaza_con_aria_describedby` |
| R1 el panel «Más» del móvil tiene las frases y la barra inferior no | `test_movil_frases_en_mas_y_no_en_la_barra` |
| R1 las URL del menú no cambian | `test_urls_del_menu_sin_cambios` |
| R2 «Sagas en orden» lleva su frase | `test_biblioteca_sagas_con_frase` |
| R2 «Búsquedas guardadas» la lleva en el `<details>` y en el enlace de fallo; sin búsquedas no pinta nada | `test_biblioteca_busquedas_con_frase_y_sin_hueco` |
| R3 el subtítulo de Sagas ya no dice «lista» | `test_sagas_subtitulo_sin_la_palabra_lista` |
| R3 Sagas y Listas se enlazan | `test_sagas_enlaza_a_listas`, `test_listas_enlaza_a_sagas` |
| R4 las tres garantías, junto a su botón | `test_garantia_no_toca_archivos_en_crear_y_importar` |
| Las frases viven una sola vez | `test_frases_unicas_en_menu_py` (ninguna plantilla las repite a mano) |
| Texto ≥ 14 px, sin tramas nuevas | cubierto por `test_web_css_contraste`; se amplía si se añade una clase |
| R5 el glosario recoge la regla | `test_glosario_recoge_las_cuatro_frases` |

Comprobación visual antes de fusionar, **a 1280 px y a 375 px** (panel «Más» abierto): que la frase no tape el foco ni
descuadre el menú, y que «Colecciones» y «Listas» sigan siendo objetivos de 44 px.

## Límites

- Las frases se probaron **una vez**, con personas simuladas; no se han probado otras redacciones ni con personas.
- La prueba daba las frases en el menú; en la pantalla real el menú es una barra más estrecha: por eso la
  comprobación visual a dos anchos forma parte de la historia.
- Deuda de F4: la sesión real con personas sigue pendiente y, si contradice, se revisa esta historia.

## Cómo se trabaja: SDD + TDD

1. `spec:` esta especificación aprobada por el PO. 2. `test:` las pruebas de la tabla fallan por la razón esperada
(rojo acreditado en la PR). 3. Implementación mínima hasta el verde, sin comportamiento fuera de esta lista.
4. `refactor:` con todo en verde. Cierre en `docs/BACKLOG.md` con la nota de cómo se cerró.
