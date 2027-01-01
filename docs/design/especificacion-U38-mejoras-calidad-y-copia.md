# U38 — Mejoras explica la calidad y muestra la copia actual

Estado: aprobada por el PO al fusionar la PR #1663 (squash `bd922268`); desplegada en la Pi el 2026-12-29 (`bd92226`).

## Problema

La pantalla de Mejoras enseña «Tu copia: básica · propuesta: alta» y «18 semillas» sin
explicar qué significan esos términos, y no dice qué archivo de la biblioteca es la copia
actual. Al crear una propuesta, el escaneo ni siquiera guardaba el `file_id` de esa copia,
aunque el modelo tiene la columna; con ella vacía la ficha de la propuesta no podía
identificarla.

## Contrato

- **U38-C01.** La página incluye una ayuda desplegable que explica los niveles de calidad
  («básica», «media», «alta» y «sin datos») y qué son las semillas. No se añade JavaScript.
- **U38-C02.** Cada propuesta muestra «Archivo actual: «nombre»» cuando `UpgradeProposal.file_id`
  resuelve a un archivo; si no hay archivo, «Archivo actual: no consta».
- **U38-C03.** Al crear una propuesta, `escanear_mejoras` guarda el `file_id` de la copia
  actual de mejor calidad (el mismo archivo que decide `current_tier`). Las propuestas ya
  existentes con `file_id` vacío muestran «no consta» salvo que U39 resuelva al vuelo la copia
  actual desde los archivos del número.
- **U38-C04.** No cambian el escaneo, la descarga, el descarte, el token ni la sustitución.
  La lista añade el `outerjoin` al archivo, sin una consulta por fila; U39 puede añadir una
  sola consulta de respaldo para propuestas antiguas sin archivo. Las pruebas de BL-D3 y BL-D3
  legal siguen en verde.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U38-C01/C02 | `tests/test_web_mejoras_lista.py::test_lista_de_mejoras_y_estado_vacio`: la página muestra la ayuda de calidad/semillas y «Archivo actual: «Batman 001.cbz»». |
| U38-C02 | `tests/test_web_mejoras_lista.py::test_mejoras_sin_archivo_actual_lo_dice`: una propuesta sin archivo muestra «Archivo actual: no consta». |
| U38-C03 | `tests/test_upgrades_pg.py::test_escanear_crea_propuesta_y_no_repite`: tras el escaneo, `listar_mejoras` devuelve el archivo actual con su nombre. |
| U38-C04 | `tests/test_upgrades_pg.py` y `tests/test_web_mejoras_lista.py`: acciones, contadores y claves de la página sin cambios; no se añade una consulta por fila. |

## Fuera de alcance

- Cambiar los niveles de calidad o la puntuación de los releases.
- Explicar el tamaño en MB ni otros metadatos de la descarga.
- Rellenar retroactivamente propuestas antiguas sin `file_id` mediante migración (U39 las
  resuelve al vuelo).
- Modificar la descarga o la importación.

## Notas de implementación

- `ArchivoActual` gana `file_id: UUID | None = None`; `archivos_actuales` lo rellena. El
  escaneo elige el archivo de mayor calidad y guarda su id en `UpgradeProposal.file_id`.
- `MejoraPendiente` gana `archivo: File | None = None`; `listar_mejoras` hace `outerjoin`
  sobre `File.id == UpgradeProposal.file_id`. `historial_mejoras` y `obtener_mejora` no
  necesitan el archivo y conservan el valor por defecto.
- La plantilla añade un `<details>` de ayuda y una línea «Archivo actual» por propuesta.
