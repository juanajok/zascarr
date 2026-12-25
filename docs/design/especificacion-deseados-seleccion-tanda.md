# Selección por tandas en Deseados

**Estado:** aprobada por el responsable del producto en la conversación.

En Deseados se puede marcar cualquier cantidad de filas y el límite aparece al pulsar «Buscar seleccionados».
`POST /ui/wishlist/buscar-lote` admite hasta ocho deseos por tanda (`MAX_LOTE`), muestra candidatos y espera
una confirmación individual antes de enviar una descarga.

## Contrato

- **C1. Selección de la lista.** Junto a «Buscar seleccionados» se ofrecen «Marcar todos» y «Desmarcar todos».
  Solo cuentan las filas de la lista actual con casilla de búsqueda. Si hay más de ocho, la primera acción se
  rotula «Marcar hasta 8». Mantiene los deseos ya marcados y completa la selección por orden de la lista
  hasta el límite. «Desmarcar todos» vacía la selección. Marcar o desmarcar opera en la propia pantalla.
- **C2. Límite antes de buscar.** El navegador toma el mismo límite que el servidor. Al llegar a ocho,
  las casillas restantes quedan deshabilitadas y las marcadas se pueden desmarcar. Junto a los controles se
  muestra «8 de 8 seleccionados. Has alcanzado el límite por tanda.» El recuento se anuncia también a lectores
  de pantalla. Al desmarcar una fila se habilitan de nuevo las demás casillas y se actualiza el recuento.
- **C3. Cambios en la lista.** Si una operación de Deseados añade, quita o sustituye una fila, se vuelve a
  calcular el recuento y qué casillas se pueden usar. Se conservan las marcas de las filas que siguen en
  la lista sin reemplazarse. El rótulo de la acción masiva se adapta a la cantidad de filas seleccionables.
- **C4. Envío y efectos.** «Buscar seleccionados» envía las filas marcadas al formulario existente. El
  servidor conserva el rechazo de las peticiones con más de ocho identificadores distintos y el aviso con
  selección vacía. La selección no guarda datos, no busca y no envía descargas. La búsqueda y la confirmación
  individual de un candidato conservan su comportamiento.

## Pruebas de aceptación

| Criterio | Prueba | Comprobación |
|---|---|---|
| C1 | `test_marcado_masivo_respeta_filas_elegibles_y_marcas_previas` | Con menos de ocho, marca todas las filas con casilla. Con más, conserva una marca al final y completa hasta ocho en orden. «Desmarcar todos» deja el recuento a cero. |
| C2 | `test_seleccion_manual_avisa_y_bloquea_la_novena` | Ratón y teclado. Al marcar el octavo se anuncia el límite, la novena casilla queda deshabilitada y desmarcar una vuelve a habilitarla. |
| C3 | `test_seleccion_se_actualiza_al_cambiar_filas_htmx` | Una inserción, una eliminación y una sustitución de fila actualizan el límite disponible y conservan las marcas de las filas intactas. |
| C4 | `test_solo_buscar_seleccionados_envia_las_marcas`, `test_mas_de_ocho_no_busca` y `test_buscar_lote_no_envia_nada_al_cliente_de_descargas` | Las acciones de marcado no emiten peticiones. El envío incluye los deseos marcados. Se conservan el rechazo en servidor y la búsqueda previa a una descarga. |

Comprobar el aviso y el acceso a los controles a 320 px y en escritorio.
