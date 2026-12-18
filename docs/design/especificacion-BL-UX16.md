# Especificación BL-UX16: Novedades enseña primero lo mío (lote 13 de la revisión del 2026-12-17)

**Estado:** pendiente de aprobación del PO. Origen: hallazgo H2 y decisión D8 (aceptada el 2026-12-17) de la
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

## R1. Por defecto, solo lo mío

`GET /ui/novedades` sin parámetro enseña únicamente las novedades con `series_id`. La línea de resumen pasa a:

> N novedad(es) de tus series · **Ver las T de todas las series**

donde T es el total de la semana (con el filtro de editorial aplicado) y el enlace lleva a `?todo=1`.

## R2. «Ver todo» y vuelta

Con `?todo=1` se enseña la semana entera, con la línea «T novedades · N de tus series.» y el enlace «Ver solo
lo mío» (sin `todo`). El parámetro es un booleano opcional; cualquier otro valor se trata como ausente.

## R3. La elección sobrevive a la navegación

«Semana anterior», «Semana siguiente» y el formulario «Ver semana» conservan `todo` y `editorial`
(el formulario con un campo oculto).

## R4. Si lo mío está vacío, se dice y se ofrece lo demás

Con la vista por defecto, hay novedades en la semana pero ninguna mía: estado vacío «Esta semana no sale nada
de tus series» con el texto «Hay T novedades de otras series.» y el enlace «Ver todo». Si no hay ninguna
novedad en la semana, se mantiene el estado vacío actual («No hay novedades esta semana»).

## R5. Las editoriales ofrecidas son las de lo que se ve

El desplegable «Editorial» lista solo las editoriales de las novedades del alcance elegido (lo mío o todo), para
no ofrecer un filtro que deje la lista a cero.

## R6. «Editorial sin dato» no se pinta

Sin editorial no se escribe nada; el enlace «Ver en <fuente>» se queda. El dato sigue ausente en la API (`null`).

## Pruebas (una por criterio, escritas antes que el código)

| Criterio | Prueba |
|---|---|
| R1: la vista por defecto solo trae novedades con serie | `test_ux16_por_defecto_solo_lo_mio` |
| R1: la línea de resumen y el enlace «Ver las T…» | `test_ux16_resumen_y_enlace_ver_todo` |
| R2: `?todo=1` enseña todo y ofrece «Ver solo lo mío» | `test_ux16_todo_enseña_todo` |
| R2: un valor raro de `todo` cuenta como ausente | `test_ux16_todo_raro_cuenta_como_ausente` |
| R3: semana anterior/siguiente y formulario conservan `todo` | `test_ux16_la_navegacion_conserva_todo` |
| R4: lo mío vacío con otras series → estado vacío con «Ver todo» | `test_ux16_lo_mio_vacio_ofrece_ver_todo` |
| R4: semana sin nada → el estado vacío de siempre | `test_ux16_semana_sin_nada_mantiene_el_vacio` |
| R5: las editoriales ofrecidas son las del alcance | `test_ux16_editoriales_del_alcance` |
| R6: sin editorial no sale «Editorial sin dato» | `test_ux16_sin_editorial_no_se_pinta` |
| API sin cambios: `/api/novedades` sigue devolviendo todo | `test_ux16_la_api_no_cambia` |

Con `FakeSession` y `cargar_semana` sustituido, como el resto de `tests/test_novedades.py`.

## Lo que no se toca

El cruce por volumen de Comic Vine y por título (Norma y Panini), la caché, el aviso de fuentes caídas, el estado
«apagada», el chip «Te interesa» y la API.

## Límites

- **Efecto esperado en la Pi: la vista por defecto saldrá vacía esta semana** («Esta semana no sale nada de tus
  series. Hay 100 novedades de otras series.»). Es cierto con los datos de hoy, no un fallo; el coleccionista
  tiene «Ver todo» a un clic.
- No se ha comprobado si alguna de las 12 novedades de Panini debería casar con una serie en español: el cruce
  por título es el de siempre y no se toca aquí. Si se sospecha, es otra historia (medir antes de cambiar).
- No hay preferencia guardada: cada visita abre en «lo mío».
- Comprobación en la Pi tras el despliegue: abrir Novedades y ver el estado vacío con «Ver todo»; con «Ver todo»,
  las 100 novedades sin ningún «Editorial sin dato».
