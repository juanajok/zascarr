# U39 — Mejoras resuelve la copia actual de las propuestas antiguas

Estado: aprobada por el PO al fusionar la PR #1663 (squash `bd922268`); desplegada en la Pi el 2026-12-29 (`bd92226`).

## Problema

U38 guarda el `file_id` de la copia actual al crear una propuesta, pero las propuestas que ya
existían antes de ese cambio tienen `file_id` vacío y Mejoras muestra «Archivo actual: no
consta». No se quiere añadir una migración de datos ni escribir en una pantalla de lectura:
basta con resolver la copia actual desde los archivos que el número tiene ahora.

## Contrato

- **U39-C01.** Al listar una propuesta pendiente sin archivo resuelto (`file_id` vacío o que
  no apunta a un archivo), `listar_mejoras` elige entre los archivos no desaparecidos del
  número el de mayor calidad según `calidad_de_archivo`. Si no hay archivos, deja `archivo`
  vacío y la plantilla sigue mostrando «Archivo actual: no consta».
- **U39-C02.** La resolución no escribe en la base de datos: no rellena `file_id` ni cambia
  `current_tier`. Las propuestas nuevas siguen usando el archivo guardado por el escaneo.
- **U39-C03.** Se usa como máximo una consulta adicional por página, solo si hay propuestas
  sin archivo resuelto. No se consulta una vez por fila.
- **U39-C04.** No cambian el listado, el contador, las acciones, el token ni las escrituras de
  Mejoras. Si la propuesta tiene archivo guardado, se sigue mostrando ese.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U39-C01 | `tests/test_upgrades_pg.py::test_listar_mejoras_resuelve_la_copia_actual_de_una_propuesta_antigua`: con dos archivos actuales y la propuesta sin `file_id`, devuelve el de mayor calidad. |
| U39-C01 | `tests/test_upgrades_pg.py::test_listar_mejoras_sin_archivos_actuales_no_inventa_copia`: sin archivos en el número, `archivo` es `None` y la propuesta sigue en la lista. |
| U39-C02 | La misma prueba comprueba que `UpgradeProposal.file_id` sigue vacío después de listar. |
| U39-C03 | La implementación agrupa las propuestas sin archivo y hace una sola consulta `IN`; la prueba de dos propuestas sin archivo cubre que ambas se resuelvan. |
| U39-C04 | `tests/test_web_mejoras_lista.py` y `tests/test_upgrades_pg.py` siguen en verde sin tocar la plantilla. |

## Fuera de alcance

- Una migración que persista el `file_id` de propuestas antiguas.
- Cambiar la calidad guardada en la propuesta o rescanear automáticamente.
- Mostrar más de un archivo por número.

## Notas de implementación

- `listar_mejoras` reúne los `issue_id` de propuestas sin archivo resuelto y consulta una vez
  los `File` no desaparecidos de esos números; elige el de mayor calidad con
  `calidad_de_archivo` y empata de forma estable por `id`.
- Usa `dataclasses.replace` sobre `MejoraPendiente`; el resto de campos y la plantilla no
  cambian.
- U38-C03 se actualiza para remitir a esta resolución; la pantalla sigue mostrando «no consta»
  cuando no hay archivos.
