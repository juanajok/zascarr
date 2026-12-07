# Especificación BL-IA01 — Medir cuántos pendientes deja ambiguos el emparejador (G0)

- **Historia:** #1299 (épica #1297, fase 0). **Marco:** [ADR 0031](../adr/0031-asistente-ia-opcional.md), punto 12 (puerta G0).
- **Estado:** **aprobada por el PO** el 2026-12-05, con las recomendaciones de §8 (ambiguo = empate + bajo umbral; lo devuelto a revisión, no evaluable dentro de P; umbral D-6 propuesto, parametrizable).
- **Base verificada:** `origin/main` `affc82e2` (2026-12-05).
- **Tipo:** medición de solo lectura. Sin interfaz, sin migraciones, sin dependencias nuevas, sin tráfico de red salvo la conexión a la base de datos.

## 1. Problema y resultado deseado

La sugerencia con IA (#1304) solo merece construirse si el emparejador deja **bastantes** pendientes que una IA, con los candidatos ya calculados, podría ayudar a resolver. Hoy no lo sabemos. El resultado de esta historia es **una cifra reproducible con su margen de incertidumbre** y un veredicto de G0 (alcanzado, no alcanzado o no evaluable), obtenido en la Pi sin sacar de ella ningún dato identificable.

## 2. Lo que ya existe (verificado en `affc82e2`)

- **Qué es un pendiente.** `ReviewService._condiciones_pendientes()` (`src/zascarr/services/review.py:133-140`): `files.issue_id IS NULL`, `files.review_dismissed = false` y `files.metadata->>'match_status' = 'unsorted'`. `count_pending()` (`:152`) es el recuento que muestra el menú.
- **Qué guarda el emparejador al no decidir.** Al registrar o importar, `metadata` recibe `match_status`, `match_score`, `notes` (lista de textos) y `candidates` (lista de `{series_id, title, start_year, score}`, ordenada por `score` descendente): `services/importer.py:979-983`, `services/library_adopter.py:749-753` y `:1051-1056`; serialización en `services/importer.py:533` (`serialize_candidates`).
- **Por qué no decide.** `SeriesMatcher.decide()` y `_resolve()` (`src/zascarr/core/matcher.py:466-707`) devuelven `UNSORTED` con una **nota cuyo comienzo es fijo** según el motivo. La nota es texto libre que incluye títulos: el motivo se reconoce **solo por su prefijo** (tabla de §4.2).
- **Otros caminos que dejan un archivo pendiente** sin una decisión nueva del emparejador: borrar una serie (`services/borrado_serie.py:95-96`) y la limpieza de calidad L3 (`services/limpieza_calidad.py:164-165`) guardan `match_status_previo` y ponen `unsorted` conservando las notas y candidatos de la decisión anterior; la importación que no puede crear el número añade «no se pudo crear el número al importar» al final de las notas (`services/importer.py:1033-1036`).
- **Patrón de las mediciones.** `scripts/medicion/censo_identidad.py` y `censo_calidad.py` corren en `BEGIN TRANSACTION READ ONLY` e imprimen solo agregados.

## 3. Cambios respecto a la tarjeta #1299

| Tarjeta | Esta especificación | Por qué |
|---|---|---|
| Depende de #1298 | Sin dependencia | El ADR que pedía #1298 ya es el 0031 (#1429). |
| «Ambiguo» por la diferencia `score₁ − score₂` | «Ambiguo» por el **motivo que registró el emparejador** (§4.3). La distribución de diferencias se publica como dato descriptivo, sin peso en G0 | La tarjeta advierte que dos candidatos o una diferencia pequeña no prueban ambigüedad; el motivo registrado sí es la decisión real. |
| Pendientes con número detectado por `parse_comic_filename` | Se elimina | Ejecutar hoy el parser mide al parser actual, no la decisión guardada; además obliga a leer nombres. El motivo «sin número en el nombre» ya lo cuenta. |
| Variable de entorno para la conexión | La **misma URL que usa la app**: `zascarr.database.database_url`, dentro del contenedor | CLAUDE.md §3.2: el script no lee variables por su cuenta. En Compose la URL no está en `get_settings().database_url`: `database.py:18-23` la compone con `ZASCARR_DB_PASSWORD` (`utils/credenciales.url_bd_compose`). |
| Umbral fijo | Umbral D-6 **parametrizable**, con el propuesto por defecto y registrado en la salida | D-6 sigue pendiente del PO. |
| Veredicto sí/no | Tres valores: alcanzado, no alcanzado, **no evaluable**, con cotas (§4.5) | La tarjeta exige declarar «no evaluable» cuando no hay fiabilidad. |

## 4. Contrato

### 4.1 Población y foto

- **Población (P):** las filas de `files` que cumplen exactamente las condiciones de `ReviewService._condiciones_pendientes()` sin `solo_sugerencia`. El script **importa y reutiliza** esas condiciones; no las copia.
- **Foto coherente:** toda la medición corre en **una sola transacción** `REPEATABLE READ, READ ONLY`. Lee, en ese orden, las filas de P (solo `metadata->'notes'`, `metadata->'candidates'` y la presencia de `metadata->'match_status_previo'`), el conjunto de `series.id` y `series.tradition` vigentes, y `alembic_version`. Nunca lee `file_path`, `file_name` ni `root_id`.
- **Ninguna escritura.** Postgres rechaza cualquier escritura en la transacción; el script no emite `INSERT`, `UPDATE`, `DELETE`, DDL ni `SET` persistentes.

### 4.2 Motivo registrado

El motivo de un pendiente es el de **la primera nota** de `metadata.notes` cuyo comienzo coincide con un prefijo de esta tabla. Las comparaciones son por prefijo exacto, sensible a mayúsculas, sobre el texto tal cual.

| Clave | Prefijo de la nota | Origen |
|---|---|---|
| `empate` | `empate ambiguo:` | `matcher.py:594` |
| `bajo_umbral` | `ningún candidato supera umbral` | `matcher.py:575` |
| `sin_titulo` | `sin título/número tras capas 0-1` | `matcher.py:505` |
| `sin_numero` | `sin número en el nombre` | `matcher.py:523` |
| `anual_sin_serie` | `parece un anual y no hay una serie anual` | `matcher.py:549` |
| `guarda_volumen` | `volumen distinto:` | `matcher.py:270` |
| `guarda_edicion` | `número '` (y la nota contiene `compartido entre ediciones`) | `matcher.py:665` |
| `guarda_coleccion` | `el número '` (y contiene `mezcla varias` o `ya tiene archivos con`) | `matcher.py:681`, `:688` |
| `guarda_especial` | `parece un especial` | `matcher.py:698` |
| `numero_no_creado` | `no se pudo crear el número al importar` | `importer.py:1036` |

Los prefijos viven en una constante del script; una prueba (§6, P11) comprueba que cada prefijo y cada fragmento fijo («compartido entre ediciones», «mezcla varias», «ya tiene archivos con») sigue apareciendo en el código del emparejador o del importador (algunas notas son f-strings partidas en dos líneas: se buscan sus fragmentos literales), para que un cambio de texto no rompa la medición en silencio.

### 4.3 Clasificación de cada pendiente (orden de precedencia)

Una función pura `clasificar(meta, series_vigentes) -> Clase` asigna **una sola** clase, la primera que aplique:

1. **`no_evaluable:sin_datos`** — `notes` ausente o que no es una lista, o `candidates` presente y que no es una lista, o algún candidato sin `series_id` en forma de UUID o sin `score` numérico entre 0 y 1.
2. **`no_evaluable:devuelto`** — tiene `match_status_previo`: las notas describen una decisión anterior, no la que lo dejó pendiente.
3. **`no_evaluable:motivo_desconocido`** — ninguna nota empieza por un prefijo de §4.2.
4. Con el motivo reconocido, se cuentan los **candidatos vigentes** (su `series_id` existe hoy en `series`):
   - `empate` con **≥ 2 vigentes** → **`ambiguo:empate`**.
   - `empate` con < 2 vigentes y algún candidato no vigente → **`no_evaluable:obsoleto`**. Con < 2 candidatos guardados y ninguno obsoleto → `no_evaluable:sin_datos` (un empate necesita dos).
   - `bajo_umbral` con **≥ 1 vigente** → **`ambiguo:bajo_umbral`**.
   - `bajo_umbral` sin candidatos guardados → **`no_ambiguo:sin_candidatos`**.
   - `bajo_umbral` con candidatos, todos no vigentes → **`no_evaluable:obsoleto`**.
   - Cualquier otro motivo → **`no_ambiguo:<clave>`** (p. ej. `no_ambiguo:sin_numero`, `no_ambiguo:guarda_volumen`).

**Por qué esta definición.** El diseño aprobado de la primera historia (ADR 0031, puntos 6 y 12) envía al modelo **candidatos ya calculados** para que elija uno o se abstenga. Solo puede ayudar donde el emparejador tenía candidatos reales y no se atrevió a elegir: el empate (`matcher.py:578-596`, que nunca se resuelve eligiendo el primero) y los candidatos por debajo del umbral (`:569-577`). Las guardas (volumen, edición, colección, especial, anual) son **frenos deliberados de seguridad**: no son dudas que una IA deba resolver. «Sin título» y «sin número» no tienen la decisión que la IA tomaría (la serie, o el número que debe poner la persona).

### 4.4 Agregados

Siempre enteros, sin identificadores ni textos de la biblioteca:

- `total` = |P|.
- Recuento por **clase** (todas las de §4.3, también las que valgan 0).
- `ambiguos` = `ambiguo:empate` + `ambiguo:bajo_umbral`; `no_evaluables` = suma de `no_evaluable:*`.
- **Descriptivo (no cuenta para G0)**, solo sobre `ambiguo:*`:
  - diferencia entre los dos primeros candidatos **vigentes** (`score₁ − score₂`) en tramos `[0, 0,05)`, `[0,05, 0,10)`, `[0,10, 0,15)`, `≥ 0,15` y `un_solo_candidato`;
  - tradición de la serie del primer candidato vigente (valores de `ComicTradition`; `desconocida` si es nula).

### 4.5 Veredicto de G0

- **Umbral (D-6, parametrizable):** número mínimo `N` (por defecto 100) **o** porcentaje mínimo `Q` (por defecto 15) de P. Se comprueba con enteros: `a ≥ N` o `100·a ≥ Q·total`.
- **Cotas:** inferior `a_min = ambiguos`; superior `a_max = ambiguos + no_evaluables` (el peor caso: que todo lo no evaluable fuera ambiguo).
- **Veredicto:**
  - **`alcanzado`** si `a_min` cumple el umbral;
  - **`no_alcanzado`** si `a_max` no lo cumple (incluye `total = 0`);
  - **`no_evaluable`** en otro caso: lo que no se puede evaluar basta para cambiar la decisión.
- Los porcentajes se muestran con **un decimal, redondeo a la mitad hacia arriba**, sobre `total`; el veredicto usa los enteros, nunca el porcentaje redondeado.

### 4.6 Ejecución, salida y errores

- **Fichero:** `scripts/medicion/medir_ambiguedad_cola.py` (fuera del paquete; solo stdlib, `sqlalchemy` y `asyncpg`, ya presentes).
- **Cómo se ejecuta en la Pi** (dentro del contenedor de la app, para usar su conexión a la base (`zascarr.database.database_url`), su versión del código y su `BUILD_SHA`; no se copia nada a la imagen):

  ```bash
  docker exec -i zascarr-orquestador python - --umbral-numero 100 --umbral-porcentaje 15 < scripts/medicion/medir_ambiguedad_cola.py
  ```

- **Salida (stdout):** un único JSON, `version_esquema: 1`:

  ```json
  {"version_esquema": 1, "fecha_utc": "…", "sha_desplegado": "…|desconocido",
   "alembic": "…", "garantias": {"solo_lectura": true, "aislamiento": "repeatable read"},
   "umbral": {"numero": 100, "porcentaje": 15},
   "total": 0, "por_clase": {"ambiguo:empate": 0, "…": 0},
   "ambiguos": 0, "no_evaluables": 0,
   "cotas": {"min": 0, "max": 0, "pct_min": "0,0", "pct_max": "0,0"},
   "veredicto_g0": "alcanzado|no_alcanzado|no_evaluable",
   "descriptivo": {"diferencia": {"…": 0}, "tradicion": {"…": 0}}}
  ```

  `sha_desplegado` sale de `BUILD_SHA` del contenedor; si está vacío, `desconocido`. `garantias` se lee de la propia transacción (`current_setting('transaction_read_only')` y `current_setting('transaction_isolation')`), no se declara a mano.
- **Errores** (stderr, en español llano, sin URL, usuario, contraseña, rutas ni textos de la base; código de salida distinto de 0):
  - sin conexión a la base → «No se pudo conectar con la base de datos de ZascArr. ¿Está en marcha el contenedor?» (código 2);
  - la base no está migrada o falta una tabla → «La base de datos no tiene la estructura esperada; actualiza ZascArr antes de medir» (código 3);
  - parámetros de umbral inválidos (`N < 0`, `Q` fuera de 0–100) → mensaje del parámetro (código 64).
- **Nada se escribe en disco.** El informe lo redacta una persona a partir del JSON.

### 4.7 Informe

`docs/design/ia-medicion-cola-AAAA-MM-DD.md`: el JSON tal cual, la fecha, el SHA desplegado, el umbral usado y el veredicto, más una frase por cifra. **Prohibido** añadir nombres, rutas, títulos, identificadores o ejemplos reales. El PO anota su decisión de G0 en la épica #1297.

### 4.8 Revisión 2 del clasificador (aprobada por el PO el 2026-12-07)

**Motivo.** Tras reclasificar la cola con el emparejador actual (BL-IA01c, informe `ia-reclasificacion-2026-12-07.md`) la medición dejó **40** pendientes como `motivo_desconocido` que en realidad son **decisiones en las que el emparejador de hoy elige serie**, y **225** como `sin_titulo` que en su mayoría **tienen título y les falta el número**: la nota `sin título/número tras capas 0-1` sale cuando el nombre no da título **y** número a la vez (`decidir_por_nombre` solo pasa el título si también hay número). El PO pide corregir el clasificador **antes de fijar la muestra de G0-b** (diseño #1438, §4.2).

**a) Decisiones que eligen serie.** Si ninguna nota empieza por un motivo de «no decidir» (§4.2), se busca un motivo de **serie elegida**, con estos prefijos (`core/matcher.py`):

| Prefijo | Origen |
|---|---|
| `alias local aprendido` | `matcher.py:539` |
| `serie alternativa exacta:` | `matcher.py:565` |
| `desempatado por la carpeta:` | `matcher.py:586`, `:602` |
| `desempatado por el número:` | `matcher.py:637` |
| `issue '` (y la nota contiene `no registrado en serie`) | `matcher.py:703-704` |

También cuenta como serie elegida **una lista de notas vacía con al menos un candidato** (una decisión `DIRECT`/`FUZZY` sin notas). Con al menos un candidato **vigente**, la clase es **`no_ambiguo:sugerencia_actual`**; si todos los candidatos están borrados, `no_evaluable:obsoleto`. Precedencia: los motivos de «no decidir» siguen mandando (p. ej. `no se pudo crear el número al importar`, que se añade al final de las notas de una decisión que eligió serie).

**b) Qué falta en los «sin título».** Para los pendientes cuyo motivo es `sin_titulo`, el script **lee en memoria solo `file_path`** (de él sale el nombre; no hace falta `file_name`) y aplica `parsear_nombre(Path(file_path), None)`, el mismo análisis que el importador, sin pista de cohorte. `parsear_nombre` usa el nombre del archivo y las dos carpetas inmediatas como contexto y **no abre el archivo** (comprobado por el PO). Según el resultado:

| `series` | `issue_number` | Clase |
|---|---|---|
| vacío | vacío | `no_ambiguo:falta_titulo_y_numero` |
| vacío | con valor | `no_ambiguo:falta_titulo` |
| con valor | vacío | `no_ambiguo:falta_numero` |
| con valor | con valor | `no_evaluable:desfasado` (la nota ya no describe lo que da el nombre hoy) |

La clase `no_ambiguo:sin_titulo` desaparece **de la salida**. `clasificar(meta, vigentes)` sigue devolviéndola como **clase intermedia** (no conoce la ruta); `clase_sin_titulo(file_path) -> str` la resuelve y `medir` solo consulta `file_path` de esos pendientes, en la misma transacción de solo lectura. Esto **modifica §4.1** (antes «nunca lee `file_path` ni `file_name`»): se lee **solo** `file_path`, **solo** para esta subclasificación, **solo en memoria**, y nunca sale en la salida.

**Cambios en pruebas existentes por el contrato nuevo:** P7 esperaba `motivo_desconocido` para `alias local aprendido` y para una lista de notas vacía con candidato; ahora son `sugerencia_actual` (P19). P12 comprueba `version_esquema` **2**.

**c) Agregado por tarea de G0-b** (diseño #1438, §4.1), nuevo en la salida, `por_tarea`:

| Tarea | Clases |
|---|---|
| `elegir_edicion` | `ambiguo:empate`, `ambiguo:bajo_umbral`, `no_ambiguo:guarda_volumen`, `no_ambiguo:guarda_edicion` |
| `encontrar_edicion` | `no_ambiguo:sin_candidatos`, `no_ambiguo:falta_titulo`, `no_ambiguo:falta_titulo_y_numero` |
| `identificar_numero` | `no_ambiguo:falta_numero` |
| `fuera_de_g0b` | el resto (`sugerencia_actual`, guardas de colección, especial y anual, número no creado, no evaluables) |

`version_esquema` pasa a **2**. El veredicto de G0 del diseño original (§4.5) no cambia: sigue contando `ambiguo:*`.

## 5. Fuera de alcance

- Volver a ejecutar el emparejador sobre los pendientes (mediría la versión actual, no la decisión guardada; si el PO lo quiere, es otra historia).
- Medir la **calidad** de las decisiones (eso es BL-IA02, #1300).
- Cambiar el emparejador, las notas o la interfaz.
- Benchmark de referencias (CLAUDE.md §13): no aplica; es una medición interna sin comportamiento nuevo.

## 6. Pruebas (una por criterio, con nombre)

Fichero `tests/test_medir_ambiguedad_cola.py`. Las «pura» no tocan base de datos; las «pg» usan Postgres real (`TEST_DATABASE_URL`, saltadas sin él) con datos sintéticos.

| # | Prueba | Tipo | Criterio |
|---|---|---|---|
| P1 | `test_clasifica_empate_con_dos_vigentes_como_ambiguo` | pura | §4.3 |
| P2 | `test_empate_con_candidatos_borrados_es_obsoleto` | pura | §4.3 |
| P3 | `test_bajo_umbral_con_un_vigente_es_ambiguo_y_sin_candidatos_no` | pura | §4.3 |
| P4 | `test_guardas_y_sin_numero_no_son_ambiguos` (parametrizada con cada clave no ambigua de §4.2) | pura | §4.3 |
| P5 | `test_devuelto_a_revision_es_no_evaluable_aunque_tenga_empate` | pura | §4.3 (precedencia) |
| P6 | `test_metadatos_malformados_son_sin_datos` (notes no lista, candidates no lista, score fuera de rango, series_id no UUID) | pura | §4.3 |
| P7 | `test_motivo_desconocido_y_nota_de_numero_no_creado_al_final` | pura | §4.2–4.3 |
| P8 | `test_veredicto_g0_por_numero_por_porcentaje_y_frontera_del_15` (incluye `100·a = 15·total` exacto) | pura | §4.5 |
| P9 | `test_veredicto_no_evaluable_cuando_las_cotas_cruzan_el_umbral` y `total = 0` → `no_alcanzado` | pura | §4.5 |
| P10 | `test_porcentaje_redondea_a_un_decimal_sin_afectar_al_veredicto` | pura | §4.5 |
| P11 | `test_prefijos_reconocidos_existen_en_el_emparejador` | pura (lee el código fuente) | §4.2 |
| P12 | `test_salida_sin_nombres_rutas_titulos_ni_ids` — datos sintéticos con marcadores en `file_name`, `file_path`, notas y títulos; ningún marcador ni ningún UUID aparece en stdout ni stderr | pg | **CA1** |
| P13 | `test_medicion_corre_en_transaccion_read_only_repeatable_read` — `garantias` en la salida y una escritura inyectada en la misma transacción falla con `ReadOnlySqlTransaction` | pg | **CA2** |
| P14 | `test_total_coincide_con_el_recuento_de_por_revisar` — `total` = `ReviewService.count_pending()` sobre los mismos datos (con ignorados, vinculados y no `unsorted` que no deben contar) | pg | §4.1 |
| P15 | `test_error_de_conexion_no_muestra_credenciales` — URL inválida con usuario y contraseña marcadores; código 2 y ningún marcador en la salida | pura | §4.6 |
| P16 | `test_umbral_invalido_sale_con_codigo_64` — `--umbral-porcentaje 101` y `--umbral-numero -1` | pura | §4.6 |
| P17 | `test_base_sin_migrar_sale_con_codigo_3_por_el_sqlstate` — BD efímera vacía (`tests._pg.bd_efimera`): código 3 y el mensaje de estructura, nunca el de conexión. El motivo se reconoce por el SQLSTATE (`42P01`, `42703`, `3F000`), no por el nombre de la clase del error | pg | §4.6 |
| P18 | `test_url_de_la_base_es_la_que_usa_la_app` — con `zascarr.database.database_url` sustituida por un marcador, `_url_de_la_base()` devuelve ese marcador | pura | §4.6 |
| P19 | `test_decision_que_elige_serie_es_sugerencia_actual` (parametrizada con cada prefijo de §4.8 a, la lista vacía con candidato y el candidato borrado → obsoleto) | pura | §4.8 a |
| P20 | `test_motivo_de_no_decidir_manda_sobre_serie_elegida` (`desempatado…` + `no se pudo crear el número al importar` → `numero_no_creado`) | pura | §4.8 a |
| P21 | `test_sin_titulo_se_divide_segun_lo_que_falta` — `clase_sin_titulo` con rutas sintéticas para los cuatro casos de la tabla | pura | §4.8 b |
| P22 | `test_por_tarea_agrupa_las_clases_de_g0b_y_suma_el_total` — `por_tarea(por_clase) -> dict` | pura | §4.8 c |
| P23 | `test_salida_v2_sin_nombres_ni_rutas_aunque_lea_los_sin_titulo` — marcadores en el nombre y en las carpetas de `file_path` de pendientes «sin título»; ninguno ni en **stdout** ni en **stderr** | pg | §4.8 b, CA1 |

**Interfaz que usan las pruebas** (funciones del script): `clasificar(meta, vigentes) -> str`, `veredicto_g0(*, ambiguos, no_evaluables, total, umbral_numero, umbral_porcentaje) -> str`, `porcentaje(a, total) -> str`, las constantes `PREFIJOS` (clave → prefijo) y `FRAGMENTOS`, `async medir(url, *, umbral_numero=100, umbral_porcentaje=15, _durante=None) -> dict` (`_durante` recibe la conexión dentro de la transacción; solo para pruebas), `_url_de_la_base()` (devuelve `zascarr.database.database_url`, la URL de la app), `async main_async(argv) -> int` y `main(argv) -> int`.

**Criterios que no son pruebas automáticas** (se acreditan en la PR como NOT RUN hasta hacerlos):
- **CA3** — informe fusionado con las cifras reales de la Pi (§4.7), ejecutado por el operador.
- **CA4** — decisión del PO sobre G0 anotada en #1297.

## 7. Plan de commits

1. `spec:` esta especificación (aprobada antes de seguir).
2. `test:` P1–P18 en rojo, con un esqueleto del script cuyas funciones lanzan `NotImplementedError` (para que el rojo sea por la razón esperada y no por un fallo de importación), con la evidencia del rojo en la PR.
3. `feat:` el script mínimo hasta el verde.
4. `refactor:` si hace falta, con todo en verde.
5. `docs:` el informe con las cifras reales y la nota en `docs/BACKLOG.md`.

La suite se ejecuta también con `pytest --basetemp=<ruta en el disco raíz>` (CLAUDE.md §8).

## 8. Puntos que decide quien aprueba

1. **Definición de «ambiguo» (§4.3):** empate con ≥ 2 vigentes **más** bajo umbral con ≥ 1 vigente. Alternativa más estricta: solo el empate. El JSON da ambos por separado, así que se puede decidir después de medir sin repetir la medición.
2. **Lo devuelto a revisión** (serie borrada, limpieza L3) cuenta como no evaluable y ensancha la cota superior. Alternativa: excluirlo de P. Recomiendo mantenerlo: forma parte de la cola real.
3. **Umbral D-6:** se mide con el propuesto (100 o 15 %); el PO puede fijar otro sin repetir la medición, porque el JSON lleva las cotas.
