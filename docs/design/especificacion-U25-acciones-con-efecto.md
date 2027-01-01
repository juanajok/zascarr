# U25 — Las acciones de archivo y deseo anuncian su vista previa y su efecto

Estado: implementada y probada en la corrección de la ronda (2026-12-20); pendiente de revisión del PO antes de fusionar.

## Problema

Dos acciones inmediatas no dicen lo que de verdad hacen:

- En la ficha de serie, «Actualizar ComicInfo» es un enlace que **abre una vista previa**; la
  escritura solo ocurre en la pantalla siguiente al pulsar «Guardar información en el tebeo». El
  rótulo sugiere que ya escribe y la ficha no lo aclara.
- En Deseados, «Quitar» abre un `confirm` nativo con el texto fijo «¿Quitar de la lista de
  deseos?», igual para un deseo «Por buscar» y para uno «Descargando…». No dice si hay una
  descarga en curso, qué pasa con ella ni si se toca la biblioteca.
- El mismo deseo aparece como «En cola de descarga» en el bloque superior y como «Descargando…»
  en su fila.

No se pudo confirmar que «Actualizar ComicInfo» escriba sin confirmar: la vista previa existe y
el botón final pide guardar. El defecto que queda es el rótulo y la falta de contexto.

## Contrato

- **U25-C01.** El enlace de la ficha de serie que abre la vista previa de ComicInfo se llama
  «Revisar ComicInfo» (con el nombre del archivo en texto para lector de pantalla) y lleva al
  lado la frase «Abre una vista previa; no se guarda nada hasta confirmar». Al pulsarlo no se
  escribe en el archivo. La pantalla de vista previa conserva su confirmación y su texto de
  qué campos cambian.
- **U25-C02.** La confirmación de «Quitar» en Deseados nombra el deseo (`referencia`) y distingue
  tres situaciones sin cambiar el mecanismo nativo:
  1. sin descarga (por buscar o fallido): «No se descarga ni se borra nada»;
  2. en búsqueda o descarga en curso: «No se cancela la descarga ni se borra el archivo; si llega,
     se importará»;
  3. ya importado: «El archivo de tu biblioteca no se toca».
  En ningún caso dice que la acción cancele una descarga que no cancela.
- **U25-C03.** El bloque de descargas y la fila de Deseados usan la misma etiqueta para el mismo
  estado. «En cola» y «Descargando» no se muestran a la vez para el mismo deseo; si el sistema no
  distingue ambos estados, se usa una sola palabra.
- **U25-C04.** No cambia qué se borra, mueve o escribe; no hay migración ni cambios en el servicio
  de deseados ni en la escritura de ComicInfo.

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U25-C01 | `test_ficha_serie_abre_vista_previa_comicinfo`: el enlace dice «Revisar ComicInfo» y la ficha incluye la advertencia; la petición GET no escribe (mismo patrón que `test_web_comicinfo_ficha.py`). |
| U25-C02 | `test_wishlist_quitar_confirma_segun_estado`: con cada estado, el texto de confirmación nombra la referencia y contiene la frase que corresponde; no contiene «cancela» para un estado en curso ni promete deshacer que no existe. |
| U25-C03 | `test_deseo_usa_una_sola_etiqueta_de_estado`: para un deseo en descarga, el bloque y la fila no muestran «En cola» y «Descargando» a la vez. |
| U25-C04 | Pruebas de `test_web_wishlist.py`, `test_web_comicinfo_ficha.py` y servicios: mismas escrituras, mismas rutas y sin migración. |

## Fuera de alcance

- Añadir una cancelación real de descargas o una papelera para deseos.
- Cambiar el confirm nativo por un diálogo propio: se conserva el patrón del proyecto.
- Renombrar «Ya lo tengo», que puede seguir siendo el texto corto de la fila.

## Notas de implementación

- «Actualizar ComicInfo» pasa a «Revisar ComicInfo» y la sección anuncia que abre una vista previa.
- «Quitar» en Deseados usa una confirmación por estado; el bloque de progreso usa «Descargando…»
  en vez de «En cola de descarga» cuando el backend no da otro detalle.
- Pruebas: `tests/test_web_comicinfo_ficha.py::test_ficha_de_serie_muestra_revisar_comicinfo_en_cbz`,
  `tests/test_web_wishlist.py::test_quitar_confirma_segun_el_estado_del_deseo` y
  `::test_el_panel_de_progreso_no_contradice_la_etiqueta_de_la_fila`.
