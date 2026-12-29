# Especificación — BL-CAD1: cadencia por antigüedad, estado visible y veto al seguimiento

> **Estado:** aprobada por el encargo directo del PO de avanzar con el lote 7 (2026-12-29);
> implementada en la rama `feat/bl-cad1`, pendiente de revisión, fusión y despliegue.
> **Alcance:** lote 7 del [plan de búsquedas](auditoria-busquedas-2026-12-28.md), H-08 y la parte
> de H-09 del veto de colección. No incluye RSS (lote 6), «ahora y salga» (lote 5), packs, manga
> ni una pantalla nueva de cupo.
> **Base:** `feat/bl-rss1`, apilada mientras no se fusione.

## 0. Problema y referencia

La auditoría midió que, con 82 deseos a mano y 30 días simulados, solo se buscaron 12: el
turno de 6 h vuelve a poner delante a los mismos y los demás esperan indefinidamente. Repetir
cada 6 h para siempre no es una necesidad: el benchmark «Lo quiero» (§9.4) propone **6 h los dos
primeros días, diario hasta dos semanas y semanal después**, sin abandonar el deseo. Además,
el coleccionista no ve cuándo le toca a un deseo, cuánto cupo queda en la hora ni cuándo fue la
última pasada. Y una colección con «No buscar automáticamente» veta la política, pero el
seguimiento seguía cargando sus series.

## 1. Decisiones

- **D1 — La cadencia depende de la antigüedad del deseo.** Desde `Wishlist.added_at`:
  - menos de **2 días**: cada **6 h** (el `orchestrator_retry_cooldown_hours` actual);
  - entre **2 y 14 días**: una vez al **día**;
  - **14 días o más**: una vez por **semana**.
  Un deseo nunca buscado entra en el primer turno; un fallo de ENVÍO conserva su backoff propio
  (`next_retry_at`), como hasta ahora. No se abandona ni se borra nada.
- **D2 — La lista lo dice.** Deseados muestra en cada fila accionable «Próximo intento» y, arriba,
  «Última pasada», «Próximo intento» global y el cupo de política de la hora. El «próximo
  intento» se calcula con la misma regla que el turno: `next_retry_at` si existe, si no la última
  búsqueda más la cadencia. «Última pasada» es el paso más reciente del orquestador en este
  proceso; si el proceso acaba de arrancar, se usa la última búsqueda guardada. No se añade una
  tabla ni una migración.
- **D3 — El cupo es el de política.** Se muestra `politica_busquedas_por_hora` y cuántas se han
  usado en la última hora, con los mismos datos que ya guarda `Wishlist.last_searched_at`. No se
  cambia el tope ni el lote manual.
- **D4 — El veto alcanza al seguimiento.** `cargar_series_seguidas` excluye las series que
  pertenecen a una colección con `CollectionAutoSearch.EXCLUIR`. El flag `follow_new_issues` no se
  borra: si se quita el veto, la serie vuelve a seguirse. Las fuentes no consultan esas series.
- **D5 — Sin cambio de identidad, fuentes ni datos.** No se toca `follow_new_issues_since`, la
  política, el total, RSS, la UI de seguimiento ni los deseos ya creados. Sin dependencias.

## 2. Contrato

### R1 — Turno por antigüedad

- `_elegibles` aplica el corte de 6 h, 24 h o 7 días según `added_at`; `next_retry_at` vencido
  sigue teniendo prioridad cuando existe (mismo comportamiento T-62).
- Un deseo nuevo y nunca buscado no espera por la cadencia.
- La función pura `intervalo_de_cadencia` y `proximo_intento` viven en `services/cadencia.py` y
  son la única definición de los tramos; el SQL usa los mismos días.

### R2 — Visible en Deseados

- Cada fila accionable muestra «Próximo intento: …» (o «ahora»).
- El resumen de la página muestra:
  - «Última pasada: …» (hora local; «sin dato» si no hay ninguna);
  - «Próximo intento: …» con el menor de los deseos en espera;
  - «Cupo de política: N por hora (X usadas en la última hora)» o «desactivado» si N es 0.
- Los textos no usan códigos internos ni “next_retry_at”; no hay un botón nuevo.

### R3 — Veto de colección

- Una serie miembro de una colección `EXCLUIR` no se devuelve en `cargar_series_seguidas`; el
  seguimiento no consulta fuentes para ella ni crea deseos.
- Quitar el veto la devuelve en la siguiente pasada, con su `follow_new_issues_since` intacto.

## 3. Pruebas

- `tests/test_cadencia.py`: intervalos por antigüedad, próximo intento con backoff y sin
  búsqueda previa; estado no accionable.
- `tests/test_ciclo_deseados_pg.py`: un deseo de 3 días espera 24 h y uno de 20 días espera 7
  días; a los 2 días cambia el tramo.
- `tests/test_web_wishlist.py`: el resumen y la fila muestran última pasada, próximo intento y
  cupo.
- `tests/test_colecciones_pg.py`: la vista de seguimiento excluye la serie vetada.
- Regresión de ciclo, QUIERO, RSS, foro y candidatos.

## 4. Implementación y verificación

- Rama `feat/bl-cad1`, apilada sobre `feat/bl-rss1`: `1440dd42` especificación, `dd9fc945`
  implementación.
- `services/cadencia.py` define los tramos (6 h / 24 h / 7 días) y el próximo intento; el SQL de
  `_elegibles` usa los mismos días. Deseados muestra la última pasada, el próximo intento global
  y de cada fila, y el cupo de política con las usadas en la última hora.
- `cargar_series_seguidas` excluye las series de colecciones `EXCLUIR`; el flag de seguimiento no
  se borra.
- Verificación: **706** pruebas unitarias dirigidas, **38** de ciclo con Postgres, **72** de
  QUIERO con Postgres y **17** de colecciones con Postgres, en verde. Incluye los tramos de
  cadencia, el próximo intento con backoff, la vista del resumen/cupo y el veto al seguimiento.
- **Desplegado** en la Pi el 2026-12-29 (`main@b3910f3`); no se ha comprobado el resumen en navegador
  ni una cadencia real de días. «Última pasada» es el paso más reciente del orquestador en este
  proceso; tras un arranque se usa la última búsqueda guardada, sin tabla nueva. No se añade una
  pantalla ni un botón.

## 5. Cierre

Sin migración. La Pi no se despliega; tras desplegar se comprobará en Deseados que un deseo
antiguo dice «próximo intento» semanal, que el resumen no miente y que una serie de una colección
vetada no aparece en la pasada del seguimiento.
