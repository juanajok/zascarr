# U30 — La Biblioteca cuenta los números que tienes, no los de la fuente

Estado: aprobada por el PO al fusionar la PR #1663 (squash `bd922268`); desplegada en la Pi el 2026-12-29 (`bd92226`).

## Problema

La vista Lista de Biblioteca tiene dos columnas que deben responder a preguntas distintas:

- «Números (fuente)»: el total que declara la fuente.
- «En tu biblioteca»: los que de verdad tienes disponibles.

En la ronda masiva, varias series con números no disponibles mostraban el mismo valor en las dos
columnas. Por ejemplo, una serie con 4 números de la fuente y 3 archivos mostraba «4» en «En tu
biblioteca»; su ficha decía «4 números en total — 3 en tu biblioteca, 1 te falta» y «En tu
biblioteca (3)». Lo mismo ocurría en la tarjeta de lectura: Inicio decía «0 de 3 terminados» y
Biblioteca «0 de 4 terminados» para la misma serie.

La causa está en `SeriesService.list_series_paginado`: el agregado `lectura_total` contaba todas las
filas de `issues`, no solo los números con archivo disponible. La plantilla reutiliza ese agregado
para la columna «En tu biblioteca» y para el denominador de la barra de lectura. U27 pedía que no
hubiera denominadores ambiguos; este es el caso que quedó fuera.

## Contrato

- **U30-C01.** En la vista Lista, «Números (fuente)» sigue siendo `Series.total_issues`. Si no consta,
  sigue diciendo «No consta».
- **U30-C02.** «En tu biblioteca» es el número de números de la serie que se pueden leer en la
  biblioteca: una fila `Issue` cuenta si tiene al menos un `File` con `is_missing = false`, o si está
  marcada como cubierta por un tomo (`cubierto_por_tomo`), con el mismo criterio que la ficha.
- **U30-C03.** La tarjeta de lectura de Biblioteca usa ese mismo total como denominador. Para la
  misma serie, la tarjeta de Inicio (`Quiero leer`, que ya usa los números legibles) y la de
  Biblioteca dicen la misma cifra. Se mantiene el texto «terminados» y el recuento de completados.
- **U30-C04.** No cambian los datos, las escrituras, el esquema, las URL ni los filtros. La ficha de
  serie sigue siendo la autoridad cuando hay dudas.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U30-C01/C02 | `tests/test_ultima_lectura_1081_pg.py::test_biblioteca_cuenta_los_numeros_que_hay_en_casa`: serie con 4 números, 3 con archivo y 1 sin archivo; la fila de Lista muestra «4» en Números (fuente) y «3» en En tu biblioteca. |
| U30-C03 | `tests/test_ultima_lectura_1081_pg.py::test_biblioteca_cuenta_los_numeros_que_hay_en_casa`: `lectura_total` es 3 y `lectura_leidos` conserva su recuento; el HTML de la tarjeta no dice «0 de 4». |
| U30-C04 | Pruebas existentes de `test_web_library.py`, `test_web_progreso_lectura.py` y `test_ultima_lectura_1081_pg.py`: mismas rutas, filtros, textos de «Números (fuente)» y ausencia de escrituras. |

## Fuera de alcance

- Cambiar la definición de «número de la fuente» o la unidad de la fuente.
- Añadir un total propio de la biblioteca al modelo.
- Tocar la ficha de serie, que ya calcula bien su «En tu biblioteca».
- Los números cubiertos por un tomo que no tienen fila `Issue`: no se inventan.

## Notas de implementación

- `SeriesService.list_series_paginado` cambia el subconsulta `total_numeros` para contar solo las
  filas `Issue` disponibles con el criterio de `numeros_poseidos`. El nombre del atributo
  `lectura_total` se conserva porque lo consumen la plantilla y los dobles de prueba.
- La prueba de servicio comprueba el agregado y la de la vista Lista comprueba el HTML real.
