## ADDED Requirements

### Requirement: Acceso directo a pantalla completa

El lector SHALL ofrecer la acción de pantalla completa directamente en su barra cuando el tebeo esté preparado y el navegador la soporte.

#### Scenario: Activar desde la barra

- **GIVEN** un tebeo preparado y un navegador compatible
- **WHEN** el coleccionista activa «Pantalla completa» en la barra
- **THEN** se solicita la pantalla completa y los controles siguen recuperables.

#### Scenario: Navegador incompatible

- **GIVEN** un navegador sin la API de pantalla completa
- **WHEN** se abre el lector
- **THEN** el botón permanece oculto y el lector sigue disponible.
