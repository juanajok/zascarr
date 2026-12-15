# BL-INT7b: Fase 2 semántica del benchmark — qué representa cada número, con qué evidencia y qué incertidumbre queda (2026-12-15)

> **Estado: recomendación técnica APROBADA por el PO (2026-12-15):** adaptar el modelo de Rebulk y construir el componente mínimo propio; **ninguna dependencia nueva en esta fase** (§10 bis). El presupuesto de §8 es **provisional**; la medición definitiva será en una Pi 4 real.
> Documento de propuesta y evidencia (CLAUDE.md §13: la ficha es insumo). Sin código de producción,
> sin dependencias, sin tocar la especificación de 7b (`especificacion-BL-INT7b.md`, PR 1547, rama `claude/spec-bl-int7b-8ec1af`,
> `9298c686`): las consecuencias para esa especificación están en §12 para que su autor las incorpore.
> **Complementa, no repite:** [`benchmark-parsers-nombres-BL-INT7.md`](benchmark-parsers-nombres-BL-INT7.md) (matriz de capacidades, §3 bis.2
> componente 8 y criterio provisional §4.4) y [`benchmark-INT7-fase2-lexer.md`](benchmark-INT7-fase2-lexer.md) (lexer; ComicTagger **no se reabre**
> como lexer). Aquí solo se mide la capa **semántica**.
> **Base verificada:** `origin/main` = `f8643cf65d7f` (2026-12-15); `core/numeracion.py` SHA-256 `e42ab767…8463`.
> **Datos:** solo nombres sintéticos (`Zorvak`, `Quendel`, `Tavira`, `Olmeque`) y los casos ya presentes en `tests/corpus/parser-v1.json`
> (citados por id, sin su nombre). Nada de la biblioteca real ni de la Pi. Guiones y resultados en bruto, **fuera del repo** (§13).

## 0. Respuesta corta

1. **Ninguna referencia externa aporta un componente semántico adoptable.** Sobre 95 casos sintéticos (más 34 de contraste) el reparto
   correcto/parcial/incorrecto es: **7a 73/17/5**, Kapowarr 32/21/42, Mylar3 31/27/37, comicfn2dict 28/44/23, parser actual 28/5/62,
   ComicTagger COMPLICATED 27/41/27. De los 26 casos que **ni el parser actual ni 7a** aciertan, ComicTagger y comicfn2dict aciertan **0**,
   Kapowarr **2** y Mylar3 **3** (§6). Con el criterio provisional del §4.4 (≥ 3 casos adicionales sin más falsas extracciones y sin imponer
   ganador) **ninguna lo cumple** (§9).
2. **Lo que falta no es léxico ni de motor: es política de resolución, y la ventaja diferencial está donde nadie compite.** Numeraciones
   simultáneas (familia h): 7a 7/7, **todas las demás 0/7**. Prefijos de lectura (e): ninguna otra referencia separa el prefijo. Varios números sueltos
   (j): **ninguna** conserva las alternativas sin imponer un ganador (§3). Es lo que 7b debe construir.
3. **Aviso (PO):** los 89/95 del prototipo y los 32/34 del contraste **justifican explorar ese modelo; no acreditan el rendimiento semántico de nuestra implementación**.
4. **Rebulk** (motor de GuessIt) **puede alojar** las reglas (un prototipo propio de 106 líneas acierta 89/95 y 32/34 en el contraste) pero
   **no se recomienda adoptarlo como dependencia**: su comportamiento por defecto **elimina** al perdedor de un conflicto sin dejar rastro (justo lo
   que R7 prohíbe), la conservación y los motivos de descarte los pone el código propio, tiene un único mantenedor, su coste medido (231–366 µs por nombre;
   ≈ 6 MiB es el coste **de importación**, no por nombre) **excede el presupuesto absoluto propuesto** (§8) y no sustituye ninguna regla. Recomendación: **adaptar su modelo** (coincidencia con
   intervalo, etiquetas de procedencia, reglas con prioridad, solver enchufable) a una estructura propia mínima (§7, §10). La decisión es del PO.
5. **Lo que este banco no puede decir** (§11): el acierto real sobre la biblioteca depende de la hoja de revisión del PO, aún sin responder. Mide **capacidad**, no acierto.
   Además, **el prototipo de Rebulk lo escribió quien conocía el banco**: su 89/95 es un techo de capacidad, no una predicción (§2.3).

## 1. Qué se ejecutó y cómo

Reglas de entorno cumplidas: un directorio de trabajo **nuevo y vacío por referencia**; guiones propios en otro directorio; `python -I`;
**ejecución sin red** (`unshare -rn`; comprobado: una conexión falla con «Network is unreachable»); código obtenido antes con `git archive`
de commits fijados (sin `.git`); nada instalado en el entorno de ZascArr (venv aparte solo con `text2digits`, que necesita ComicTagger); nada
copiado al repo; ninguna lectura de la Pi ni de la biblioteca. Python 3.14.4, x86, Linux.

| # | Referencia | Versión / commit (completo) | Licencia | Estado | Cómo se ejecutó |
|---|---|---|---|---|---|
| 1 | **Parser actual** `parse_comic_filename` | `origin/main` `f8643cf6…` | GPL-3.0 (propio) | **RUN** | importado del árbol |
| 2 | **BL-INT7a** `observar_numeracion` | `origin/main` `f8643cf6…`, `numeracion.py` `e42ab767…` | GPL-3.0 (propio) | **RUN** | íd. |
| 3 | **ComicTagger** COMPLICATED | `fa11a3456cbe5aa9f54f47bdc374ba26b2b946f3` (2026-09-06) | Apache-2.0 | **RUN** (solo `comicapi.filenamelexer` + `filenameparser.Parse`, la ruta de `utils.parse_filename`) | `text2digits` 0.1.2 (MIT, wheel `49a7d615…6e3c`) en venv aparte |
| 4 | **comicfn2dict** | `9a9d363d9cbd89d07771c3a0d7da90c8135895c5` (v1.1.5, 2026-12-08) | GPL-3.0-only | **RUN** | sin dependencias |
| 5 | **Kapowarr** | `c191dda6617929c81292483a8cc07f631111dae2` (V1.3.2, 2026-09-14) | GPL-3.0 | **RUN** (`extract_filename_data`) | `helpers.py` arrastra `aiohttp`, `requests`…: se ejecutaron **sin cambios** las 4 funciones que usa, extraídas por `ast` del fichero fijado; `logging` sustituido por un registrador nulo |
| 6 | **Mylar3** | `cdc94a44425b6f3f9cdb9b6e5f9d88ae2fee3316` (v0.8.3, 2025-08-17) | GPL-3.0 | **RUN con doble mínimo** (`FileChecker(file=…).listFiles()`, modo «solo analizar») | `mylar.CONFIG` sustituido por un objeto que devuelve «falso» salvo `ANNUALS_ON` y `IGNORE_SEARCH_WORDS`; `logger` nulo; `helpers` vacío. **Lo que simula el doble puede alterar el resultado** (p. ej. opciones de configuración que en una instalación real estarían activas) |
| 7 | **Kavita** | `85721e1a452e` (ficha previa) | GPL-3.0 | **NOT RUN**: es .NET y no hay SDK en el entorno aislado; instalarlo (cientos de MiB) se descartó. Queda como revisión estática de la ficha previa (§2.1 de `benchmark-parsers-nombres-BL-INT7.md`): no se le puntúa | — |
| 8 | **Rebulk** (motor de GuessIt) | `a93b995197c0099f0c364a45079f01552e56c5b2` (v6.0.4 + 2, 2026-12-14) | **MIT** | **RUN** como biblioteca + **prototipo propio** de reglas (`proto_rebulk.py`, SHA-256 `7c114b05…7ce9`); **no** es una referencia semántica: no trae vocabulario de cómic | sin dependencias (`dependencies = []`; `regex` solo opcional) |

Huellas de los árboles extraídos (sha256 de la lista ordenada de ficheros): ComicTagger `97521230…3be7`, comicfn2dict `c0a0dc76…c577`,
Kapowarr `2cff7444…d0be`, Mylar3 `f2d2bdac…09c0`, Rebulk `b5c42e2b…01d5` (manifiesto completo en las notas).
**Pi 4/5: NOT RUN** (no se toca la Pi; §8). Rendimiento medido en x86.

## 2. Banco y expectativas

### 2.1 Composición

- **Banco principal (95 casos puntuados + 8 «PO»)**: 10 familias (a–j) con nombres sintéticos; cada caso lleva **el resultado esperado por especificación
  (7a y 7b §6, catálogo `RS-*`), escrito antes de ejecutar y no por lo que haga una referencia**: número editorial esperado (o «ninguno»), cifras que **no**
  pueden quedar como número individual, información que debe conservarse **con su rol**, y alternativas que deben seguir visibles cuando la
  especificación pide «indeterminada». Incluye los **defectos de 7a hallados al medir 6004 archivos** (H-01 rango con espacios, H-02 cifra+letra pegada, H-03 «Año N»,
  H-04 prefijo, H-07…H-10) en forma de equivalentes sintéticos; en (e) se construyeron **cinco variantes fieles** del nombre con prefijo `243- … v2 216 (2021)`
  (con y sin espacio tras el guion, texto adicional, corchetes, título largo, sin año) porque el original tenía texto extra y hay que reproducir el defecto
  antes de atribuirlo a una regla (§4, e).
- **Banco de contraste (34 + 1 «PO»)**: escrito **después de congelar** el prototipo de Rebulk y sin ejecutarlo contra él; otros nombres y giros (`Olmeque`).
- **Corpus de regresión** (`tests/corpus/parser-v1.json`): 41 casos, 25 con `correcto.parseo.numero` (solo se puntúa el número: §5).
- **Casos «PO»** (se informan aparte y no cuentan en los totales): aquellos cuyo esperado depende de una decisión pendiente (`Tomo N` como número, `38b`/`22.1` sin `#`, `Zorvak.02`,
  `Año N #25 - Anual`, y **«N de M»**: el corpus espera `numero=N`, mientras el borrador de 7b (`RS-F2`) lo trata como **parte** sin número editorial → **contradicción entre
  dos decisiones ya fijadas**). **Resuelta por el PO (2026-12-15):** se mantienen las expectativas del corpus (C-004, C-009, C-012) y `RS-F2` se divide en reglas por marcador (lo edita la sesión de la spec 7b; aquí no se reescribe). Con esa expectativa (`numero=N`), los dos casos de «N de M» del banco dan: prototipo C/C; 7a y ComicTagger P/P; comicfn2dict P/I; parser actual, Kapowarr y Mylar3 I/I; **no se han sumado a los totales** de §3, que no se rehacen.

### 2.2 Puntuación

- **Correcto (C):** el principal coincide con lo esperado (o no hay ninguno cuando no debe haberlo), **ninguna cifra prohibida** como número individual, **todos** los datos a
  conservar presentes **con su rol**, ninguna lectura prohibida y, si la especificación pide «indeterminada», alternativas visibles **sin imponer ganador**.
- **Parcial (P):** la información **está** en la salida pero con otro rol, sin rol (aparece solo en un campo de texto: serie, título, restos) o con un ganador impuesto.
  Para ComicTagger, comicfn2dict y Mylar3 «parcial» suele significar «la cifra va en el título o en los restos»: **conservada, no utilizable** como dato.
- **Incorrecto (I):** se pierde información, o una cifra prohibida queda como número y no se conserva en otro sitio.
- Aparte: **falsas extracciones** (cifra prohibida como principal), **información perdida**, **alternativas conservadas sin ganador impuesto** y **literal conservado** (ceros, letras).
- Normalización: cada referencia se lleva a un modelo común (`principal`, roles `vol/parte/total/anio/ini/fin/propio/sec/pos/altnum/tipo/suf`, cifras visibles, descartes).
  Cuando una herramienta marca «anual» y da un número, se lee como **número propio** (no como número de serie), para no penalizar su bandera.
  Kapowarr devuelve `float`: el literal (`03`, `38b`) **no se conserva**; su tupla de dos números se lee como rango.

### 2.3 Sesgos declarados (importa para leer los números)

1. **7a se diseñó con estas familias a la vista**: su ventaja en (e), (g), (h) es en parte de diseño, no un hallazgo de otra herramienta.
2. **El prototipo de Rebulk lo escribió quien conocía el banco** (y lo ajustó tras ver fallos del banco principal: anclaje de la cifra, año como extremo de rango, `_`, `3D`).
   Su resultado es un **techo de capacidad del motor con reglas hechas a medida**, no una referencia independiente. El contraste (escrito después, sin ejecutar) amortigua pero no elimina
   el sesgo: **mismo autor, mismas familias**, distinto vocabulario.
3. Los esperados son **míos** (por especificación) y revisables; los de contenido dudoso están marcados «PO».

## 3. Resultados por familia (correcto / parcial / incorrecto)

**Banco principal** (n entre paréntesis; los 8 casos «PO» excluidos)

| familia (n) | Parser actual | **BL-INT7a** | ComicTagger COMPL. | comicfn2dict | Kapowarr | Mylar3 | Rebulk (prototipo propio) |
|---|---|---|---|---|---|---|---|
| a) rangos (12) | 0/0/12 | 8/1/3 | 0/2/10 | 0/4/8 | 7/0/5 | 0/0/12 | 12/0/0 |
| b) tomos, partes, volúmenes (9) | 3/3/3 | 6/2/1 | 2/5/2 | 3/5/1 | 5/3/1 | 6/2/1 | 9/0/0 |
| c) anuales y especiales (9) | 6/0/3 | 8/0/1 | 3/2/4 | 0/0/9 | 3/0/6 | 0/0/9 | 9/0/0 |
| d) años y aniversarios (12) | 5/0/7 | 10/2/0 | 6/3/3 | 6/3/3 | 6/3/3 | 7/3/2 | 12/0/0 |
| e) prefijos de lectura (12) | 0/1/11 | 7/5/0 | 0/12/0 | 0/12/0 | 0/8/4 | 0/12/0 | 10/2/0 |
| f) sufijos, fracciones, decimales (9) | 6/1/2 | 9/0/0 | 7/0/2 | 6/1/2 | 3/1/5 | 9/0/0 | 9/0/0 |
| g) secundarios entre paréntesis (8) | 3/0/5 | 8/0/0 | 4/4/0 | 3/5/0 | 3/0/5 | 3/1/4 | 8/0/0 |
| h) numeraciones simultáneas (7) | 0/0/7 | 7/0/0 | 0/7/0 | 0/7/0 | 0/0/7 | 0/0/7 | 7/0/0 |
| i) negativos (cifras del título) (9) | 5/0/4 | 9/0/0 | 4/0/5 | 9/0/0 | 4/0/5 | 5/2/2 | 7/0/2 |
| j) varios sueltos tras el título (8) | 0/0/8 | 1/7/0 | 1/6/1 | 1/7/0 | 1/6/1 | 1/7/0 | 6/1/1 |
| **Total** | 28/5/62 | **73**/17/5 | 27/41/27 | 28/44/23 | 32/21/42 | 31/27/37 | 89/3/3 |
| falsas extracciones | 12 | **3** | 21 | 12 | 13 | 20 | 2 |
| casos con información perdida | 54 | **2** | 8 | 12 | 30 | 22 | 1 |
| ambiguos (14): alternativas visibles **sin ganador impuesto** | 0 | 7 | 2 | 1 | 5 | 7 | 11 |
| ambiguos: ganador impuesto | 12 | 7 | 12 | 13 | 8 | 7 | 2 |
| literal del principal conservado (de 51) | 30 | 50 | 29 | 49 | 25 | 48 | 50 |

**Banco de contraste** (34 casos; escrito después de congelar el prototipo)

| | Parser actual | BL-INT7a | ComicTagger | comicfn2dict | Kapowarr | Mylar3 | Rebulk (proto.) |
|---|---|---|---|---|---|---|---|
| **Total C/P/I** | 14/1/19 | 26/5/3 | 11/15/8 | 14/14/6 | 14/7/13 | 14/7/13 | 32/2/0 |
| falsas extracciones | 2 | 1 | 5 | 2 | 4 | 6 | 0 |
| información perdida | 18 | 2 | 3 | 4 | 9 | 7 | 0 |

Por familia (correcto/parcial/incorrecto), 7a: a 3/0/1 · b 2/1/0 · c 1/0/2 · d 4/0/0 · e 2/1/0 · f 4/0/0 · g 4/0/0 · h 2/0/0 · i 4/0/0 · j 0/3/0; ninguna externa supera a 7a en ninguna familia (empatan en a, b, d, f e i; en (h) las externas dan 0 de 2 y en (e) y (j) ninguna acierta). El desglose completo está en las notas (`informe.py`).

## 4. Lectura por familia (qué hace cada una y qué falla)

- **a) Rangos y R4.** El parser actual marca «pack» y **pierde los dos extremos** (0/12). **7a acierta 8/12** y **falla justo donde el hallazgo H-01 dijo**: `164 - 169` y
  `164 al 169` dejan el extremo final como número editorial y descartan el inicial (`cifra-en-titulo`) — viola R4; igual `núm. 164 al 169`, `01 al 12`. Es una **laguna de las reglas de 7a, no de la capa semántica**
  (con `164-169` pegado, 7a sí lo resuelve). Entre las externas solo **Kapowarr** da los dos extremos (tupla de `float`: pierde el literal y el sufijo final de `049-051a`; 7/12);
  el resto devuelve **un** número (típicamente el último o el primero) con el otro en el título o en los restos. Rebulk lo resuelve (12/12) porque el solver por defecto elimina las lecturas contenidas en el rango —
  y esa eliminación, sin motivo registrado, es la misma que perdería alternativas en otros casos (§7).
- **b) Tomos, partes, volúmenes.** `Vol 02` sin número editorial: 7a lo resuelve (volumen) pero el parser vigente lo toma como número (`issue_number=2`, 7a lo ve como volumen). **Hallazgo nuevo:** 7a **no reconoce `v2` sin «Vol»**
  (`Zorvak v2 #05`: el 2 se descarta como `cifra-en-titulo`; el parser actual sí da `volume=2`); afecta a 6 equivalentes de (e). Mylar3 y Kapowarr acotan bien volúmenes explícitos; Kapowarr **inventa `volumen 1`** cuando no hay (`assume_volume_number`).
- **c) Anuales y especiales.** 7a 8/9; falla `Special #3` (en inglés singular, con `#`: no emite `tipo` ni `numero_propio`, deja el 3 como número editorial) y `Anual 2008 #3` (descarta 2008 como `anio-en-titulo` y tampoco emite tipo).
  ComicTagger y Kapowarr reconocen «Annual» (bandera) pero **no «Anual»/«Especial»** en español ni separan el número propio del de serie en `#12 Annual 2`; comicfn2dict **ni siquiera «Annual»** (lo deja en la serie, `Zorvak Annual`) y Mylar3 (con el doble mínimo, §1) tampoco lo marca (`booktype: issue`): 0/9 ambos.
- **d) Años y aniversarios.** Los años **antes del número** (`Zorvak 1999 #12`, `Zorvak 2021 12`) los deja 7a como `anio-en-titulo` descartados: la información está, **sin rol `anio`** (parcial). Las externas aciertan 6–7 de 12.
- **e) Prefijos de lectura.** **Ninguna referencia separa el prefijo** `243- …`/`051 - …` como posición: ComicTagger, comicfn2dict y Mylar3 lo meten en la **serie** (`243`) o en un campo extraño (Mylar3 `alt_series`); ninguna lo puntúa más allá de «parcial».
  7a da `pos` para ` - ` (7/12) y **no** para `243- ` sin espacio (cinco equivalentes: 243 queda como `cifra-en-titulo` y `v2` como descartado). Los cinco equivalentes fieles dan el **mismo** resultado, de modo que el defecto reproduce con el nombre mínimo y se atribuye a dos
  reglas independientes: separador `\d+- ` sin espacio y `v\d` sin «Vol».
- **f) Sufijos y decimales.** 7a 9/9 con `#`; sin `#` (`38b`, `22.1`) los **descarta** (H-02, casos «PO»). Mylar3 9/9; Kapowarr 3/9 (`#38b` → `38.02`: pierde el literal); ComicTagger 7/9.
- **g) Secundarios entre paréntesis.** 7a 8/8: protege `99 páginas`, `300 dpi`, `[99]`. ComicTagger y comicfn2dict dejan `(99)` en «restos»: conservado sin rol.
- **h) Numeraciones simultáneas (acumulada, etapa, portada).** **Solo 7a y el prototipo** (7/7). Las demás: **0/7** — ninguna tiene el concepto: las que devuelven restos conservan `(acumulado 122)` como cadena sin rol.
  Esta es **la ventaja diferencial** que pedía el PO y **no tiene referencia que adoptar**.
- **i) Negativos.** `X+66`, `3D`, `2000 y pico`, `20 años`: 7a y comicfn2dict 9/9; Kapowarr y ComicTagger toman el número del título (falsas extracciones 13 y 21 en total).
- **j) Varios sueltos (D3-SUELTO).** **Ninguna referencia conserva las alternativas sin imponer un ganador** (todas eligen «el último» o «el primero»): 7a conserva las cifras pero elige la última (`gan` impuesto en 7 de 8; H-07, H-08). Esto **no se arregla con otra
  referencia**: es la política que 7b debe definir (`indeterminada`) y es **lo que justifica la capa**.

## 5. Corpus de regresión (25 casos con `numero` esperado, 2 de ellos «sin número»)

Solo se puntúa el principal; ids de `tests/corpus/parser-v1.json`.

| Referencia | Principal correcto | Principal erróneo | Fallos (ids) |
|---|---|---|---|
| Parser actual | 21/25 | 2 | C-001, C-002, C-004, C-009 |
| **BL-INT7a** | 22/25 | **0** | C-004, C-009, C-012 (los tres son «N de M»: 7a da `parte`+`total`, sin número — ver §2.1) |
| ComicTagger COMPLICATED | **23/25** | 2 | C-001, C-002 |
| comicfn2dict | 22/25 | 3 | C-002, C-004, C-009 |
| Kapowarr | 18/25 | 7 | C-001, C-002, C-004, C-006, C-009, C-029, C-030 |
| Mylar3 | 21/25 | 4 | C-001, C-002, C-004, C-009 |
| Rebulk (proto.) | 23/25 | 1 | C-001, C-012 |

ComicTagger acierta más «N de M» (reconoce `1 de 4` como número 1 + total 4), **que es lo que el corpus espera pero lo que el borrador de 7b (`RS-F2`) no**: antes de ponderar esta fila hay que cerrar esa contradicción.

## 6. Aporte neto sobre la línea base (parser actual ∪ 7a)

La comparación del §4.4 es «frente al parser actual»; la arquitectura en discusión parte de **parser + 7a**. Casos aciertos de la referencia **que ni uno ni otro aciertan** (de 26 con ambos fallando, sobre banco + contraste):

| | ComicTagger | comicfn2dict | Kapowarr | Mylar3 | Rebulk (proto.) |
|---|---|---|---|---|---|
| (a) rangos | 0 | 0 | 1 | 0 | 5 |
| (b) | 0 | 0 | 1 | 1 | 1 |
| (c) | 0 | 0 | 0 | 0 | 1 |
| (d) | 0 | 0 | 0 | 2 | 2 |
| (e) | 0 | 0 | 0 | 0 | 6 |
| (j) | 0 | 0 | 0 | 0 | 9 |
| **Total** | **0** | **0** | **2** | **3** | 24 |

Lo que Kapowarr y Mylar3 «ganan» es **un único rasgo cada uno** (rango con espacios; `v2`/año antes del número), ya cubierto por una regla trivial de 7a. Los 24 del prototipo son **reglas propias** (no una capacidad externa): los 26 casos son
**lagunas de reglas de 7a** (rango con espacios y `al`, `v2`, `243-`, año antes del número, `Special #3`) y **política de resolución** (todo (j)). Un arreglo de 7a sin motor cubre los primeros; (j) es lo nuevo de 7b.

## 7. Rebulk como componente de resolución de conflictos (componente 8)

Pregunta del PO: ¿**adoptar**, **adaptar su modelo** o **implementar solo lo que necesitamos**? Evidencia (ejecutada salvo lo indicado):

| Criterio | Evidencia | Lectura |
|---|---|---|
| **Modelo de datos** | `Match` con `span`, `name`, `value`, `tags`, `children`, `parent`, `private`, `initiator`, `conflict_solver`; `Matches` con `at_span`, `conflicting`, `holes`, `named`, `range`; reglas con `priority`/`dependency` (`rebulk/rules.py:67-` , `match.py`) | Es exactamente el vocabulario de «lecturas con intervalo que compiten»; **sirve como modelo** |
| **Conservación de alternativas** | **Por defecto el perdedor desaparece**: con `\d+` y `\d+ - \d+` sobre `Zorvak 164 - 169 (2005)` quedan `2005` y `164 - 169` y **se pierden `164` y `169`** (`ConflictSolver`, `rebulk/processors.py:45-107`: solo `log`). Para conservarlas hay que pasar un solver `lambda a, b: None` **a cada patrón** (con ello quedan las cuatro) | El comportamiento por defecto es **contrario a R7**; conservar es posible, pero es **apagar su mecanismo central** |
| **Motivos de descarte** | **No existe** el concepto: lo retirado no deja registro (solo `log`); el motivo hay que ponerlo como **etiqueta** (`tags`) con reglas propias (así lo hace el prototipo: `d:extremo_de_rango`…) | Se construye igual |
| **Cobertura del catálogo `RS-*`** | Prototipo propio (106 líneas: ≈ 20 patrones + 4 reglas) cubre rangos, volumen, parte, N de M, año, anual/propio, alternativa, secundaria, protecciones, prefijo, principal/alternativas: **89/95** y **32/34** en el contraste (§3). **Sesgo declarado en §2.3**. Falla donde hacen falta heurísticas de título (`20 años`, `4 Fantasticos`) y el prefijo sin separador | Puede **alojar** las reglas; **las reglas siguen siendo nuestras** |
| **Dependencias y RAM** | `dependencies = []` (`regex` opcional); ≈ 4,5 kLOC de biblioteca; **RSS al importar ≈ 6,0–6,4 MiB** (cota superior: incluye módulos estándar que la app ya carga; el coste incremental dentro de la app: NOT RUN) | Sin dependencias transitivas, pero ocupa **≈ 75–80 % del presupuesto de memoria propuesto** (§8) |
| **Rendimiento en nombres cortos** | Motor vacío **33 µs**; un patrón regex **111 µs** (≈ +78 µs por patrón); prototipo completo **366 µs/nombre** (p95 541 µs); sobre lecturas **ya observadas** (inyectadas como `Match`, sin volver a trocear): **231 µs** con 5 lecturas y las 4 reglas. Pico `tracemalloc` ≈ 0,5 MiB para 174 nombres | Supera el presupuesto de 7b (≤ 150 µs, §8) tanto como motor completo como solo reglas |
| **Licencia** | **MIT** (`LICENSE`); compatible con GPL-3.0 como dependencia (permisiva; obliga a conservar su aviso); GuessIt (LGPL-3.0) no se usa y no hace falta | Sin barrera legal. Si se usara como dependencia: justificación CLAUDE.md §2 + aviso en el listado de terceros |
| **Mantenimiento** | v6.0.4 (2026-12-07); 361 commits, **95 en los últimos seis meses**; **un solo autor** (≈ 336 de 361: `Toilal` y `Rémi Alvergnat` son la misma persona; el resto, bots) | Activo pero **factor autobús 1** |
| **Qué haría falta para adoptarlo** | Un adaptador 7a → `Match` (inyección), reglas `RS-*` como `Rule`, un solver «conservar» global, etiquetas de motivo y su traducción a `Razon`; mantener el contrato de salida independiente del motor | Trabajo **del mismo orden** que implementar la tabla de reglas propia, más la dependencia |

**Argumento decisivo (PO):** para conservar las interpretaciones descartadas habría que **desactivar su resolución predeterminada de conflictos** y aportar nuestras propias reglas.

**Veredicto técnico (aprobado por el PO el 2026-12-15):** *adoptar el paquete*: **no** (decidido) (comportamiento por defecto opuesto a R7, coste fuera de presupuesto, un solo mantenedor, sin ahorro de reglas).
*Adaptar su modelo*: **sí** — coincidencia con intervalo + etiquetas de procedencia + reglas con prioridad explícita + solver enchufable que por defecto **conserva**. *Implementar solo lo mínimo*: ≈ una dataclass `Lectura`, una tabla ordenada de reglas `RS-*` sobre lecturas que
ya traen `inicio/fin` (7a las trae), y una comprobación de solape (la que 7a ya hace con `reclamado`). Es reversible: **el contrato de salida de 7b no depende del motor** (spec §1.1).
Disparadores para reabrirlo: (1) más de ≈ 25 reglas que interactúen o necesidad de reordenarlas declarativamente (**umbral provisional**, sin medir); (2) una variante integrada que mida **≤ 150 µs en la Pi**; (3) un segundo mantenedor.

## 8. Presupuesto absoluto de rendimiento y memoria (propuesta; decide el PO)

Sustituye el criterio relativo «no peor que 2×» del §4.4. **Provisional; medición definitiva en Pi 4 real (aquí NOT RUN).** **No se aplica ningún factor de conversión x86→Pi:** la versión anterior de esta ficha suponía 5× y el PO la corrigió: la medición real de 7a en la Pi 4 fue ≈ **182 µs/nombre (con carpeta)** frente a ≈ 165 µs en este banco x86 (condiciones no idénticas), cifras que **no respaldan** ese factor.

Medido en x86 (174 nombres; media por nombre): parser actual **63 µs**; 7a **165 µs**; ambos **236 µs** (6004 nombres ≈ 1,4 s). Pico `tracemalloc` de los dos juntos ≈ 0,3 MiB para los 174.

| Magnitud | Presupuesto provisional | Justificación |
|---|---|---|
| Tiempo **añadido por 7b** por nombre, sobre lecturas ya observadas | **≤ 150 µs** (x86) | Mantiene la cadena `parser + 7a + 7b` **≤ 400 µs** (7a ya cuesta 165); una pasada de 6004 nombres (modo sombra, spec 9) quedaría ≤ 2,4 s en x86 |
| Tiempo de la **cadena completa** por nombre | **≤ 400 µs** (x86) | idem |
| **Memoria residente añadida** por 7b (incluida la importación) | **≤ 8 MiB** | ≈ 1,6 % del límite de 512 MiB del contenedor (CLAUDE.md §1), compartido con otros procesos de la Pi |
| Memoria **transitoria** por nombre | **≤ 1 MiB** | evita fragmentación en una Pi con memoria compartida |
| Dependencias de producción nuevas | **0** en esta fase | decisión del PO; CLAUDE.md §2 |

Las cifras de Pi (tiempo y memoria) se fijan midiendo en Pi 4 real, con autorización aparte.

**Aplicado a las opciones:** Rebulk (prototipo completo 366 µs, solo-reglas inyectadas 231 µs, ≈ 6 MiB **de importación**) **no cumple el tiempo** ni deja margen de memoria;
una tabla de reglas en Python puro sobre lecturas ya observadas **debe medirse al implementarse** (no se midió aquí: NOT RUN). 7a (165 µs) ya cuesta por sí sola más que lo que se concede a 7b: es el motivo por el que la resolución **no debe volver a trocear el nombre**.

## 9. Criterio de adopción de componentes (§4.4, aplicado)

Provisional del §4.4: (a) ≥ 3 casos adicionales correctos en una dimensión frente a la línea base; (b) sin aumentar las falsas extracciones; (c) conserva las interpretaciones sin imponer ganador; (d) **presupuesto absoluto de §8** (sustituye al relativo).

| Referencia | (a) ≥ 3 adicionales | (b) sin más falsas extracciones | (c) conserva sin ganador | (d) presupuesto §8 | Resultado |
|---|---|---|---|---|---|
| ComicTagger COMPLICATED | 0 (§6) | **no** (21 frente a 12) | no (un valor por campo) | 313 µs y 12,5 MiB: **no** | no cumple |
| comicfn2dict | 0 | igual (12) | no (1/14 ambiguos) | 139 µs y 6,7 MiB: sí, **justo** | no cumple (a, c) |
| Kapowarr | 2 | **no** (13 frente a 12) | no (`float`, pierde el literal) | 85 µs sí; 10,3 MiB de import: **no** (memoria) | no cumple |
| Mylar3 (con doble) | 3 (`v2`, año antes) | **no** (20) | no | 175 µs y 16,6 MiB: **no** | no cumple |
| Rebulk (motor) | — (no es referencia semántica; 24 son reglas propias) | 2 | solo con solver global «conservar» | 231–366 µs / 6 MiB: **no** | **no se adopta como dependencia**; modelo sí (§7) |

(La memoria de import es una cota: incluye el intérprete y módulos estándar ya cargados por la app.)

## 10. Decisión por componente (orden del PO: adoptar → adaptar → extender → construir → descartar)

| # | Componente de 7b | Decisión | Evidencia y parte insuficiente de lo existente |
|---|---|---|---|
| 1 | Lexer / fragmentos | **Adoptar lo propio** (7a, ya aprobado) | Ninguna referencia mejora el aporte neto (0 en ComicTagger); decisión del PO del 2026-12-14 |
| 2 | Reglas de forma (rangos, volumen, anual, años, protecciones) | **Extender lo propio** (cerrar las lagunas de 7a: `al`/espacios, `v2`, `243-`, año antes, `Special #`) | Los 26 casos sin acierto son lagunas de reglas; Kapowarr aporta la **idea** de tupla de rango (ya adaptada) y nada más; el código no se copia |
| 3 | **Motor de resolución de conflictos** | **Adaptar el modelo de Rebulk; construir la parte mínima propia** | §7: lo que ofrece el paquete es lo contrario de lo que R7 pide por defecto; reglas y motivos son propios de todas formas |
| 4 | Posiciones de lectura | **Construir sobre lo propio** (7a ya da 7/12; ninguna referencia separa el prefijo) | familia (e): 0 en todas las externas; Mylar3 `reading_order` no aplicó (solo en arcos) |
| 5 | Anuales / especiales con número propio | **Extender lo propio** | externas: bandera sin número propio; español: 0/9 en comicfn2dict y Mylar3 |
| 6 | **Numeraciones simultáneas** (acumulada/etapa/portada) | **Construir** (ventaja diferencial) | familia (h): 0/7 en todas las externas; propuesta propia |
| 7 | **Conservación de la incertidumbre** (varios candidatos sin ganador) | **Construir** (ventaja diferencial) | familia (j): ninguna referencia conserva alternativas sin imponer ganador (7a las conserva pero impone el último) |
| 8 | Identificación de ediciones (compatibilidad con E4) | **Construir** (límite) | sin referencia; fuera del alcance de este banco |
| 9 | Hipótesis del parser actual | **Adoptar lo propio** como lectura de origen `parser_actual` | 21/25 en el corpus; 12 falsas extracciones: por eso es **hipótesis** |
| 10 | Referencias externas (ComicTagger, comicfn2dict, Kapowarr, Mylar3, Kavita) | **Descartar** como componente de 7b; **ComicTagger como testigo de pruebas** y f2d idem | §9; Kavita **NOT RUN** |

## 10 bis. Decisión del PO por referencia (2026-12-15)

| Referencia | Decisión | Qué se adapta (idea, no código) |
|---|---|---|
| **Rebulk** | **Adaptar** | representación de coincidencias, intervalos, relaciones y reglas de conflicto; sin la dependencia |
| **GuessIt** | **Adaptar** | resolución contextual de interpretaciones competidoras |
| **Kapowarr** | **Adaptar** | detección de solapamientos, rangos y exclusiones |
| **Mylar3** | **Adaptar** | tratamiento contextual de prefijos y marcadores de volumen |
| **ComicTagger** | **Aprovechar** | reconocimiento de formatos y expresiones «N de M» (sin incorporar su lexer, §0 del benchmark del lexer) |
| **comicfn2dict** | **Mantener el principio** | trazabilidad hasta el texto original |
| **Kavita** | **Referencia documental** | pendiente de evaluación ejecutable (**NOT RUN**) |

Esto matiza el «descartar» de la fila 10 de §10: se descarta como **dependencia o componente ejecutable**, no como fuente de ideas. Las ideas se reimplementan con pruebas propias (§11).

## 11. Riesgos legales

- **Rebulk (MIT):** sin barrera; si se adoptara como dependencia habría que listar su aviso. **No se copia código** (solo se estudió; el prototipo es propio y vive fuera del repo).
- **Kapowarr, Mylar3, comicfn2dict (GPL-3.0), Kavita (GPL-3.0):** se tomó **solo la idea** (CLAUDE.md §13); no se reutiliza código, expresiones regulares ni listas. Ejecutarlos en un entorno aislado no es redistribuirlos.
- **ComicTagger (Apache-2.0):** la procedencia del lexer (`wsfmt` sin licencia, aviso BSD-3 de Go ausente) **sigue sin resolverse** y no hace falta resolverla porque no se incorpora (decisión del 2026-12-14); el `Parse` de COMPLICATED **no** se evaluó como candidato a vendorizar.
- **`text2digits`** (MIT) solo se instaló en el venv aislado de la medición.

## 12. Qué no puede decidirse sin validación humana, límites (NOT RUN) y consecuencias para la spec 7b

**No decidible aquí (depende de la hoja de revisión del PO, aún sin responder):**
1. **El acierto real** de cualquier combinación sobre la biblioteca: este banco mide **capacidad** con esperados escritos por especificación, no la prevalencia ni el acierto en 6004 archivos.
2. Los casos «PO» aún abiertos: `Tomo N`, `38b`/`22.1` sin `#` (H-02), `Zorvak.02`, `Año N #25 - Anual` (PM-6).
3. Qué `RS-D*` aprobar para (j) y (e) (¿gana el prefijo? ¿el último? ¿ninguno?): el banco muestra que **ninguna referencia** responde, no cuál es la correcta.
4. El factor real Pi/x86 y el presupuesto definitivo.

**NOT RUN:** Kavita (.NET, sin SDK); **Pi 4/5** (tiempos y memoria); coste incremental de RAM dentro de la app; Mylar3 con configuración real (solo doble mínimo); la variante «tabla propia sobre lecturas observadas» (aún no existe; presupuesto §8 por validar al implementarla);
`filenameparser.py` de ComicTagger fuera de `Parse`. Las medidas de tiempo son medias sobre 174 nombres, 20–200 repeticiones, ±20 % entre pasadas.
Otros límites: el prototipo de Rebulk está **ajustado al banco** (§2.3); los esperados son míos; Kapowarr se ejecutó con `assume_volume_number=True` (valor por defecto).

**Consecuencias sugeridas para `especificacion-BL-INT7b.md` (para su autor; esta ficha no la toca):**
- §1.1: decisión del motor = **«adaptar el modelo, implementar lo mínimo propio»** (a confirmar por el PO), con los disparadores del §7 y el presupuesto de §8; sin dependencia nueva.
- Añadir como lagunas de 7a (hallazgos nuevos, para BL-INT7a, **no** de 7b): `v2` sin «Vol» se descarta; `Special #N` / `Anual 2008 #N` no emiten tipo; `N- ` sin espacio no es prefijo; `164 al 169` y `164 - 169` violan R4 (H-01 ampliado); `Vol 02 12a` pierde `12a` (H-02).
- «N de M»: **resuelto por el PO** (corpus manda; `RS-F2` dividida por marcador); incorporarlo al congelar `C7b-08`.
- Criterio S-9: sustituir «no peor que 2×» por las magnitudes de §8.

## 13. Reproducción

Guiones, banco, prototipo y resultados en bruto (**fuera del repo**): `…/side-session-notes/local_ebc0edb9-30bd-47cc-b34e-a097ab35dc40/fase2-semantica/` (`harness/`: `banco.py`, `banco_holdout.py`, `ref_*.py`, `puntuar.py`,
`informe.py`, `correr.sh`; `out/`: salida cruda por referencia, rendimiento y huellas). Cada referencia se ejecuta en su directorio vacío con `unshare -rn … python -I`; la normalización y la puntuación son un paso posterior sobre la salida cruda.
Huellas: `proto_rebulk.py` `7c114b05…7ce9`, `banco.py` `d2a48e7b…81e6`, `banco_holdout.py` `54a8d244…37b7`, `puntuar.py` `4b3614a5…162a`. Caducidad (CLAUDE.md §13 / `benchmark-referencias.md`): 60 días o un cambio de commit de cualquier referencia.
