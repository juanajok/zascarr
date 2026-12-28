# Idioma en Biblioteca, Deseados y Descubrir

Estado: aprobado por el PO. Se incluyen los resultados cuyo idioma no conste, identificados como tales.

## Objetivo y alcance

Ofrecer una elección comprensible del idioma al buscar series locales en Biblioteca y en el buscador para añadir a Deseados, y al buscar ediciones en Descubrir. La elección filtra resultados de catálogo; no modifica las búsquedas automáticas de descargas ni garantiza el idioma de un archivo.

## Contrato

- El selector ofrece «Todos los idiomas» inicialmente y nombres legibles para español (`es`), inglés (`en`), francés (`fr`), japonés (`ja`), italiano (`it`), portugués (`pt`) y alemán (`de`). En Biblioteca se conservan enlaces y búsquedas guardadas con otros códigos existentes: se muestran y siguen siendo seleccionables sin perder su valor.
- Con «Todos los idiomas» se conserva el comportamiento actual de cada búsqueda. Con un idioma seleccionado se muestran coincidencias de ese idioma y resultados con idioma ausente o vacío; se excluyen los que declaran otro idioma. Se normalizan mayúsculas y espacios sin deducir idioma del país, editorial, tradición o título. Un código no reconocido es un dato distinto, no un dato ausente.
- Cada resultado incluido sin idioma se identifica con el texto visible y accesible «Idioma no indicado». Cuando se aplica el filtro, la pantalla explica que esos resultados también se muestran. No se asigna ni persiste idioma al resultado por haber elegido el filtro.
- En Biblioteca se aplica al mismo conjunto de datos y antes de contar y paginar; respeta los demás filtros, vistas, enlaces y búsquedas guardadas. Se conserva el parámetro `idioma` existente. La etiqueta del filtro usa el nombre legible cuando es conocido.
- En Deseados se aplica a la búsqueda de series ya catalogadas antes de su límite de resultados. Cambiar el selector actualiza la búsqueda y mantiene el título introducido; una consulta vacía conserva su comportamiento actual.
- En Descubrir se aplica a la búsqueda por título y se mantiene al actualizar resultados y volver a la búsqueda. La búsqueda por identificador conserva su comportamiento actual. Cada fuente se consulta con sus límites y políticas vigentes; las limitaciones de las fuentes se explican sin asegurar cobertura completa. Si una fuente no proporciona idioma, sus resultados se identifican como desconocidos. La selección no puede ocultar un resultado por país ni alterar otras funciones que usan Discovery. El comportamiento sin filtro sigue siendo el actual, incluido el tratamiento existente de GCD.
- Si no hay coincidencias tras filtrar, se indica que no hay resultados para ese idioma sin confundirlo con una fuente que no responde. Se mantienen los estados y avisos de las fuentes.
- Los selectores tienen etiqueta accesible, funcionan con teclado y usan componentes y estilos del sistema de diseño. El cambio no altera datos persistidos, salvo la selección en una búsqueda guardada cuando la persona decide guardarla mediante el mecanismo existente.

## Criterios y pruebas previstas

1. `test_idioma_biblioteca_coincide_o_no_consta`: coincidencia, distinto, vacío y NULL; selección antes de paginación y recuento, con otros filtros.
2. `test_idioma_biblioteca_busqueda_guardada`: selección, etiqueta legible y restauración de códigos conocidos y desconocidos existentes.
3. `test_idioma_deseados_filtra_antes_del_limite`: coincidencias y desconocidos antes del límite; exclusión de distintos y conservación del título.
4. `test_idioma_descubrir_fuentes`: resultados coincidentes, distintos y desconocidos, sin inferir por país; comportamiento previo sin selección y estados de fuentes conservados.
5. `test_idioma_sin_dato_visible`: los resultados desconocidos se identifican en las tres superficies y el selector es accesible y conserva el valor durante las actualizaciones.
6. `test_idioma_no_cambia_otros_consumidores`: la selección de Descubrir no altera los demás usos de Discovery ni escribe el idioma en las series.
