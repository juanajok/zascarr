## ADDED Requirements

### Requirement: Acceso persistente a deshacer una conversión

La ficha MUST ofrecer «Deshacer conversión» para cada CBZ con conversión registrada en estado convertido, y la acción MUST abrir la vista previa existente.

#### Scenario: Volver a la ficha tras convertir
- **WHEN** se abre la ficha de una serie con un CBZ cuya conversión está registrada como convertida
- **THEN** se ofrece «Deshacer conversión» junto al archivo y se abre su vista previa sin ejecutar la operación

#### Scenario: Archivo sin conversión activa
- **WHEN** el archivo no es CBZ o no tiene una conversión registrada como convertida
- **THEN** no se ofrece esta acción

#### Scenario: Original ausente o archivo compartido
- **WHEN** la persona solicita deshacer y falta el original o la comprobación de compartición bloquea la operación
- **THEN** se conservan las comprobaciones y los avisos existentes y no se fuerza ninguna operación
