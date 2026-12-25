# Especificación BL-INT7b-2 — Recuperar números que 7a descartó por su forma, con respaldo de la carpeta

> **Estado: decisiones D-1…D-6 aprobadas por el PO (2026-12-22, §9). Implementación experimental autorizada ese mismo día.**
> D-5 cambió el 2026-12-23 (§9.1): **la validación humana es una deuda que bloquea conectar el módulo**. Sin matcher, importador, E4, escrituras ni despliegue.
> **Depende de** BL-INT7b-1 ([PR 1575](https://github.com/juanajok/zascarr/pull/1575), fusionada en `655dd7ee`): las cifras son de `3105f597`.
> **Relacionada:** [`especificacion-BL-INT7b.md`](especificacion-BL-INT7b.md) (vocabulario, invariantes y `RS-*`),
> [`benchmark-INT7b-fase2-semantica.md`](benchmark-INT7b-fase2-semantica.md), [`benchmark-parsers-nombres-BL-INT7.md`](benchmark-parsers-nombres-BL-INT7.md).
> **Datos:** nombres sintéticos (`Zorvak`, `Quendel`, `Tavira`, `Olmeque`); de la biblioteca, solo recuentos.

## 1. Problema y objetivo

En 11 archivos de la muestra, 7a descarta como `cifra-en-titulo` la cifra que un dictamen técnico considera el número. 7b-1 la conserva como
alternativa (clase C2a, motivo `cifra_revisable`) y se abstiene. En la población hay **326** archivos en esa clase.

**Objetivo:** elegir los que tengan una justificación propia, sin ninguna selección injustificada nueva.

**Lo que no se hace:** rehabilitar cualquier cifra descartada porque coincida con el parser vigente. Que el parser y 7a señalen el mismo
fragmento es **una sola evidencia** (§5.0 bis e I-8 de 7b), y la clase C2a la tiene siempre por definición: no distingue un caso de otro.

## 2. Principio: un nombre solo no rescata nada

La evidencia que falta la dan **los demás archivos de la carpeta**. Si muchos hermanos con el mismo título llevan, en el mismo sitio, cifras
distintas y seguidas, ese sitio es el del número. Son fragmentos de otros nombres, luego evidencia independiente.

- `resolver_numeracion` (un nombre) **no cambia**: sigue `indeterminada`.
- `resolver_carpeta` puede dar `preferida`, nunca `unica`. El estado de la lectura sigue siendo hipótesis y E4 la recibiría como `DESCONOCIDA`.
- Solo actúa sobre la clase C2a. Lo que 7b-1 ya resuelve (`unica`, `RS-TIT1`, `RS-COL1`) queda fuera de su alcance por construcción.

Son las primeras reglas del grupo `RS-D*`, reservado en 7b para desempates; I-2 exige que el PO las apruebe.

## 3. Definiciones

| Término | Definición |
|---|---|
| **Cifra** | la que 7a descarta con `cifra-en-titulo` y coincide con el número del parser. Sin sufijo ni decimal. Si el parser da otra, no hay caso |
| **Prefijo** | cifra inicial de ≤ 4 dígitos seguida de `.-`, `-`, `.` o espacio, que 7a deja como `POS-*` |
| **Título** | lo escrito entre el prefijo (o el principio) y el volumen, el marcador o la cifra, normalizado con `_norm` |
| **Ranura** | la primera cifra tras «título» o «título + volumen», sin palabras en medio |
| **Grupo** | archivos de la misma carpeta con igual título y volumen y una cifra en la ranura. Cuentan los de clase C2a y los de clase A (§9, D-2) |
| **Serie correlativa** | la de `RS-TIT1` y `RS-COL1`: ≥ 4 valores distintos y ≥ 3 seguidos; las copias no suman |

## 4. Condiciones comunes

**A favor, todas necesarias:** K1, la cifra ocupa la ranura; K2, el grupo tiene serie correlativa; K3, hay título.

**En contra, basta una para abstenerse:**

| Id | Contradicción | Alcance | Ejemplo sintético |
|---|---|---|---|
| X1 | prefijo y cifra avanzan con diferencia constante en ≥ 3 archivos, sin excepción: son dos numeraciones paralelas | grupo | `39 Zorvak 27`, `40 Zorvak 28`, `41 Zorvak 29` |
| X2 | la cifra va seguida de `USA` o «edición original»: puede numerar otra edición | archivo | `186.- Zorvak v2 154 usa by Quendel` |
| X3 | hay otra cifra suelta detrás, fuera de paréntesis y corchetes | archivo | `Zorvak v2 157 2.0 By Quendel` |
| X4 | la palabra anterior es otro marcador escrito (`Tomo`, `Vol`, `Parte`, `Libro`): su función ya está declarada | archivo | `Zorvak..Tomo.1.-.Quendel` |
| X5 | la cifra lleva sufijo o decimal | archivo | `Zorvak v2 012B` |
| X6 | 7a observa un anual o especial en el nombre | archivo | `187.- Zorvak Especial 02` |
| X7 | hay prefijo y el mismo número aparece con dos prefijos distintos | ese número | `40.- Zorvak 5` y `52.- Zorvak 5` |
| X8 | hay prefijo y la carpeta tiene un solo título con prefijo: no se sabe cuál de las dos cifras es el orden | grupo | solo `01 Zorvak 05`, `02 Zorvak 07`… |
| X9 | la cifra está protegida (año, resolución, páginas, aniversario) | archivo | `Zorvak v2 2001 por Quendel` |

X1 y X8 se miran por separado: una carpeta con varios títulos también puede contener una serie con dos numeraciones paralelas.

## 5. Familias

### 5.1 `RS-D1` — prefijo de lectura seguido del número

- **Formas:** `243- Zorvak v2 216 por Quendel`, `41 - Zorvak 105 por Quendel`.
- **A favor:** el prefijo recorre varios títulos de la carpeta y la cifra solo progresa dentro del suyo.
- **En contra:** X1, X7 y X8 son propias de esta familia.
- **Benchmark:** ninguna referencia separa el prefijo; lo meten en la serie (familia «e» del benchmark semántico). Mylar3 tiene
  `reading_order`, pero solo en arcos. Decisión previa: **construir sobre lo propio**.
- **Resultado:** la cifra es `numero_editorial` (hipótesis); el prefijo sigue como candidato a posición y el volumen, como volumen.

### 5.2 `RS-D2` — volumen explícito seguido de número

- **Forma:** `Zorvak Vol1 04 por Quendel`.
- **A favor:** el volumen es constante en el grupo y ya tiene función propia; la cifra progresa.
- **En contra:** si lo que cambia es el volumen, el grupo se rompe solo (el volumen forma parte de su clave) y no hay serie.
- **Benchmark:** Mylar3 y Kapowarr separan bien volumen explícito y número: **adaptar la idea**, sin copiar código. Se descarta el
  `volumen 1` que Kapowarr supone cuando no está escrito.

### 5.3 `RS-D3` — cifra separada por punto o guion bajo

- **Formas:** `Zorvak.02`, `Zorvak _65 Quendel Olmeque`.
- **A favor:** misma ranura en todo el grupo.
- **En contra:** X4 y X5 (`Zorvak.2.0`). Una versión o un título con cifra no forma serie.
- **Benchmark:** BL-INT7a.1 ya conserva `Zorvak.02` como candidato (`CAND-PUNTO`). La condición 2 de Q-12 (recuperar no es promover) **se
  mantiene**: C7b-58 sigue en verde, porque un nombre solo no cambia.

### 5.4 `RS-D4` — marcador de número deteriorado

- **Forma:** `Zorvak vol1 n║09 por Quendel`.
- **A favor:** `n` aislada y pegada a un signo de una **lista cerrada con causa conocida**: `º` y `°` (sanos), `║` y `░` (esos bytes leídos en
  CP437 o CP850), `Âº` y `Â°` (UTF-8 leído como Latin-1) y `�` (carácter perdido).
- **En contra:** otro signo no vale (`n-09`, `n+09`). Una `n` que forma parte de una palabra tampoco.
- **Límite comprobado:** con `░`, `Âº` y `�` tras un volumen, el parser vigente toma el volumen como número (clase C1). Esos casos **no
  entran**: 7b-2 no corrige al parser. La lista los reconoce solo cuando el parser y la cifra coinciden.
- **Benchmark:** sin precedente anotado en las fichas; no se ha vuelto a leer código ajeno. **Construir**, con la lista cerrada como límite.
- **También exige grupo.** Aunque el marcador sea buena evidencia, está roto: solo no basta.

### 5.5 `RS-D5` — `T` pegada a la cifra (familia añadida)

- **Forma:** `Zorvak - T11 - Quendel (2020)`. Uno de los 11 casos no cabía en las familias del encargo.
- **A favor:** `T` aislada y pegada a 1–3 dígitos, en la misma ranura en todo el grupo.
- **En contra:** `T-1000`, `T1000` o una `T` dentro de una palabra.
- **Resultado:** `principal` con función **`tomo`**, no `numero_editorial`, como hace `RS-COL1`. No acredita si es volumen o recopilatorio.
- **Benchmark:** la enmienda M de 7a ya trata «Tomo N»; se **extiende** esa decisión a la abreviatura.

### 5.6 Especiales y publicaciones independientes: abstención

- **Forma:** `187.- Zorvak Archivos Secretos & Orígenes 02 por Quendel`.
- **Sin regla.** Una serie corta no llega a 4 valores y su cifra puede ser el número propio del especial, no el de la serie madre.
  Conocer que un título es un especial exige un catálogo, no la forma del nombre.
- Si un título así formara serie correlativa, `RS-D1` podría preferir la cifra **como número de ese título escrito**, nunca de la serie madre.
- **Benchmark:** las referencias dan una bandera de anual sin número propio, y ninguna reconoce «Especial» en español.

## 6. Medición del impacto potencial (2026-12-22)

Prototipo desechable, fuera del repositorio, sobre los 6.182 nombres ya guardados. Solo lectura, sin acceso a la Pi ni a los archivos.

| Regla | Archivos que pasarían a `preferida` | Grupos |
|---|---:|---:|
| `RS-D1` con volumen | 64 | 2 |
| `RS-D1` sin volumen | 7 | 6 |
| `RS-D2` | 9 | 1 |
| `RS-D3` | 26 | 3 |
| `RS-D4` | 22 | 1 |
| `RS-D5` | 4 | 1 |
| **Total** | **132 de 326** | **14, en 10 carpetas** |

**Los 194 restantes siguen indeterminados:** 94 no tienen ninguna de estas formas, 38 tienen dos numeraciones paralelas (X1), 33 no forman
serie, 17 llevan sufijo (X5), 7 tienen otro marcador (X4), 3 tienen otra cifra detrás (X3) y 2 dicen `USA` (X2). X6, X7 y X8 no actuaron.

**Efecto en la muestra (dictámenes técnicos, no verdad humana):**

| | 7b-1 | Con 7b-2 | Vigente |
|---|---:|---:|---:|
| Selecciones coincidentes, de 68 | 33 (48,5 %) | **43 (63,2 %)** | 54 (79,4 %) |
| Selecciones discrepantes | 0 | 0 | 13 |
| Alternativas conservadas | 34 | 24 | — |
| Archivos sin número dictaminado que reciben uno | 0 | 0 | 21 |

- **Se recuperan 10 de los 11, no 11:** el especial (§5.6) se queda en abstención. El techo real es 43, no 44.
- **X1 evita un error:** un archivo de la muestra sin número dictaminado cumple la serie correlativa y se elegiría sin ella. Hay 38 iguales.
- **Lo que no demuestra:** en los 132 la cifra coincide con el parser vigente por definición, así que el recuento no mide aciertos. Solo 10
  tienen dictamen y ninguno es humano. Los grupos son pocos y desiguales: uno solo aporta 63 archivos.
- **Las reglas se escribieron viendo la muestra.** Hace falta comprobarlas con archivos no vistos (§9, D-5).

### 6.1 Medición de la implementación (2026-12-22)

Mismos 6.182 nombres y misma muestra. Solo lectura, en local.

| | Previsto | Implementado |
|---|---:|---:|
| Archivos que pasan a `preferida` | 132 | **131** |
| `RS-D1` / `D2` / `D3` / `D4` / `D5` | 71 / 9 / 26 / 22 / 4 | 70 / 9 / 26 / 22 / 4 |
| Selecciones coincidentes en la muestra, de 68 | 43 | **43** (26 del PO, 17 técnicas) |
| Selecciones discrepantes | 0 | 0 |
| Archivos sin número dictaminado que reciben uno | 0 | 0 de 29 |
| Selecciones de 7b-1 que cambian | 0 | 0 |

- **El que falta** tiene otra cifra suelta detrás, entre guiones bajos (`Zorvak v2 209__Tavira_09__por Quendel`). Es X3; el prototipo no la veía.
- **La cifra de un alias no es otra cifra.** La primera versión se abstenía con `por Olmeque5000`. Va pegada a letras y ya no cuenta para X3.
- **Totales:** 5.066 `unica`, 179 `preferida` y 937 `indeterminada`. Violaciones de R4: 0. Números del parser perdidos: 0.

**Qué aporta cada contradicción** (archivos que se elegirían además al quitarla):

| Se quita | Se elegirían de más | En la muestra |
|---|---:|---|
| X2 | 4 | ninguno |
| X3 | 7 | 3, y el dictamen técnico coincide con la cifra: X3 cuesta aciertos |
| X4 | 7 | ninguno |
| X5 | 17 | 2 sin número dictaminado |
| X1, X6 o X8 | 0 | ninguno |
| X1, X2 y X3 a la vez | 49 | los 3 anteriores y 1 sin número dictaminado |

X1 es hoy un respaldo: los archivos con dos numeraciones paralelas también caen por X2 o X3. Se conserva porque esa coincidencia es de esta
biblioteca. X3 no se afloja con tres casos vistos; se revisará con archivos nuevos.

### 6.2 Adjudicación técnica de archivos no vistos (2026-12-23)

Codex dictaminó los 28 archivos de D-5 sin ver la clave, solo con el nombre y la carpeta. **No es la validación humana de D-5, que sigue
pendiente (§9.1).**

| | Coinciden | Discrepan |
|---|---:|---:|
| Número | 28 de 28 | 0 |
| Función, antes de P-6 | 25 de 28 | 3: `Zorvak..Integral.5`, número para la herramienta y tomo para Codex |
| Función, con P-6 | 28 de 28 | 0; ya no es una comprobación independiente, porque P-6 nace de estos casos |

- P-6 cambia la función de 6 archivos, todos de un grupo. Ningún número, ni ninguna otra resolución, cambia.
- **Tres casos de menor confianza** (`RS-D3`): la cifra podría ser de una división digital. Ambos coinciden, pero ven el mismo nombre; solo lo
  aclara el impreso o un catálogo.
- **Límite:** los 28 salen de 13 grupos, y las dos lecturas podrían equivocarse igual.
- **Límite conocido, sin corregir:** si el número es igual al volumen (`Zorvak Vol1 01`), se abstiene. El parser da un 1 y se atribuye al
  volumen (clase C1). Hay 2 archivos.

## 7. Diseño previsto

1. **Primero, separar.** `numeracion_resuelta.py` está en 600 líneas, su límite. Un `refactor:` previo mueve la resolución por carpeta a
   `core/numeracion_carpeta.py`, sin cambiar resultados y con las mismas pruebas en verde. Las reglas nuevas van en ese módulo.
2. **Cada `RS-D*` es una fila declarativa** (identificador, forma, contradicciones propias y función resultante) sobre el mismo agrupamiento.
3. **7a y el parser no se tocan** (I-3). No se vuelven a buscar cifras: se parte de las expresiones de 7a y sus posiciones.
4. **Tamaño:** `numeracion_carpeta.py` ≤ 300 líneas y `numeracion_resuelta.py` ≤ 600. Sin dependencias nuevas.
5. **Razones:** la elegida lleva `patron_de_carpeta` y una `Evidencia` con fuente `carpeta`. Una abstención por X1…X9 no cambia el resultado de
   7b-1, y su causa queda en `Lectura.detalle.contradiccion`.

### 7.1 Precisiones al implementar (2026-12-22)

La especificación aprobada no fijaba estos puntos. Ninguno amplía lo que se elige.

- **P-1. X1, X7 y X8 rigen siempre que haya prefijo**, sea cual sea la forma de la cifra (`41 - Zorvak.05`), no solo en `RS-D1`.
- **P-2. Un número protegido por X7 tampoco completa la serie**, igual que los de X2…X6 y como en C7b-140.
- **P-3. X1 cuenta parejas distintas de prefijo y cifra:** las copias no suman.
- **P-4. La elegida es una lectura nueva del mismo fragmento.** La descartada de 7a y la del parser se conservan, y se retira la duda
  `solo_parser_actual`, que ya no es cierta. Las dudas `numero_o_posicion` y `numero_o_volumen` siguen.
- **P-5. La clase de acuerdo sigue siendo C2a** en el informe de sombra: que la carpeta respalde la cifra no cambia lo que dijeron 7a y el
  parser. Exige un ajuste de una línea en `numeracion_sombra.py`.

- **P-6. Si el título acaba en `Integral`, la elegida es `tomo`** (`Zorvak..Integral.5`), sea cual sea la forma. El número y el respaldo de la
  carpeta no cambian. Aprobado por el PO el 2026-12-23, tras la adjudicación técnica de §6.2. Solo esa palabra: es la única vista. No toca lo
  que 7b-1 ya resuelve (`Zorvak Integral #5` sigue `unica` como número).

## 8. Pruebas (una por criterio)

| Id | Prueba | Aserción |
|---|---|---|
| C7b2-01 | `test_forma_nombre_solo_no_rescata` | las formas de §5 con `resolver_numeracion` siguen `indeterminada` y con las mismas alternativas |
| C7b2-02 | `test_forma_coincidencia_de_parsers_no_basta` | un grupo sin serie correlativa no se prefiere aunque ambos señalen la cifra |
| C7b2-03 | `test_forma_solo_actua_sobre_cifra_revisable` | resoluciones de clase A, `RS-TIT1` y `RS-COL1` idénticas con y sin las reglas |
| C7b2-04 | `test_d1_prefijo_y_numero` | con y sin volumen: cifra preferida; prefijo y volumen conservan su función |
| C7b2-05 | `test_d1_numeraciones_paralelas_se_abstiene` | X1: todo el grupo, también con otros títulos en la carpeta |
| C7b2-06 | `test_d1_un_solo_titulo_se_abstiene` | X8 |
| C7b2-07 | `test_d1_mismo_numero_dos_prefijos` | X7: solo se protege ese número |
| C7b2-08 | `test_d2_volumen_constante_y_numero` | positivo; si cambia el volumen y no la cifra, abstención |
| C7b2-09 | `test_d3_punto_y_guion_bajo` | positivos; `Zorvak.2.0` y `Zorvak..Tomo.1` se abstienen |
| C7b2-10 | `test_d4_marcador_deteriorado_lista_cerrada` | cada signo de la lista cuando el parser coincide; `n-09` y `n+09` no son marcador |
| C7b2-11 | `test_d4_no_corrige_al_parser` | `n░09` tras volumen (clase C1) sigue igual que en 7b-1 |
| C7b2-12 | `test_d5_t_pegada_es_tomo` | función `tomo`; `T-1000` y `T1000` no |
| C7b2-22 | `test_integral_es_tomo` | P-6: función `tomo` con el mismo número; `integral` en otro sitio del título no cambia nada; un nombre solo, tampoco |
| C7b2-13 | `test_especial_corto_se_abstiene` | dos o tres números de un especial: `indeterminada`, sin asignarlos a la serie madre |
| C7b2-14 | `test_contradicciones_por_archivo_no_afectan_al_grupo` | X2…X6 y X9: solo se abstiene ese archivo y no completa la serie |
| C7b2-15 | `test_metamorfica_orden_copias_y_ruido` | barajar, duplicar o añadir archivos ajenos no cambia nada |
| C7b2-16 | `test_metamorfica_renombrar_titulo_o_creditos` | cambiar el título en todo el grupo, o los créditos, no cambia la decisión |
| C7b2-17 | `test_metamorfica_quitar_hermanos_solo_reduce` | quitar un archivo del grupo nunca crea una preferencia, salvo el que causaba una contradicción |
| C7b2-18 | `test_metamorfica_sumar_constante_al_prefijo` | desplazar todos los prefijos no convierte X1 en preferencia, ni al revés |
| C7b2-19 | `test_forma_estado_y_e4` | la elegida es hipótesis y E4 recibe `DESCONOCIDA` |
| C7b2-20 | `test_forma_invariantes_de_7b1` | I-1…I-10 y violaciones de R4 = 0 sobre los casos de 7b-1 y los nuevos |
| C7b2-21 | `test_forma_modulos_puros_y_acotados` | límites de §7, sin imports nuevos ni conexión con matcher, importador o E4 |

**Aceptación al medir, sobre los mismos 6.182 nombres:** 0 selecciones discrepantes en la muestra; ningún archivo sin número dictaminado recibe
uno; las selecciones de 7b-1 no cambian, y el total por regla coincide con §6 o la diferencia se explica caso a caso.

## 9. Decisiones del PO

**Aprobadas las seis el 2026-12-22, como se recomendaban.** Aprueban las reglas como hipótesis experimentales: no acreditan aciertos, no
autorizan la implementación ni la conexión con matcher, importador o E4, y PM-10 y PM-11 siguen siendo provisionales.

| Id | Decisión | Aprobado |
|---|---|---|
| D-1 | Aprobar `RS-D1`…`RS-D5` con §4 y los umbrales de PM-10 y PM-11 | sí, como experimentales |
| D-2 | ¿Los hermanos de clase A cuentan para la serie? Sin ellos se pierden 8 archivos, uno de la muestra (42 de 68) | sí: son nombres distintos, luego evidencia distinta |
| D-3 | Añadir la familia `T` + cifra, que no estaba en el encargo | sí, con función `tomo` |
| D-4 | Aceptar palabras detrás de la cifra (`Zorvak _65 Quendel`). Sin ellas se pierden 17 archivos, 3 de la muestra (40 de 68) | sí: la ranura la acredita el grupo, no lo que sigue |
| D-5 | Validación humana ciega antes de fusionar la implementación: hay 122 archivos sin dictamen en 13 grupos; con 3 por grupo como máximo salen 28 | sí; es lo único que mide aciertos. **Cambiada el 2026-12-23: §9.1** |
| D-6 | Separar antes la resolución por carpeta (§7) | sí, como primer commit de la implementación |

### 9.1 Cambio de D-5 (2026-12-23)

**Decisión del PO:** acepta una revisión simulada para fusionar el módulo experimental, en lugar de la validación humana que pedía D-5.

- **Qué se hizo:** la hoja de los 28 archivos se rellenó simulando el criterio de un coleccionista. Coincide con la herramienta en 28 números
  y, antes de P-6, en 25 funciones.
- **Qué no es:** una segunda opinión. Repite la adjudicación de §6.2 en números, funciones y notas, así que las dos cuentan como **una sola
  evidencia**. Ninguna persona ha dictaminado estos archivos.
- **Deuda, obligatoria antes de conectar el módulo** al matcher, al importador, a E4 o a cualquier pantalla: validación humana de los 28
  archivos. Los tres casos de menor confianza (`RS-D3`) necesitan el tebeo impreso o un catálogo.
- **Actualización (2026-12-23):** el PO revisó los 28 dentro de la muestra de 38. Resultado en
  [`especificacion-BL-INT7b-3.md`](especificacion-BL-INT7b-3.md) §11: 25 coinciden, 2 no y 1 quedó en blanco. El módulo sigue sin conectar.

## 10. Fuera de alcance y riesgos

- H-11 (`of 2000`) y Q-16; las 23 alternativas de otras causas; los 94 archivos sin forma conocida; y cambios en 7a o en el parser.
- **Una carpeta coherente puede estar equivocada entera.** Si todos numeran una edición distinta de la que se busca, la serie es igual de
  correlativa. Por eso el resultado es una hipótesis sobre el nombre, no una identificación.
- **Con 7b-2 el resolutor sigue por debajo del parser vigente en cobertura** (43 frente a 54). No justifica sustituirlo.
