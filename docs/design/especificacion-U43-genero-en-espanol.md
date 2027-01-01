# U43 — Los géneros conocidos se leen y se filtran en español

Estado: aprobada para implementar por el PO (adelante, 2026-12-29); pendiente de fusión y despliegue.

## Problema

La validación de U36 en la Pi mostró dos cosas que el catálogo sintético escondía:

- la ficha y el filtro usan `Genre.name`. Las fuentes traen nombres como «Sci-Fi»,
  «Action» o «Psychological», y la tabla de géneros canónicos tiene su traducción
  (`name_es`) solo en las filas semilla;
- hay filas de género nacidas de la fuente (`Sci-Fi`) separadas de la canónica
  (`sci_fi`), y series enlazadas a la primera. En la base real, «AKIRA» tiene
  «Sci-Fi», «Action», «Psychological» y «horror»; «Ciencia ficción» devuelve 0,
  «Sci-Fi» devuelve 1, y «Terror» tampoco se encuentra aunque `horror` tenga
  `name_es = 'Terror'`.

## Contrato

- **U43-C01.** La ficha muestra la etiqueta española de cada género: si
  `Genre.name_es` existe, se usa; si no, se usa la etiqueta conocida de un alias
  de fuente; si el nombre es desconocido, se muestra tal cual. Los géneros
  repetidos por alias se deduplican en la ficha.
- **U43-C02.** El filtro de género de Biblioteca acepta las etiquetas españolas y
  los alias conocidos de las fuentes, sin distinguir mayúsculas, tildes ni
  signos. «Ciencia ficción» encuentra una serie enlazada a «Sci-Fi»; «Terror»
  encuentra una enlazada a «horror»; «Sci-Fi» y «sci_fi» siguen encontrándola.
- **U43-C03.** No se crean, reescriben ni migran filas de `genres` o
  `series_genres`. No se inventan series ni géneros que no estén en la base:
  «Misterio» sigue dando 0 si ninguna serie tiene un género equivalente.
- **U43-C04.** El filtro sigue combinando con búsqueda, tradición y el resto de
  filtros, y conserva URL, chip y «Limpiar filtros». No añade JavaScript, una
  consulta por fila ni dependencias.
- **U43-C05.** El mapa de etiquetas y alias vive en un módulo puro de `core`; la
  ficha y el filtro comparten ese mapa, para que no se separen otra vez.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U43-C01/C05 | `tests/test_generos.py`: etiquetas de `name_es`, «Sci-Fi», «Action», «Psychological», «horror», un alias repetido y un nombre desconocido; la deduplicación conserva el orden. |
| U43-C02 | `tests/test_filtro_genero_pg.py::test_ciencia_ficcion_y_terror_por_sus_alias`: con series enlazadas a `Sci-Fi` y `horror`, los filtros «Ciencia ficción», «Terror», «Sci-Fi» y «sci_fi» devuelven las series correctas. |
| U43-C03 | La misma prueba comprueba que no hay géneros nuevos en la base y que «Misterio» no devuelve una serie sin ese género. |
| U43-C04 | Las pruebas existentes de U36 (combinación, mayúsculas, chips, URL) siguen en verde; no hay JS nuevo. |
| U43-C01 | `tests/test_filtro_genero_pg.py::test_ficha_muestra_la_etiqueta_espaniola`: la ficha de una serie enlazada a `Sci-Fi` contiene «Ciencia ficción», no «Sci-Fi». |

## Fuera de alcance

- Migrar las filas duplicadas de `genres` o normalizar los datos de origen.
- Traducir géneros desconocidos o inventar una taxonomía cerrada.
- Añadir cobertura de géneros a las series que no tienen ninguno: la validación
  mostró que solo 2 series de la biblioteca real tienen género enlazado.
- El género en la API JSON; esta historia es la ficha y el filtro de Biblioteca.

## Notas de implementación

- `core/generos.py`: grupos `etiqueta española → alias normalizados`; funciones
  puras para etiqueta, patrón de búsqueda y etiquetas de una serie.
- `services/series.py`: el filtro sustituye el `LIKE` único por un `OR` de
  patrones sobre `Genre.name` y `Genre.name_es`, dentro de la misma subconsulta.
- `web/routes.py`: filtro Jinja `generos` para la ficha; `series_detail.html` lo
  usa en lugar de `map(attribute="name")`.
- No se añade migración. Las filas existentes se interpretan al leer.
