# Benchmark — espera de una fuente, reintento del deseo y «próximo intento»

> **Nivel 2** ([procedimiento](benchmark-referencias.md)): toca el ciclo de búsqueda y las fuentes
> externas. **Fecha:** 2026-12-29. **ZascArr contrastado:** `origin/main@bd922268`; la ruta de
> búsqueda es la misma que la del build desplegado `1fa2562` (en `main` solo cambia un texto de
> ayuda de Deseados). **Caduca:** 2027-02-27 (~60 días).
> **Estado:** insumo para decidir; no aprueba ni implementa nada.
> Amplía, sin repetirlas, las fichas [recorrido «lo quiero»](benchmark-recorrido-lo-quiero-2026-12-23.md),
> [cortesía compartida](benchmark-cortesia-compartida.md), [DESEADOS](benchmark-DESEADOS-2026-11-16.md),
> [seguimiento](benchmark-seguimiento-series-2026-11-17.md) y [B23](benchmark-B23-alta-serie-descarga.md).
> **Fuera de esta decisión:** el «atascada» de la tarea de descargas (es un indicador; se documenta
> aparte) y el agotamiento del pool de BD durante la búsqueda manual (mismo incidente, otra causa y
> otra historia; se registra como hallazgo en §1.4).

## 0. Resultado en una línea

Las referencias **no mezclan el estado de la fuente con el estado del deseo**: Sonarr, Radarr y
Prowlarr guardan un bloqueo por indexador con `Retry-After` y siguen con los demás; Listenarr **no
gasta el cooldown del libro si la búsqueda falla**. Ninguna combina eso con una cadencia por
antigüedad. ZascArr ya tiene las piezas —cola de cortesía compartida, `next_retry_at`, «Próximo
intento»—, pero la espera del foro queda en el `last_error` del deseo y la cadencia semanal decide
el siguiente intento. Propuesta: **adaptar** el estado de fuente persistido y **construir sobre lo
propio** para que una espera de fuente no consuma la cadencia; no copiar el «no buscar lo viejo»
de Sonarr/Radarr ni el abandono a 14 días de Mylar3. **La búsqueda en el foro** es una fuente
propia (login, búsqueda IPB, `Search Flood Control`), sin equivalente en las diez referencias: se
conserva la búsqueda por serie y se le aplica el mismo estado de fuente; no se sustituye por RSS
ni por una consulta por número.

## 1. Problema local fijado

### 1.1 Caso real y medición de partida (2026-12-29, Pi)

- Entre las **15:44:50 y las 15:47:58** se buscaron **39 deseos** en seis tandas de 6–7: **33 de
  origen política** y **6 manuales**. Las 39 terminaron sin candidatos y con un `last_error` que
  empieza por «El foro pidió esperar unos segundos; se reintentará» (a veces añade «…y los
  resultados de Prowlarr no eran utilizables»). Esos 39 deseos eran de **9 series**: la búsqueda
  del foro se pide **por serie** y el número se filtra después; con el foro en espera, cada deseo
  volvió a intentar la fuente (la espera sale como excepción y no queda en la caché de serie) en
  vez de saltarla una vez. Cada intento crea un `ForumScraper` y hace login
  (`orchestrator.py:1221-1240`, `1266-1267`); las cookies no se reutilizan entre búsquedas.
- En las 39 salió `orchestrator.forum_cortesia_sin_bloquear_prowlarr`: el foro quedó fuera por
  cortesía y **Prowlarr sí se consultó**. El foro configurado tiene un espaciado de búsqueda de
  25 s (`forum_search_rate_limit`) y la llamada tiene un presupuesto de 60 s
  (`forum_scraper.py:419-420`); cuando la espera no cabe, no se envía la petición.
- La marca de intento se restauró (`_restaurar_marca`), así que estos 39 **no consumieron el cupo
  por hora**, pero la marca **anterior** seguía dentro de la ventana de la cadencia nueva. La
  pantalla de Deseados mostraba «Próximo intento» el **4 o 5 de enero** en 25 de ellos; 9 eran
  elegibles ya, 3 esperaban a la noche y 2 se volvieron a buscar en la pasada de las 16:48.
- A las **16:48** el ciclo automático buscó 2 deseos nuevos de política y **el foro respondió con
  normalidad**: ningún `forum_cortesia`; ambos quedaron en «Se encontraron resultados, pero ninguno
  coincide con este número de esta serie». La salud siguió `ok` y no hubo timeouts de BD. La
  espera del foro era temporal; no hay log de si fue un 429, un flood o la cola propia.
- La app se reinició a las 15:48 (actualización a `1fa2562`). El reinicio borra el bloqueo en
  memoria del limitador; a las 15:48:46 una búsqueda volvió a caer en cortesía. **El estado de la
  fuente no sobrevive a un reinicio**.
- No se cancelaron tandas: la hipótesis de «varias tandas vivas a la vez» no explica este caso.

### 1.2 Lo que hace ZascArr hoy (código vigente)

| Hecho | Evidencia en `origin/main@bd922268` |
|---|---|
| Cadencia por antigüedad: 6 h los 2 primeros días, 24 h hasta los 14 y **7 días** después | `services/cadencia.py:11-26`; SQL en `services/orchestrator.py:411-448` |
| `next_retry_at` ya tiene prioridad sobre la cadencia: si existe y venció, el deseo entra aunque `last_searched_at` no haya pasado el corte | `services/orchestrator.py:439-450` |
| El «próximo intento» de la fila ya usa `next_retry_at` si existe; si no, `last_searched_at + cadencia` | `services/cadencia.py:29-48` |
| Al buscar se marca `last_searched_at`; si el foro pide esperar, se restaura la marca anterior | `services/orchestrator.py:536-573`, `712-722`, `740-748` |
| El motivo «El foro pidió esperar unos segundos; se reintentará» es un texto fijo; no lleva la espera real | `services/orchestrator.py:176`, `719`, `745` |
| El foro devuelve `CortesiaEnEspera` con `espera_estimada_s` y `motivo`; la búsqueda solo lo reduce a un booleano `forum_espera` | `utils/cortesia.py:163-176`; `services/orchestrator.py:696`, `818-823` |
| El bloqueo de la fuente vive en memoria del proceso; se pierde al reiniciar | `utils/cortesia.py:654-669`; `BLOQUEO_MAX_S = 3600` en `:89` |
| El ciclo automático busca como mucho 2 manuales y 2 de política por pasada; los de política tienen un techo de 2/h | `services/orchestrator.py:496-517`; `config.py:299`, `320`, `341` |
| La búsqueda manual de varios deseos es una petición web que recorre hasta 8 en secuencia y retiene su sesión de BD | `web/wishlist.py:500-545`; `MAX_LOTE = 8` en `:489` |
| El foro no se consulta si la espera no cabe; Prowlarr sigue consultándose; el evento de log lo dice | `services/orchestrator.py:818-823`; `services/forum_scraper.py:419-420` |
| La búsqueda del foro es por serie y el número se filtra después; la caché `_foro_por_serie` guarda resultados, **no** una espera | `services/orchestrator.py:1221-1240` (comentario en `:1236`) |
| El login del foro se hace en cada búsqueda; no se reutilizan cookies/sesión entre búsquedas | `services/orchestrator.py:1266-1267`; `services/forum_scraper.py:519` |

La pieza que falta no es un motor de reintentos: es **decidir que la espera de una fuente no es un
intento del deseo** y que el siguiente intento del deseo puede ser *cuando la fuente vuelva*, sin
tocar la cadencia ni el cupo.

### 1.3 Resultado deseado

1. Una fuente en espera es un **estado de la fuente** («el foro no estará disponible hasta X»),
   distinguible de «no hay resultados» y de «el deseo se intentó».
2. Una espera o un fallo de fuente **no consume la cadencia del deseo**: el deseo sigue siendo
   elegible cuando la fuente vuelve, no una semana después. Después de una búsqueda real (con
   resultados o sin ellos) la cadencia vuelve a mandar.
3. El deseo muestra el **próximo intento real** y no promete un reintento que la cadencia no va a
   cumplir; el detalle de la fuente se puede ver sin salir de Deseados.
4. Se respetan la cortesía compartida, el cupo de 2/h, el máximo de 8 por tanda y la posibilidad de
   «Buscar ahora»; no se aumenta la presión sobre el foro ni se abandonan deseos.
5. La **búsqueda en el foro** se conserva: consulta por serie, número filtrado después y su
   login/flood como fuente; no se sustituye por el listado/RSS para lo viejo, ni se cambia a una
   consulta por número.
6. No entra en esta decisión: cambiar la cadencia de 6 h/24 h/7 días, cambiar el cupo de 2/h, ni
   quitar el máximo de 8 por tanda.

### 1.4 Hallazgo colateral: el pool de BD (otra historia)

Durante la misma ráfaga, a las 15:46:19–15:46:40, la app registró `nav_contadores_no_disponibles`
con `TimeoutError`, `health.db_unreachable` (la traza se corta en `bind.connect()`) y
`ccm.comicinfo_cycle_failed`; el importador de las 15:45 tardó 17,4 s. El pool por defecto es
**5+2** (`config.py:34-35`). `buscar_lote` es una petición web que recorre hasta 8 deseos y mantiene
su `AsyncSession` durante la espera a las fuentes (`web/wishlist.py:505`, `528-533`); la búsqueda
automática, en cambio, corre en el bucle de
`main.py:275-312`. No se reprodujo con el ciclo de 2 deseos de las 16:48 y no se ha podido ver el
pool real del `.env` del Pi. En la misma franja hubo varias peticiones a Tebeosfera, Open Library y
portadas que parecen búsquedas de Descubrir; no se confirma. **No se mezcla con esta ficha:** el
patrón de las referencias (trabajo en segundo plano o sesiones cortas) se anota en §5 y §7, pero la
decisión de reintento no lo necesita.

## 2. Referencias consultadas

Se leyeron los repositorios en el commit indicado; **ninguna aplicación se ejecutó**. No se copia
código: se comparan contratos.

| Aplicación | Commit leído | Fecha del commit | Licencia |
|---|---|---|---|
| [Sonarr](https://github.com/Sonarr/Sonarr) | `90f860f` | 2026-12-29 | GPL-3.0 |
| [Radarr](https://github.com/Radarr/Radarr) | `214e453` | 2026-12-28 | GPL-3.0 |
| [Prowlarr](https://github.com/Prowlarr/Prowlarr) | `0317c7b` | 2026-12-27 | GPL-3.0 |
| [Kapowarr](https://github.com/Casvt/Kapowarr) | `c191dda` (v1.3.2) | 2026-09-14 | GPL-3.0 |
| [Mylar3](https://github.com/mylar3/mylar3) | `cdc94a4` | 2025-08-17 | GPL-3.0 |
| [Suwayomi-Server](https://github.com/Suwayomi/Suwayomi-Server) | `5e35b79` | 2026-12-28 | MPL-2.0 |
| [Listenarr](https://github.com/Listenarrs/Listenarr) | `beda13c` (v1.11.15) | 2026-12-24 | AGPL-3.0 |
| [Tranga](https://github.com/C9Glax/tranga) | `f3e791c` | 2026-12-13 | GPL-3.0 |
| [Seerr](https://github.com/seerr-team/seerr) | `262787e` | 2026-12-28 | MIT |
| [Kaizoku](https://github.com/oae/kaizoku) | `fc86b7d` (archivado) | 2025-02-03 | MIT |

Las fichas anteriores usaban commits más viejos de Sonarr, Radarr, Suwayomi y Listenarr; esta
actualiza lo que se cita aquí. Se leyeron capas de búsqueda, estado y reintento; no se ejecutó
ninguna prueba de las referencias.

## 3. Cómo lo atacan todas

### 3.1 Matriz de contrato

| Aplicación | Búsqueda de lo viejo | Límite de fuente / 429 | ¿Un fallo gasta el intento? | Siguiente intento y estado | ¿Trabajo en segundo plano? |
|---|---|---|---|---|---|
| **Sonarr** | **No hay tarea periódica de lo que falta**: RSS, refresco, añadir/lista y búsqueda manual; `TaskManager.cs:66-141` | 429 → `RetryAfter` exacto o **1 h**; `DisabledTill` **persistido**; se omite ese indexador y se usan los demás; `HttpIndexerBase.cs:245-248`, `ProviderStatusServiceBase.cs:122-140`, `IndexerFactory.cs:239-252` | `LastSearchTime` solo si se consultó **algún** indexador: si todos están bloqueados, no se marca; `ReleaseSearchService.cs:553-577` | El episodio no tiene «próximo intento»; el indexador bloqueado es un aviso de salud; `IndexerStatusCheck.cs:30-52` | La búsqueda automática es un comando encolado; la manual interactiva sí es una petición (`ReleaseController.cs:193-204`) |
| **Radarr** | Igual que Sonarr: no hay tarea periódica de películas que faltan; `TaskManager.cs:66-141`, `MovieScannedHandler.cs:44` | Igual: 429 con `RetryAfter` o 1 h y estado persistido; `HttpIndexerBase.cs:215-218` | Igual que Sonarr | Igual | La búsqueda automática es un comando; la manual es una petición |
| **Prowlarr** | No aplica: es un proxy de indexadores; cada petición es una búsqueda | 429 → `RetryAfter` o **1 h**; `DisabledTill` persistido; `FilterBlockedIndexers` omite el bloqueado y siguen los demás; `HttpIndexerBase.cs:479-486`, `IndexerFactory.cs:239-251` | No hay deseo; el bloqueo es del indexador, no del resultado | El indexador se muestra bloqueado; no hay próximo intento por elemento | Petición de búsqueda; el estado persistido sobrevive al reinicio |
| **Kapowarr** | No repite lo viejo: las tareas periódicas son `update_all` y `rss_sync`; `auto_search` se lanza al añadir o a mano; `tasks.py:30-36`, `467-505`, `618-660` | No hay estado de indexador; en GetComics un 429 de la página prueba otro enlace y, si solo quedan limitados, falla la descarga; `GetComics.py:446-449`, `715-725` | No hay intento por deseo que gastar; la búsqueda no se repite | No hay próximo intento por deseo | `TaskHandler` y cola de tareas; la búsqueda automática es una tarea |
| **Mylar3** | Búsqueda activa **diaria** (1440 min, mínimo 360) de los `wanted`; a los 14 días de `DateAdded` el número deja de entrar en la búsqueda activa (tier 2); `config.py:114`, `117`; `search.py:1907-1930` | No hay estado de fuente ni `Retry-After`; un 403/Cloudflare de GetComics se registra y se corta la búsqueda; `getcomics.py:347-350` | No hay estado por fuente; el turno diario sigue y el corte de 14 días puede dejar fuera lo viejo | No hay próximo intento por elemento; programador y lista | La búsqueda es un trabajo del programador (`__init__.py:505`, `566-574`) |
| **Suwayomi** | Actualización global de la biblioteca cada `globalUpdateInterval`; no hay «deseo» ni «lo que falta» | Rate limit por fuente en el interceptor de la extensión (`RateLimitInterceptor.kt`); **no** se lee `Retry-After`/429 de fuente | El fallo queda en `tracker` **en memoria** y la UI lo muestra como `FAILED`; el siguiente barrido global vuelve a encolar; `Updater.kt:300-358` | No hay próximo intento por manga; la actualización global vuelve a pasar | Actualización en corrutina; colas por fuente y semáforo; `lastFetchedAt` por manga |
| **Listenarr** | Barrido automático cada **1 h**; cooldown por libro de **24 h**; 5 s entre libros; `AutomaticSearchTiming.cs:44-57` | No hay estado de indexador; sí `Retry-After` en la descarga del fichero torrent, no en la búsqueda | **Un fallo no controlado no actualiza `LastSearchTime`**: el libro queda elegible para el siguiente barrido; `AutomaticSearchService.cs:103-140`, `365-380`; el cooldown solo se escribe tras procesar | No hay próximo intento por libro visible aquí; el barrido de 1 h es el siguiente | Servicio en segundo plano (`HostedService`) |
| **Tranga** | Revisa capítulos cada **3 h** (`Constants.cs:32`, `CheckForNewChaptersWorker.cs:15`); descargas despiertan cada minuto | Token bucket local (`RateLimitHandler.cs:20-45`); si no hay permiso devuelve 429 **a sí mismo**; no lee `Retry-After` | No hay estado de fuente persistido; fallo → siguiente barrido | No hay próximo intento por manga | Workers periódicos |
| **Seerr** | No aplica: búsqueda contra TMDB; no hay indexadores ni cortesía por fuente | No aplica | No aplica | Su lección es de estado: no distinguir «buscando» de «sin resultados» (issue #701, ficha anterior) | Petición de la interfaz |
| **Kaizoku** | Archivado; cola de descargas con `attempts: 20` (`src/server/queue/download.ts:84`) | No hay estado de fuente | No aplica | No hay referencia viva | Cola de descargas |
| **ZascArr hoy** | 6 h/24 h/7 días por `added_at`; ciclo cada 60 min; 2 manuales + 2 de política por pasada; techo de 2/h de política | Cola compartida en memoria; foro a 25 s, presupuesto 60 s; bloqueo máximo 1 h; Prowlarr sigue; estado de fuentes en `/api/estado/cortesia` y en Estado | Restaura la marca; **no** consume el cupo, pero la marca anterior sigue dentro de la cadencia semanal | `proximo_intento` = `next_retry_at` o `last_searched_at + cadencia`; fila «se reintentará» y fila «5 de enero» a la vez | Automática en bucle; manual en petición web con sesión de BD durante la red |

### 3.2 Lo que dicen las referencias más cercanas

**Sonarr/Radarr.** No resuelven el «buscar lo viejo»: no tienen una tarea periódica que repita lo
que falta; lo que se busca al añadir o a mano, más lo que entra por RSS. Para el problema de la
**fuente**, sí tienen el contrato más maduro: un 429 o un fallo transitorio se convierte en un
bloqueo del indexador con fecha (`DisabledTill`), persistido y visible como aviso de salud; el
indexador bloqueado no se consulta y los demás siguen. El episodio o la película no recibe un
«se reintentará»: si no hay ningún indexador disponible, ni siquiera se marca `LastSearchTime`; si
hay alguno, la búsqueda cuenta como hecha con los disponibles. ZascArr puede **adoptar la regla**
del bloqueo persistido, pero no el «no buscar lo viejo»: el Coleccionista perdería precisamente lo
que la auditoría de búsquedas quiere conservar.

**Prowlarr.** Es la referencia del **estado de la fuente**: 429 con `Retry-After` exacto o 1 h,
`DisabledTill` persistido, indexadores bloqueados filtrados y el resto consultado. No tiene
deseos ni cadencia; su bloqueo es global por indexador. ZascArr ya tiene la cola compartida y el
estado `/api/estado/cortesia`, pero el bloqueo vive en memoria y no se conecta con la fila del
deseo.

**Listenarr.** Es la referencia del **fallo que no gasta el turno**: el barrido busca los libros
elegibles; si procesar un libro lanza una excepción, no se escribe `LastSearchTime`; el libro
sigue elegible para el siguiente barrido. El cooldown de 24 h se escribe solo después de procesar
(con o sin resultados). Ese es exactamente el contrato que ZascArr necesita para no confundir «la
fuente no estaba» con «el deseo se intentó». Listenarr no tiene estado por fuente ni lee
`Retry-After` en los indexadores; la parte de fuente hay que tomarla de Sonarr/Prowlarr.

**Mylar3.** Es el contraejemplo: no tiene estado de fuente, un 403/Cloudflare de GetComics se
registra y se corta, y a los 14 días de `DateAdded` el número deja de entrar en la búsqueda
activa. Una espera temporal de la fuente no cambia el reloj del deseo; el reloj es la antigüedad.
Es justo lo que ZascArr no debe copiar.

**Suwayomi.** El patrón interesante es de operación: actualización global en corrutina, cola por
fuente y estado de trabajos visible. El estado de fallo está en memoria; no hay `Retry-After` ni
próximo intento por manga. ZascArr puede tomar la cola/estado, no el contrato de reintento.

**Kapowarr.** No repite lo viejo y no tiene estado de fuente; en GetComics un 429 se trata como un
enlace limitado más y se prueban otros. Es un patrón útil de «otro enlace», no de «otra vez
mañana».

### 3.3 La búsqueda en el foro: la fuente que no tiene equivalente

Ninguna de las diez referencias hace una **búsqueda en un foro IPB** como la de ZascArr. Lo más
cercano es:

- **Prowlarr** (y Sonarr/Radarr): indexadores HTTP con login/cookies y estado por indexador.
  Prowlarr guarda también las cookies en `IndexerStatus`
  (`Indexers/IndexerStatus.cs:12-13` de Prowlarr); el 429 se convierte en `DisabledTill`. No hay
  scraping de un foro ni búsqueda por palabra clave.
- **Mylar3 y Kapowarr**: scrapean **GetComics** (DDL) y, en Kapowarr, otros enlaces. No hay login
  de foro, `Search Flood Control` ni estado de fuente; un 403/429 se registra o se prueba otro
  enlace.
- **Suwayomi y Tranga**: conectores/extensiones de fuentes; rate limit por fuente o token bucket
  local, sin leer `Retry-After`.
- **Sonarr/Radarr**: el feed RSS cubre lo nuevo; la búsqueda manual es por episodio/película. No
  es una búsqueda de foro ni sirve para lo antiguo.

Qué hace ZascArr y qué se puede tomar:

| Aspecto de la búsqueda en el foro | ZascArr hoy | Referencia / resultado |
|---|---|---|
| Consulta | Por **serie** (sin número) y el número se filtra después; es lo que encuentra el #17 que Prowlarr no ve (`_candidatos_del_foro`, `orchestrator.py:1221-1240`; auditoría H-01) | **Conservar**. Mylar3/Kapowarr buscan por título/número; Sonarr/Radarr no buscan lo viejo. No cambiar a una consulta por número |
| Caché | `_foro_por_serie` guarda resultados dentro del orquestador; **no guarda una espera** (`orchestrator.py:1236`) | **Mejorar**: la espera es de la fuente, no del deseo; un estado global evita repetir login y búsqueda por cada deseo. 39 deseos / 9 series |
| Login/sesión | Nuevo `ForumScraper` y login por búsqueda (`orchestrator.py:1266-1267`; `forum_scraper.py:519`); cookies en memoria | **Adaptar** de Prowlarr: reutilizar sesión/cookies si el foro lo permite; medir el coste; no es obligatorio para el arreglo del reintento |
| Ritmo | Lectura 2 s; búsqueda 25 s; presupuesto 60 s; el foro tiene `Search Flood Control` (`forum_scraper.py:25`, `419-420`, `469-477`); cortesía compartida | **Conservar** la cortesía; no cambiar 25 s/60 s sin medir. El 429/flood se convierte en estado de fuente |
| Lo nuevo | `seguimiento` lista temas (10 por pasada, 45 min) y `blog/RSS`; no es un RSS global (auditoría H-04) | **Complemento**, no sustituto de la búsqueda de lo viejo. Sonarr/Radarr usan RSS para lo nuevo; Mylar3 busca lo viejo a diario. Lo viejo del foro solo se encuentra con la búsqueda |
| ¿Quitar el foro o solo Prowlarr? | El foro encuentra el #17 que Prowlarr no devuelve (H-01) | **Descartar**: perdería la fuente que resuelve el caso real. La búsqueda del foro se conserva |

El foro es, por tanto, una fuente con **su propio contrato** (login, búsqueda, flood, cortesía) y no
un indexador de Prowlarr. El estado de fuente persistido y el «no gastar el turno del deseo» de §5
valen igual para él; la búsqueda por serie y el listado/RSS no se sustituyen entre sí.

## 4. Supuestos de las referencias que no valen en ZascArr

- **Unidad.** El deseo de ZascArr es un número o una serie con origen manual o de política; el
  episodio, la película, el libro o el capítulo de las referencias no tienen esa mezcla de
  «política» + «manual» ni el techo de 2/h.
- **Fuentes.** Sonarr/Radarr/Prowlarr trabajan con indexadores detrás de Prowlarr; ZascArr consulta
  Prowlarr **y** un foro IPB con su propio flood y su propia cortesía, además de Tebeosfera y otros
  metadatos. El foro no es un indexador de Prowlarr. **Ninguna referencia hace una búsqueda IPB**;
  Prowlarr es el contrato más cercano para login/cookies/estado y Mylar3/Kapowarr para scraping
  DDL, pero ninguno tiene el `Search Flood Control` del foro. La búsqueda del foro no se puede
  sustituir por RSS o por el listado de temas para lo viejo: el #17 de la auditoría solo lo
  encuentra la búsqueda por serie.
- **Cadencia.** Sonarr/Radarr **no** buscan lo viejo periódicamente; Mylar3 abandona a los 14 días;
  Listenarr usa 1 h de barrido y 24 h de cooldown; Tranga repite cada 3 h. ZascArr tiene una
  cadencia propia por antigüedad (6 h/24 h/7 d) que no existe en esas referencias y que la
  auditoría quiere conservar.
- **Presupuesto.** El techo de 2/h de política y el máximo de 8 por tanda son de ZascArr; ninguna
  referencia tiene un cupo equivalente por deseo.
- **Coste y operación.** La Pi comparte 512 MB; las referencias .NET/Java/AGPL no son el patrón de
  coste. ZascArr ya cubre la cortesía compartida y la fuente de descarga; no se añade una
  dependencia.
- **Control humano y legal.** ZascArr no facilita foros ni URLs y el enlace lo aporta el
  coleccionista; la referencia no puede entrar en el repo. Las licencias están en §2; esta ficha
  no reutiliza implementación.

## 5. Resultado por idea

| Idea | De | Resultado | Motivo o cambio |
|---|---|---|---|
| Estado de fuente persistido con `DisabledTill` / `Retry-After` | Sonarr, Radarr, Prowlarr | **Adaptar** | Misma regla; en ZascArr la fuente es el foro (y las demás fuentes con cortesía), no un indexador, y hoy el estado vive en `CortesiaProceso` (memoria). Persistir la fuente y su `bloqueada_hasta`; al arrancar, cargarlo; no reenviar hasta entonces |
| Omitir la fuente bloqueada y seguir con las demás | Sonarr, Prowlarr; ya en ZascArr | **Construir sobre lo propio** | `asyncio.gather` y `forum_cortesia_sin_bloquear_prowlarr` ya lo hacen; se conserva |
| Un fallo/espera de fuente no gasta el turno del deseo | Listenarr; «si ningún indexador, no se marca» de Sonarr | **Adaptar** | El deseo sigue elegible cuando la fuente vuelve. En ZascArr: usar `next_retry_at` con la espera/`bloqueada_hasta`; la cadencia se aplica después de una búsqueda real |
| Separar el estado de la fuente del `last_error` del deseo | Sonarr (salud del indexador), Prowlarr, Estado de ZascArr | **Adaptar** | La fila no debe decir «se reintentará» si el próximo intento es el 5 de enero; mostrar «Prowlarr no encontró; foro en espera hasta X» y enlazar al estado de fuentes |
| Espera real en el texto, no «unos segundos» | Sonarr («Disabled for …»), Prowlarr, mensaje propio de ZascArr | **Mejorar** | `CortesiaEnEspera` ya trae `espera_estimada_s` y `motivo`; el texto fijo los pierde. Distinguir `bloqueo_fuente` (persistir) de `cortesia`/`reintento` (cola propia) |
| Cadencia por antigüedad (6 h/24 h/7 d) | ZascArr (BL-CAD1); ninguna referencia | **Construir sobre lo propio** | Se conserva; las referencias o no buscan lo viejo, o usan un cooldown fijo, o abandonan. No volver a 6 h para todo |
| Lista de espera con cupo de 2/h | ZascArr | **Construir sobre lo propio** | Se conserva; el reintento por fuente no lo salta. El manual puede buscar cuando quiera |
| Búsqueda del foro por serie, número filtrado después | ZascArr; auditoría H-01 | **Construir sobre lo propio** | Se conserva; no se cambia a una consulta por número. El #17 solo aparece por la búsqueda de serie |
| Caché de serie que guarda resultados pero no esperas | ZascArr (`_foro_por_serie`, `orchestrator.py:1236`) | **Mejorar** | La espera es de la fuente, no del deseo; un estado global evita repetir login/búsqueda. 39 deseos / 9 series |
| Sesión/cookies del foro reutilizadas | Prowlarr (`IndexerStatus.cs:12-13`) | **Adaptar (opcional)** | Menos logins; medir coste; no es condición para arreglar el reintento |
| Listado de temas / RSS para lo nuevo | Sonarr/Radarr RSS; ZascArr `seguimiento`/blog | **Construir sobre lo propio** | Complemento, no sustituto de la búsqueda de lo viejo; el listado no encuentra el #17 |
| Quitar el foro o usar solo Prowlarr | — | **Descartar** | Perdería la fuente que resuelve el caso real (auditoría H-01) |
| Búsqueda manual larga en petición web con sesión de BD | Sonarr (automática encolada; manual por ítem), Suwayomi/Listenarr/Kapowarr (trabajos) | **Adaptar, otra historia** | El patrón es trabajo en segundo plano o sesión corta por operación; no mezclar con el reintento. Evidencia del pool en §1.4 |
| «No buscar lo viejo» | Sonarr, Radarr | **Descartar** | Es lo contrario del objetivo del Coleccionista y de la auditoría; ZascArr debe seguir buscando lo antiguo, no abandonarlo |
| Abandono a los 14 días | Mylar3 | **Descartar** | Ya es una decisión explícita de ZascArr no abandonar; la fuente no debe convertirse en una fecha de caducidad |
| Repetir cada 3 h o cada minuto sin backoff por fuente | Tranga | **Descartar** | No lee `Retry-After`; un token bucket local no es un estado de fuente; aumenta el riesgo de flood |
| No tener estado de fuente y probar otro enlace | Kapowarr | **Descartar como contrato** | El «otro enlace» ya existe en el flujo; no resuelve el bloqueo de la fuente ni el próximo intento |
| Búsqueda contra una única fuente (TMDB) | Seerr | **No aplica** | No hay cortesía por indexador ni deseo; solo la lección de no mentir en el estado |
| Cola con 20 intentos | Kaizoku | **Descartar** | Archivado y sin estado de fuente; no es referencia viva |
| «Atascada» de la tarea de descargas | ZascArr | **Fuera de alcance** | `ATASCADA_S = 600` frente a una actualización horaria (`tareas.py:19`, `216`); es un indicador, no el ciclo; no se mezcla |

## 6. Matriz ponderada (nivel 2)

Pesos por defecto del procedimiento; notas de 1 a 5, a juicio de quien redacta. El PO puede mover
hasta tres pesos antes de decidir; esta matriz no aprueba nada.

| Opción | Coleccionista (25) | Pi (20) | Seguridad y legal (20) | Requisito (15) | Encaje (10) | Mantenimiento (5) | Salida (5) | /100 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **A. Solo decir la verdad** (texto y enlace al estado; no cambia la elegibilidad) | 2 | 5 | 5 | 1 | 5 | 5 | 5 | **73** |
| **B. `next_retry_at` con la espera, estado de fuente en memoria** | 4 | 5 | 5 | 3 | 5 | 4 | 5 | **88** |
| **C. B + estado de fuente persistido y visible en Deseados/Estado** | 5 | 4 | 5 | 5 | 4 | 4 | 4 | **92** |
| **D. C + búsqueda manual en trabajo de fondo** (historia aparte) | 5 | 2 | 5 | 5 | 2 | 3 | 3 | **78** |
| **E. Volver a la cadencia de 6 h para todo** (descartar) | 1 | 2 | 2 | 1 | 5 | 5 | 5 | **44** |

**Recomendación:** **C** (con B como mínimo si el PO no acepta una migración pequeña para el
estado de fuente). **D** es una historia distinta, para el pool y la búsqueda manual; **A** no
arregla lo que el Coleccionista ve (seguiría «5 de enero»); **E** aumenta la presión y deshace la
cadencia que la auditoría pidió.

## 7. IGUALAR y MEJORAR

**IGUALAR (mínimo competitivo).**

- Bloqueo de fuente con `Retry-After`/`DisabledTill` persistido y visible; la fuente bloqueada se
  omite y las demás se consultan. Referencias: Sonarr/Radarr/Prowlarr.
- Un fallo/espera de fuente no gasta el turno del deseo; después de una búsqueda real, el reloj de
  la cadencia vuelve a contar. Referencia: Listenarr; salvaguarda de Sonarr si no hay ningún
  indexador.
- El deseo no promete un reintento que su próximo intento no va a cumplir. Contraste: Seerr #701,
  que no distingue «buscando» de «sin resultados»; ZascArr tiene «Próximo intento» desde BL-CAD1 y
  debe hacerlo coherente con el motivo.
- **En el foro**, la sesión/cookies y el bloqueo son de la fuente, no del deseo: mientras la fuente
  está en espera, no se repite el login ni la búsqueda por cada deseo. Prowlarr guarda las cookies
  (`IndexerStatus.cs:12-13`) y el bloqueo; ZascArr hoy crea un `ForumScraper` y hace login en cada
  búsqueda (`orchestrator.py:1266-1267`).

**MEJORAR (con evidencia).**

- **Combinar** el estado de fuente con la cadencia por antigüedad. Ninguna referencia lo hace:
  Sonarr/Radarr no buscan lo viejo; Mylar3 abandona a los 14 días; Listenarr no tiene estado de
  fuente; Prowlarr no tiene deseos. El caso de los 25 deseos con «próximo intento» el 4/5 de enero
  es la evidencia de que hoy la combinación falla.
- El **próximo intento del deseo** se calcula con la espera de la fuente (su `bloqueada_hasta` o
  `espera_estimada_s`), no con la cadencia; la cadencia se aplica **después** de la búsqueda real.
  Se conserva el cupo de 2/h: de los 25 deseos antiguos, los 19 de política salen a 2/h (~10 h) y
  los 6 manuales a 2 por ciclo (~3 h); en total, unas 10 h, no una semana.
- El **texto y el estado** salen del mismo dato: la fila dice qué fuente está en espera y hasta
  cuándo; el estado de fuentes de `/api/estado/cortesia` y de la pantalla Estado ya tiene esa
  información. No se inventa una pantalla nueva.
- El bloqueo de fuente persiste y **no se vuelve a golpear al reiniciar**; el 15:48:46 es la
  evidencia de que hoy se vuelve a golpear.
- **La espera del foro es global y se guarda como estado**, no como anomalía de cada deseo: los 39
  deseos eran de 9 series y la fuente se intentó 39 veces porque `_foro_por_serie` no guarda la
  espera (`orchestrator.py:1236`). Un estado/circuit breaker por fuente evita los 39 logins y las
  39 llamadas a la búsqueda; la fila solo dice «foro en espera hasta X» y el deseo queda
  programado para cuando vuelva. La búsqueda por serie sigue siendo la misma.

**Anti-patrón que no se copia.** Contar el fallo de la fuente como un intento del deseo y dejar que
la cadencia (semanal), el corte de 14 días o un simple «no hay nada» decidan por el coleccionista.
Tampoco sustituir la búsqueda del foro por el listado/RSS para lo viejo: el listado no encuentra el
número 17; solo lo encuentra la búsqueda por serie.

## 8. Pruebas que debe traer la historia

Antes de programar, al menos una prueba del caso que motivó la historia y otra del límite que las
referencias no cubren. Sin red ni foro reales; fuente simulada y Postgres cuando toque.

| # | Caso | Esperado | Por qué |
|---|---|---|---|
| 1 | Deseo antiguo (cadencia semanal), `last_searched_at` reciente y `CortesiaEnEspera`/flood de 3600 s | Tras la búsqueda, `next_retry_at` = el final de la espera (no la semana); `proximo_intento` lo muestra; Prowlarr sí se consultó | El caso de los 25 deseos |
| 2 | El mismo deseo con una búsqueda real sin resultados (sin espera de fuente) | La cadencia semanal sigue mandando; no se crea un reintento corto | No se cambia la cadencia para todos |
| 3 | Bloqueo de fuente persistido; se crea un orquestador/proceso nuevo | No se consulta el foro antes de `bloqueada_hasta`; Prowlarr sí; al vencer, se consulta | Lo que Listenarr/Sonarr/Prowlarr cubren y ZascArr hoy no |
| 4 | Fila y parcial de Deseados tras la espera | Texto con la fuente y la espera reales; «se reintentará» solo si hay un reintento programado; no «unos segundos» para 3600 s | Que el estado no mienta |
| 5 | Varios deseos en espera con el techo de 2/h | No se supera el cupo; no se martilla la fuente; el manual sigue disponible | Límite propio del proyecto |
| 6 | Búsqueda manual de varios deseos con una fuente lenta (historia D) | La sesión de BD no se retiene durante la red; /api/health y los contadores no se bloquearon | Hallazgo colateral §1.4; no mezclar con las anteriores |
| 7 | Dos deseos de la **misma serie** con el foro en espera | No se repite login ni búsqueda por el segundo; una sola espera de fuente; las filas muestran la misma espera | Los 39 deseos eran 9 series; la caché de serie no guarda esperas |
| 8 | Deseo con número en una serie (el caso #17) | La búsqueda del foro usa el título de la serie y no el número; el número se filtra después | Auditoría H-01: una consulta con número pierde el #17 |
| 9 | Si se decide reutilizar sesión/cookies del foro | El login no se repite por deseo de la misma serie; el estado de la fuente dura lo que el foro permita | Prowlarr guarda cookies; hoy ZascArr hace login por búsqueda |

La prueba 1 y la 3 son las que deben quedar rojas antes de implementar; la 2 evita la regresión
fácil de «acortar la cadencia para todos»; la 7 y la 8 protegen la búsqueda en el foro (por serie,
sin repetir la fuente); la 6 solo si se abre la historia del pool.

## 9. Decisiones del PO

1. **¿B o C?** C añade persistir el estado de fuente (una tabla o un estado operativo) y mostrarlo;
   B lo deja en memoria. Recomendación: C si se acepta una migración pequeña; B es el mínimo.
2. **¿La espera de fuente guarda el `next_retry_at` también en la búsqueda manual?** Recomendación:
   el estado de fuente es compartido; la marca de intento no se consume, pero el deseo queda
   programado para cuando la fuente vuelva. El botón «Buscar ahora» sigue disponible.
3. **¿Se mantiene el techo de 2/h?** Recomendación: sí en esta historia; de los 25 deseos
   antiguos, los 19 de política salen a 2/h y los 6 manuales a 2 por ciclo; en total, unas 10 h,
   no una semana. Si el PO quiere drenar más rápido, es otra decisión con coste medido.
4. **¿«Próximo intento» es la elegibilidad o la hora del ciclo?** El ciclo corre cada 60 min; la
   fila ya muestra la elegibilidad («ahora»). Recomendación: mostrar «a partir de» o la hora del
   próximo ciclo cuando la diferencia importe; no prometer una hora exacta.
5. **¿Se conserva la búsqueda del foro por serie y el listado/RSS solo para lo nuevo?**
   Recomendación: sí. No se cambia a una consulta por número (pierde el #17) ni se sustituye la
   búsqueda de lo viejo por el listado; el listado y el blog son complemento (auditoría H-01/H-04).
6. **¿Se reutiliza la sesión/cookies del foro y se evita repetir login por deseo?** Recomendación:
   sí si el foro lo permite y se mide; Prowlarr guarda cookies. Es parte del estado de fuente, no
   una condición para el arreglo del reintento. El estado global de espera debe evitar los 39
   intentos (9 series) mientras la fuente está bloqueada.
7. **El pool y el «atascada»** quedan fuera; si se quieren, abrir historia propia con su ficha.
   El «atascada» es un falso positivo estructural: `ATASCADA_S = 600` y la tarea de descargas solo
   se actualiza en el cierre horario (`tareas.py:19`, `216`; `main.py:297-300`).

## 10. Límites y NOT RUN

- **No ejecutado:** ninguna referencia, ni Prowlarr, ni foro, ni Transmission. Se leyó el código en
  los commits de §2; no se hicieron pruebas de integración de las referencias.
- **No confirmado:** el motivo exacto de la espera del foro (429, flood o la cola propia). No hay
  log del `Retry-After`; la recuperación de las 16:48 es la evidencia de que era temporal.
- **Búsqueda en el foro:** no se ejecutó una búsqueda IPB ni se midió el coste real de los logins,
  las cookies o los temas abiertos; el 25 s/60 s y el `Search Flood Control` se leyeron en el
  código. Los 39 deseos / 9 series son de la Pi. Ninguna referencia hace una búsqueda IPB; el
  contrato de Prowlarr (estado/cookies) y el de Mylar3/Kapowarr (scraping DDL) son aproximaciones,
  no equivalentes. No se propone cambiar el 25 s ni el presupuesto sin medir.
- **No reproducido:** el agotamiento del pool de la Pi; el 5+2 es el valor por defecto, no se ha
  leído el `.env` de la Pi. Las peticiones de Tebeosfera/Open Library de la misma franja son un
  candidato, no una causa probada.
- **No implementado ni probado:** las pruebas de §8; no hay spec ni código en esta ficha.
- **Referencias extendidas:** Seerr y Kaizoku no se estudiaron a fondo (no aplican o están
  archivados); Tranga y Listenarr se leyeron para la cadencia y el fallo, no para sus clientes.
- **Licencias:** Sonarr, Radarr, Prowlarr, Kapowarr, Mylar3 y Tranga son GPL-3.0; Suwayomi es
  MPL-2.0; Listenarr es AGPL-3.0; Seerr y Kaizoku son MIT. Se comparan patrones, no se copia
  código; esta ficha no incluye URL de foro ni datos del colector.
- **Caduca:** 2027-02-27, o antes si cambian `services/cadencia.py`,
  `services/orchestrator.py` (`_elegibles`, `_marcar_busqueda`, `_restaurar_marca`),
  `utils/cortesia.py`, `services/forum_scraper.py` o los commits de §2.
