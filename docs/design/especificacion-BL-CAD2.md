# Especificación — BL-CAD2: la espera de una fuente no consume la cadencia del deseo

> **Estado:** propuesta para aprobación del PO (2026-12-29). Las decisiones de §5 ya las aceptó el
> PO: **C** (estado de fuente persistido y visible), **P1**, **2/h**, búsqueda del foro **por serie**
> y **cookies/sesión fuera**. Esta especificación concreta el contrato; se aprueba antes de
> programar. Después van los `test:` en rojo y la implementación.
>
> **Base:** `origin/main@bd922268`, rama `feat/bl-cad2`, apilada sobre
> `docs/bl-cad2-benchmark` (ficha `c365482e`).
>
> **Alcance:** la espera o el bloqueo de la fuente **foro** en la búsqueda de Deseados, el próximo
> intento del deseo, el estado de fuente persistido y visible, y evitar que el foro se repita
> mientras está en espera. **Fuera de alcance:** cookies o reutilización de sesión del foro;
> blog/RSS, Descubrir, el enricher y las demás fuentes; la búsqueda manual en segundo plano y el
> pool de BD; el indicador «atascada»; cambiar la cadencia, el cupo de 2/h, el máximo de 8 por
> tanda, los 25 s de búsqueda o el presupuesto de 60 s; sustituir la búsqueda del foro por el
> listado o el RSS; cambiar la consulta por serie a una consulta por número.

## 0. Problema y evidencia

La ficha [«Espera de una fuente, reintento del deseo y próximo intento»](benchmark-reintento-cortesia-2026-12-29.md)
fija el caso: 39 deseos (33 de política, 6 manuales) de 9 series se buscaron entre las 15:44:50 y
las 15:47:58 del 2026-12-29. En los 39, el foro quedó en cortesía y Prowlarr sí se consultó; no
hubo candidatos. La marca de intento se restauró, así que no gastaron el cupo, pero la marca
anterior seguía dentro de la cadencia semanal: 25 deseos mostraban «Próximo intento» el 4 o 5 de
enero. La fila decía a la vez «El foro pidió esperar unos segundos; se reintentará» y «5 de
enero». El foro volvió a responder a las 16:48, pero la app se había reiniciado a las 15:48 y el
bloqueo en memoria se había perdido; a las 15:48:46 una búsqueda volvió a pedir espera.

El código vigente ya tiene las piezas que hacen falta:

- `_elegibles` da prioridad a `next_retry_at` vencido sobre la cadencia
  (`services/orchestrator.py:439-450`).
- `proximo_intento` ya muestra `next_retry_at` si existe
  (`services/cadencia.py:29-48`).
- `CortesiaEnEspera` lleva `fuente`, `host_efectivo`, `espera_estimada_s` y `motivo`
  (`utils/cortesia.py:163-176`), pero la búsqueda solo lo reduce a un booleano.
- El bloqueo vive en memoria (`utils/cortesia.py:654-669`) y se pierde al reiniciar.
- La búsqueda del foro es por serie, con el número filtrado después
  (`services/orchestrator.py:1221-1240`); la caché de serie guarda resultados, no esperas
  (`:1236`). Cada intento crea un `ForumScraper` y hace login (`:1266-1267`).

El resultado deseado: una espera de la fuente no se confunde con un intento del deseo; el deseo se
reintenta cuando la fuente vuelve (y no una semana después); la fuente bloqueada no se golpea al
reiniciar; y el aviso dice la verdad. La búsqueda del foro se conserva tal cual: por serie, sin
número, sin listado/RSS sustituto y sin cookies en esta historia.

## 1. Decisiones

- **D1 — La espera es un estado de la fuente, no un intento del deseo.** El bloqueo efectivo del
  foro se guarda en una tabla nueva; al arrancar se carga en el limitador compartido. Solo se
  guardan **bloqueos** (`429`/`flood`), no la espera de cola o de reintento. Ni cookies, ni URL,
  ni consulta, ni credenciales.
- **D2 — El deseo se programa para cuando la fuente vuelva.** Una espera de fuente sin candidatos
  fija `next_retry_at` al final de la espera efectiva, restaura `last_searched_at`, pone
  `retry_count = 0`, deja `last_error` con el motivo y confirma esos campos con un commit corto,
  también en la búsqueda manual. No consume el cupo de 2/h. La cadencia vuelve a mandar después de
  una búsqueda real. Si hay candidatos de Prowlarr, el deseo sigue su curso.
- **D3 — El foro no se repite mientras está en espera.** Antes de crear el `ForumScraper` se mira
  el bloqueo vigente; si existe, se levanta la espera sin login ni búsqueda. La consulta sigue
  siendo por serie, con el número filtrado después. La caché de serie de los resultados se
  conserva; la espera es global. Sin cookies ni sesión reutilizada en esta historia.
- **D4 — Los textos dicen la verdad.** Se cambia el texto fijo de «unos segundos» por «está en
  espera»; el próximo intento del deseo es la espera de la fuente, no la cadencia. El resumen de
  Deseados aclara que el ciclo busca periódicamente y que «ahora» es la elegibilidad. El estado de
  fuente ya se ve en Estado; no se añade pantalla, API ni JavaScript.
- **D5 — Lo que no cambia.** Cadencia (6 h/24 h/7 d), cupo de 2/h, máximo de 8 por tanda, 25 s de
  búsqueda del foro, 60 s de presupuesto, `_elegibles` (solo cambia el valor de `next_retry_at`),
  búsqueda por serie, consulta sin número, identidad y envío automático. Sin dependencias, sin
  columnas nuevas en `wishlist` y sin tocar cookies.

## 2. Contrato

### R1 — Estado de fuente persistido

- Tabla nueva `bloqueos_cortesia` (modelo `BloqueoCortesia`):
  - `fuente` (texto, PK), `host` (texto, PK, origen normalizado), `bloqueada_hasta`
    (timestamp con zona), `motivo` (texto corto: `429` o `flood`), `actualizada_at`.
  - La clave primaria es `(fuente, host)`. No hay fila si no hay bloqueo.
  - La fila nunca acorta un bloqueo vigente: si la fecha nueva es anterior, se conserva la
    anterior y su motivo. Un bloqueo nuevo solo se guarda si es más largo.
- Migración `0057` (la última de `main` es `0056`): crea la tabla; el downgrade la elimina. Sin
  datos que migrar.
- `CortesiaProceso` gana dos operaciones puras, sin BD:
  - `restaurar_bloqueo(fuente, host, hasta, motivo)`: aplica el bloqueo a la fuente y al host,
    como una reserva normal, y registra la relación fuente-host.
  - `bloqueo_vigente(fuente, host)`: devuelve el bloqueo efectivo (el más largo de fuente y host)
    con su fecha y motivo, o `None`.
  El limitador sigue sin importar la base de datos.
- **Al arrancar**, antes de los bucles de búsqueda, un servicio
  (`services/cortesia_persistente.py`) lee las filas vigentes, las aplica con
  `restaurar_bloqueo`, y borra las vencidas. Si la lectura falla, se registra y se sigue con el
  estado en memoria vacío; no se impide el arranque. Una fila vencida no se aplica.
- **Al detectar un bloqueo del foro** (`ForumFloodControl` o un `CortesiaEnEspera` con
  `motivo = bloqueo_fuente` y bloqueo vigente), la búsqueda guarda el bloqueo efectivo
  (`fuente`, `host`, `bloqueada_hasta`, `motivo`) con una sesión corta propia y un `upsert`
  (`INSERT … ON CONFLICT`), confirmado antes de devolver. Si la escritura falla, se registra y se
  sigue con el bloqueo en memoria. No se guarda nada de la espera de cola/reintento.
- La tabla no se expone en la API. El Estado sigue leyendo el snapshot público del limitador; la
  fila cargada hace que el bloqueo se vea y sobreviva al reinicio. No se guarda la URL, la
  consulta, el usuario, la contraseña ni las cookies.

### R2 — El deseo y su próximo intento

- **R2.1 — Espera sin candidatos.** Si la búsqueda termina con una espera del foro y no quedan
  candidatos utilizables (el caso de los 39), el deseo:
  - restaura `last_searched_at` a la marca anterior, como hoy;
  - fija `next_retry_at` al final de la espera efectiva: `bloqueada_hasta` si hay bloqueo, o
    `ahora + espera_estimada_s` si es la cola o un reintento;
  - pone `retry_count = 0`, `status = WANTED` y el `last_error` de R4;
  - confirma esos campos (`last_searched_at`, `next_retry_at`, `retry_count`, `last_error`,
    `status`) con un **commit corto**, también en la búsqueda manual; el estado transitorio
    `SEARCHING` no se confirma.
  - No consume el cupo de 2/h: la marca restaurada es la que cuenta. El deseo entra en `_elegibles`
    cuando vence `next_retry_at`, y el techo de 2/h sigue limitando la política.
- **R2.2 — Con candidatos.** Si Prowlarr da candidatos utilizables, el deseo sigue su curso: no se
  restaura la marca, no se fija `next_retry_at` y no se cambia `last_error`. El bloqueo del foro
  se guarda igualmente como estado de fuente para las demás búsquedas.
- **R2.3 — Después de una búsqueda real.** Al empezar una búsqueda real, `_marcar_busqueda` fija
  `last_searched_at` como hoy; si `retry_count == 0` y `next_retry_at` existe, lo limpia. La
  cadencia se aplica desde esa búsqueda. El backoff de envío (`retry_count > 0`) se conserva como
  hasta ahora. Una espera de fuente sustituye un backoff de envío pendiente y reinicia
  `retry_count`; el siguiente intento de envío empieza de cero.
- **R2.4 — Búsqueda manual.** «Buscar ahora» y «Buscar seleccionados» usan el mismo camino. Si la
  fuente está en espera, el deseo queda con `next_retry_at` y el motivo, aunque el navegador deje
  de esperar; el botón sigue disponible y el envío no se toca. La espera no cuenta como búsqueda
  para la cadencia.
- **R2.5 — Cupo y orden.** No se cambia `_elegibles`, `_pasada`, `_usadas_en_la_hora` ni el orden
  por `last_searched_at`. `next_retry_at` vencido ya tiene prioridad. De los 25 deseos antiguos,
  19 son de política y salen a 2/h (~10 h) y 6 son manuales y salen a 2 por ciclo (~3 h); los 25
  no se disparan a la vez, y «Buscar ahora» no tiene cupo.

### R3 — La búsqueda en el foro

- **R3.1 — Se conserva la consulta.** El foro se pide por **serie** (sin número) y el número se
  filtra después; no se cambia a una consulta por número. No se sustituye por el listado de temas
  ni por RSS para lo viejo. El listado y el blog/RSS quedan como están.
- **R3.2 — No se repite el login mientras hay bloqueo.** Antes de crear el `ForumScraper`, si el
  bloqueo efectivo del foro está vigente, se levanta `ForumFloodControl` (si el motivo es `flood`)
  o `CortesiaEnEspera` con `motivo = bloqueo_fuente` (si es `429`), con la espera restante. No se
  crea el scraper, no se hace login y no se envía la búsqueda. Con dos deseos de la misma serie en
  el mismo ciclo, el segundo no repite login ni búsqueda. La caché `_foro_por_serie` sigue
  guardando resultados; la espera es el estado global, no una entrada de la caché.
- **R3.3 — Reinicio.** El bloqueo cargado al arrancar hace que la primera búsqueda no vuelva a
  golpear el foro hasta `bloqueada_hasta`; Prowlarr se sigue consultando. Al vencer, el foro se
  vuelve a consultar. Es lo que evita el 15:48:46.
- **R3.4 — Sin cookies.** No se guardan ni reutilizan cookies, ni se conserva la sesión del foro
  entre búsquedas. El login por búsqueda no bloqueada sigue como hoy. El ahorro de logins de los
  deseos bloqueados viene de R3.2, no de una sesión persistida.

### R4 — Textos y estado visible

- `MOTIVO_FORO_ESPERA` pasa a:
  **«El foro está en espera; se reintentará cuando vuelva.»**
- `MOTIVO_ESPERA_CON_DESCARTES` pasa a:
  **«El foro está en espera y los resultados de Prowlarr no eran utilizables; se reintentará
  cuando vuelva.»**
- Desaparece «unos segundos» del motivo visible. El «Próximo intento» de la fila es el de
  `next_retry_at` (R2), no la cadencia.
- El resumen de Deseados añade una nota: **«El ciclo busca periódicamente; «ahora» significa que
  el deseo ya puede entrar en la próxima pasada.»** No se promete una hora exacta.
- El bloqueo del foro se sigue viendo en Estado (la sección de esperas al pedir datos) y en
  `/api/estado/cortesia`, ya con el bloqueo cargado. No se añade pantalla, API, JavaScript ni un
  botón nuevos. La fila de Deseados nombra la fuente en el motivo; el detalle de la espera está
  en Estado.
- El cupo y la línea de última pasada no cambian.

### R5 — Lo que no cambia

- `services/cadencia.py` y el SQL de `_elegibles`: sin cambios. `_elegibles` ya prefiere
  `next_retry_at` vencido.
- `politica_busquedas_por_hora` (2/h), `scan_interval_minutes` (60), el máximo de 8 por tanda,
  `forum_search_rate_limit` (25 s) y el presupuesto de 60 s: sin cambios.
- La búsqueda por serie y el filtro por número (`_candidatos_del_foro`): sin cambios.
- La identidad, el envío automático, Prowlarr, el foro fuera de Deseados, el blog/RSS, Descubrir
  y el enricher: sin cambios.
- Sin dependencias nuevas; sin columnas nuevas en `wishlist`; sin cookies; sin tocar el manual
  más allá de R2.4.

## 3. Pruebas

Se escriben después de aprobar esta especificación y deben quedar **rojas por el motivo
esperado** antes de implementar. Sin red ni foro reales: fuente simulada y Postgres donde toque.
Cada criterio se traza a una prueba con nombre.

| Criterio | Prueba prevista | Qué debe demostrar |
|---|---|---|
| R1 tabla, arranque | `tests/test_cortesia_persistente_pg.py::test_bloqueo_sobrevive_a_un_proceso_nuevo` | Se guarda un bloqueo; un proceso/limitador nuevo lo carga y el bloqueo vigente se consulta |
| R1 no acorta | `tests/test_cortesia_persistente_pg.py::test_bloqueo_no_se_acorta` | Un bloqueo más corto no reduce uno vigente; conserva la fecha y el motivo del más largo |
| R1 sin secretos | `tests/test_cortesia_persistente_pg.py::test_la_fila_solo_tiene_fuente_host_fecha_y_motivo` | La fila solo tiene fuente, host (origen), fecha, motivo y actualización |
| R2.1 espera sin candidatos | `tests/test_ciclo_deseados_pg.py::test_espera_de_fuente_programa_next_retry_en_el_ciclo` | Deseo antiguo con cadencia semanal y espera de 3600 s: `next_retry_at` es la espera, no la semana; `last_searched_at` restaurado; `retry_count = 0`; el cupo no se consume |
| R2.2 con candidatos | `tests/test_ciclo_deseados_pg.py::test_candidatos_de_prowlarr_no_se_posponen` | Con candidato de Prowlarr no se restaura ni se fija `next_retry_at`; el bloqueo sí queda en la fuente |
| R2.3 cadencia después | `tests/test_ciclo_deseados_pg.py::test_cadencia_vuelve_tras_busqueda_real` | Tras la espera y una búsqueda real sin resultado, `next_retry_at` se limpia y la cadencia semanal vuelve a mandar |
| R2.4 manual | `tests/test_ciclo_deseados_pg.py::test_espera_se_confirma_en_preview` | El camino de la búsqueda manual confirma `next_retry_at` y motivo; `SEARCHING` no queda confirmado |
| R2.5 cupo | `tests/test_ciclo_deseados_pg.py::test_cupo_politica_no_se_consume_por_espera` | Varios deseos en espera: la espera no suma al cupo; los reintentos respetan 2/h |
| R3.1 consulta | `tests/test_foro_consulta_por_serie.py` (existente) | Sigue pidiéndose por serie y filtrando por número; el caso #17 |
| R3.2 no repetir | `tests/test_forum_cortesia.py::test_un_bloqueo_del_foro_no_repite_login_ni_busqueda` | Dos deseos de la misma serie con bloqueo: un solo login/búsqueda; el segundo no lo intenta |
| R3.2 caché | `tests/test_forum_cortesia.py::test_espera_no_se_guarda_como_resultado` | Una espera no queda como resultado de la caché de serie; el estado global es el que manda |
| R3.3 reinicio | `test_cortesia_persistente_pg.py::test_bloqueo_sobrevive_a_un_proceso_nuevo` + `test_forum_cortesia.py::test_un_bloqueo_del_foro_no_repite_login_ni_busqueda` | El arranque aplica el bloqueo y la búsqueda no crea el scraper ni hace login |
| R4 textos | `tests/test_web_wishlist.py::test_mensajes_de_espera_sin_unos_segundos` | El texto nuevo; no aparece «unos segundos» |
| R4 resumen | `tests/test_web_wishlist.py::test_resumen_nota_del_ciclo_periodico` | Aparece la nota de que el ciclo es periódico y «ahora» es la elegibilidad |
| R4 Estado | `tests/test_web_estado_cortesia.py` (existente + bloqueo persistido) | La espera cargada se ve en Estado y en `/api/estado/cortesia` |
| R5 no cambia | `tests/test_cadencia.py`, `tests/test_web_wishlist.py::test_muestra_ultima_pasada_cupo_y_proximo_intento`, `tests/test_web_wishlist_lote.py` y la regresión de foro/QUIERO/INT9 | La cadencia, el cupo, el máximo de 8, los 25 s y el presupuesto siguen igual |

La prueba 1 de R2 y la de R1/reinicio son las que deben quedar rojas antes de implementar; la de
R3.1 es una regresión que debe seguir verde. La de R2.4 solo si el PO mantiene el commit corto
también en la búsqueda manual (decisión 2 de §5).

## 4. Implementación y verificación

- **Rama y commits:** `feat/bl-cad2`, apilada sobre `docs/bl-cad2-benchmark` (ficha `c365482e`).
  Commits: `spec:` (esta especificación), `test:` (rojo), implementación mínima, `refactor:`.
  La ficha se fusiona antes; la historia se rebasa sobre `main`.
- **Ficheros:** `models/__init__.py` (modelo), `alembic/versions/…_0057_bloqueos_cortesia.py`
  (migración), `services/cortesia_persistente.py` (guardar/cargar/limpiar),
  `utils/cortesia.py` (`restaurar_bloqueo`/`bloqueo_vigente`), `services/orchestrator.py`
  (consulta con espera, `next_retry_at`, mensajes, guardado del bloqueo, comprobación previa del
  foro), `main.py` (carga al arrancar), `web/templates/wishlist.html` (nota del resumen) y las
  pruebas de §3. Sin migración de `wishlist`; sin cambios en `config.py`.
- **No se toca:** `services/cadencia.py`, `_elegibles` (SQL), `_pasada`, `_usadas_en_la_hora`,
  `MAX_LOTE`, `forum_search_rate_limit`, `_espera_busqueda_s`, cookies, manual/pool, tareas.
- **Verificación:** pruebas dirigidas y con Postgres real (`TEST_DATABASE_URL`); la migración
  `0057`; la regresión de cadencia, foro, QUIERO e INT9. En la Pi no se provoca el flood real: se
  valida con una fuente falsa en una copia aislada y, tras el despliegue, se comprueba que un
  deseo con espera de fuente muestra el próximo intento y que un reinicio no repite el login.
  **NOT RUN:** el 429/flood real, las cookies, el navegador, las otras fuentes y la búsqueda
  manual en segundo plano.
- **Reversión:** el downgrade elimina `bloqueos_cortesia`; el código anterior vuelve al estado en
  memoria. Los `next_retry_at`/`last_error` que queden en los deseos son benignos (el código
  anterior ya lee `next_retry_at`); no se borra ningún dato. La supresión de la tabla no pierde
  nada que no se pueda recalcular.
- **Cierre:** tras implementar y verificar, `docs/BACKLOG.md` recoge BL-CAD2 como hecho con su
  mecanismo, la PR con `test:` en rojo y la medición de la Pi; el despliegue se decide por el PO.
  No hay ADR: es un estado operativo persistido, no un cambio de arquitectura.

## 5. Decisiones ya aceptadas y cómo cambia el contrato si se revisan

1. **C (tabla + carga al arrancar) o B (estado de fuente solo en memoria).** La ficha recomienda
   C; esta especificación lo asume. Si se elige B, se cae la migración 0057 y R1/R3.3 cambian.
2. **Commit corto de la espera también en la búsqueda manual.** La ficha lo recomienda; R2.4 lo
   asume. Si no, la espera de una búsqueda manual cancelada puede no quedar en el deseo.
3. **Techo de 2/h:** se mantiene. De los 25 deseos antiguos, los 19 de política salen a 2/h y los
   6 manuales a 2 por ciclo; en total, unas 10 h. Si se quiere drenar más rápido, es otra
   decisión medida.
4. **«Próximo intento»:** se conserva la etiqueta con la fecha de elegibilidad y se añade la nota
   del ciclo periódico; no se renombra a «a partir de» en cada fila.
5. **Búsqueda del foro:** por serie, sin número, sin cookies, sin listado/RSS sustituto. Si se
   quiere reutilizar sesión/cookies, es otra historia con su medición y su revisión de seguridad.
