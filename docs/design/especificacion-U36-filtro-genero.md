# U36 — La Biblioteca filtra por género

Estado: aprobada por el PO al fusionar la PR #1663 (squash `bd922268`); desplegada en la Pi el 2026-12-29 (`bd92226`).

## Problema

La ficha de una serie muestra sus géneros, pero el panel de Filtros de Biblioteca no ofrecía
ningún control para usarlos. La persona que buscaba «ciencia ficción» o «misterio» tenía que
adivinar etiquetas concretas, abrir Colecciones o ir ficha a ficha. Los géneros llegan de las
fuentes como nombres libres (con espacios, tildes y signos), no como una taxonomía cerrada.

## Contrato

- **U36-C01.** El panel de Filtros de Biblioteca incluye un campo visible «Género»
  (`name="genero"`, `id="f-genero"`), con el valor actual, un texto de ejemplo y límite de
  longitud. Es un campo de texto, no un selector cerrado, porque los géneros son nombres libres.
- **U36-C02.** Al filtrar, una serie entra si alguno de sus géneros, normalizado, contiene el
  texto escrito normalizado. El cotejo no distingue mayúsculas, tildes ni signos; el texto se
  recorta, se limita a 100 caracteres y los caracteres de control se descartan con aviso. Un
  campo vacío no filtra.
- **U36-C03.** El filtro se combina con el resto (búsqueda, tradición, editorial, colección…)
  y funciona igual en la página completa y en el fragmento HTMX. El estado viaja en la URL
  canónica y en las búsquedas guardadas; se puede quitar con su chip y con «Limpiar filtros».
- **U36-C04.** No cambian datos, esquema, API ni el contrato de filtros existente. No se añade
  JavaScript: el campo usa el formulario y el disparo `change` ya existente.
- **U36-C05.** `SeriesService.list_series` y `list_series_paginado` aceptan `genre` opcional y
  lo aplican con una subconsulta por `series_genres`; no se duplica la lógica en el router.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U36-C01/C02/C03 | `tests/test_filtro_genero_pg.py::test_filtra_por_genero_y_combina_con_la_busqueda`: dos series con géneros distintos; «ciencia ficcion» sin tilde devuelve solo la de ciencia ficción, el campo conserva el valor, aparece el chip «Género: ciencia ficcion» y la búsqueda «estrellas» se combina. |
| U36-C01/C02 | `tests/test_filtro_genero_pg.py::test_un_genero_sin_tilde_encuentra_el_nombre_con_tilde`: la misma serie se encuentra escribiendo sin tildes y sin mayúsculas. |
| U36-C03/C04 | `tests/test_web_retorno.py::test_allowlist_derivada_de_la_ruta_y_sincronizada` y `test_cada_filtro_canonico_vuelve_entero` incluyen `genero`; `test_biblioteca_barra.py::test_panel_tiene_labels_visibles_y_los_siete_filtros` exige el campo; `test_busquedas_guardadas.py::test_forma_guardable_conserva_el_genero` comprueba que la búsqueda guardada lo conserva. |
| U36-C05 | El mismo test PostgreSQL ejercita el servicio real a través de la ruta; `test_series_service.py` conserva las llamadas existentes sin `genre` y el filtro es opcional. |

## Fuera de alcance

- Crear, editar o normalizar géneros; eso pertenece al enriquecimiento.
- Exponer el filtro en la API JSON.
- Cambiar la etiqueta de las etiquetas (tags) o permitir etiquetas con espacios.
- Un selector de géneros con taxonomía cerrada.

## Notas de implementación

- El campo se añade a `_filtros_panel_campos.html`; no necesita opciones ni una consulta extra,
  así que no cambia el presupuesto de SELECT de la Biblioteca.
- La condición usa `normalize_title` en Python y `f_title_norm` en SQL, las mismas reglas de
  plegado que la búsqueda de títulos; la semilla y los nombres de género no se tocan.
- `Filtros`, `_leer_filtros`, `_qs`, `_contexto`, `_filtros_activos`, `_filtros_de_consulta` y
  las seis rutas que leen el estado del filtro incorporan `genero`.

## Extensión posterior

[U43](especificacion-U43-genero-en-espanol.md) amplía el mismo filtro con las etiquetas
españolas y los alias de las fuentes (`Sci-Fi`/`sci_fi` → «Ciencia ficción»,
`horror` → «Terror»), sin cambiar la tabla ni la condición de que el nombre sea libre.
