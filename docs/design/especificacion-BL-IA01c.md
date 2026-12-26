# Especificación BL-IA01c — Reclasificar los pendientes con el emparejador actual

- **Historia:** nueva, de la épica #1297 (preparación de G0-b). **Sin IA.**
- **Estado:** **aprobada por el PO** el 2026-12-07, con las cuatro decisiones de §8 y la corrección del contrato de `--deshacer` (§3.3 y §3.5, R8a/R8b).
- **Base verificada:** `origin/main` `9b937793` (2026-12-07).
- **Origen:** el dimensionado de BL-IA01b (#1437) mostró que los 44 pendientes «sin título» de la muestra **ya producen un título** con el analizador actual y que 7 tienen coincidencia en la biblioteca: su decisión guardada es de una versión anterior. El diseño del agente (#1438, tercera versión) fija **reclasificar primero** como punto de partida común de G0-b, para atribuir al agente solo su mejora.

## 1. Problema y resultado deseado

Cada pendiente guarda la decisión que tomó el emparejador **cuando se registró o importó** (`metadata.notes`, `candidates`, `match_score`). El analizador y el emparejador han mejorado desde entonces, pero esa decisión no se vuelve a tomar salvo que cambie el contenido del archivo (BL-R9). Resultado: «Por revisar» enseña sugerencias viejas o ninguna, y cualquier medición sobre la cola mide versiones antiguas.

Resultado deseado: una operación que **vuelve a pedir al emparejador de hoy su decisión** para cada pendiente y **actualiza la sugerencia guardada**, sin vincular, mover, renombrar ni borrar nada, con un resumen de lo que cambió y la posibilidad de deshacerlo.

## 2. Lo que ya existe (verificado en `9b937793`)

- **Qué es un pendiente:** `ReviewService._condiciones_pendientes()` (`services/review.py:133-140`).
- **Decidir solo por el nombre, sin leer el archivo:** `parsear_nombre` y `decidir_por_nombre` (`services/importer.py:410-465`), compartidos por el importador y por BL-VINC1; BL-VINC1 los usa con un triaje sustituto `SimpleNamespace(path=…, strong_candidate=False, comic_info=None)` y la pista de cohorte por carpeta (`services/vinculos_dudosos.py:446-490`).
- **Cómo se guarda la decisión:** `match_status`, `match_score`, `notes` y `candidates` (`serialize_candidates`, `services/importer.py:533`), y el motivo de guarda con `anotar_motivo_de_guarda` (`:520`).
- **La sugerencia de «Por revisar»** es `candidates[0]` (`web/pendientes.py:76-110`): «se ofrece como sugerencia de un clic, **nunca como autoasignación**».
- **Cerrojo por archivo:** `utils/bloqueo_archivo.bloquear_archivo` (F1, #545), que comparten el etiquetador, el rescan, «Mantener lo mío» y la asignación manual.
- **CLI de operación:** `zascarr-originales` (`cli/originales.py`, `[project.scripts]`).

## 3. Contrato

### 3.1 Qué pendientes

Los que cumplen `ReviewService._condiciones_pendientes()` (sin ignorados), con estas exclusiones, que se cuentan aparte:

- **`omitido:comicinfo`** — `metadata_source = 'comicinfo_xml'`: su decisión vino del ComicInfo (capa 0) y la reclasificación solo mira el nombre; repetirla por nombre podría empeorarla.
- **`omitido:sin_cambios_de_version`** — ya reclasificado con la misma versión del código (`metadata.reclasificacion.version` = `BUILD_SHA` actual). Hace la operación idempotente.

### 3.2 Qué decide

Para cada pendiente: `parsear_nombre(ruta, pista_de_cohorte)` y `decidir_por_nombre(...)` con el triaje sustituto de BL-VINC1. **No se lee el archivo** (ni ComicInfo, ni hash): es barato y no toca el disco.

### 3.3 Qué escribe (y qué no)

Solo `files.metadata`, en estas claves:

| Clave | Valor nuevo |
|---|---|
| `notes` | Las notas de la decisión de hoy. |
| `candidates` | `serialize_candidates` de la decisión de hoy. **Si el emparejador de hoy habría vinculado** (`DIRECT`/`FUZZY` con serie), esa serie va **la primera**: así «Por revisar» la ofrece como sugerencia de un clic. |
| `match_score` | El de la decisión de hoy. |
| `review_motivo` / `review_motivo_guarda` | Con `anotar_motivo_de_guarda`, como el importador. |
| `reclasificacion` | `{"fecha", "version": BUILD_SHA o "desconocida", "resultado", "previo": {…}, "aplicado": {…}}` (ver abajo) |

**Claves que toca la reclasificación** (`CLAVES_RECLASIFICADAS`): `notes`, `candidates`, `match_score`, `review_motivo` y `review_motivo_guarda`. Para **cada una** se guarda en `reclasificacion`:

- **`previo`** — el estado **antes** de aplicar: `{"valores": {clave: valor}, "ausentes": [clave, …]}`. Una clave **ausente** va en `ausentes`; una clave **presente con valor `null`** va en `valores` con `null`. No se confunden.
- **`aplicado`** — el estado **que dejó** la reclasificación, con la misma forma. Sirve para saber, al deshacer, si alguien cambió esas claves después.

`match_status` **sigue siendo `unsorted`**; `issue_id` sigue a `NULL`. **Nunca vincula, mueve, renombra, borra ni crea series o números.** La decisión es de la persona en «Por revisar», con el flujo de siempre (ADR 0008).

`resultado` vale:

- **`sugerencia_nueva`** — antes no había candidatos y ahora sí, o la primera serie candidata cambió;
- **`sugerencia_igual`** — misma primera serie candidata;
- **`sin_sugerencia`** — sigue sin candidatos.

### 3.4 Concurrencia y transacciones

- Por lotes de **50** archivos, cada lote en su transacción corta.
- Antes de escribir cada archivo: `bloquear_archivo(db, file_id)`, **releer la fila** y comprobar que **sigue siendo pendiente**; si ya no lo es (alguien la vinculó o la ignoró mientras tanto), se omite y se cuenta como **`omitido:cambio_durante`**.
- Sin red ni disco mientras la sesión está abierta (no hace falta ninguno).

### 3.5 Deshacer

`zascarr-reclasificar --deshacer`, por lotes de 50 y en transacciones cortas, para cada archivo con la marca `reclasificacion`:

1. Toma **el mismo cerrojo** (`bloquear_archivo`) y **relee la fila**.
2. **Omite** el archivo, sin tocar nada, si:
   - **dejó de ser pendiente** (vinculado o ignorado después) → `omitido:ya_no_pendiente`;
   - **alguna de las `CLAVES_RECLASIFICADAS` no coincide con `reclasificacion.aplicado`** (valor distinto, o presente/ausente distinto) → `omitido:cambio_posterior`. Conservar la marca **no basta**: una decisión posterior (otra reclasificación, una asignación, el rescan) no se pisa.
3. Si no se omite, **restaura exactamente `previo`** en todas las `CLAVES_RECLASIFICADAS`: las de `valores`, con su valor (también `null`); las de `ausentes`, **se quitan**. Después quita la marca `reclasificacion`.

El resumen cuenta restaurados y omitidos por motivo. Deshacer vuelve **un solo nivel**: si se reclasificó dos veces (con versiones distintas), restaura el estado anterior a la **última** reclasificación, porque cada una sustituye la marca.

### 3.6 Cómo se lanza

Operación de operador para el piloto (G0-b), **sin interfaz**:

```bash
docker exec zascarr-orquestador zascarr-reclasificar --simular    # cuenta, no escribe
docker exec zascarr-orquestador zascarr-reclasificar --aplicar
docker exec zascarr-orquestador zascarr-reclasificar --deshacer
# BL-MATCH3: los que tienen serie sugerida y no están en «Por revisar», solo si la serie empezó después
docker exec zascarr-orquestador zascarr-reclasificar --ocultos --simular
```

- **`--simular`**: hace todo en una transacción `READ ONLY` y solo informa.
- Sin opción, muestra la ayuda: escribir exige `--aplicar` explícito.
- **Salida:** un resumen en español llano por stdout (sin nombres, rutas ni títulos): revisados, `sugerencia_nueva`, `sugerencia_igual`, `sin_sugerencia`, omitidos por motivo y errores. Los avisos del registro, por stderr.
- Un botón en la interfaz para el coleccionista es **otra historia**, si el piloto lo justifica (necesita término en el glosario §14 y UX).

### 3.7 Registro

`structlog`: `reclasificar.lote` con recuentos y `reclasificar.error` con el tipo de excepción; **sin rutas, nombres ni títulos** (§5.4). Un error en un archivo no para el lote: se cuenta y se sigue.

## 4. Fuera de alcance

- Leer el contenido o el ComicInfo de los pendientes (lo hace el rescan cuando el contenido cambia).
- Vincular automáticamente, aunque la decisión de hoy fuera `DIRECT`.
- Interfaz y tarea en segundo plano.
- Guardar la versión de la decisión en el importador y el adoptante en adelante (sería útil; otra historia).

## 5. Benchmark (CLAUDE.md §13)

Toca datos guardados de la cola, pero **no cambia ningún comportamiento de vincular** ni de ficheros: solo refresca sugerencias, con marca para deshacer. Esfuerzo proporcional: se anota que Sonarr/Radarr ofrecen «Refresh & Scan» a demanda y que Kapowarr y Mylar3 vuelven a emparejar al reescanear; aquí se adopta la idea de **refresco a demanda** y se adapta: **sin vinculación automática** (ADR 0008). Si el PO quiere una ficha completa, la hace SCOUT.bench antes de implementar.

## 6. Pruebas (una por criterio, con nombre)

`tests/test_reclasificar_pendientes.py`; las «pg» con Postgres real.

| # | Prueba | Tipo | Criterio |
|---|---|---|---|
| R1 | `test_solo_pendientes_y_omite_comicinfo_e_ignorados` | pg | §3.1 |
| R2 | `test_decide_solo_por_nombre_sin_leer_el_archivo` — el archivo no existe en disco y la decisión sale igual | pg | §3.2 |
| R3 | `test_actualiza_notas_y_candidatos_y_nunca_vincula` — con una serie que el emparejador de hoy vincularía `DIRECT`: queda primera en `candidates`, `issue_id` NULL, `match_status` `unsorted` | pg | §3.3 |
| R4 | `test_guarda_el_estado_previo_y_el_resultado` (`sugerencia_nueva`, `sugerencia_igual`, `sin_sugerencia`) | pg | §3.3 |
| R5 | `test_es_idempotente_con_la_misma_version` | pg | §3.1 |
| R6 | `test_omite_lo_que_dejo_de_ser_pendiente_tras_el_cerrojo` | pg | §3.4 |
| R7 | `test_simular_no_escribe_nada` (transacción `READ ONLY` y filas iguales) | pg | §3.6 |
| R8a | `test_deshacer_restaura_todas_las_claves_y_distingue_ausente_de_nulo` — incluye `review_motivo_guarda` puesto o quitado por `--aplicar`, y una clave que era `null` frente a otra que no existía | pg | §3.3, §3.5 |
| R8b | `test_deshacer_omite_lo_vinculado_y_lo_cambiado_despues` — un pendiente vinculado tras aplicar y otro cuyo `candidates` o `review_motivo` cambió después (conservando la marca): ninguno se toca; se cuentan como `omitido:ya_no_pendiente` y `omitido:cambio_posterior` | pg | §3.5 |
| R9 | `test_sin_opcion_no_escribe_y_muestra_la_ayuda` | pura | §3.6 |
| R10 | `test_salida_y_registro_sin_rutas_nombres_ni_titulos` | pg | §3.6–3.7 |
| R11 | `test_un_error_en_un_archivo_no_para_el_lote` | pg | §3.7 |
| R12 | `test_la_sugerencia_de_por_revisar_muestra_la_serie_nueva` — tras aplicar, `web/pendientes._suggestion` devuelve la serie que el emparejador de hoy habría elegido | pg | §3.3 |

**No automáticos** (NOT RUN hasta hacerlos):

- **CA1:** `--simular` en la Pi; el PO revisa su resultado y, con su autorización expresa, `--aplicar`. El resumen va al informe de G0-b.
- **CA2:** repetir la medición de BL-IA01 después de aplicar (cola antes/después por clase), como punto de partida de G0-b.

## 7. Plan de commits

`spec:` → `test:` (rojo, con esqueleto) → `feat:` → `refactor:` si hace falta → `docs:` (BACKLOG y nota del mecanismo). Suite también con `--basetemp` en el disco raíz.

## 8. Puntos que decide quien aprueba

**Decididos por el PO el 2026-12-07:**

1. **La reclasificación solo propone.** Incluso con `DIRECT`, la vinculación requiere confirmación en «Por revisar».
2. **Los pendientes cuya decisión vino de ComicInfo se omiten** y se cuentan aparte.
3. **El piloto se ejecuta con la orden de operador.** El botón en «Por revisar» queda para otra historia.
4. **`--aplicar` en la Pi requiere autorización expresa del PO**, después de revisar el resultado de `--simular`.
