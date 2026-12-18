# Especificación BL-INT7a.2 — Rangos entre corchetes y regresión de títulos que terminan en cifra

> **Estado: decisiones del PO incorporadas (D-A2-1 = A, D-A2-2 = b y Enmienda P de rangos invertidos/iguales, 2026-12-18); pendiente de revisión final. Solo documento:** sin código, sin pruebas, sin migraciones, sin tocar la Pi ni la
> biblioteca. Orden SDD (CLAUDE.md §9): `spec:` (esta PR) → `test:` en rojo → implementación mínima → `refactor:`. **La implementación necesita aprobación aparte (no se fusiona ni se implementa todavía).**
> **ID:** BL-INT7a.2. **Es enmienda de reconocimiento sobre BL-INT7a y BL-INT7a.1** ([`especificacion-BL-INT7.md`](especificacion-BL-INT7.md),
> [`especificacion-BL-INT7a1.md`](especificacion-BL-INT7a1.md)) y **conserva su carácter aditivo y de solo observación**.
> **Base verificada:** `origin/main` = `ac7e1a2f` (2026-12-18, BL-INT7a.1 ya fusionada, PR 1553); `src/zascarr/core/numeracion.py` con los pasos de 7a.1.
> **Fuente del defecto:** `docs/design/hallazgo-INT7-rangos-entre-corchetes.md` (PR 1555, rama `docs/hallazgo-int7-rangos-corchetes`; **no se edita aquí**).
> **Datos:** todos los nombres son **sintéticos** (`Zorvak`, `Quendel`, `Tavira`, `ABC`, `CRG`). Ningún nombre ni ruta de la biblioteca real. Sin mediciones en la Pi.
> **Convención de 7a.1 (se mantiene):** **«A»** = comportamiento actual conocido (medido sobre `ac7e1a2f`; **no es contrato**);
> **«D»** = resultado deseado aprobado. Las pruebas afirman **D**, nunca **A** (guarda C-A2-30).

## 0. Qué es y qué no es

**Qué es.** Dos lagunas de **reconocimiento** (la forma de un trozo de texto, no su significado):

1. **P0-1 — Rango dentro de corchetes.** `Zorvak [ABC #1-5 USA]` da hoy `numero_escrito` = 1 y descarta el 5 como etiqueta; entre paréntesis sale un `rango`.
   Rompe R4 (el extremo de un rango no es, por sí solo, el número editorial) y es incoherente según el delimitador.
2. **P0-2 — Títulos que terminan en cifra.** Fija **qué debe observar** el módulo en `Zorvak 99 - 04`, `Zorvak 99 - 99` y `Zorvak 99 - 100`
   (regresión **solo de observación**), exige que **ninguna lectura se pierda** y que **ambas queden disponibles para 7b con su procedencia**, y
   aplica la matización observable de la **Enmienda N** aprobada por el PO (§3.2.4, opción b).
3. **Enmienda P — rangos invertidos e iguales marcados con `#`** (`[#5-1]`, `(#5-1)`, `[#1-1]`, `(#1-1)`): se conservan como **expresiones ambiguas**, sin promover ningún extremo (§3.1.4).

**Qué NO es** (límites heredados de 7a §6 y 7a.1 §0, que siguen vigentes):

1. No cambia `parse_comic_filename` ni su salida.
2. No atribuye significado; todo lo nuevo sale `observacion` (solo lo ya definido: `rango`), `hipotesis` o `sin_atribuir`.
3. No toca matcher, importer, vínculos, `Issue`, `files`, BD, UI ni textos visibles. Sin consumidores de `observar_numeracion` en `src/`
   (`git grep observar_numeracion -- src` solo da el propio módulo): **no hay efecto en producción**.
4. **No resuelve el conflicto título/rango** («`Zorvak 99` + número 4» frente a «rango 99–4»): es de BL-INT7b. Aquí solo se garantiza que 7b recibe ambas lecturas.
5. **Sin heurística de carpeta** (es de 7b): lo que se observa depende solo del nombre.
6. **Aditiva** respecto de las suites vigentes: `tests/test_numeracion_observada.py` y `tests/test_numeracion_reconocimiento_a1.py` siguen verdes **sin editarse**
   (con la **opción A** de §3.1.2, aprobada por el PO; C-A1-47 se conserva).

## 1. Reutilización antes de construir (CLAUDE.md §13 y regla del proyecto)

| Pieza | Decisión | Justificación |
|---|---|---|
| `_RE_RANGO_CON` / `D10-RANGO` / `separador` (`-`,`–`,`a`,`al`) y la lógica de `rangos()` | **Extender** | El rango entre `( )` ya está resuelto y probado; 7a.2 solo quita la exclusión `en_grupo == "["` para el caso marcado con `#`. Sin regex nueva de rango. |
| `P7A-ETIQUETA` (`etiqueta-con-cifra`) | **Conservar y acotar** | La protección de etiquetas (`[CRG 5]`) es decisión vigente (7a); solo cede ante un rango marcado con `#`, que debe reclamarse **antes**. |
| `P1-PAR` | **Adoptar tal cual** | Para el año dentro de `[ ]` se reutiliza lo que el paréntesis ya hace (espejo), sin reglas nuevas. |
| `D13-PAR` / `P-NUM-EXTRA` para rangos `#` invertidos o iguales | **Sustituir (Enmienda P)** | Hoy `(#5-1)` promueve el primer extremo a `numero_escrito` con `D13-PAR` la segunda; el PO lo cambia a ambigüedad sin promoción (§3.1.4). `D13-PAR` se conserva para el resto de usos (`#03 (99)`, `(5-1)` sin `#`). |
| `AMB-RANGO-DECRECIENTE` (7a.1, enmienda N) | **Extender (opción b aprobada) y reutilizar para la Enmienda P** | Se añaden claves al `detalle` de las expresiones existentes y se emite la misma regla para los rangos `#` invertidos/iguales en grupos; sin regla nueva. |
| Instantánea `tests/corpus/numeracion-instantanea-a1.json` y su prueba (C-A1-38) | **Reutilizar** | Ningún nombre de los 41 casos contiene rango entre corchetes ni cifras con ` - ` (búsqueda por patrón, §5): el efecto esperado es nulo y la prueba existente lo acredita. |
| Corpus `parser-v1.json` y los 9 xfail | **Reutilizar sin tocar** | Ejercitan el parser, no `observar_numeracion`. |
| Heurística de carpeta («`Zorvak 99` es serie, 99–01…27 son números») | **Descartar aquí** | Es 7b (resolución). 7a.2 no mira la carpeta. |
| Promover cualquier cifra (la segunda de `99 - 04`, o el primer extremo de `(#5-1)`) a `numero_escrito` | **Descartar (decidido por el PO)** | Contradice R4 y la enmienda N; el PO rechazó la opción c y fijó la Enmienda P. |
| Módulo nuevo / dependencia nueva | **Descartar** | Todo cabe en `core/numeracion.py`; sin dependencias (CLAUDE.md §2). |

## 2. Estado actual reproducido contra `origin/main` (`ac7e1a2f`)

Ejecutado con `PYTHONPATH=src python3` (apéndice A). «num» = `numero_escrito`. Todo es **A** (actual conocido), no contrato.

### 2.1 Rangos con corchetes frente a paréntesis

| # | Nombre sintético | Entre `[ ]` hoy (A) | Entre `( )` hoy |
|---|---|---|---|
| 1 | `Zorvak [ABC #1-5 USA]` | num `1` (`D3-ALMOHADILLA`); `5` descartado `etiqueta-con-cifra` (`P7A-ETIQUETA`) | `rango` `1-5` (`D10-RANGO`) |
| 2 | `Zorvak [#1-5]` | num `1`; `5` descartado `etiqueta-con-cifra` | `rango` `1-5` |
| 3 | `Zorvak [#1 al 5]` · `[#12 - 14]` | num `1`/`12`; segundo extremo descartado | `rango` (`separador` `al` / `-`) |
| 4 | `Zorvak [#5-1]` · `[#1-1]` | num `5`/`1`; segundo descartado `etiqueta-con-cifra` | num `5`/`1` + `numeraciones_secundarias` `D13-PAR` |
| 4b | `Zorvak (#5-1)` · `(#1-1)` | — | num `5`/`1` (`D3-ALMOHADILLA`, **promueve** el primer extremo) + segundo `numeraciones_secundarias` `D13-PAR` |
| 5 | `Zorvak [#1-2008]` | num `1` + año `2008` (`P1-PAR`) | igual |
| 6 | `Zorvak [#1-5] [CRG]` · `[ABC #1-5 USA] (2008)` | num `1`; `5` descartado (+ año `P1-PAR`) | `rango` (+ año) |
| 7 | `Zorvak #3 [ABC #1-5]` | num `3`; `1` descartado `almohadilla-adicional`; `5` `etiqueta-con-cifra` | num `3` + `rango` `1-5` |
| 8 | `Zorvak [164 - 169]` · `[ABC 1-5]` (sin `#`) | ambas cifras descartadas `etiqueta-con-cifra` (C-A1-47) | `(164 - 169)` y `(ABC 1-5)`: `rango` |
| 9 | `Zorvak [CRG 5]` · `[ABC #12]` | `5` descartado `etiqueta-con-cifra` · num `12` | `(CRG 5)`: `5` `D13-PAR` |

### 2.2 Títulos que terminan en cifra

| # | Nombre sintético | Observación hoy (A) | `parse_comic_filename` hoy |
|---|---|---|---|
| 10 | `Zorvak 99 - 04` · `99 - 01` · `99 - 27` | `99` y la segunda cifra: dos `candidato` `sin_atribuir` `AMB-RANGO-DECRECIENTE` (`orden` `decreciente`); **sin num ni rango** | serie «Zorvak 99»; `issue_number` = la segunda cifra |
| 11 | `Zorvak 99 - 99` | `99`@7 descartado `cifra-en-titulo` (`P-TITULO`); `99`@12 num (`D3-SUELTO`) | serie «Zorvak 99»; `99` |
| 12 | `Zorvak 99 - 100` | `rango` `99 - 100` (`D10-RANGO`); sin num | serie «Zorvak 99»; `100` |
| 13 | `Zorvak 99-01` (pegado) · `99 -01` | num `01` (`D3-SUELTO`), `99` descartado · dos `AMB-RANGO-DECRECIENTE` | serie «Zorvak» / «Zorvak 99» |
| 14 | `Zorvak 99 - 04 (2008)` · `99 - 99 [CRG]` · `99 - 100 (2008)` | igual que 10–12, más `anio` `P1-PAR` cuando hay `(2008)` | — |

**Origen del problema de 10.** En 7a (antes de la enmienda N) `99 - 04` daba num = la segunda cifra, igual que el parser; 7a.1 lo dejó **ambiguo a propósito**
(`169 - 164`, C-A1-45) y, por eso, los archivos de una carpeta con el patrón `Zorvak 99 - 01 … 27` **perdieron `numero_escrito`** en la medición. La pérdida es **la
consecuencia buscada de N** (no promover un extremo), no un defecto de implementación; lo que se revisa en §3.2.4 es si basta con eso.

## 3. Mejoras y criterios

### 3.1 P0-1 — Rango entre corchetes tratado como rango (R4)

#### 3.1.1 Resultado deseado (D)

Dentro de un grupo `[ … ]`, un rango **marcado con `#`** (separadores `-`, `–`, `a`, `al`, con o sin espacios, igual que entre `( )`) se reconoce como **un solo `rango`**:
`funcion_candidata` `rango`, `estado` `observacion`, regla `D10-RANGO`, mismo `detalle` que entre paréntesis (`inicio`, `fin`, `base_inicio`, `base_fin`, `sufijo_fin`, `funcion_sufijo`, `separador`),
literal íntegro (`1-5`), posición exacta. **Ningún extremo** es `numero_escrito`, `base` ni `descartado`. Las cifras de la **etiqueta** (`[CRG 5]`) siguen sin ser número.

| # | Entrada | Resultado deseado (D) |
|---|---|---|
| 1 | `Zorvak [ABC #1-5 USA]` | un `rango` `1-5` (`D10-RANGO`); sin num ni descartados de 1 y 5 |
| 2 | `Zorvak [#1-5]` | ídem |
| 3 | `Zorvak [#1 al 5]` · `[#12 - 14]` · `[#1 - 5 USA]` | `rango` con `separador` `al` / `-` / `-` |
| 4 | `Zorvak [#5-1]` · `[#1-1]` (y `(#5-1)` · `(#1-1)`) | **Enmienda P (§3.1.4)**: dos `candidato` `sin_atribuir` `AMB-RANGO-DECRECIENTE`; **sin** `numero_escrito`, `base`, `rango` ni `descartado`; ya no `etiqueta-con-cifra` ni promoción del primer extremo |
| 5 | `Zorvak [#1-2008]` | sin cambio (num `1` + `anio` `P1-PAR`) |
| 6 | `Zorvak [#1-5] [CRG]` · `Zorvak [ABC #1-5 USA] (2008)` | `rango` `1-5` (+ `anio` `P1-PAR` en el segundo) |
| 7 | `Zorvak #3 [ABC #1-5]` | num `3` (`D3-ALMOHADILLA`) + `rango` `1-5` (como `( )`); ya no `almohadilla-adicional` + `etiqueta-con-cifra` |
| 7b | `Zorvak #3 [#5-1]` | num `3` + dos `AMB-RANGO-DECRECIENTE` (Enmienda P); el `3` no se ve afectado |
| 8 | `Zorvak [CRG 5]` · `[ABC #12]` | **sin cambio**: `5` `etiqueta-con-cifra`; num `12` (una etiqueta con cifra no es número; un `#N` suelto dentro de `[ ]` sigue siendo número) |

#### 3.1.2 Alcance del espejo — **D-A2-1 = A (decidido por el PO, 2026-12-18)**

El encargo pide «mismo tratamiento entre `[ ]` que entre `( )`». Hay un conflicto con una decisión ya fijada: **C-A1-47** (aprobada, enmienda N) manda que `[164 - 169]`
**mantenga** la protección (`etiqueta-con-cifra`), mientras que `(164 - 169)` da `rango`. Se exponen las dos posturas:

| Opción | Qué hace | A favor | En contra |
|---|---|---|---|
| **A (APROBADA)** | Espejo **solo** para rangos **marcados con `#`** dentro de `[ ]`. `[164 - 169]` y `[ABC 1-5]` (sin `#`) mantienen la protección. | No toca C-A1-47 ni una decisión aprobada; los 4 archivos medidos son de la forma `[… #a-a …]` (extremos iguales: con la Enmienda P quedan como ambigüedad, no como rango); un rango sin `#` entre corchetes es más probable que sea una etiqueta («[ABC 1-5]» como numeración de la etiqueta del grupo). | Deja una asimetría `( )`/`[ ]` para el rango **sin** `#`. |
| **B** | Espejo **total**: cualquier rango en `[ ]` igual que en `( )`. Cambia C-A1-47 y `[ABC 1-5]`. | Simetría completa; una sola regla. | Revierte una decisión aprobada; riesgo de convertir etiquetas numeradas en rangos; exige enmendar la suite de 7a.1 (revisión aparte). |

**El PO eligió la opción A.** El espejo `[ ]` ↔ `( )` se limita a rangos explícitos con `#`; **C-A1-47 se mantiene** (`[164 - 169]` sigue siendo etiqueta). La opción B queda descartada y fuera de alcance.

#### 3.1.3 Qué no cambia

`[CRG]`, `[CRG 5]`, `[ABC #12]`, `[164 - 169]`, `[ABC 1-5]` (opción A), `[v2]`, años entre corchetes; el tratamiento entre `( )` de rangos **crecientes**, de rangos sin `#` (`(5-1)`, `(164 - 169)`) y de `(CRG 5)`; `parse_comic_filename`.

#### 3.1.4 Enmienda P — rangos invertidos e iguales marcados con `#` (decidida por el PO)

**Alcance.** Un rango explícito marcado con `#` **dentro de un grupo `[ ]` o `( )`** cuyo segundo extremo es **menor o igual** que el primero (`[#5-1]`, `(#5-1)`, `[#1-1]`, `(#1-1)`, con `-`/`–`/`al`, con o sin espacios, y con etiqueta delante: `[ABC #5-1 USA]`).

**Resultado deseado (D).** Se **conserva como ambigüedad**; no se promueve ningún extremo:

- dos expresiones `candidato`, `sin_atribuir`, regla `AMB-RANGO-DECRECIENTE` (la misma de la enmienda N; se reutiliza, sin regla nueva), una por extremo, con literal y posición exactos;
- `detalle.orden` = `"decreciente"` (`5-1`) o `"igual"` (`1-1`), más las claves `posicion`, `par` y `lecturas` de §3.2.4 (para este caso `lecturas` = `["rango_invertido","numero_y_secundaria"]` si decreciente y `["rango_degenerado","numero_y_secundaria"]` si igual: **posibles sin elegir**);
- **sin** `numero_escrito`, `base`, `rango`, `numeraciones_secundarias` ni `descartado` para esos extremos; el resto de lo observado (otro `#N` fuera del grupo, año, etc.) no cambia.

**Qué cambia respecto de hoy (A).** Entre `( )` hoy `(#5-1)` promueve el `5` a `numero_escrito` (`D3-ALMOHADILLA`) y deja el `1` como `D13-PAR`; entre `[ ]` hoy promueve el `5` y descarta el `1` como `etiqueta-con-cifra`. **Ambos comportamientos son A y se sustituyen** (C-A2-30 prohíbe consolidarlos).

**Qué no cambia.** `(5-1)` y `[5-1]` **sin `#`** (como hoy: dos `D13-PAR` / `etiqueta-con-cifra`, ya sin promoción); `#5-1` **fuera de grupo** (`Zorvak #5-1`: num `5`, `1` `P-TITULO`); rangos crecientes (`D10-RANGO`); `(#1-2008)` (año: `P1-PAR`).

**Efecto sobre 7b.** Recibe las dos cifras con su posición y las dos lecturas posibles; la resolución es suya.

### 3.2 P0-2 — Títulos que terminan en cifra: observar sin perder ninguna lectura

#### 3.2.1 Principio

Para `Zorvak 99 - N` el módulo **no decide** si «99» es parte del título o un extremo. Debe **conservar todas las lecturas del texto** con su procedencia
(regla + `detalle`), de modo que 7b pueda elegir sin volver a mirar el nombre. «Lectura conservada» = existe una expresión (principal, candidata o descartada) con ese literal y esa posición.

#### 3.2.2 Resultado deseado (D)

| # | Entrada | Resultado deseado (D) |
|---|---|---|
| 10 | `Zorvak 99 - 04` · `99 - 01` · `99 - 27` | **como hoy (A = D)**: dos `candidato` `sin_atribuir` `AMB-RANGO-DECRECIENTE` (`99` y la segunda cifra); sin `numero_escrito`, `base` ni `rango`; ambas cifras presentes con literal y posición. Con la opción b aprobada (§3.2.4), sus `detalle` se enriquecen (solo claves añadidas). |
| 11 | `Zorvak 99 - 99` | **como hoy (A = D)**: `99`@7 `descartado` `cifra-en-titulo` (lectura «título») + `99`@12 `numero_escrito` `D3-SUELTO` (lectura «número»); **ninguna se pierde**. |
| 12 | `Zorvak 99 - 100` | **como hoy (A = D)**: un `rango` `99 - 100` (`D10-RANGO`, `inicio` `99`, `fin` `100`); sin `numero_escrito`. La lectura «título `Zorvak 99` + número 100» **queda derivable** de `rango.detalle` (`inicio`/`fin`) y de la posición; 7b la elige (no se emite expresión extra). |
| 13 | `Zorvak 99-01` (pegado) | **como hoy (A = D)**: num `01` (`D3-SUELTO`); `99` `descartado` `cifra-en-titulo`. Sin espacios no hay ambigüedad de rango (C-A1-44 solo cubre la asimetría con espacio). |
| 14 | `… (2008)` · `… [CRG]` tras cualquiera de 10–12 | las expresiones de 10–12 **idénticas** y, si hay paréntesis de año, `anio` `P1-PAR` (propiedad aditiva, sufijo de grupo no cambia lo ya observado) |

**Nota sobre 10–12.** Los tres casos ya cumplen «no perder ninguna lectura»; 7a.2 los **fija con pruebas de regresión** para que una futura mejora (p. ej. una heurística de 7b
mal ubicada en 7a) no los degrade, y distingue en cada prueba qué es **A** y qué es **D**.

#### 3.2.3 Invariante de no pérdida (C-A2-19)

Para cualquier nombre de las tablas 10–14, el conjunto de **literales con posición** de las cifras del nombre original ⊆ conjunto de literales con posición de `observar_numeracion(nombre).expresiones`
(salvo extensión y separadores). Es la propiedad que 7b necesita y la que la prueba comprueba.

#### 3.2.4 Revisión de la Enmienda N — **D-A2-2 = b (decidido por el PO, 2026-12-18)**

**Hallazgo.** La enmienda N cumple su objetivo (no promover un extremo), pero deja al consumidor (hoy, la medición) sin `numero_escrito` en el patrón `Zorvak 99 - 01 … 27`
(27 archivos vinculados de una carpeta real; **dato agregado del requirente, no reproducido aquí**). La información **no se pierde** (están las dos cifras) pero tampoco está
**anotada qué papel podría tener cada una**: 7b tendría que reconstruirlo mirando el texto.

**Matización observable propuesta (sin heurística de carpeta):**

| Opción | Cambio | Efecto |
|---|---|---|
| **a** | Ninguno: la enmienda N queda como está. | 7b lee los dos candidatos y reconstruye. |
| **b (APROBADA)** | **Añadir claves al `detalle`** de las dos expresiones `AMB-RANGO-DECRECIENTE` existentes: `posicion` (`"primera"` / `"segunda"`), `par` (literal de la otra cifra) y `lecturas` (lista cerrada `["rango_invertido","titulo_y_numero"]`, **posibles sin elegir**, como el `posibles` de «Tomo»). Sin expresiones nuevas, sin cambio de `funcion_candidata`, `estado`, `regla` ni de las pruebas de 7a/7a.1 (C-A1-45 sigue afirmando lo mismo). | 7b recibe la procedencia ya anotada; cero efecto en `numero_escrito`. |
| **c** | Promover la segunda cifra a `numero_escrito` en `hipotesis`. | **Rechazada por el PO**: contradice R4 y N, reintroduce lo que N quitó y mezcla observación con resolución (es 7b). **No se promueve la segunda cifra.** |

Con la **b** aprobada, C-A2-17 y C-A2-18 **se mantienen**; función, estado y regla de las dos expresiones no cambian. Las mismas claves se añaden a las expresiones de la Enmienda P (§3.1.4) con sus propias listas de `lecturas`.

## 4. Pruebas metamórficas

| Id | Prueba | Propiedad |
|---|---|---|
| M-A2-1 | `test_a2_metamorfica_parentesis_y_corchetes` | Sustituir `( )` por `[ ]` en un grupo que contiene un rango marcado con `#` (`ABC #1-5 USA`, `#1 al 5`, `#12 - 14`, `#1-5`) **no cambia** la clasificación `(funcion, estado, regla, base_inicio, base_fin, separador)` de ningún extremo ni del rango. **Incluye los rangos invertidos e iguales** (`#5-1`, `#1-1`, `ABC #5-1 USA`): `(funcion, estado, regla, orden, posicion, par, lecturas)` idéntica entre `( )` y `[ ]` (Enmienda P). |
| M-A2-2 | `test_a2_metamorfica_etiqueta_y_mayusculas` | Cambiar el contenido de la etiqueta (`ABC`, `CRG`, `Quendel`) o poner `AL`/`Al` no cambia la clasificación del rango; `[CRG 5]` y `[ABC #12]` no cambian. |
| M-A2-3 | `test_a2_metamorfica_titulo_con_cifra_final_y_sufijo_de_grupo` | Para las entradas 10–12: añadir ` [CRG]` o ` (CRG)` no cambia lo ya observado; cambiar `Zorvak` por `Quendel`/`Tavira` no cambia la clasificación (la cifra del título es lo único que varía por cifra, no por nombre). |
| M-A2-4 | `test_a2_metamorfica_guion_bajo_y_extension` | `_` ≡ espacio y `.cbz`/`.cbr`/`.pdf` no cambian la clasificación en 3.1 y 3.2. |

## 5. Impacto sobre corpus, snapshot y suites existentes

| Elemento | Efecto | Por qué |
|---|---|---|
| `tests/test_numeracion_observada.py` (7a) | **Ninguno; sin editar** (C-A2-26, guarda por hash como C-A1-32) | Ninguna prueba de 7a afirma el trato de rangos entre corchetes, de `99 - N` ni de un rango `#` invertido/igual entre paréntesis (búsqueda de `#5-1`, `#1-1` en la suite: sin coincidencias; los usos de `numeraciones_secundarias` son `#03 (99)` y similares, que no cambian). Se **reconfirma en la fase roja**. |
| `tests/test_numeracion_reconocimiento_a1.py` (7a.1) | **Ninguno (opción A aprobada); sin editar** (C-A2-27). C-A1-47 se conserva. | C-A1-45 sigue verde con la opción b (solo se añaden claves al `detalle`). La Enmienda P no toca ningún C-A1 (se reconfirma en la fase roja; si alguno la contradijera, se enmienda la spec **antes**). |
| `tests/corpus/numeracion-instantanea-a1.json` y C-A1-38 | **Salida idéntica sobre los 41 nombres** (C-A2-28) | Búsqueda por patrón sobre `parser-instantanea-int7a.json` y `parser-v1.json`: **0 nombres** con rango entre `[ ]`, con rango `#` invertido/igual en grupo ni con ` - ` entre cifras. |
| Los 9 xfail estrictos de `parser-v1.json` | Intactos; ninguno nuevo (C-A2-29) | No se toca el parser. |
| `parse_comic_filename` | Byte a byte igual (C-A2-25) | Fuera de alcance. |

**Riesgo medible** (se mide aparte, otra historia, con autorización del PO): altas de `rango` por regla, bajas de `numero_escrito` fuera de lo listado; criterios de paso prefijados en §7.

## 6. Tabla criterio → prueba (`tests/test_numeracion_reconocimiento_a2.py`)

| Id | Prueba | Qué comprueba | §|
|---|---|---|---|
| C-A2-01 | `test_a2_rango_entre_corchetes_es_rango` | `[ABC #1-5 USA]`, `[#1-5]`: un `rango` `D10-RANGO` `observacion`, `base_inicio` 1, `base_fin` 5 | 3.1 |
| C-A2-02 | `test_a2_rango_entre_corchetes_con_al_y_espacios` | `[#1 al 5]`, `[#12 - 14]`, `[#1 - 5 USA]`: `separador` `al`/`-` | 3.1 |
| C-A2-03 | `test_a2_rango_entre_corchetes_ningun_extremo_es_numero` | sin `numero_escrito`/`base`; sin `descartado` en 1 ni 5 (R4) | 3.1 |
| C-A2-04 | `test_a2_rango_entre_corchetes_conserva_literal_y_posicion` | literal `1-5`, `inicio`/`fin` exactos sobre el nombre | 3.1 |
| C-A2-05 | `test_a2_corchetes_invertidos_o_iguales_son_ambiguos` | `[#5-1]`, `[#1-1]`, `[ABC #5-1 USA]` → dos `AMB-RANGO-DECRECIENTE` `sin_atribuir`; sin num, `base`, `rango` ni `descartado`; `orden` `decreciente`/`igual` | 3.1.4 |
| C-A2-06 | `test_a2_corchetes_con_anio_sigue_igual` | `[#1-2008]` → num `1` + `anio` `P1-PAR` (regresión **A = D**) | 3.1 |
| C-A2-07 | `test_a2_corchetes_con_otros_grupos` | `[#1-5] [CRG]`, `[ABC #1-5 USA] (2008)` → rango (+ `anio`) | 3.1 |
| C-A2-08 | `test_a2_numero_principal_y_rango_entre_corchetes` | `Zorvak #3 [ABC #1-5]` → num `3` + rango; sin `almohadilla-adicional` | 3.1 |
| C-A2-09 | `test_a2_etiqueta_con_cifra_sigue_sin_ser_numero` | `[CRG 5]` → `etiqueta-con-cifra`; `[ABC #12]` → num `12` | 3.1 |
| C-A2-10 | `test_a2_corchetes_sin_almohadilla_mantienen_la_proteccion` | `[164 - 169]`, `[ABC 1-5]` → `etiqueta-con-cifra` (opción A; coincide con C-A1-47) | 3.1.2 |
| C-A2-11 | `test_a2_parentesis_no_cambia` | `(ABC #1-5 USA)`, `(#1-5)`, `(164 - 169)`, `(5-1)`, `(CRG 5)`, `(#1-2008)` idénticos a hoy (**A = D**) | 3.1.3 |
| C-A2-12 | `test_a2_titulo_con_cifra_final_decreciente_conserva_las_dos_lecturas` | `99 - 04`, `99 - 01`, `99 - 27` → dos `AMB-RANGO-DECRECIENTE`, sin num ni rango, ambas cifras con posición | 3.2 |
| C-A2-13 | `test_a2_titulo_con_cifra_final_extremos_iguales` | `99 - 99` → `99`@7 `cifra-en-titulo` + `99`@12 num `D3-SUELTO` | 3.2 |
| C-A2-14 | `test_a2_titulo_con_cifra_final_rango_creciente` | `99 - 100` → un `rango` `99`–`100`; `inicio`/`fin` en el detalle | 3.2 |
| C-A2-15 | `test_a2_titulo_con_cifra_final_pegado_no_cambia` | `99-01` → num `01`; `99` descartado (A = D) | 3.2 |
| C-A2-16 | `test_a2_titulo_con_cifra_final_con_grupos_no_cambia_lo_observado` | `(2008)`/`[CRG]` añadidos no alteran 10–12; `anio` `P1-PAR` | 3.2 |
| C-A2-17 | `test_a2_decreciente_detalle_enriquecido` | claves `posicion`, `par`, `lecturas` en las dos expresiones; resto idéntico | 3.2.4 |
| C-A2-18 | `test_a2_decreciente_enriquecido_no_cambia_funcion_estado_regla` | `funcion_candidata`, `estado`, `regla` de C-A1-45 intactos; `numero_escrito` sigue `None` | 3.2.4 |
| C-A2-19 | `test_a2_no_se_pierde_ninguna_lectura` | invariante 3.2.3 sobre 10–14 y sobre los rangos de 3.1 | 3.2.3 |
| C-A2-20 | `test_a2_ningun_extremo_pasa_a_numero_por_si_solo` | R4 en 3.1 y 3.2 (excepto `99 - 99`, que es A = D) | 3.1, 3.2 |
| C-A2-21 | `test_a2_estados_permitidos` | nada nuevo con estado fuera del vocabulario cerrado; `rango` `observacion`, `AMB-*` `sin_atribuir` | 3 |
| C-A2-22 | `test_a2_literales_posiciones_y_json` | `nombre[inicio:fin] == literal`; `a_dict()` serializable a JSON | 3 |
| C-A2-23 | `test_a2_no_atribuye_significado` | ninguna expresión nueva lleva texto de copia/duplicado/equivalencia | 3 |
| C-A2-24 | `test_a2_modulo_sigue_puro` | sin I/O ni imports de BD/red (re-ejecuta C-A1-36) | 5 |
| C-A2-25 | `test_a2_no_cambia_parse_comic_filename` | parser byte a byte igual en los casos de 3.1/3.2 y en las instantáneas | 5 |
| C-A2-26 | `test_a2_suite_de_7a_intacta` | hash de `test_numeracion_observada.py` | 5 |
| C-A2-27 | `test_a2_suite_de_7a1_intacta` | hash de `test_numeracion_reconocimiento_a1.py` (opción A) | 5 |
| C-A2-28 | `test_a2_instantanea_de_41_nombres_identica` | salida sobre los 41 nombres idéntica a `numeracion-instantanea-a1.json` | 5 |
| C-A2-29 | `test_a2_no_se_anaden_xfail_y_los_nueve_siguen_estrictos` | como C-A1-37 | 5 |
| C-A2-30 | `test_a2_comportamiento_actual_conocido_no_se_consolida` | ninguna prueba afirma un resultado **A** que la spec manda cambiar (`[#1-5]` num `1`; `[ABC #1-5 USA]` `5` descartado; `[#5-1]` `1` descartado `etiqueta-con-cifra`; `(#5-1)` num `5` + `D13-PAR`; `#3 [ABC #1-5]` `almohadilla-adicional`) | 2 |
| C-A2-31 | `test_a2_rendimiento_no_degrada` | presupuesto de §8 (marcada por tamaño de lote, no por reloj absoluto) | 8 |
| C-A2-32 | `test_a2_parentesis_invertidos_o_iguales_son_ambiguos` | `(#5-1)`, `(#1-1)`, `(ABC #5-1 USA)` → igual que C-A2-05 (Enmienda P también en `( )`); **sustituye A** (num `5` + `D13-PAR`) | 3.1.4 |
| C-A2-33 | `test_a2_invertidos_o_iguales_no_promueven_ningun_extremo` | R4 en la Enmienda P: ningún extremo es `numero_escrito`/`base`; un `#N` aparte sí (`Zorvak #3 (#5-1)` → num `3`) | 3.1.4 |
| C-A2-34 | `test_a2_invertidos_o_iguales_con_claves_de_detalle` | `posicion` (`primera`/`segunda`), `par`, `lecturas` (listas cerradas de §3.1.4) en las dos expresiones | 3.1.4 |
| C-A2-35 | `test_a2_invertidos_o_iguales_sin_hash_o_fuera_de_grupo_no_cambian` | `(5-1)`, `[5-1]`, `Zorvak #5-1`, `(#1-2008)` idénticos a hoy (**A = D**) | 3.1.4 |
| C-A2-36 | `test_a2_metamorfica_parentesis_corchetes_invertidos_e_iguales` | M-A2-1 sobre `#5-1`, `#1-1`, `ABC #5-1 USA`: clasificación idéntica entre `( )` y `[ ]` | 4 |
| M-A2-1…4 | pruebas de §4 | metamórficas | 4 |

**Trazabilidad con C-A1.**

| C-A2 | C-A1 / 7a | Relación |
|---|---|---|
| C-A2-01…09 | C-A1-01, 03, 44 | **Reutiliza** el reconocimiento de rango (`D10-RANGO`, `separador`) y lo extiende al grupo `[ ]`. |
| C-A2-10 | **C-A1-47** | **Conserva** (opción A aprobada). |
| C-A2-12, 17, 18 | **C-A1-45** | **Extiende** sin contradecir (solo claves añadidas al `detalle`). |
| C-A2-05, 32…36 | C-A1-45, 47 | **Reutilizan** `AMB-RANGO-DECRECIENTE` (Enmienda P); **C-A1-47 no se toca** (sin `#`). |
| C-A2-13…15 | C-A1-04, 44 | **Regresión** de formas ya fijadas. |
| C-A2-19, 20 | C-A1-02, 35 | Misma propiedad R4 y no atribución. |
| C-A2-24…29 | C-A1-31, 32, 36, 37, 38 | **Reutiliza** las guardas globales. |
| C-A2-30 | C-A1-49 | Misma guarda A/D. |

## 7. Criterios de paso para la futura comparación antes/después (sin ejecutarla)

Misma mecánica que 7a.1 §6 (huella de población por ids de BD, tuplas `(funcion, estado, regla)`, solo agregados, resultados en bruto **fuera del repo**). Prefijados:
(i) **altas** de `D10-RANGO` solo en nombres con rango creciente marcado con `#` dentro de `[ ]`; (ii) **bajas** de `numero_escrito` (`D3-ALMOHADILLA`) solo en esos nombres y en los de rango `#` invertido/igual en grupo (Enmienda P; ahí hay altas de `AMB-RANGO-DECRECIENTE`); (iii) **cero cambios** en nombres con ` - ` entre cifras (3.2);
(iv) `parse_comic_filename` byte a byte igual. **No se ejecuta aquí** (requiere autorización independiente del PO, después de las pruebas en verde).

## 8. Presupuesto de rendimiento (provisional)

- **Coste algorítmico:** sin regex nueva con cuantificadores anidados; el cambio quita una condición de exclusión en `rangos()` y reordena un reclamo de tramo: **O(longitud del nombre)**, como hoy.
- **Medida:** lote sintético de 1 000 nombres (los de §3 repetidos) frente a la misma ejecución antes del cambio, en la misma máquina de pruebas: la regresión debe ser **≤ 10 %** del tiempo medio
  de `observar_numeracion` (umbral provisional, como los de la spec 7a; se ratifica con la primera medición). La prueba C-A2-31 solo falla ante una degradación estructural (≥ 3× en un lote de 10× tamaño, no por ruido del reloj).
- **Sin medición en la Pi** en esta historia.

## 9. Qué queda fuera

- Resolver título frente a rango (`Zorvak 99` + `04` / rango 99–4) y cualquier uso de carpeta, nombre de serie o vecinos: **BL-INT7b**.
- Cambiar el parser, el matcher, el importer, los vínculos o la interfaz.
- Rangos **sin `#`** entre corchetes (opción B de D-A2-1, **descartada por el PO**).
- Rangos `#` invertidos o iguales **fuera de un grupo** (`Zorvak #5-1`) y sin `#` (`(5-1)`): quedan como hoy.
- `[#1-5 #7]` y otras combinaciones con varias almohadillas dentro de `[ ]` (no medidas; quedan como están).
- Mediciones sobre la biblioteca real o la Pi.

## 10. Decisiones del PO (resueltas) y puntos de diseño a confirmar

| Id | Decisión | Resultado |
|---|---|---|
| **D-A2-1** | Alcance del espejo `[ ]`↔`( )` | **A (PO, 2026-12-18)**: solo rangos explícitos con `#`; C-A1-47 se mantiene |
| **D-A2-2** | Matización de la enmienda N | **b (PO, 2026-12-18)**: claves `posicion`, `par`, `lecturas` en el `detalle`; función, estado y regla intactos; c rechazada |
| **Enmienda P** | Rangos invertidos (`[#5-1]`) e iguales (`[#1-1]`) | **PO, 2026-12-18**: expresiones ambiguas sin promover ningún extremo; también entre paréntesis |

**Puntos de diseño no decididos por el PO** (la spec adopta lo más pequeño; la revisión puede ajustarlos): (1) la Enmienda P **reutiliza** `AMB-RANGO-DECRECIENTE` con `detalle.orden` `"igual"` para `1-1` (nombre ligeramente impreciso; alternativa: regla nueva `AMB-RANGO-IGUAL`); (2) los valores de `lecturas` de §3.1.4 son una lista cerrada propuesta.

## 11. Definición de hecho (de la implementación futura)

C-A2-01…36 y M-A2-1…4 en verde (D-A2-1 = A, D-A2-2 = b, Enmienda P); rojo previo acreditado en la PR; suites de 7a y 7a.1 **sin editar**; instantánea de 41 nombres idéntica;
`parser-v1.sha256` sin cambios; los 9 xfail intactos; presupuesto de §8 cumplido; `docs/BACKLOG.md` con la nota «cómo se cerró» (CLAUDE.md §9); esta spec actualizada **antes** de cualquier divergencia de código.

## Apéndice A — Cómo se reprodujo §2

```bash
PYTHONPATH=src python3 - <<'EOF'
from zascarr.core.numeracion import observar_numeracion
from zascarr.utils.naming import parse_comic_filename
for n in ("Zorvak [ABC #1-5 USA].cbz", "Zorvak (ABC #1-5 USA).cbz", "Zorvak [#5-1].cbz", "Zorvak #3 [ABC #1-5].cbz",
          "Zorvak 99 - 04.cbz", "Zorvak 99 - 99.cbz", "Zorvak 99 - 100.cbz", "Zorvak 99-01.cbz"):
    o, p = observar_numeracion(n), parse_comic_filename(n)
    print(n, p.issue_number, [(e.literal, e.funcion_candidata, e.estado, e.regla) for e in o.expresiones])
EOF
```

Sobre `ac7e1a2f`, sin red ni disco. Los datos reales de la medición (27 archivos, 4 archivos con corchetes) son **agregados aportados por la sesión solicitante**; no figuran nombres reales en este repositorio.
