# Especificación BL-UX16: Novedades enseña primero lo mío (lote 13 de la revisión del 2026-12-17)

**Estado:** aprobada por el PO el 2026-12-18 con cuatro enmiendas (A–D, ya incorporadas abajo). Origen: hallazgo H2 y decisión D8 (aceptada el 2026-12-17) de la
[revisión UX del 2026-12-17](revision-ux-coleccionista-2026-12-17.md).

**Benchmark (§13 de CLAUDE.md):** no aplica. Cambia qué se enseña por defecto en una pantalla de solo lectura; sin
modelo de datos, sin migración, sin ficheros del usuario ni seguridad.

## Problema (medido en la Pi, solo lectura, 2026-12-18)

`/ui/novedades` abre con **todas** las novedades de la semana: 100 (88 de Comic Vine, 12 de Panini), la línea
dice «100 novedades · 0 de series que sigues» y 88 filas llevan «Editorial sin dato». Lo que le importa al
coleccionista (lo suyo) no se distingue y hay que recorrer la lista entera.

Datos de la Pi: 287 series (139 con id de Comic Vine), 6 con política «faltantes», 82 deseos activos.
**Ninguna de las 100 novedades de esta semana casa con una serie de la biblioteca** (`series_id` nulo en todas): son
sobre todo revistas semanales japonesas de Comic Vine.

## Alcance

`web/novedades.py` (parámetro nuevo y filtro), `services/novedades.py` (filtro puro) y la plantilla
`novedades.html`. **Sin cambios** del cruce con las series (`construir_semana`), del origen de los datos, de la
caché, de la API `/api/novedades`, de los textos de cabecera ni de la edición de Ajustes.

## Qué es «lo mío»

Una novedad es **mía** si casa con una serie de la biblioteca (`series_id` no nulo). Eso incluye las que sigues
(`interes`: deseo o política de búsqueda) y las que solo tienes; las primeras siguen llevando el chip «Te interesa».

## Cálculo

`completa` = la semana. `alcance` = `completa` (con `?todo=1`) o solo las novedades con `series_id` (por defecto).
`visible` = `alcance` con el filtro de editorial. `T` = novedades de `completa` con el filtro de editorial aplicado;
`N` = novedades de `visible` con `series_id`.

## R1. Por defecto, solo lo mío

`GET /ui/novedades` sin parámetro enseña únicamente las novedades con `series_id`. La línea de resumen:

> N novedad(es) de tus series · **Ver las T de todas las series**

El enlace lleva a `?todo=1`, conservando semana y editorial.

## R2. «Ver todo» y vuelta

Con `?todo=1` se enseña la semana entera, con «T novedades · N de tus series.» y el enlace «Ver solo lo mío»
(sin `todo`). El parámetro es un booleano opcional: solo `1` lo activa; cualquier otro valor cuenta como ausente.

## R3. La elección sobrevive a la navegación

«Semana anterior», «Semana siguiente» y el formulario «Ver semana» conservan `todo` y `editorial` (el formulario
con un campo oculto para `todo`).

## R4. Estados vacíos distintos (enmiendas A y B)

Cuando `visible` está vacío, **no se vuelve sola a «Ver todo»**: el coleccionista debe poder comprobar de un
vistazo que no hay nada suyo. El mensaje depende de la causa, en este orden:

| Situación | Mensaje |
|---|---|
| `completa` vacía (ninguna fuente consultada trae novedades) | «No hay novedades disponibles esta semana.» (sin enlaces) |
| Hay un filtro de editorial | «No hay novedades para esta editorial.» + botón «Quitar filtro de editorial». Si la vista es «lo mío» y `T > 0`, además «Hay T novedades de esta editorial entre todas las series.» + «Ver todas las novedades» |
| Vista «lo mío», sin filtro, `completa` con novedades | «No hemos encontrado novedades de tus series esta semana.» + «Hay T novedades disponibles entre todas las series.» + botón «Ver todas las novedades» (`?todo=1`) |
| Alguna fuente ha fallado | El aviso de cobertura incompleta («No se pudo consultar: …») se mantiene encima, junto a cualquiera de los anteriores |

El texto dice «no hemos encontrado», no «no hay»: el sistema afirma lo que sabe (no hubo coincidencias), no que
ninguna publicación debiera haber casado (ver Límites).

## R5. Las editoriales ofrecidas son las del alcance, y el filtro activo no se oculta (enmienda C)

El desplegable «Editorial» lista las editoriales de `alcance` (lo mío o todo), antes de filtrar. Si hay una editorial
activa que no está en esa lista (p. ej. se eligió en «Ver todo» y se volvió a «lo mío»), **se añade igualmente** y
queda seleccionada. Mientras haya un filtro de editorial, una línea «Editorial: X · **Quitar filtro**» lo
muestra y lo elimina, haya o no resultados.

## R6. «Editorial sin dato» no se pinta

Sin editorial no se escribe nada; el enlace «Ver en <fuente>» se queda. El dato sigue ausente en la API (`null`).

## R7. El subtítulo dice lo que hace (enmienda D)

> Novedades de la semana según Comic Vine, Norma y Panini, comparadas con las series de tu biblioteca.

(Antes: «…cruzado con las series que sigues», que ya no es cierto.)

## Pruebas (una por criterio, escritas antes que el código)

| Criterio | Prueba |
|---|---|
| R1: la vista por defecto solo trae novedades con serie | `test_ux16_por_defecto_solo_lo_mio` |
| R1: la línea de resumen y el enlace «Ver las T…» | `test_ux16_resumen_y_enlace_ver_todo` |
| R2: `?todo=1` enseña todo y ofrece «Ver solo lo mío» | `test_ux16_todo_ensena_todo` |
| R2: un valor raro de `todo` cuenta como ausente | `test_ux16_todo_raro_cuenta_como_ausente` |
| R3: semana anterior/siguiente y formulario conservan `todo` y editorial | `test_ux16_la_navegacion_conserva_todo` |
| R4/A: lo mío vacío → texto preciso, T y «Ver todas las novedades», sin volver sola | `test_ux16_lo_mio_vacio_ofrece_ver_todas` |
| R4/B: semana sin nada → «No hay novedades disponibles esta semana.» | `test_ux16_semana_sin_nada_mantiene_el_vacio` |
| R4/B: editorial que deja la lista vacía → «Quitar filtro de editorial» | `test_ux16_editorial_vacia_ofrece_quitar_filtro` |
| R4/B: fuente caída → el aviso se mantiene junto al vacío | `test_ux16_fuente_caida_se_mantiene_con_el_vacio` |
| R5: las editoriales ofrecidas son las del alcance | `test_ux16_editoriales_del_alcance` |
| R5/C: el filtro activo fuera del alcance sigue en el desplegable y se puede quitar | `test_ux16_filtro_activo_no_se_oculta` |
| R6: sin editorial no sale «Editorial sin dato» | `test_ux16_sin_editorial_no_se_pinta` |
| R7/D: el subtítulo nuevo | `test_ux16_subtitulo_dice_biblioteca` |
| API sin cambios: `/api/novedades` sigue devolviendo todo | `test_ux16_la_api_no_cambia` |

Con `FakeSession` y `cargar_semana` sustituido, como el resto de `tests/test_novedades.py`. Se ajusta una prueba
existente: `test_la_pantalla_vacia_usa_el_estado_vacio` pasa a esperar «No hay novedades disponibles esta semana».

## Lo que no se toca

El cruce por volumen de Comic Vine y por título (Norma y Panini), la caché, el aviso de fuentes caídas, el estado
«apagada», el chip «Te interesa» y la API.

## Límites

- **Efecto esperado en la Pi: la vista por defecto saldrá vacía esta semana** («No hemos encontrado novedades de tus
  series esta semana. Hay 100 novedades disponibles entre todas las series.»). Es cierto con los datos de hoy, no un fallo; el coleccionista
  tiene «Ver todo» a un clic.
- No se ha comprobado si alguna novedad debería haber casado (Panini en español, Comic Vine sin editorial): el cruce
  no se toca aquí. Se diagnostica aparte, solo lectura (decisión del PO, 2026-12-18); si sale algo, es otra
  historia (medir antes de cambiar).
- No hay preferencia guardada: cada visita abre en «lo mío».
- Comprobación en la Pi tras el despliegue: abrir Novedades y ver el estado vacío con «Ver todo»; con «Ver todo»,
  las 100 novedades sin ningún «Editorial sin dato».
