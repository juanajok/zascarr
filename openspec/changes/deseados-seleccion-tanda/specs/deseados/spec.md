## ADDED Requirements

### Requirement: Selección de deseos por tanda

Deseados SHALL permitir marcar en bloque las filas seleccionables de la lista actual y vaciar la selección.
La interfaz SHALL impedir sobrepasar el límite de la búsqueda por tanda que fija el servidor.

#### Scenario: Selección masiva con menos deseos que plazas

- **WHEN** la persona pulsa «Marcar todos»
- **THEN** se marcan todas las filas seleccionables y se muestra el recuento.

#### Scenario: Selección masiva con más deseos que plazas

- **WHEN** la persona pulsa «Marcar hasta 8»
- **THEN** se conservan las marcas existentes y se completan las plazas en orden de lista.

#### Scenario: Alcanzar el límite manualmente

- **WHEN** la persona marca el octavo deseo
- **THEN** se anuncia el límite, las casillas restantes quedan deshabilitadas y las marcadas se pueden desmarcar.

#### Scenario: Volver a tener plazas

- **WHEN** la persona desmarca un deseo, pulsa «Desmarcar todos» o una actualización elimina una fila marcada
- **THEN** se actualiza el recuento y se habilitan las casillas disponibles.

#### Scenario: Buscar la tanda

- **WHEN** la persona pulsa «Buscar seleccionados»
- **THEN** el formulario existente envía la selección al servidor y muestra candidatos para confirmar individualmente.
