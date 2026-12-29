# U31 — La vista previa de organizar avisa si el archivo ya está en la biblioteca

Estado: aprobada por el PO al fusionar la PR #1663 (squash `bd922268`); desplegada en la Pi el 2026-12-29 (`bd92226`).

## Problema

En «Por revisar», el primer pendiente de la ronda era una copia idéntica de un número que ya estaba
en la biblioteca. La tarjeta lo proponía a la serie correcta y «Ver antes de organizar» mostraba el
destino, el nombre final y la garantía de que nunca reemplaza un archivo; **no decía que ya había
otra copia con el mismo contenido**. La persona solo descubría el duplicado si abría Duplicados por
su cuenta, que es lo contrario de una vista previa que decide con información.

## Contrato

- **U31-C01.** Si el archivo que se va a organizar tiene otra fila `File` no desaparecida con el
  mismo `sha256_hash` (y no es él mismo), la vista previa muestra un aviso de copia idéntica antes
  de los botones de confirmar.
- **U31-C02.** El aviso nombra el otro archivo y, si se conoce, la serie y el número a los que está
  vinculado. Si no hay hash o no hay ninguna otra copia, no inventa un aviso.
- **U31-C03.** El aviso no bloquea la confirmación ni cambia el POST, el nombre final, la copia
  verificada ni la retirada. No escribe, no crea operaciones y no borra nada.
- **U31-C04.** Si el archivo ya está asignado a esa publicación, se mantiene el resultado actual
  (`ya_asignado`) y no se añade el aviso de duplicado.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U31-C01/C02 | `tests/test_pendientes_previa_pg.py::test_previa_avisa_si_el_archivo_es_una_copia_identica`: dos `File` con el mismo hash, uno vinculado a otra serie; la previa informa del otro archivo y de su serie. |
| U31-C01/C02 | `tests/test_pendientes_previa_pg.py::test_previa_calcula_destino_y_no_escribe`: un solo archivo; el aviso queda vacío. |
| U31-C03 | El mismo test de la previa comprueba que no hay `AsignacionOperacion` y que el archivo sigue en su sitio. |
| U31-C04 | `tests/test_pendientes_previa_pg.py::test_previa_de_archivo_ya_asignado_no_avisa`: un archivo ya vinculado a la publicación mantiene `ya_asignado` y no añade aviso. |
| U31-C03 | `tests/test_pendientes.py::TestPreviaAsignacion::test_la_previa_pinta_el_aviso_de_copia_identica` renderiza la plantilla y comprueba el texto y que «Confirmar y organizar» sigue presente. |

## Fuera de alcance

- Bloquear la organización de una copia idéntica.
- Moverla automáticamente a cuarentena o enlazarla.
- Buscar duplicados por nombre; solo por contenido ya conocido (`sha256_hash`).

## Notas de implementación

- `PreviaAsignacion` gana `aviso_duplicado: str = ""`; `previsualizar_asignacion` consulta una vez
  las otras filas con el mismo hash y no desaparecidas, con `Issue`/`Series` opcionales.
- La plantilla `_previa_asignacion.html` pinta el aviso con el mismo lenguaje de aviso que el tomo
  único y conserva los botones; no toca la vista previa que ya era `ya_asignado`.
