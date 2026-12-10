## ADDED Requirements

### Requirement: Selección de apariencia

La interfaz principal SHALL permitir elegir claro, oscuro o seguir el dispositivo desde cualquier
pantalla, con un control accesible para teclado y móvil.

#### Scenario: Selección manual persistente

- **WHEN** la persona elige oscuro o claro
- **THEN** el tema se aplica inmediatamente y se recupera al volver a abrir la aplicación en el mismo navegador.

#### Scenario: Preferencia del dispositivo

- **WHEN** no hay elección previa o se elige «Como el dispositivo»
- **THEN** la interfaz sigue la preferencia actual del dispositivo y sus cambios posteriores.

#### Scenario: Almacenamiento no disponible

- **WHEN** el navegador impide guardar la elección
- **THEN** el cambio funciona durante la página actual y, al recargar, se usa la preferencia del dispositivo.

#### Scenario: JavaScript desactivado

- **WHEN** JavaScript no está disponible
- **THEN** se respeta la preferencia del dispositivo y no se presenta un selector inoperativo.
