# Medición — RSS de Prowlarr por indexador (2026-12-29)

Lectura en la Pi (`main@246d83b5`), sin escrituras. Se consultaron los **24 indexadores
seleccionados** con el endpoint Torznab de Prowlarr `/{id}/api?t=search` y sin `query` (Prowlarr
trata la búsqueda vacía como feed de novedades). Las credenciales no se imprimen.

| Comprobación | Resultado |
|---|---:|
| Indexadores seleccionados | 24 |
| Declaran `supportsRss` | **24 de 24** |
| Feeds consultados a la vez (concurrencia 2) | 24 |
| Tiempo total | 16,72 s |
| Respuestas 200 | 14 (894 ítems) |
| Respuestas 429 | **10** |
| Bytes recibidos | 4.395.548 (≈4,2 MiB) |

Conclusión: los 24 soportan RSS, pero **no se pueden consultar los 24 en la misma pasada**. Diez
indexadores devolvieron 429; además, una sola respuesta puede superar 1 MiB. La activación tiene
que rotar indexadores y limitar la pasada. La medida fija el coste antes de activar: el lote 6
entra con **6 feeds por pasada**, un cursor por indexador y una ventana de **2 días**; los que
fallen no avanzan su última sincronización válida y vuelven en otra pasada.

`supportsRss` es una propiedad del indexador en `/api/v1/indexer`; no es una prueba de que el
tracker responda siempre: el 429 observado es parte del coste que el lote debe absorber.
