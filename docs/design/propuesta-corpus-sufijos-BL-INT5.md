# Propuesta BL-INT5 — Casos sintéticos de sufijos y numeraciones de orden de lectura

> **Estado: PROPUESTA, solo documental.** No cambia ninguna regla del parser, no toca `tests/corpus/` ni
> `tests/_corpus_parser.py`, no añade migraciones. Cada caso es **100 % sintético**: nombres inventados con las palabras
> ficticias del corpus (`Zorvak`, `Quendel`, `Tavira`…), sin ninguna serie, archivo ni ruta reales. Los ids `S-xx` son
> **provisionales** (no son `C-nnn`; el corpus ejecutable los asignaría al incorporarlos, §6).
>
> Relacionado: [especificación del corpus](especificacion-corpus-regresion-parser.md) (esquema §3.2, estados §3.3,
> vocabulario §3.4) y [BL-PARC0A](especificacion-BL-PARC0A.md) (medición 0A: «base numérica» = el entero de un `N` o
> `N_sufijo`, §1.4; marco de muestreo para 0B, §2.6).

## 1. Por qué

La medición 0A/0B (solo lectura, 2026-12-14) mostró que **una letra tras el número cumple funciones distintas** y que
ninguna se deduce del nombre: avance promocional, historia complementaria, anual intercalado, especial de evento, entrega
dividida, variante editorial legítima, recopilación confeccionada por aficionados, y prefijos que son **posición de lectura
personal** y no numeración editorial. Decisión del PO: el parser debe **conservar dimensiones independientes** sin atribuir
significado al sufijo. Hoy el corpus solo tiene `sufijo-b` (C-006, C-007, C-029, C-030) y `prefijo-anio-posicion` (C-003,
C-008), que no cubren estas familias.

## 2. Dimensiones y vocabulario

Cada caso se descompone en estas dimensiones. Las que el parser **ya** expone van en `parseo` (§3.2 de la especificación del
corpus); las demás son **dimensiones nuevas propuestas**, hoy sin campo en el esquema (véase §6).

| Dimensión | Qué es | ¿Existe hoy? |
|---|---|---|
| **posición de lectura** | Número que el aficionado antepone para ordenar su lectura («51 …»); no es editorial | No (hoy cae en `titulo` o en `numero`) |
| **serie** | Título de la serie, sin prefijo, sin sufijo ni palabra de tipo | Sí (`titulo`) |
| **número escrito** | Texto literal tal como figura tras `#`/espacio, sin normalizar | Parcial (`numero` normaliza ceros) |
| **base** | El entero del número escrito (`12` de `12A`) | No (solo lo calcula 0A, §1.4) |
| **sufijo** | Letras/cola pegadas a la base, **conservadas literalmente** | No (va dentro de `numero`) |
| **tipo de publicación sugerido** | Pista (`anual`, `especial`, `avance`…) a partir de palabras del nombre; **solo sugerencia** | No |
| **número propio** | Numeración propia de un especial/anual («Anual 2», «Evento 3») distinta de la de la serie | No (hoy `Anual 2` se toma como número de la serie) |
| **volumen** | `Vol N` | Sí (`volumen`) |
| **entrega** | «1 de 2» (`total`) | Sí (`total`) |

**«Sin atribuir»** significa: el parser anota el sufijo y, si procede, el tipo **sugerido**, pero **no** decide qué función
cumple, no lo funde con otra entrega ni lo descarta. La decisión es de la persona.

**Estados** (columna «Estado»):

- **determinista** — la descomposición se puede afirmar sin humano: solo depende de la forma del nombre (qué es base, qué
  es sufijo, qué se conserva). Candidato a `tipo: correcto` o `defecto`.
- **pendiente 0B** — qué *significa* el sufijo (o si dos archivos son la misma entrega) depende de la clasificación humana
  de 0B. **No se fija**; sería `sin_acreditar` (§3.3 del corpus: solo `actual_conocido`, sin `correcto`).

«Hoy» es lo que `parse_comic_filename` devuelve en `main` (sondeado el 2026-12-14); sirve para marcar defectos, no es la
expectativa.

## 3. Casos por familia

Convención: `—` = dimensión no presente en el nombre; **∅** = «sin atribuir» (el nombre la sugiere pero no se afirma).

### 3.1 Avances promocionales

| Id | Nombre inventado | posición | serie | núm. escrito | base | sufijo | tipo sugerido | núm. propio | vol. | Sin atribuir | Estado | Hoy |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S-01 | `Zorvak Quendel #12A.cbz` | — | Zorvak Quendel | 12A | 12 | A | — | — | — | función de «A» (¿avance? ¿variante?) | determinista (forma) | `numero=12A` ✓ |
| S-02 | `Zorvak Quendel #12 Avance.cbz` | — | Zorvak Quendel | 12 | 12 | — | avance | — | — | si es entrega aparte o anexo del 12 | pendiente 0B | `numero=12`, palabra descartada |
| S-03 | `Zorvak Quendel #0.cbz` | — | Zorvak Quendel | 0 | 0 | — | — | — | — | si «0» es avance o ejemplar de prueba | pendiente 0B | `numero=0` |

### 3.2 Historias complementarias

| Id | Nombre | posición | serie | núm. escrito | base | sufijo | tipo sugerido | núm. propio | vol. | Sin atribuir | Estado | Hoy |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S-04 | `Zorvak Quendel #12B.cbz` | — | Zorvak Quendel | 12B | 12 | B | — | — | — | que «B» sea historia complementaria | pendiente 0B (el sufijo; la forma es determinista) | `12B` ✓ |
| S-05 | `Zorvak Quendel #12B Tavira.cbz` | — | Zorvak Quendel | 12B | 12 | B | — | — | — | «Tavira» como subtítulo o historia | pendiente 0B | `12B`; cola descartada |
| S-06 | `Zorvak Quendel #12.5.cbz` | — | Zorvak Quendel | 12.5 | 12 | .5 | — | — | — | si es intermedio, extra o decimal editorial | pendiente 0B | `12.5` ✓ |

### 3.3 Anuales intercalados

| Id | Nombre | posición | serie | núm. escrito | base | sufijo | tipo sugerido | núm. propio | vol. | Sin atribuir | Estado | Hoy |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S-07 | `Zorvak Quendel Anual 2.cbz` | — | Zorvak Quendel | — | — | — | anual | 2 | — | si el anual es serie aparte o parte de la principal | determinista (que «2» es **número propio**, no de la serie); la relación con la serie, pendiente 0B | `serie=Zorvak Quendel Anual`, `numero=2` ✗ (mezcla) |
| S-08 | `Zorvak Quendel #12 Anual 1.cbz` | — | Zorvak Quendel | 12 | 12 | — | anual | 1 | — | que el anual vaya intercalado tras el 12 | determinista (separar 12 y «Anual 1») | `serie='Zorvak Quendel #12 Anual'`, `numero=1` ✗ |
| S-09 | `Zorvak Quendel #12B Anual 2.cbz` | — | Zorvak Quendel | 12B | 12 | B | anual | 2 | — | si «B» y «Anual 2» se refieren a lo mismo | pendiente 0B | `serie` absorbe `#12B Anual` ✗ |
| S-10 | `Zorvak Quendel Anual #3.cbz` | — | Zorvak Quendel | — | — | — | anual | 3 | — | idem S-07 | determinista | `serie=… Anual`, `numero=3` |

### 3.4 Especiales de eventos

| Id | Nombre | posición | serie | núm. escrito | base | sufijo | tipo sugerido | núm. propio | vol. | Sin atribuir | Estado | Hoy |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S-11 | `Zorvak Quendel #12 - Especial Olmeque 2.cbz` | — | Zorvak Quendel | 12 | 12 | — | especial | 2 («Olmeque 2») | — | a qué serie pertenece el evento | número propio determinista; pertenencia pendiente 0B | `numero=12`, resto descartado |
| S-12 | `Olmeque Especial 3 de 5.cbz` | — | Olmeque | — | — | — | especial | 3 | — | si las 5 partes cruzan series | pendiente 0B | `serie=Olmeque`, `numero=''`, `total=5` (pierde «3») |
| S-13 | `Zorvak Quendel #12 Especial.cbz` | — | Zorvak Quendel | 12 | 12 | — | especial | — | — | si «Especial» es entrega aparte | pendiente 0B | `numero=12` |

### 3.5 Entregas divididas

| Id | Nombre | posición | serie | núm. escrito | base | sufijo | tipo sugerido | núm. propio | vol. | Entrega | Sin atribuir | Estado | Hoy |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S-14 | `Zorvak Quendel #12 (1 de 2).cbz` | — | Zorvak Quendel | 12 | 12 | — | — | — | — | 1/2 | si es mitad del 12 o recopilación | determinista (`total=2`) | `numero=12`, `total=2` ✓ |
| S-15 | `Zorvak Quendel #12a (1 de 2).cbz` | — | Zorvak Quendel | 12a | 12 | a | — | — | — | 1/2 | si «a» y «1 de 2» son la misma división | pendiente 0B | `12a`, `total=2` |
| S-16 | `Zorvak Quendel #12 Parte 2.cbz` | — | Zorvak Quendel | 12 | 12 | — | — | — | — | parte 2 | número de parte vs. entrega | determinista (conservar «Parte 2» como entrega) · hoy se pierde | `numero=12`, parte descartada ✗ |

### 3.6 Variantes editoriales legítimas (numeración oficial con letra)

| Id | Nombre | posición | serie | núm. escrito | base | sufijo | tipo sugerido | núm. propio | vol. | Sin atribuir | Estado | Hoy |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S-17 | `Zorvak Quendel #1A.cbz` y `Zorvak Quendel #1B.cbz` | — | Zorvak Quendel | 1A / 1B | 1 | A / B | — | — | — | si son portadas, ediciones o partes (**no** se funden ni se ordenan por significado) | determinista (dos números escritos distintos, misma base) | `1A`, `1B` ✓ |
| S-18 | `Zorvak Quendel Vol 2 #12B.cbz` | — | Zorvak Quendel | 12B | 12 | B | — | — | 2 | — | determinista | `vol=2`, `12B` ✓ |
| S-19 | `Zorvak Quendel #012a.cbz` | — | Zorvak Quendel | 012a | 12 | a | — | — | — | — | determinista (ceros: el escrito se conserva, la base es 12) | `12a` ✓ (normaliza el escrito) |
| S-20 | `Zorvak Quendel #12 Variante B.cbz` | — | Zorvak Quendel | 12 | 12 | — | variante | — | — | si «B» identifica la variante | pendiente 0B | `numero=12`, «B» descartada |

### 3.7 Recopilaciones de aficionados

| Id | Nombre | posición | serie | núm. escrito | base | sufijo | tipo sugerido | núm. propio | vol. | Sin atribuir | Estado | Hoy |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S-21 | `Zorvak Quendel #12-14.cbz` | — | Zorvak Quendel | 12-14 | 12 | -14 (rango) | recopilación | — | — | contenido real (¿12,13,14?) | determinista (es un **rango**, no un número) | `numero=''` (se pierde) ✗ |
| S-22 | `Zorvak Quendel #12 a 14.cbz` | — | Zorvak Quendel | 12 a 14 | 12 | a 14 | recopilación | — | — | idem; la «a» **no** es sufijo de letra | determinista | `numero=''` ✗ |
| S-23 | `Zorvak Quendel #12 [Recopilación Aficionados].cbz` | — | Zorvak Quendel | 12 | 12 | — | recopilación | — | — | si «12» es el primero del tramo o una etiqueta | pendiente 0B | `numero=12`, etiqueta descartada |
| S-24 | `Zorvak Quendel #12-A.cbz` | — | Zorvak Quendel | 12-A | 12 | -A | — | — | — | si el guion es separador o parte del sufijo | pendiente 0B | `numero=12` (pierde «A») ✗ |

### 3.8 Prefijos de orden de lectura (posición personal)

| Id | Nombre | posición | serie | núm. escrito | base | sufijo | tipo sugerido | núm. propio | vol. | Sin atribuir | Estado | Hoy |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S-25 | `051 - Zorvak Quendel #34.cbz` | 051 | Zorvak Quendel | 34 | 34 | — | — | — | — | — | determinista (separador « - » + cifras antes de la serie) | `serie=Zorvak Quendel`, `34`; la posición **se descarta** (no se conserva) |
| S-26 | `51 Zorvak Quendel #34B Anual 2.cbz` | 51 | Zorvak Quendel | 34B | 34 | B | anual | 2 | — | que «B» y «Anual 2» sean lo mismo | posición/serie/escrito: determinista; **sufijo y anual: pendiente 0B** | `serie='Zorvak Quendel #34B Anual'`, `numero=2` ✗ |
| S-27 | `051 Zorvak Quendel #34.cbz` | 051 | Zorvak Quendel | 34 | 34 | — | — | — | — | si «051» es posición o parte del título | pendiente 0B (sin separador no hay forma que lo decida) | `serie='051 Zorvak Quendel'` ✗ |
| S-28 | `51 - Zorvak Quendel 34.cbz` | 51 | Zorvak Quendel | 34 | 34 | — | — | — | — | — | determinista | `serie=Zorvak Quendel`, `34` |

## 4. Contraejemplos: lo que **no** debe interpretarse

Estos nombres llevan una letra o una cifra que **no** es sufijo de número. Un cambio de regla que los toque es una regresión
(`tipo: negativo`, `nota: negativo-habitual`).

| Id | Nombre | Qué NO debe ocurrir | Qué sí |
|---|---|---|---|
| N-01 | `Zorvak Quendel A Tavira #07.cbz` | Leer «A» como sufijo de una base | «A» es palabra del título: `serie=Zorvak Quendel A Tavira`, `numero=7` |
| N-02 | `Zorvak Quendel 3D #07.cbz` | Leer «3D» como número 3 con sufijo D | cifra+letra dentro del título; `numero=7` |
| N-03 | `Zorvak Quendel 2099 #12.cbz` | Leer 2099 como número o año de publicación | parte del título (caso hermano de C-002) |
| N-04 | `Zorvak Quendel #12 a 14.cbz` | Leer «a» como sufijo («12a») | «a» es preposición de un rango (S-22) |
| N-05 | `Zorvak Quendel 12 A.cbz` | Fundir «12 A» con «12A» | hoy `numero=12` y se pierde «A» (C-007 ya lo marca como defecto); ninguna regla nueva puede dar por **igual** `12 A` y `12A` sin acreditación |
| N-06 | `Zorvak Quendel #12ab.cbz` | Truncar silenciosamente a `12a` | hoy da `12a` (pierde «b»); conservar íntegro o declarar «sin atribuir» |
| N-07 | `Zorvak Quendel Vol 2 #12.cbz` | Tomar el volumen por posición de lectura | `vol=2`, `numero=12` (ya cubierto por C-031) |

## 5. Resumen de estados

| Estado | Casos |
|---|---|
| determinista | S-01, S-07, S-08, S-10, S-14, S-16, S-17, S-18, S-19, S-21, S-22, S-25, S-28 y los contraejemplos N-01…N-07 |
| determinista en parte, el resto pendiente 0B | S-11, S-26 |
| pendiente 0B | S-02…S-06, S-09, S-12, S-13, S-15, S-20, S-23, S-24, S-27 |

Regla de uso: lo pendiente 0B se incorporaría como `sin_acreditar` (solo `actual_conocido`), nunca con `correcto`, hasta
que 0B lo clasifique. Una vez clasificado, se promueve a `correcto`/`defecto` por un cambio **de la especificación** primero
(CLAUDE.md §9, SDD).

## 6. Cómo se incorporaría después al corpus ejecutable (no se hace ahora)

1. **Especificación primero.** Enmendar la especificación del corpus: nuevas familias (`sufijo-aviso`, `sufijo-complementaria`,
   `anual-intercalado`, `especial-evento`, `entrega-dividida`, `variante-editorial`, `recopilacion-aficionados`,
   `posicion-de-lectura`), con revisión del PO.
2. **Esquema.** Añadir a `CAPAS["parseo"]` los campos nuevos (`posicion`, `base`, `sufijo`, `tipo_sugerido`, `numero_propio`);
   hoy `validar_caso` rechaza cualquier campo fuera de `titulo/subtitulo/numero/volumen/anio/total`. Sin ellos, solo se pueden
   afirmar `titulo`, `numero`, `volumen` y `total`.
3. **Vocabulario** (`vocabulario-v1.json`, §3.4): las palabras `Anual`, `Avance`, `Especial`, `Parte`, `Recopilación`, `Variante`
   no están en `estructurales` y la prueba estática las rechazaría; se añadirían (revisables en el diff) junto con nuevas
   `notas` (p. ej. `sufijo-conservado`, `anual-no-es-serie`, `posicion-descartada`). Hay que mantener ≤ 6 palabras ajenas y
   nombres ≤ 120 caracteres.
4. **Casos.** Los deterministas entran como `defecto` (los que hoy fallan: S-07, S-08, S-16, S-21, S-22, S-25, S-26 parcial,
   S-27) o `correcto`/`negativo` (los que hoy acierta: S-01, S-14, S-17…S-19, S-28, N-01…N-03, N-07); los pendientes 0B como
   `sin_acreditar`. `procedencia: sintetico`. Cualquier caso derivado de una observación real se redacta aparte con
   `real-anonimizado` conservando la forma, nunca copiando texto.
5. **Huella.** Regenerar `parser-v1.sha256` en el mismo commit (el corpus está sellado) y ajustar el tope `TOPE_CASOS = 120`
   si el total lo supera (hoy 41 casos + ~35 propuestos).
6. **Rojo acreditado** en la PR antes de cualquier regla (§9 de CLAUDE.md).

### Reglas del parser que harían falta (solo enumeradas, no se proponen aquí en detalle)

- **R1.** Separar *base* y *sufijo* del número escrito conservando el literal (hoy `numero` normaliza ceros y `12ab` → `12a`).
- **R2.** No descartar el sufijo cuando va tras espacio o guion (`12 A`, `12-A`), sin fundirlo con el pegado.
- **R3.** Reconocer rangos (`12-14`, `12 a 14`) como **rango**, no como «sin número».
- **R4.** Extraer «Anual/Especial/Avance/Variante N» como **tipo sugerido + número propio**, sin mezclarlo con la serie ni con el
  número de la serie (hoy `serie` absorbe `#12 Anual`).
- **R5.** Conservar «Parte N» / «N de M» como entrega aunque el número ya se haya leído.
- **R6.** Extraer un prefijo numérico con separador (` - `) como **posición de lectura** en vez de descartarlo; sin separador no
  se decide (S-27).
- **R7.** No leer una letra suelta ni cifra+letra del título como sufijo (N-01, N-02, N-03).
- **R8.** Cualquier regla que atribuya función al sufijo queda **fuera**: el parser anota, la persona (0B) decide.

Cada regla exigirá su propia historia con SDD + TDD y el rojo de los casos de arriba; ninguna se implementa por esta propuesta.

## 7. Riesgos y límites

- Las filas «Hoy» son sondeos puntuales sobre `main` el 2026-12-14, no pruebas; el corpus ejecutable las comprobaría de verdad.
- «Determinista» se refiere a **la forma** del nombre; no afirma ninguna función editorial del sufijo.
- Los nombres usan solo palabras ficticias del corpus y ninguna serie, editorial, archivo ni ruta reales.
- No cierra ni sustituye ninguna decisión del PO sobre 0B.
