# Auditoría — buscar y conseguir lo publicado y lo que salga

> **Nivel 2** (búsqueda, fuentes, ciclo y modelo de datos).
> **Fecha:** 2026-12-28. **ZascArr auditado:** `main` en `246d83b5` (versión 1.15.1; la Pi estaba en ese mismo SHA).
> **Estado:** auditoría con propuestas; el PO aprobó el orden y encargó los lotes 1–7 el
> 2026-12-28/29. Los lotes 1–7 están implementados en `feat/bl-ident1`, `feat/bl-alias1`,
> `feat/bl-cand1`, `feat/bl-foro2`, `feat/bl-quiero3`, `feat/bl-rss1` y `feat/bl-cad1`
> (pendientes de revisión y fusión); este documento sigue siendo la auditoría, no el contrato.
> **Revisión del PO:** 2026-12-28; orden y decisiones en §7 y §8.
> Extiende, sin repetirlo, el [benchmark «Lo quiero»](benchmark-recorrido-lo-quiero-2026-12-23.md)
> y las fichas de [seguimiento](benchmark-seguimiento-series-2026-11-17.md),
> [Prowlarr](benchmark-busqueda-deseados-prowlarr-2026-11-11.md) y
> [Deseados](benchmark-DESEADOS-2026-11-16.md). Aquellas midieron el recorrido y las piezas;
> esta mira las **dos fuentes de descarga** y el punto exacto en que lo encontrado deja de ser automático.

## 1. Resumen

El recorrido de producto ya existe: **«Lo quiero»** (`BL-QUIERO1`), el ciclo que rota los deseos y
cierra los importados (`BL-CICLO1`), la ruta de Transmission (`BL-CICLO2`), la búsqueda del foro
por serie (`BL-FORO1`) y la lista de lo que se aparta (`BL-QUIERO2`). Las pruebas dirigidas pasan.
Lo que falla no es que falte el botón: es que **lo que se encuentra no siempre se puede descargar
solo**, y que las dos mitades que pide el coleccionista —«lo ya publicado» y «lo que salga»— no
están unidas en todos los casos.

Siete hechos medidos o comprobados en el código:

1. **El foro encuentra, pero no descarga solo.** En la Pi, la búsqueda en vivo de «Absolute Batman»
   devuelve los números 1 a 17 (21 enlaces, incluido `Absolute Batman 17 [HenryKabuto CRG].cbz`);
   Prowlarr no devuelve ese número. El deseo #17 está en la lista, pero `BL-FORO1` D1 saca del envío
   automático todo lo hallado buscando por serie. Al buscar ese deseo con la regla actual, quedará en «Necesita que elijas»:
   el coleccionista tendrá que buscar otra vez y pulsar.
2. **Los alias no se usan para buscar.** Solo se usan para aceptar lo que ya volvió. En la Pi no hay
   ningún alias activo. En la prueba en vivo, Prowlarr `X-Men` devolvió 123 resultados crudos, **ninguno**
   con «Patrulla»; `La Patrulla-X` devolvió 14, todos con «Patrulla». Aunque el alias estuviera
   activo, la consulta seguiría siendo `X-Men`. Comic Vine sí trae alias; ZascArr no los pide.
3. **«Todos y los que salgan» no existe para la mayoría de la biblioteca.** Solo se ofrece si el
   total es fiable, y solo Comic Vine lo es. En la Pi: 291 series, **228 sin total**, 132 manuales,
   13 de Tebeosfera, 3 de GCD y 2 sin fuente; **ninguna** no-Comic Vine tiene total. Para esas series se elige
   «Los que haya ahora» (una foto) o «Solo los que salgan» (futuro), pero no las dos en un gesto.
   «Los que haya ahora» también se queda en una foto: no sigue buscando los antiguos.
4. **El seguimiento no es el RSS de Sonarr.** Detecta un archivo en el foro o en Prowlarr, crea un
   deseo, tira el enlace encontrado y vuelve a buscar por número. No hay sincronización de
   novedades por indexador; se consulta serie a serie, 10 por pasada y 10 temas del foro, cada 45
   minutos, y se puede perder lo que no quepa en el cupo. El blog/RSS no entra en el seguimiento.
5. **El filtro de identidad tiene falsos positivos y no es el mismo en todas las puertas.**
   Prowlarr devolvió en vivo `Absolute Batman T01 - 2025 [CBR] [FR]`; para el deseo «Absolute
   Batman» #1, `es_seguro` lo acepta (el parser lee T01 como número 1). El seguimiento también lo
   aceptaría. `One Piece 01 - Edición 3 en 1` pasa `es_seguro`; el seguimiento sí lo rechaza. Y
   «Buscar ahora» puede enseñar como resultado normal algo con volumen o subtítulo que el ciclo no
   enviará.
6. **La búsqueda se multiplica.** Con 24 indexadores seleccionados en Prowlarr, cada búsqueda de
   ZascArr es una búsqueda de Prowlarr que consulta esos 24. El seguimiento consulta hasta 10
   series por pasada (32 pasadas/día) y el ciclo busca 2 deseos de política por hora más 2 manuales
   por ciclo; el tope por hora cuenta **deseos**, no peticiones ni indexadores. En la Pi hay 4
   series seguidas y 88 deseos esperando. Son números para medir, no una acusación: no hay
   presupuesto de peticiones.
7. **Faltan estados para fiarse.** «Novedades» no marca las series que solo se siguen (sin política
   ni deseo vivo); una colección que veta la búsqueda automática no impide el seguimiento; la
   ficha sigue ofreciendo «Números que aún no han salido» como opción deshabilitada con un motivo
   que ya no es cierto; y el coleccionista no ve cuándo se volverá a buscar ni qué fuentes
   respondieron.

La propuesta de fondo es separar dos trabajos que hoy comparten camino:

- **Novedades:** una sincronización de lanzamientos recientes (RSS por indexador de Prowlarr, listado
  del foro y feed del usuario), que cruza contra todas las series seguidas y **conserva el
  lanzamiento encontrado**. Es el equivalente del RSS Sync de Sonarr/Kapowarr.
- **Backlog:** buscar lo que falta con un turno visible y una cadencia que no dependa de repetir la
  misma consulta para siempre; el equivalente a la búsqueda de lo publicado.

Y, por separado, una decisión de producto: **qué se acepta como envío automático**. Hoy el foro —la
fuente que sí tiene los números en español— siempre obliga a elegir. Sin cambiar eso, «automático»
no se cumple para buena parte de la biblioteca.

## 2. Base, método y límites

- Código leído en `main` `246d83b5` (2026-12-28), en un worktree limpio. Documentos vivos consultados:
  `CLAUDE.md`, `AGENTS.md`, las especificaciones `BL-CICLO1`, `BL-CICLO2`, `BL-QUIERO1`,
  `BL-QUIERO2`, `BL-FORO1`, `BL-INT9` y los benchmarks citados.
- **Pruebas dirigidas ejecutadas en local:** `test_ciclo_deseados.py`, `test_foro_consulta_por_serie.py`,
  `test_quiero.py`, `test_seguimiento_*.py`, `test_orchestrator.py`, `test_prowlarr_indexers.py`
  (229 verdes) y el conjunto de fuentes/UI/seguimiento (`test_web_wishlist.py`,
  `test_web_serie_seguimiento.py`, `test_blog_feed.py`, `test_apartados.py`, etc.; 198 verdes y 3 saltadas, con
  solapamiento). Con Postgres real: `test_quiero_pg.py` y `test_ciclo_deseados_pg.py`, 101 verdes.
- **Pruebas de fuentes en vivo, solo lectura, en la Pi:** Prowlarr y el foro configurados; no se
  envió ninguna descarga, no se modificó la base y no se pulsó «Buscar ahora». Se hicieron búsquedas
  directas con los clientes de ZascArr y una consulta de agregados a la base. Los títulos citados
  son públicos; no se recogen credenciales, URLs internas ni enlaces de descarga.
- **Estado de la Pi:** Prowlarr `2.3.5.5327`; 80 indexadores (79 encendidos; **79 con `supportsRss`**; 24
  seleccionados en Ajustes, los 24 con RSS y búsqueda). Foro encendido y aviso legal aceptado.
  Un ciclo de seguimiento registrado hoy: 10 temas, 0 hallazgos.
- **Límite principal:** no se ha ejecutado un envío real ni se ha esperado a un ciclo completo para
  ver los estados cambiar. La matriz de §5.1 y los casos de identidad de §5.3 se han recorrido con
  pruebas y lectura de código; en vivo se hicieron las cuatro consultas de §5.2, no una por celda. Las afirmaciones sobre lo que hará el ciclo son del código; las fuentes
  son una foto de un momento.

## 3. El recorrido, en una página

```
Descubrir / Deseados
   │  «Lo quiero» / «Todos y los que salgan» / «Los que haya ahora» / «Un número»
   ▼
Series + wishlist (POLICY / MANUAL / SEGUIMIENTO)
   │  ciclo de 60 min: sync_policy → process_wishlist → check_completions
   │  seguimiento de 45 min: foro + Prowlarr → crea deseos SEGUIMIENTO
   ▼
_build_query: título [+ número]            (el foro, si es un número: solo título)
   │  Prowlarr · foro · blog/RSS, en paralelo
   ▼
_es_seguro / _motivo_de_apartado
   │  seguro → envío al cliente; dudoso → «Necesita que elijas» / «Otros resultados»
   ▼
Transmission / aMule → importador → Issue + File → deseo IMPORTED
```

Lo que ya está bien y no se discute: el turno de `BL-CICLO1`, el cierre sin límite y tras importar,
el filtro de envío automático por `es_seguro`, la vista de «Otros resultados» de `BL-QUIERO2`, el
cerrojo único de búsqueda y la creación del número pedido al importar (`BL-INT9`).

### 3.1. Las dos mitades que pide el coleccionista

| Lo que quiere | Cómo se pide hoy | Qué lo ejecuta |
|---|---|---|
| Todos los números ya publicados y los que salgan | «Todos (N) y los que salgan»: `wishlist_policy = faltantes` y `follow_new_issues = true` | Política + ciclo, y seguimiento |
| Lo que haya ahora | «Los que haya ahora»: busca títulos en fuentes y deja marcar números | Deseos manuales |
| Solo lo que salga desde ahora | «Solo los que salgan desde ahora»: `follow_new_issues = true` | Seguimiento |
| Un número concreto | «Un número: …» | Deseo manual por número |
| Un tomo único | «Es un solo tomo»: `kind = one_shot`, deseo de serie | Deseos manuales |

La primera fila es la única que responde a las dos mitades en un gesto, y solo se ofrece cuando el
total es fiable. Es la restricción que más choca con la petición original.

## 4. Benchmark

### 4.1. Versiones y fuentes

| Referencia | Versión / commit | Qué se miró |
|---|---|---|
| Sonarr | `v4.0.20.3014` (2026-09-16) | [FAQ](https://wiki.servarr.com/sonarr/faq), [Library](https://wiki.servarr.com/sonarr/library) |
| Radarr | `v7.1.2.11103` (2026-12-20) | [Library](https://wiki.servarr.com/radarr/library) |
| Mylar3 | `v0.8.3`, commit `cdc94a4` | [search.py](https://github.com/mylar3/mylar3/blob/cdc94a4/mylar/search.py), [config.py](https://github.com/mylar3/mylar3/blob/cdc94a4/mylar/config.py), [cv.py](https://github.com/mylar3/mylar3/blob/cdc94a4/mylar/cv.py) |
| Kapowarr | `V1.3.2`, commit `c191dda` | [search_discover.py](https://github.com/Casvt/Kapowarr/blob/c191dda6617929c81292483a8cc07f631111dae2/backend/features/search_discover.py), [search_action_planner.py](https://github.com/Casvt/Kapowarr/blob/c191dda6617929c81292483a8cc07f631111dae2/backend/implementations/search_action_planner.py), [search_full.py](https://github.com/Casvt/Kapowarr/blob/c191dda6617929c81292483a8cc07f631111dae2/backend/features/search_full.py), [tasks.py](https://github.com/Casvt/Kapowarr/blob/c191dda6617929c81292483a8cc07f631111dae2/backend/features/tasks.py) |
| Prowlarr | `v3.2.1.5871` (2026-12-20) como referencia; **la Pi tenía `2.3.5.5327`** | [Search](https://wiki.servarr.com/prowlarr/search); API real de la Pi (la versión de la Pi se comprobó por `/api/v1/system/status`) |
| ZascArr | `main@246d83b5` | Código, pruebas y Pi |

Se sigue la licencia de siempre: se toman **patrones**, no código. Kapowarr y Mylar3 son GPL-3.0;
Sonarr/Radarr, GPL-3.0. No se ha copiado ninguna implementación.

### 4.2. Qué hace cada una

| Mecanismo | Sonarr / Radarr | Mylar3 | Kapowarr | Prowlarr | ZascArr hoy |
|---|---|---|---|---|---|
| **Lo ya publicado** | No lo busca periódicamente: «Start search for missing…» al añadir y búsquedas manuales (Wanted/Missing) | Búsqueda automática de Wanted con `SEARCH_INTERVAL` (1440 min por defecto, mínimo 360) y corte `SEARCH_TIER_CUTOFF` de 14 días: lo más viejo deja de entrar en la búsqueda automática | «Search Monitored»/`auto_search` a mano o al añadir si se pide; no hay búsqueda periódica del backlog más allá del RSS | Búsqueda a petición | Turno continuo cada 6 h; 2 deseos de política/hora y 2 manuales/ciclo; no hay fecha visible |
| **Lo nuevo** | RSS Sync sobre todos los indexadores; 10–144 consultas/día; además «Recent Episodes» (lo emitido en los últimos 14 días o en el día siguiente) tras refrescar metadatos | RSS cada 20 min (`RSS_CHECKINTERVAL`; `ENABLE_RSS` nace apagado) + pull list semanal | RSS cada 30 min; `last_rss_sync − 2 días`; empareja título y `alt_title`, luego comprueba número; `monitor_new_issues` por defecto | No tiene feed agregado; publica un feed RSS por indexador | Seguimiento cada 45 min: una búsqueda de Prowlarr por serie seguida (10/pasada) y listado del foro (10 temas/pasada); sin RSS global; el blog no entra |
| **Identidad** | Identifica serie/episodio antes de valorar; rechaza con motivo; `TheXEM`/alias de escena | Título + número; alterna búsquedas con alias de Comic Vine | Título normalizado, `alt_title`, volumen y número; primera fase por volumen, luego por número; variaciones de consulta; `choose_downloads` para packs | Solo transporta categorías/indexers | `es_seguro` (título/alias/volumen/número) y `_candidato_es_del_numero`; alias solo en el filtro, nunca en la consulta; variantes T01/3-en-1 no se detectan |
| **Alcance por serie** | Monitor All/Future/Missing/Existing/Recent/Pilot/…; «All» excluye especiales; especiales se marcan aparte | Watchlist por serie; anuales y story arcs tienen su propio espacio | Volumen + issues monitorizados; `monitor_new_issues` separado; especiales/one-shots como versión especial | — | `wishlist_policy` (faltantes/todos) + `follow_new_issues`; «Todos» solo con total fiable; anuales como serie aparte; el seguimiento rechaza anuales y especiales; «tomo» solo como obra única |
| **Lo encontrado** | RSS/decision engine elige y envía; la búsqueda interactiva enseña rechazados | Elige y envía en la búsqueda | `auto_search` elige descargas; el planificador evita repetir y busca por volumen antes que número | — | El ciclo busca y filtra; lo hallado por serie en el foro nunca se envía solo; «Los que haya ahora» crea deseos y luego los vuelve a buscar |
| **Packs/recopilatorios** | Packs de temporada; cuenta de episodios | — | `choose_downloads` elige una combinación sin solapes que cubra más números | — | Rechaza packs para envío automático; un archivo que cubre varios números no cierra varios deseos |
| **Fallo/descarga atascada** | Blocklist + re-búsqueda; los atascados esperan a la persona | Reintento/cutoff; fuerza cola | Blocklist | — | Backoff de envío; «Volver a buscar» manual (`BL-QUIERO2`); no hay bloqueo de enlaces ni detección automática de atascos |
| **Calendario/visibilidad** | Calendario, Wanted/Missing, actividad | Wanted/Upcoming, pull list | — | — | Novedades (semana), Deseados, Estado; no hay «próximo intento» ni estado del seguimiento |

Lo de Seerr, Suwayomi, Listenarr y Tranga ya está medido en el [benchmark de 2026-12-23](benchmark-recorrido-lo-quiero-2026-12-23.md);
no se repite aquí. Su lectura para este hilo: el camino de Seerr es el más corto, y Kapowarr es la
referencia más cercana en el trato de tomos, packs y títulos alternativos.

### 4.3. Ideas que valen para ZascArr

| Idea | De | Resultado | Motivo |
|---|---|---|---|
| Sincronizar lanzamientos recientes, no buscar cada serie | Sonarr, Kapowarr, Prowlarr | **Adoptar** | Escala con indexadores, no con series seguidas; el RSS de Prowlarr ya existe por indexador |
| Guardar el lanzamiento elegido, no solo el número | Sonarr, Kapowarr | **Adoptar** | El RSS de Sonarr y el `discover` de Kapowarr entregan el release al decisor; ZascArr lo descarta y re-busca |
| Buscar por título alternativo | Kapowarr (`alt_title`), Mylar3 (alias de CV) | **Adoptar** | Es la diferencia entre encontrar `La Patrulla-X` o no; ZascArr ya tiene el dato (`LocalAlias`) pero no lo usa en la consulta |
| Primero por volumen/serie, luego por número | Kapowarr | **Adaptar** | Ahorra peticiones, pero la API de búsqueda de Prowlarr no pagina con control; hay que medir el corte de resultados |
| Combinar packs que cubren varios números | Kapowarr (`choose_downloads`) | **Adaptar** | Hoy un pack se queda fuera y no cierra varios deseos; requiere explicación y confirmación |
| Buscar lo viejo con paciencia, pero limitar la cadencia | Mylar3 (14 días) | **Mejorar** | Mylar abandona en silencio; ZascArr no debe abandonar, pero tampoco repetir 6 h para siempre sin decirlo |
| Motivo visible de cada rechazo y elección manual | Sonarr/Kapowarr | **Ya hecho** | `BL-QUIERO2`; queda alinear el veredicto de la vista con el del ciclo |
| Monitor único con alcance (All/Future/Missing) | Sonarr | **Adaptar** | ZascArr tiene dos flags; «Lo quiero» ya los combina, pero la ficha aún los presenta como dos decisiones |
| Calendar con lo que sale | Sonarr | **Adaptar** | ZascArr tiene Novedades; debe incluir las series seguidas y no solo las que tienen política/deseo |
| Perfiles de calidad y carpetas al añadir | Sonarr | **Descartar** | El producto ya eligió un perfil tri-estado; no meter ocho campos de Sonarr |
| Descarga directa de webs | Kapowarr/Mylar | **Descartar** | Postura legal del proyecto |

## 5. Auditoría de las búsquedas

### 5.1. Qué se le pide a cada fuente

| Caso | Prowlarr | Foro | Blog/RSS |
|---|---|---|---|
| Deseo por número de grapa | `título + número` | solo `título` (BL-FORO1) | `título + número` |
| Deseo de serie entera o de saga | `título` / `título + issue_number` | `título` / `título + issue_number` | `título` / `título + issue_number` |
| Anual, especial o número no entero | `título + número` | si no es grapa entera, `título + issue_number` | `título + issue_number` |
| Búsqueda escrita a mano (`search_query`) | el texto | el texto | el texto |
| «Los que haya ahora» | solo `título` | solo `título` | solo `título` |
| Seguimiento de novedades | solo `título` | listado `showforum` | **no se consulta** |
| `LocalAlias` activo | **no se usa** | **no se usa** | **no se usa** |
| Título con volumen («Batman Vol. 1») | se envía entero | se envía entero | se envía entero |

Tres consecuencias directas:

- **La consulta y el filtro no hablan el mismo idioma.** El filtro acepta un alias
  (`_candidato_es_del_numero`), pero la consulta solo lleva `Series.title` (o el texto manual). Un
  alias que no se busca no trae nada; el filtro no puede aceptar lo que la fuente no devolvió.
- **Las dos formas de buscar un número no son equivalentes.** El ciclo busca `título + número` en
  Prowlarr; «Los que haya ahora» busca solo `título` en Prowlarr. Si un indexador se comporta como
  el foro (el número en la consulta reduce resultados), una de las dos vías falla. En la Pi, hoy:
  `Absolute Batman` devolvió 4 resultados en Prowlarr; `Absolute Batman 17`, 0. No se ha aislado si
  es que no existe en los indexadores o que la consulta lo esconde: **es una pregunta a medir**.
- **Seguir no usa el blog/RSS**, aunque el blog sea una fuente de búsqueda y `hay_fuente_de_busqueda`
  lo cuente. Con solo un blog encendido, «Solo los que salgan» no avisa y no está claro que no vaya
  a mirar nada. La UI de seguimiento sí dice «no hay fuente activa» cuando solo hay blog, pero
  «Lo quiero» no lo dice.

### 5.2. Prueba en vivo en la Pi (solo lectura)

No se envió ninguna descarga. La base es `main@246d83b5`; Prowlarr y el foro están encendidos; 24
indexadores seleccionados en Prowlarr. Fecha de la medida: 2026-12-28, por la tarde.

| Consulta | Prowlarr | Foro |
|---|---|---|
| `Absolute Batman` | 4 resultados; ninguno con el número 17; entre ellos `Absolute Batman T01 - 2025 [CBR] [FR]` y una colección Pre-Flashpoint | 4 temas, 21 enlaces; números **1 a 17**, incluido `Absolute Batman 17 [HenryKabuto CRG].cbz` |
| `Absolute Batman 17` | **0 resultados** | 3 temas ajenos («aquí explicado», «aquí expuestos», «campaña de donaciones»); no el #17 |
| `X-Men` | 123 resultados; **ninguno** con «Patrulla»; los primeros son libros ajenos | 10 temas |
| `La Patrulla-X` | 14 resultados; **los 14** con «Patrulla» | 10 temas |

Los recuentos de Prowlarr son la respuesta cruda de la API, antes del filtro de ZascArr.
La lectura: el foro es la fuente que tiene el número 17; la consulta con número no lo encuentra y la
consulta por serie sí. Prowlarr no lo tiene en esta pasada (no se puede concluir que la consulta con
número sea mala solo por este caso). Y el alias marca la diferencia en Prowlarr: `La Patrulla-X`
devuelve 14 resultados que la consulta `X-Men` no trae; ZascArr no los pediría aunque tuviera el
alias activo.

**El caso real de la biblioteca.** La serie «Absolute Batman» de la Pi tiene:

- `metadata_source = comic_vine`, 25 números, `follow_new_issues = true`, `wishlist_policy = faltantes`;
- 9 deseos de política, números 17–25; el #17 está en `wanted`, con `last_error = «No se encontró
  nada en las fuentes activas»` y última búsqueda el 2026-12-27;
- la fila del número 17 **no existe** en el catálogo; la búsqueda en vivo del foro sí devuelve su
  archivo.

Con el código vigente, la búsqueda de #17 encontraría el archivo por el foro, pero
`_process_item` (`orchestrator.py:547`) excluye del envío automático todo lo que esté en
`_hallados_por_serie`, y el deseo acaba en «Necesita que elijas» con `MOTIVO_ELIGE_TU`. Para que
se descargue, el coleccionista tiene que pulsar y elegir. **Es el mismo caso que pedía «buscar y
descargar automáticamente»; hoy no se cumple por diseño, no por un fallo del foro.**

### 5.3. Identidad: cuándo se acepta un archivo

`es_seguro` (`core/identidad_descarga.py:37`) es la última puerta del envío automático; el
seguimiento usa `casar_fichero` (`services/seguimiento.py:89`), y «Buscar ahora» usa
`_motivo_de_apartado` (`orchestrator.py:1244`). Son tres reglas distintas para decidir «esto es lo
que pido». Casos comprobados con el código de esta base y con nombres que Prowlarr devolvió en vivo:

| Archivo | Deseo | `es_seguro` | Motivo en «Buscar ahora» | Seguimiento |
|---|---|---|---|---|
| `Absolute Batman T01 - 2025 [CBR] [FR]` | Absolute Batman #1 | **sí** | normal | 1 |
| `Batman T02.cbz` | Batman #2 | **sí** | normal | 2 |
| `One Piece 01 - Edición 3 en 1 (Planeta).cbr` | One Piece #1 | **sí** | normal | `None` |
| `Absolute Batman 17 [HenryKabuto CRG].cbz` | Absolute Batman #17 | sí | normal | 17 |
| `Batman Vol 2 012.cbz` | Batman #12, volumen 1 | **no** | normal | 12 |
| `Batman - Hush 01.cbz` | Batman #1 | **no** | normal | 1 |
| `Batman Annual 01.cbz` | Batman Annual #1 | sí | normal | **`None`** |
| `One Piece v05.cbz` | One Piece #5 | no | tomo | `None` |
| `Batman 01-12.cbz` | Batman #12 | no | sin número | `None` |
| `Batman Vol. 1` (serie) frente a `Batman 012.cbz` | volumen 1, #12 | no | sin el nombre | `None` |
| `Saga 2 (2012).cbz` | Saga, una obra única | no | normal | 2* |

* `casar_fichero` devuelve 2 para `Saga 2`; el trabajo de seguimiento excluye las series
  `one_shot`, así que no crearía el deseo. La fila sirve para mostrar la diferencia de reglas.

Lo importante no es solo el par sí/no:

- **T01 y «3 en 1» se pueden descargar solos.** El parser de `naming.py:50` trata `T01` como número
  de issue porque para el BD europeo el tomo es el número; para una serie americana como «Absolute
  Batman» ese mismo `T01` es un tomo francés. La primera fila es un archivo que Prowlarr devolvió
  en vivo. `ES` acepta; el seguimiento también. `3 en 1` lo rechaza el seguimiento (`_RECOPILATORIO`,
  `seguimiento.py:84`) pero no `es_seguro`.
- **Lo que «Buscar ahora» enseña como normal no siempre lo envía el ciclo.** `_motivo_de_apartado`
  no mira volumen, subtítulo ni obra única; `es_seguro` sí. `Batman Vol 2 012`, `Batman - Hush 01`
  y `Saga 2` salen como resultados normales en la vista, pero el ciclo los rechaza. El
  «Otros resultados» de `BL-QUIERO2` no explica esos casos porque no los clasifica.
- **El mismo archivo no se trata igual según la puerta.** `One Piece 01 - Edición 3 en 1` es un
  ejemplo con resultados opuestos (búsqueda sí; seguimiento no).
- **El vínculo con la fuente sí está:** el foro encontró el #17; `es_seguro` lo aceptaría; el
  bloqueo es `BL-FORO1` D1. No es un fallo de `es_seguro` en ese caso.

### 5.4. «Todos» y lo ya publicado

En la Pi, a las 14:45 del 2026-12-28:

- 291 series: 141 de Comic Vine, 132 manuales, 13 de Tebeosfera, 3 de GCD, 2 sin fuente, 0 de
  AniList, 0 de Metron/Open Library;
- **63 con total, todas de Comic Vine**; 228 sin total; **ninguna** de Tebeosfera, GCD o manual
  tiene total;
- 23 series `annual` (22 con total), 24 `one_shot` (4 con total), 0 `special`;
- 4 series seguidas; **0 alias activos**; 63 deseos de política, 1 de seguimiento;
- 88 deseos en `wanted` con estos motivos: 45 «ninguno coincide con este número», 37 «no se
  encontró nada», 6 «otro nombre de serie». No hay ninguno en «Necesita que elijas» todavía
  (el despliegue de `BL-FORO1` es de hoy).

Para un coleccionista con 228 series sin total, la opción que une «lo que hay ahora» y «lo que
salga» no está en la pantalla. La única forma de tener las dos es pedirlas por separado: primero
«Los que haya ahora» y después «Solo los que salgan» (o al revés). Además:

- «Los que haya ahora» busca solo el título y es una foto; no se repite ni sigue buscando los
  antiguos. Si el número no está en los resultados de ese momento, no entra.
- Para una serie no-Comic Vine no hay lista de números publicados. Se pueden pedir números sueltos
  o los que aparezcan en una búsqueda, pero no «todos».
- Para manga, el total de AniList cuenta capítulos y no se ofrece «Todos»; los tomos no son
  «seguros» para `es_seguro` (`One Piece v05`), y «los que haya ahora» no puede marcarlos. El
  único camino es pedirlos a mano desde «Otros resultados» o abrir una obra única.
- La lista de números que sí conoce Comic Vine puede llegar después del alta; el alta de «Lo quiero»
  guarda el total (`total_issues`) pero no la lista (`numeros_fuente`), así que los primeros deseos
  de una serie nueva se generan como `1..N`. La lista del enriquecedor corrige el conjunto después;
  mientras tanto se pueden pedir números que no existen y perder el #0 si lo hay.

### 5.5. Seguimiento de lo que sale

Lo que ocurre en una pasada de `services/seguimiento.py` (`ejecutar_pasada`, línea 537):

1. Solo series con `follow_new_issues = true` y `kind != one_shot`. No mira colecciones con veto.
2. **Foro:** una lista `showforum=5`, hasta `seguimiento_max_temas` (10). Un tema se abre si su
   huella cambió; se marcan vistos. Si no hay frontera o es anterior a `follow_new_issues_since`,
   se ignora. Se extraen nombres de `ed2k`/`magnet` y se casan con `casar_fichero`.
3. **Prowlarr:** rotación por serie, hasta `seguimiento_max_series_prowlarr` (10) por pasada, una
   búsqueda por serie; se filtra por `publish_date >= since` y por nombre de archivo. Sin fecha, se
   descarta.
4. Se unen los hallazgos, se recortan a `seguimiento_max_deseos` (10) y se crean deseos
   `origen=seguimiento`. El aviso webhook (máx. 5) se envía después del commit.

Fricciones comprobadas en el código y en la configuración de la Pi:

- **No es RSS.** No hay una pasada que lea los lanzamientos recientes de todos los indexadores; hay
  una búsqueda de Prowlarr por serie. Con 4 series seguidas son 4 búsquedas por pasada (128 al día);
  el tope son 10 series (320 al día). Cada búsqueda de Prowlarr consulta los 24 indexadores
  seleccionados. La carga no se mide y no hay presupuesto de peticiones.
- **Se puede perder lo que exceda el cupo.** En el foro, el tema se marca visto entero después de
  leerlo, aunque contenga más de 10 hallazgos; `ejecutar_pasada` recorta la lista a
  `seguimiento_max_deseos` (`seguimiento.py:608`). Los números que caen fuera de ese recorte no se vuelven a
  procesar: el tema queda visto y, si cambia, el recorte vuelve a tener el mismo techo. Un tema
  con 20 archivos nuevos puede crear 10 deseos y perder 10. Con `max_deseos` 0 se marcan temas sin crear ninguno.
- **El blog/RSS no es una fuente de seguimiento.** El seguimiento solo usa foro y Prowlarr; el blog
  se usa en las búsquedas de deseos. Si el único origen del coleccionista es un feed, «Solo los que
  salgan» se guarda y no detecta nada.
- **El enlace encontrado se pierde.** `crear_deseos` crea un `Wishlist` con serie, número y origen;
  no guarda el release, el enlace ni la fuente. El ciclo lo busca de nuevo. Si la publicación ya no
  está en la búsqueda de Prowlarr o el foro no la devuelve por título, el hallazgo se queda en
  «Necesita que elijas» o en «sin resultados». El caso #17 de la Pi es exactamente eso: el foro lo
  tiene, pero el deseo se vuelve a buscar por número.
- **Los anuales y especiales no se siguen.** `casar_fichero` rechaza `is_annual` y `is_special`
  siempre (`seguimiento.py:99-104`). Aunque el anual sea una serie `kind=annual` con su propio
  título, seguirla no detecta sus números nuevos. Hay 23 series anuales en la Pi; ninguna seguida.
- **Los tomos de manga no se siguen.** `casar_fichero` rechaza cualquier `edition_kind`; los
  lanzamientos `One Piece v05` no crean deseo. «Los que haya ahora» tampoco los ofrece como
  seguros.
- **El cupo y la rotación no se ven.** No hay en la UI fecha de la próxima pasada, series que
  quedaron fuera del cupo, ni último resultado. Desactivar el seguimiento no borra los deseos ya
  creados (correcto, pero se dice solo en el texto plegado).
- **Un fallo de búsqueda del foro puede parecer «no hay nada».** `use_ipb_search` captura errores y
  devuelve `[]`; `foro_fallo` se usa en `buscar_numeros` pero no en el motivo del ciclo. Un fallo
  de login o de red deja el deseo con «No se encontró nada» o «otro nombre», no con «fuente
  inaccesible». Está reconocido en los límites de `BL-FORO1`; sigue siendo una fricción de D9.
- **El tope de 10 temas del foro** está reconocido; no se ha medido cuánto pierde. En una búsqueda
  por serie con muchos temas (ediciones, especiales), solo se abren los diez primeros.

### 5.6. Coste y cadencia

Valores de `config.py` y de la Pi:

| Concepto | Valor | Efecto |
|---|---:|---|
| `scan_interval_minutes` | 60 | 24 ciclos/día |
| `max_concurrent_downloads` | 2 | 2 deseos manuales/seguimiento por ciclo (48/día como máximo) |
| `politica_busquedas_por_hora` | 2 | 2 deseos de política por hora (48/día como máximo); es un tope de **deseos**, no de peticiones |
| `orchestrator_retry_cooldown_hours` | 6 | un deseo con resultado o candidato rechazado no se reintenta antes de 6 h |
| `seguimiento_interval_minutes` | 45 | 32 pasadas/día |
| `seguimiento_max_series_prowlarr` | 10 | hasta 320 búsquedas de Prowlarr/día por ese camino |
| `seguimiento_max_temas` | 10 | una lista y hasta 10 temas del foro por pasada |
| `seguimiento_max_deseos` | 10 | recorte global de los hallazgos de una pasada; lo sobrante puede perderse (foro) |
| Indexadores Prowlarr seleccionados | 24 | cada búsqueda de Prowlarr consulta los 24; 4 series seguidas = 128 búsquedas/día, ≈3.072 peticiones a indexadores si no hay caché |

Tres lecturas:

- **La cola no es el problema de justicia que era.** `BL-CICLO1` hace que todos los deseos tengan
  turno. El problema ahora es que **una serie de 54 números pide 54 búsquedas de Prowlarr**, y la
  política solo puede hacer 2 por hora: 27 h para una primera pasada. La interfaz lo dice; el
  coleccionista no tiene forma de acelerar una serie concreta.
- **Repetir 6 h para siempre es una decisión de producto, no una necesidad.** Sonarr no busca el
  pasado; Mylar deja de buscarlo a los 14 días; ZascArr lo repetiría para siempre, y cada intento
  vuelve a golpear Prowlarr y el foro. La propuesta de [§9.4 del benchmark](benchmark-recorrido-lo-quiero-2026-12-23.md)
  (6 h los 2 primeros días, diario hasta 2 semanas, después semanal) sigue sin medir.
- **El foro tiene dos ritmos.** Lectura 2 s, búsqueda 25 s (`forum_rate_limit` y
  `forum_search_rate_limit`). Una búsqueda de serie abre además hasta 10 temas. El testigo de
  cortesía es compartido por proceso, pero la UI solo dice «puede tardar un par de minutos». Los
  deseos que comparten serie ahorran búsqueda dentro del mismo ciclo (`_foro_por_serie`), no entre
  ciclos.

No se ha medido cuántas peticiones admiten los indexadores del usuario ni cuánto tarda una pasada
completa en la Pi; el benchmark lo dejó pendiente. Sin esa medida, no se recomienda subir el tope de
política.

### 5.7. Lo que ve el coleccionista

- **Deseados** no muestra el origen `seguimiento` ni distingue «nuevo detectado» de «pedido a
  mano»; el único aviso de novedad es el webhook opcional. Un hallazgo del foro puede quedar en
  «Necesita que elijas» sin que la lista diga que el archivo ya estaba localizado.
- **Novedades** marca «Te interesa» con deseos vivos o `wishlist_policy != ninguno`; no mira
  `follow_new_issues` ni la política efectiva de una colección
  (`services/novedades.py:220-223`). Una serie que solo se sigue no se resalta; una vetada por una
  colección puede resaltarse aunque no se busque.
- **La ficha** sigue enseñando «Números que aún no han salido» deshabilitado con el motivo de que
  falta una fuente que publique los números futuros. Ese motivo quedó viejo con `seguimiento`; la
  acción real está en otra tarjeta («Números nuevos»).
- **Colecciones:** `EXCLUIR` veta la política y retira items de política (`services/colecciones.py`,
  `services/politica.py`), pero `seguimiento` no lo comprueba. En la Pi no hay colecciones excluidas;
  aun así la semántica de «veta la búsqueda automática» no cubre el seguimiento.
- **Semántica de «Solo los que salgan»:** no desactiva una política `faltantes` que ya existiera.
  Si la serie estaba completándose, seguirá buscando los antiguos aunque el coleccionista elija solo
  los nuevos. El texto no lo advierte.
- **«Te faltan»** sigue siendo una lista de etiquetas sin acción; pedir un número concreto exige
  pasar por «Lo quiero» o por «Añadir a deseados → Un número». Está en el lote 2 del benchmark «Lo quiero».
- **La ficha no tiene «Lo quiero»** como acción; el camino es Descubrir o Deseados. Puede que el
  coleccionista busque en Deseados una serie que aún no está en la biblioteca y no la encuentre
  (el buscador de Deseados solo mira series ya catalogadas; la página lo dice en el subtítulo, pero
  no en el campo).
- **Packs:** un solo archivo que cubre 1–12 no cierra diez deseos; se queda en «Otros resultados»
  o hay que elegirlo a mano, y los deseos de los números cubiertos siguen abiertos. Es el lote 6 del benchmark «Lo quiero».

## 6. Hallazgos

Se ordenan por impacto en la promesa «buscar y descargar solo, lo viejo y lo nuevo». La severidad
mide el efecto en el coleccionista, no la dificultad de arreglo.

### H-01 — Lo que solo está en el foro no se envía solo (Alta)

**Qué pasa.** Todo lo que sale de una búsqueda del foro por serie queda en `_hallados_por_serie`
(`orchestrator.py:1069-1082`) y `_process_item` lo excluye del envío automático
(`orchestrator.py:545-550`). El deseo queda en `MOTIVO_ELIGE_TU`.

**Evidencia.** Caso «Absolute Batman» #17 en la Pi: el foro devuelve 1–17; Prowlarr no devuelve
el 17; el deseo #17 está en la cola. El archivo `Absolute Batman 17 [HenryKabuto CRG].cbz` pasa
`es_seguro` y `casar_fichero`; lo único que impide el envío es la regla del foro.

**Impacto.** La fuente que tiene los números en español obliga a una segunda búsqueda y a una
elección manual. El «automático» de Sonarr no se cumple para esos números. Además, el coleccionista
puede ver «Necesita que elijas» sin saber que ya se encontró el archivo exacto.

**Propuesta.** Decisión de producto y, después, una de estas dos:
- **A (mínima):** conservar el candidato encontrado y enseñarlo en el deseo con un botón «Enviar
  este»; no volver a buscar. Quita la segunda búsqueda, no la elección.
- **B (la que pide el coleccionista):** enviar solo los candidatos del foro que superen la misma
  prueba de identidad que Prowlarr y no tengan duda de volumen/año/edición; el resto sigue a
  «Necesita que elijas». Antes de activarlo, medir con las series reales cuántos «seguros» son de
  otra edición.
No recomiendo abrir el automático a todos los hallazgos del foro sin esa medida: un tema puede
reunir reediciones y numeraciones antiguas. La evidencia de la Pi dice que el archivo #17 sí es
inequívoco, no que todos lo sean.

### H-02 — Los alias no participan en la búsqueda (Alta)

**Qué pasa.** `_build_query` usa `series.title` (`orchestrator.py:951-985`); `_candidatos_del_foro`
usa `objetivo.titulo` (`:1069-1080`); `buscar_numeros` usa `serie.title` (`quiero.py:421-431`). El
alias solo se pasa para `_relevantes`/`_candidato_es_del_numero`. `LocalAlias` está en la base y
`AliasImportado` no tiene consumidor en el matcher. Comic Vine tiene `aliases`; ZascArr no los pide
(`comic_vine.py` no los incluye en `field_list`). Mylar3 sí los lee
([`mylar/cv.py:38`](https://github.com/mylar3/mylar3/blob/cdc94a4/mylar/cv.py#L38)); Kapowarr usa
`alt_title` en las consultas y en el RSS.

**Evidencia.** Pi: 0 alias activos. Prowlarr `X-Men` devolvió 123 resultados, ninguno con
«Patrulla»; `La Patrulla-X` devolvió 14, todos con «Patrulla». El filtro habría aceptado un release
español si el alias estuviera activo y la fuente lo hubiera devuelto; la fuente no lo devuelve porque
nunca se le pregunta por el alias.

**Impacto.** Es la fricción más probable para el público del proyecto: títulos de catálogo en
inglés y descargas en español. El «arranque en frío» que reconoce `_candidato_es_del_numero` no se
resuelve importando un archivo: aunque se aprenda el alias, la consulta sigue siendo la canónica.
Aprender el alias solo sirve para aceptar lo que ya llegó por casualidad.

**Propuesta.** (1) Consultar por cada alias activo, no solo por el título; compartir la respuesta
por serie y ciclo, y limitar el número de alias para no multiplicar peticiones. (2) Importar los
alias de Comic Vine como propuestas (no activos de golpe, para respetar el consentimiento de
`MIT-M7-US03`); mostrarlos en la ficha o en un panel de nombres. (3) Mover el juicio de identidad a
una función común que use título, alias y volumen. (4) Añadir prueba de que un alias activo cambia
la consulta de Prowlarr y del foro, no solo el filtro. No es necesario inventar aliases: la fuente
ya los tiene.

### H-03 — «Lo que hay ahora y lo que salga» no existe si el total no es fiable (Alta)

**Qué pasa.** `Pregunta.opciones` (`quiero.py:92-98`) solo ofrece `TODOS` si `total` es fiable; si
no, empieza por `ENCONTRADOS`. `ENCONTRADOS` no activa `follow_new_issues`; `NUEVOS` no busca lo
publicado. `TODOS` exige una lista o total en `services/series.py:708-729`, y `UNIDAD_DE_GRAPA`
solo admite Comic Vine (`series.py:481`).

**Evidencia.** Pi: 228 de 291 series sin total; 0 no-Comic Vine con total; 132 manuales. La
petición original («los ya publicados y los que se vayan a publicar») coincide exactamente con la
fila que falta para todas esas series. Para las que tienen total, «Todos» funciona (caso «Absolute
Batman», total 25, 9 deseos 17–25).

**Impacto.** El gesto de Sonarr («monitor all») no se puede ofrecer; el coleccionista tiene que
hacer dos peticiones y entender que una es una foto y la otra un futuro. Si la serie viene de AniList (que cuenta capítulos),
no hay «Todos»; en Tebeosfera/GCD el total no se considera unidad de grapa.

**Propuesta.**
- Añadir una opción **«Lo que haya ahora y lo que salga»**: hacer la búsqueda de títulos, dejar que
  la persona marque los números que quiere, y activar `follow_new_issues` en el mismo gesto. No
  necesita un total.
- Para Comic Vine, conservar «Todos (N) y los que salgan».
- Discutir si Tebeosfera/GCD pueden ofrecer «Todos» cuando la persona acepta un total no acreditado,
  o si el producto prefiere mantener el fallo cerrado. Recomiendo medir primero: la alternativa
  «los encontrados + seguimiento» cubre el caso sin inventar un total.
- En «Los que haya ahora», conservar los candidatos y no volver a buscarlos; ver H-01/H-04.

### H-04 — El seguimiento descarta el lanzamiento y no es un RSS (Alta)

**Qué pasa.** `seguimiento.crear_deseos` (`:283`) guarda solo `(series_id, numero, origen)`; no
guarda `SearchResult`, URL, título del release ni fuente. El ciclo vuelve a buscar. El seguimiento
consulta Prowlarr serie a serie y el foro por listados, con cupos; no usa un feed global ni el blog.

**Evidencia.** En la Pi, la serie «Absolute Batman» tiene 9 deseos de política y 4 series seguidas;
0 alias. El foro encontró el #17, que es uno de los deseos. Ese hallazgo no se convierte en descarga:
el seguimiento no lo entrega y el ciclo, por H-01, no lo envía solo. En el foro,
los temas se marcan vistos completos y los hallazgos se recortan a 10
(`seguimiento.py:444-445` y `:608`); lo que sobra no vuelve a leerse. `casar_fichero` rechaza
anuales/especiales/tomos (`:99-104`).

**Impacto.** El «seguimiento» detecta menos de lo que parece, gasta peticiones por serie y puede
perder lanzamientos sin decir nada. Comparado con Sonarr/Kapowarr: ellos reciben un feed de
lanzamientos recientes y lo cruzan contra todas las series; el release encontrado se entrega al
decididor, no se tira. Kapowarr además guarda una ventana de 2 días para no perder lo que pasó
mientras estaba caído.

**Propuesta.**
- **Propia de Sonarr/Kapowarr:** añadir una sincronización de novedades por indexador (RSS de
  Prowlarr; los 24 seleccionados de la Pi lo soportan) y por foro (el listado actual) más el blog/RSS
  del usuario. Cruza contra todas las series seguidas y conserva el `SearchResult`.
- **Entrega:** si el release es seguro, enviarlo (respetando el cerrojo, el aviso legal y los
  clientes); si no, crear el deseo con el candidato adjunto. No volver a buscar lo que ya se
  encontró.
- **Ventana:** guardar la última sincronización por fuente y solaparse (Kapowarr usa 2 días; Sonarr
  pagina hacia atrás). Sin ventana, un reinicio o una caída puede perder el lanzamiento.
- **Cupos:** no marcar un tema completo hasta procesar todos sus hallazgos; si hay cupo, dejar
  constancia por release y continuar en la pasada siguiente. Mostrar el cupo y la próxima pasada.
- **Anuales y especiales:** decidir si se siguen; hoy no. Al menos una serie `annual` debería
  poder seguir sus anuales; el modelo ya las separa.

### H-05 — El filtro de identidad acepta tomos y recopilatorios (Alta)

**Qué pasa.** `es_seguro` (`identidad_descarga.py:37-62`) usa `parse_comic_filename`:
- `T01`/`T02` se leen como número de issue (decisión de `naming.py:50` para el BD; no distingue
  tradición). Un `Absolute Batman T01 - ... [FR]` se acepta para #1.
- `One Piece 01 - Edición 3 en 1` no tiene `edition_kind`; `es_seguro` lo acepta. El seguimiento
  sí lo rechaza por `_RECOPILATORIO`, pero esa regla no está en la puerta de envío.
- `_motivo_de_apartado` no aplica `es_seguro`: volumen, subtítulo y obra única escapan de la
  clasificación. Una vista muestra como normal lo que el ciclo no enviará.

**Evidencia.** Tabla de §5.3; `Absolute Batman T01 - 2025 [CBR] [FR]` salió en la búsqueda en vivo
de Prowlarr; `One Piece 3-en-1` es un caso reproducido de reglas distintas. El parser de `T01` es
deliberado para Astérix, no un despiste; el problema es usarlo sin contexto de tradición.

**Impacto.** Se puede descargar un tomo francés o un recopilatorio como si fuera la grapa #1, y
`check_completions` cerraría el deseo #1. En el caso de un `3 en 1`, además, un solo archivo
cubriría tres números y el deseo de los otros dos seguiría abierto. La inconsistencia con el
seguimiento hace que una misma serie se comporte distinto según la puerta.

**Propuesta.** Una sola función de identidad, usada por `es_seguro`, `seguimiento`, `quiero` y el
motivo de apartado, con contexto de tradición/formato:
- para series americanas, `Tnn` es tomo/edición, no issue; para BD, el tomo puede ser el número;
- detectar `3 en 1`, `Integral`, `Omnibus`, `Tomo` y variantes ya conocidas;
- añadir un motivo de apartado para «volumen/subtítulo/edición dudosa» en vez de enseñarlo como
  normal;
- pruebas de regresión con los nombres que ya dieron falsos positivos, incluido el T01 real de
  Prowlarr.

### H-06 — Fallos de fuente y enlaces vacíos (Media)

**Qué pasa.** `use_ipb_search` captura errores y devuelve `[]` (`forum_scraper.py:677-690`);
`foro_fallo` no se usa para el motivo del ciclo; una búsqueda fallida se parece a «no hay nada».
`ProwlarrClient` devuelve candidatos con `download_url = ""` si no encuentra enlace; el ciclo no
los descarta antes de intentar el envío (`prowlarr.py:85-106`). El foro abre como mucho 10 temas
por búsqueda; el tope está reconocido en `BL-FORO1`.

**Evidencia.** Código; la prueba de fuentes en vivo no forzó error. En la Pi hay 37 deseos con
«No se encontró nada» y 6 con «otro nombre»; no se puede saber cuántos son fallos de fuente.

**Impacto.** El coleccionista recibe un motivo falso (o al menos incompleto) y no sabe si debe
reintentar, cambiar de fuente o esperar. Una URL vacía puede gastar un intento y dejar el deseo
«Ha fallado» por el cliente.

**Propuesta.** Devolver estado de la fuente y distinguir «sin resultados» de «login/red caída» en
el motivo (D9); no cachear como visto un tema que no se pudo leer; descartar candidatos sin enlace
utilizable antes de clasificarlos. Añadir pruebas de fallo del foro y de Prowlarr.

### H-07 — La biblioteca no ve un «todos» que no puede calcular (Media)

**Qué pasa.** `huecos_de_serie`/`razon_de_no_calculable` fallan cerrado si no hay total o si la
fuente no acredita la unidad. `Pregunta` no ofrece «Todos» en ese caso. `buscar_numeros` busca
solo por título y es una foto; no hay seguimiento de números publicados no listados.

**Evidencia.** §5.4. 228 series sin total; 0 no-CV con total. «Los que haya ahora» no persiste un
plan de búsqueda de los antiguos; si un número aparece más tarde en una fuente, no se busca salvo
que se vuelva a pedir o que entre por seguimiento.

**Impacto.** Para la mayor parte de la biblioteca, «completar» no es una opción de la ficha; la
persona pide números sueltos o acepta una foto. Es una limitación de producto más que un bug, pero
choca de frente con la petición original.

**Propuesta.** Ver H-03; además, evaluar una lista de números desde Tebeosfera/GCD o desde la
propia fuente de descarga, y/o un modo «buscar todos los que haya» que se pueda repetir con una
cadencia visible. No recomiendo inventar un total: el fallo cerrado es correcto mientras no haya
lista.

### H-08 — Capacidad y cadencia sin presupuesto ni visibilidad (Media)

**Qué pasa.** §5.6. Cada búsqueda de Prowlarr consulta 24 indexadores; 2 deseos de política/hora y 2
manuales/ciclo; seguimiento de 10 series/cada 45 min; foro a 25 s por búsqueda. Nada de eso está
medido como peticiones; el tope por hora cuenta deseos. No hay fecha del próximo intento.

**Impacto.** Riesgo de saturar indexadores/foro y de que la Pi comparta mal el presupuesto; y una
espera larga (27 h para 54 números) sin que el coleccionista sepa cuándo.

**Propuesta.** Medir una pasada y una búsqueda reales; añadir un presupuesto de peticiones por
fuente/hora (no solo de deseos); aplicar la cadencia decreciente de §9.4; mostrar «próximo
intento», «última pasada» y el cupo. Separar el trabajo de novedades (RSS) del de backlog; no subir
el tope de política antes de medir.

### H-09 — Estados que no cuentan la verdad (Baja/Media)

- **Novedades ignora el seguimiento** y la política efectiva (`novedades.py:220-223`).
- **La colección que veta no veta el seguimiento** (`seguimiento.py` no consulta
  `CollectionAutoSearch`), aunque la UI dice «veta la búsqueda automática».
- **La ficha mantiene «Números que aún no han salido» deshabilitado** con un motivo obsoleto.
- **«Solo los que salgan» no desactiva una política previa**; el texto no lo advierte.
- **Deseados no distingue el origen seguimiento** ni avisa en la app; el único aviso es el webhook.
- **Un pack de 1–12 no cierra los deseos de 1–12**; es el lote 6 del benchmark «Lo quiero».
- **«Te faltan» no es accionable** (lote 2 del benchmark «Lo quiero»); la ficha no tiene «Lo quiero».

**Propuesta.** Pequeños arreglos de coherencia y texto; el listado de acciones de «Te faltan»,
«Novedades» y «Deseados» puede ir en una historia propia. La colección debería vetar también las
cargas de seguimiento o el texto debe decir que solo veta «completar».

### H-10 — Decisiones de modelo que faltan (Media)

- **Manga por tomos:** el número de catálogo es el capítulo; el tomo es un `IssueFormat`. No hay un
  alcance «todos los tomos / los tomos que salgan». `es_seguro` rechaza los tomos y el seguimiento
  también. Los coleccionistas de manga no pueden automatizar la serie por volúmenes.
- **Anuales/especiales:** están modelados como series aparte (`SeriesKind.ANNUAL/SPECIAL`), pero el
  seguimiento no los detectaba y «Todos» no los incluye. El PO decidió admitir los anuales: el
  lote 1 los acepta cuando la serie es `annual` y el lote 6 los sigue. En la Pi hay 23 anuales.
- **Packs:** el producto puede ofrecer «poner el pack e importar lo que cubra»; hoy no. Sonarr
  (season packs) y Kapowarr (`choose_downloads`) los tratan como algo de primera clase.
- **Volumen en el título:** «Batman Vol. 1» sigue descartando `Batman 012` antes de mirar el número
  (límite conocido de `BL-FORO1`/`BL-QUIERO1`). El volumen está en el modelo; la consulta y la
  relevancia no lo neutralizan.

**Propuesta.** Con las decisiones del PO, los anuales entran en los lotes 1 y 6; el manga y los
packs quedan fuera de las siete filas y necesitan historia propia, y el volumen en el título sigue
siendo deuda. Recomiendo especificar el manga y los packs por separado; no mezclarlos con alias ni
RSS. Cada uno necesita especificación y pruebas propias.

## 7. Plan de implementación adoptado por el PO (2026-12-28)

El PO revisó esta auditoría y fijó este orden. Sustituye a la propuesta anterior de §7, que
permanece en el commit `aa11eeba`. La prioridad de la tabla no autoriza a paralelizar: se mantiene
el WIP del proyecto.

| Lote | Historia | Prioridad | Hallazgos que resuelve | Prueba de aceptación |
|---|---|---|---|---|
| **1** | **Unificar la identificación y corregir falsos positivos** | **P0** | H-05 | **Implementado en `feat/bl-ident1`**; especificación [BL-IDENT1](especificacion-BL-IDENT1.md). `Absolute Batman T01` no se acepta en una serie americana; `Vision` (2016) no se envía como grapa; «Buscar ahora», seguimiento y ciclo dicen lo mismo |
| **2** | **Buscar por alias activos e importar propuestas de Comic Vine** | **P0** | H-02 | **Implementado en `feat/bl-alias1`** (pendiente de revisión y despliegue); especificación [BL-ALIAS1](especificacion-BL-ALIAS1.md), D1–D6 aprobadas. Un alias aprobado cambia la consulta de Prowlarr y del foro; `X-Men` encuentra `La Patrulla-X`; una propuesta no se usa hasta aprobarla |
| **3** | **Conservar los candidatos encontrados y permitir enviarlos con un clic** | **P0** | H-01, H-04 | **Implementado en `feat/bl-cand1`** (pendiente de revisión y despliegue); especificación [BL-CAND1](especificacion-BL-CAND1.md), D1–D6. `Absolute Batman #17` conserva el archivo del foro; no hay segunda búsqueda; se envía con un clic |
| **4** | **Automatizar los resultados inequívocos del foro** | **P0** | H-01 | **Implementado en `feat/bl-foro2`** (pendiente de revisión y despliegue); especificación [BL-FORO2](especificacion-BL-FORO2.md) y [medición](medicion-foro-auto-2026-12-29.md). `Absolute Batman #17` completa el recorrido automático; lo dudoso sigue en «Necesita que elijas» |
| **5** | **«Lo que haya ahora y lo que salga»** | **P1** | H-03, H-07 | **Implementado en `feat/bl-quiero3`** (pendiente de revisión y despliegue); especificación [BL-QUIERO3](especificacion-BL-QUIERO3.md). Una serie sin total fiable pide los encontrados y activa el seguimiento en el mismo gesto; no se inventa un total |
| **6** | **Sincronización RSS por indexador, foro y blog** | **P1** | H-04, H-08 | **Implementado en `feat/bl-rss1`** (pendiente de revisión y despliegue); especificación [BL-RSS1](especificacion-BL-RSS1.md) y [medición](medicion-rss-2026-12-29.md). Los 24 indexadores seleccionados soportan RSS; se mide el coste antes de activarlo; el release encontrado se conserva y la ventana evita perder lo que pasó durante una caída |
| **7** | **Cadencia inteligente y estados visibles** | **P2** | H-08, H-09 | **Implementado en `feat/bl-cad1`** (pendiente de revisión y despliegue); especificación [BL-CAD1](especificacion-BL-CAD1.md). 6 h, diaria y semanal según antigüedad; próximo intento, cupo y última pasada visibles; el veto de una colección alcanza al seguimiento |

### 7.1. Decisiones que quedan fuera de las siete filas

- **Paquetes.** El PO aprobó que un paquete pueda cubrir varios deseos con confirmación, pero esa
  historia no aparece en las siete filas. Propongo asignarle un lote propio, después del 4 o dentro
  del 5; «Visión (2016)» es su caso de aceptación. Hasta entonces, un pack sigue sin enviarse solo.
- **Manga.** «Especificar el manga por separado» no cabe en el lote 1; el lote 1 solo deja de
  confundir un tomo con una grapa. La unidad tomo y el alcance «todos los tomos / los que salgan»
  necesitan su propia especificación.
- **Anuales.** El PO decidió admitirlos. El lote 1 los admite cuando la serie es `annual`; el lote 6
  los sigue. La prueba `test_un_anual_vale_para_la_serie_de_anuales` se conserva y se amplía al
  seguimiento.
- **Decisiones técnicas del lote 1.** Cómo se reconoce `Tnn` según tradición, qué grupo de «Otros
  resultados» recibe cada rechazo y si un archivo sin número se llama «sin número» o
  «recopilatorio» se cierran en [BL-IDENT1](especificacion-BL-IDENT1.md), con propuesta y opciones.

Solo el lote 1 tiene especificación redactada en esta entrega; los demás se redactarán a su turno.

## 8. Decisiones del PO (2026-12-28)

| Decisión | Recomendación aceptada | Dónde se ejecuta |
|---|---|---|
| **Foro** | Automatizar después de corregir la identificación y medir los resultados | Lotes 1 y 4 |
| **Alias** | Importarlos como propuestas y consultar los aprobados | Lote 2 |
| **Ahora + salga** | Sí, incluso sin total conocido | Lote 5 |
| **RSS** | Sí, midiendo previamente el coste | Lote 6 |
| **Cadencia** | 6 horas, diaria y semanal según antigüedad | Lote 7 |
| **Manga y anuales** | Admitir anuales y especificar el manga por separado | Lotes 1 y 6; especificación aparte |
| **Paquetes** | Permitir que cubran varios deseos con confirmación | Decisión aceptada; falta asignar lote (ver §7.1) |
| **Veto de búsqueda** | Aplicarlo también al seguimiento | Lote 7 |

### 8.1. Pruebas de recorrido acordadas

- **Absolute Batman #17:** prueba del recorrido automático completo. En el lote 1 se comprueba que
  la identificación acepta el archivo del foro; en el lote 3, que el candidato se conserva y se
  envía con un clic; en el lote 4, que el mismo caso se resuelve sin intervención. Los tres lotes
  usan el mismo número y no se dan por buenos con mocks que no incluyan el foro.
- **Visión (2016):** prueba del tratamiento de recopilatorios. Un archivo sin número que contiene
  la obra entera no se convierte en la grapa #1 ni cierra los deseos 1–12; el lote 1 lo clasifica y
  lo deja fuera del envío automático, y la historia de paquetes decidirá cómo ofrecerlo cubriendo
  varios deseos con confirmación.

El objetivo de producto que el PO mantiene es: **el coleccionista pulsa «Lo quiero» y puede
olvidarse de gestionar las descargas**. Los límites de §9 siguen siendo lo que no
se ha ejecutado en vivo.

## 9. NOT RUN / lo que falta por comprobar en vivo

- **Ciclo completo tras el despliegue de `BL-FORO1`.** No se ha esperado a que #17 (y los demás)
  cambie de estado; se ha comprobado el código y las fuentes. Hay que ver en la Pi si el deseo #17
  pasa a «Necesita que elijas» y si la estimación del `last_error` cambia.
- **Envío real desde el foro y desde el RSS propuesto.** No se ha enviado nada a Transmission ni a
  aMule; no se ha medido si el archivo #17 llega, se importa y cierra el deseo. `BL-INT9` debería
  crear el número; falta verlo con este caso.
- **Pérdida por cupo del seguimiento.** Se deduce del código (`seguimiento.py:444-445`, `:608`); no
  se ha reproducido con un tema de más de 10 archivos ni con dos temas que superen el cupo.
- **Prowlarr: número frente a título.** El caso #17 devolvió 0 con número y 0 de #17 con título;
  no se ha aislado si los indexadores no tienen el número o si la consulta con número reduce
  resultados. Hay que repetir con una serie donde haya el número en ambos caminos.
- **Prowlarr y truncado/paginación.** La búsqueda devolvió 123 resultados para `X-Men`; no se ha
  medido si se pierde un resultado bueno por el corte de cada indexador ni si añadir `limit/offset`
  ayuda. La implementación de Kapowarr (paginación y planificador) sugiere que el corte es real.
- **Coste real por indexador.** Las cifras de §5.6 son cotas con los valores de configuración, no
  peticiones medidas. Prowlarr puede cachear o encolar; no se ha mirado su cola.
- **Falsos positivos a escala.** Solo se ha visto un `T01` real. No se ha medido cuántos archivos
  de la biblioteca/foro pasarían `es_seguro` siendo de otra edición.
- **Anuales, especiales y manga.** No hay datos en vivo de seguimiento de anuales ni de tomos; los
  23 anuales de la Pi no se siguen. La propuesta de tomos es de producto, no está implementada.
- **Volumen en el título.** No se ha medido cuántas series de la Pi tienen «Vol.» en el título ni
  cuántos deseos descarta; es deuda conocida.
- **Alias de Comic Vine.** Se ha comprobado que el cliente no pide el campo; no se ha medido
  cuántos alias tendrían las 141 series de CV ni su calidad.
- **UI:** no se ha probado en navegador real esta ronda; los cambios propuestos son de
  comportamiento y estados.

## Anexo — Comandos y comprobaciones reproducibles

Pruebas (en el worktree, con el Python del proyecto):

```bash
PYTHONPATH=src python -m pytest -q \
  tests/test_ciclo_deseados.py tests/test_foro_consulta_por_serie.py \
  tests/test_quiero.py tests/test_seguimiento_*.py tests/test_orchestrator.py \
  tests/test_prowlarr_indexers.py

PYTHONPATH=src python -m pytest -q \
  tests/test_web_wishlist.py tests/test_web_serie_seguimiento.py \
  tests/test_web_ajustes_foro_probar.py tests/test_blog_feed.py \
  tests/test_apartados.py

TEST_DATABASE_URL=postgresql+asyncpg://…/zascarr_test \
  PYTHONPATH=src python -m pytest -q \
  tests/test_quiero_pg.py tests/test_ciclo_deseados_pg.py
```

En la Pi, sin escribir en la base y sin enviar descargas:

- búsqueda directa con `ProwlarrClient` y `ForumScraper` para las cuatro consultas de §5.2;
- lectura de `Series`, `Wishlist`, `LocalAlias`, `Collection`, `SeguimientoVisto` y de las
  propiedades de los indexadores de Prowlarr;
- `seguimiento.pass_done` de hoy: 10 temas, 0 hallazgos.

Las cifras de la Pi son una foto de 2026-12-28 por la tarde. No se han incluido títulos privados
fuera de los casos públicos citados; no se ha copiado ninguna credencial ni URL de descarga.
