# ADR 0032: Agente «Investigar pendiente» (enmienda del ADR 0031)

- Estado: **Propuesto** · 2026-12-07. Pendiente del dictamen de SecOps sobre **el SHA final** de este ADR, que debe preceder al prototipo y a **cualquier envío al proveedor**.
- **Enmienda** el [ADR 0031](0031-asistente-ia-opcional.md) en los puntos 4, 5, 6, 7, 11 y 12 (detalle en la tabla de §2). El resto del 0031 sigue en vigor sin cambios: apagado por defecto (1), núcleo independiente (2), proveedor externo y validación de su dirección (3, C2, C8), sin navegación del modelo (8), barrera legal (9), MCP de solo lectura (10) y vocabulario (13).
- Relacionado: diseño `docs/design/diseno-agente-investigar-pendiente.md` (PR #1438); mediciones BL-IA01 (#1299), BL-IA01b (dimensionado), BL-IA01c (reclasificación); evaluación G0-b, BL-IA02 (#1300, `docs/design/especificacion-BL-IA02.md`).

## 1. Contexto

El ADR 0031 previó una primera historia de IA que **reordenaba candidatos ya calculados**, sin herramientas, y la condicionó a la puerta **G0** (≥ 100 pendientes ambiguos o ≥ 15 % de la cola). La medición de BL-IA01 dio G0 **`no_alcanzado`** (5 ambiguos de 614; tras reclasificar con el emparejador actual, 74–83, 12,1 %–13,5 %, también **no alcanzado**). **Ese veredicto se mantiene**: el diseño original queda archivado tal como dice el punto 12 del 0031.

El PO pidió entonces un diseño distinto, para otro problema: los pendientes **sin serie candidata** o **sin número**, donde hace falta **buscar en las fuentes** y **comparar ediciones**. El dimensionado (BL-IA01b) mostró que ese grupo es grande, y la reclasificación (BL-IA01c) fijó la cola de partida. Ese diseño necesita lo que el 0031 excluía en su primera historia: que el modelo **pida búsquedas** y **reciba campos bibliográficos de fichas de terceros**. De ahí esta enmienda.

## 2. Qué enmienda del 0031

| Punto del 0031 | Hoy | Con este ADR |
|---|---|---|
| **4** Datos que se envían | Primera historia: solo el nombre del archivo saneado, sin texto libre | Además, los **campos bibliográficos de las fichas** recuperadas y del catálogo que el modelo necesita para comparar (§3). La **carpeta se queda en local**. |
| **5** La IA solo propone | Propuesta con evidencias, fuentes y **confianza** | **Sin confianza del modelo**: evidencia campo a campo; **edición y número por separado**; puede proponer el **alta** de una serie de una fuente (§5). |
| **6** Herramientas | Primera historia **sin herramientas** (C4) | **Búsqueda mediada por el código**: el modelo **propone** consultas; el código las **valida, elige las fuentes y las ejecuta**, dentro de los topes (§4). |
| **7** Entrada de terceros | Delimitada como dato | También los **campos estructurados** de las fichas son datos no fiables; se citan por **referencias locales** que el código comprueba (§4.3). |
| **11** Coste | Presupuesto mensual | Además, **tope por investigación**: **≤ 2 llamadas al modelo** y **≤ 6 consultas a fuentes**, tiempo total, cancelación y resultados parciales (§4.2). |
| **12** Puertas | G0 (volumen de ambiguos) y G2 (≥ 90 % / < 5 % con confianza alta) | **G0 no se reinterpreta.** Para esta función se añade **G0-b**, por tarea, que **sustituye a G2** (§6). |

## 3. Datos que recibe el proveedor (lista cerrada)

Por cada investigación, el proveedor recibe **solo** esto, en campos tipados, cada uno con **tope de longitud** y **delimitado como dato**. Todo pasa por el saneado único del punto 4 del 0031, que falla cerrado: un campo que no se pueda sanear se omite.

**Del pendiente** (local, saneado):

1. **Nombre final del archivo**, saneado según F1–F4 del 0031: solo el último componente, cortado también en `\`, normalizado a NFC, sin caracteres de control, saltos de línea ni caracteres bidireccionales, como mucho 200 caracteres. Se omite si sigue pareciendo una ruta.
2. **Lo que el analizador saca de ese nombre**: título, número, año y volumen. Son datos derivados del nombre, no de la carpeta.

**De cada ficha recuperada por el código** (fuentes de terceros):

3. **Referencia local** de la ficha (`r1`, `r2`, …), asignada por el código para esta investigación.
4. **Fuente** (`comic_vine`, `anilist`, `tebeosfera`, `gcd`).
5. **Título** de la serie o edición.
6. **Año de inicio** y, si la fuente lo da, de fin.
7. **Editorial.**
8. **Volumen**, si lo hay.
9. **Número de números** declarado, si lo hay.
10. **País o idioma** y **tipo** (colección, saga) cuando la fuente los informa.

**De cada serie candidata del catálogo de ZascArr:**

11. Referencia local, título, año de inicio, volumen y editorial.
12. **Números que tiene registrados**, como lista acotada (como mucho 500), solo para la tarea «identificar número».

**Nunca salen:** la **carpeta** (ni la inmediata ni ninguna otra), rutas o fragmentos de ruta, sinopsis o descripciones de las fuentes, portadas o páginas, notas y `ScanInformation` de `ComicInfo.xml`, identificadores internos de ZascArr (se sustituyen por referencias locales), URL, enlaces, credenciales, datos de Ajustes ni ningún dato de infraestructura (punto 4 del 0031).

La especificación del agente enumera estos campos con su tipo y su tope, y una prueba comprueba que el mensaje al proveedor no contiene ningún otro.

## 4. Cómo trabaja el agente

### 4.1 Recorrido

1. **Pistas locales.** El analizador y la carpeta, en local. La carpeta puede **compartir una búsqueda** entre pendientes del mismo grupo, con **comprobación individual** antes de cada propuesta.
2. **Búsqueda inicial del código.** Catálogo y fuentes activas, con las variantes por reglas del botón (BL-IA02).
3. **Primera llamada al modelo** (si hace falta): recibe los datos de §3 y devuelve una **propuesta** o una **petición de consultas** (como mucho las que queden del presupuesto).
4. **Consultas mediadas.** El código **valida** cada petición (§4.3), **decide** en qué fuentes activas ejecutarla y la ejecuta con la cortesía compartida.
5. **Segunda llamada al modelo** (si hace falta): con lo recuperado, devuelve la propuesta final o se **abstiene**.

### 4.2 Topes por investigación (los aplica el código)

| Tope | Valor |
|---|---|
| Llamadas al modelo | **≤ 2** |
| Consultas a fuentes | **≤ 6**, contando **cada combinación de consulta y fuente**, incluidas las de la búsqueda inicial |
| Tiempo total | El que fije la especificación; al agotarse, se para |
| Coste | Se reserva antes de cada llamada, dentro del presupuesto mensual (punto 11 del 0031) |

Al agotar un tope, fallar una fuente o cancelar la persona, la pantalla muestra **las pistas disponibles y cuáles quedaron sin comprobar**. Ninguna petición del modelo puede ampliar un tope.

### 4.3 Validación por el código

- **Peticiones de consulta:** solo texto (sin URL, sin direcciones, sin caracteres de control), con tope de longitud y sin repetir una consulta ya hecha. Las fuentes las **elige el código** entre las activas, no el modelo. Una petición que no valida se descarta y no consume consulta.
- **Respuesta del modelo:** esquema estricto (Pydantic). Solo puede **citar referencias locales** (`r…`) de **lo recuperado en esta investigación**. Una propuesta que cite algo que no se recuperó **se descarta**.
- **Número:** solo se acepta un número concreto si **la biblioteca o la ficha acredita que existe en esa edición** y una **pista del pendiente** lo relaciona con el archivo. Si no, queda **«por confirmar»**.
- **Equivalencias:** una ficha cuyo identificador ya guarda una serie del catálogo (`comic_vine_id`, `anilist_id`, `tebeosfera_slug`, `gcd_id`) **es esa serie**: la traducción la hace el código, no el modelo.
- **Sin red para el modelo**, sin herramientas con efectos y sin seguir URL (puntos 6 y 8 del 0031).

## 5. La propuesta y la decisión

- **Edición y número por separado**, cada uno con su evidencia **campo a campo** (título, edición, editorial, año, número) y su **procedencia** (fuente y enlace, que **construye ZascArr** a partir del identificador; C3 del 0031). **Sin porcentaje de confianza del modelo.**
- Salidas posibles: «es esta serie de tu biblioteca, número N»; «posible edición, número por confirmar»; «es esta edición de la fuente X, que no tienes: **revisar el alta**»; o **abstención**.
- La persona confirma con los **flujos de siempre** (vincular, alta desde la fuente, número a mano). Al aplicar, el código **vuelve a comprobar el estado**. Nada se crea ni se vincula sin confirmación.

## 6. Puertas: G0 se mantiene y se añade G0-b

- **G0 no se reinterpreta.** Midió el diseño original del 0031 (reordenar candidatos ya calculados) y dio **no alcanzado**. Ese diseño sigue **archivado**, y este ADR no cambia ni su umbral ni su veredicto.
- **G0-b es la puerta propia de esta función**, evaluada en BL-IA02 y **sustituye a G2** del 0031 para el agente:
  - **Por tarea**, con los umbrales del PO del 2026-12-07:
    - elegir entre varias ediciones: +10 puntos, error ≤ 5 %;
    - encontrar una edición: +15 puntos, error ≤ 5 %;
    - identificar el número: +10 puntos en pares edición–número, error ≤ 5 %.
  - **Frente al botón con variantes, sin IA**, sobre los **mismos** pendientes, con las mismas fuentes y el mismo presupuesto de consultas. El resultado del botón ya evaluado se conserva **sellado tal cual**.
  - **Evidencia primero:** si el límite superior unilateral del 95 % (Clopper–Pearson) del error no baja del 10 %, la tarea es **inconclusa**.
  - **Referencia anotada a ciegas** por el PO. Los casos indeterminados se resuelven con la **revisión ciega** de las propuestas, sellada aparte. El informe muestra la **cobertura por fuente** de cada ejecución.
- **La IA solo se activa en las tareas aprobadas.** Por ejemplo, solo en «identificar número» si es la única que pasa.

## 7. Seguridad

- **SecOps dictamina el SHA final de este ADR** antes de que exista el prototipo y antes de enviar **nada** al proveedor.
- Cada PR del agente que toque el cliente del proveedor, el saneado, la lista de §3, la validación de §4.3 o los topes de §4.2 espera **su** dictamen sobre el SHA final.
- **Pruebas mínimas del agente:**
  - el mensaje al proveedor contiene **solo** los campos de §3;
  - una ficha con instrucciones en el título o la editorial no cambia nada fuera de la propuesta;
  - una petición de consulta con URL o caracteres de control se descarta;
  - una cita a una referencia no recuperada descarta la propuesta;
  - ningún camino supera 2 llamadas ni 6 consultas;
  - con el agente apagado, cero tráfico al proveedor.

## 8. Alternativas consideradas

- **Volver a interpretar G0 con la población nueva.** Descartado: G0 medía otra función. Cambiar su lectura después de ver el resultado no se puede auditar.
- **Enviar la carpeta inmediata al proveedor.** El PO lo autorizó el 2026-12-06, pero el diseño del piloto la deja en local. Se puede reabrir con datos de G0-b y un nuevo dictamen.
- **Darle al modelo las fuentes como herramientas directas.** Descartado: las consultas las ejecuta el código, que valida, elige fuentes y aplica la cortesía y los topes.

## 9. Consecuencias

- **El agente no se puede prototipar ni enviar nada al proveedor** hasta tener el dictamen de SecOps sobre este ADR.
- **G0-b decide por tarea** si el agente se activa. El botón con variantes sigue siendo útil por sí solo, sin IA.
- **El glosario (§14) tendrá que fijar** el nombre visible de la función y de sus salidas antes de la historia de interfaz.
