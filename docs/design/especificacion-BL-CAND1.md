# Especificación — BL-CAND1: conservar candidatos y enviarlos con un clic

> **Estado:** aprobada por el encargo directo del PO de implementar el lote 3 (2026-12-28);
> implementada en la rama `feat/bl-cand1`, pendiente de revisión, fusión y despliegue.
> **Alcance:** lote 3 del [plan de búsquedas](auditoria-busquedas-2026-12-28.md), H-01 y la parte
> de H-04 que conserva lo hallado. No incluye automatizar el foro (lote 4), RSS/ventana (lote 6),
> «ahora y salga» (lote 5), paquetes ni manga.
> **Base:** `feat/bl-alias1` (lotes 1 y 2), apilada mientras no se fusione.

## 0. Resumen

El ciclo ya encuentra el `Absolute Batman 17 [HenryKabuto CRG].cbz` del foro, pero al no poder
enviarlo solo lo descarta al terminar la pasada: el deseo queda en «Necesita que elijas» y la
persona tiene que pulsar «Buscar ahora» (una segunda búsqueda) para volver a encontrarlo. El
seguimiento hace lo mismo: detecta el release y crea el deseo sin el candidato.

Este lote guarda los candidatos **seguros** que encontró una búsqueda o el seguimiento. El deseo
los enseña con un botón «Enviar este»: un clic, sin volver a consultar Prowlarr ni el foro. Mientras
hay candidatos guardados, el ciclo automático no vuelve a buscar ese deseo; una búsqueda manual
(`Buscar ahora`) o «Reintentar» lo refresca. El envío automático de los hallazgos del foro sigue
siendo el lote 4: aquí se conserva y se envía **solo si la persona pulsa**.

## 1. Evidencia

- Auditoría H-01/H-04 y plan del PO: `Absolute Batman #17` está en el foro y el deseo en la cola;
  `_hallados_por_serie` y `_process_item` impiden el envío, y `Seguimiento.crear_deseos` guarda solo
  `(series_id, numero)`.
- Pi (2026-12-28): la serie `Absolute Batman` tiene deseos #17–#25; el #17 no está en Prowlarr y el
  foro devuelve 1–17. El archivo #17 pasa `es_seguro` y `casar_fichero` (BL-IDENT1).
- La fila de Deseados solo pinta un contenedor vacío de candidatos; el botón «Buscar ahora» es la
  única forma de traerlos. `_elegibles` no conoce ningún candidato guardado.

## 2. Decisiones aprobadas

- **D1 — Dónde se guardan.** En `wishlist.candidates`, JSONB (lista). Es una propiedad del deseo,
  no una decisión editorial; no hace falta una tabla nueva. Migración aditiva 0056.
- **D2 — Qué se guarda.** Solo candidatos **seguros**: pasan identidad, número, tamaño y backend
  activo. No se guardan los «Otros resultados» dudosos. Se guardan como máximo **5**, en el orden
  del ranking. El enlace de Prowlarr se guarda sin su clave (marcador) y se reconstruye al leerlo.
- **D3 — Cuándo.** Una búsqueda completa que encuentra candidatos **sustituye** la lista. Si una
  búsqueda termina sin candidatos, o el foro pide esperar / la fuente falla, la lista anterior se
  conserva: «conservar» pesa más que «limpiar». `Reintentar`/«Volver a buscar» la vacía porque es
  una búsqueda explícita.
- **D4 — Seguimiento.** El seguimiento conserva el `SearchResult` que encontró (Prowlarr) o lo
  construye desde el enlace del foro. El deseo nuevo nace con ese candidato. No se vuelve a buscar.
- **D5 — Sin segunda búsqueda.** `_elegibles` excluye los deseos con candidatos guardados. El
  «Buscar ahora» manual sigue disponible y reemplaza la lista si encuentra algo.
- **D6 — Un clic.** Los candidatos guardados se pintan en la fila con «Enviar este»; un solo clic
  envía. El panel de «Buscar ahora» conserva su confirmación visible de siempre. No se activa
  ningún envío automático nuevo.

## 3. Contrato

### R1 — Guardar candidatos de búsqueda

- Al terminar una búsqueda con candidatos seguros, `Orchestrator._search_and_rank` los serializa en
  `item.candidates`, sin tocar la identidad de `BL-IDENT1` ni los apartados de `BL-QUIERO2`.
- Si la búsqueda no llega a terminar (espera del foro, fallo de fuente, sin fuentes), no se toca la
  lista. Si no encuentra candidatos, se conserva la lista anterior.
- La lista se limita a 5; los duplicados se evitan por url + título.

### R2 — No volver a buscar lo que ya está encontrado

- `_elegibles` no devuelve deseos con `candidates` no vacío. El ciclo automático no consulta
  Prowlarr ni el foro para ellos.
- `WishlistService.retry` (Reintentar / Volver a buscar) vacía `candidates`; el siguiente ciclo
  vuelve a buscar.
- `preview_candidates` no cambia: es la búsqueda manual explícita.

### R3 — Seguimiento con candidato

- `Hallazgo` lleva el `SearchResult` cuando existe. `_procesar_prowlarr` lo entrega; `_procesar_foro`
  empareja cada nombre con su enlace y lo construye.
- `crear_deseos` incluye `candidates` en el `Wishlist` creado. El deseo no se busca por el solo
  camino del ciclo (R2) hasta que la persona envíe o reintente.

### R4 — Enviar con un clic

- La fila de Deseados lee `item.candidates`, reconstruye el `SearchResult` (y la clave de Prowlarr)
  y muestra título, origen, formato, tamaño y un botón **«Enviar este»**.
- El botón usa el mismo token firmado y la misma ruta que «Buscar ahora» (`enviar-candidato`); no se
  añade una ruta de envío ni se aceptan URLs del formulario. No lleva confirmación intermedia.
- Tras enviar, el estado y el candidato se actualizan como hasta ahora; no se consulta ninguna
  fuente.
- Los candidatos guardados no se muestran si el deseo ya no es accionable (`WANTED`/`FAILED`).

### R5 — Pantalla y seguridad

- La lista de candidatos guardados se identifica como «Encontrado(s)» y convive con «Buscar ahora».
- El JSONB no expone la clave de Prowlarr en la API: se guarda con marcador. El token de envío sigue
  siendo la única forma de pasar un candidato al servidor.
- No hay activación automática, ni envío, ni nueva ruta. No se toca `LEGAL.md` ni el aviso legal.

## 4. Fuera de este lote

- Enviar solo los hallazgos del foro (lote 4) o cualquier envío automático nuevo.
- RSS por indexador, ventana de sincronización, cupos del seguimiento (lote 6).
- «Lo que haya ahora y lo que salga» (lote 5).
- Packs, manga, anuales.
- Candidatos de los «Otros resultados» dudosos.

## 5. Pruebas

- Candidato seguro se guarda tras la búsqueda; el dudoso no; la lista se limita a 5.
- Con candidato guardado, `process_wishlist` no llama a Prowlarr ni al foro; `retry` lo vacía y
  vuelve a buscarse.
- `_procesar_foro` y `_procesar_prowlarr` entregan candidato; `crear_deseos` lo guarda.
- La fila de Deseados enseña el candidato y «Enviar este»; un POST con su token no busca otra vez.
- La API/serialización no contiene la clave de Prowlarr.
- Regresión: `BL-IDENT1`, `BL-ALIAS1`, `BL-QUIERO2`, ciclo, seguimiento y envío manual.

## 6. Implementación y verificación (2026-12-28)

- Rama `feat/bl-cand1`, apilada sobre `feat/bl-alias1`: especificación, pruebas en rojo,
  implementación y migración aditiva `0056`.
- `Wishlist.candidates` guarda hasta 5 `SearchResult` seguros; la clave de Prowlarr se sustituye
  por un marcador y se repone al leer. `_search_and_rank` conserva los candidatos al terminar una
  búsqueda; `_elegibles` no vuelve a buscar un deseo que ya los tiene; `retry` los vacía.
  `seguimiento.Hallazgo` lleva el `SearchResult` y `crear_deseos` lo guarda. La fila de Deseados
  muestra «Enviar este» y usa el mismo token y la misma ruta de envío de D10.
- Verificación: **677** pruebas unitarias dirigidas (incluye candidatos, identidad, alias,
  seguimiento, orquestador y web), **36** de ciclo con Postgres y **8** de alias con Postgres, en
  verde; **71** de QUIERO con Postgres. El caso `Absolute Batman #17` del foro queda guardado en el
  deseo y no se vuelve a buscar.
- **Desplegado** en la Pi el 2026-12-29 (`main@b3910f3`); no se ha enviado nada desde el nuevo botón ni
  se ha comprobado en navegador real. El foro no se automatiza: solo se conserva y se envía con el
  clic.

## 7. Cierre

Al terminar: pruebas unitarias y PG dirigidas en verde, `BL-CAND1` en el backlog y la auditoría;
la Pi sigue sin desplegar. La comprobación tras desplegar es el caso #17: un ciclo guarda el
archivo del foro, la fila lo enseña y un clic lo envía sin segunda búsqueda. No se activa nada más.
