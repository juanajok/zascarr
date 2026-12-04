# Especificación — BL-LEC8: la pantalla «Preparando el tebeo…» espera lo que tarda el servidor

> **Estado: APROBADA por el PO el 2026-12-03** (D1–D3). Siguiente paso SDD + TDD
> (CLAUDE.md §9): commit `test:` con las pruebas de §6.1 en rojo.
> **Aclaración (2026-12-03, antes de las pruebas; mismo comportamiento aprobado):** R8 y R9 precisan **quién** borra
> un transitorio. Solo la página del lector (`reintentar=True`); la consulta de estado no, porque relanzaría en bucle
> una extracción que agotó su tiempo, contra lo que ya dice §7.
> **Base contrastada:** `origin/main` = `354b7ee9` (2026-12-03).
> **Origen:** medición M1 de BL-LEC6/BL-LEC7 en la Pi (2026-12-03). AIDP 18–21 se leen bien (158/178/155/126
> páginas en la caché), pero **solo tras pulsar «Reintentar»**: la pantalla deja de esperar antes de que el servidor
> termine.

---

## 0. Resumen

| Caso | Hoy | Con BL-LEC8 |
|---|---|---|
| Primera apertura de un CBR que tarda más de ~15 s (AIDP 18–21 en la Pi: `unar` falla y luego `bsdtar` extrae, 9–10 s solo este último) | «El tebeo sigue preparándose; puedes reintentar cuando quieras.» y hay que pulsar «Reintentar» | se abre solo cuando está listo |
| El lector está ocupado (otra extracción o una portada retienen el turno más de 2,5 s) | se queda en «Preparando…» sin que nadie relance la extracción; «Reintentar» solo vuelve a preguntar | «El lector está ocupado preparando otro tebeo; vuelve a intentarlo.» y «Reintentar» la relanza |
| La extracción supera su tope de tiempo | igual que el anterior | «El archivo tarda demasiado en prepararse; vuelve a intentarlo.» y «Reintentar» la relanza |
| El proceso se reinició con la pantalla abierta | «Preparando…» sin extracción en marcha | la consulta de estado la relanza |
| Error definitivo (cifrado, dañado, sin imágenes…) | se muestra y se para | **igual** |
| Ya preparado | se abre al momento | **igual** |

## 1. Alcance

### 1.1 Entra
- `static/lector.js` (solo el bloque de espera, `[data-estado-url]`): sondeo con espera creciente hasta el
  presupuesto que da el servidor; «Reintentar» recarga la página.
- `web/templates/lector.html`: atributo `data-espera-s` en el contenedor de espera.
- `web/lector.py`: calcula `data-espera-s`; la consulta de estado relanza la preparación si no hay ninguna en marcha.
- `services/cache_lectura.py`: `OCUPADO` y `TIEMPO` pasan a ser **errores transitorios**, visibles en el estado y
  que `preparar` borra antes de relanzar.

### 1.2 No entra
- Hacer más rápida la extracción (por ejemplo, recordar qué archivos necesitan el segundo lector para saltarse
  `unar`). Queda como idea aparte; con la caché, solo afecta a la primera apertura.
- Cambiar los textos de los motivos (`_MOTIVO`), la caché, el encierro o los topes del lector.
- Una barra de progreso.

## 2. Hechos verificados en el código vigente (`354b7ee9`)

| Hecho | Dónde |
|---|---|
| El sondeo hace como mucho 10 consultas cada 1,5 s (~15 s) y luego muestra «sigue preparándose» | `static/lector.js:10`, `:29-37` |
| «Reintentar» solo vuelve a consultar el estado; no relanza la extracción | `static/lector.js:58-67` |
| `GET /ui/leer/{id}/estado` solo lee el estado (`CACHE.estado`); no lanza nada | `web/lector.py:161-171` |
| Solo `GET /ui/leer/{id}` lanza la extracción (`CACHE.preparar`) | `web/lector.py:68-69` |
| `OCUPADO` y `TIEMPO` **no se recuerdan**: el estado sigue «preparando» sin tarea en marcha | `services/cache_lectura.py:118-119` y `:91-97` |
| Sus textos existen y nunca se muestran | `services/cache_lectura.py:37` y `:39` |
| El turno espera 2,5 s antes de dar `OCUPADO` | `utils/lector_rar.py:73` (`RAR_ESPERA_TURNO_S`) |
| La extracción tiene un tope de 120 s por herramienta (listado, `unar` y, si falla, `bsdtar`) | `config.py:238` (`lector_extraccion_timeout_s`) |
| Tiempos de `bsdtar` en la Pi: AIDP 18 2,5 s; 19 9,6 s; 20 9,3 s; 21 9,8 s; antes va el intento fallido de `unar` | registros de la Pi, 2026-12-03 |

## 3. Decisiones (aprobadas por el PO el 2026-12-03)

- **D1. Presupuesto de espera del cliente = `3 × lector_extraccion_timeout_s + 30` s** (390 s por defecto). Es el
  peor caso del servidor (tres herramientas en serie, cada una con su tope) más un margen. Lo calcula el servidor y
  lo pasa en `data-espera-s`; sin el atributo, 390 s. Sigue siendo un sondeo **con final** (decisión anterior que se
  conserva): el límite pasa de ~15 s a ese presupuesto.
- **D2. Espera creciente:** 1,5 s; luego ×1,5 cada vez hasta un máximo de 5 s (1,5 → 2,25 → 3,375 → 5 → 5…). En
  390 s son unas 80 consultas, cada una una lectura del disco sin extraer nada.
- **D3. «Reintentar» recarga la página** (relanza la preparación por el camino de siempre). Hoy solo vuelve a
  preguntar. **Cambia a propósito** lo que fija `test_reintentar_reinicia_un_solo_sondeo` y la parte de
  `test_el_sondeo_de_preparando_se_detiene_y_reintenta` que comprueba qué hace «Reintentar».

## 4. Requisitos EARS

- **R1 (D1).** La plantilla de espera DEBE llevar `data-espera-s` con `3 × lector_extraccion_timeout_s + 30`,
  redondeado a entero.
- **R2 (D1, D2).** MIENTRAS el estado sea `preparando` y la suma de las esperas no alcance `data-espera-s` (o 390 si
  falta o no es un número positivo), el cliente DEBE volver a consultar con la espera de D2.
- **R3.** CUANDO el estado sea `listo`, el cliente DEBE recargar la página una sola vez (como hoy).
- **R4.** CUANDO el estado sea `error`, el cliente DEBE parar y mostrar el motivo (como hoy).
- **R5.** SI se agota el presupuesto con el estado aún `preparando`, ENTONCES el cliente DEBE parar, sin
  temporizadores pendientes, y mostrar «El tebeo sigue preparándose; puedes reintentar cuando quieras.».
- **R6 (D3).** CUANDO se pulse «Reintentar», el cliente DEBE parar el sondeo y recargar la página.
- **R7.** CUANDO una extracción termine con `OCUPADO` o `TIEMPO`, el estado DEBE pasar a `error` con su texto de
  `_MOTIVO` y DEBE recordarse como **transitorio**.
- **R8.** CUANDO se abra la página del lector (`GET /ui/leer/{id}`, que es lo que hace «Reintentar») con un error
  transitorio recordado, `preparar(file, reintentar=True)` DEBE borrarlo y relanzar la extracción. Sin
  `reintentar`, `preparar` devuelve el transitorio como `error` y no lanza nada. Un error definitivo NO se borra
  nunca (como hoy).
- **R9.** CUANDO se consulte `GET /ui/leer/{id}/estado`, el servidor DEBE llamar a `preparar(file)` **sin**
  `reintentar`: con el estado `preparando` y sin extracción en marcha para esa clave, la lanza; con una en marcha, no
  lanza otra; con un transitorio, lo devuelve sin relanzar (así no relanza en bucle una extracción que agotó su
  tiempo).
- **R10.** Los textos visibles no cambian; no se añade ninguna dependencia ni más JavaScript que el de este bloque
  (ADR 0021).

## 5. Criterios de aceptación (Given/When/Then)

- **CA1 (R2, R3).** Dado un servidor que responde `preparando` 15 veces y luego `listo`, cuando se abre la pantalla
  de espera, entonces el cliente hace 16 consultas y recarga una vez, sin pulsar nada.
- **CA2 (D2).** Dadas 6 respuestas `preparando` y luego `listo`, entonces las esperas programadas son 1500, 2250,
  3375, 5000, 5000 y 5000 ms.
- **CA3 (R5).** Dado `data-espera-s="10"` y un servidor siempre en `preparando`, cuando la suma de esperas llega a
  10 s, entonces el cliente para, no deja temporizadores y muestra «sigue preparándose».
- **CA4 (R2).** Sin `data-espera-s`, el presupuesto es 390 s.
- **CA5 (R6).** Dado el error inicial o un sondeo en marcha, cuando se pulsa «Reintentar», entonces se recarga la
  página una vez y no queda ningún temporizador.
- **CA6 (R7).** Dada una extracción que termina con `OCUPADO` (o `TIEMPO`), entonces `estado()` devuelve `error`
  con «El lector está ocupado preparando otro tebeo; vuelve a intentarlo.» (o «El archivo tarda demasiado en
  prepararse; vuelve a intentarlo.»).
- **CA7 (R8).** Dado ese transitorio, `preparar(f, reintentar=True)` devuelve `preparando` y lanza una extracción
  nueva; `preparar(f)` devuelve el `error` sin lanzar nada. Dado un error definitivo (`ILEGIBLE`), ninguna de las dos
  lanza nada.
- **CA8 (R8, R9).** La consulta de estado llama a `preparar(f)` sin `reintentar`, y la página del lector, con
  `reintentar=True`. Dado un archivo sin páginas, sin error y sin tarea en marcha (p. ej., tras reiniciar el
  proceso), `preparar(f)` lanza una extracción; con una tarea en marcha, no se lanza otra.
- **CA9 (R1).** Con `lector_extraccion_timeout_s = 120`, la página de espera lleva `data-espera-s="390"`.
- **CA10.** En la Pi, abrir por primera vez un número de AIDP que no esté en la caché lo abre sin pulsar
  «Reintentar» (manual).

## 6. Lista de pruebas

### 6.1 Automáticas (en rojo antes de implementar, por la razón esperada)

| Prueba | Fichero | CA | Rojo esperado |
|---|---|---|---|
| `test_el_sondeo_sigue_mientras_el_servidor_prepara` | `tests/test_lector_js.py` | CA1 | para a las 11 consultas |
| `test_el_sondeo_espacia_las_consultas` | ídem | CA2 | todas las esperas son 1500 |
| `test_el_sondeo_para_al_agotar_la_espera_del_servidor` | ídem | CA3 | para a las 10 consultas, sin leer `data-espera-s` |
| `test_sin_espera_del_servidor_el_presupuesto_es_390_s` | ídem | CA4 | para a ~15 s |
| `test_reintentar_recarga_la_pagina` (sustituye a `test_reintentar_reinicia_un_solo_sondeo`) | ídem | CA5 | vuelve a consultar en vez de recargar |
| `test_el_sondeo_de_preparando_se_detiene_y_reintenta` (solo cambia lo que hace «Reintentar»: recarga) | ídem | CA5 | `recargas == 0` |
| `test_ocupado_y_tiempo_quedan_como_error_transitorio_con_su_texto` (parametrizada) | `tests/test_cache_lectura.py` | CA6 | el estado sigue `preparando` |
| `test_preparar_con_reintentar_borra_el_transitorio_y_relanza` | ídem | CA7 | `preparar` no acepta `reintentar` |
| `test_preparar_sin_reintentar_devuelve_el_transitorio_sin_lanzar` | ídem | CA7 | el estado sigue `preparando` |
| `test_preparar_no_relanza_un_error_definitivo` (parametrizada con y sin `reintentar`) | ídem | CA7 | `preparar` no acepta `reintentar` |
| `test_preparar_relanza_tras_reiniciar_si_no_hay_tarea_ni_paginas` | ídem | CA8 | — (ya pasa; `test_concurrencia_una_sola_extraccion` protege «no otra») |
| `test_estado_llama_a_preparar_sin_reintentar` (sustituye al doble de `test_estado_rar_listo`) | `tests/test_lector.py` | CA8 | la consulta usa `CACHE.estado` |
| `test_leer_llama_a_preparar_con_reintentar` | ídem | CA8 | se llama sin `reintentar` |
| `test_la_espera_lleva_el_presupuesto_del_servidor` | ídem | CA9 | no hay `data-espera-s` |

### 6.2 Manuales (evidencia PASS/FAIL/NOT RUN en la PR)
- **L1.** En local, con un CBR que tarde más de 15 s en prepararse, la pantalla lo abre sola.
- **M1.** En la Pi tras desplegar: abrir un RAR 5 que no esté en la caché (uno de AIDP 23–35; AIDP 18–21 ya
  están) y comprobar que se abre sin pulsar «Reintentar» (CA10). No se borra nada de la caché.

## 7. Lo que NO se hace
- No se sondea sin final (D1).
- No se relanza en bucle una extracción que agotó su tiempo: el transitorio se muestra y solo «Reintentar» la
  relanza (R7, R8).
- No se tocan los textos ni el lector.

## 8. Riesgos
- **Más consultas** mientras se prepara un tebeo: como mucho ~80 en el peor caso, cada una sin extraer nada.
- **Relanzar desde la consulta de estado (R9)** solo ocurre sin tarea en marcha y sin error recordado, así que no
  duplica extracciones; el turno único del lector sigue siendo el límite.

## 9. Referencias
- `docs/design/especificacion-BL-LEC6.md`, `especificacion-BL-LEC7.md` (M1 en la Pi), ADR 0021 (JavaScript propio
  del lector), `static/lector.js`.
