# Idioma en las búsquedas de Biblioteca y Deseados

Estado: decisión de producto recogida en la especificación aprobada `especificacion-idioma-busquedas.md`.

## Objetivo

Permitir al coleccionista elegir un idioma de forma comprensible, por ejemplo «Español», al buscar ediciones o series. No confundir idioma con país ni con tradición.

## Situación comprobada en main

- Biblioteca ya filtra el idioma de la serie, pero lo pide como código de texto («es», «en»). Solo puede encontrar los registros que tienen ese dato.
- El buscador para añadir a Deseados consulta series ya catalogadas. Es distinto de la búsqueda externa de ediciones y del ciclo que busca descargas.
- En descubrimiento externo, GCD aporta idioma en algunos resultados; otras fuentes pueden no aportarlo. No debe inferirse a partir del país, la editorial, el título o la tradición.

## Propuesta

1. Ofrecer un selector legible de idioma en Biblioteca y en el buscador de series de Deseados, con «Todos los idiomas» como valor inicial. Con un idioma seleccionado, filtrar por el dato de idioma de la serie antes de aplicar límites y paginación.
2. Ofrecer la misma elección en el flujo de descubrimiento de ediciones externas accesible desde esas tareas. Filtrar por el idioma declarado por la fuente, sin inventar datos. Mantener el comportamiento actual cuando no se elija idioma.
3. Decisión del PO: mostrar los resultados sin idioma claramente identificados como «Idioma no indicado».
4. No prometer que el filtro de catálogo garantice el idioma de un archivo descargado: el buscador de descargas es un flujo distinto y sus resultados no siempre declaran el idioma de forma fiable. Su posible filtrado requiere análisis y contrato propios.

## Validación prevista

Cubrir búsquedas locales con idioma coincidente, distinto y ausente; interacción con los demás filtros y búsquedas guardadas; filtros aplicados antes de límites; fuentes externas con idioma declarado y ausente; selección por teclado y conservación de la elección al actualizar resultados. Los escenarios exactos dependen de la decisión sobre idioma desconocido y de las capacidades reales de cada fuente.
