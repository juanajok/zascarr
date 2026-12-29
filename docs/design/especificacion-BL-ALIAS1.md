# Especificación — BL-ALIAS1: buscar por alias activos e importar propuestas de Comic Vine

> **Estado:** aprobada por el PO el 2026-12-28 con D1–D6 recomendadas; implementada en la rama
> `feat/bl-alias1`, pendiente de revisión, fusión y despliegue.
> **Alcance:** lote 2 del [plan de búsquedas](auditoria-busquedas-2026-12-28.md), H-02. No
> incluye los lotes 3–7 (candidatos conservados, foro automático, «lo que haya ahora y lo que
> salga», RSS, cadencia) ni los paquetes o el manga.
> **Base de código:** `feat/bl-ident1` (camino de identidad única, lote 1). La rama que contiene
> esta especificación está apilada sobre ese lote mientras no se fusione.
> **ID:** provisional hasta que el PO lo asigne en el backlog.

---

## 0. Resumen para el PO

Hoy un alias aprobado solo sirve para **aceptar** lo que ya devolvió una fuente. La consulta sigue
siendo el título canónico (`X-Men`), así que Prowlarr y el foro nunca reciben `La Patrulla-X`, y
Comic Vine —que ya trae nombres alternativos— no se los pide a ZascArr. En la Pi no hay ningún
alias activo y las 141 series de Comic Vine no tienen propuestas de este tipo.

La propuesta tiene dos mitades, ambas con el mismo principio: **nada se aplica sin aprobación**:

1. **Buscar por alias activos.** El título canónico sigue siendo la consulta principal. Se añaden
   consultas por los alias activos (aprendidos y propuestos de CV ya aprobados), con un tope y una
   caché por ciclo. Un alias propuesto, desactivado o retirado **no** cambia ninguna consulta.
2. **Importar propuestas de Comic Vine.** El enriquecimiento trae `aliases` de la ficha del
   volumen y los guarda como propuestas globales en `alias_importado`; la persona las activa de una
   en una en «Decisiones reutilizables». No se crean alias activos, no se sustituyen los locales y
   no se inventan nombres.

Además, un alias importado activo se usará en la **identificación de archivos** (`SeriesMatcher`),
no solo en el filtro de búsqueda. Si no, el número encontrado por `La Patrulla-X` se descargaría y
luego iría a revisión en vez de enlazarse solo. Los alias de un patrón que apunte a dos series
distintas no se usan para enlazar en automático.

No hay migración, tabla, dependencia ni ruta de descarga nueva. La pantalla de aprobación ya
existe; se corrige para que **enseñe el patrón** que se va a activar (hoy las filas importadas no
lo muestran) y para que diga la verdad sobre su efecto.

---

## 1. Lo que hay y lo que se ha comprobado hoy

- **Código vigente.** `_build_query` usa el título de la serie; el foro usa `objetivo.titulo`; el
  filtro recibe `ObjetivoDeDeseo.alias`, que hoy se llena solo con `LocalAlias` activos. La
  consulta no incluye alias. `AliasImportado` no tiene consumidor en la búsqueda ni en el matcher.
  `get_volume` no pide `aliases` en su `field_list`.
- **La Pi (solo lectura, 2026-12-28).** 291 series, 141 identificadas por Comic Vine, 0 alias
  activos. `X-Men` es una serie manual sin `comic_vine_id`; por tanto, no tendría propuestas de CV
  aunque se importaran. Para la prueba de aceptación se usará un alias local activo.
- **Prowlarr (24 indexadores seleccionados).** `X-Men` devolvió 123 resultados crudos, ninguno con
  «Patrulla». `La Patrulla-X` devolvió 14, todos con «Patrulla». El patrón guardado
  `patrulla x` (el `normalize_title` de «La Patrulla-X») devolvió **los mismos 14 resultados**:
  la consulta puede usar `LocalAlias.pattern_norm` sin perder el alias.
- **Comic Vine (misma fecha).** El volumen `4050-2133` («The X-Men», 1963) devuelve
  `aliases = "The All-New All-Different X-Men\r\nThe Uncanny X-Men"`. Es una cadena con saltos de
  línea (o ausente), no una lista. La ficha se puede leer añadiendo `aliases` al `field_list`; no
  hay que consultar otro endpoint.
- **Benchmark.** El [plan de búsquedas](auditoria-busquedas-2026-12-28.md) ya registró que Mylar3
  lee los alias de CV y Kapowarr usa `alt_title`; la diferencia estaba en que ZascArr los guardaba
  y no los preguntaba. No se ha medido cuántas de las 141 series de CV tienen alias ni cuántos
  valen la pena; el importador no promete cobertura, solo propone lo que la fuente declara.

---

## 2. Definiciones

- **Alias activo.** `LocalAlias` con `estado = activo` **o** `AliasImportado` con
  `vigente_hasta IS NULL` y `estado = activo`. El ámbito de carpeta de `AliasImportado` no se usa
  en este lote: las propuestas de CV se guardan globales (`scope_path = NULL`).
- **Patrón.** `patron_norm` de la tabla, que es el texto normalizado con `normalize_title`. Es lo
  que la búsqueda usará como consulta; la evidencia de la Pi demuestra que Prowlarr lo encuentra.
- **Alias propuesto.** `estado = propuesto`. No se consulta, no se filtra, no se enlaza.
- **Título canónico.** `Series.title` (y `search_query` cuando el deseo la trae escrita). Nunca
  se sustituye por un alias: se añade.
- **Consulta de un deseo.** La consulta actual del orquestador: título canónico más número, si lo
  hay. Las consultas de alias son **sin número** y el número se filtra después; así la respuesta de
  un alias sirve para todos los deseos de la serie en el mismo ciclo.

---

## 3. Contrato funcional

### R1 — Un alias activo se usa para buscar, no solo para filtrar

`Orchestrator` carga los alias activos de la serie (aprendidos y importados) y los incorpora a
`ObjetivoDeDeseo.alias`, de modo que `dictaminar`, `_relevantes`, `_candidato_es_del_numero` y
`es_seguro` siguen siendo la única identidad. Además, la búsqueda de fuentes **Prowlarr y foro**
incluye una consulta por cada alias activo.

- La consulta canónica no cambia: sigue siendo la del título, con el número cuando el deseo lo
  pide.
- La consulta de alias no lleva número; se hace una vez por alias y fuente dentro de un mismo
  orquestador y su resultado se reutiliza para todos los deseos de esa serie del ciclo.
- Se excluye el alias cuyo patrón normalizado coincide con el título canónico.
- No se consultan alias si el deseo **trae `search_query` escrita a mano**: esa es la búsqueda de
  la persona. Los alias siguen usándose para aceptar sus resultados.
- No se añaden alias a una consulta anual o no numérica que no sea el título (por ejemplo
  `Batman Annual`): se conserva la consulta actual para no perder la serie, el anual o el número
  que pidió la persona. En una serie entera o un número la consulta sí se amplía.
- `quiero.buscar_numeros` («lo que hay ahora») usa la misma carga de alias y consulta; no es un
  camino aparte.
- Blog/RSS queda fuera de este lote (es el lote 6); `es_seguro` y el filtro sí reciben los alias
  activos por la vía común.

### R2 — Tope, orden y caché

- Por serie se consultan **como máximo 3 alias activos**; el título canónico no consume ese tope.
- Si hay más de 3, se eligen primero los `LocalAlias` activos y después los `AliasImportado`
  activos. Dentro de cada origen, el más reciente (`actualizado_en`/`creado_en` descendente).
  Este orden solo decide a quién se le pregunta; no cambia la precedencia del inventario.
- Se deduplican los patrones normalizados antes de contar.
- La caché de respuestas de alias vive en el `Orchestrator` (un ciclo automático o una petición de
  «Buscar ahora») y se indexa por fuente y alias. No se comparte entre ciclos ni entre procesos.
- La consulta canónica del título no se cachea de forma nueva: conserva su comportamiento actual.
- Los resultados del foro obtenidos por alias se marcan como hallados por el foro, igual que los de
  BL-FORO1, para no enviarlos solos mientras no exista el lote 4.

### R3 — La identidad y el número siguen mandando

Sumar una consulta no afloja el filtro: los resultados de alias pasan por `relevantes` y
`dictaminar` como cualquier otro. El número pedido se comprueba; el alias no convierte un tomo, un
anual, un pack, una obra única ni un `Tnn` no franco-belga en una grapa. Las reglas de `BL-IDENT1`
no cambian. Los duplicados de Prowlarr entre la respuesta canónica y las de alias se eliminan con
la regla que ya había (título normalizado y tamaño, se queda el de más seeders); los del foro, por
URL de descarga y título.

### R4 — Importar propuestas de Comic Vine

- `ComicVineClient.get_volume` pide `aliases` y `CVVolume` expone una lista de alias ya separados.
  El parser acepta la cadena con `\r\n`/`\n`, cadenas vacías y `None`; no inventa alias.
- Un paso del enriquecimiento (el que ya abre la ficha del volumen) importa los alias de las
  series con `comic_vine_id` mediante un servicio puro de altas. Como máximo son **5 series por
  ciclo** (`MAX_PETICIONES_FUENTE_POR_CICLO`), con un TTL de **30 días** en
  `Series.metadata_["alias_cv"]`; un fallo transitorio no marca el TTL. No se añade una petición
  por deseo ni una tarea nueva.
- Cada alias se guarda como una fila vigente de `AliasImportado`: `estado = propuesto`,
  `origen = importado`, `scope_path = NULL`, `version = 1`, `vigente_hasta = NULL`, y en
  `procedencia` la fuente, el `comic_vine_id` y el alias tal como lo dio CV. **No se activa.**
- Es idempotente: no se crea una propuesta si el patrón ya existe en `LocalAlias` o
  `AliasImportado` (vigente o historial), si coincide con el título canónico o si ya fue retirado.
  Una propuesta existente no se duplica ni se reactiva. El servicio no hace red.
- Al activarla con las acciones ya existentes, el alias entra a formar parte de los alias activos
  de R1. Desactivarla o retirarla lo saca; el historial de versiones se conserva.

### R5 — El matcher de archivos también consume los alias importados activos

`SeriesMatcher.find_alias` busca en `LocalAlias` activos **y** en `AliasImportado` activos
vigentes. Los propuestos, desactivados y retirados no se usan. Si un mismo patrón activo apunta a
más de una serie distinta, no se enlaza en automático: el archivo queda para revisión y el
conflicto se ve en «Decisiones reutilizables». El mensaje del conflicto ya no promete que una capa
pase por delante para el enlace automático. Si el patrón apunta a una sola serie, se comporta
como el alias local de siempre. Los alias locales aprendidos siguen funcionando; no se pierde B13.

### R6 — La pantalla de aprobación dice qué se activa y qué hace

- En «Decisiones reutilizables», las filas de alias importados muestran su **patrón** (hoy no lo
  muestran), además de origen, estado, versión, destino y precedencia.
- El texto de un alias importado activo deja de decir «No se aplica automáticamente en esta
  entrega»: dice que se usará en nuevas búsquedas y en la identificación de archivos, sin cambiar
  lo ya decidido. El de una propuesta dice que no se usa hasta activarla.
- No se añade una pantalla, ruta ni formulario de creación. La aprobación individual, el
  historial y las acciones de activar/desactivar/reactivar/retirar son las que ya existen.
- No hay activación masiva ni activación automática de propuestas.

---

## 4. Datos y coste

- **Sin migración.** Se usan `local_aliases`, `alias_importado` y `Series.metadata_`. No se añaden
  tablas, columnas, enums ni dependencias.
- **Consultas de búsqueda.** El título canónico se sigue consultando como hasta ahora. Los alias
  añaden como máximo 3 consultas de Prowlarr y 3 de foro **por serie y ciclo** (no por deseo), y
  solo si hay alias activos. En el caso de la Pi, 24 indexadores por consulta de Prowlarr.
- **Importación.** Una ficha de volumen por serie con `comic_vine_id`, 5 por ciclo, 30 días de
  TTL. Con 141 series de CV, la primera pasada se reparte en varios ciclos; no bloquea el ciclo
  ni las búsquedas. Si Comic Vine está apagado o no tiene clave, no se importa.
- **Matcher.** Una sola consulta compuesta (local + importado) por archivo, no una por alias
  candidato. Si el volumen de alias importados crece, se mide antes de añadir índices.

---

## 5. Casos de aceptación

1. **Alias local activo.** Una serie `X-Men` con `La Patrulla-X` activo hace que Prowlarr y el
   foro reciban la consulta por `patrulla x`; el resultado con ese nombre se acepta para la
   serie. Sin el alias, la consulta solo es `X-Men`.
2. **Propuesta importada.** Un alias de CV entra como `propuesto`; no aparece en las consultas ni
   en el matcher. Tras activarlo, sí. Desactivado, no. Retirado, no.
3. **Alias importado activo en el matcher.** Un archivo con el alias de CV se enlaza a la serie
   correcta. Si el mismo patrón activo apunta a dos series, no se enlaza solo.
4. **No se inventa ni se pisa.** El importador no crea alias desde el título, no duplica una
   propuesta y no toca un alias local existente. No activa nada.
5. **Coste acotado.** Con 3 alias activos, la búsqueda de una serie no hace más de 4 consultas por
   fuente en un ciclo; con dos deseos de la misma serie, las tres de alias se comparten.
6. **Regresión.** Sin alias activos, las consultas y los resultados son los de antes. Los casos
   `Absolute Batman #17`, `Vision`, `T01`, `3 en 1`, anuales y obras únicas de BL-IDENT1 no
   cambian de veredicto.

---

## 6. Decisiones que se piden al PO

Las siguientes son las decisiones de producto del lote, **aprobadas por el PO el 2026-12-28** con la recomendación (D1–D6). La recomendación va primero.

- **D1 — Qué alias amplían la búsqueda:** los locales activos **y** los importados activos.
  Recomendado: sí a los dos; ninguno propuesto. Si solo se usaran los importados, `X-Men` con su
  alias aprendido no se buscaría; si solo los locales, las propuestas de CV no servirían.
- **D2 — Coste:** tope de 3 alias activos por serie y ciclo, primero locales, con caché por alias.
  Alternativa: consultar todos. Recomendado: el tope, porque cada alias multiplica las peticiones
  a 24 indexadores y el corpus de CV puede traer varios nombres por serie. Si se quiere ampliar
  más adelante, se mide antes.
- **D3 — Entrada de las propuestas de CV:** importación automática en el enriquecimiento (5 por
  ciclo, 30 días), no un botón. Recomendado: automática, para que la persona no tenga que buscar
  una pantalla de administración; la propuesta no se usa hasta que la active.
- **D4 — Consumo en el matcher:** que los alias importados activos sirvan también para enlazar
  archivos, con fallo cerrado si el patrón apunta a dos series. Recomendado: sí; si no, un número
  encontrado por alias se descargaría y terminaría en revisión.
- **D5 — Búsqueda escrita a mano:** si el deseo trae `search_query`, no se le añaden alias para
  consultar; se respeta lo que escribió y los alias solo filtran. Recomendado: sí.
- **D6 — Interfaz:** usar «Decisiones reutilizables» y corregir allí el patrón y los textos; no
  añadir una pantalla nueva. Recomendado: sí.

---

## 7. Pruebas que acreditarán el contrato

Una prueba por criterio, con el rojo antes de la implementación:

- `test_alias_local_activo_cambia_consulta_prowlarr_y_foro`
- `test_alias_importado_activo_cambia_consulta`
- `test_alias_propuesto_desactivado_o_retirado_no_se_consulta`
- `test_consulta_de_alias_sin_numero_y_filtro_por_numero`
- `test_tope_de_tres_y_prioridad_de_alias_locales`
- `test_la_respuesta_de_alias_se_comparte_en_el_mismo_ciclo`
- `test_search_query_escrita_a_mano_no_se_expande`
- `test_lo_que_hay_ahora_usa_los_alias_activos`
- `test_resultados_de_alias_pasan_la_identidad_de_bl_ident1`
- `test_sin_alias_activos_las_consultas_no_cambian`
- `test_comic_vine_devuelve_alias_y_se_guardan_como_propuestas`
- `test_importar_alias_es_idempotente_y_no_toca_locales`
- `test_importar_alias_no_activa_ni_duplica_retirados`
- `test_enricher_importa_alias_con_tope_y_ttl`
- `test_matcher_usa_alias_importado_activo`
- `test_matcher_no_enlaza_si_el_patron_activo_apunta_a_dos_series`
- `test_decisiones_muestra_el_patron_del_alias_importado`
- `test_textos_de_alias_importado_activo_y_propuesto`

Además se mantienen verdes las suites de `BL-CICLO1`, `BL-QUIERO2`, `BL-IDENT1`, `BL-INT9`,
`test_alias_decisiones_pg.py`, `test_decisiones_reutilizables.py` y `test_orchestrator.py`.

---

## 8. Implementación y verificación (2026-12-28)

- Rama `feat/bl-alias1` (apilada sobre `feat/bl-ident1`): `4fc4fa7f` especificación, `79c0fb56`
  aprobación, `c289ff21` pruebas en rojo, `3b2d82a0` implementación.
- `services/alias_busqueda.py::alias_para_consulta` decide tope y orden; `Orchestrator` carga
  locales e importados activos en una consulta y amplía Prowlarr y el foro; la caché de alias vive
  en el orquestador. `services/alias_comic_vine.py::importar_propuestas` crea propuestas idempotentes
  y el enricher las trae con tope y TTL. `SeriesMatcher.find_alias` consume los importados activos
  y falla cerrado en conflicto. «Decisiones reutilizables» muestra el patrón y el efecto real.
- Verificación: **572** pruebas unitarias dirigidas, **35** de ciclo con Postgres, **8** de alias
  con Postgres y **168** de QUIERO/INT9 con Postgres, todas en verde. Incluye los casos
  `X-Men` con `La Patrulla-X` (consulta y envío), alias importado activo/propuesto, búsqueda a
  mano sin expansión, anual sin expansión, propuesta de CV sin activar, conflicto en el matcher y
  «lo que hay ahora».
- Comprobado en vivo (solo lectura, 2026-12-28): el patrón guardado `patrulla x` devolvió los 14
  resultados de «Patrulla» en Prowlarr y `uncanny x men` 111; CV devolvió los alias de
  `4050-2133`. **Desplegado** en la Pi el 2026-12-29 (`main@b3910f3`); no se ha importado ninguna
  propuesta ni activado ningún alias en ella, y el foro sigue sin enviar solo lo hallado por
  alias (lote 4). No se ha medido cuántas de las 141 series de CV tienen alias.

## 9. Fuera de este lote

- Activar propuestas masivamente o automáticamente.
- Crear alias desde la interfaz, importar de fuentes distintas de Comic Vine o inventar alias.
- Cambiar la precedencia del inventario o el motor de declaraciones/correspondencias.
- Buscar por alias en blog/RSS (lote 6).
- Automatizar los hallazgos del foro (lote 4), conservar candidatos (lote 3) o cambiar la
  cadencia (lote 7).
- Packs, manga o anuales: quedan como están en sus decisiones propias.
- Cambiar el matcher para resolver conflictos entre series; este lote falla cerrado y lo enseña.

---

## 10. Cierre

Al aprobarse se escribieron las pruebas en rojo, se implementó el mínimo y se pasaron las suites
dirigidas y las de Postgres. Falta la comprobación tras desplegar en la Pi con un alias local
activo (por ejemplo `La Patrulla-X` para `X-Men`): que la app reciba las consultas por el alias y
que el resultado se acepte; las propuestas de CV se observan en «Decisiones reutilizables» antes
de activar ninguna. No se activa nada en la Pi y no se desplegará sin revisión y fusión previas.
