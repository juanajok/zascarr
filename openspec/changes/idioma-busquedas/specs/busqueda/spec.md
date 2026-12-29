## ADDED Requirements

### Requirement: Selección de idioma en búsquedas

El sistema SHALL permitir elegir un idioma al buscar series locales y ediciones externas, sin inferir el idioma de otros datos.

#### Scenario: Idioma elegido y resultados sin dato

- **GIVEN** que se ha elegido español
- **WHEN** una serie declara español, otra declara inglés y otra no declara idioma
- **THEN** se muestran la española y la que no tiene dato, esta última con «Idioma no indicado», y se excluye la inglesa.

#### Scenario: Sin filtro de idioma

- **GIVEN** que se ha elegido «Todos los idiomas»
- **WHEN** se realiza una búsqueda
- **THEN** se conserva el comportamiento actual de esa búsqueda.
