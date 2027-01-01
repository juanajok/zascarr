# Especificación BL-INT7b-3 — Las 24 alternativas de la muestra: qué se puede elegir y qué no

> **Estado: APROBADA por el PO (2026-12-23), sobre `7b29abc5`**, con D-1…D-8 y las enmiendas E1, E2 y E3. Autorizados las pruebas en rojo, la
> implementación mínima, el refactor y la medición local sobre los 6.182 nombres guardados. **Implementada, medida (§10) y fusionada en la PR 1590
> (`54effaea`). Validación humana en §11.** Módulo experimental y **sin conectar**.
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

**Efecto en la muestra.** De los 51 aciertos, 26 se miden contra adjudicaciones del PO y 25 contra dictámenes técnicos. Los 8 nuevos son todos
técnicos:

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

**Balance de las reglas deterministas** (la muestra sirvió para escribirlas: es de desarrollo, no de validación):

| Versión | Coincidentes, de 68 | Discrepantes |
|---|---:|---:|
| 7b-1 inicial | 12 | 0 |
| 7b-1 corregida | 33 | 0 |
| 7b-2 | 43 | 0 |
| 7b-3, prototipo | 51 | 0 |
| Parser vigente | 54 | 13 |

### 1.1 Archivos y grupos (enmienda E2)

Los archivos de un grupo comparten a quien los nombró: no son observaciones independientes. Un **grupo** es carpeta, título y volumen; dos grupos
solo cuentan como **independientes** si están en carpetas distintas.

| Regla | Archivos | Grupos independientes | Grupos con dictamen | Grupos con contradicciones |
|---|---:|---:|---:|---:|
| `RS-D6` | 37 | **1** | 1 (técnico, 6 archivos) | 1 (un decimal, Z2) |
| `RS-D7` | 12 | 2 | 1 (técnico, 1 archivo) | 0 |
| §3.3 | 1 | 1 | 1 (técnico) | 0 |

- «Con contradicciones» quiere decir que al menos un archivo del grupo cae en una de las reglas en contra. No es un fallo contra un dictamen.
- **`RS-D6` es una sola observación.** Sigue siendo experimental mientras no haya al menos **dos** carpetas independientes con dictamen
  **humano** favorable. Es una condición necesaria, no suficiente.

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
| A3 | falta **más de un tercio** de los números entre el menor y el mayor | en una lista de lectura las posiciones suelen ir seguidas; un hueco suelto puede ser un archivo perdido |

  A3 se exige también a todos los prefijos enteros del título juntos, sea cual sea su volumen (D-8, §10.2).

- **En contra, basta una:**

| Id | Contradicción | Alcance | Ejemplo |
|---|---|---|---|
| Z1 | otro título de la carpeta lleva también un prefijo entero | carpeta | `41 Zorvak Vol 2` y `42 Quendel Vol 1`: es un orden común |
| Z2 | el prefijo es decimal: puede ser un número auténtico o un intercalado | archivo | `22.1 Zorvak Vol 02 Quendel` |
| Z3 | hay otra cifra suelta fuera de paréntesis, o el nombre es de un anual o especial | archivo | `14 Zorvak Vol 02 Annual 1` |

- **Decimales (E1):** `RS-D6` los excluye, pero **no dice que sean posiciones**. `22.1` sigue como `candidato` sin atribuir, con la lectura del
  parser como alternativa y sin ninguna lectura de posición. Es lo que 7a y 7b-1 hacen hoy: no cambia.
- Un prefijo decimal tampoco activa Z1: como no se sabe qué es, no sirve para contradecir a los demás.
- **Resultado:** la cifra pasa a `numero_editorial`, siempre `preferida`. El candidato a posición y la duda `numero_o_posicion` se conservan, y E4
  recibe `DESCONOCIDA`.
- **Medición:** 37 archivos, 1 grupo, 6 de la muestra.

| Condición que se quita | Archivos de más |
|---|---:|
| A2, A3 o Z1, una sola | 0 |
| las tres a la vez | 65, en 4 grupos sin ningún dictamen |
| Z2 | se pierde el grupo: los intercalados activan Z1 |

  Cada condición es hoy un respaldo de las otras. Se mantienen las tres porque esos 65 archivos tienen aspecto de listas de lectura: ninguno de
  los 4 grupos lleva volumen ni tiene huecos, y en 3 hay otros títulos numerados. El grupo que se elige tiene más de 50 huecos.
- **Por qué más de un tercio (E1).** Con «falta algún número», una carpeta completa empezaba a dar preferencias al perder **un** archivo. Con más de
  un tercio, y como hacen falta 4 valores, **perder uno o dos archivos de una serie completa nunca activa la regla**, sea cual sea su tamaño. El PO lo comprobó por su cuenta con las
  11.460 combinaciones de series de 5 a 40 números. Al grupo real le falta el 59 % (37 números entre el 1 y el 90), así que el resultado medido no cambia. Es otro umbral provisional.
- **Límites, fijados con pruebas para que no se olviden:**
  - Una lista de lectura con volumen a la que le falte más de un tercio **se elegirá mal**. Por el nombre es idéntica a una colección incompleta.
  - La biblioteca no contiene ninguna lista de lectura con volumen, así que ese error **no se ha podido medir**.
  - Si la persona completa la colección, la preferencia desaparece y el número vuelve a ser una alternativa. Se pierde cobertura, no se acierta
    menos.
- **Benchmark:** §3.4.

### 3.2 `RS-D7` — la única cifra es el volumen

- **Formas:** `Zorvak v92`, `Zorvak - Volumen 3 (15-19)`.
- **A favor:** mismo título, el volumen forma serie correlativa y ningún nombre del grupo tiene otra cifra que pueda ser el número.
- **En contra:** W1, un hermano con el mismo título lleva número (`Zorvak v2 05`): ahí el volumen distingue series, no entregas.
- **Resultado:** la elegida es `tomo`, como en `RS-COL1` y `RS-D5`. La lectura `volumen` se conserva, y un rango sigue siendo rango (R4).
- **Medición:** 12 archivos en 2 grupos, uno de ellos con rango en todos los nombres; 1 de la muestra. El otro caso de la muestra está en una
  carpeta de 2 archivos: no llega al umbral y se abstiene. W1 no impide hoy ninguna elección.
- **Límite:** cuatro volúmenes completos de una serie americana, cada uno en un archivo, tienen la misma forma. Por eso es una hipótesis.
- **Benchmark:** §3.4.

### 3.3 Ranura con el número igual al volumen (límite conocido de 7b-2)

- **Caso:** en `Zorvak vol1 n║01` el parser da 1. El resolutor lo atribuye al volumen y no mira el `01`, aunque sus 22 hermanos ya se eligen.
- **Cambio:** si el número del parser es igual al del volumen y en la ranura hay una cifra revisable del mismo valor, la ranura es esa cifra.
  Después rigen las reglas y contradicciones de 7b-2, sin ninguna nueva.
- **No corrige al parser:** el valor es el mismo. Si difiere (C7b2-11), sigue la abstención.
- **Medición:** 1 archivo, de la muestra.

### 3.4 Benchmark: qué se reutiliza

El benchmark anterior (`benchmark-INT7b-fase2-semantica.md`, familia «e») compara programas que leen **un nombre**. Estas reglas miran la carpeta, así
que se han leído además las referencias que comparan archivos hermanos o tratan el volumen como número. Solo lectura de código, el 2026-12-23: **no se
ha ejecutado ni copiado nada**.

| Referencia (commit, licencia) | Qué hace | Decisión |
|---|---|---|
| **beets**, `beetsplug/fromfilename.py` (`c7422d19`, MIT) | Exige que **todos** los nombres de la carpeta sigan el mismo patrón y que un campo sea igual en todos. Si artista y título varían a la vez, **no decide**. No mira huecos | **Adaptar:** es el principio de A1 (título constante) y de Z1 (si varía también el título, abstenerse) |
| **Kapowarr**, `matching.py` y `volumes.py` (`f25145f9`, GPL-3.0) | Tiene el tipo «volumen como número». Lo activa **el catálogo**, cuando todos los números de la serie se titulan como volúmenes; nunca el nombre del archivo | **Adaptar** el concepto en `RS-D7` como hipótesis. Su confirmación por catálogo, para la iniciativa siguiente (§9) |
| **comicfn2dict**, `parse.py` (`9a9d363d`, GPL-3.0) | Toma la cifra inicial como número **en último lugar**, si no hay otra. No avisa de que pueda ser una posición | **Mejorar:** misma lectura, pero exigiendo hermanos y conservando la duda |
| **Mylar3**, `filechecker.py` (`cdc94a44`, GPL-3.0; ficha previa) | Lee el prefijo como orden de lectura solo si el usuario está en un arco y activa la opción | **Descartar:** aquí no se sabe que la carpeta sea un arco |
| **Kavita** (`40032ff0`, GPL-3.0) | Usa los archivos hermanos para ordenar los especiales, no para decidir qué es una cifra | **Descartar** |

**Construir sobre lo propio:** solo A3. Ninguna de estas referencias usa los huecos para distinguir un número de una posición.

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

1. `RS-D6` y `RS-D7` van en `core/numeracion_formas.py`, junto a `RS-D1`…`RS-D5` (§10.3, punto 1), con el mismo agrupamiento y `_correlativa`. Tienen su propia
   ranura, porque la cifra no va tras el título.
2. §3.3 es un ajuste de `_ranura`. §4 es un contador en `core/numeracion_sombra.py`.
   El recuento por grupos (§1.1) es otra función de ese módulo. Para poder contarlos, las reglas `RS-D*` anotan en `Lectura.detalle.grupo` un ordinal
   dentro de la carpeta (con la familia de la regla delante), también en las contradicciones. El informe recibe las resoluciones separadas por carpeta y qué archivos tienen dictamen, y
   devuelve **solo recuentos**, sin nombres ni carpetas.
3. Límites de tamaño: `numeracion_carpeta.py` y `numeracion_formas.py` ≤ 300 líneas cada uno (antes de esta historia, 241 en uno solo) y `numeracion_resuelta.py` ≤ 600 (hoy 516). Sin dependencias nuevas.
4. La causa de una abstención se guarda en `Lectura.detalle.contradiccion`, como en 7b-2.

## 7. Pruebas (una por criterio)

| Id | Prueba | Aserción |
|---|---|---|
| C7b3-01 | `test_d6_numero_delante_del_titulo` | grupo con huecos: preferida como `numero_editorial`; volumen, posición y duda se conservan |
| C7b3-02 | `test_d6_nombre_solo_no_promueve` | `33 Zorvak Vol 02` y `051 - Zorvak` con `resolver_numeracion`: sin cambios |
| C7b3-03 | `test_d6_coleccion_completa_se_abstiene` | A3: `01`…`12` seguidos, con volumen: `indeterminada`, con el número como alternativa |
| C7b3-04 | `test_d6_sin_volumen_se_abstiene` | A2 |
| C7b3-05 | `test_d6_otro_titulo_con_prefijo_se_abstiene` | Z1, en toda la carpeta |
| C7b3-06 | `test_d6_prefijo_decimal_ni_se_elige_ni_contradice` | Z2: `22.1` se abstiene, sin ninguna lectura de posición; el resto se elige |
| C7b3-07 | `test_d6_otra_cifra_o_anual_se_abstiene` | Z3: solo ese archivo, y no completa la serie |
| C7b3-08 | `test_d7_volumen_correlativo_es_tomo` | función `tomo`, con y sin rango; el rango y el volumen se conservan |
| C7b3-09 | `test_d7_hermano_con_numero_se_abstiene` | W1 |
| C7b3-10 | `test_d7_grupo_corto_se_abstiene` | 2 y 3 archivos |
| C7b3-11 | `test_ranura_numero_igual_al_volumen` | `n║01` y `Vol1 01` se eligen con hermanos; solos, no |
| C7b3-12 | `test_ranura_no_corrige_al_parser` | C7b2-11 sigue igual |
| C7b3-13 | `test_sombra_cuenta_numero_propio_identificado` | anual y especial cuentan; `Anual #19 … 5` y `#12 Annual 2`, no; ninguna resolución cambia |
| C7b3-14 | `test_abstenciones_que_se_mantienen` | §5.1, §5.2 y el especial corto: `indeterminada`, con ambas cifras |
| C7b3-15 | `test_metamorficas_7b3` | barajar, duplicar, renombrar el título o los créditos no cambia nada; quitar hermanos no crea preferencias, salvo si quita la contradicción o deja más de un tercio de huecos |
| C7b3-16 | `test_invariantes_y_limites_7b3` | I-1…I-10, R4 = 0, E4 `DESCONOCIDA`, tamaños y módulo sin conectar |
| C7b3-17 | `test_d6_perder_uno_o_dos_archivos_no_crea_preferencias` | series completas de 5 a 40: quitar **cualquier** archivo, o cualquier pareja, no elige nada |
| C7b3-18 | `test_d6_lista_de_lectura_incompleta_con_volumen` | con un tercio de huecos o menos, se abstiene; con más, **elige mal** (límite conocido): `preferida`, con la posición, la duda y `DESCONOCIDA` |
| C7b3-19 | `test_d6_coleccion_con_decimales_legitimos` | `1`, `1.5`, `2`, `2.5`…: los decimales, `indeterminada` y `candidato` sin atribuir; no cuentan para la serie ni para los huecos |
| C7b3-20 | `test_d6_completar_la_coleccion_retira_la_preferencia` | límite conocido: vuelve a `indeterminada` y el número sigue entre las alternativas |
| C7b3-21 | `test_sombra_cuenta_grupos_y_no_solo_archivos` | archivos, grupos independientes, con dictamen y con contradicciones; dos grupos de una carpeta cuentan como uno independiente; sin nombres en la salida |
| C7b3-22 | `test_d6_dos_volumenes_con_un_orden_comun` | D-8: una lista repartida entre volúmenes, anuales o nombres sin volumen se abstiene; dos colecciones incompletas se eligen |

**Aceptación al medir, sobre los mismos 6.182 nombres:** 37 archivos por `RS-D6`, 12 por `RS-D7` y 1 por §3.3, o la diferencia explicada caso a
caso; 51 de 68 en la muestra y 0 discrepantes; ninguno de los 29 sin dictamen recibe número; ninguna selección anterior cambia. El informe da la tabla de §1.1 para **todas** las reglas de
carpeta, también las de 7b-1 y 7b-2.

## 8. Decisiones del PO

| Id | Decisión | Resolución (2026-12-23) |
|---|---|---|
| D-1 | Contar aparte anuales y especiales, sin elegir su número | **aprobada**: contador independiente `numero_propio_identificado` |
| D-2 | `RS-D6` | **aprobada como experimental**, con E1 y E2 |
| D-3 | `RS-D7`, con función `tomo` | **aprobada como experimental**; se conservan las dos lecturas, volumen y tomo |
| D-4 | Ranura con el número igual al volumen | **aprobada**: son dos expresiones distintas aunque coincida su valor |
| D-5 | Mantener la abstención en C, D y G, y en el anual con otra cifra | **aprobada** |
| D-6 | Ampliar la validación de 28 a 38 archivos | **aprobada**, separando la validación técnica de la humana (§8.1) |
| D-7 | A3: exigir más de un tercio de huecos, en lugar de «falta algún número» | **aprobada**: estrictamente más de un tercio, `3 * huecos > amplitud` con enteros y contando valores distintos |
| D-8 | H-12: exigir los huecos también con todos los volúmenes del título juntos (§10.2) | **aprobada** |

### 8.1 Validación de los 38 archivos (enmienda E3)

| Archivos | Adjudicación técnica | Validación humana |
|---|---|---|
| 28 de 7b-2 | **técnica simulada**, hecha por Codex; la hoja del 2026-12-23, también simulada, la repite: cuentan como una sola evidencia | hecha (§11) |
| 10 de 7b-3: 3 de `RS-D6`, 6 de `RS-D7` (3 por grupo) y 1 de §3.3 | no se hizo | hecha (§11) |

- Una adjudicación simulada conserva siempre esa etiqueta y nunca se suma a la humana.
- **La validación humana de los 38 es obligatoria antes de conectar el módulo**, no antes de fusionarlo.
- **Qué pueden demostrar los 10 nuevos:** si la función elegida es correcta en esas 4 carpetas. **Qué no:** que `RS-D6` generalice. Sus 3 archivos
  salen de la misma carpeta y son una sola observación.

## 9. Riesgos y límites

- **Sobreajuste:** 4 grupos, en 4 carpetas, sostienen toda la propuesta. Es la evidencia más débil de las tres entregas de 7b.
- **Rendimiento decreciente:** tras esto quedan 10 archivos de la muestra sin elegir ni contar aparte. Los que no exigen un catálogo son
  formas con 1 a 3 ejemplos. **Con 7b-3 se cierra la incorporación de reglas basadas solo en la forma del nombre** (PO, 2026-12-23).
- **La cobertura sigue por debajo del parser vigente** (51 frente a 54). La ventaja es no equivocarse en silencio: 0 discrepantes frente a 13.
- **Fuera de alcance:** los 2 archivos de H-11, las 509 indeterminadas en las que el parser tampoco da número y cualquier conexión con la
  aplicación.
- **Iniciativa siguiente, fuera de esta historia (PO, 2026-12-23):** resolución conjunta con evidencias del catálogo, contexto de carpeta y colección,
  compatibilidad de numeraciones mediante E4 y distinción entre publicación, edición y contenido. El agente de IA interviene solo en las
  ambigüedades que queden.

## 10. Resultado de la implementación (2026-12-23)

### 10.1 Medición sobre los 6.182 nombres guardados

En local, sin tocar la Pi, sin escrituras y sin abrir archivos. «Antes» es el código de `7b29abc5`.

| Resultado | Antes | Después |
|---|---:|---:|
| `unica` | 5.066 | 5.066 |
| `preferida` | 179 | **229** |
| `indeterminada` | 937 | **887** |
| Selecciones coincidentes en la muestra, de 68 | 43 | **51** |
| Selecciones discrepantes | 0 | 0 |
| Número propio de anual identificado (aparte) | sin contar | 95; 7 de la muestra |

- **Cambian 50 archivos, los previstos:** 37 por `RS-D6`, 12 por `RS-D7` y 1 por §3.3. Todos eran `indeterminada`: ninguna selección anterior cambia.
- Ninguna alternativa se pierde, ninguna clase de acuerdo cambia, ninguno de los 29 sin dictamen recibe número y no hay violaciones de R4.
- El tiempo no varía de forma apreciable: entre 2,2 y 3,1 s para todos los nombres, antes y después, en un PC de desarrollo. Sin medir en la Pi.

**Todas las reglas de carpeta, por grupos** (§1.1):

| Regla | Archivos | Grupos | Grupos independientes | Grupos con dictamen | Grupos con contradicciones |
|---|---:|---:|---:|---:|---:|
| `RS-TIT1` | 27 | 1 | 1 | 1 | 0 |
| `RS-COL1` | 21 | 1 | 1 | 1 | 0 |
| `RS-D1` | 70 | 8 | 4 | 2 | 1 |
| `RS-D2` | 9 | 1 | 1 | 0 | 0 |
| `RS-D3` | 26 | 3 | 3 | 1 | 1 |
| `RS-D4` | 23 | 1 | 1 | 1 | 1 |
| `RS-D5` | 4 | 1 | 1 | 1 | 0 |
| `RS-D6` | 37 | 1 | **1** | 1 | 1 |
| `RS-D7` | 12 | 2 | 2 | 1 | 0 |

«Dictamen» incluye los técnicos. `RS-TIT1` y `RS-COL1` no anotan contradicciones por archivo: su 0 no dice que no las haya. **Seis de las nueve reglas
se apoyan en una sola carpeta**, y `RS-D2` no tiene ningún dictamen: la debilidad de `RS-D6` no es solo suya.

### 10.2 Hallazgo H-12: dos volúmenes con un orden común (corregido con D-8)

Z1 compara títulos, no volúmenes. Si una lista de lectura del 1 al 12 intercala `Zorvak Vol 01` y `Zorvak Vol 02`, cada volumen veía como huecos las
posiciones del otro y `RS-D6` elegía mal.

**Corrección (D-8, aprobada por el PO el 2026-12-23):** A3 se exige **también** a todos los prefijos enteros del mismo título juntos, además de a los del
volumen. Cuentan todos los volúmenes, los anuales y los nombres sin volumen, porque también ocupan una posición; los decimales, no (E1). En el ejemplo
no falta ninguno y la regla se abstiene. Al ser una condición más, solo puede quitar elecciones. Prueba: C7b3-22.
Repetida la medición de §10.1, los 6.182 resultados son idénticos.

### 10.3 Precisiones de la implementación

1. **Módulo nuevo.** Con las reglas nuevas, `numeracion_carpeta.py` llegaba a 328 líneas. Las reglas `RS-D*` pasan a `core/numeracion_formas.py` (263) y
   queda en 89. El refactor da resultados idénticos en los 6.182 nombres.
2. **Anuales y especiales sin número al lado.** 7a no marca `Zorvak v93 Especial`; el parser vigente sí. Las reglas nuevas usan esa marca para
   **abstenerse**, nunca para elegir. En `RS-D7` esos nombres tampoco cuentan para la serie.
3. C7b3-11 sustituye a la prueba de 7b-2 que fijaba §3.3 como límite conocido.

## 11. Validación humana de los 38 archivos (2026-12-23)

El PO rellenó la hoja a partir de los nombres y las carpetas, sin la clave a la vista. Después corrigió dos respuestas de `RS-D6` **sabiendo ya lo que
elegía la herramienta**: esa segunda revisión no es ciega y se informa aparte. Las adjudicaciones técnicas simuladas no entran en estas cifras.

| Regla | Archivos | Carpetas | Coinciden a ciegas | Con la segunda revisión |
|---|---:|---:|---:|---:|
| `RS-D1` | 10 | 4 | 10 | 10 |
| `RS-D2` | 3 | 1 | 3 | 3 |
| `RS-D3` | 9 | 3 | 7 | 7 |
| `RS-D4` | 3 | 1 | 2 | 2 |
| §3.3 (número igual al volumen) | 1 | 1 | 1 | 1 |
| `RS-D5` | 3 | 1 | 3 | 3 |
| `RS-D6` | 3 | **1** | **1** | **3** |
| `RS-D7` | 6 | 2 | 6 | 6 |
| **Total** | **38** | | **33** | **35** |

- **Los tres que no coinciden** son los ordinales 14 (en blanco), 25 y 26 (otro número; pueden ser erratas). El PO decidió dejarlos así: no se corrigen
  ni se cuentan como aciertos.
- **La función coincide** en los 33 aciertos a ciegas: grapa para `numero_editorial` y tomo, tankobon o retapado para `tomo`.
- **`RS-D6`: la forma confunde también a una persona.** En dos archivos con subtítulo (`38 Zorvak Vol 02 Quendel`) el PO leyó primero el volumen como
  número. Uno lo resolvió mirando el tebeo: es una sola grapa. El otro, confirmado el número, se da por grapa por analogía con sus hermanos.

**Qué demuestra y qué no:**

- Salvo en el caso anterior, mide si una persona **lee el nombre igual** que la herramienta. Ninguna respuesta de la hoja cita un catálogo ni el tebeo abierto.
- **`RS-D6` sigue siendo experimental:** tiene una sola carpeta con dictamen favorable, y solo tras la segunda revisión. Hacen falta dos.
- **`RS-D7`** acierta en sus dos carpetas, con 6 archivos.
- **No autoriza a conectar el módulo.** Esa decisión es del PO y sigue pendiente. Los tres casos dudosos de `RS-D3` señalados en 7b-2 §9.1 continúan sin
  contrastar con un catálogo.
