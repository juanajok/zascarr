# Recuperar «Deshacer conversión» desde la ficha

Estado: aprobada por el PO el 2026-12-05. Caso observado en la Pi: AIDP 20 se convirtió a CBZ y conservó su CBR, pero al volver a la ficha desapareció el acceso a «Deshacer». El resultado inmediato sí lo ofrece.

## Contrato propuesto

- En «Archivos por número», ofrecer «Deshacer conversión» para un CBZ cuyo registro tiene `metadata_.conversion.estado == "convertida"`. No confundir con «Desvincular».
- La acción abre la vista previa existente `/ui/series/{serie}/archivos/{archivo}/convertir/deshacer`, también por HTMX, con enlace navegable sin JavaScript. No ejecuta la operación directamente.
- La vista previa existente decide si falta el original; la confirmación existente vuelve a validar el archivo, el original, los bloqueos y la compartición. Mostrar el enlace no garantiza que se pueda ejecutar.
- No ofrecer el enlace para CBZ sin conversión registrada, conversiones revertidas ni CBR. No hacer consultas adicionales ni acceso al disco por cada fila al dibujar la ficha.
- No cambiar la conversión, la cuarentena, el tratamiento de archivos compartidos, los permisos ni los límites de tamaño.

## Verificación

1. La ficha recuperada muestra la acción para conversión vigente y la ruta apunta a la vista previa correcta.
2. No aparece para conversiones revertidas, metadatos ausentes o mal formados ni archivos sin CBZ.
3. La vista previa conserva el bloqueo si falta el original; la confirmación mantiene las protecciones existentes.
4. El enlace funciona tanto con HTMX como mediante navegación normal y no se confunde con «Desvincular».
