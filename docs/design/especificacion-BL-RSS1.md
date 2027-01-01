# Especificación — BL-RSS1: sincronización RSS por indexador, foro y blog

> **Estado:** aprobada por el encargo directo del PO de avanzar con el lote 6 (2026-12-29);
> implementada en la rama `feat/bl-rss1`, pendiente de revisión, fusión y despliegue.
> **Alcance:** lote 6 del [plan de búsquedas](auditoria-busquedas-2026-12-28.md), H-04 y la parte
> de H-08 que mide y acota el coste. No incluye cadencia/estados visibles (lote 7), «ahora y
> salga» (lote 5), packs, manga ni cambios de identidad.
> **Base:** `feat/bl-quiero3`, apilada mientras no se fusione.

## 0. Problema y benchmark

Hoy el seguimiento de Prowlarr consulta **cada serie seguida** contra los 24 indexadores, y el
blog/RSS no entra. El foro ya produce candidatos, pero el deseo con candidato no los envía: el
ciclo lo deja fuera de `_elegibles`. La auditoría H-04 pide el patrón de Sonarr/Kapowarr: un feed
de novedades se cruza contra las series seguidas y el release se entrega; H-08 exige medir el
coste antes de activarlo.

El benchmark previo ([seguimiento](benchmark-seguimiento-series-2026-11-17.md)) ya fijó el
patrón Sonarr RSS Sync, la ventana de días y la rotación por cupo. Esta historia lo completa con
el feed de Prowlarr por indexador, el blog/RSS y la entrega por el ciclo existente.

## 1. Decisiones

- **D1 — Feed por indexador.** Prowlarr no ofrece un RSS agregado: se usa el endpoint Torznab de
  cada indexador (`/{id}/api?t=search`, sin `query`), que Prowlarr identifica como novedades. Los
  24 seleccionados declaran `supportsRss`; se medirá el coste (ver [medición](medicion-rss-2026-12-29.md)).
- **D2 — Rotación y coste.** El lote no consulta los 24 de golpe: `seguimiento_max_indexers_rss`
  (6 por defecto) rota por la última tentativa. La última sincronización **válida** por indexador
  fija la ventana de `seguimiento_rss_ventana_dias` (2) para no perder lo que pasó durante una
  caída; un fallo no avanza la ventana válida. Prowlarr se sustituye como adaptador del
  seguimiento; no se suman dos consultas.
- **D3 — El release se conserva.** El feed se cruza contra todas las series seguidas con
  `elegir_serie` (identidad de BL-IDENT1 y alias activos). El `SearchResult` viaja en
  `Hallazgo.candidate` y se guarda en `Wishlist.candidates` (BL-CAND1).
- **D4 — Entrega por el ciclo.** El ciclo deja de excluir los deseos con candidatos guardados.
  Antes de buscar, `_process_item` valida el candidato con `es_seguro` y lo envía con el mismo
  `send_manual_candidate` (backend activo, cerrojo y aviso legal de siempre). No consulta fuentes
  ni vuelve a buscar. Si no hay ningún candidato válido, los descarta y sigue el camino normal.
  Esto completa H-04 sin descargar dentro del job de seguimiento.
- **D5 — El foro y el blog.** El foro conserva su listado, la marca por tema y el candidato; no se
  reabren temas ya procesados. El blog/RSS configurado entra como tercera fuente: se lee su feed,
  se cruza contra las series seguidas y se guarda el `SearchResult` con la misma ventana y
  dedupe. El blog no se scrapea.
- **D6 — Sin inventar.** Sin fecha no se adivina novedad; sin identidad segura no se crea deseo.
  No se cambia la identidad, el total, la política ni la cadencia; no hay migración ni
  dependencias nuevas.

## 2. Contrato

### R1 — Prowlarr RSS

- `ProwlarrClient.recent(indexer_id)` lee el RSS Torznab y devuelve `SearchResult` con título,
  indexer, URL de descarga (enclosure/link/guid), tamaño, seeders, categoría y `pubDate`.
- `seguimiento` rota hasta `seguimiento_max_indexers_rss` indexadores seleccionados. Por indexador
  guarda una fila `SeguimientoVisto` con fuente `prowlarr-rss`, clave `indexer:<id>`: `visto_en`
  es la última tentativa (rotación) y `procesado_en` la última lectura correcta (ventana).
- Se acepta un release si tiene fecha, no queda por debajo de la ventana válida ni del
  `follow_new_issues_since` de la serie, casa con una sola serie seguida y no está ya visto
  (`SeguimientoVisto` fuente `prowlarr`, clave `release:<huella>`). El release se guarda como
  candidato y `prowlarr` no vuelve a consultar series.
- El cupo `seguimiento_max_deseos` sigue limitando la pasada; si se agota un feed, no se avanza su
  ventana válida para poder retomarlo. Un 429 no se registra como sincronización correcta.

### R2 — Blog/RSS

- Si `blog_feed_enabled` y hay URL, se leen las entradas con enlace directo con el conector
  existente (`blog_feed.buscar_en_feed`), se cruzan contra las series seguidas y se conserva el
  `SearchResult`.
- Ventana por host (`blog`/`feed:<host>`) y dedupe por release (`blog`/`release:<huella>`). Sin
  fecha no se adivina; sin enlace directo no hay candidato.
- El blog no se scrapea ni se añade a la búsqueda manual de este lote.

### R3 — Foro

- Se mantiene el adaptador actual: listado, temas nuevos/actualizados, frontera por serie,
  `Hallazgo` con candidato. No se marca un tema antes de leerlo; un fallo no lo marca.
- El lote no añade una ventana global al foro: su estado por tema y la frontera por serie ya
  evitan reabrir; la ventana nueva se aplica a los feeds con cursor (indexador y blog).

### R4 — Entrega

- El candidato guardado se envía en el ciclo existente, sin búsqueda: se valida con `es_seguro`,
  se respeta el backend activo y el estado del deseo, y se usa `send_manual_candidate`.
- Si el envío falla, el candidato sigue guardado y el deseo queda con su backoff; «Reintentar» lo
  descarta y permite una búsqueda. Si no hay candidato válido, el ciclo busca como siempre.
- «Buscar ahora» conserva su confirmación; esta entrega no cambia la UI de candidatos.

### R5 — Estado y textos

- La ficha de serie cuenta el blog/RSS como fuente de seguimiento y el texto deja de decir que
  solo mira foro y Prowlarr.
- No se añade una pantalla de coste, cupo o próxima pasada: queda para el lote 7.

## 3. Pruebas

- Parser RSS de Prowlarr y `recent` (URL, enclosure/link/guid, fecha y API key fuera de los logs).
- Rotación, cupo, ventana y 429 en `_procesar_prowlarr`.
- Blog: feed cruzado, ventana y dedupe.
- Candidato de seguimiento enviado por el ciclo sin Prowlarr; candidato inválido descartado.
- Regresión de identidad, alias, foro, candidates, QUIERO y ciclo.
- Medición de los 24 soportes y del coste documentada.

## 4. Implementación y verificación

- Rama `feat/bl-rss1`, apilada sobre `feat/bl-quiero3`: `f6e1d6a9` especificación y medición,
  `4bc127df` implementación.
- `ProwlarrClient.recent` lee el RSS Torznab por indexador. El seguimiento rota
  `seguimiento_max_indexers_rss` (6), conserva la ventana válida por indexador
  (`seguimiento_rss_ventana_dias`, 2) y guarda el release como candidato. El blog/RSS entra por
  `blog_feed.buscar_en_feed`; el foro conserva su adaptador.
- El ciclo deja de excluir los deseos con candidatos: `_process_item` valida el candidato guardado
  con `es_seguro` y lo envía con `send_manual_candidate` sin consultar fuentes. Si no es válido,
  lo descarta y busca como antes. La ficha de serie anuncia el blog/RSS como fuente.
- Verificación: **699** pruebas unitarias dirigidas, **36** de ciclo con Postgres y **72** de
  QUIERO con Postgres, en verde. Incluye parser RSS, `recent`, rotación/cupo/ventana/429,
  blog con ventana y dedupe, candidate enviado sin Prowlarr, y compose/`.env` de los dos ajustes
  nuevos.
- Medición (2026-12-29): 24/24 indexadores con `supportsRss`; 24 consultas a concurrencia 2:
  16,72 s, 4.395.548 bytes, 14 respuestas 200 (894 ítems) y 10 respuestas 429. Por eso la
  activación es de 6 feeds por pasada, no de 24.
- **Desplegado** en la Pi el 2026-12-29 (`main@b3910f3`); la primera pasada consultó 6 indexadores y 3 devolvieron HTTPStatusError; no se ha comprobado un hallazgo real, ni se ha
  probado un feed de blog real ni el navegador. El foro no gana ventana global en este lote: su
  marca por tema y la frontera por serie siguen siendo su mecanismo. No se añade pantalla de coste
  o próxima pasada (lote 7).

## 5. Cierre

Sin migración. La Pi no se despliega; tras desplegar se comprobará una pasada con 6 indexadores,
una caída simulada dentro de la ventana y un número nuevo enviado sin segunda búsqueda. El foro y
el blog se probarán con datos reales antes de dar la historia por cerrada.
