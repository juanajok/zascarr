# Diseño: «Investigar pendiente» (agente de solo lectura en «Por revisar»)

- **Estado:** propuesta del PO, 2026-12-06 (segunda versión). Base de la **enmienda del ADR 0031** y de las historias de la épica #1297. No aprueba nada por sí misma.
- **Origen:** rediseño pedido tras BL-IA01 (G0 `no_alcanzado`: 5 ambiguos de 614, #1434). La primera versión de este documento se revisó con seis ajustes; esta versión los integra y concreta los límites del piloto y la evaluación.
- **Relacionado:** ADR 0031 (PR #1429); BL-IA01b, medición de dimensionado (PR #1437); BL-IA02 (#1300).

## 1. Qué es

Un agente **de solo lectura** en «Por revisar» que busca en las fuentes activadas, compara ediciones y presenta una propuesta que el coleccionista puede comprobar. Su objetivo es **reducir el trabajo manual hasta llegar a la edición y el número correctos**. No vincula, no crea series y no toca la biblioteca: el acceso a las fuentes y cualquier acción quedan en manos de ZascArr y de la persona.

Atiende a los dos grupos que dejó la medición de BL-IA01: **308 pendientes sin serie candidata** y **219 sin título reconocible**.

## 2. Qué hace

### 2.1 Recoger pistas

- ZascArr usa primero, en local, el **analizador de nombres** y el **contexto de carpeta** disponible.
- Si falta un título reconocible, la IA puede extraer una **hipótesis** del **nombre saneado del archivo**, proponer variantes o **abstenerse**.
- La **carpeta** puede servir para **compartir una búsqueda** entre varios pendientes, con una **comprobación individual** antes de sugerir cada vínculo: una carpeta puede mezclar series o ediciones, así que es una pista, no una identidad.

### 2.2 Buscar y reformular

- El código consulta primero la **biblioteca** y después las **fuentes activadas**, con los clientes existentes.
- Si la primera búsqueda devuelve resultados ambiguos, el agente puede **proponer una consulta más precisa** (por ejemplo, añadiendo la editorial que figura en el archivo).
- **ZascArr valida la consulta, decide qué fuentes consultar y aplica sus límites de peticiones** y la cortesía compartida. El modelo no tiene acceso a la red.

### 2.3 Comparar ediciones y comprobar el número

- El agente contrasta **título, editorial, idioma, año y numeración** cuando esos datos están disponibles.
- **Solo propone un número concreto si la biblioteca o la fuente acredita que existe en esa edición y hay una pista que lo relaciona con el archivo.** Si no, el número queda «por confirmar».
- El código **verifica que los identificadores y las pruebas citadas proceden de los resultados recuperados** en esa investigación. Una propuesta que cita algo que no se recuperó se descarta.

### 2.4 Presentar la decisión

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

- **Población:** los dos grupos de BL-IA01, **sin serie candidata (308)** y **sin título reconocible (219)**.
- **Muestra revisada a mano**, con **carpetas mixtas** y **casos cuya edición no figura en ninguna fuente** (la respuesta correcta es abstenerse).
- **Tres versiones sobre los mismos casos:** flujo actual, búsqueda determinista mejorada y búsqueda con agente.
- **Medidas por grupo:** aciertos de **edición**, aciertos de **edición y número juntos**, **propuestas erróneas**, **abstenciones** y **tiempo de revisión**.
- **Umbrales de mejora y de error fijados antes de probar.**
- **La decisión puede ser distinta para cada grupo.** Si buscar por título resuelve los casos con nombre reconocible y el agente solo aporta valor al interpretar nombres difíciles, la IA se activa **solo en ese punto del flujo**.

La medición que está en marcha (BL-IA01b, #1437) **no es G0-b**: solo **dimensiona**, sin respuesta correcta, cuántos casos alcanza una búsqueda determinista y cuántos quedarían para el agente. Sirve para elegir el tamaño y la composición de la muestra de G0-b. Su informe usará el nombre «dimensionado previo».

## 5. Cambios que pide en el ADR 0031

| Punto | Hoy | Con este diseño |
|---|---|---|
| 5 (propuesta) | Evidencias, fuentes y **confianza** | Evidencia campo a campo y procedencia; **sin confianza del modelo**; edición y número por separado |
| 6 (C4) | Primera historia sin herramientas | Búsqueda **mediada por el código**: el modelo propone consultas; el código valida, elige fuentes, limita y comprueba identificadores |
| 11 (coste) | Presupuesto mensual | Además, **≤ 2 llamadas al modelo y ≤ 6 consultas por investigación**, tiempo total, resultados parciales |
| 12 (puertas) | G0 (volumen de ambiguos) y G2 (≥ 90 % / < 5 % con confianza alta) | **G0-b** como evaluación de §4, por grupo, con umbrales fijados antes de probar |
| 4 (datos) | Nombre de archivo saneado | Sin cambios para el piloto: la carpeta se queda en local |

La enmienda la revisa **SecOps**, con la nueva puerta, los datos permitidos y el presupuesto por investigación.

## 6. Decisiones abiertas del PO

1. **Umbrales de G0-b:** valores de mejora y de error por grupo, fijados antes de ejecutar. Sustituyen al umbral de G2 del 2026-12-05 (que dependía de la confianza del modelo).
2. **Carpeta:** esta versión la deja **en local durante el piloto**, más restrictiva que la autorización del 2026-12-06. Queda así salvo que el PO diga lo contrario.
3. **Orden:** cerrar el dimensionado (BL-IA01b) → enmienda del ADR 0031 con SecOps y especificación de G0-b (redefine BL-IA02, #1300) → historia del agente.
