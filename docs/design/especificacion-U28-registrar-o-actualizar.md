# U28 — Registrar y actualizar la biblioteca se ven como tareas distintas

Estado: implementada y probada en la corrección de la ronda (2026-12-20); pendiente de revisión del PO antes de fusionar.

## Problema

En Duplicados conviven dos promesas que el usuario lee como la misma:

- El bloque de registro ofrece «Buscar archivos sin registrar» y dice «Buscar solo mira nombres y
  rutas; no cambia nada».
- Justo después, «Actualizar la biblioteca» dice «mira lo que hay ahora en tu biblioteca y lo
  registra».

Además la introducción «Antes de meter tu colección en el catálogo…» aparece cuando la biblioteca
ya está registrada, y «Todavía no se ha actualizado» convive con una revisión del disco del mismo
día. El usuario no sabe si hay una tarea, dos o tres; cuál registra de verdad; ni si la biblioteca
está pendiente.

## Contrato

- **U28-C01.** La entrada de Duplicados no presupone una biblioteca sin registrar: desaparece
  «Antes de meter tu colección en el catálogo» de la introducción. El estado concreto
  («Tu biblioteca ya está registrada») se lee en el bloque que lo conoce, que conserva la
  explicación de primera vez. La misma frase no se usa para los dos estados.
- **U28-C02.** La acción de primer nivel que registra archivos nuevos es «Actualizar la
  biblioteca» (`BL-R9`). La búsqueda incremental heredada de #326 se conserva, pero se presenta
  como paso previo dentro de un desplegable; su botón dice «Ver archivos nuevos (solo lectura)»
  y no es principal. El paso de confirmación del registro sigue existiendo después de esa vista
  previa. No puede haber dos botones de primer nivel que prometan registrar lo mismo.
- **U28-C03.** «Todavía no se ha actualizado» es el estado de la actualización de la biblioteca
  (`rescan`), no el de la auditoría ni el de la adopción. Cuando `rescan` haya terminado se lee
  la fecha real de esa operación; el informe de duplicados se fecha como revisión y la
  disponibilidad de archivos como comprobación, no como actualización ni revisión.
- **U28-C04.** No cambian los servicios de adopción, registro incremental ni rescan; no se toca
  el contenido de la biblioteca ni el disco. La unificación de la entrada es de presentación.
  Si el PO decide retirar la acción heredada, se hace en una PR con su propia justificación.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U28-C01 | `test_auditoria_no_presupone_biblioteca_sin_registrar`: el HTML no contiene «Antes de meter tu colección»; el bloque de registro conserva «Tu biblioteca ya está registrada» cuando corresponde. |
| U28-C02 | `test_auditoria_una_sola_accion_de_primer_nivel_que_registra`: en el HTML, «Ver archivos nuevos (solo lectura)» no es principal y está dentro de un desplegable; «Actualizar la biblioteca» es la vía de registro de primer nivel. |
| U28-C03 | `test_fecha_de_actualizacion_y_comprobacion_no_se_mezclan`: con un `rescan` reciente, el bloque de actualización muestra su fecha; disponibilidad y duplicados conservan sus fechas y sus nombres. |
| U28-C04 | Pruebas de `test_web_auditoria.py`, `test_registro_incremental*` y `test_rescan*`: mismos datos, rutas y escrituras; sin migración. |

## Fuera de alcance

- Decidir aquí si se retira el registro incremental de #326.
- Cambiar la adopción inicial, el rescan o la auditoría.
- Reescribir la pantalla de Duplicados (eso es V11).

## Notas de implementación

- La introducción de Duplicados es neutral y ya no presupone una biblioteca sin registrar.
- La búsqueda manual queda dentro de un desplegable con el rótulo «Ver archivos nuevos (solo
  lectura)»; «Actualizar la biblioteca» es la vía de registro de primer nivel.
- La disponibilidad se llama «comprobación de archivos», no «revisión de la biblioteca».
- Pruebas: `tests/test_web_auditoria.py::TestIndex::test_la_intro_no_presupone_biblioteca_sin_registrar`,
  `tests/test_registro_incremental.py::TestPantallaIncremental::test_la_busqueda_manual_es_un_paso_previo_y_no_el_principal`,
  `tests/test_disponibilidad.py::TestMensajes::test_la_fecha_de_disponibilidad_se_llama_comprobacion`
  y las pruebas existentes de rescan y registro.
