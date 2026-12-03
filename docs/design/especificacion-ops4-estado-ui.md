# Especificación — textos y E/S del bloque de actualización en Estado (#443)

> **Estado: propuesta para aprobación del PO.** Cierra el hallazgo 5 de la primera
> revisión de OPS4 (2026-12-02). No cambia el protocolo v4, ni el auxiliar, ni
> cuándo se muestra el bloque (sigue detrás de `OPS4_ACTUALIZACION_HABILITADA`).

## 1. Problema

1. `web/estado.py::estado` comprueba con `Path(ruta).exists()` si existe el estado
   del último intento **dentro del handler async**. Es E/S de disco síncrona en el
   bucle de eventos (CLAUDE.md §4).
2. Los textos visibles de la actualización dicen «host» («revisa el estado del
   host», «El host ha aceptado la solicitud»). Es jerga para el coleccionista
   (§6, A2). Copias ya usa «el equipo donde corre ZascArr».

La hora sin zona no es un defecto: sigue la convención del proyecto
(`web/auditoria.py`; Copias dice «Las horas son del servidor»).

## 2. Contrato

### 2.1 E/S fuera del bucle

Toda la lectura del estado del último intento (existencia del fichero, lectura y
traducción a texto) ocurre en una función síncrona
`_contexto_actualizacion(ruta) -> tuple[str, str]` que el handler ejecuta con
`asyncio.to_thread`. Los textos y la clase (`ok`/`warn`) no cambian salvo por 2.2.

### 2.2 Vocabulario

En los textos visibles de la actualización desde la interfaz (`web/estado.py`,
`web/actualizacion.py`, `templates/estado.html`) y de la restauración
(`templates/_restaurar_confirmar.html`), «host» se sustituye por **«el equipo
donde corre ZascArr»** o, cuando ya se ha nombrado en la misma frase o bloque,
**«el equipo»**. Ejemplos:

| Antes | Después |
|---|---|
| «revisa el estado del host antes de actuar» | «revisa el equipo donde corre ZascArr antes de actuar» |
| «El host ha aceptado la solicitud.» | «El equipo donde corre ZascArr ha aceptado la solicitud.» |
| «aceptada, esperando al host» | «aceptada, esperando al equipo» |
| «el host estaba ocupado con otra operación» | «el equipo estaba ocupado con otra operación» |
| «la ejecuta el auxiliar del host, no la aplicación» | «la ejecuta un programa del equipo donde corre ZascArr, no la aplicación» |

Fuera de alcance: los textos de Ajustes que hablan de rutas «del host» de Docker
(otro concepto, para quien configura Docker).

## 3. Pruebas

| ID | Criterio | Prueba |
|---|---|---|
| UI5-1 | `/estado` no comprueba el disco en el hilo del bucle | `test_estado_no_toca_el_disco_en_el_bucle` |
| UI5-2 | Ningún texto de `_texto_actualizacion` ni de `web/actualizacion.py` dice «host» | `test_textos_de_actualizacion_sin_host` |
| UI5-3 | `/estado` con la actualización habilitada no muestra «host» | `test_pagina_estado_sin_host` |
| UI5-4 | La confirmación de restaurar no muestra «host» | `test_restaurar_confirmar_sin_host` |
