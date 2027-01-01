# Validación BL-PORT9 — Chrome real contra la Pi (2026-12-29)

**Build:** Pi en `a1fd9006` (incluye #1666 y el arreglo #1668; aún no #1669).
**Navegador:** Chrome 159.0.8154.112, headless, por CDP, contra la UI servida por la Pi.
**Autenticación:** sesión de operador generada desde la base; no se usó ni se mostró la contraseña.
No se cambió la configuración de producción. La sesión, las capturas y los artefactos temporales se
borraron al terminar. **No se publican capturas:** contienen datos de la biblioteca real (criterio
E2 del repo).

## Caso con coincidencia

Se usó un pendiente real con una candidata que la medición de §6 daba por coincidente.

| Comprobación | Resultado |
|---|---|
| Chip visible | PASS: `La portada coincide con la del nº N.` |
| Portadas | PASS: cargan la local (240 px) y la de la fuente (320 px) |
| Ausencia de negativa | PASS: no aparece «no se parece» |
| Texto | PASS: chip y didascalias a 14 px |
| 1280, 375 y 320 px | PASS en el bloque del resultado: chip, botón y figuras sin desborde interno |
| Claro y oscuro | PASS; el chip cambia de fondo y los textos siguen legibles |
| Foco | PASS: Tab desde «Añadir esta serie a tu biblioteca» llega a «Comparar…»; `:focus-visible` con anillo de 3 px |

## Hallazgos

1. **500 al comparar (corregido).** Antes del arreglo, todas las comparaciones devolvían 500.
   `ruta_previa_de_archivo` hacía `rollback()` y el endpoint leía después `archivo_row.file_name`,
   que SQLAlchemy había caducado; la carga perezosa lanzaba `MissingGreenlet`. Se capturó el nombre
   antes de la previa y se añadieron dos pruebas de regresión. Corregido en #1668 (`a1fd9006`).
2. **Desbordamiento previo del título de carpeta (corregido en #1669).** A 320/375 la página del
   asistente tenía `scrollWidth` ~464 px: el `h2.titulo-frase` con la ruta de carpeta medía 429 px
   en un hueco de 250. El bloque de portadas no desbordaba. Se añadió `overflow-wrap: anywhere` a
   `.titulo-frase` y una prueba en `tests/test_web_css_320.py`. La repetición de la medida del
   viewport en la Pi tras desplegar #1669 queda pendiente.

## No ejecutado

- **Caso sin insignia con dos portadas:** el pendiente elegido para repetirlo dejó de estar
  pendiente durante la sesión. La ausencia de insignia y el endpoint están cubiertos por pruebas.
- **Fandom:** la muestra de §6 es solo de Comic Vine; no se ha medido contra Fandom.
- Lector de pantalla, Firefox, Safari y móvil real.
