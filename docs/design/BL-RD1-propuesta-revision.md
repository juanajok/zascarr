# BL-RD1 — Propuesta para revisión del operador

**Estado: ensayo cerrado; run cancelado por límite estructural y candidato aceptado sin pipeline por decisión del operador.** No modifica la SPEC, el manifiesto, la política ni el oráculo existentes. El run `d2e1c027d47949d2a0fd023599a7de89` está en `REQUESTED`, perfil `HIGH_ASSURANCE`, con cero llamadas y sin candidato; no ha ejecutado todavía fases, RED o GREEN. La SPEC sigue exigiendo revisión ligada al SHA y los controles completos no están preparados.

## 1. Base y candidato observados

- Base previa a la implementación, con SPEC y primeras pruebas: `f41da1d2ccf379f786e8af216ff187f0918b3e66`.
- Candidato de producto y pruebas observado: `f29f105d97303b85635f86bfb4c6f47e0d508600`. La prueba se referiría a este SHA únicamente si se mantiene igual; `CLAUDE.md` y archivos ajenos sin registrar quedan fuera de los snapshots.
- El motor lee los archivos rastreados en el **HEAD del repositorio que se indique en `init`**, exige blobs `100644`, UTF-8, y admite como máximo 512.000 bytes en total. No se debe ejecutar `init` sobre la rama actual suponiendo que seleccionará `f41da1d2`.
- La plantilla nueva `src/zascarr/web/templates/_vinculacion_resumen.html` no existe en `f41da1d2`. Añadirla sin más a `editable` hace que la lectura de esa base falle. En cambio, iniciar desde `f29f105d` permitiría leerla, pero el control C1 ya pasa allí: **no acreditaría el RED previo a la implementación**.

### Decisión de base propuesta

Tras la aprobación de la propuesta se preparó una **base de ensayo separada**, rama `bl-rd1-base-ensayo`, commit `d895b2ef2e931d851026b85d6488f20e64b1b5f2`, derivada de `f41da1d2` con una plantilla reservada consistente solo en un comentario Jinja, sin la solución. No se reescribieron los commits existentes: es una base reconstruida ahora, no una base histórica. La diferencia respecto a `f41da1d2` es solo esa plantilla reservada. La SPEC y el oráculo son idénticos a los del candidato; las pruebas BL-RD1 difieren, porque las de la base son anteriores a las correcciones posteriores. El diff de implementación respecto a la base sigue siendo de 13 archivos. La persona usuaria confirmó expresamente el uso de esta base para el ensayo. También hay que decidir cómo incorporar las pruebas añadidas después sin atribuirles un rojo que no se haya observado.

Sobre esa base el motor validó estructuralmente el alcance de 13 archivos editables y 7 de contexto, leyó 20 archivos (482.091 bytes) y el runner con el oráculo parcial devolvió `kind=docker`, código `42` (regla pura ausente). Al sustituir únicamente los 13 archivos editables por los del candidato `f29f105d`, conservando el contexto de la base, el runner devolvió `0` (498.212 bytes). Esto acredita solo esos dos ensayos del control parcial, **no** que el pipeline haya alcanzado RED/GREEN ni que el snapshot parcial sea el SHA del producto.

Alternativa: usar `f29f105d` exclusivamente para una **revisión del candidato ya implementado**, aceptando que el control C1 pasa y que esa ejecución no reproduce el flujo RED→GREEN exigido para el desarrollo. El motor exige un control RED; no se debe declarar que esta alternativa completa el pipeline de implementación sin resolver expresamente esa discrepancia.

## 2. Ámbito editable propuesto

El diff de implementación entre `f41da1d2` y `f29f105d` comprende estas 13 rutas. La lista es una propuesta para revisión, no una autorización de edición ni una ampliación automática del manifiesto:

1. `src/zascarr/services/borradores_revision.py`
2. `src/zascarr/services/vinculacion_previa.py`
3. `src/zascarr/static/web.css`
4. `src/zascarr/web/asistente_vinculacion.py`
5. `src/zascarr/web/templates/_alta_resultado.html`
6. `src/zascarr/web/templates/_asistente_locales.html`
7. `src/zascarr/web/templates/_asistente_macros.html`
8. `src/zascarr/web/templates/_asistente_resultados.html`
9. `src/zascarr/web/templates/_vinculacion_resumen.html`
10. `src/zascarr/web/templates/_vinculacion_revision.html`
11. `src/zascarr/web/templates/asistente_alta_resultado.html`
12. `src/zascarr/web/templates/asistente_vinculacion.html`
13. `src/zascarr/web/templates/carpetas.html`

El cambio aprobado de glosario está ya en `4371bde7`, anterior a la base propuesta. El cambio restante sin commit de `CLAUDE.md` no se incorpora. Tests, SPEC, política y oráculos deben permanecer fuera de `editable`.

## 3. Contexto y límite del snapshot

Se propone conservar como contexto de solo lectura la SPEC, el oráculo existente, `ui-migracion.md`, `sistema-de-diseno-zascarr.md`, los ADR 0007 y 0008, y `_vinculacion_resultado.html`, tal como figuran en el borrador actual. La comprobación local de esa combinación y las 13 rutas editables sobre `f29f105d` produjo **20 archivos y 498.212 bytes**: el motor la aceptó estructuralmente y leyó los blobs, con solo 13.788 bytes de margen. Esto no demuestra que quepa en una base reconstruida ni que sea suficiente para revisar el producto.

La propuesta ampliada con cinco archivos de pruebas y los dos tests previos del manifiesto medía **667.180 bytes / 27 archivos** y fue rechazada por el límite de 512.000. Por ello no sería honesto prometer que toda la batería entre en el snapshot. El operador debe decidir qué contexto mínimo entra y ejecutar/adjuntar separadamente las pruebas que no quepan. Las instrucciones de diseño no deben omitirse sin decidir cómo las recibirá cada revisor.

## 4. Imagen y control propuestos

La imagen fijada actualmente (`sha256:a83ba18aef0f865b1a4a611c2cf460fe446f2795673bbb9fe43be570439e3b39`) no está en el daemon. Se propone para evaluar, **no se aprueba por este documento**, la imagen ya presente:

`sha256:540dad5b89306c63d2c71b36208d38c1da0ffdd8b05632563265e270babc8e77` (`zascarr-123b-zascarr:latest` en este daemon).

Se comprobó que el runner la acepta sin volúmenes declarados y que el oráculo existente devuelve `42` con el servicio de `f41da1d2` y `0` con el de `f29f105d`. En otros dos ensayos sintéticos, una regla que marca todo devolvió `42` y una regla que lanza una excepción devolvió `1`: este último no acredita RED funcional. Un tercer ensayo devolvió `0` para una implementación sintética que repite el ID `claro`, porque el control compara conjuntos; en cambio, un cuarto ensayo con un ID adicional fuera de los esperados devolvió `42`. Esto ilustra que no comprueba multiplicidad, sin implicar por sí solo un fallo de la implementación real. Estos ensayos pasaron al runner únicamente el servicio y el oráculo; no se ejecutó el pipeline ni se validó el resto del producto. La etiqueta no sustituye al ID: verificar nuevamente el ID exacto, procedencia y contenido de la imagen antes de usarla. La inspección local solo mostró su fecha de creación (`2026-10-30T13:33:01+01:00`), etiquetas de Compose para el proyecto `zascarr-123b` y Python 3.11.18 en el contenedor; eso **no acredita su receta, origen de dependencias ni reproducibilidad**. Docker comparte kernel y no equivale a una VM.

El check propuesto conservaría el ID lógico `c1-propuesta-conservadora`, `kind=docker`, `argv=["python", "-B", "/src/docs/design/BL-RD1-oraculo-red.py"]`, `timeout=30`, sin `scratch`. El único cambio propuesto frente al borrador es el ID de imagen. **El oráculo existente es parcial y basado en AST**: ejercita casos de la regla pura C1, no ejecuta la aplicación ni acredita C2–C5 o toda C6. El operador debe revisar independientemente su código y decidir controles adicionales antes de aprobar el manifiesto; una discrepancia de infraestructura o salida `1` no es RED funcional.

## 5. Evidencia fuera del runner y restricciones

1. Sobre el mismo SHA candidato de producto, ejecutar por separado las suites pertinentes con PostgreSQL real, con base de prueba efímera y red aislada; registrar comandos, SHA, versiones, resultados, omisiones y temporales en el mismo dispositivo que `/`. No contar estas pruebas como checks internos si requieren servicios que el runner no soporta.
2. Repetir el recorrido de navegador a 360 y 1280 px, fallos de red, foco y caso real de 101 archivos; la imagen de Playwright previa no está disponible y la prueba de Chrome local abortó bajo la política de sandbox. No ejecutar Chrome sin sandbox para salvar la prueba.
3. Medir activaciones de los tres escenarios de utilidad de la SPEC y documentar diferencias frente a la base. No equivale a validación con coleccionistas.
4. Revisar la suite completa en un entorno apropiado. La ejecución offline anterior tuvo 500 fallos y 13 errores sin detalle conservado: no atribuirlos todos a infraestructura ni declararla verde.
5. Mantener separadas las tareas y los resultados de QA, SecOps y UI/UX, sin exponer el almacén. La revisión previa autorizada sin aislamiento no equivale a verificar esta separación.

## 6. Artefactos preparados para un control ampliado

Se prepararon, **sin incorporarlos al run actual**, dos artefactos para revisión:

- `BL-RD1-oraculo-ampliado.py` (6.105 bytes): propuesta de control para C1/C6 que, además de los casos del oráculo actual, comprueba que la propuesta no repite ids, que un aviso de grupo no la vacía y que `elegibles_para_marcar_todos` respeta decisiones explícitas, repetidos ya marcados, dos repetidos sin marcar y la ausencia de candidatos. Sigue siendo un control puro: no carga la aplicación ni ejecuta C2–C5.
- `BL-RD1-evidencia-externa.md` (4.840 bytes): anexo con comandos, resultados y límites de las pruebas ejecutadas. Es contexto declarado por el operador; los revisores no pueden reproducirlo desde el snapshot.

Validación del control ampliado con el runner y la imagen propuesta: `42` sobre el servicio de `d895b2ef`, `0` sobre el de `f29f105d`, y `42` en cinco variantes sintéticas defectuosas (marcar todo, repetir un id, hacer que `marcar todos` devuelva todos los ids, devolver un tipo incorrecto e ignorar los repetidos). Ruff pasa. Añadir ambos al contexto daría 493.021 bytes, por debajo del límite, pero **no están en la base `d895b2ef`**: usarlos exige un commit nuevo en la base de ensayo, revalidar las huellas y volver a inicializar el run. No se ha hecho.

## 7. Límite estructural encontrado al ejecutar

El run avanzó hasta `IMPLEMENTATION` y rechazó el payload del DEVELOPER. La causa no es el contenido: `Engine.submit` limita los `edits` a **128.000 bytes** de texto completo por respuesta y el resultado canónico a **256.000 bytes** (`MAX_RESULT_BYTES`); el motor no admite parches parciales. La implementación de referencia ocupa **351.802 bytes** en los 13 archivos editables y el payload JSON medía **362.597 bytes**; incluso sin `web.css` (182.690 bytes) los otros 12 suman **169.112 bytes**. `web.css` por sí solo ya supera el límite de ediciones, y el payload completo supera también el de resultado. Por tanto, el pipeline tal como está configurado **no puede recibir esta implementación**, aunque el alcance y los controles sean correctos.

El rechazo consumió un intento de DEVELOPER; el run queda en `IMPLEMENTATION` con una tarea pendiente (`b5c40cbd68e94e598917fff6a8e40e4c`) y sin candidato. No se ha enviado un segundo payload inválido. Este límite es del motor, no de la SPEC.

Opciones, todas decisión del operador: (a) cambiar el límite o el transporte del motor para aceptar los 351.802 bytes, con revisión del cambio; (b) reducir el alcance editable y aplicar el resto fuera del pipeline, aceptando que el candidato quede incompleto; (c) cerrar este run como no viable para BL-RD1 y usar otro mecanismo de implementación. No se ha hecho ninguna.

## 8. Aprobaciones y próximos pasos

Para preparar el estado inicial se ha usado el manifiesto separado `BL-RD1-manifiesto-ensayo.json` (SHA-256 `af1b3d6d143ecbf9b348a12d2338a3f112ab33a70ecda491284a99a91661758e`) y la política borrador sin cambios (SHA-256 `9dd43ce4bdca744476f12612eee0213443a5b141f5a5869f5d5f0b5fee644ce3`). El manifiesto declara explícitamente que su único check es parcial. El estado está en un directorio local con permisos `0700`; esto no impide que otro proceso con el mismo UID acceda a él, por lo que **no acredita aislamiento frente a agentes de esta sesión**.

Antes de delegar tareas o considerar una ejecución completa, falta decidir: (a) imagen por ID, procedencia y disponibilidad; (b) oráculos y controles adicionales, preparados o aprobados por el operador; (c) destino, aislamiento y autorización concreta para cualquier transferencia a proveedores; (d) pruebas externas y registro de resultados por SHA. La confirmación de la base no aprueba los controles incompletos, el acceso de agentes al almacén ni el candidato. Los snapshots previos de revisión sin aislamiento no sustituyen las puertas. Si se lanza el run con el contexto actual, los jueces no verán el contenido de PostgreSQL ni del navegador salvo que se les aporte como evidencia externa; el QA del pipeline tiene instrucción de no ejecutar pruebas y puede devolver `INCONCLUSIVE` si no puede confirmar un criterio.

## 9. Cierre del ensayo

Por decisión del operador, el run `eeae7135c07f4eb19f550e1d35e3df2f` queda **`CANCELLED`**: 5 llamadas, ninguna tarea pendiente y ningún candidato. No se cambió el motor ni se redujo el alcance. El motivo es la incompatibilidad entre las cotas de `Engine.submit` (128.000 bytes de ediciones y 256.000 de resultado canónico) y la implementación (351.802 y 362.597 respectivamente), sin soporte de parches parciales.

Esto **no acredita la ejecución del pipeline**. Tras el cierre, el operador decidió **aceptar el candidato sin pipeline** y continuar por CI, revisiones independientes y aprobación por SHA; no se modificó el motor ni el alcance. El candidato es el HEAD `18433817`, cuyo código es idéntico al de `f29f105d`. La aceptación sin pipeline es una decisión de proceso, **no** una aprobación de fusión ni una revisión independiente. Si en el futuro se exige el pipeline, habrá que cambiar el transporte o las cotas en un cambio separado, revisarlo y empezar un run nuevo desde una base verificada; no se debe reutilizar este estado cancelado. La base `a73f84e5` y sus controles quedan como material de ensayo, no como aprobación.
