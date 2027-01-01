# Especificación — BL-COLA1: cola de búsquedas manuales por fuente

> **Estado:** pedido del PO (2026-12-29): «lanza tú las búsquedas» y «debería haber una gestión
> de colas en la que las peticiones a la fuente se encolen y liberen en función de la cortesía
> de fuente en particular». **Base:** `main` con `idioma-busquedas` y `BL-IDIOMA1`.
> **Alcance:** coordinar las búsquedas manuales y sus llamadas a fuentes. No cambia la
> búsqueda automática, la identidad, la cadencia, la cortesía de `utils/cortesia.py` ni los
> envíos.

## 0. Hallazgo

Lanzar 18 «Buscar ahora» a la vez abre 18 sesiones de base de datos y 18 búsquedas de cada
fuente. El limitador de cortesía espacia y encola las **peticiones HTTP** de una fuente, pero
no impide que las 18 operaciones de búsqueda se inicien a la vez. El resultado medido en la Pi:
39 avisos `forum_cortesia_sin_bloquear_prowlarr`, 5 resultados de Prowlarr descartados por
duplicados y errores de conexión a la base de datos mientras las peticiones esperaban. El
depósito de conexiones es de 7; las operaciones no deben tocarlo mientras esperan turno.

## 1. Decisiones

- **D1 — Cola de fuente.** Cada fuente lógica (`prowlarr`, `foro`, `blog`) tiene una cola
  FIFO en el proceso: una operación de búsqueda de esa fuente se ejecuta cuando termina la
  anterior. Fuentes distintas no se bloquean entre sí. La cola no sustituye a
  `CortesiaProceso`: la cortesía, los bloqueos por `Retry-After` y el espaciado HTTP siguen
  mandando; esta cola solo ordena las operaciones.
- **D2 — Cupo de búsquedas manuales.** Solo se atienden dos búsquedas manuales a la vez. Las
  demás esperan **antes de abrir una conexión de base de datos**; el trabajo de una búsqueda
  no retiene una conexión mientras hace cola. La puerta legal y la lectura del deseo también
  van después del cupo. Las búsquedas de la tanda cuentan como una operación manual. El cupo
  es por proceso (un worker).
- **D3 — Sin persistencia ni duplicación.** La cola vive en memoria, como la cortesía y el
  registro de tareas: si el proceso se reinicia, las peticiones en espera se pierden y el
  deseado sigue en su estado; no se crea una segunda búsqueda automática. No hay Redis, tabla
  ni dependencia nueva.
- **D4 — Lo que se ve.** El botón y su indicador actuales se conservan; el texto dice que las
  búsquedas se atienden por turno. No se promete una posición de cola ni que la espera sea de
  dos minutos. «Dejar de esperar» mantiene su comportamiento actual.
- **D5 — El ciclo no cambia.** El ciclo automático conserva su `cerrojo_de_busqueda`; las
  llamadas a fuentes que hace también pasan por la cola de fuente. No se toca la cadencia ni
  la elegibilidad.

## 2. Contrato

- `services/cola_busqueda.py` ofrece una cola FIFO por fuente y un cupo de dos búsquedas
  manuales, ambos por bucle de eventos.
- `Orchestrator.consultar_fuentes` toma la cola de `prowlarr` para sus variantes, la de
  `foro` para el callback/modo del foro y la de `blog` para el feed. La de Prowlarr y la del
  foro pueden avanzar en paralelo.
- `POST /ui/wishlist/{item_id}/buscar-ahora` y `POST /ui/wishlist/buscar-lote` esperan el
  cupo manual antes de `db.get` y de cualquier consulta. Con la espera no se abre conexión de
  base de datos.
- El texto del indicador no afirma que la búsqueda tarde como máximo dos minutos; dice que
  se atienden por turno.
- Un fallo o abandono de una búsqueda libera su turno; una cancelación del cliente no
  promete cancelar el trabajo que ya corre (comportamiento existente).

## 3. Pruebas

- `test_cola_fuente_serializa_la_misma_fuente`: tres operaciones de la misma fuente nunca
  están activas a la vez; se completan todas.
- `test_cola_fuente_no_bloquea_fuentes_distintas`: una operación de `foro` y otra de
  `prowlarr` pueden estar activas a la vez.
- `test_cupo_manual_atiende_solo_dos_a_la_vez`: tres búsquedas manuales; máximo dos activas.
- `test_consultar_fuentes_usa_las_colas_de_fuente`: dos consultas concurrentes no solapan sus
  llamadas a Prowlarr y las completan.
- `test_buscar_ahora_no_toca_la_bd_mientras_espera_turno`: con el cupo lleno, la puerta legal
  no se consulta hasta que llega el turno.
- Regresión de `preview_candidates`, `buscar-ahora`, `buscar-lote` y de la cortesía.

## 4. Cierre

Sin migración. Si el proceso de la Pi tiene un solo worker, la cola es la misma para todas
las peticiones. La espera no garantiza que la fuente tenga el tebeo: solo evita que ZascArr
la consulte de forma desordenada o simultánea.
