# BL-RD1 — Preparación del pipeline (no es una entrega)

## Estado y límites

La persona usuaria aprobó en la conversación la revisión 2 de la especificación y autorizó preparar el control RED y utilizar Docker local. Posteriormente rechazó enviar código a agentes sin aislamiento verificado y autorizó continuar con una implementación local como candidato pendiente de revisión. **No se han lanzado agentes ni se ha iniciado el pipeline**. No se ha aprobado ningún candidato para fusión.

La base observada es `5515e9610b1cc3bfbd462d1e5959c30dfc874bde` en `feat/agentic-pipeline`. La especificación y el oráculo están sin registrar en Git, y el pipeline lee exclusivamente archivos del `HEAD` de la base. Por tanto, el manifiesto validado sintácticamente no puede inicializar un run sobre esa base todavía. Preparar una base que incluya ambos archivos y las pruebas, sin incorporar cambios de trabajo ajenos, es un paso pendiente del operador. La aprobación de producto en esta conversación no sustituye la puerta de aprobación de SPEC ligada al SHA del pipeline.

## Control aislado

El manifiesto y la política son propuestas en `BL-RD1-manifiesto-borrador.json` y `BL-RD1-politica-borrador.json`. El control `c1-propuesta-conservadora` usa la imagen local `sha256:a83ba18aef0f865b1a4a611c2cf460fe446f2795673bbb9fe43be570439e3b39` y `BL-RD1-oraculo-red.py`. Esta imagen ya estaba presente; no se ha descargado ninguna.

Se validaron el esquema del manifiesto y la política. Con `pipeline.runner.Runner(allow_docker=True, scratch=Path.cwd())`, pasando únicamente el servicio y el oráculo al snapshot, se obtuvo:

| Entrada | Tipo del runner | Código | Interpretación |
|---|---|---:|---|
| Servicio de la base anterior a la implementación | `docker` | 42 | Faltaba la regla pura exigida por C1. |
| Implementación sintética conforme a los casos del control | `docker` | 0 | El control acepta esos casos. |
| Implementación sintética que marca todo lo marcable | `docker` | 42 | El control detecta ese comportamiento inseguro. |

Es una **comprobación parcial**, no evidencia de que la historia esté implementada ni una prueba de integración. Solo cubre parte de C1/C6 sobre datos simulados; no sustituye la batería indicada en la SPEC, PostgreSQL real, navegador, accesibilidad, idempotencia ni revisión independiente. Extrae mediante AST funciones del servicio y no carga la aplicación completa: una implementación válida que dependa de importaciones o estado global podría producir código 1 por limitación de este control. No se debe transformar ese código en un RED funcional ni declarar GREEN con ese fallo. La batería de pruebas nuevas de la SPEC, el registro del rojo y las regresiones aún deben prepararse y verificarse.

## Huellas observadas

Estas huellas identifican los archivos de trabajo inspeccionados; no son commits ni aprobaciones del pipeline:

- Especificación: `83901ed1c1e4b8f9406d364fee416a127a51c6c7ec79aabe3c080ae8c3054200`.
- Oráculo: `af5f03b1086c2003920f060819659e340663375ad493577c94cbc092f136335b`.
- Manifiesto: `16fe81f397ff639a871fc0d4f7d927de10abf64172e071541371f75812df2ad2`.
- Política: `9dd43ce4bdca744476f12612eee0213443a5b141f5a5869f5d5f0b5fee644ce3`.

## Candidato local posterior

Tras la autorización para continuar localmente se han añadido cambios de aplicación y pruebas, sin agentes ni pipeline. Se acreditó el rojo de tres pruebas unitarias porque faltaban las dos funciones de elegibilidad y después se pasó a verde. En una ejecución local aislada (código montado en solo lectura, sin red y con las dependencias de pytest desde la caché local) se obtuvieron **329 pruebas aprobadas** entre las pruebas aisladas de BL-RD1, los tests de contraste y los de tokens. Con PostgreSQL 15 efímero, en una red interna sin puertos publicados, la última pasada de BL-RD1, elección de publicación #183 y purga de borradores dio **22 pruebas aprobadas**, incluidas selección masiva, confirmación parcial, idempotencia, reanudación y firma acotada a la página. Una pasada anterior de #183 descubrió tres regresiones de foco y presentación; se corrigieron y esa suite pasó en la repetición. Un ensayo de Chromium con aplicación y datos sintéticos en red Docker interna comprobó foco por teclado al revisar una fila, actualizar el resumen y recibir un error del servidor, además de la región `role="status"`, a 360 y 1280 px. Una interrupción simulada de red descubrió que los antiguos eventos HTMX no retiraban la confirmación; se cambió al evento vigente y se comprobó que la confirmación queda oculta y aparece una salida. En ese fallo de red no se ha acreditado traslado automático del foco al aviso; no sustituye una revisión humana de accesibilidad.

Una prueba con 24 archivos reales detectó 85 palabras antes de la acción principal. Se movieron los enlaces de navegación y el indicador de pasos después de la revisión y se plegaron las señales informativas de carpeta; la prueba del límite de 50 palabras pasa sin modificar los textos fijos de la SPEC.

La suite anterior del asistente y de marcado masivo se ejecutó también con PostgreSQL: **49 fallos y 22 aprobados** en la primera pasada, porque el helper interpreta el HTML y esperaba que el editor y la confirmación coincidieran en una misma pantalla, contrato que BL-RD1 modifica. Se adaptaron todas las pruebas al recorrido resumen → editor: paginación, edición de números, ausencias/duplicados/colisiones, selección y firma, renovación, navegación, borradores, marcado masivo, confirmación y número ocupado. La **suite del asistente, la masiva, la de confirmación, la de número ocupado y la nueva de BL-RD1 pasan juntas con PostgreSQL: 120 pruebas**. Además, el grupo más amplio de vinculación (previsualización, #183, servicio, en su sitio, recuperación, resultado, límite y número ocupado) pasa **231 pruebas** ejecutado sin root. La adaptación detectó y permitió corregir dos focos simultáneos, una explicación incorrecta cuando no había publicación elegible, la pérdida del aviso de actualización con la selección vacía y un problema de permisos de un fichero nuevo. Los resultados corresponden al commit `9607e68b` (candidato local), no a un SHA aprobado; tampoco sustituyen la pasada completa en la CI o la Pi, que aquí no se ha podido dar por buena por las limitaciones del contenedor.

Las pruebas de permiso (`test_sin_permiso_no_afirma_que_haya_desaparecido` y `test_origen_no_encontrado_y_no_verificable`) fallan al ejecutar el proceso como root, que ignora los permisos de archivo; ejecutadas con `--user 65534:65534` pasan. Es una limitación del entorno de prueba, no del cambio.

También se ejecutó la **suite offline completa** en el contenedor aislado: 8135 pasadas, 500 fallos y 13 errores. Los 500 fallos listados se concentran en pruebas de despliegue, copias y restauración, RAR, diagnóstico de red y aislamiento (`test_restore_script`, `test_restaurar_datos`, `test_exposicion_bash`, `test_lector_rar`, `test_diagnostico_red`, etc.), que necesitan Docker, `unar`, Node, red o ejecución como root; el contenedor no los tiene. **Ningún fallo corresponde a las áreas de BL-RD1** (`asistente`, `vinculacion`, `borrador`, `web_css`). Las 2593 omisiones son en su mayoría pruebas de PostgreSQL; de ellas se ejecutaron aparte los grupos de vinculación (351 pruebas) y las demás no se han ejecutado en este entorno. Esta pasada no sustituye al job offline de la CI ni a la ejecución en la Pi.

El ensayo de navegador de esta sesión se ejecutó con la imagen de Playwright que había entonces; después esa imagen se eliminó del daemon local y no se ha podido repetir. El manifiesto conserva un digest de imagen que ya no está disponible, así que el control RED y el ensayo de navegador no se pueden reproducir sin volver a tener esas imágenes.

## Estado de la implementación local

La implementación de la especificación está hecha en el árbol de trabajo y cubierta por pruebas: 329 pruebas aisladas y dos ejecuciones con PostgreSQL de los grupos afectados, 120 pruebas de las suites del asistente/confirmación/masiva/número ocupado/BL-RD1 y 231 del resto de vinculación, todas en verde cuando el proceso no corre como root. Las dos pruebas de permisos que fallan como root pasan como `65534`; es una limitación del entorno, no del cambio. El ensayo de navegador y el control RED se ejecutaron antes de que el daemon eliminara sus imágenes; no se han podido repetir.

## Puertas pendientes

Queda pendiente lo que exige el procedimiento y no puede hacer el agente solo: una base Git con la SPEC y las pruebas, el pipeline `HIGH_ASSURANCE`, la aprobación de la SPEC ligada al SHA, la acreditación RED funcional con el oráculo del operador, las revisiones independientes de QA, SecOps y UI/UX sobre el mismo SHA, la pasada completa de la suite en CI/Pi y la aprobación separada del candidato. Nada de esto equivale a fusión o despliegue. Mientras no exista un entorno de agentes con aislamiento verificado y autorización de transferencia, el código no se les envía.

1. Disponer de una base Git adecuada con la SPEC, el control y la batería de pruebas trazada a los criterios; revisar alcance y oráculos independientemente. El desarrollador no puede editar los controles.
2. Verificar un entorno de agentes que impida realmente el acceso al almacén y obtener autorización explícita para la transferencia y proveedor concretos. Hasta entonces no enviarles el código.
3. Ejecutar el pipeline con `HIGH_ASSURANCE`, obtener aprobación de la SPEC vinculada al SHA, acreditar RED funcional, implementar y verificar GREEN; QA, SecOps y UI/UX deben revisar el mismo SHA final.
4. Ejecutar por separado las pruebas de PostgreSQL y navegador contra ese mismo SHA, registrar los resultados y obtener la aprobación separada del candidato. El pipeline no equivale a fusión ni despliegue.
