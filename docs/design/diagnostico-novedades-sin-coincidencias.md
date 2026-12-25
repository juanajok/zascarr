# Diagnóstico: por qué Novedades no casa ninguna novedad con la biblioteca (2026-12-18)

**Alcance:** solo lectura. Datos que la Pi ya tenía (`/api/novedades` de la semana 14–20 de diciembre, servido de
caché, y `SELECT` sobre `series`); sin consultas externas nuevas ni llamadas al modelo. Pedido por el PO al aprobar
[BL-UX16](especificacion-BL-UX16.md). **No cambia el cruce**: es insumo para una historia posterior.

## Resultado

De 100 novedades, 0 casan con una serie. Hay tres causas distintas, y ninguna es un fallo del código de cruce:

| Hallazgo | Evidencia | Qué significa |
|---|---|---|
| **1. Las 88 de Comic Vine no tienen nada de tu biblioteca.** | Sus 88 identificadores de volumen frente a `series.comic_vine_id` (139 series con id): **0 coincidencias**. Los títulos son revistas semanales y manga japonés (Weekly Shonen Jump, Big Comic Spirits, Young King…). | El cruce por volumen funciona; simplemente no hay solape esta semana. La biblioteca es 240 `american`, 31 `tebeo`, 9 `manga`. |
| **2. Comic Vine solo trae lo que tiene `cover_date` dentro de la semana, y eso deja fuera casi todo lo americano.** | Las fechas de las 88 son 14, 15, 16, 17, 18 y 20 de diciembre (días sueltos, las de una revista semanal). Ninguna es el día 1 de un mes. La consulta filtra `cover_date:desde\|hasta` (`comic_vine.py::issues_by_cover_date`), y la grapa americana lleva cover_date del día 1 del mes (a menudo meses por delante de su venta). | Con este filtro, una semana normal solo recoge publicaciones semanales. Es una limitación de la fuente de datos elegida, no de los títulos de la biblioteca. La docstring ya avisa de que `store_date` es «la fecha de venta» y a menudo está vacía para futuros. |
| **3. «Editorial sin dato» en las 88 es por construcción.** | `field_list` pide `id,issue_number,cover_date,store_date,volume,site_detail_url`; el objeto `volume` de Comic Vine trae solo `id` y `name`, no la editorial. La editorial solo se rellena si el número casa con una serie local (`publisher_name`). | No es un dato que falte: nunca se pidió. BL-UX16 deja de pintar el texto. Pedirla costaría una consulta por volumen (y respetar el rate limit de Comic Vine). |
| **4. Las 12 de Panini no casan por la forma de los títulos.** | Los 12 empiezan por el nombre de la colección: «Biblioteca Green Lantern de Geoff Johns 18», «Biblioteca Superman 19», «Biblioteca Vertigo. The Sandman 2»… `_buscar_por_titulo` casa por título exacto o por **prefijo** (`Batman` → `Batman 24`); el prefijo del título local tiene que ir al principio. Series locales con nombre parecido: «Green Lantern», «SUPERMAN», «The Sandman». No hay en la biblioteca ninguna serie con «Biblioteca …», «100% Marvel» ni «Archivos DC» en el título. | El texto de la serie está **dentro** del título comercial, no al principio, y las colecciones de Panini son otra cosa que la serie original (una «Biblioteca Superman» recopila varias series). Unirlas por contención de palabras daría falsos positivos. Un caso real de «posible coincidencia» no se puede afirmar sin decidir qué es «la misma serie». |

## Sobre el límite de 100

Las 100 son todo lo disponible, no un corte: `issues_by_cover_date` pagina con `offset` hasta `number_of_total_results`
(un límite de 100 por página, y hubo 88 de Comic Vine en una sola página) y las 12 restantes son las de Panini.

## Coincidencias ambiguas descartadas

No se pueden medir desde la salida de la API: `construir_semana` no registra qué descarta. Habría que añadir
un modo de diagnóstico al cruce o ejecutar `_buscar_por_titulo` sobre los 12 títulos con las 287 series; con los
títulos de arriba el resultado a mano es «sin candidata» en todos (ninguna serie local tiene un prefijo válido).

## Para una historia posterior (no se hace aquí)

1. **Usar `store_date`** (o ambas fechas) en la consulta de Comic Vine para que la semana recoja la grapa americana.
   Es la causa con más efecto sobre «lo mío». Requiere medir antes con una semana real (qué parte de las series
   de la biblioteca aparecería) y revisar el espaciado de peticiones (`utils/cortesia.py`).
2. **Cruce de Panini por contención** de las palabras de una serie local en el título comercial, solo con
   unanimidad y como sugerencia, nunca como vínculo automático (patrón de «medir antes de automatizar»).
3. Editorial de Comic Vine: no pedirla por defecto; si hace falta, tomarla de la serie local cuando casa.
