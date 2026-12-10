# Especificación BL-IA02 — G0-b: evaluar el agente frente a la búsqueda determinista, por tarea

- **Historia:** #1300 (épica #1297), **redefinida**: sustituye al «corpus del AILab y baseline» de la tarjeta por la evaluación G0-b del diseño del agente.
- **Estado:** **aprobada por el PO** el 2026-12-07, con las decisiones de §9 y tres ajustes: entradas congeladas y sellado por tarea (§2–3), cómo se comprueba un acierto (§3.1) y precedencia del veredicto (§5).
- **Base:** `origin/main` (2026-12-07). Depende de BL-IA01 v2 (PR #1434, clasificador por tarea) y del diseño del agente (PR #1438, §4.1–4.2).
- **Marco:** ADR 0031 (PR #1429). **Esta evaluación envía datos a un proveedor de IA** (en la fase del agente): necesita antes la **enmienda del ADR 0031 con dictamen de SecOps** (§7).

## 1. Qué decide

Si el agente «Investigar pendiente» merece activarse, **tarea por tarea**, con los umbrales que fijó el PO el 2026-12-07 (diseño #1438, §4.1):

| Tarea | Mejora mínima del agente sobre el botón con variantes | Error máximo entre propuestas concretas |
|---|---:|---:|
| **Elegir edición** | +10 puntos de ediciones correctas | 5 % |
| **Encontrar edición** | +15 puntos de ediciones correctas | 5 % |
| **Identificar número** | +10 puntos de pares edición–número correctos | 5 % |

Además, **evidencia suficiente**: el límite superior unilateral del 95 % (binomial exacto) del error del agente < 10 %, lo que exige **≥ 29 propuestas concretas** si no hay errores. Con menos, la tarea queda **inconclusa**.

## 2. Población y muestras (fijadas antes de anotar y de ejecutar)

La **foto** es la cola de la Pi clasificada con BL-IA01 v2 en una fecha fija (la de la aprobación). La medición del 2026-12-07 (`3d79f9b3`) dio:

| Tarea | Población | Muestra |
|---|---:|---|
| Elegir edición (empate, bajo umbral, freno de volumen) | 92 | **Toda la población (92)** (decisión del PO, 2026-12-07) |
| Encontrar edición (sin candidata) | 246 | **90**, aleatoria con semilla fija |
| Identificar número (falta el número) | 225 | **90**, aleatoria con semilla fija |

**Por qué 90.** Las propuestas concretas son solo una parte de los casos: el resto son abstenciones. Para tener **≥ 29 propuestas concretas con probabilidad ≥ 90 %** hacen falta 116 casos si el agente propone en el 30 %, 99 si en el 35 %, **86 si en el 40 %** y 68 si en el 50 %. 90 cubre una tasa de propuesta de ~39 % o más. En «elegir edición», con los 92, la probabilidad de llegar a 29 es del 58 % si la tasa es del 32 % y del 96 % si es del 40 %.

- La lista de casos de cada muestra se fija con la semilla y se **congela** antes de anotar: un fichero local con los identificadores (nunca en el repo) y su **SHA-256 registrado en el informe**.
- **Entradas congeladas.** La lista sola no permite reproducir un caso que después se vincule o cambie de candidatos. Al congelar la muestra se guarda también, **en local y con su propio SHA-256**, la **foto de entrada** de cada caso: exactamente lo que recibirán las dos estrategias (ruta, nombre, carpeta inmediata, `notes`, `candidates`, `match_score`, motivo de guarda, y la serie y números de los candidatos en el catálogo en ese momento). **Ambas estrategias leen solo de esta foto**, nunca de la base viva; las fuentes externas sí se consultan en vivo, con el registro de §4.3.
- Si un pendiente de la muestra deja de serlo antes de evaluarlo (alguien lo vincula), se evalúa igual con su foto congelada.

## 3. Verdad de referencia (anotación del PO, antes de ejecutar nada)

Antes de ejecutar **ninguna** de las dos estrategias, el PO deja registrada para cada caso:

| Campo | Valores |
|---|---|
| `edicion` | La edición correcta (serie del catálogo, o fuente + identificador de la ficha) · `indeterminable` (la evidencia disponible no permite determinarla) · `no_esta_en_fuentes` (solo con todas las fuentes relevantes respondiendo, §3.1) |
| `equivalentes` | Otras fichas verificadas de la **misma** edición (fuente + identificador), o vacío |
| `numero` | El número correcto en esa edición · `indeterminable` · `no_aplica` (tareas de edición, si no se evalúa el número) |
| `pista_numero` | La pista del pendiente que une el número al archivo (`nombre`, `carpeta`, `comicinfo`), si hay número |
| `fuentes_consultadas` | Fuentes consultadas al anotar y su estado (`respondio`, `fallo`) |
| `nota` | Libre, opcional, local |

- **Herramienta:** un script exporta a un **CSV local** (en el equipo del PO o en la Pi, nunca en el repo) una fila por caso con lo que necesita quien anota: nombre del archivo, carpeta inmediata, candidatos guardados y enlaces a las fichas. El PO rellena las columnas y el script **valida** el formato.
- **Sellado por tarea:** un CSV de anotaciones **por tarea**. Al terminar una tarea, se **sella**: se registra su SHA-256 en el informe y, desde ese momento, esa tarea ya se puede evaluar aunque las otras sigan en anotación. Un cambio posterior en un CSV sellado invalida la evaluación de esa tarea.
- **Ciega:** quien anota no ve el resultado de ninguna estrategia sobre la tarea que anota. Ninguna estrategia se ejecuta sobre una tarea antes de que esté sellada.
- **Coste:** 272 casos; a 2–3 min por caso, **9–14 horas** de anotación (§8).

### 3.1 Cómo se comprueba un acierto

- **Equivalencias de edición.** Dos fichas de fuentes distintas (o una ficha y una serie del catálogo) pueden ser **la misma edición**. Al anotar, el PO registra en el campo `equivalentes` las fichas **verificadas** como equivalentes a la edición correcta (fuente + identificador). Una propuesta que cite cualquiera de ellas **cuenta igual** que la principal. Una ficha no registrada como equivalente cuenta como **otra** edición.
- **Número.** Un par edición–número es correcto solo si (a) la **ficha** de la edición (o el catálogo) **acredita que ese número existe** en ella, y (b) **una pista del pendiente** (nombre, carpeta inmediata, ComicInfo guardado) **lo relaciona con el archivo**. La anotación registra esa pista (`pista_numero`). Un número que existe pero sin pista que lo una al archivo no es un acierto.
- **«No está en ninguna fuente».** Solo se puede anotar si **todas las fuentes relevantes** para la tradición del caso **respondieron** a la búsqueda (no hubo límite de cortesía, fallo ni tope). Si una fuente relevante falló, la falta de resultados **no basta**: el caso se anota `indeterminable` hasta poder consultarla. La anotación registra qué fuentes se consultaron y su estado.

### 3.2 Búsqueda de fichas antes del primer sello (A, decisión del PO del 2026-12-07)

Antes de **sellar** una tarea, para los casos anotados `indeterminable`, la suborden `fichas` lista las fichas de **todas las fuentes activas**, con las mismas variantes de búsqueda que el botón (todas, sin el tope de presupuesto de la evaluación). Por cada caso:

- **cada consulta** (variante, fuente) con su **estado** (`consultada_con_resultados`, `consultada_sin_coincidencia`, `no_consultada_con_exito`);
- **cada ficha** encontrada: fuente e **identificador**, título, **año**, **editorial** y **enlace** a su ficha.

**No recomienda ni ordena por parecido**: las fichas salen agrupadas por fuente y ordenadas por identificador, sin marcar ninguna. La lista es un fichero local (permisos 600), nunca en el repo. Con ella el PO decide:

- anotar la edición (y sus equivalencias) **solo si hay evidencia**;
- mantener `indeterminable` si una búsqueda incompleta o una ficha ambigua deja dudas;
- `no_esta_en_fuentes` **solo** si respondieron todas las fuentes relevantes; una búsqueda sin coincidencias **por sí sola no acredita** esa conclusión.

### 3.3 Revisión ciega de las propuestas sobre casos indeterminados (B, decisión del PO del 2026-12-07)

Después de ejecutar **ambas** estrategias y **antes del informe**:

1. Se reúnen las **propuestas concretas** de las dos estrategias sobre los casos que **siguen** anotados `indeterminable`.
2. Cada par **caso–ficha** (con el número, en «identificar número») se presenta **una sola vez**, en **orden mezclado** (semilla fija) y **sin indicar quién lo propuso**. La suborden `revision-exportar` genera un CSV local con: par (identificador opaco), archivo, carpeta, ficha, título y año si se conocen, y enlace.
3. El PO marca cada par: `es_la_edicion`, `no_lo_es` o `no_se_puede_saber`, y, si confirma, las **equivalencias verificadas**.
4. `revision-sellar` valida el CSV y lo sella **aparte** (su propia huella): es el **acta de revisión**.
5. **La anotación original no se toca.** El informe aplica el acta a **las dos estrategias por igual**: en esos casos, una propuesta es acierto **solo** si su ficha está confirmada (o es una equivalencia verificada); si es incorrecta o sigue sin poder verificarse, **cuenta como error** (criterio conservador).
6. Si hay propuestas concretas sobre casos indeterminados y **no hay acta sellada**, el informe **no se emite**.

La muestra, los denominadores y los umbrales de G0-b **no cambian**. El informe publica **cuántos aciertos se recuperaron** con la revisión ciega (por estrategia) y **cuántas propuestas quedaron sin verificar**.

## 4. Las dos estrategias

Las dos se ejecutan sobre **los mismos casos**, con **las mismas fuentes encendidas**, **el mismo presupuesto de consultas** (≤ 6 por caso, contando cada combinación de consulta y fuente) y la cortesía compartida.

### 4.1 Botón con variantes (determinista)

- **Elegir edición** (ajustado por el PO el 2026-12-07, antes de ejecutar G0-b): filtra los candidatos guardados con las pistas del nombre y de la carpeta (año, volumen, editorial si aparece) **y además consulta siempre las fuentes**, con el mismo presupuesto (≤ 6 consultas) y las mismas variantes que «encontrar edición». Así se corrigen dos fallos del botón anterior: con candidatos que no encajaban se abstenía **sin buscar fuera**, y con un solo candidato compatible lo proponía **aunque la edición correcta faltara en la biblioteca**.
  - **Equivalencia determinista con el catálogo:** una ficha de una fuente cuyo identificador coincide con el que ya guarda una serie del catálogo (`comic_vine_id`, `anilist_id`, `tebeosfera_slug`, `gcd_id`) **es esa serie**, y cuenta como `catalogo:<id>`.
  - Propone si, juntando los candidatos locales compatibles y las fichas de las fuentes (ya traducidas al catálogo cuando se puede), queda **exactamente una edición**. Si es una ficha de una fuente que no está en ZascArr, la propuesta es **dar de alta esa serie** (`<fuente>:<id>`).
  - Si quedan varias, se abstiene: `fichas_de_varias_fuentes` si el conflicto mezcla orígenes distintos (catálogo y fuentes, o fuentes entre sí) y alguna ficha no se pudo traducir al catálogo; `varias_compatibles` en otro caso. Si no queda ninguna: el motivo de la búsqueda (`sin_resultados`, `fuentes_sin_respuesta`) o `ninguna_compatible`.
- **Encontrar edición e identificar número** usan la misma traducción al catálogo: una ficha de una serie que ya está en ZascArr se propone como `catalogo:<id>`.
- **El agente** puede proponer igualmente el alta de una serie encontrada en una fuente, con el **mismo presupuesto** de consultas. Así se mide cuánto aporta la IA sobre una búsqueda que ya puede encontrar la edición correcta, esté o no en ZascArr.
- **Encontrar edición:** consulta las fuentes con el título del nombre y con variantes por reglas, en este orden hasta agotar el presupuesto: (1) literal; (2) normalizado (`normalize_title`); (3) sin subtítulo (tras « - » o «:»); (4) sin año ni volumen; (5) con la carpeta inmediata como título si el nombre no lo aporta. Una variante idéntica a otra ya probada se salta.
  - **Ronda completa antes de decidir.** Cada variante se consulta en **todas** las fuentes que quepan en el presupuesto **antes** de decidir: una sola ficha en la primera fuente no demuestra que haya una única edición compatible (corrección del PO, 2026-12-07).
  - Al terminar una ronda, propone si entre **todas** las coincidencias exactas recogidas hasta entonces (criterio del enricher, año ±1) hay **exactamente una edición**; si hay dos o más, **se abstiene** (y no prueba más variantes). Si no hay ninguna, pasa a la siguiente variante.
  - Dos fichas de fuentes distintas cuentan como **ediciones distintas** aunque sean la misma: el botón no sabe verificar equivalencias y, ante la duda, se abstiene. (Las equivalencias solo existen en la anotación, §3.1.)
- **Identificar número:** sobre la serie de la sugerencia actual o la edición propuesta, extrae candidatos de número con reglas (prefijos «#», «nº», «Tomo», «Vol.», números sueltos, rangos) y propone solo si **uno** existe en esa edición (catálogo o fuente). Si no, «número por confirmar».

### 4.2 Agente

El diseño #1438 (§2–3), con su piloto: **≤ 2 llamadas al modelo** y **≤ 6 consultas** por investigación, búsqueda **mediada por el código**, número concreto **solo** con evidencia de que existe en esa edición, y validación de que solo cita identificadores recuperados. **La carpeta se queda en local.** Se ejecuta con el proveedor y la configuración que fije la enmienda del ADR 0031 (§7).

### 4.3 Registro auditable

Por cada caso y estrategia, un registro local (JSON por líneas, nunca en el repo) con: la propuesta (edición, número, o abstención y motivo), las consultas hechas con su fuente y **su estado**, distinguiendo **«consultada, sin coincidencia»** de **«no consultada con éxito»** (cortesía, fallo, tope), y el coste estimado del agente. Al repo solo van los **agregados**.

## 5. Medidas y decisión

Por tarea, con `n` = casos evaluados:

- **Acierto** = propuestas concretas que coinciden con la anotación. Para «identificar número», el acierto es el **par** edición–número.
- **Mejora** = (aciertos del agente − aciertos del botón) / `n`, en puntos. **Las abstenciones cuentan en `n`.**
- **Error** = propuestas concretas incorrectas / propuestas concretas. **Una propuesta concreta sobre un caso anotado `indeterminable` o `no_esta_en_fuentes` cuenta como error** («propuesta sin respaldo»).
- **«Número por confirmar»** con la edición correcta: acierto de edición y abstención de número.
- **Evidencia:** límite superior unilateral del 95 % (Clopper–Pearson) del error del agente < 10 %.

**Casos indeterminados:** se puntúan con el acta de revisión ciega de §3.3; sin acta, el informe no se emite si alguna estrategia hizo propuestas concretas sobre ellos.

**Veredicto por tarea, en este orden de precedencia:**

1. **Evidencia primero.** Si el límite superior unilateral del 95 % del error del agente **no** queda por debajo del 10 %, la tarea es **inconclusa**, cualquiera que sea la mejora. (Con pocas propuestas no se puede afirmar nada, tampoco que el agente no aporte.)
2. Si la evidencia es suficiente:
   - **aprobada** — mejora ≥ umbral **y** error ≤ 5 %;
   - **rechazada** — incumple **alguno** de los dos.

Nota: con el límite superior < 10 %, el error observado ya es bajo; el umbral del 5 % sigue aplicándose al error observado.

**Cobertura por fuente junto al veredicto** (decisión del PO, 2026-12-07): las mismas fuentes y el mismo presupuesto no garantizan la misma cobertura (en la ejecución del botón, GCD dejó 57 de 92 consultas sin completar). El informe muestra, para **cada estrategia**, las consultas por fuente y estado (`consultada_con_resultados`, `consultada_sin_coincidencia`, `no_consultada_con_exito`) a partir de su registro, para poder ver si parte de la diferencia viene de la disponibilidad de una fuente. Los resultados de una estrategia ya evaluada **no se repiten** para igualar la cobertura: se conservan sellados tal cual.

Se informa también, sin peso en la decisión: abstenciones de cada estrategia, aciertos en los casos `no_esta_en_fuentes` (abstenerse es acertar), consultas usadas, estados de las fuentes, tiempo y coste por investigación.

## 6. Qué entrega esta historia

1. `scripts/medicion/g0b_muestra.py` — congela las muestras (semilla, lista y **foto de entrada** de cada caso, cada una con su SHA-256).
2. `scripts/medicion/g0b_anotar.py` — exporta un CSV de anotación **por tarea**, lo valida (incluidas las reglas de §3.1) y lo **sella**.
3. `services/` o `scripts/medicion/` — el **botón con variantes** (§4.1), determinista y sin IA, reutilizable después como botón real si G0-b lo justifica.
4. `scripts/medicion/g0b_evaluar.py` — ejecuta una estrategia sobre una muestra congelada y escribe el registro local (§4.3).
5. `scripts/medicion/g0b_informe.py` — calcula las medidas y el veredicto (§5) y emite el JSON de agregados.
6. El informe `docs/design/ia-g0b-AAAA-MM-DD.md`, solo con agregados.

El **agente** (§4.2) no es de esta historia: es la del agente, que se ejecuta aquí como estrategia una vez aprobada la enmienda del ADR.

### 6.1 Módulos e interfaz (concretado al empezar las pruebas, 2026-12-07)

- **`scripts/medicion/g0b.py`** reúne las piezas 1, 2, 4 y 5 en un solo módulo con subórdenes (`congelar`, `exportar`, `sellar`, `evaluar`, `informe`), para no repetir lectura de fotos, sellos y formatos en cuatro ficheros. Interfaz que usan las pruebas: `elegir_muestras(poblacion, semilla)`, `huella(datos)`, `congelar_foto(casos, ruta)`, `cargar_foto(ruta, huella)`, `validar_anotacion(fila, tarea, fuentes_relevantes)`, `sellar(ruta)`, `comprobar_sellado(ruta, huella_registrada)`, `estado_consulta(estado, n_resultados)`, `es_acierto_edicion(edicion, anotacion)`, `es_acierto_par(edicion, numero, anotacion)`, `medidas(tarea, anotaciones, propuestas)`, `clopper_pearson_superior(errores, n)`, `veredicto(...)` e `informe(...)`; tipos `Anotacion` y `Propuesta`.
- **`src/zascarr/services/boton_variantes.py`** contiene el **botón con variantes** (pieza 3), dentro del paquete para poder reutilizarlo como botón real si G0-b lo justifica: `elegir_edicion(candidatos, pistas)`, `encontrar_edicion(titulo, anio, carpeta, fuentes, buscar_en, presupuesto=6)`, `extraer_numeros(nombre)` e `identificar_numero(candidatos_numero, numeros_de_la_edicion)`. No toca la base de datos ni la red por sí mismo: recibe los datos y la función de búsqueda.
- Identificador de edición: `catalogo:<series_id>` o `<fuente>:<identificador>`.

### 6.2 Subórdenes de `g0b.py` (2026-12-07)

Subórdenes añadidas por §3.2–3.3: **`fichas`** (Pi: consulta las fuentes; necesita el botón desplegado), **`revision-exportar`** y **`revision-sellar`** (equipo del PO).

Todo el estado de una evaluación vive en **un expediente local** (`expediente.json`, nunca en el repo) más **un CSV de anotación por tarea**. Cada suborden lee y escribe ficheros que indica el operador (`-` = stdin/stdout), así que en la Pi no hace falta escribir nada fuera de lo que el operador decida (p. ej. un directorio temporal del contenedor que se borra al terminar).

| Suborden | Dónde | Entrada | Salida |
|---|---|---|---|
| `congelar` | Pi, en el contenedor (empaquetado con `medir_ambiguedad_cola`) | La base, en una transacción `REPEATABLE READ READ ONLY` | El expediente: semilla, fuentes encendidas, muestras, **fotos de entrada** y sus **huellas** |
| `exportar --tarea T` | Equipo del PO | Expediente | `anotacion_T.csv` para rellenar. **No sobrescribe** un CSV que ya exista |
| `sellar --tarea T` | Equipo del PO | Expediente + CSV | Expediente con la **huella de la anotación** de T. Rechaza el CSV si alguna fila no valida (§3, §3.1) o si sus casos no son exactamente los de la muestra; informa de cuántas filas y qué error, sin nombres |
| `evaluar --tarea T --estrategia boton\|agente` | Pi (necesita las fuentes) | Expediente | Expediente con las **propuestas** y el **registro de consultas** de esa estrategia y su huella. Se niega si T no está sellada o si la foto no coincide con su huella. **No lee el CSV**: la evaluación es ciega |
| `informe --tarea T` | Equipo del PO | Expediente + CSV | JSON **solo con agregados**. Se niega si el CSV no coincide con la huella sellada o si unas propuestas no coinciden con la suya |

- **Foto de entrada** de cada caso: ruta, nombre, carpeta inmediata, `notes`, `candidates`, `match_score`, motivo de guarda, lo que da hoy el análisis del nombre (título, año, volumen, número); y, del catálogo, las series candidatas y las que coinciden con el título analizado, con año, volumen, editorial, **sus números** y **sus identificadores en las fuentes** (`ids_externos`). Los **números extraídos** con las reglas del botón **no** van en la foto: el botón los calcula al evaluar a partir del **nombre congelado** (mismo resultado, determinista). Así `congelar` solo usa código ya desplegado en la Pi (`importer`, `matcher`, el modelo) más los scripts empaquetados, y no depende de `services/boton_variantes.py`, que aún no está desplegado (corregido el 2026-12-07, antes de la primera ejecución).
- **Estrategia `agente`:** la suborden existe pero, mientras no haya agente aprobado (enmienda del ADR 0031), sale con un mensaje claro y código 69. Las pruebas usan un agente simulado a través de la función de evaluación.
- **Motivo de abstención del botón:** cada propuesta del botón lleva `motivo` cuando se abstiene: `ninguna_compatible`, `varias_compatibles`, `varias_ediciones` (varias de la misma fuente), **`fichas_de_varias_fuentes`** (fichas compatibles de fuentes distintas cuya equivalencia el botón no puede verificar), `sin_resultados`, `fuentes_sin_respuesta` o `numero_por_confirmar`. `Consulta` registra además las ediciones con coincidencia exacta de cada consulta (`coincidencias`), de donde sale el motivo.
- **Informe, recuento nuevo** (petición del PO): **abstenciones del botón por `fichas_de_varias_fuentes`**, y de ellas **cuántas acertó el agente**, para saber cuánto de la ventaja del agente viene de resolver ese caso. Además, las abstenciones del botón por cada motivo.

| # | Prueba | Criterio |
|---|---|---|
| G18 | `test_congelar_escribe_muestras_fotos_y_huellas_desde_la_cola` (filas sintéticas) | §6.2 |
| G19 | `test_exportar_no_sobrescribe_un_csv_existente` | §6.2 |
| G20 | `test_sellar_rechaza_filas_invalidas_o_casos_que_no_son_la_muestra` | §6.2, §3 |
| G21 | `test_evaluar_no_lee_el_csv_y_se_niega_sin_sello_o_con_foto_alterada` | §6.2, §2 |
| G22 | `test_motivo_fichas_de_varias_fuentes` (y el resto de motivos del botón) | §6.2 |
| G23 | `test_informe_cuenta_aparte_las_abstenciones_por_fichas_de_varias_fuentes` | §6.2 |
| G24 | `test_principio_a_fin_congelar_exportar_sellar_evaluar_informe` — datos sintéticos, fuentes simuladas y agente simulado; además, **una foto alterada** y **una anotación alterada** impiden evaluar o informar, y el informe solo publica agregados | §6.2 |
| G25 | `test_cli_agente_sin_tope_de_la_ejecucion_sale_con_64` (sustituye al 69 provisional desde BL-IA03 §8.1) | §6.2 |
| G26 | `test_leer_cola_en_solo_lectura_y_por_tarea` (Postgres real; se salta sin él) | §6.2 |
| G27 | `test_congelar_no_necesita_el_boton_desplegado` — con `zascarr.services.boton_variantes` no disponible, `congelar` funciona igual | §6.2 |
| G28 | `test_elegir_busca_fuera_si_ningun_candidato_encaja_y_propone_el_alta` | §4.1 |
| G29 | `test_elegir_con_un_candidato_se_abstiene_si_una_fuente_trae_otra_edicion` | §4.1 |
| G30 | `test_elegir_traduce_la_ficha_al_catalogo_por_su_identificador` | §4.1 |
| G31 | `test_congelar_guarda_los_identificadores_externos_del_catalogo` | §6.2 |
| G32 | `test_fichas_lista_todas_las_fuentes_con_estado_y_sin_recomendar` — solo casos `indeterminable`, todas las variantes y fuentes, estado por consulta, fichas agrupadas por fuente y ordenadas por identificador, sin campo de preferencia | §3.2 |
| G33 | `test_revision_exportar_pares_unicos_mezclados_y_sin_estrategia` | §3.3 |
| G34 | `test_revision_sellar_valida_veredictos_y_tiene_su_propia_huella` | §3.3 |
| G35 | `test_informe_aplica_el_acta_a_las_dos_estrategias_y_no_toca_la_anotacion` — acierto recuperado con `es_la_edicion` o equivalencia verificada; `no_lo_es` y `no_se_puede_saber` son error; denominadores iguales | §3.3, §5 |
| G36 | `test_informe_no_se_emite_sin_acta_si_hay_propuestas_sobre_indeterminados` | §3.3 |
| G37 | `test_informe_publica_aciertos_recuperados_y_propuestas_sin_verificar` | §3.3 |
| G38 | `test_informe_muestra_la_cobertura_por_fuente_de_cada_estrategia` — recuentos por fuente y estado del registro de cada estrategia; solo agregados | §5 |

**Efecto en la muestra ya congelada:** la foto del 2026-12-07 no lleva `ids_externos`, así que hay que **volver a congelar** (lectura en la Pi, autorización aparte). Con la misma semilla y la misma cola, las muestras salen iguales y el CSV de anotación sigue valiendo; si la cola hubiera cambiado, se informa con recuentos antes de seguir.

## 7. Requisitos previos y orden

1. Aprobar esta especificación.
2. Congelar las muestras y **anotar** (PO).
3. Implementar y ejecutar el **botón con variantes** (sin IA): ya da resultados útiles por sí solo.
4. **Enmienda del ADR 0031** con dictamen de SecOps (búsqueda mediada, presupuesto por investigación, datos que salen, G0-b) y **prototipo del agente**.
5. Ejecutar el agente sobre las mismas muestras, calcular y publicar el veredicto por tarea.

## 8. Pruebas (de la herramienta de evaluación)

| # | Prueba | Criterio |
|---|---|---|
| G1 | `test_muestra_reproducible_con_semilla_y_toda_la_poblacion_en_elegir_edicion` | §2 |
| G2 | `test_anotacion_rechaza_valores_fuera_del_contrato` | §3 |
| G3 | `test_hash_de_anotaciones_cambia_si_cambia_una_fila` | §3 |
| G4 | `test_boton_propone_solo_con_una_edicion_compatible` | §4.1 |
| G5 | `test_boton_aplica_las_variantes_en_orden_y_respeta_el_presupuesto` — incluye que con una coincidencia única la ronda de la variante se completa en todas las fuentes antes de proponer | §4.1, §4 |
| G5b | `test_boton_se_abstiene_si_otra_fuente_trae_otra_edicion_compatible` — la primera fuente devuelve una ficha y la segunda, dentro del presupuesto, otra compatible | §4.1 |
| G6 | `test_numero_solo_si_existe_en_la_edicion` | §4.1 |
| G7 | `test_registro_distingue_sin_coincidencia_de_no_consultada` | §4.3 |
| G8 | `test_mejora_cuenta_abstenciones_en_el_denominador` | §5 |
| G9 | `test_propuesta_sobre_indeterminable_cuenta_como_error` | §5 |
| G10 | `test_clopper_pearson_29_sin_errores_queda_bajo_el_10` | §5 |
| G11 | `test_veredicto_aprobada_rechazada_e_inconclusa` — incluye **pocas propuestas con mejora por debajo del umbral → inconclusa** (precedencia de la evidencia) | §5 |
| G12 | `test_informe_solo_agregados` (marcadores en nombres, rutas y títulos; ninguno en la salida) | §4.3, §6 |
| G13 | `test_estrategias_leen_solo_la_foto_congelada` — vincular un caso en la base tras congelar no cambia lo que reciben; el SHA-256 de la foto se comprueba antes de evaluar | §2 |
| G14 | `test_tarea_sin_sellar_no_se_evalua_y_sellado_por_tarea` | §3 |
| G15 | `test_equivalencias_verificadas_cuentan_igual` | §3.1 |
| G16 | `test_numero_sin_pista_del_pendiente_no_es_acierto` | §3.1 |
| G17 | `test_no_esta_en_fuentes_exige_todas_las_relevantes_respondiendo` | §3.1 |

## 9. Decisiones del PO (2026-12-07)

1. **92 + 90 + 90.** El PO comprobó el cálculo: con 90 casos y una tasa de propuesta del 39 %, la probabilidad de llegar a 29 propuestas es del **92,5 %** (binomial).
2. **Las tres muestras se congelan antes de anotar**, y la anotación **empieza por los 92 de «elegir edición»** (por tandas, con sellado por tarea, §3).
3. **El CSV de anotaciones se queda en el equipo del PO.** Nunca en el repo.
4. **La referencia principal es el botón con variantes.** El botón literal no se incluye.
