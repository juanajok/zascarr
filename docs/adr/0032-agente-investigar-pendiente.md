# ADR 0032: Agente «Investigar pendiente» (enmienda del ADR 0031)

- Estado: **Aceptado por el PO** · 2026-12-07. SecOps dictaminó `307fc929` **apto con condiciones** (S1–S8, incorporadas) y `dc4f62a3` **apto**, con tres observaciones para la especificación del agente (O1: citas solo de fichas recuperadas **y enviadas**; O2: una consulta que no valida no consume presupuesto y una saneada y ejecutada sí; O3: tope numérico por campo de ficha). Sin implementar: la especificación, el prototipo y cada PR que toque el cliente, el saneado, la lista, la validación o los topes llevan su propio dictamen.
- **Enmienda** el [ADR 0031](0031-asistente-ia-opcional.md) en los puntos 4, 5, 6, 7, 11 y 12 (detalle en la tabla de §2). El resto del 0031 sigue en vigor sin cambios: apagado por defecto (1), núcleo independiente (2), proveedor externo y validación de su dirección (3, C2, C8), sin navegación del modelo (8), barrera legal (9), MCP de solo lectura (10) y vocabulario (13).
- Relacionado: diseño `docs/design/diseno-agente-investigar-pendiente.md` (PR #1438); mediciones BL-IA01 (#1299), BL-IA01b (dimensionado), BL-IA01c (reclasificación); evaluación G0-b, BL-IA02 (#1300, `docs/design/especificacion-BL-IA02.md`).

## 1. Contexto

El ADR 0031 previó una primera historia de IA que **reordenaba candidatos ya calculados**, sin herramientas, y la condicionó a la puerta **G0** (≥ 100 pendientes ambiguos o ≥ 15 % de la cola). La medición de BL-IA01 dio G0 **`no_alcanzado`** (5 ambiguos de 614; tras reclasificar con el emparejador actual, 74–83, 12,1 %–13,5 %, también **no alcanzado**). **Ese veredicto se mantiene**: el diseño original queda archivado tal como dice el punto 12 del 0031.

El PO pidió entonces un diseño distinto, para otro problema: los pendientes **sin serie candidata** o **sin número**, donde hace falta **buscar en las fuentes** y **comparar ediciones**. El dimensionado (BL-IA01b) mostró que ese grupo es grande, y la reclasificación (BL-IA01c) fijó la cola de partida. Ese diseño necesita lo que el 0031 excluía en su primera historia: que el modelo **pida búsquedas** y **reciba campos bibliográficos de fichas de terceros**. De ahí esta enmienda.

## 2. Qué enmienda del 0031

| Punto del 0031 | Hoy | Con este ADR |
|---|---|---|
| **4** Datos que se envían | Primera historia: solo el nombre del archivo saneado, sin texto libre | Además, los **campos bibliográficos de las fichas** recuperadas y del catálogo que el modelo necesita para comparar (§3). **La carpeta no se envía al proveedor de IA**; sí puede usarse como texto de búsqueda en las fuentes de metadatos activas (§3.1). |
| **5** La IA solo propone | Propuesta con evidencias, fuentes y **confianza** | **Sin confianza del modelo**: evidencia campo a campo; **edición y número por separado**; puede proponer el **alta** de una serie de una fuente (§5). |
| **6** Herramientas | Primera historia **sin herramientas** (C4) | **Búsqueda mediada por el código**: el modelo **propone** consultas; el código las **valida, elige las fuentes y las ejecuta**, dentro de los topes (§4). |
| **7** Entrada de terceros | Delimitada como dato | También los **campos estructurados** de las fichas son datos no fiables; se citan por **referencias locales** que el código comprueba (§4.3). |
| **11** Coste | Presupuesto mensual | Además, **tope por investigación**: **≤ 2 llamadas al modelo** y **≤ 6 consultas a fuentes**, tiempo total, cancelación y resultados parciales (§4.2). |
| **12** Puertas | G0 (volumen de ambiguos) y G2 (≥ 90 % / < 5 % con confianza alta) | **G0 no se reinterpreta.** Para esta función se añade **G0-b**, por tarea, que **sustituye a G2** (§6). |

## 3. Datos que recibe el proveedor (lista cerrada)

### 3.1 Dos destinos distintos (S2)

- **Proveedor de IA:** recibe **solo** los campos de la lista cerrada de §3.2, que **excluye la carpeta**.
- **Fuentes de metadatos** (Comic Vine, AniList, Tebeosfera, GCD, solo las **activas** en Ajustes): reciben **texto de búsqueda**. Ese texto puede ser el título del nombre del archivo o **el nombre de la carpeta inmediata** (variante 5 del botón con variantes), como cualquier título; es lo mismo que ya hace el enriquecedor. La carpeta **puede llegar a una fuente de metadatos como consulta**, pero **nunca al proveedor de IA**, ni directamente ni dentro de las consultas ya hechas que se le muestren (§3.2, «Nunca salen»).

### 3.2 Lista cerrada del proveedor de IA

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
12. **Números que tiene registrados**, solo para la tarea «identificar número»: **como mucho 500 elementos, cada uno de ≤ 16 caracteres**, saneado; un número que no cumple se **omite** (S5).

**Tamaño máximo del mensaje** (S5): **32 KiB** (32 768 bytes en UTF-8) por llamada al proveedor, contando todo lo que se envía. Si se supera, se recortan primero los números registrados (§3.2, 12), después las fichas de menor relevancia según el orden de la fuente; **el tope nunca se amplía**.

**Nunca salen:** la **carpeta** (ni la inmediata ni ninguna otra), **el texto de las consultas que el código ya hizo cuando derive de la carpeta**, rutas o fragmentos de ruta, sinopsis o descripciones de las fuentes, portadas o páginas, notas y `ScanInformation` de `ComicInfo.xml`, identificadores internos de ZascArr (se sustituyen por referencias locales), URL, enlaces, credenciales, datos de Ajustes ni ningún dato de infraestructura (punto 4 del 0031).

La especificación del agente enumera estos campos con su tipo y su tope, y una prueba comprueba que el mensaje al proveedor no contiene ningún otro.

### 3.3 Enmienda del 2026-12-11: volumen y año de la carpeta (BL-IA05, C3)

**Estado: aprobada por el PO; SecOps dictaminó `76a5d61c` apto con condiciones (a–e, en BL-IA05) el 2026-12-11.**
El código lleva su propio dictamen.

Cambia el punto 2 de §3.2 y, solo para estos dos valores, la exclusión de la carpeta:

- `volumen` (0–999) y `anio` (1900–2099) del pendiente pueden derivarse de la **carpeta inmediata** cuando el
  nombre del archivo no los trae **y la carpeta habla de la serie del archivo** (BL-IA05 §3.1).
- Salen **solo esos dos enteros**. El nombre de la carpeta, o cualquier fragmento suyo, sigue sin salir, y
  las consultas derivadas de la carpeta siguen sin mostrarse al proveedor.
- El aviso de Ajustes lo dice. Una instalación que ya tenía la función activada **no** se vuelve a preguntar.

Motivo: en la medición de G0-b el modelo no podía saber que un `Superman #01.cbr` era del «Vol. 3».

### 3.4 Enmienda propuesta del 2026-12-15: veredicto de numeración (BL-IA08b, E4-3)

**Estado: APROBADA por el PO (2026-12-19). SecOps dictaminó apto con las condiciones R1 y R2 incorporadas (PR #1552). Entra en vigor como contrato del veredicto; E4-3 no se programa hasta cerrar BL-INT7b.**
Se apoya en el comprobador determinista `core/compatibilidad_numerica.py` (E4-1) y en su integración con BL-INT7
([`especificacion-BL-IA08b-integracion-INT7.md`](../design/especificacion-BL-IA08b-integracion-INT7.md)).

**Principio: minimización.** El código decide qué sabe, qué contradice y qué desconoce; al proveedor solo llega **el resultado**, nunca los datos de los que sale (ni listas ni extremos).

Añade **un punto** a «De cada ficha recuperada por el código» (§3.2), el **13**, y **solo** para la tarea «identificar número»:

13. **Veredicto de numeración** de esa ficha para el número del archivo, con cuatro campos de **vocabulario cerrado**, que el código valida **como conjunto** antes de que salgan:
    - `compatibilidad`: `compatible`, `incompatible` o `indeterminada`.
    - `funcion` del número del archivo: **solo `entrega`**. El veredicto únicamente se envía cuando la función está **acreditada** (BL-INT7, §3 de la integración); con cualquier otra función no se envía nada.
    - `fundamento`, solo uno de estos cinco, que son los que pueden acompañar a una función acreditada: `presencia_en_lista`, `enumeracion_exhaustiva`, `limites_editoriales`, `evidencias_contradictorias`, `sin_evidencia_suficiente`. Los fundamentos que significan «no se puede juzgar» (`funcion_no_confirmada`, `numero_no_canonico`, `sistema_no_identificado`, `ambito_no_identificado`) **no salen nunca**: en esos casos no hay veredicto.
    - `cobertura_completa`: booleano (la fuente enumera toda la edición, como en E4-1). **Debe ser coherente con el fundamento** (dictamen de SecOps, R1): `true` **solo** con `enumeracion_exhaustiva` y `false` con cualquier otro fundamento; si no, se omite el veredicto entero.
    - **Coherencia obligatoria:** `incompatible` exige `entrega` **y** (`enumeracion_exhaustiva` **o** `limites_editoriales`); `compatible` exige `presencia_en_lista` o `enumeracion_exhaustiva`; `indeterminada` exige `evidencias_contradictorias` o `sin_evidencia_suficiente`. **Si cualquier campo está fuera de vocabulario o la combinación es incoherente, se omite el veredicto entero**, nunca solo el campo (falla cerrado).
    - **Se construye campo a campo** (dictamen de SecOps, R2): el veredicto **no** sale de serializar el `Resultado` del comprobador, que lleva fuentes, diagnósticos, el número, `regla` y `origen_archivo`. El mensaje contiene el conjunto **exacto** de cuatro claves: `compatibilidad`, `funcion`, `fundamento`, `cobertura_completa`.
    - **Extremos: no salen.** Son datos de la fuente y contradicen el principio de minimización. Si alguna vez hicieran falta, requerirían una **enmienda propia**, con dictamen de SecOps y aprobación del PO; una medición y el PO no bastan.

**Lo que no sale nunca por este punto:** listas de números de la fuente, extremos, **rutas, carpetas ni contexto de carpetas**, cantidades declaradas convertidas en rangos, texto libre de la fuente, identificadores internos ni la evidencia en bruto. El veredicto no es una identificación: es una **evidencia** que el modelo puede citar, y la regla del prompt lo dirá.

**Tamaño.** Unas decenas de bytes por ficha; el tope de 32 KiB y el orden de recorte **no cambian**. Se medirá el efecto con la captura antes de programar.

**Validador del lado del servidor (§4.3, descrito aparte).** Una propuesta que contradice un `incompatible` acreditado (función `entrega` acreditada, fundamento exhaustivo o límites editoriales acreditados) se convierte en **abstención con motivo visible**; nunca descarta nada por sí solo, nunca actúa con `indeterminada`, y **queda apagado** (ajuste en `false`) hasta su especificación, pruebas y dictamen. Es una restricción del código, no un dato hacia el proveedor.

**Pruebas que la acompañan** (añaden a las 11 de §7): (12) el mensaje contiene el veredicto solo con el conjunto **exacto** de cuatro claves y sus vocabularios, y nunca la lista de números de la fuente, extremos ni ruta o carpeta; (13) un valor fuera de vocabulario o una combinación incoherente (p. ej. `incompatible` sin `entrega` o sin fundamento exhaustivo o de límites, o `cobertura_completa` que no case con el fundamento) **omite el veredicto entero**; (14) con función no acreditada no se envía veredicto; (15) un veredicto no cambia el tope de 32 KiB ni el orden de recorte; (16) con la IA apagada no sale tráfico; (17) el veredicto es independiente del orden de las fuentes (E4-C8/C9).

**Riesgos.** Un falso `incompatible` (cerrado por E4-1: solo con exhaustiva no vacía o límites acreditados; hoy el validador casi no actuaría); el modelo trata `compatible` como identidad (la regla del prompt y la medición MB); extremos (no salen).

## 4. Cómo trabaja el agente

### 4.1 Recorrido

1. **Pistas locales.** El analizador y la carpeta, en local. La carpeta no se envía al proveedor de IA; puede usarse como texto de búsqueda en las fuentes activas (§3.1). Puede **compartir una búsqueda** entre pendientes del mismo grupo, con **comprobación individual** antes de cada propuesta; esa búsqueda compartida **cuenta contra el presupuesto de la primera investigación** y no lo reinicia (S4).
2. **Búsqueda inicial del código.** Catálogo y fuentes activas, con las variantes por reglas del botón (BL-IA02).
3. **Primera llamada al modelo** (si hace falta): recibe los datos de §3 y devuelve una **propuesta** o una **petición de consultas** (como mucho las que queden del presupuesto).
4. **Consultas mediadas.** El código **valida** cada petición (§4.3), **decide** en qué fuentes activas ejecutarla y la ejecuta con la cortesía compartida.
5. **Segunda llamada al modelo** (si hace falta): con lo recuperado, devuelve la propuesta final o se **abstiene**.

### 4.2 Topes por investigación (los aplica el código)

| Tope | Valor |
|---|---|
| Llamadas al modelo | **≤ 2** por investigación |
| Consultas a fuentes | **≤ 6** por investigación, contando **cada combinación de consulta y fuente**, incluidas las de la búsqueda inicial y las compartidas de grupo |
| Tiempo total | **≤ 120 s** por investigación; al agotarse, se para |
| Investigaciones activas | **Como mucho 1** por instalación |
| Tamaño del mensaje | **≤ 32 KiB** (UTF-8) por llamada al proveedor (§3.2) |
| Números registrados | **≤ 500**, cada uno **≤ 16 caracteres** (§3.2) |
| Consulta propuesta por el modelo | **≤ 100 caracteres** (§4.3) |
| Coste | Se reserva antes de **cada una** de las 2 llamadas, dentro del presupuesto mensual (punto 11 del 0031) |

**Disparo** (S4): una investigación la lanza **solo una acción explícita de la persona sobre un pendiente**. No hay investigaciones en lote ni en segundo plano sin especificación, interruptor propio y dictamen de SecOps.

Al agotar un tope, fallar una fuente o cancelar la persona, la pantalla muestra **las pistas disponibles y cuáles quedaron sin comprobar**. Ninguna petición del modelo puede ampliar un tope.

### 4.3 Validación por el código

- **Peticiones de consulta** (S3): solo texto (sin URL, sin direcciones, sin caracteres de control ni bidireccionales, sin `../`), normalizado a NFC, de **≤ 100 caracteres**, sin repetir una consulta ya hecha, y pasado por el **saneado único** del punto 4 del 0031 (valores conocidos de la instalación, patrones de ruta, IP). Se ejecuta **solo en fuentes activas en Ajustes** (ADR 0013), con el **método de búsqueda ya existente de cada cliente**, sus URL fijas y la consulta **siempre codificada** como parámetro o segmento, nunca concatenada. **El modelo no elige fuente, página, filtro ni identificador.** Una petición que no valida se descarta y no consume consulta.
- **Respuesta del modelo:** esquema estricto (Pydantic). Solo puede **citar referencias locales** (`r…`) de **lo recuperado en esta investigación**. Una propuesta que cite algo que no se recuperó **se descarta**.
- **Número:** solo se acepta un número concreto si **la biblioteca o la ficha acredita que existe en esa edición** y una **pista del pendiente** lo relaciona con el archivo. Si no, queda **«por confirmar»**.
- **Equivalencias:** una ficha cuyo identificador ya guarda una serie del catálogo (`comic_vine_id`, `anilist_id`, `tebeosfera_slug`, `gcd_id`) **es esa serie**: la traducción la hace el código, no el modelo.
- **Referencias locales y alta** (S6): la correspondencia entre referencias locales e identificadores la **guarda el servidor** y **caduca con la investigación**. El formulario de aplicar **nunca lleva identificadores elegidos por el modelo**. El identificador de un alta es el de la ficha que **recuperó el código**, validado con el formato de su fuente, y el alta pasa por `services/alta_serie.py` con sus comprobaciones (portada por `utils/url_portada.py`, CLAUDE.md §5.7).
- **Sin red para el modelo**, sin herramientas con efectos y sin seguir URL (puntos 6 y 8 del 0031).

## 5. La propuesta y la decisión

- **Edición y número por separado**, cada uno con su evidencia **campo a campo** (título, edición, editorial, año, número) y su **procedencia** (fuente y enlace, que **construye ZascArr** a partir del identificador; C3 del 0031). **Sin porcentaje de confianza del modelo.** La evidencia campo a campo la **construye el código** a partir de las fichas y del catálogo, no a partir del texto del modelo; cualquier texto del modelo se muestra como **texto plano y escapado** (C3 del 0031) (S7).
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

- **SecOps dictamina el SHA final de este ADR** antes de **iniciar la especificación del agente**, de construir el **prototipo** y de enviar **nada** al proveedor.
- **G0-b usa la misma ruta de producción** (S1). La evaluación ejecuta el agente **por el mismo código de producción**: la misma **activación en Ajustes** (con el aviso del punto 4 del 0031 ya mostrado), el mismo **constructor del mensaje** (lista de §3.2), el mismo **saneado**, el mismo **cliente del proveedor** (C2, C8), los mismos **topes** (§4.2) y la misma **reserva de coste**. **El evaluador entrega al servicio solo los campos previstos por su interfaz**; la **foto de entrada completa queda fuera del mensaje** y nunca se envía. Ningún script de medición construye mensajes ni llama al proveedor por su cuenta.
- Cada PR del agente que toque el cliente del proveedor, el saneado, la lista de §3, la validación de §4.3 o los topes de §4.2 espera **su** dictamen sobre el SHA final.
- **Pruebas mínimas del agente** (S8). Además de las pruebas del 0031 (sección «Pruebas»), que siguen en vigor:
  1. el mensaje al proveedor contiene **solo** los campos de §3.2, y **nunca** ruta, carpeta, `notes`, `ScanInformation` ni identificadores internos, aunque la entrada los traiga, **también en el camino de la evaluación G0-b** (S1);
  2. cargas de inyección en el título, la editorial o el tipo de una ficha y en el nombre del archivo no cambian nada fuera de la propuesta, y no hacen consultar a una fuente apagada;
  3. una consulta con URL, IP, caracteres de control o bidireccionales, un valor de la instalación, `../` o más de 100 caracteres se descarta o se sanea **sin consumir presupuesto**;
  4. una cita a una referencia no recuperada, o a una serie del catálogo no enviada, descarta la propuesta;
  5. ningún camino supera **2 llamadas**, **6 pares consulta–fuente** ni **120 s**, tampoco con reintentos, fallos de fuente o peticiones del modelo para ampliarlos;
  6. no se ejecutan **dos investigaciones a la vez** en la instalación;
  7. la cancelación detiene llamadas y consultas pendientes y muestra resultados parciales;
  8. el coste se reserva antes de cada una de las 2 llamadas;
  9. la lista de números se recorta en **500 elementos** y en **16 caracteres** por elemento, y ningún mensaje supera **32 KiB**;
  10. el formulario de aplicar no acepta identificadores que no estén en el mapa del servidor;
  11. con la IA apagada, el proveedor no recibe **ningún tráfico**, y sin fuentes activas **no se consulta ninguna fuente**.

## 8. Alternativas consideradas

- **Volver a interpretar G0 con la población nueva.** Descartado: G0 medía otra función. Cambiar su lectura después de ver el resultado no se puede auditar.
- **Enviar la carpeta inmediata al proveedor.** El PO lo autorizó el 2026-12-06, pero el diseño del piloto la deja en local. Se puede reabrir con datos de G0-b y un nuevo dictamen.
- **Darle al modelo las fuentes como herramientas directas.** Descartado: las consultas las ejecuta el código, que valida, elige fuentes y aplica la cortesía y los topes.

## 9. Consecuencias

- **No se inicia la especificación del agente, no se construye el prototipo ni se envía nada al proveedor** hasta tener el dictamen de SecOps sobre el **SHA final** de este ADR.
- **G0-b decide por tarea** si el agente se activa. El botón con variantes sigue siendo útil por sí solo, sin IA.
- **El glosario (§14) tendrá que fijar** el nombre visible de la función y de sus salidas antes de la historia de interfaz.
