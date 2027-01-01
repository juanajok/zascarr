# Especificación — BL-QUIERO3: «Lo que haya ahora y lo que salga»

> **Estado:** aprobada por el encargo directo del PO de seguir con el lote 5 (2026-12-29);
> implementada en la rama `feat/bl-quiero3`, pendiente de revisión, fusión y despliegue.
> **Alcance:** lote 5 del [plan de búsquedas](auditoria-busquedas-2026-12-28.md), H-03 y la
> parte de H-07 que cubre la petición actual. No incluye RSS (lote 6), cadencia/veto (lote 7),
> packs ni manga. **Base:** `feat/bl-foro2`, apilada mientras no se fusione.

## 0. Problema y referencia

En la Pi, 228 de 291 series no tienen un total fiable. Para ellas «Lo quiero» no ofrece «Todos»
y empieza por «Los que haya ahora», que **no activa** el seguimiento; «Solo los que salgan» no
pide lo ya publicado. La petición original —los publicados y los que saldrán— exige dos gestos
que la persona tiene que entender por separado.

Sonarr/Radarr resuelven esto con «monitor all»: no hace falta una lista completa para seguir una
serie. La auditoría ya recogió esa referencia y el PO eligió la versión sin inventar un total.
Este lote añade la opción que falta; no cambia la identidad, los candidatos ni el seguimiento.

## 1. Decisiones

- **D1 — Solo cuando no hay total fiable.** Si `Pregunta.total` existe, se conserva
  «Todos (N) y los que salgan» y no se añade una segunda opción equivalente. Si no existe, la
  primera opción (la marcada por defecto) pasa a ser **«Lo que haya ahora y lo que salga»**;
  «Los que haya ahora» se conserva para quien solo quiere la foto de hoy.
- **D2 — El seguimiento se activa al confirmar los números, no al abrir la pregunta.** Elegir la
  opción solo lanza la búsqueda de títulos. La persona marca los números que quiere y, en ese
  mismo envío, se crean los deseos y se enciende `follow_new_issues`. Si cancela o no marca
  ninguno, no se enciende. Si la serie ya seguía, no se mueve `follow_new_issues_since`.
- **D3 — Sin total inventado.** La opción no rellena `total_issues`, no cambia
  `wishlist_policy`, no crea una búsqueda masiva ni una cadencia nueva. Los números que no
  estén publicados ahora solo entran por el seguimiento existente.
- **D4 — Sin duplicar reglas.** Se reutiliza `_seguir(serie)` y el mismo camino de crear deseos
  de «Los que haya ahora». El seguimiento de la serie no se toca en este lote.
- **D5 — Si no hay números ahora.** La pantalla actual ofrece «Pedir los que salgan»; ese botón
  y su `alcance=nuevos` siguen activando el seguimiento. La opción nueva no promete números que
  la búsqueda no ha encontrado.

## 2. Textos y flujo

- Opción (valor `ahora_y_salgan`): **«Lo que haya ahora y lo que salga: eliges lo de ahora y se
  pedirán los nuevos»**.
- En el paso de números, si se viene de esta opción, se anuncia: «También se seguirá la serie:
  se pedirán los números nuevos cuando salgan.».
- Al confirmar, la respuesta dice además: «También se pedirá cada número nuevo cuando salga.».
- El resto de textos no cambia.

Flujo: pregunta → `pedir` no escribe deseos ni seguimiento → se muestran los números →
«Pedir los marcados» (con `seguir`) crea los deseos y activa el seguimiento → respuesta y
búsqueda inmediata como antes.

## 3. Contrato

### R1 — Opciones

- serie regular sin total fiable: `ahora_y_salgan`, `encontrados`, `nuevos`, `numero` y `tomo`
  (si corresponde); la primera es la marcada.
- serie regular con total fiable: exactamente las de hoy (`todos`, `nuevos`, `numero`, `tomo`).
- obra única: `tomo`.
- El valor viaja por el mismo campo `alcance`; no hay ruta nueva.

### R2 — Activar el seguimiento al confirmar

- El paso de números conserva el intento de seguimiento en un campo oculto `seguir`.
- `pedir_numeros` acepta `seguir`; después de crear los deseos y comprobar que hay números
  marcados, llama a `_seguir`. Un envío sin números sigue siendo «No has marcado ningún número.».
- La respuesta confirma que también se siguen los números nuevos.
- El seguimiento solo se enciende si la serie admite seguimiento y la validación pasa.

### R3 — Lo que no cambia

- No se toca `Pregunta.total`, `huecos_de_serie`, `WishlistPolicy`, `_seguir` ni el seguimiento.
- No se reabre la búsqueda de números antiguos que no aparecieron en la foto (H-07 completo).
- No hay migración, dependencias, candidatos ni cambios de identidad.

## 4. Pruebas

- Opciones con y sin total; AniList (sin unidad de grapa) no ofrece `todos` y ofrece la nueva.
- Elegir `ahora_y_salgan` no escribe deseos ni enciende seguimiento.
- Marcar números con `seguir` crea los deseos y enciende el seguimiento en el mismo envío; la
  respuesta lo dice.
- Sin marcar no se escribe ni se enciende.
- «Los que haya ahora» y «Solo los que salgan» conservan su comportamiento.
- Si ya seguía, la fecha no se mueve.

## 5. Implementación y verificación

- Rama `feat/bl-quiero3`, apilada sobre `feat/bl-foro2`: `359bfb05` especificación y pruebas en
  rojo, `c4a82ee6` implementación.
- `Pregunta.opciones` ofrece `ahora_y_salgan` como primera opción solo cuando no hay total fiable;
  el paso de números conserva el intento en `seguir` y `pedir_numeros` enciende `_seguir` al
  confirmar los marcados. La respuesta añade «También se pedirá cada número nuevo cuando salga.».
- Verificación: **678** pruebas unitarias dirigidas y **72** de QUIERO con Postgres, en verde.
  Incluye que la opción no enciende seguimiento al abrirse, que lo enciende al confirmar, que no
  cambia el total ni la política, que AniList no ofrece «Todos» y que «Los que haya ahora» y
  «Solo los que salgan» conservan su comportamiento.
- **Desplegado** en la Pi el 2026-12-29 (`main@b3910f3`); no se ha probado en navegador ni con una
  serie real sin total. No hay migración.

## 6. Cierre

Sin migración. La Pi no se despliega; tras desplegar se comprobará en una serie sin total que
la nueva opción aparece, el seguimiento solo se enciende al confirmar y los números elegidos
quedan en Deseados.
