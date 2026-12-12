# Diseño: «Investigar pendiente» (agente de solo lectura en «Por revisar»)

- **Estado:** propuesta del PO, 2026-12-07 (tercera versión, tras el dimensionado). Base de la **enmienda del ADR 0031** y de las historias de la épica #1297. No aprueba nada por sí misma.
- **Origen:** rediseño pedido tras BL-IA01 (G0 `no_alcanzado`: 5 ambiguos de 614, #1434). La primera versión se revisó con seis ajustes; la segunda concretó el piloto y la evaluación; esta tercera incorpora lo aprendido en el dimensionado (`ia-dimensionado-fuentes-2026-12-06.md`, #1437): reclasificar primero, dos tareas distintas para el agente y una línea base determinista con variantes.
- **Relacionado:** ADR 0031 (PR #1429); BL-IA01b, medición de dimensionado (PR #1437); BL-IA02 (#1300).

## 1. Qué es

Un agente **de solo lectura** en «Por revisar» que busca en las fuentes activadas, compara ediciones y presenta una propuesta que el coleccionista puede comprobar. Su objetivo es **reducir el trabajo manual hasta llegar a la edición y el número correctos**. No vincula, no crea series y no toca la biblioteca: el acceso a las fuentes y cualquier acción quedan en manos de ZascArr y de la persona.

Atiende a los dos grupos que dejó la medición de BL-IA01: **308 pendientes sin serie candidata** y **219 sin título reconocible**.

**Lo que dice el dimensionado** (muestra de 100; sin respuesta correcta): **78 casos merecen investigación adicional**, 31 con **varias ediciones del mismo título** y 47 con **solo títulos parecidos**. Son los casos en que la IA podría ayudar. El intervalo de **363–448** estima **el tamaño de ese grupo en los 527, no cuántos resolvería el agente**.

### 1.1 Primero, reclasificar con el emparejador actual

Los 44 pendientes de la muestra etiquetados «sin título» **ya producen un título** con el analizador de hoy, y 7 tienen una coincidencia en la biblioteca: su decisión guardada es de una versión anterior. Antes de investigar nada, se **reclasifican los pendientes con el emparejador actual**, sin IA. Esa reevaluación es el **punto de partida común de G0-b**: así la mejora que se mida se puede **atribuir al agente** sobre el sistema de hoy, y no a decisiones antiguas.

## 2. Qué hace

### 2.1 Recoger pistas

- ZascArr usa primero, en local, el **analizador de nombres** y el **contexto de carpeta** disponible.
- Si falta un título reconocible, la IA puede extraer una **hipótesis** del **nombre saneado del archivo**, proponer variantes o **abstenerse**.
- La **carpeta** puede servir para **compartir una búsqueda** entre varios pendientes, con una **comprobación individual** antes de sugerir cada vínculo: una carpeta puede mezclar series o ediciones, así que es una pista, no una identidad.

### 2.2 Buscar y reformular

- El código consulta primero la **biblioteca** y después las **fuentes activadas**, con los clientes existentes.
- Si la primera búsqueda devuelve resultados ambiguos, el agente puede **proponer una consulta más precisa** (por ejemplo, añadiendo la editorial que figura en el archivo).
- **ZascArr valida la consulta, decide qué fuentes consultar y aplica sus límites de peticiones** y la cortesía compartida. El modelo no tiene acceso a la red.

### 2.3 Dos tareas distintas

El agente hace una cosa distinta según lo que devolvió la búsqueda:

| Situación tras la búsqueda | Tarea del agente |
|---|---|
| **Varias ediciones del mismo título** | Compara **editorial, idioma, año y numeración** para identificar **qué dato permite distinguirlas** y cuál encaja con el archivo. |
| **Solo títulos parecidos** | **Propone variantes de búsqueda** (que ZascArr valida y ejecuta) y comprueba si devuelven **una edición respaldada por la fuente**. |

En ambos casos puede devolver **«posible edición, número por confirmar»**.

### 2.4 Comparar ediciones y comprobar el número

- El agente contrasta **título, editorial, idioma, año y numeración** cuando esos datos están disponibles.
- **Solo propone un número concreto si la biblioteca o la fuente acredita que existe en esa edición y hay una pista que lo relaciona con el archivo.** Si no, el número queda «por confirmar».
- El código **verifica que los identificadores y las pruebas citadas proceden de los resultados recuperados** en esa investigación. Una propuesta que cita algo que no se recuperó se descarta.

### 2.5 Presentar la decisión

- La tarjeta muestra **qué coincide, qué sigue sin confirmar y de dónde sale cada dato**, con enlace a la ficha de la fuente (construido por ZascArr a partir del identificador). **Sin porcentaje de confianza del modelo.**
- El coleccionista puede **abrir el flujo existente** para vincular, **revisar un alta desde la fuente** o **elegir el número a mano**. Cualquier alta o vínculo requiere confirmación, muestra qué se crea y a qué se vincula, y **vuelve a comprobar el estado** al aplicarse (por si cambió desde la investigación).

**Ejemplo.** Ante `El personaje - 07 - Panini.cbz`:

- «Posible edición de Panini. El número 7 sigue por confirmar», con enlace a la ficha de la fuente.
- Si encuentra evidencia del número en esa edición: «Revisar vinculación con el nº 7».
- Si dos ediciones siguen encajando: muestra la diferencia que permitiría elegir, como el año de inicio.

(Textos provisionales: pasan por el glosario §14 antes de la historia de interfaz. Para el coleccionista cada edición es una serie, ADR 0020.)

## 3. Límites de la primera versión (piloto)

| Límite | Valor del piloto |
|---|---|
| Disparo | **Manual, por pendiente**; se pueden **reutilizar búsquedas dentro de una carpeta** |
| Llamadas al modelo por investigación | **≤ 2** |
| Consultas a fuentes por investigación | **≤ 6**, contando **cada combinación de consulta y fuente** por separado |
| Tiempo | Límite **total** por investigación, aplicado por el código, además de la cortesía compartida |
| Agotar el presupuesto o fallar una fuente | La pantalla muestra **las pistas disponibles y cuáles quedaron sin comprobar** |

### 3.1 Datos y privacidad

- El modelo recibe **solo los campos bibliográficos necesarios**, **tratados como datos de terceros** (delimitados, con longitud acotada; un título o una editorial también pueden traer instrucciones), y el **nombre saneado del archivo** cuando haga falta interpretarlo.
- **El nombre de la carpeta se usa en local durante el piloto**: no se envía al proveedor. (Esto restringe la autorización del PO del 2026-12-06, que permitía enviar la carpeta inmediata; ver §6.)
- La integración con un proveedor externo requiere **activación expresa** e indica qué datos se envían. Nunca sale la ruta.

## 4. Cómo decidir si merece la pena: G0-b

**G0-b es una evaluación con respuesta correcta conocida**, no un recuento:

- **Población y punto de partida:** los dos grupos de BL-IA01, **sin serie candidata (308)** y **sin título reconocible (219)**, **después de reclasificarlos con el emparejador actual** (§1.1). Lo que la reclasificación resuelva sale de la comparación y se informa aparte.
- **Muestra revisada a mano**, con **carpetas mixtas** y **casos cuya edición no figura en ninguna fuente** (la respuesta correcta es abstenerse).
- **Tres versiones sobre los mismos pendientes:**
  1. **botón literal** (la búsqueda de hoy, una consulta por fuente);
  2. **botón con normalización y variantes por reglas** (sin IA);
  3. **agente**, con un **presupuesto de consultas equivalente** al de la versión 2, para que la comparación sea justa.
- **Revisión a mano también de las coincidencias que parecen claras:** «claro» en el dimensionado no garantiza la edición correcta.
- **Medidas por grupo:** aciertos de **edición**, **propuestas erróneas**, **abstenciones** y **trabajo de revisión ahorrado**; el acierto del **número se mide por separado** (edición y número juntos).
- **La decisión depende de** cuántas **ediciones correctas adicionales** aporta la IA sobre la versión 2, cuántas **propuestas erróneas introduce** y cuánto **trabajo de revisión ahorra**.
- **Registro auditable de cada consulta:** se distinguen **«fuente consultada, sin coincidencia»** y **«fuente no consultada con éxito»** (límite de cortesía, fallo, tope). En el dimensionado, 67 consultas a GCD acabaron en límite de cortesía: los 2 casos «sin resultados» solo dicen que **esa ejecución** no encontró coincidencia, no que no exista. La salida es un JSON limpio, con los avisos del registro por otro canal, para poder repetir la comparación.
- **Umbrales de mejora y de error fijados antes de probar.**
- **La decisión puede ser distinta para cada grupo.** Si buscar por título resuelve los casos con nombre reconocible y el agente solo aporta valor al interpretar nombres difíciles, la IA se activa **solo en ese punto del flujo**.

La medición que está en marcha (BL-IA01b, #1437) **no es G0-b**: solo **dimensiona**, sin respuesta correcta, cuántos casos alcanza una búsqueda determinista y cuántos quedarían para el agente. Sirve para elegir el tamaño y la composición de la muestra de G0-b. Su informe usará el nombre «dimensionado previo».

### 4.1 Umbrales de G0-b por tarea (decisión del PO, 2026-12-07)

G0-b se fija **por tarea**, no por grupo: la IA puede aportar al encontrar una edición ausente y quedarse corta con el número. **Cada tarea se aprueba con sus propios resultados.**

| Tarea | Mejora mínima sobre la búsqueda determinista | Error máximo entre propuestas concretas |
|---|---:|---:|
| **Elegir entre varias ediciones**, incluidos los conflictos de volumen | **+10 puntos** de ediciones correctas | **5 %** de ediciones incorrectas |
| **Encontrar una edición** cuando no hay candidata | **+15 puntos** de ediciones correctas | **5 %** de ediciones incorrectas |
| **Identificar el número** cuando hay título pero falta numeración fiable | **+10 puntos** de pares edición–número correctos | **5 %** de pares incorrectos |

- **Mejora:** sobre **todos los pendientes evaluados** de la tarea, **incluidas las abstenciones**.
- **Error:** sobre las **propuestas concretas**. Una propuesta concreta que la revisión manual **no pueda respaldar cuenta como error**.
- **Edición sí, número no:** si el agente acierta la edición y devuelve «número por confirmar», suma un **acierto de edición** y cuenta como **abstención para el número**.
- **Evidencia suficiente:** además de la mejora, el **límite superior unilateral del 95 %** (binomial exacto) de la tasa de error debe quedar **por debajo del 10 %**. Con cero errores hacen falta **29 propuestas concretas** (con 28 el límite es 10,1 %; con 29, 9,8 %). Con menos evidencia, la tarea queda **inconclusa**: ni aprobada ni rechazada.
- **Comparación justa:** la búsqueda determinista y el agente se prueban sobre **los mismos pendientes**, con **las mismas fuentes disponibles** y **el mismo presupuesto de consultas**.
- **Resultado parcial:** se puede aprobar la parte del agente que demuestre valor sin dar por probadas las demás.

### 4.2 Antes de fijar la muestra: corregir el clasificador de BL-IA01

La medición de después de reclasificar (`ia-reclasificacion-2026-12-07.md`) mostró dos fallos del clasificador:

- Los **40** «motivo desconocido» son **sugerencias que el emparejador actual ya ofrece** (eligió serie): deben figurar como tales.
- Los **225** «sin título» deben contarse **según el dato que falte de verdad**: título, número o ambos. Si quedan casos **sin título**, se miden aparte y se les aplica el umbral de **encontrar una edición**.

La corrección va en la especificación de BL-IA01 (PR #1434) antes de elegir la muestra de G0-b.

## 5. Cambios que pide en el ADR 0031

| Punto | Hoy | Con este diseño |
|---|---|---|
| 5 (propuesta) | Evidencias, fuentes y **confianza** | Evidencia campo a campo y procedencia; **sin confianza del modelo**; edición y número por separado |
| 6 (C4) | Primera historia sin herramientas | Búsqueda **mediada por el código**: el modelo propone consultas; el código valida, elige fuentes, limita y comprueba identificadores |
| 11 (coste) | Presupuesto mensual | Además, **≤ 2 llamadas al modelo y ≤ 6 consultas por investigación**, tiempo total, resultados parciales |
| 12 (puertas) | G0 (volumen de ambiguos) y G2 (≥ 90 % / < 5 % con confianza alta) | **G0-b** como evaluación de §4, **por tarea**, con los umbrales de §4.1 y el criterio de evidencia (límite superior del error < 10 %) |
| 4 (datos) | Nombre de archivo saneado | Sin cambios para el piloto: la carpeta se queda en local |

La enmienda la revisa **SecOps**, con la nueva puerta, los datos permitidos y el presupuesto por investigación.

## 6. Decisiones abiertas del PO

1. **Umbrales de G0-b:** **decididos el 2026-12-07, por tarea** (§4.1). Sustituyen al umbral de G2 del 2026-12-05, que dependía de la confianza del modelo.
2. **Carpeta:** esta versión la deja **en local durante el piloto**, más restrictiva que la autorización del 2026-12-06. Queda así salvo que el PO diga lo contrario.
3. **Orden:** cerrar el dimensionado (BL-IA01b) → **reclasificar con el emparejador actual** (historia propia, sin IA) → enmienda del ADR 0031 con SecOps y especificación de G0-b (redefine BL-IA02, #1300) → historia del agente.
