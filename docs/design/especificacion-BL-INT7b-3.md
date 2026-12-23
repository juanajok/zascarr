# Especificación BL-INT7b-3 — Las 24 alternativas de la muestra: qué se puede elegir y qué no

> **Estado: BORRADOR para revisión del PO (2026-12-23).** Solo especificación: no autoriza a programar ni a conectar el módulo.
> **Depende de** BL-INT7b-2 (PR 1579) y BL-INT7a.3 (PR 1586), ya fusionadas. Cifras medidas sobre `8386db3a`.
> **Relacionada:** [`especificacion-BL-INT7b.md`](especificacion-BL-INT7b.md), [`especificacion-BL-INT7b-2.md`](especificacion-BL-INT7b-2.md).
> **Datos:** nombres sintéticos (`Zorvak`, `Quendel`, `Tavira`, `Olmeque`); de la biblioteca, solo recuentos y ordinales.

## 1. Problema y resultado propuesto

En 24 de los 68 archivos de la muestra con número dictaminado, el resolutor conserva el número correcto como alternativa y no lo elige. No hay
una causa común, sino siete:

| Causa | Forma sintética | Muestra | Archivos parecidos en la biblioteca | Propuesta |
|---|---|---:|---:|---|
| A. El número va delante del título | `33 Zorvak Vol 02 Quendel` | 6 | 37 | elegir: `RS-D6` (§3.1) |
| B. Número propio de un anual o especial | `Zorvak Annual #01` | 8 | 97 | no elegir; contarlo aparte (§4) |
| C. Detrás del número hay otro, el del arco | `10 - Zor 226 Quendel Olmeque 1` | 3 | 3 | abstenerse (§5.1) |
| D. Tomo de una colección y número de la serie recogida | `Zorvak 04 - Tavira 2 - Quendel` | 3 | 3 | abstenerse (§5.2) |
| E. La única cifra es el volumen | `Zorvak - Volumen 3 (15-19)` | 2 | 12 | elegir como tomo: `RS-D7` (§3.2); uno de los 2 se abstiene |
| F. El número es igual al volumen | `Zorvak vol1 n║01` | 1 | 1 | elegir: ampliar la ranura (§3.3) |
| G. Especial corto | `187.- Zorvak Archivos Secretos 02` | 1 | — | abstenerse: ya decidido en 7b-2 §5.6 |

**Efecto en la muestra** (dictámenes técnicos, no verdad humana):

| De 68 | Hoy | Con esta propuesta | Parser vigente |
|---|---:|---:|---:|
| Selecciones coincidentes | 43 | **51** | 54 |
| Selecciones discrepantes | 0 | 0 | 13 |
| Número propio de anual identificado, sin elegir | sin contar aparte | **7** | — |
| Sigue como alternativa | 24 | 9 | — |
| Sin el número entre las alternativas | 1 | 1 | — |

La última columna no separa los anuales: el parser da su número como si fuera el de la serie. De los 29 archivos sin número dictaminado, ninguno
recibe uno.

**Aviso principal.** Casi toda la ganancia sale de **un solo grupo**: `RS-D6` elige 37 archivos de una misma carpeta, y 6 de los 8 aciertos nuevos
son suyos. Las reglas se han escrito viendo la muestra. La mejora demuestra que esos casos se explican, no que la regla acierte en otras
bibliotecas.

## 2. Lo que se mantiene

- Un nombre solo no rescata nada: `resolver_numeracion` no cambia. `051 - Zorvak` sigue sin promoverse (`RS-F4`, C7b-42).
- Las reglas nuevas solo dan `preferida`, nunca `unica`, y E4 recibe `DESCONOCIDA`.
- Que el parser vigente señale la misma cifra no cuenta como evidencia (I-8). La evidencia la dan los hermanos de la carpeta.
- Serie correlativa: ≥ 4 valores distintos y ≥ 3 seguidos, como en 7b-2. Umbrales provisionales (PM-10 y PM-11).
- Sin cambios en 7a, en el parser, el matcher, el importador ni E4. Sin escrituras. La **validación humana** sigue siendo obligatoria antes de
  conectar el módulo.

## 3. Reglas que se proponen

### 3.1 `RS-D6` — el número va delante del título

- **Forma:** `[N] [título] Vol [V] [subtítulo]`, sin otra cifra que pueda ser el número.
- **Por qué es dudoso:** la misma forma sirve para una lista de lectura, donde N es la posición y no el número.
- **A favor, todas necesarias:**

| Id | Condición | Por qué |
|---|---|---|
| A1 | mismo título y volumen, y N forma serie correlativa | es una serie, no nombres sueltos |
| A2 | el volumen está escrito | acota la regla a la única forma vista |
| A3 | faltan números entre el menor y el mayor | en una lista de lectura las posiciones suelen ir seguidas; los números de una colección incompleta, no |

- **En contra, basta una:**

| Id | Contradicción | Alcance | Ejemplo |
|---|---|---|---|
| Z1 | otro título de la carpeta lleva también un prefijo entero | carpeta | `41 Zorvak Vol 2` y `42 Quendel Vol 1`: es un orden común |
| Z2 | el prefijo es decimal: es un intercalado | archivo | `22.1 Zorvak Vol 02 Quendel` |
| Z3 | hay otra cifra suelta fuera de paréntesis, o el nombre es de un anual o especial | archivo | `14 Zorvak Vol 02 Annual 1` |

- Un prefijo decimal **no** activa Z1. `35.1 - 259 Quendel`, metido entre el 35 y el 38 de `Zorvak`, es de alguien que usa los números de
  `Zorvak` como guía.
- **Resultado:** la cifra pasa a `numero_editorial` (hipótesis). El candidato a posición y la duda `numero_o_posicion` se conservan.
- **Medición:** 37 archivos, 1 grupo, 6 de la muestra.

| Condición que se quita | Archivos de más |
|---|---:|
| A2, A3 o Z1, una sola | 0 |
| las tres a la vez | 65, en 4 grupos sin ningún dictamen |
| Z2 | se pierde el grupo: los intercalados activan Z1 |

  Cada condición es hoy un respaldo de las otras. Se mantienen las tres porque esos 65 archivos tienen aspecto de listas de lectura: ninguno de
  los 4 grupos lleva volumen ni tiene huecos, y en 3 hay otros títulos numerados. El grupo que se elige tiene más de 50 huecos.
- **Límite:** A3 es una señal débil. A una lista de lectura también le pueden faltar archivos.
- **Benchmark:** se reutiliza el ya hecho (`benchmark-INT7b-fase2-semantica.md`, familia «e»). Ninguna referencia separa el prefijo del título.
  **Construir sobre lo propio.**

### 3.2 `RS-D7` — la única cifra es el volumen

- **Formas:** `Zorvak v92`, `Zorvak - Volumen 3 (15-19)`.
- **A favor:** mismo título, el volumen forma serie correlativa y ningún nombre del grupo tiene otra cifra que pueda ser el número.
- **En contra:** W1, un hermano con el mismo título lleva número (`Zorvak v2 05`): ahí el volumen distingue series, no entregas.
- **Resultado:** la elegida es `tomo`, como en `RS-COL1` y `RS-D5`. La lectura `volumen` se conserva, y un rango sigue siendo rango (R4).
- **Medición:** 12 archivos en 2 grupos, uno de ellos con rango en todos los nombres; 1 de la muestra. El otro caso de la muestra está en una
  carpeta de 2 archivos: no llega al umbral y se abstiene. W1 no actúa hoy.
- **Límite:** cuatro volúmenes completos de una serie americana, cada uno en un archivo, tienen la misma forma. Por eso es una hipótesis.
- **Benchmark:** las referencias acotan bien el volumen explícito, pero no deciden cuándo hace de número. **Extender** lo que 7a ya hace con «Tomo».

### 3.3 Ranura con el número igual al volumen (límite conocido de 7b-2)

- **Caso:** en `Zorvak vol1 n║01` el parser da 1. El resolutor lo atribuye al volumen y no mira el `01`, aunque sus 22 hermanos ya se eligen.
- **Cambio:** si el número del parser es igual al del volumen y en la ranura hay una cifra revisable del mismo valor, la ranura es esa cifra.
  Después rigen las reglas y contradicciones de 7b-2, sin ninguna nueva.
- **No corrige al parser:** el valor es el mismo. Si difiere (C7b2-11), sigue la abstención.
- **Medición:** 1 archivo, de la muestra.

## 4. Anuales y especiales: no falta una regla, falta contarlos bien

El resolutor ya los identifica: `Zorvak Annual #01` da `numero_propio` 1. No lo elige porque **el PO decidió que un anual sin número de serie no
tiene principal** (`RS-R5b`, C7b-14). Hoy ese acierto se cuenta igual que una duda sin resolver.

- **Propuesta:** no cambiar la resolución y añadir al informe de sombra el contador `numero_propio_identificado`. Cuenta los archivos con **un
  solo** `numero_propio`, sin número editorial y en los que el parser da ese mismo número.
- **Medición:** 95 de los 97 archivos (83 anuales y 12 especiales); 7 de los 8 de la muestra. Se informa **aparte**, nunca sumado a los
  coincidentes.
- **El octavo**, `Zorvak Anual #19 Quendel 5`, sigue en abstención: ya se decidió en 7b §12.7, punto 16.
- **Alternativa descartada:** elegir el número propio subiría el recuento a 58 de 68, pero quien lea `principal` tomaría el 1 del anual por el 1
  de la serie. Es el error que evita R5.

## 5. Lo que se deja en abstención

### 5.1 Número seguido del número de un arco (3 archivos)

`10 - Zor 226 Quendel Olmeque 1`, `11 - Tav 836 Quendel Olmeque 2`: el arco recorre series distintas y su cifra avanza con él. Sería una
explicación válida para la segunda cifra (X3), pero esos 3 archivos son **los únicos** con esa forma. En 7b-2 quedó escrito que X3 «no se afloja
con tres casos vistos». **Se mantiene.** Quitar X3 elegiría además otros 4 archivos, con formas
distintas (`157 2.0`, `209__Tavira_09__`).

### 5.2 Tomo de colección que recoge otra serie (3 archivos)

En `Zorvak 04 - Tavira 2 - Quendel` ambas cifras son ciertas: tomo 4 de la colección y número 2 de `Tavira`. Elegir una depende de qué serie se
busca, y saber que `Tavira` es una serie y no un arco exige un catálogo. **Las dos se conservan.**

## 6. Diseño previsto

1. `RS-D6` y `RS-D7` van en `core/numeracion_carpeta.py`, junto a `RS-D1`…`RS-D5`, con el mismo agrupamiento y `_correlativa`. Tienen su propia
   ranura, porque la cifra no va tras el título.
2. §3.3 es un ajuste de `_ranura`. §4 es un contador en `core/numeracion_sombra.py`.
3. Límites de tamaño: `numeracion_carpeta.py` ≤ 300 líneas (hoy 241) y `numeracion_resuelta.py` ≤ 600 (hoy 516). Sin dependencias nuevas.
4. La causa de una abstención se guarda en `Lectura.detalle.contradiccion`, como en 7b-2.

## 7. Pruebas (una por criterio)

| Id | Prueba | Aserción |
|---|---|---|
| C7b3-01 | `test_d6_numero_delante_del_titulo` | grupo con huecos: preferida como `numero_editorial`; volumen, posición y duda se conservan |
| C7b3-02 | `test_d6_nombre_solo_no_promueve` | `33 Zorvak Vol 02` y `051 - Zorvak` con `resolver_numeracion`: sin cambios |
| C7b3-03 | `test_d6_sin_huecos_se_abstiene` | A3: `01`…`12` seguidos |
| C7b3-04 | `test_d6_sin_volumen_se_abstiene` | A2 |
| C7b3-05 | `test_d6_otro_titulo_con_prefijo_se_abstiene` | Z1, en toda la carpeta |
| C7b3-06 | `test_d6_prefijo_decimal_ni_se_elige_ni_contradice` | Z2: `22.1` se abstiene; el resto se elige |
| C7b3-07 | `test_d6_otra_cifra_o_anual_se_abstiene` | Z3: solo ese archivo, y no completa la serie |
| C7b3-08 | `test_d7_volumen_correlativo_es_tomo` | función `tomo`, con y sin rango; el rango y el volumen se conservan |
| C7b3-09 | `test_d7_hermano_con_numero_se_abstiene` | W1 |
| C7b3-10 | `test_d7_grupo_corto_se_abstiene` | 2 y 3 archivos |
| C7b3-11 | `test_ranura_numero_igual_al_volumen` | `n║01` y `Vol1 01` se eligen con hermanos; solos, no |
| C7b3-12 | `test_ranura_no_corrige_al_parser` | C7b2-11 sigue igual |
| C7b3-13 | `test_sombra_cuenta_numero_propio_identificado` | anual y especial cuentan; `Anual #19 … 5` y `#12 Annual 2`, no; ninguna resolución cambia |
| C7b3-14 | `test_abstenciones_que_se_mantienen` | §5.1, §5.2 y el especial corto: `indeterminada`, con ambas cifras |
| C7b3-15 | `test_metamorficas_7b3` | barajar, duplicar, renombrar el título o los créditos no cambia nada; quitar hermanos no crea preferencias, salvo si quita la contradicción o abre un hueco |
| C7b3-16 | `test_invariantes_y_limites_7b3` | I-1…I-10, R4 = 0, E4 `DESCONOCIDA`, tamaños y módulo sin conectar |

**Aceptación al medir, sobre los mismos 6.182 nombres:** 37 archivos por `RS-D6`, 12 por `RS-D7` y 1 por §3.3, o la diferencia explicada caso a
caso; 51 de 68 en la muestra y 0 discrepantes; ninguno de los 29 sin dictamen recibe número; ninguna selección anterior cambia.

## 8. Decisiones para el PO

| Id | Decisión | Recomendación |
|---|---|---|
| D-1 | Anuales y especiales: ¿contarlos aparte o elegir su número? | **contarlos aparte**: respeta `RS-R5b` |
| D-2 | `RS-D6`: ¿aprobarla con un solo grupo que la respalda? | **sí, como experimental**; es la de más ganancia y la de más riesgo |
| D-3 | `RS-D7`, con función `tomo` | **sí, como experimental** |
| D-4 | Ranura con el número igual al volumen | **sí** |
| D-5 | Mantener la abstención en C, D y G, y en el anual con otra cifra | **sí** |
| D-6 | Añadir archivos de estas reglas a la validación humana pendiente: 3 de `RS-D6`, 3 por cada grupo de `RS-D7` y el de §3.3 | **sí**: 10 archivos más, 38 en total |

## 9. Riesgos y límites

- **Sobreajuste:** 4 grupos sostienen toda la propuesta. Es la evidencia más débil de las tres entregas de 7b.
- **Rendimiento decreciente:** tras esto quedan 10 archivos de la muestra sin elegir ni contar aparte. Los que no exigen un catálogo son
  formas con 1 a 3 ejemplos. **No se recomienda seguir añadiendo reglas de forma después de esta historia.**
- **La cobertura sigue por debajo del parser vigente** (51 frente a 54). La ventaja es no equivocarse en silencio: 0 discrepantes frente a 13.
- **Fuera de alcance:** los 2 archivos de H-11, las 509 indeterminadas en las que el parser tampoco da número y cualquier conexión con la
  aplicación.
