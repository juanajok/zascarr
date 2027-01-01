## ADDED Requirements

### Requirement: Portada del archivo en las tarjetas de «Por revisar»

Las tarjetas de «Por revisar» SHALL mostrar la portada del archivo cuando pueda darla, incluida la
de un `.cbr`/`.rar` que sea RAR y el lector de RAR esté encendido. PDF y EPUB SHALL seguir sin
portada. El predicado de la tarjeta SHALL decidir sin abrir ni hacer `stat` de la ruta.

#### Scenario: BL-PORT8-C01 RAR con lector encendido

- **GIVEN** un pendiente `.cbr` cuyo formato guardado dice RAR (o no consta) y `LECTOR_RAR_ENABLED=true`
- **WHEN** se abre `/ui/pendientes`
- **THEN** la tarjeta contiene una `<img loading="lazy" src="/ui/pendientes/{id}/portada">` además del
  marcador de la inicial
- **AND** el HTML de la página no abre ni hace `stat` del archivo

#### Scenario: BL-PORT8-C02 Lector apagado

- **GIVEN** un pendiente `.cbr` RAR y `LECTOR_RAR_ENABLED=false`
- **WHEN** se abre `/ui/pendientes`
- **THEN** la tarjeta no contiene `<img>` ni pide `/portada`
- **AND** al encender el lector y recargar, la tarjeta pide la portada sin que el archivo haya cambiado

#### Scenario: BL-PORT8-C03 Sin extractor conocido

- **GIVEN** un pendiente PDF, EPUB o un ZIP conocido que no es tebeo
- **WHEN** se abre `/ui/pendientes`
- **THEN** la tarjeta no contiene `<img>` ni pide `/portada`
- **AND** un CBZ/ZIP-tebeo mantiene su `<img loading="lazy">` como hasta ahora

### Requirement: La miniatura del pendiente se genera y se cachea por archivo

El sistema SHALL generar la miniatura del pendiente desde su ZIP o RAR y SHALL guardarla en la
caché de miniaturas por archivo, reutilizando la ruta y la huella de BL-INF4. La petición
siguiente SHALL servirse de la caché sin volver a extraer.

#### Scenario: BL-PORT8-C04 Primera petición de un RAR

- **GIVEN** un pendiente RAR sano y el lector encendido
- **WHEN** el navegador pide `GET /ui/pendientes/{id}/portada`
- **THEN** responde 200 `image/jpeg` con la primera página del archivo a 240 px como máximo
- **AND** deja `covers/v3/numero/<file_id>.jpg` con su huella de tamaño y `mtime`

#### Scenario: BL-PORT8-C05 Segunda petición

- **GIVEN** la miniatura ya generada y el archivo sin cambios
- **WHEN** se vuelve a pedir la portada
- **THEN** se sirve de la caché sin llamar al extractor ni al lector RAR
- **AND** con `If-None-Match` coincidente responde 304

#### Scenario: BL-PORT8-C06 Archivo sustituido

- **GIVEN** una miniatura cacheada de un archivo
- **WHEN** el archivo cambia de tamaño o de `mtime`
- **THEN** la huella invalida la miniatura y la petición siguiente vuelve a extraer

### Requirement: Respuestas, errores y ausencia honesta

El endpoint SHALL responder 200/304 con la caché o 404 con `Cache-Control: no-store`, sin 500. El
servicio SHALL no convertir en ausencia permanente un fallo de configuración, de herramienta, de
turno o de presupuesto; un fallo de contenido de RAR SHALL regirse por la marca de RAR existente.

#### Scenario: BL-PORT8-C07 Sin portada

- **GIVEN** un pendiente sin miniatura, un archivo ausente o un archivo dañado sin página legible
- **WHEN** se pide su portada
- **THEN** responde 404 con `Cache-Control: no-store` y sin detalle técnico visible
- **AND** no se escribe en la biblioteca

#### Scenario: BL-PORT8-C08 Fallo de entorno

- **GIVEN** el lector RAR apagado, `lsar`/`unar` ausente, el lector ocupado o el presupuesto agotado
- **WHEN** se intenta generar la portada de un pendiente
- **THEN** no se guarda una huella negativa genérica
- **AND** la petición siguiente puede volver a intentarlo

#### Scenario: BL-PORT8-C09 Fallo de contenido de RAR

- **GIVEN** un RAR cifrado, dañado, sin imágenes o con demasiadas entradas
- **WHEN** se intenta generar su portada
- **THEN** se guarda la marca de fallo de RAR con su motivo y su huella
- **AND** una petición posterior no reintenta mientras la marca siga vigente

#### Scenario: BL-PORT8-C10 Sin efectos laterales

- **GIVEN** una biblioteca con un pendiente RAR o ZIP
- **WHEN** se genera su miniatura
- **THEN** el archivo original no se modifica ni se mueve
- **AND** los únicos archivos nuevos están en la caché de portadas

### Requirement: Compatibilidad con las portadas existentes

El sistema SHALL conservar el contrato de `puede_tener_portada`, `extract_cover_thumbnail`,
`ruta_previa` y las portadas de número y serie. La nueva función SHALL compartir la caché por
archivo con la vista previa del número, sin duplicarla.

#### Scenario: BL-PORT8-C11 Regresiones y reutilización

- **GIVEN** las pruebas vigentes de BL-INF4, BL-PORT3 y la tarjeta ZIP
- **WHEN** se ejecuta la suite
- **THEN** siguen pasando sin cambiar su contrato
- **AND** un archivo que primero es un pendiente y después se asigna a un número reutiliza su
  miniatura en la ficha del número
