## ADDED Requirements

### Requirement: La portada del archivo en la búsqueda de un archivo

La búsqueda de «Buscar edición en las fuentes» con alcance un archivo SHALL mostrar la portada local
de ese archivo, con el mismo marcador de ausencia que la tarjeta de «Por revisar», sin consultar
fuentes para pintarla. Con alcance carpeta SHALL mantener la pantalla actual.

#### Scenario: BL-PORT9-C01 Búsqueda de un archivo

- **GIVEN** un pendiente con el lector de su formato disponible y una búsqueda en las fuentes iniciada
- **WHEN** se pintan los resultados de ese archivo
- **THEN** se ve su portada local; si no tiene, se ve el marcador
- **AND** no se ha hecho ninguna consulta nueva a fuentes por pintar esa portada

#### Scenario: BL-PORT9-C02 Búsqueda de una carpeta

- **GIVEN** una búsqueda sin archivo concreto
- **WHEN** se pintan los resultados
- **THEN** no se añade portada local ni acción de comparación

### Requirement: Pedir la portada del número de una candidata

En alcance un archivo, cada candidata de una fuente que ofrezca la portada del número SHALL ofrecer,
a petición, una acción para consultar la portada del número leído del archivo en esa fuente. La
acción SHALL usar el cliente y la cortesía de la fuente, no una URL arbitraria, y no SHALL escribir
en la base ni en la biblioteca.

#### Scenario: BL-PORT9-C03 Comic Vine

- **GIVEN** una candidata de Comic Vine y un archivo con número utilizable
- **WHEN** la persona pide comparar esa candidata
- **THEN** se consulta `find_issue` con el id externo de la candidata y el número del archivo
- **AND** el resultado enseña la portada del número obtenida de la fuente por el proxy y la caché
  existentes

#### Scenario: BL-PORT9-C04 Fandom

- **GIVEN** una candidata de Fandom DC o Marvel y un archivo con número utilizable
- **WHEN** la persona pide comparar esa candidata
- **THEN** se consulta la página del número con la misma construcción que el enriquecedor
- **AND** su CDN se sirve por la lista blanca de portadas de descubrimiento

#### Scenario: BL-PORT9-C05 Sin portada de número en la fuente

- **GIVEN** una candidata de una fuente que no ofrece portada de número
- **WHEN** se pintan sus resultados
- **THEN** no se ofrece la acción de comparación
- **AND** no se consulta esa fuente

#### Scenario: BL-PORT9-C06 Sin número utilizable

- **GIVEN** un archivo sin número, un paquete o un especial
- **WHEN** se pintan los resultados de ese archivo
- **THEN** no se ofrece la acción de comparación
- **AND** no se consulta ninguna fuente para ello

#### Scenario: BL-PORT9-C07 Fuente apagada o en espera

- **GIVEN** una candidata cuya fuente está apagada, sin configuración o pidiendo espera
- **WHEN** la persona pide compararla
- **THEN** no se consulta la fuente o se respeta la espera de cortesía
- **AND** se muestra el estado de fuente de hoy, no «no se parece»

#### Scenario: BL-PORT9-C08 Token o archivo que ya no vale

- **GIVEN** un token de otra búsqueda, de otro archivo o caducado, o un archivo que ya no está pendiente
- **WHEN** se intenta comparar
- **THEN** se rechaza con el aviso de búsqueda caducada o archivo no pendiente
- **AND** no se consulta ninguna fuente

### Requirement: La comparación no decide por la persona

La acción de comparar SHALL enseñar la portada del número de la fuente y, solo si la medición previa
acredita el umbral, una pista de coincidencia. La lista SHALL conservar su orden fijo y SHALL mantener
todas las candidatas sin preseleccionar ni ocultar ninguna; la pista no SHALL modificar las acciones
de alta ni de vinculación.

#### Scenario: BL-PORT9-C09 Resultado de la comparación

- **GIVEN** una comparación con las dos portadas disponibles
- **WHEN** termina la acción
- **THEN** se ven la portada local y la del número de la fuente con su etiqueta
- **AND** la candidata sigue en su sitio con las mismas acciones y ninguna se preselecciona

#### Scenario: BL-PORT9-C10 Sin medición que acredite el umbral

- **GIVEN** una medición previa que no acredita ningún umbral sin falsos positivos
- **WHEN** se pinta o se usa la acción de comparar
- **THEN** no se muestra ninguna pista de parecido
- **AND** la acción sigue enseñando la portada del número cuando la fuente la tiene, sin afirmar parecido

#### Scenario: BL-PORT9-C11 Comparación automática acreditada

- **GIVEN** una medición que acredita un umbral y dos portadas que lo cumplen
- **WHEN** la persona compara esa candidata
- **THEN** se muestra la coincidencia
- **AND** la candidata no se preselecciona ni se reordena

#### Scenario: BL-PORT9-C12 Sin coincidencia suficiente

- **GIVEN** dos portadas que no alcanzan el umbral acreditado
- **WHEN** la persona compara esa candidata
- **THEN** no se muestra ninguna insignia y no se afirma que la portada no se parezca
- **AND** se siguen enseñando las dos portadas
- **AND** la candidata sigue disponible y en su sitio

### Requirement: Sin cambios en la decisión automática

El matcher, el enriquecedor, la búsqueda de candidatas y el contrato de creación/vinculación de
BL-ALTA1 SHALL permanecer sin cambios. No SHALL añadirse una dependencia, una migración ni
JavaScript nuevo.

#### Scenario: BL-PORT9-C13 Regresión de lo existente

- **GIVEN** las pruebas de BL-ALTA1, BL-PORT8 y del descubrimiento de candidatas
- **WHEN** se ejecuta la suite
- **THEN** siguen pasando con su contrato
- **AND** la comparación no escribe en la base ni en la biblioteca
