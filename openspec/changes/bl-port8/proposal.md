# Portada del archivo en «Por revisar»

## Necesidad

En «Por revisar», la mayoría de las tarjetas no muestran la portada del archivo. La causa
comprobada es que la tarjeta y su endpoint solo usan el extractor ZIP: un `.cbr` que de verdad es
RAR, que es el caso dominante, no pide ni pinta ninguna imagen. Ver la portada del archivo ayuda a
decidir si es el número que se busca y a contrastarlo con la portada de la fuente.

El lector RAR, la caché de miniaturas por archivo y los topes ya existen para la ficha del número
(BL-INF4). Esta historia los reutiliza para «Por revisar» sin añadir dependencias.

## Alcance

- Predicado sin E/S para decidir si una tarjeta pide portada, incluido un RAR candidato cuando
  `LECTOR_RAR_ENABLED` está encendido.
- Servicio de miniatura por `File.id` suelto, reutilizando `covers/v3/numero/<file_id>.jpg`, la
  huella por tamaño/`mtime`, la cola de generación y las marcas ya existentes.
- Endpoint `/ui/pendientes/{file_id}/portada` sirviendo la miniatura cacheada.
- Pruebas y actualización de las expectativas ZIP-only de la tarjeta.

Fuera: PDF/EPUB, comparación lado a lado con la portada de la fuente, miniaturas en «Pendientes por
carpeta» y «Pendientes sueltos», generación al registrar, ajustes nuevos, migración, JavaScript
nuevo y cambios en `puede_tener_portada` o `extract_cover_thumbnail`.

## Referencia

El contrato detallado, los criterios de aceptación y las pruebas previstas están en
`docs/design/especificacion-BL-PORT8-miniatura-por-revisar.md`. Propuesta pendiente de aprobación
del PO; sin código.
