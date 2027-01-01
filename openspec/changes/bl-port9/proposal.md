# Portada del número en las candidatas de las fuentes

## Necesidad

En «Buscar edición en las fuentes» desde un archivo pendiente (BL-ALTA1), las candidatas son series y
su portada es la de la serie. Esa imagen no permite decidir bien un número concreto ni distinguir
ediciones similares. La portada del número sí puede hacerlo, pero la búsqueda no la trae: hay que
pedírsela a la fuente de cada candidata.

La persona puede además tener la portada local del archivo, ya extraída y cacheada por BL-PORT8.
Enseñar las dos y, si una medición lo acredita, una pista de parecido, ayuda a decidir entre fuentes
sin automatizar la decisión.

## Alcance

- En la búsqueda con alcance un archivo, mostrar la portada local del archivo.
- Por candidata y a petición, consultar su fuente para la portada del número leído del archivo.
- Enseñar la portada del número de la fuente y, solo tras la medición previa, una pista de
  coincidencia. Nunca se ordena, preselecciona ni descarta una candidata.
- Servicio, endpoint HTMX, pruebas y medición go/no-go; sin dependencia, migración ni JavaScript
  nuevos.

Fuera: comparar la portada de la serie, el alcance carpeta, fuentes que no dan portada de número,
OCR, PDF/EPUB, matcher, enriquecedor y la decisión automática.

## Referencia

El contrato detallado, los criterios, las pruebas y las decisiones para el PO están en
`docs/design/especificacion-BL-PORT9-comparar-portadas-candidatas.md`. Aprobada por el PO el
2026-12-28; la comparación visual está implementada y la medición de §6 se ejecutó: umbral
11/64, 0 falsos positivos, muestra solo de Comic Vine. La insignia positiva está implementada con
ese umbral y no se muestra la negativa. Fusionada en #1666 (`4ac610ec`) y desplegada; el 500 de
comparación se corrigió en #1668 (`a1fd9006`) y el desbordamiento del título de carpeta en #1669.
