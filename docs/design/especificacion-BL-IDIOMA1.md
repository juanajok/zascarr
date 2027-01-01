# Especificación — BL-IDIOMA1: elegir idioma al buscar un deseo

> **Estado:** implementada; pedido directo del PO (2026-12-29) tras la pregunta
> «debería poder elegir idioma al buscar un tebeo deseado». **Base:** `main` con
> `idioma-busquedas` (PR #1658) ya fusionado.
> **Alcance:** completa la función de idioma con el **idioma de descarga por deseo** y el
> **filtro seguro de releases**. El filtro de edición (Biblioteca, Deseados, Descubrir) es el
> contrato ya aprobado de `especificacion-idioma-busquedas.md` y no se cambia aquí.

## 0. Hallazgo que obliga al diseño

En la Pi, **2 de 292 series** tienen `Series.language` informado. Un filtro que solo use el
idioma de la serie no serviría para el resto. Además, los releases de Prowlarr/foro/blog no
traen un campo de idioma: a veces lo declaran en el nombre (`[ESP]`, `[Spanish]`, `(Français)`)
y a veces no. Las dos cosas se separan:

- **Edición**: el buscador de series de Deseados puede filtrar y mostrar `Series.language`.
- **Descarga**: cada deseo puede tener su propio idioma preferido, aunque la serie no lo tenga.
  Se detecta solo lo que el nombre **declara**; no se adivina.

## 1. Decisiones

- **D1 — Idioma por deseo.** `Wishlist.language` (ISO corto, nullable; migración 0057) guarda el
  idioma que la persona quiere descargar para ese deseo. Si está vacío, **no hay filtro**: la
  persona ha dicho «cualquier idioma». No se hereda de `Series.language`: el idioma de la edición
  y el de los archivos son dos elecciones distintas (D4).
- **D2 — Se elige en la fila.** Cada deseo accionable tiene un selector «Idioma de descarga» con
  «Cualquier idioma» y los idiomas ofrecidos. Al cambiarlo se guarda, se vacían los candidatos
  guardados y se limpia el turno para que la próxima búsqueda use el nuevo idioma. No se lanza
  ninguna descarga ni búsqueda de red por cambiar el selector. «Cualquier idioma» guarda NULL y
  desactiva el filtro; no se cae al idioma de la serie.
- **D3 — Filtro seguro de releases.** Solo se reconoce el idioma declarado en un grupo
  `[...]`, `(...)` o `{...}` del nombre. Si coincide con el objetivo, el release sigue siendo
  candidato seguro. Si declara otro idioma, va a «Otro idioma»; si no declara ninguno o es
  ambiguo, va a «Idioma sin declarar». Ambos grupos son **elegibles a mano** y **nunca se envían
  solos**. Esto aplica al ciclo, a «Buscar ahora» y a los candidatos que guardó el seguimiento.
- **D4 — La edición conserva su contrato.** El buscador de series de Deseados mantiene el
  selector de `idioma-busquedas`; con un idioma elegido enseña también las series con idioma
  ausente, marcadas «Idioma no indicado», como aprobó el PO. El selector de edición no
  sustituye al del deseo. Si el resultado declara un idioma conocido, se muestra su nombre.
- **D5 — Sin preferencia, nada cambia.** Si el deseo no tiene idioma, no se aparta ningún
  release por idioma. No se toca la identidad, el total, la política ni la cadencia.

## 2. Contrato

### R1 — Buscador de Deseados

- `WishlistService.search_series(query, limit=20, idioma="")` acepta el código de
  `idioma-busquedas` y usa `condicion_idioma`; con filtro conserva los resultados cuyo idioma
  falta o está vacío, antes del límite. No se cambia este contrato.
- La página de Deseados y `/ui/wishlist/buscar-serie` ya aceptan `idioma`; el selector se
  conserva al escribir y al cambiar de idioma.
- Cada resultado enseña su idioma cuando consta; con filtro, los que no lo tienen llevan
  «Idioma no indicado».

### R2 — Idioma de descarga

- La fila de Deseados enseña el selector y el valor actual; el cambio se guarda por
  `POST /ui/wishlist/{item_id}/idioma`.
- Solo se permite en un deseo accionable (`WANTED`/`FAILED`). Después de guardar:
  `candidates = []`, `last_searched_at = None`, `next_retry_at = None`; un `FAILED` vuelve a
  `WANTED`, sin borrar el deseo ni sus números. No se consulta ninguna fuente.
- El selector de descarga vive solo en la fila del deseo, no en la ficha de la serie: el
  idioma de descarga es del deseo, no de la serie.

### R3 — Candidatos

- `ObjetivoDeDeseo.language` lleva el idioma del deseo. El filtro corre después de la identidad
  y de las causas de descarga; así no tapa un motivo más grave.
- Motivos nuevos en «Otros resultados»: «Otro idioma» e «Idioma sin declarar». `_process_item`
  los trata como opciones que pide la persona (`MOTIVO_ELIGE_TU`).
- Los candidatos guardados se validan también al enviarse solos: si el idioma efectivo no
  coincide con el declarado, no se envían; se descartan y se busca de nuevo.
- El envío manual desde «Otros resultados» sigue permitido: la persona decide.

### R4 — Detección

- `idioma_declarado(titulo)` reconoce alias de español, inglés, francés, japonés, italiano,
  portugués, alemán, catalán, euskera, gallego, neerlandés, ruso, árabe, coreano y chino solo en
  grupos entre corchetes, paréntesis o llaves. Ignora `[CRG]`, `[CBR]`, años y créditos.
- Si un mismo nombre declara dos idiomas distintos, no se decide (sin declarar).
- `etiqueta_idioma` da el nombre visible; los códigos desconocidos se muestran tal cual.

## 3. Pruebas

- Unidad: alias de idioma, `[ESP]`/`[Spanish]`/`(Français)`, que no confunde `[CRG]`, año ni
  créditos, y que dos idiomas quedan sin declarar.
- Servicio: `search_series` con y sin idioma (conservando los desconocidos); `set_language`
  vacía candidatos y limpia el turno.
- Orquestador: con idioma `es`, un `[ESP]` es seguro; `[ENG]` va a «Otro idioma» y uno sin
  marca a «Idioma sin declarar»; el ciclo no envía los apartados; un candidato guardado de otro
  idioma no se envía solo.
- Web: selector de idioma en la búsqueda de series, en la fila; cambiar de idioma no lanza
  búsqueda.
- Regresión de los lotes 1–7, identidad, QUIERO, seguimiento y candidatos.

## 4. Cierre

Migración 0057 aditiva. La integración con `idioma-busquedas` se verificó con sus pruebas y
con las pruebas de este contrato. Al desplegar se comprobará con una serie sin `language`, un
deseo al que se le elige «Español» y tres releases (`[ESP]`, `[ENG]`, sin marca): el primero se
envía solo, los otros dos quedan para elegir a mano.
