# Diseño: «Investigar este pendiente» (agente que busca en las fuentes)

- **Estado:** propuesta revisada, 2026-12-06. Base de la **enmienda del ADR 0031** y de las historias de la épica #1297. No aprueba nada por sí misma.
- **Origen:** rediseño pedido por el PO tras BL-IA01 (G0 `no_alcanzado`: 5 ambiguos de 614, #1434). La primera versión del diseño se revisó y esta incorpora seis ajustes (§3) y un método de evaluación nuevo (§5).
- **Relacionado:** ADR 0031 (PR #1429), BL-IA01b (medición G0-b, PR #1437), BL-IA02 (#1300).

## 1. Problema

De los 614 pendientes de «Por revisar», 308 no tienen ninguna serie candidata y 219 no tienen un título reconocible (86 %). Lo que falta ahí es encontrar la serie (o la edición) y el número, no desempatar entre candidatos ya calculados.

## 2. Flujo

1. **Señal (determinista).** El parser de siempre saca título, número y año del nombre. Si no puede, el modelo puede proponer una interpretación del nombre de archivo saneado (y del nombre de la carpeta inmediata, §3.2); nunca inventa datos que no estén en el texto.
2. **Búsqueda (determinista, ejecutada por el código).** Catálogo local y fuentes encendidas con los clientes y la cortesía de siempre. El modelo puede **pedir** búsquedas (otra variante del título, otra fuente); el código **valida** cada petición, la ejecuta y le devuelve un número limitado de resultados. El modelo nunca tiene acceso directo a la red.
3. **Comparación.** El modelo compara las señales con los resultados y devuelve una propuesta estructurada (§3.3) o se abstiene.
4. **Validación (determinista).** El código comprueba que la propuesta solo cita identificadores que **él mismo obtuvo** en esa investigación y que el número propuesto existe en la edición propuesta (o lo marca «por confirmar»). Una propuesta que no valida se descarta.
5. **Decisión humana** (§3.6).

## 3. Ajustes de la revisión

### 3.1 Serie y número se identifican por separado

Encontrar una edición compatible no demuestra que el número exista ni que sea el correcto, sobre todo cuando hay varias ediciones con el mismo título. La propuesta tiene dos partes independientes, cada una con su evidencia:

- **Serie / edición:** «es esta serie del catálogo», «es esta edición de la fuente X (no la tienes)» o «no lo sé».
- **Número:** «es el número N, que existe en esa edición», «número N, por confirmar» (no consta en la fuente o la fuente no da números) o «no lo sé».

La interfaz puede ofrecer **«posible serie; número por confirmar»** sin forzar una vinculación completa: la persona puede aceptar solo la serie y poner el número después, como en el flujo «sin número en el nombre» de hoy.

### 3.2 La carpeta es una pista, no una identidad

- Una carpeta puede agrupar muchos pendientes y ahorrar búsquedas, pero también puede mezclar varias series o ediciones.
- Se **investiga una vez por grupo** cuando todos los pendientes del grupo comparten la señal; después se **comprueba cada pendiente** (su nombre, su número y si encaja con la edición propuesta) antes de presentar su propuesta. Un pendiente que no encaja sale del grupo y se investiga solo.
- Lo que sale al proveedor de IA es, como mucho, el **nombre de la carpeta inmediata** saneado (decisión del PO de 2026-12-06), nunca la ruta completa ni las carpetas superiores. Requiere enmendar el punto 4 del ADR 0031.

### 3.3 Evidencia antes que confianza

- La propuesta muestra **coincidencias y discrepancias concretas**, campo a campo: título, edición, editorial, año y número, con la **fuente y el enlace a su ficha** (construido por ZascArr a partir del identificador, ADR 0031 C3).
- **No se muestra un porcentaje de confianza** declarado por el modelo: no es una probabilidad fiable. Una confianza solo aparecería **después de calibrarla** con casos evaluados (§5), y entonces sería la del sistema, no la que dice el modelo.

### 3.4 También los campos estructurados son datos no fiables

- Un título o una editorial de una fuente pueden contener instrucciones maliciosas aunque no haya sinopsis. Todo lo que viene de las fuentes va **delimitado como dato** y con **longitud acotada**.
- El modelo no tiene red (§2.2). El código **valida sus peticiones** (fuente permitida, consulta de texto acotada, sin URL), **limita** consultas y resultados por investigación y **comprueba** que la respuesta solo cite identificadores obtenidos (§2.4).
- Pruebas de inyección en títulos y editoriales de resultados de fuentes, además de las de nombres de archivo y `ComicInfo.xml`.

### 3.5 Privacidad y coste por investigación

- **Activación explícita:** antes de la primera investigación, Ajustes dice qué se envía y a quién, y la persona activa la función. Sin activación, el botón no aparece.
- **Lo que sale:** el nombre de archivo saneado y, si el PO lo confirma en la enmienda, el nombre de la carpeta inmediata saneado. **Nunca la ruta completa**, por defecto ni en ningún modo.
- **Topes por investigación y por lote:** llamadas al modelo, búsquedas en fuentes, tiempo y coste estimado. Al alcanzar uno, se para y se muestra lo que haya.
- **Cancelación** en cualquier momento, con los **resultados parciales visibles** (lo investigado se conserva; lo pendiente se dice).

### 3.6 La decisión es humana y se vuelve a comprobar

- Aceptar una propuesta de **alta y vinculación** dice exactamente **qué se va a crear** (serie, edición, fuente) y **a qué publicación se vinculará** cada archivo, antes de confirmar.
- Al aplicar, las acciones **vuelven a comprobar el estado** (que el archivo siga pendiente, que la serie no se haya creado ya, que el número siga libre) por si cambió desde la investigación. Si cambió, no se aplica y se explica.
- Se aplica con los servicios de siempre (alta de serie, vincular, ADR 0006, 0008, 0014), con su forma de deshacer.

## 4. Cambios que pide en el ADR 0031

| Punto | Hoy | Con este diseño |
|---|---|---|
| 4 (datos que salen) | Primera historia: solo el nombre de archivo saneado | Además, el nombre de la **carpeta inmediata** saneado (decisión del PO) |
| 5 (propuesta) | Evidencias, fuentes y **confianza** | Evidencias campo a campo; **sin confianza del modelo**; serie y número por separado |
| 6 (C4) | Primera historia sin herramientas | Herramienta de búsqueda **mediada por el código**, con validación, topes y comprobación de identificadores |
| 11 (coste) | Presupuesto mensual | Además, topes **por investigación y por lote**, cancelación y parciales |
| 12 (G0, G2) | G2: ≥ 90 % correctas y < 5 % errores con confianza alta | Evaluación de §5; umbrales por separado para serie y número, fijados antes de ejecutar (decisión pendiente, §6) |

Todos requieren dictamen de SecOps.

## 5. Evaluación

**BL-IA01b (G0-b, en curso)** solo dimensiona: cuántos pendientes alcanza una búsqueda determinista y cuántos quedan para un agente. **No mide si las respuestas son correctas.** La evaluación de calidad es otra (redefine BL-IA02, #1300):

- **Muestra representativa y revisada a mano** de los dos grupos (sin serie candidata y sin título), **sin asumir** que se resuelven por carpeta. Cada caso con su respuesta correcta (serie/edición y número) o «no está en ninguna fuente», revisada antes de ejecutar nada.
- **Tres variantes sobre los mismos casos:** la búsqueda actual, una búsqueda determinista mejorada (variantes de título, carpeta como pista) y la búsqueda asistida por IA.
- **Medidas por separado:** ediciones bien identificadas, números bien identificados, propuestas erróneas, abstenciones, y tiempo y coste ahorrados frente a hacerlo a mano.
- **Casos sin respuesta en las fuentes:** incluidos a propósito; la respuesta correcta es abstenerse.
- **Umbrales fijados antes de ejecutar**, a partir de la tasa de error que el coleccionista considere aceptable (§6). Una confianza solo se muestra si esta evaluación la calibra.

## 6. Decisiones abiertas del PO

1. **Umbral de G2.** El PO fijó el 2026-12-05 «≥ 90 % de propuestas correctas y < 5 % de errores con confianza alta». Esta revisión propone (a) no usar la confianza del modelo y (b) no fijar cifras hasta saber qué tasa de error acepta el coleccionista, separando serie y número. Hay que decidir si se mantiene el umbral del 2026-12-05, se adapta (p. ej. «< 5 % de errores entre las propuestas no abstenidas», por separado para serie y número) o se fija tras definir la tasa aceptable.
2. **Carpeta inmediata en la enmienda.** El PO ya la autorizó el 2026-12-06; queda confirmarla por escrito en el ADR y someterla a SecOps.
3. **Orden:** cerrar G0-b, después la enmienda del ADR (con SecOps) y la nueva BL-IA02, y solo después la historia del agente.
