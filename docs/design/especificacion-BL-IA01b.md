# Especificación BL-IA01b — Medir qué resolvería un agente que busca en las fuentes (G0-b)

- **Historia:** nueva, de la épica #1297 (fase 0, rediseño). **Sigue a:** BL-IA01 (#1299, PR #1434), cuyo resultado fue G0 `no_alcanzado`.
- **Estado:** **aprobada por el PO** el 2026-12-06, con muestra de 100 y las recomendaciones de §7.
- **Base:** rama `feat/bl-ia01-medicion` (`933495ee`), sobre `main` `affc82e2`. Reutiliza `scripts/medicion/medir_ambiguedad_cola.py`.
- **Alcance revisado (2026-12-06):** según la segunda versión del diseño del PO (`diseno-agente-investigar-pendiente.md`, PR #1438), **G0-b es una evaluación con muestra revisada a mano y tres versiones**. Esta medición queda como **dimensionado previo**: no tiene respuesta correcta y su `veredicto_g0b` no es la decisión de G0-b. Informe: [`ia-dimensionado-fuentes-2026-12-06.md`](ia-dimensionado-fuentes-2026-12-06.md).
- **Tipo:** medición. Lectura de la base en solo lectura y **búsquedas de solo consulta en las fuentes de metadatos que el coleccionista tenga encendidas**, con los clientes y la cortesía de siempre. Sin interfaz, sin migraciones, sin dependencias nuevas, **sin IA**.

## 1. Problema y resultado deseado

BL-IA01 midió que la sugerencia con IA tal como se diseñó (elegir entre candidatos ya calculados) solo tendría 5 casos. Pero **527 de los 614 pendientes** son de otro tipo: 308 sin ninguna serie candidata en el catálogo y 219 sin título reconocible.

El PO ha pedido rediseñar la sugerencia como un **agente que busca en las fuentes, compara los resultados y propone el mejor** (2026-12-06). Antes de diseñarlo hay que saber, para esos 527:

1. cuántos resuelve **sin IA** una búsqueda determinista en las fuentes (bastaría un botón «Buscar en las fuentes»);
2. cuántos quedan **en terreno del agente** (varios resultados plausibles, o solo parecidos);
3. cuántos no aparecen en ninguna fuente o no tienen ninguna señal.

El resultado es una estimación con intervalo de confianza y un veredicto de **G0-b**: `alcanzado`, `no_alcanzado` o `no_evaluable`.

## 2. Decisiones del PO que enmarcan esta medición (2026-12-06)

- **Medir antes de diseñar:** primero G0-b; la enmienda del ADR 0031 (herramienta de búsqueda para el modelo, tope de llamadas, puerta G0-b) viene después, con dictamen de SecOps.
- **Carpeta inmediata:** el agente podrá enviar al proveedor de IA **solo el nombre de la carpeta que contiene el archivo**, saneado como el nombre de archivo; nunca la ruta ni las carpetas superiores. Esto exige enmendar el ADR 0031 (punto 4) y lo dictamina SecOps. **Esta medición no envía nada a ningún proveedor de IA**: usa la carpeta solo en local, para extraer un título y buscarlo en las fuentes.

## 3. Contrato

### 3.1 Población y muestra

- **Población (Q):** los pendientes de BL-IA01 (mismas condiciones que `ReviewService._condiciones_pendientes()`) cuya clase, según `medir_ambiguedad_cola.clasificar`, es `no_ambiguo:sin_candidatos` o `no_ambiguo:sin_titulo`. El script **importa** ese clasificador; no lo copia.
- **Muestra:** aleatoria simple sin reemplazo de tamaño `n` (por defecto 100; si `|Q| ≤ n`, toda Q), con **semilla fija** (por defecto 1299) sobre la lista de `files.id` ordenada. La misma semilla y la misma foto dan la misma muestra.
- **Fase 1, base de datos** (una sola transacción `REPEATABLE READ, READ ONLY`, que se **cierra antes de cualquier petición de red**, CLAUDE.md §3.1.2): lee la cola, clasifica, toma la muestra y, solo para los elegidos, `file_name` y el nombre de la **carpeta inmediata** (último componente del directorio de `file_path`). Lee también el catálogo local (`series.title`, `start_year`) y la fila de ajustes guardados (`runtime_settings.values`), que aplica **en memoria** con `runtime_settings.apply_overrides` para saber qué fuentes están encendidas (y la clave de Comic Vine). No usa `load_overrides_at_startup`: si la fila faltara, intentaría crearla, y la transacción es de solo lectura; sin fila, todas las fuentes cuentan como apagadas. Nada de esto sale del proceso.
- **Fase 2, red:** búsquedas en las fuentes (§3.3), sin ninguna sesión de base de datos abierta.

### 3.2 Señal de búsqueda (determinista, código actual)

Para cada elemento de la muestra, el título que se busca es el primero que exista de:

1. `parse_comic_filename(file_name).series` (con su `year`);
2. `analizar_carpeta(carpeta_inmediata).titulo` (con su `anio`), si la carpeta no es un contenedor (`es_contenedor`);
3. ninguno → clase **`sin_senal`** (§3.4), sin búsquedas.

Se anota el **origen de la señal** (`nombre` o `carpeta`) para el desglose.

### 3.3 Búsquedas

- **Catálogo local:** coincidencia por `normalize_title` del título contra `series.title` (y año ±1 si hay año), en memoria con lo leído en la fase 1.
- **Fuentes:** para cada fuente de búsqueda de series que el coleccionista tenga **encendida**, entre Comic Vine, AniList, Tebeosfera y GCD, una llamada a `DiscoveryService.buscar_en(fuente, titulo, limit=10)`. Se reutiliza tal cual: respeta el interruptor, la clave de Comic Vine y la **cortesía compartida** por fuente y host (`utils/cortesia.py`; Tebeosfera ≥ 2,5 s) y clasifica los errores. **Una sola consulta por fuente y elemento:** sin variantes del título, que serían terreno del agente.
- **Tope de tiempo:** `--tope-minutos` (por defecto 45). Si se agota, los elementos no consultados cuentan como `no_evaluable` y la salida lo dice.
- **Coincidencia exacta en una fuente:** resultado con `normalize_title(resultado.title) == normalize_title(titulo)` y, si hay año en la señal y en el resultado, `|año − año| ≤ 1`. Es el mismo criterio conservador del enricher (`services/enricher.py`, `_find_*_match`).

### 3.4 Clase de cada elemento (orden de precedencia)

1. **`sin_senal`** — no hay título (§3.2).
2. **`en_catalogo`** — el catálogo local tiene **exactamente una** serie que coincide (§3.3). Hoy no estaba entre los candidatos: el catálogo ha cambiado desde la decisión o el título viene de la carpeta. Lo resolvería el emparejador de siempre.
3. **`no_evaluable`** — ninguna fuente encendida, o todas las consultadas terminaron en error, límite de cortesía o tope de tiempo.
4. **`varios_plausibles`** — en alguna fuente hay **≥ 2** coincidencias exactas (típico: varias ediciones, «Thorgal» en Tebeosfera). **Terreno del agente.**
5. **`claro`** — alguna fuente tiene **exactamente una** coincidencia exacta y ninguna tiene más. **Lo resolvería un botón sin IA** (alta de serie desde la fuente, B23).
6. **`solo_parecidos`** — ninguna coincidencia exacta, pero alguna fuente devolvió resultados. **Terreno del agente** (variantes de título, traducciones).
7. **`nada`** — todas las fuentes consultadas respondieron sin resultados.

Además, el catálogo local con **≥ 2** coincidencias se anota aparte (`catalogo_varias`), sin cambiar la clase.

### 3.5 Agregados y estimación

- Recuento por clase en la muestra, **desglosado por clase de origen** (`sin_candidatos` / `sin_titulo`) y por **origen de la señal** (`nombre` / `carpeta`).
- Por fuente: consultas hechas, estado (`ok`, `sin_resultados`, `apagada`, `configuracion_incompleta`, `fallo_transitorio`, `limite_de_cortesia`) y tiempo total.
- **Proporción del agente:** `p_min = (varios_plausibles + solo_parecidos) / n_muestra`; `p_max = (varios_plausibles + solo_parecidos + sin_senal + no_evaluable) / n_muestra` (el agente podría además interpretar los nombres sin señal; lo no evaluable, en el peor caso). Intervalo de **Wilson al 95 %** para cada una.
- **Estimación en la cola:** `|Q| × proporción`, con los extremos del intervalo. También la proporción **sin IA** (`claro + en_catalogo`), con su intervalo, para dimensionar el botón determinista.

### 3.6 Veredicto de G0-b

Mismo umbral D-6 que BL-IA01, sobre la cola completa (`total` de BL-IA01): ≥ `N` pendientes (100) **o** ≥ `Q%` (15 %) de la cola, con enteros. Con `inf(p)` y `sup(p)` los extremos de Wilson:

- **`alcanzado`** si `⌊|Q| × inf(p_min)⌋` cumple el umbral;
- **`no_alcanzado`** si `⌈|Q| × sup(p_max)⌉` no lo cumple;
- **`no_evaluable`** en otro caso.

### 3.7 Ejecución, salida y errores

- **Fichero:** `scripts/medicion/medir_busqueda_fuentes.py`, junto al de BL-IA01, del que importa la clasificación.
- **En la Pi**, dentro del contenedor de la app, como BL-IA01. Como importa el script de BL-IA01, ambos se pasan juntos en un solo flujo de entrada:

  ```bash
  cat scripts/medicion/medir_ambiguedad_cola.py scripts/medicion/medir_busqueda_fuentes.py \
    | ssh pi@… docker exec -i zascarr-orquestador python - --muestra 100 --semilla 1299
  ```

  **Mecanismo** (concretado al aprobar): concatenar no sirve, porque `from __future__ import annotations` solo puede ir al principio de un fichero. Un empaquetador local, `scripts/medicion/empaquetar.py`, emite **un único programa** que registra los módulos indicados en `sys.modules` (a partir de su texto, con `compile` y `exec`) y llama al `main` del último:

  ```bash
  python3 scripts/medicion/empaquetar.py medir_ambiguedad_cola medir_busqueda_fuentes \
    | ssh pi@… docker exec -i zascarr-orquestador python - --muestra 100 --semilla 1299
  ```

  Desde el repositorio, el script importa `medir_ambiguedad_cola` de su propio directorio. El empaquetador no lee nada fuera de `scripts/medicion/` y solo acepta nombres de módulo (`[a-z_][a-z0-9_]*`: minúsculas, dígitos y guion bajo, sin empezar por dígito; corregido el 2026-12-07 porque `g0b` de BL-IA02 lleva un dígito).
- **Salida (stdout):** un único JSON `version_esquema: 1` con la fecha, el SHA desplegado, `alembic`, `garantias` de la fase 1, la semilla y `n`, `|Q|` y `total` de la cola, las fuentes encendidas, los recuentos de §3.5, las proporciones con intervalos, las estimaciones, el umbral y `veredicto_g0b`. **Solo agregados:** ni nombres, ni carpetas, ni títulos buscados, ni resultados de las fuentes, ni identificadores.
- **Errores:** los de BL-IA01 (códigos 2, 3 y 64, sin credenciales ni texto de excepciones); `--muestra < 1` o `--tope-minutos < 1` → código 64. Que ninguna fuente esté encendida **no es un error**: todo sale `no_evaluable` y el veredicto lo refleja.
- **Logs:** las fuentes registran lo de siempre (structlog, sin datos sensibles, §5.4); el script no añade logs con títulos. **Los avisos del registro van a stderr; stdout lleva solo el JSON** (añadido tras la ejecución en la Pi del 2026-12-06, en la que los avisos de Tebeosfera salieron mezclados con el resultado). `main` configura structlog para escribir en stderr antes de medir. Al salir, restaura la configuración anterior también si la ejecución falla, para que las llamadas posteriores no escriban en un stream ya cerrado.

### 3.8 Qué sale del equipo

Solo las **consultas de búsqueda por título** a las fuentes que el coleccionista ya tiene encendidas, por los clientes de la app, con su cortesía: lo mismo que hace hoy «Buscar una serie» a demanda. Como mucho `n × nº de fuentes encendidas` consultas (400 con los valores por defecto y las cuatro fuentes). **Nada a ningún proveedor de IA.**

## 4. Fuera de alcance

- La IA y el agente (su diseño va en la enmienda del ADR 0031 y en historias posteriores).
- Variantes del título, traducciones o búsquedas por número: son trabajo del agente.
- El botón determinista «Buscar en las fuentes» desde «Por revisar» (otra historia si G0-b lo justifica).
- Calidad de las coincidencias (cuántas `claro` son de verdad correctas): eso es BL-IA02 (#1300).

## 5. Pruebas (una por criterio, con nombre)

Fichero `tests/test_medir_busqueda_fuentes.py`. Las búsquedas en fuentes usan un **doble de `DiscoveryService.buscar_en`**: ninguna prueba sale a la red. Las «pg» usan Postgres real (`TEST_DATABASE_URL`).

| # | Prueba | Tipo | Criterio |
|---|---|---|---|
| Q1 | `test_poblacion_son_sin_candidatos_y_sin_titulo_de_bl_ia01` | pura | §3.1 |
| Q2 | `test_muestra_es_reproducible_con_la_semilla_y_toma_todo_si_cabe` | pura | §3.1 |
| Q3 | `test_senal_del_nombre_y_si_no_de_la_carpeta_inmediata_no_contenedor` | pura | §3.2 |
| Q4 | `test_clase_en_catalogo_con_una_sola_coincidencia_y_anio_mas_menos_uno` | pura | §3.3–3.4 |
| Q5 | `test_clases_varios_claro_parecidos_y_nada_segun_las_fuentes` | pura | §3.4 |
| Q6 | `test_fuentes_apagadas_o_con_error_dan_no_evaluable` | pura | §3.4 |
| Q7 | `test_wilson_al_95_y_casos_limite_0_y_n` | pura | §3.5 |
| Q8 | `test_veredicto_g0b_con_intervalos_y_umbral_d6` | pura | §3.6 |
| Q9 | `test_una_sola_consulta_por_fuente_y_elemento_y_respeta_el_tope_de_tiempo` | pura | §3.3 |
| Q10 | `test_ninguna_sesion_de_base_abierta_durante_la_red` — el doble de búsqueda comprueba que la conexión de la fase 1 ya está cerrada | pg | §3.1 (§3.1.2 de CLAUDE.md) |
| Q11 | `test_fase_1_en_transaccion_read_only_repeatable_read` | pg | §3.1 |
| Q12 | `test_salida_sin_nombres_carpetas_titulos_ni_ids` — marcadores en `file_name`, carpeta, títulos de series y resultados del doble; ninguno ni ningún UUID en stdout/stderr | pg | §3.7 |
| Q13 | `test_ejecucion_empaquetada_por_stdin_igual_que_desde_el_repo` — el programa de `empaquetar.py` por stdin y el script desde el repo dan el mismo error de parámetros y el mismo código; el empaquetador rechaza nombres que no sean de módulo | pura (subproceso) | §3.7 |
| Q14 | `test_parametros_invalidos_salen_con_codigo_64` | pura | §3.7 |
| Q15 | `test_avisos_del_registro_van_a_stderr_y_stdout_es_solo_json` — un aviso de structlog durante la medición sale por stderr y stdout se lee entero como JSON | pura | §3.7 |

**Interfaz que usan las pruebas:** `poblacion(metas: dict[str, dict], vigentes) -> list[str]`, `muestra(ids, n, semilla) -> list[str]`, `senal(file_name, carpeta) -> Senal | None` (`titulo`, `anio`, `origen`), `coincide(titulo, anio, otro_titulo, otro_anio) -> bool`, `en_catalogo(senal, catalogo) -> int`, `clasificar_elemento(senal, n_catalogo, por_fuente: dict[str, ResultadoFuente]) -> str` (`ResultadoFuente(estado, resultados: list[tuple[titulo, anio]])`), `wilson(k, n) -> (inf, sup)`, `veredicto_g0b(*, tamano_q, total_cola, inf_min, sup_max, umbral_numero, umbral_porcentaje) -> str`, `async buscar(elementos, fuentes, buscar_en, *, tope_s, reloj) -> dict`, `async medir(url, *, muestra, semilla, tope_minutos, _buscar_en=None) -> dict`, `_url_de_la_base()`, `main_async(argv)`, `main(argv)`. La conexión de la fase 1 se identifica con `application_name = 'zascarr-medicion-g0b'` para que Q10 compruebe que no queda abierta.

**Criterios que no son pruebas automáticas** (NOT RUN hasta hacerlos):

- **CA-b1:** informe `docs/design/ia-medicion-fuentes-AAAA-MM-DD.md` con las cifras de la Pi, solo agregados. Requiere autorización del PO para la tanda en la Pi y que haya fuentes encendidas.
- **CA-b2:** el PO decide G0-b y lo anota en #1297.

## 6. Plan de commits

`spec:` → `test:` (rojo, con esqueleto) → `feat:` → `refactor:` si hace falta → `docs:` informe. Suite también con `--basetemp` en el disco raíz.

## 7. Puntos que decide quien aprueba

1. **Tamaño de muestra:** 100 (intervalo de Wilson de unos ±10 puntos). Con 200 el intervalo baja a unos ±7, pero se duplican las consultas a las fuentes y el tiempo (≈ 2 × 25 min con Tebeosfera encendida).
2. **Contar `sin_senal` en la cota superior del agente:** lo recomiendo, porque interpretar un nombre raro es justo lo que haría el modelo; pero no se puede medir sin IA, de ahí que solo entre en la cota superior.
3. **Tarjeta y PR:** esta historia necesita tarjeta propia en el Project (BL-IA01b) y su PR, apilada sobre la de BL-IA01.
