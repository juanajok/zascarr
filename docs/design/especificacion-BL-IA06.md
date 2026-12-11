# BL-IA06 — «Investigar pendiente»: la numeración del archivo y los cortes de ejecución

**Estado:** **borrador, pendiente de aprobación del PO.** Épica BL-IA (#1297). SDD + TDD (CLAUDE.md §9).
Parte de la medición de G0-b del 2026-12-11 (informe `inconclusa`; `docs/design/especificacion-BL-IA05.md` §3.5).

## 1. Problema

Sobre los 20 pendientes de «elegir edición» medidos el 2026-12-11 (anotación y revisión ciega de un subagente):
el agente acierta 15, propone en 17 y falla 2 (11,8 %; límite superior 32,6 %). Quedan dos hallazgos:

- **AXIS (2 errores).** Los archivos `#21` y `#22` no existen en la edición que el agente propuso para ambos.
  El número del archivo **ya viaja** en `pendiente.numero` en todas las tareas, pero el prompt solo lo usa «después
  de identificar la edición» (§ «Identifica el número»), no para elegirla.
- **Vértice (3 abstenciones).** Tres llamadas agotan los 8 000 tokens de salida (hasta 35 s, con un plazo de 45 s) y
  salen como `salida_no_valida`, igual que una respuesta mal formada. No sabemos si es una decisión larga, un bucle
  de razonamiento o una entrada demasiado grande, porque el cliente solo registra los tokens de entrada y de salida.

**Qué esperar.** Esta historia **no basta** para alcanzar el 5 %: con estos 20 casos, ya de desarrollo, no se puede
medir. Prepara el terreno (§6).

## 2. Alcance

| | Cambio | Sale algún dato nuevo |
|---|---|---|
| C1 | Regla de numeración en el mensaje de sistema (`VERSION_PROMPT` «4») | No |
| C2 | Registrar en local el motivo de finalización y los tokens de razonamiento | No (solo el log local) |
| C3 | Motivo propio `salida_cortada`, distinto de `salida_no_valida` | No |

Fuera de alcance: poner en las fichas la numeración, el formato o la procedencia (son datos nuevos: enmienda al
ADR 0032 §3.2 y dictamen de SecOps, historia aparte); cambiar el plazo, los topes o el modelo; la muestra de
evaluación nueva; el botón.

**Limitación conocida de C1.** Las fichas solo traen `numeros_declarados`, un número, casi siempre vacío: no listan
los números de cada edición. El modelo solo podrá descartar una candidata por numeración con lo que sepa por sí mismo
o con lo que encuentre en una consulta. El efecto esperado es pequeño hasta que existan esos datos.

## 3. Contrato

### 3.1 C1 — Regla de numeración

En «IDENTIFICA LA EDICIÓN», al final del punto 2, se añade:

> Usa la numeración del archivo como evidencia al elegir la edición, incluso cuando la tarea solo pida la edición. Si el archivo declara un número de entrega y una fuente acredita que la numeración de la edición candidata es incompatible, descarta esa candidata. Si la lista de entregas está incompleta, trata la ausencia como dato desconocido. Si el número puede ser una posición de lectura y esa distinción cambia la decisión, busca una pista independiente o abstente.

El punto 5 de «IDENTIFICA EL NÚMERO» empieza ahora por «Después de identificar la edición, decide el número.» (en vez
de «Evalúa el número después de identificar la edición.»). El resto del texto de BL-IA05 §3.3 no cambia. `VERSION_PROMPT`
pasa a «4» y el texto íntegro se fija en esta sección al aprobarse (una prueba compara el código con ella).

### 3.2 C2 — Diagnóstico de la respuesta (solo registro local)

`RespuestaModelo` gana tres campos, todos opcionales y con valor por defecto `None`:

- `motivo_fin`: el `finish_reason` de la primera elección, **solo si** es uno de `stop`, `length`, `content_filter`,
  `tool_calls` o `insufficient_system_resource`; cualquier otro valor, o su ausencia, es `None`.
- `tokens_razonamiento`: `usage.completion_tokens_details.reasoning_tokens` si es un entero no negativo.
- `caracteres_contenido`: la longitud del contenido devuelto.

La línea `ia.llamada` los añade tal cual. **No** se registra el contenido, ni el razonamiento, ni nada del mensaje.
No cambia qué se envía al proveedor ni la reserva de coste.

### 3.3 C3 — `salida_cortada`

Si la salida no valida **y** `motivo_fin == "length"`, el resultado es la abstención con motivo `salida_cortada`
(estado `abstencion`, como `salida_no_valida`). Cualquier otra salida que no valida sigue siendo `salida_no_valida`.
Es un motivo propio del agente (BL-IA03 §6.5) y se trata como los demás: sin efectos sobre el catálogo.

## 4. Pruebas (primero en rojo)

| | Criterio |
|---|---|
| P1 | El mensaje de sistema es el texto de §3.1 y `VERSION_PROMPT` es «4» |
| P2 | `_leer_respuesta` conserva `motivo_fin` válido, descarta uno desconocido y lee `reasoning_tokens` si es entero |
| P3 | `ia.llamada` lleva `motivo_fin`, `tokens_razonamiento` y `caracteres_contenido`, y ni el contenido ni el razonamiento |
| P4 | Una salida vacía con `finish_reason=length` da `salida_cortada` |
| P5 | Una salida mal formada con `finish_reason=stop` sigue dando `salida_no_valida` |
| P6 | Una salida válida con `finish_reason=length` se acepta (no se descarta por el motivo) |
| P7 | La reserva de coste y el cuerpo enviado no cambian (misma estimación, mismas claves) |

## 5. Experimentos (no son pruebas automáticas; cada uno requiere autorización del PO y del importe)

Se hacen con el código ya fusionado y desplegado.

- **E1 — Cortes de Vértice.** Repetir las 3 entradas congeladas con el registro de C2 y leer: motivo de fin, tokens de
  razonamiento, latencia y si llegó a haber JSON. Se compara con 3 llamadas de control que sí terminaron. Coste
  esperado: céntimos.
- **E2 — Regresión sobre los 20 casos de desarrollo** con el prompt «4», mismas fichas. Criterio: **ningún acierto
  se pierde** (15 hoy; los 10 aciertos entre abstenciones del botón se miran aparte), y se registra qué pasa con
  los dos AXIS. Un cambio de comportamiento en cualquier otro caso se revisa a mano.
- **E3 — Variantes de AXIS.** Tres variantes del mismo caso: edición con numeración incompatible acreditada, con
  listado parcial y carpeta de evento con orden de lectura explícito. Esperado: la primera no se propone, las otras dos
  no se descartan solo por el hueco.

## 6. Qué viene después (no es esta historia)

- **Muestra de evaluación nueva.** Para que el límite superior del error baje del 5 % (95 % unilateral, el del
  informe) hacen falta unas **59 propuestas sin ningún error, 93 con 1 o 124 con 2**. En «elegir edición» ya se han
  usado los 112 pendientes de la cola; harán falta pendientes nuevos o las otras dos tareas. Se anota por el PO, sin ver
  las propuestas, y se fija antes de ejecutar el tamaño, la diversidad de carpetas y el criterio.
- **Datos de las fichas.** Numeración, formato y procedencia: enmienda al ADR 0032 y dictamen de SecOps.

## 7. Privacidad y seguridad

No cambia nada de lo que sale al proveedor (ADR 0032 §3). El registro nuevo añade solo un valor de una lista
cerrada y dos enteros. SecOps dictamina el SHA de la PR antes de fusionarla (ADR 0032 §7, CLAUDE.md §5.8).
