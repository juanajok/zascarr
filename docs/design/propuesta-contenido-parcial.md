# Propuesta — Contenido parcial de publicaciones

> **Estado:** **propuesta con P1–P9 y Q1–Q7 resueltas y tres enmiendas del PO** (2026-12-13; §0). No es una especificación SDD: no hay
> contrato, ni pruebas, ni código, ni migraciones. Si el PO elige una opción, el siguiente entregable es
> un ADR y una `especificacion-<ID>.md` aprobada antes de programar (CLAUDE.md §9).
> **Código contrastado:** `origin/main` = `d9546cb7`. Las citas `fichero:línea` son de ese SHA.
> **Datos:** todos los ejemplos son **sintéticos**. Nada de nombres ni rutas de la biblioteca real.
> **Vocabulario:** los términos de §5 están **aprobados por el PO** (P9) pero **no se aplican** al glosario §14 hasta la historia que los use.
> **Documentos hermanos:** [benchmark](benchmark-contenido-parcial.md) y [diseño de la etapa 0](etapa0-contenido-parcial.md).

## 0. Resoluciones del PO y enmiendas (2026-12-13)

| # | Resolución | Dónde se refleja |
|---|---|---|
| P1 | Admitir **desde el diseño** episodios procedentes de revistas; la catalogación exhaustiva de sus contenidos, **pospuesta**. | §2 (variante C-bis), §4 |
| P2 | **Etapa 0 primero**; evaluar B y C (y C-bis) **antes** de comprometer implementación. | §2.5, etapa 0 |
| P3 | Las versiones **deben poder agruparse**; la implementación se puede aplazar. | §2, §4 (inv. 7) |
| P4 | Se mantiene el significado actual de «colección completa»; se distingue **aparte** la integridad del contenido de cada número. | §3.2, §3.3 |
| P5 | Decisión colectiva **sí**, con previsualización, exclusiones individuales, confirmación y reversibilidad. | §3.6, §8 |
| P6 | Se declara desde «Por revisar»; modificable después desde la biblioteca. | §8 |
| P7 | Partes sin principal visibles en «Partes sueltas» y, si la serie está identificada, también en la serie. | §3.2, §8 |
| P8 | Lectura con progreso propio del archivo/contenido, independiente del número principal. | §3.4 |
| P9 | Aprobados «Parte», «Historia complementaria», «Episodio», «Versiones»; la colisión con «parte del título» de BL-INT7 se resuelve en §5. | §5 |
| **A** | Una historia principal **tampoco garantiza** número completo: el caso A de la primera versión presuponía lo contrario. Estados de contenido en §3.1. | §1.1, §3.1 |
| **B** | Un episodio debe poder existir **sin** que su revista figure en la biblioteca: objeción a C tal como estaba. Variante con procedencia **opcional**. | §2 (C-bis) |
| **C** | La numeración tiene significado **explícito** (24 de episodios ≠ 38 de grapas ≠ sufijo b). Y la pregunta previa «¿qué representa este archivo?». | §1.3, §3.6 |


### 0.1 Resoluciones Q1–Q7 (2026-12-13)

| # | Resolución | Dónde |
|---|---|---|
| Q1 | «Número completo» **solo** por declaración explícita de la persona en esta primera versión. Tres conceptos **independientes** (§3.1). | §3.1 |
| Q2 | **Preferencia provisional por C-bis-2** (serie de episodios con `Series`/`Issue`), **condicionada** a un análisis de impacto (§2.6); si garantizarlo exige excepciones repartidas por el código, **C-bis-1**. | §2.6 |
| Q3 | Progreso **propio del contenido**, con posibilidad de conservar la posición de cada archivo. | §3.4 |
| Q4 | Total **opcional**, unidad «episodio»; huecos **solo** si se conoce la secuencia editorial. | §3.2 |
| Q5 | Vínculos existentes **se conservan**; toda reclasificación explícita, previsualizada y reversible. | §3.1, §4 |
| Q6 | Abrir archivos queda **fuera de la etapa 0**; capacidad independiente, a estudiar después. | etapa 0 |
| Q7 | Se aprueba el **objetivo**; las reglas de decisión se **modifican** antes de ejecutar. La etapa 0 se divide en 0A y 0B. | etapa 0 |

## 1. El problema

El modelo actual responde a «¿tengo el número N?» con una sola relación: `File.issue_id`
(`models/__init__.py:908`). Un archivo vinculado a un `Issue` significa «tengo esa publicación». Pero
hay archivos que **no son la publicación**, sino una parte de ella o de otra mayor:

- una **historia complementaria** extraída de una grapa (p. ej. 5 páginas);
- un **episodio** extraído de una **revista** que serializaba varias series;
- varias **digitalizaciones** (escaneos y traducciones distintos) del mismo contenido.

Hoy un archivo así tiene tres salidas, todas malas:

1. **Vincularlo al número principal** → el número figura como poseído aunque solo se tenga una parte
   (falso «completa»; ver §3.2).
2. **Crear un `Issue` ficticio** («38b») → inventa una numeración editorial que nadie ha acreditado.
3. **Dejarlo en «Por revisar»** → no molesta al resto, pero queda como pendiente eterno y sin lugar en la biblioteca.

El PO ya ha decidido (2026-12-13): **no** se crean números editoriales «38b»; **no** se vinculan las «b»
como copias equivalentes del principal; los casos reales siguen en «Por revisar» hasta que haya modelo.

### 1.1 Casos sintéticos

Serie ficticia «Los Halcones del Norte» (1975), 60 números. Revista ficticia «Aventuras Semanales» (1968).

| Caso | Situación | Lo que el sistema debería poder decir |
|---|---|---|
| **A. Principal + complementaria** | Se tiene `Halcones 38` (24 págs.) y `Halcones 38b` (5 págs., historieta secundaria de ese mismo número, de otro escaneo). | Se tienen **ambos contenidos**. El 38 **no** figura como «número completo» por tener el principal: la integridad de la publicación no se deduce (enmienda A). La «b» es contenido parcial del 38, no una copia ni un número 38b. |
| **B. Complementaria sin principal** | Solo se tiene `Halcones 57b` (5 págs.). El 57 completo no está. | «Contenido parcial disponible». El 57 **no figura como poseído** ni cuenta para «completa». |
| **C. Episodio de una revista** | 24 archivos «Capitán Brava 01…24» son episodios sacados de números de «Aventuras Semanales». Esa revista **no está** en la biblioteca y **no hay que crear sus 24 números** para tener los episodios. | Los episodios existen y se numeran como una serie de episodios; la procedencia (revista, número) es un dato **opcional**. No rellenan huecos de grapas ni cuentan como la revista. |
| **D. Varias digitalizaciones del mismo contenido** | `Halcones 38b` existe dos veces: escaneo A y traducción de aficionados B (bytes distintos). | Dos **versiones** de la misma parte: no son duplicados por bytes y deben poder **agruparse** (P3). |

Ninguno de los cuatro casos es hoy representable sin mentir en «lo que tengo».

### 1.2 Qué NO afirma este problema

Que el sufijo `b` signifique siempre «historia complementaria» **no está acreditado**: es una convención
de copia que el parser lee (`utils/naming.py:42-49` acepta sufijo de letra; el comentario de
`naming.py:64-66` cita entregas partidas de Zinco como otro uso real). Puede ser entrega partida,
complementaria, variante o error. La propuesta **no infiere** el significado: lo declara la persona.

### 1.3 La pregunta previa: «¿qué representa realmente este archivo?»

Antes de «¿qué edición?» y «¿qué número?», ZascArr debe poder responder qué **es** el archivo. Vocabulario
cerrado propuesto (la persona lo declara; nunca se infiere):

| Representa | Significado | Ejemplo sintético |
|---|---|---|
| **Publicación completa** | Todo el contenido de una publicación, con integridad acreditada | `Halcones 38`, íntegro |
| **Historia principal** | La historia principal de una publicación; **no** garantiza que sea la publicación entera | `Halcones 38` sin la secundaria |
| **Historia complementaria** | Historia secundaria de una publicación | `Halcones 38b` |
| **Episodio** | Historia que pertenece a una serie de episodios, con o sin publicación de procedencia conocida | `Capitán Brava 24` |
| **Recopilación** | Archivo que reúne varias publicaciones (hoy: `covered_issue_ids`, `especiales.py`) | `Halcones 1-12` |
| **Parte dividida** | Un trozo de un contenido mayor partido por quien lo digitalizó (entrega partida a/b) | `Halcones 80a` + `80b`, una sola historia en dos archivos |

Es una **clasificación del archivo**, no del número: un mismo `38` puede tener un archivo «historia principal» y
otro «complementaria». Hoy el sistema solo conoce dos respuestas: vinculado a un número o no.

## 2. Opciones de modelado

Restricciones del código actual que condicionan todas las opciones (verificadas):

- `Issue` tiene `UniqueConstraint("series_id","issue_number","volume")` y `issue_number` es `String(20)`
  (`models/__init__.py:720,725`). `number_key` conserva el sufijo (`f_number_key` solo quita ceros a la
  izquierda y pasa a minúsculas: `alembic/versions/20261112_0030_referencia_normalizada.py:32-42`).
- La posesión de un número sale de «hay un `File` con `is_missing=false` vinculado al `Issue`» **o** de
  `Issue.metadata_["cubierto_por_tomo"]` (`services/series.py:586-589` y `617-620`), y solo cuenta si es
  grapa entera (`numero_de_grapa`, `series.py:561-574`: formato `SINGLE_ISSUE` y número solo dígitos).
  **Consecuencia clave:** cualquier archivo enlazado por `File.issue_id` a un número lo da por poseído.
- Un archivo puede cubrir varios números: `File.covered_issue_ids` (`models/__init__.py:936`), usado por el
  lector (`services/lector.py:460,531`) y por el alta de tomos (`services/especiales.py:167-189`). Es el
  precedente de «un archivo que no es 1:1 con un número», pero en el sentido **contrario** (más, no menos).
- ADR 0020: una edición distinta es otra `Series`; no hay entidad `Edition`. `Issue.format`
  (`IssueFormat`, `models/__init__.py:88-97`) describe el **formato de publicación**, no una parte.
- `ReadingProgress` es **uno por `Issue`** (`issue_id` único, `models/__init__.py:1313-1315`).

### Opción A — Solo convención («38b» como `Issue`) — **descartada por el PO**

Crear `Issue` con `issue_number="38b"`. Ventajas: cero migración; encaja con `number_key`. Costes:
inventa numeración editorial no acreditada; la «b» pasaría a ser un número de la serie (afecta a total,
huecos y listas); el caso D y el caso C no tienen respuesta. **Se lista solo por completitud.**

### Opción B — Declaración sobre el archivo (sin tablas nuevas)

El archivo lleva una declaración persistida (p. ej. en `files.metadata["contenido"]`: `rol`
= `complementaria` | `episodio` | `parcial`, y una referencia opcional `de_issue_id` o `de_titulo` libre).
Sin vincular por `issue_id`. Ventajas: sin migración de esquema; reversible; barato en la Pi. Costes: JSONB
no indexable cómodamente; no hay forma de agrupar «las versiones de la misma parte» (caso D) salvo por
convención; cada consumidor debe acordarse de leer la marca (riesgo de omisión silenciosa, igual que el
`is_missing` hoy); no modela el contenido de una revista (caso C) más allá de un texto.

### Opción C — Árbol Número → Contenidos (tabla propia)

Una entidad **`Contenido`** (nombre propuesto) colgada de un `Issue`: `issue_id`, `rol`
(`principal` | `complementaria` | `contenido_de_revista`), `orden`, `titulo` opcional, `paginas`
opcional. Una relación **archivo ↔ contenido** (un archivo cubre uno o varios contenidos; un contenido
tiene varios archivos = caso D). El `Issue` sin contenidos declarados se comporta **exactamente como
hoy** (la ficha no se complica para quien no lo usa). Se parece a lo que hace GCD con las historias de un número (ver §6; no verificado aquí).
**Objeción del PO (enmienda B):** el contenido depende obligatoriamente de un `Issue`, así que un episodio de una revista ausente obligaría a crear los números de esa revista (24 en el caso C): C **no representa el caso C**. Ventajas: representa los casos A, B y D; separa «tengo el número entero» (el archivo cubre el contenido
principal / es el número entero) de «tengo una parte»; permite listar contenidos de una revista. Costes:
migración y servicios nuevos; toca ficha, lector, listas y huecos; riesgo de sobrediseñar si el uso real es de
20 archivos (medir antes: «medir antes de automatizar»).

### Opción D — `Issue` hijo (`parent_issue_id` + rol)

La complementaria es un `Issue` más, enlazado a su padre. Ventajas: reutiliza vínculo, lector, progreso y
listas ya hechos. Costes: **es la opción más peligrosa**: el hijo entra en todas las consultas de `Issue`
(huecos, totales, listados, `ReadingProgress`, exportación a Kavita) y cada una necesitaría un filtro
nuevo; la restricción única y `issue_number` obligan a inventar un número o a usar `NULL` (ADR 0016: el
sin-número se creó para especiales, no para partes). Un olvido en un filtro reproduce el falso «completa».

### Variante C-bis — Contenido con publicación de procedencia **opcional** (enmienda B)

**Modelo conceptual para el ADR; no se aprueban tablas ni columnas.** La objeción del PO a C: si todo
contenido cuelga obligatoriamente de un `Issue`, un episodio de una revista que el coleccionista no tiene
obligaría a crear los 24 números de esa revista. La variante invierte la dependencia:

```text
Obra / serie de episodios
  └─ Episodio (o historia)                      ← la unidad que se posee, se numera y se lee
       ├─ Publicación de procedencia  (OPCIONAL: grapa o revista donde salió; puede no existir)
       └─ Versión 1 ── Archivo
          Versión 2 ── Archivo                  ← versiones agrupadas (P3)
```

- **Episodio** es la unidad primaria; la **publicación de procedencia** es un atributo **opcional** que, si
  existe, apunta a un `Issue` (o, si no está en la biblioteca, solo a un texto/identificador declarado).
- Para una grapa con principal y complementaria, ambas historias son episodios/historias con la **misma**
  procedencia (`Halcones 38`): así C y C-bis coinciden en el caso A y solo difieren en cuál es la ancla.
- **Versión** es lo que hoy es un `File` con un origen distinto; agrupa el caso D. Que se implemente tarde
  (P3) no impide diseñarlo ahora.
- **Compatibilidad (enmienda A):** las vinculaciones `File.issue_id` actuales se **mantienen**. No se deduce
  que un archivo ya vinculado sea la publicación íntegra ni que sea «principal»: sigue siendo «vinculado»
  hasta que alguien declare más.
- **Dos variantes de ancla a evaluar en la etapa 0 y el ADR:**
  - **C-bis-1:** entidad `Episodio` nueva, independiente de `Series`/`Issue`.
  - **C-bis-2:** el episodio **es** un `Issue` de una `Series` de episodios (con formato propio) y la
    procedencia es una relación aparte y opcional. Reutiliza ficha, lector, progreso y listas; su riesgo es
    que `numero_de_grapa` (`services/series.py:561-574`) solo cuenta `SINGLE_ISSUE` con número entero, así que
    un formato nuevo **no** taparía huecos de grapas, pero cada consumidor de `Issue` debe revisarse.
- **Riesgos:** dos maneras de decir lo mismo (`File.issue_id` heredado y episodio); migración de lo ya
  vinculado; quién numera un episodio sin revista (la persona; ver §3.6); cuándo una serie de episodios es una
  `Series` (ADR 0020) y cuándo otra cosa.

### Comparación

| | A | B (declaración en archivo) | C (contenido bajo un Issue) | D (Issue hijo) | C-bis (procedencia opcional) |
|---|---|---|---|---|---|
| Caso A principal + complementaria | sí, con número inventado | sí | sí | sí | sí |
| Caso B sin principal ≠ completo | no | sí, si se respeta | sí, por diseño | frágil | sí, por diseño |
| Caso C episodio sin su revista | no | parcial (texto libre) | **no** (obliga a crear la revista) | no | **sí** |
| Caso D varias digitalizaciones | no | solo por convención | sí | no | sí |
| Migración | no | no | **sí** | **sí** | **sí** |
| Riesgo de falso «completa» | alto | medio (omisión) | bajo | alto | bajo |
| Coste Pi / complejidad | mínimo | bajo | medio | medio | medio-alto |

### 2.6 Condición de C-bis-2 (Q2): análisis de impacto previo

C-bis-2 (episodio = `Issue` de una `Series` de episodios) se prefiere porque reutiliza biblioteca, ordenación,
lector/progreso, listas, búsqueda y metadatos. **Solo se confirma si el análisis de impacto demuestra:**

1. Que el episodio **existe sin** su publicación de procedencia (sin crear números de revista).
2. Que **nunca computa como posesión de la revista** ni de ninguna serie de grapas: hoy
   `numero_de_grapa` exige `SINGLE_ISSUE` y número entero (`series.py:561-574`), pero además hay que revisar
   `numeros_poseidos*`, `cubierto_por_tomo`, el lector (`lector.py:460,531`), «Mejoras», exportación a Kavita,
   el Inicio y los filtros de biblioteca.
3. Que garantizarlo **no** exige excepciones repartidas por el código. Criterio operativo propuesto: si hay que
   añadir un filtro por tipo de serie en **más de N consumidores de `Issue`** (N a fijar por el PO antes del
   análisis), o cualquier consumidor nuevo puede olvidarlo sin que una prueba lo detecte, se elige **C-bis-1**.

Entregable: una tabla consumidor × (¿cuenta como poseído?, ¿cambia con el tipo de serie?, ¿prueba que lo
impide?). Se hace tras la medición, antes del ADR. Este documento **no** lo realiza.

### 2.5 Recomendación (revisada tras P2)

El PO fijó el orden: **Etapa 0 primero; evaluar B, C y C-bis antes de comprometer implementación.** Por tanto
esta propuesta **ya no recomienda una opción para implementar**; recomienda lo siguiente:

1. **Etapa 0** ([diseño](etapa0-contenido-parcial.md)): **0A** inventario automático de patrones de nombre,
   estrictamente de solo lectura; **0B** validación semántica con clasificación humana de una muestra.
2. **Decidir el modelo con la medición y el análisis de §2.6**. Las reglas de decisión de la etapa 0 se
   **corrigieron**: ninguna forma de nombre determina por sí sola el modelo (etapa 0, §6).
3. **Mientras tanto, el invariante común** (§4) vale para cualquiera, y el interino es el de hoy: los
   archivos dudosos siguen en «Por revisar».
4. D y A siguen desaconsejada/descartada. **Preferencia provisional del PO (Q2): C-bis-2**, condicionada a §2.6;
   si no se cumple, C-bis-1. B queda como paso intermedio reversible.

## 3. Impacto por área

> Cada punto indica si lo he **verificado en `d9546cb7`** o si la especificación debe verificarlo.

### 3.1 Tres conceptos independientes (enmienda A y Q1)

| Concepto | Qué es | Quién lo fija | Relación con lo de hoy |
|---|---|---|---|
| **Número poseído** | Las reglas actuales de colección: un archivo no ausente vinculado a un número de grapa (`series.py:572-636`) | el sistema, como hoy | **No se altera**: los recuentos históricos y la «colección completa» siguen igual |
| **Contenidos disponibles** | Qué historias identificadas hay (principal, complementaria…) | la persona declara; el sistema muestra | Eje nuevo; no cambia lo anterior |
| **Publicación íntegra** | La persona acredita que tiene la publicación entera | **solo la persona**, explícitamente | **No** se deduce de conocer todas las historias: pueden faltar portada, contraportada, páginas editoriales, correo de lectores… |

Los estados que se muestran del segundo eje se mantienen abajo; el tercero se llama «Número completo».


Lo que hoy se llama «poseído» es solo «hay un archivo vinculado» (§2). Se propone un eje **distinto y
declarado** para lo que hay *dentro*:

| Estado | Cuándo |
|---|---|
| **Contenido principal disponible** | Solo hay archivo de la historia principal |
| **Contenido parcial disponible** | Solo hay archivo de una complementaria |
| **Ambos contenidos disponibles** | Hay principal y complementaria |
| **Número completo** | La persona declara la publicación íntegra. **Solo declaración explícita** (Q1); conocer todas las historias **no** basta |
| **Ausente** | No hay archivo de ningún contenido |

Reglas: (0) Q5: los vínculos existentes se conservan; reclasificar es explícito, previsualizado y reversible. (1) **«Número completo» nunca se deduce** de tener la principal ni de que un archivo esté vinculado:
las vinculaciones existentes se mantienen por compatibilidad como «vinculado», sin estado de contenido hasta
que alguien lo declare. (2) «Ambos contenidos disponibles» **no** es «número completo» (puede haber más
historias). (3) Una publicación sin contenidos declarados se muestra como hoy.

### 3.2 Huecos y «números que te faltan»
**Verificado** (`services/series.py:572-636`): `numeros_poseidos` y `numeros_poseidos_por_serie` cuentan un
número si algún `File` no ausente cuelga de su `Issue`. Vincular una «b» al `Issue` 57 lo daría por poseído.
Por tanto **un archivo parcial no cuelga de `File.issue_id` del número que complementa**; necesita relación
propia. Un contenido de revista tampoco entra en las grapas.
Según P4, «colección completa» **mantiene su significado**: todos los números del total están vinculados.
La integridad del contenido (§3.1) es otro eje y no cambia ese cálculo. **Consecuencia a decidir en el ADR:**
«contenido parcial disponible» sin principal **no** cubre el hueco, y «solo principal» sí lo cubre (como hoy).
Según P7, las partes sin principal se ven en «Partes sueltas» y, si la serie está identificada, también en
la ficha de la serie, **en un bloque aparte** de la lista de números.

**Q4 (series de episodios):** el total es **opcional** y la unidad es «episodio»; los huecos solo se calculan
cuando se conoce la secuencia editorial. Una serie de episodios sin total no tiene huecos (a diferencia de
`compute_missing_issues`, que con `total_issues` falso devuelve `[]`; `series.py:550-559`).

### 3.3 Completitud de serie (`services/coleccion.py`)
**Verificado**: `estado_puro`/`estado_de_coleccion` (`coleccion.py:140-178`) delegan en `huecos_de_serie`.
Si 3.2 se cumple, **no hace falta tocar** `coleccion.py` (P4). La ficha puede añadir una línea informativa
«N números con contenido por completar» calculada del eje §3.1, sin tocar el estado de la serie.

### 3.4 Lectura, progreso y listas de lectura
**Verificado**: el progreso es 1 por `Issue` (`models/__init__.py:1313`, `issue_id` único); el lector
calcula el siguiente con `covered_issue_ids` (`services/lector.py:460`) y las listas buscan por `propios`
(`lector.py:531`). Según P8, un archivo/contenido parcial **tiene su propio progreso**, independiente del
principal; hoy no existe dónde guardarlo (`ReadingProgress` cuelga de `Issue`). La especificación debe
decidir dónde (¿un `ReadingProgress` por contenido/versión?) y cómo entra en listas de lectura, que hoy
son de `Issue`. **Q3:** el progreso es **propio del contenido** y puede conservar la posición concreta de cada archivo (hoy `ReadingProgress.file_id`, `models/__init__.py:1323-1325`, ya guarda el archivo leído). Riesgo a evitar: que leer la «b» marque el 38 como leído, o al revés.

### 3.5 Duplicados y vínculos dudosos
- **Duplicados**: agrupan por contenido idéntico (`sha256_hash`; `services/apartado_duplicados.py`).
  Dos **versiones** de la misma parte (caso D) no son duplicados por bytes; la misma «b» copiada sí. La
  agrupación en «Versiones» es otra cosa y no debe mezclarse con «Duplicados».
- **Vínculos dudosos (BL-VINC1)**: sus señales leen nombre y carpeta de archivos ya **vinculados**
  (`services/vinculos_dudosos.py`, cabecera). Una «b» no vinculada no entra. Si un parcial llegara a estar
  vinculado, su «38b» no debe disparar «otro número en el nombre» (**no verificado** qué señal exacta saltaría).

### 3.6 Matcher, parser y significado de la numeración (enmienda C)

El número que aparece en un nombre **no significa lo mismo** en todos los casos. Propuesta de vocabulario
semántico para que BL-INT7 lo produzca y el modelo lo consuma:

| Función del número | Ejemplo sintético | Quién numera | Ancla |
|---|---|---|---|
| **Número editorial** | `38` de una serie de grapas | la editorial | `Issue` de una `Series` con total |
| **Posición en una serie de episodios** | `24` de «Capitán Brava» | quien cataloga o la fuente | Serie de episodios; **sin** total editorial garantizado |
| **Sufijo de parte** | `38b` | convención del archivo (no acreditada) | el número editorial al que acompaña |
| **Entrega partida** | `80a`/`80b` | quien digitalizó | un mismo contenido en dos archivos |
| **Posición en recopilación** | `1-12` | el tomo | `covered_issue_ids` |

Hechos verificados: el parser acepta sufijo de letra (`utils/naming.py:42-49`) sin decidir su sentido, y
BL-INT7 está definida como «función semántica de los números» en
`especificacion-corpus-regresion-parser.md` (§6). Reparto:
- **BL-INT7** *produce* la función candidata de cada número (con alternativas, como en BL-INT1).
- El **modelo** decide qué significa para el catálogo, y **la persona confirma** (invariante 3).
- **Agente de IA (ADR 0031/0032):** su evolución debe recibir la función del número como dato explícito y
  **solo proponer** («esto parece un episodio»), nunca aplicar; este documento no cambia esos ADR.
- **BL-INT11** (identificación parcial y decisión colectiva): con P5, una carpeta con muchos «b» se resuelve
  en **una decisión colectiva** con previsualización de los archivos exactos, exclusiones individuales,
  confirmación y reversibilidad (deshacer devuelve todo a «Por revisar»). Nunca se hereda a otra carpeta.
- El matcher **no** crea `Issue` (ADR 0016); se mantiene.

### 3.7 Otras consumidoras (a revisar en la especificación)
Exportación a Kavita, ComicInfo escrito en el archivo (B6), «Mejoras» (BL-D3: un parcial no debe aparecer
como mejor/peor copia del principal) y el conteo del Inicio (`services/inicio.py`). **No verificadas.**

## 4. Invariantes propuestos (válidos para cualquier opción)

1. Poseer una parte **no** hace que el número figure poseído; tener la principal **no** acredita número completo.
2. «Número completo» **solo se declara**; nunca se deduce (ni de una vinculación existente).
3. El significado de «b» y de cualquier número **no se infiere**: lo declara la persona (o acepta una propuesta).
4. Una parte **no** es copia equivalente del principal (no entra en calidad/mejoras).
5. Nada se mueve, renombra ni borra por declarar algo.
6. Un número sin contenidos declarados se comporta como hoy; las vinculaciones existentes se mantienen.
7. Las versiones de un mismo contenido **pueden agruparse** sin ser duplicados por bytes.
8. Un episodio **puede existir sin** publicación de procedencia en la biblioteca.
9. Toda declaración, individual o colectiva, es **reversible** y deja huella.

## 5. Vocabulario de superficie (**aprobado por el PO, P9; no aplicado al glosario §14**)

| Concepto | Texto | NO usar |
|---|---|---|
| Parte de una publicación que se tiene suelta | **«Parte»** / «Partes»; «Partes sueltas» (pantalla) | «Fragmento», «extracto», «b» a secas, «copia» |
| Historia secundaria de un número | **«Historia complementaria»** | «Back-up», «bonus», «número 38b» |
| Historia de una serie de episodios, con o sin revista | **«Episodio»** | «Capítulo» (choca con manga), «número» |
| Varias digitalizaciones del mismo contenido | **«Versiones»** | «Duplicados» (es la revisión por bytes) |
| Estados | «Contenido principal disponible», «Contenido parcial disponible», «Ambos contenidos disponibles», «Número completo» | «Incompleto» (ya significa serie), «roto» |

**Resolución de la colisión con «parte del título» (BL-INT7):** en superficie «Parte» **solo** es una porción de
una publicación que se posee. «Parte del título» (el trozo de nombre que el parser descarta o conserva) es
**vocabulario interno** del parser y no sale en pantalla; si saliera, se diría «parte del nombre». Una «entrega
partida» se dice «parte dividida». «Episodio» no está en el glosario y se añade con la historia que lo use.
«Edición» sigue reservado al ADR 0020.

## 6. Fuentes externas a contrastar y qué NO se afirma

- **Grand Comics Database (GCD):** el PO comprobó que en dos números de un caso real figura una historieta
  secundaria de 5 páginas. **No lo he verificado yo** ni lo cito por número. GCD separa `Issue` de sus historias
  con créditos por historia (`benchmark-modelo-cv-gcd.md`). **Licencia de datos de GCD sin leer** (403 en el
  benchmark previo).
- **Tebeosfera:** comprobar si cataloga historias secundarias y revistas por separado. Cortesía (CLAUDE.md §4), uso privado.
- **Comic Vine, Metron:** no hay evidencia de modelar partes; contrastar, no suponer.
- Kapowarr, Mylar3 y Suwayomi: ver el [benchmark](benchmark-contenido-parcial.md).

**Lo que NO se afirma:** que `b` signifique «complementaria» en general; que los casos de la biblioteca real
sean extraídos de una grapa o de una revista concreta (hipótesis del PO, sin acreditar salvo lo comprobado
por él); que traducción o escaneo de una «b» coincidan con los del principal; que GCD/Tebeosfera cubran todos
los casos; que un número de páginas bajo implique «parte»; que la numeración de unos episodios coincida con la
de su revista.

## 7. Preguntas

P1–P9 y Q1–Q7 están **resueltas** (§0, §0.1). Siguen abiertas para el PO:

| # | Pregunta | Propuesta del autor |
|---|---|---|
| R1 | Fijar **N** del criterio de §2.6 (cuántos consumidores con excepción hacen preferible C-bis-1) | 3, a validar con el análisis |
| R2 | ¿La etapa 0B puede reutilizar lo ya comprobado por el PO en dos carpetas reales, y cómo se registra sin nombres? | Sí, como «casos de partida» anonimizados |
| R3 | ¿Quién clasifica la muestra de 0B (el PO) y dónde se guarda su veredicto? | El PO; fuera del repo, anonimizado |
| R4 | Capacidad de **abrir archivos** (contar páginas, leer ComicInfo): historia independiente, ¿cuándo? | Después de 0B |
| R5 | ¿Qué se hace con lo ya vinculado con sufijo (revisión) y con qué pantalla? | Se muestra en la lista de reclasificación (Q5) |

## 8. Criterios de aceptación candidatos

(Para la futura especificación; cada uno con prueba con nombre.)

1. Declarar un archivo como parte **no** altera `numeros_poseidos`, `huecos_de_serie` ni `estado_de_coleccion`
   de la serie (caso B).
2. Los cinco estados de §3.1 se calculan sin deducir «número completo» de una vinculación existente.
3. Un episodio se crea y se lee **sin** que exista ningún `Issue` de su revista.
4. Un parcial no aparece en «Mejoras» ni en «Duplicados» como copia del principal; la misma parte con bytes
   idénticos sí es duplicado; dos versiones se agrupan en «Versiones».
5. Leer un parcial no cambia el progreso del principal ni al revés (P8).
6. Ninguna `Issue` «38b» se crea al declarar una parte.
7. Deshacer una declaración devuelve el archivo a «Por revisar» sin otro cambio.
8. Una decisión colectiva muestra la lista exacta, permite excluir archivos, pide confirmación, es reversible
   y no se propaga a otra carpeta (P5).
9. Se declara desde «Por revisar» y se modifica desde la biblioteca (P6).
10. Textos según §5, sin «token», «lote» ni códigos internos (CLAUDE.md §6).
11. Un número sin partes declaradas produce las mismas cifras y HTML que hoy (regresión).

## 9. ADR y benchmark necesarios

- **ADR definitivo: pendiente de la medición** (0A y 0B) y del análisis de §2.6. No se escribe antes. Cuando se
  escriba (el último existente es el 0033): «Contenido parcial: significado, invariantes y modelo»; fija el
  **modelo conceptual** (C-bis, §2) y cierra R1–R5, citando ADR 0016, 0020 y 0022. Tablas y columnas se
  deciden en la especificación, no en el ADR. Si hay migración, estilo de CLAUDE.md §7.
- **Benchmark (CLAUDE.md §13), nivel 2:** [benchmark-contenido-parcial.md](benchmark-contenido-parcial.md).
  Licencias: Kapowarr y Mylar3 GPL-3.0, Suwayomi MPL-2.0; **solo patrón, sin copiar código**.
- **Etapa 0:** [etapa0-contenido-parcial.md](etapa0-contenido-parcial.md), de solo lectura.

## 10. Fuera de alcance

Cambiar parser o matcher; crear `Issue`; migraciones; tocar la Pi; vincular o medir la biblioteca real (la
etapa 0 es un **diseño**, no se ejecuta aquí); decidir qué son las «b» reales; OCR o abrir archivos.
