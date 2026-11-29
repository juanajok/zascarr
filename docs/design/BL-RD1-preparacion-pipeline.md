# BL-RD1 — Preparación del pipeline (no es una entrega)

## Estado y límites

La persona usuaria aprobó en la conversación la revisión 2 de la especificación y autorizó preparar el control RED y utilizar Docker local. Posteriormente rechazó enviar código a agentes sin aislamiento verificado y autorizó continuar con una implementación local como candidato pendiente de revisión. **No se han lanzado agentes ni se ha iniciado el pipeline**. No se ha aprobado ningún candidato para fusión.

La base observada inicialmente era `5515e9610b1cc3bfbd462d1e5959c30dfc874bde` en `feat/agentic-pipeline`; entonces la especificación y el oráculo no estaban registrados. Posteriormente se crearon los commits `4371bde7` (SPEC y control), `f41da1d2` (pruebas), `9607e68b` (implementación) y `9d119630` (documentación). La existencia de esos commits no convierte el manifiesto borrador en un pipeline listo: su ámbito editable no recoge todos los archivos modificados y su único control es parcial; el operador debe fijar y revisar la base, el ámbito y los controles. La aprobación de producto en esta conversación no sustituye la puerta de aprobación de SPEC ligada al SHA del pipeline.

## Control aislado

El manifiesto y la política son propuestas en `BL-RD1-manifiesto-borrador.json` y `BL-RD1-politica-borrador.json`. El control `c1-propuesta-conservadora` usa la imagen local `sha256:a83ba18aef0f865b1a4a611c2cf460fe446f2795673bbb9fe43be570439e3b39` y `BL-RD1-oraculo-red.py`. Esta imagen ya estaba presente; no se ha descargado ninguna.

Se validaron el esquema del manifiesto y la política. Con `pipeline.runner.Runner(allow_docker=True, scratch=Path.cwd())`, pasando únicamente el servicio y el oráculo al snapshot, se obtuvo:

| Entrada | Tipo del runner | Código | Interpretación |
|---|---|---:|---|
| Servicio de la base anterior a la implementación | `docker` | 42 | Faltaba la regla pura exigida por C1. |
| Implementación sintética conforme a los casos del control | `docker` | 0 | El control acepta esos casos. |
| Implementación sintética que marca todo lo marcable | `docker` | 42 | El control detecta ese comportamiento inseguro. |

Es una **comprobación parcial**, no evidencia de que la historia esté implementada ni una prueba de integración. Solo cubre parte de C1/C6 sobre datos simulados; no sustituye la batería indicada en la SPEC, PostgreSQL real, navegador, accesibilidad, idempotencia ni revisión independiente. Extrae mediante AST funciones del servicio y no carga la aplicación completa: una implementación válida que dependa de importaciones o estado global podría producir código 1 por limitación de este control. No se debe transformar ese código en un RED funcional ni declarar GREEN con ese fallo. Después se añadieron pruebas y se documentó un rojo unitario local; sigue pendiente revisar independientemente la trazabilidad de toda la batería y acreditar el control RED funcional del pipeline.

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

También se ejecutó la **suite offline completa** en el contenedor aislado: 8135 pasadas, 500 fallos, 13 errores y 2593 omisiones. Los nombres de los 500 fallos corresponden a ficheros de despliegue, copias y restauración, RAR, diagnóstico de red y aislamiento; el filtrado por nombres no encontró fallos en ficheros cuyo nombre contiene `asistente`, `vinculacion`, `borrador` o `web_css`. No se conservaron los detalles de los fallos ni los nombres de los 13 errores, por lo que no se han determinado sus causas ni puede descartarse que alguno afecte a BL-RD1. El contenedor difería de CI en recursos y herramientas disponibles; atribuirle todos los fallos sin investigar no está acreditado. Las pruebas PostgreSQL se omiten sin `TEST_DATABASE_URL`; se ejecutaron aparte dos grupos de vinculación de 120 y 231 pruebas, con solapamiento. Esta pasada no acredita una suite completa en verde ni sustituye al job de CI.

El ensayo de navegador de esta sesión se ejecutó con la imagen de Playwright que había entonces; después esa imagen se eliminó del daemon local y no se ha podido repetir. El manifiesto conserva un digest de imagen que ya no está disponible, así que el control RED y el ensayo de navegador no se pueden reproducir sin volver a tener esas imágenes.

## Estado de la implementación local

La implementación de la especificación está hecha en el árbol de trabajo: 335 pruebas locales y 130 con PostgreSQL de las suites del asistente/confirmación/masiva/número ocupado/BL-RD1, en verde sin root. El grupo amplio de vinculación (231 pruebas) se ejecutó sobre el estado anterior de estos últimos ajustes. Las dos pruebas de permisos que fallan como root pasan como `65534`; es una limitación del entorno. El ensayo de navegador y el control RED se ejecutaron antes de que el daemon eliminara sus imágenes y no se han podido repetir.

## Trazabilidad preliminar y huecos

Esta lista identifica pruebas existentes, no equivale a una revisión independiente de la cobertura ni acredita por sí sola cada detalle de la SPEC:

- C1/C6: `test_abrir_prepara_solo_los_claros_y_no_escribe`, `test_la_propuesta_refleja_la_segunda_evaluacion` y `test_abrir_sin_candidatos_evalua_una_vez`; reglas puras en `tests/test_bl_rd1_elegibilidad.py`.
- C2/C3: `test_presupuesto_visible_real_con_24_archivos`, `test_editor_no_confirma_y_actualizar_respeta_seleccion_vacia` (HTMX y formulario normal), `test_propuestos_manipulado_no_decide_que_se_firma` y `test_elegir_publicacion_marca_y_quitarla_desmarca`. La prueba web de `propuestos` usa el token simulado literal `firma`; para complementar esa limitación se añadió `test_propuestos_manipulado_no_altera_el_contenido_del_token_real`, que verificó con PostgreSQL y firma real que dos valores de `propuestos` no cambian los archivos firmados (1 prueba aprobada inicialmente; después, la suite `tests/test_bl_rd1_pg.py` completa pasó con 14 pruebas en PostgreSQL aislado). Esta evidencia corresponde al árbol de trabajo y está pendiente de commit y revisión independiente.
- C4/C5: `test_carpeta_paginada_no_prepara_ningun_archivo`, `test_filas_de_otra_pagina_no_entran_en_la_firma`, `test_reanudar_borrador_conserva_seleccion_y_numero` y `test_confirmar_procesa_solo_lo_mostrado_y_explicita_cambios`.

Quedan por acreditar expresamente el recorrido real de navegador con 101 archivos, la medición comparativa de activaciones en los tres escenarios de utilidad de la SPEC y el traslado automático del foco en el fallo de red. También hay que revisar las diferencias entre las pruebas previstas y las implementadas, incluidas las regresiones adaptadas, antes de afirmar cobertura íntegra. La batería no demuestra validación con coleccionistas.

## Exploración del aislamiento local

Como comprobación complementaria del motor, `PYTHONPATH=.agentic PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s .agentic/tests -q` terminó con 47 pruebas ejecutadas y 3 omitidas. Es una comprobación local del motor con fixtures, no una ejecución del pipeline BL-RD1 ni una certificación del aislamiento de agentes.

Se probó un contenedor sintético con la imagen local `zascarr-123b-zascarr:latest`, `--network none`, raíz de solo lectura, usuario 65534, sin capacidades, `no-new-privileges`, límites de memoria y procesos e IPC deshabilitado. No se montó el repositorio ni el almacén: dentro no existían la ruta del checkout, el socket Docker ni las rutas de credenciales comprobadas; solo aparecía la interfaz `lo`, la conexión a `1.1.1.1:443` devolvió 101 y la raíz no era escribible. Esto es un canario puntual del contenedor, **no una certificación de aislamiento ni una prueba de un agente**. Docker comparte el kernel y el daemon observado usa AppArmor y seccomp, sin indicación de rootless. No se invocó ningún modelo ni se transfirió código.

`codex exec` 0.170.0 está disponible y documenta modos de sandbox y ejecución efímera. Se arrancó el binario en un contenedor sin red, sin credenciales ni código del proyecto: `--version` respondió correctamente, pero una solicitud exclusivamente sintética no obtuvo respuesta; reintentó la conexión al proveedor y falló la resolución de nombres. Se canceló el proceso y se retiró el contenedor que permanecía activo. La prueba no acredita comportamiento de herramientas del agente ni protección ante un agente operativo; la integración autenticada y el transporte del proveedor dentro de un entorno aislado no se han probado. Una comprobación posterior no pudo arrancar: el ejecutor rechazó `workspace-write` porque Bubblewrap no podía crear namespaces y no había otro backend de sandbox utilizable; no se reintentó fuera del sandbox. El diagnóstico posterior observó Bubblewrap instalado, `kernel.unprivileged_userns_clone=1` y `kernel.apparmor_restrict_unprivileged_userns=1`, además de un archivo de perfil AppArmor para `/usr/bin/bwrap`. No se pudo leer la lista de perfiles cargados por falta de permisos; un intento posterior de diagnóstico administrativo con `sudo -n aa-status` también falló porque el proceso tiene activado `no new privileges`, que impide elevar a root. No está demostrada la causa exacta y no se modificaron los ajustes de seguridad del host. Tampoco se detectaron los ejecutables locales `ollama`, `llama-server` o `llama-cli`. El puente DSH documentado ejecuta agentes del harness y no demuestra que queden dentro de ese contenedor. Para una prueba válida habría que aislar también el proceso del agente, su configuración, herramientas y credenciales, usar un almacén señuelo inaccesible, comprobar los canales de red y salidas, y ejecutar únicamente datos sintéticos antes de pedir autorización para un proveedor y transferencia concretos. Una VM exigiría además una imagen y configuración fiables; la mera disponibilidad de QEMU no prueba que exista una VM operativa.

### Diferencias concretas del manifiesto

La comparación `git diff --name-only f41da1d2 9607e68b` con `editable` del manifiesto borrador identifica cuatro archivos de implementación fuera de ese ámbito: `src/zascarr/services/borradores_revision.py`, `src/zascarr/static/web.css`, `src/zascarr/web/templates/_asistente_macros.html` y `src/zascarr/web/templates/_vinculacion_resumen.html`. El manifiesto declara únicamente el check parcial `c1-propuesta-conservadora`. La plantilla nueva no existe en la base `f41da1d2`; `pipeline.git_snapshot.base_files` solo acepta archivos de texto ya rastreados en el `HEAD` elegido. Por tanto, limitarse a añadir esa ruta al manifiesto no permitiría inicializar el pipeline sobre esa base: el operador debe decidir cómo gestionar esa limitación sin alterar el rojo ni presentar la implementación como base previa. Son datos para que el operador revise el alcance y los controles, no una autorización para ampliarlos ni modificarlos.

### Alternativa sin cambiar AppArmor

El manual del pipeline contempla el transporte manual de sobres: el operador extrae cada tarea y entrega solo su contexto al revisor; el almacén y las respuestas de otros jueces no se comparten. Esta modalidad evita depender del puente DSH, pero por sí sola **no aísla** al revisor ni acredita independencia o confidencialidad. Podría servir con revisores humanos independientes locales, si se designan y aceptan los accesos y las puertas requeridas; o con un proveedor/agente cuya ejecución se haya aislado y autorizado por separado. No se han identificado todavía revisores humanos ni un modelo local operativo. La suite del motor se repitió sin backend externo: 47 pruebas ejecutadas, 3 omitidas, sin fallos; no es una ejecución BL-RD1 ni reemplaza las revisiones.

### Revisión local con el modelo de la sesión

La persona usuaria autorizó usar el modelo de esta sesión y rechazó descargar un modelo o motor local. Puede hacerse una revisión adicional en este mismo contexto, sin transferir código a otros agentes; no es una revisión independiente y no acredita el aislamiento que exige el pipeline. Una lectura focalizada del tratamiento de `propuestos`, el segundo cálculo de la propuesta y la recuperación de borradores no sustituye las pruebas ni establece por sí sola ausencia de defectos.

### Hallazgos de las revisiones autorizadas

Dos agentes revisaron por separado con autorización expresa para trabajar sin aislamiento verificado; no son dictámenes del pipeline. Sus hallazgos se reprodujeron y dieron lugar a cambios locales:

- **Cambio entre las dos evaluaciones.** Un cambio de número, ruta, formato, destino, datos de `stat` o snapshot de la publicación elegida podía conservar la firma. Ahora el servicio compara una instantánea privada de la primera lectura antes de firmar y excluye solo los candidatos alterados; el resumen conserva su fila con el motivo y los estables siguen firmables. Si la carpeta pasa a varias páginas entre lecturas, no se prepara nada. Un candidato que sale del grupo conserva una fila de aviso sin controles ni campos ocultos.
- **Borrador.** El descarte podía anunciar éxito tras un fallo de borrado. Ahora hace `commit` y, si falla el borrado o el `commit`, revierte y muestra un error sin token.
- **Publicación no elegible.** El resumen ocultaba «Revisar» aunque corregir el número fuera posible; ahora la fila mantiene la causa y ofrece la revisión.
- **Guardar.** La respuesta inmediata perdía el grupo «Fuera de esta vinculación»; ahora conserva `propuestos` en esa respuesta, aunque no se persiste para reanudar.

Se probaron con PostgreSQL: cambio de número/ruta, cambio de `stat`, cambio de snapshot editorial con el mismo `Issue`, candidato ausente con otro estable y su edición posterior, grupo entero desaparecido, colisión tardía y crecimiento a 101 archivos. El grupo de pruebas PostgreSQL del asistente, confirmación, marcado masivo, número ocupado y BL-RD1 pasó con **130 pruebas**, y el conjunto local con **335**. La revisión estática posterior del agente de seguridad, sin aislamiento verificado, no encontró una vía concreta para firmar una fila ausente ni para inyectar `propuesta_original` desde HTTP; no ejecutó pruebas ni equivale a SecOps del pipeline.

**Límites.** La comparación usa tamaño y `mtime`, no inodo ni hash: una sustitución que preserve ambos puede pasar inadvertida. La segunda lectura no es una instantánea transaccional del disco y la base; los cambios posteriores dependen de la revalidación de la confirmación. Si desaparece el grupo entero, el servicio devuelve el error de grupo inexistente en vez de filas. La exclusión selectiva no tiene aún revisión independiente ni ejecución del pipeline, así que C1 no se da por cerrado.

## Puertas pendientes

Queda pendiente lo que exige el procedimiento y no puede hacer el agente solo: una base Git adecuada seleccionada y revisada por el operador, el pipeline `HIGH_ASSURANCE`, la aprobación de la SPEC ligada al SHA, la acreditación RED funcional con el oráculo del operador, las revisiones independientes de QA, SecOps y UI/UX sobre el mismo SHA, la pasada completa de la suite en CI/Pi y la aprobación separada del candidato. Nada de esto equivale a fusión o despliegue. Mientras no exista un entorno de agentes con aislamiento verificado y autorización de transferencia, el código no se les envía.

1. Disponer de una base Git adecuada con la SPEC, el control y la batería de pruebas trazada a los criterios; revisar alcance y oráculos independientemente. El desarrollador no puede editar los controles.
2. Verificar un entorno de agentes que impida realmente el acceso al almacén y obtener autorización explícita para la transferencia y proveedor concretos. Hasta entonces no enviarles el código.
3. Ejecutar el pipeline con `HIGH_ASSURANCE`, obtener aprobación de la SPEC vinculada al SHA, acreditar RED funcional, implementar y verificar GREEN; QA, SecOps y UI/UX deben revisar el mismo SHA final.
4. Ejecutar por separado las pruebas de PostgreSQL y navegador contra ese mismo SHA, registrar los resultados y obtener la aprobación separada del candidato. El pipeline no equivale a fusión ni despliegue.
