# BL-RD1 — Revisar solo las dudas al vincular una carpeta

**Estado:** aprobada por el PO (revisión 2, 2026-11-27; aprobación registrada en la conversación). La revisión 3 (2026-12-03) solo deja escrito lo que la implementación ya hace tras la revisión de código: qué hace Intro en el editor (C3) y la prueba de los enlaces de vuelta del resultado (C1); no cambia ningún criterio aprobado. La revisión 4 (2026-12-04) recoge la revisión de UI/UX: foco al abrir el editor, rótulos de la cabecera, singular y año en las frases del resumen, orden y texto del editor y el botón oculto de Intro fuera del árbol de accesibilidad; tampoco cambia ningún criterio aprobado. `BL-RD1` es un identificador local provisional. Las decisiones de producto están confirmadas en [Decisiones aprobadas](#decisiones-aprobadas).

**Dependencia:** el [ADR 0027](../adr/0027-pipeline-ingenieria-local.md) y el [pipeline](../../.agentic/README.md) ya están en `main`; esta especificación no introduce una dependencia de rama.

## Historia y evidencia

Como coleccionista, después de elegir la serie de una carpeta quiero poder confirmar los archivos listos juntos y dedicar mi atención solo a los que necesitan una decisión.

Hoy, al entrar en el [asistente](../../src/zascarr/web/asistente_vinculacion.py), la selección empieza vacía. «Marcar todos los que se pueden vincular» ya evita marcar uno a uno, pero hay que activarlo, pasar por la lista editable y llegar a la confirmación. La [plantilla actual](../../src/zascarr/web/templates/_vinculacion_revision.html) repite parte del recuento y del listado, y vuelve a pedir la vista con cada cambio (`hx-trigger="change, submit"`). La historia cambia ese recorrido, no el reconocimiento de series ni las reglas de vinculación.

**Referencia previa.** La [ficha de U20](benchmark-U20-marcar-todos.md) documentó el recorrido de `Flash (1987)` (155 archivos), el código de Sonarr (`d137dc5a19f46a8aa6d41e706143cad1f0af27af`) y Kapowarr (`5b225cfed49d9eccf13e14cb2a947143477606ef`), y sus pruebas en ZascArr. Adaptamos la idea de llegar con una selección preparada, no la de seleccionar todo y descartar después en silencio (Kapowarr) ni la de bloquear toda la operación por un caso dudoso (Sonarr). Construimos sobre U20 y su [suite](../../tests/test_asistente_vinculacion_masivo_pg.py); no se copia código externo. El ejemplo de 155 archivos obliga a hacer explícito qué ocurre cuando hay varias páginas.

**Alcance real de la mejora.** Cuando la serie ya tiene un número con ese valor y sin archivo (lo habitual en una serie dada de alta desde una fuente de metadatos), el servicio exige confirmar la publicación antes de vincular (`marcable = False`, «Confirma cuál es la publicación antes de vincularla; no se elige sola»), y esta historia **no** cambia esa regla (ADR 0008). En esas series la propuesta solo incluye los archivos cuyo número es nuevo en la serie o cuya publicación ya se eligió; el resto aparece como «Elige la publicación». La comprobación de utilidad mide los dos casos (serie sin números catalogados y serie catalogada) y la historia no se da por útil solo con el primero.

## Contrato funcional

### C1. Abrir una revisión nueva

Entrada: `GET /ui/pendientes/carpetas/asistente/vinculacion` con `clave`, `series_id` y el contexto vigente del asistente. La acción que abre la revisión tras elegir una serie añade `preparar=1`; no es una autorización de escritura. La preparación automática solo se aplica con ese valor, sin cursor, sin borrador guardado y con todos los archivos del grupo en una única página válida (máximo vigente: `LIMITE_ARCHIVOS` = 100). Los enlaces de vuelta desde un resultado no llevan `preparar=1`, incluso cuando vuelven a la primera página. No se cambia el contrato de los llamadores de la API.

**Regla de la propuesta inicial** (`propuesta_inicial`, en el servicio; ver C6). Un archivo solo se propone si cumple todo esto:

- el servicio lo da por `marcable`;
- su `numero_origen` es `nombre`;
- no necesita elegir una publicación (`issue_existente` sin elección vigente lo deja fuera; una elección ya guardada sí cuenta, porque fue explícita);
- no tiene ninguna señal de severidad `conflicto`;
- no comparte número con ningún otro archivo de esa página, esté marcado o no, sea marcable o no (`repetido_con` vacío; la comparación es `clave_de_numero`, la misma del servicio, sin otra normalización).

Si `avisos_de_grupo` trae una señal de severidad `conflicto`, no se propone ninguno. Una sugerencia de serie o un alias no bastan: la serie ya debe estar elegida y cada archivo debe cumplir las condiciones. Paquetes, especiales, números ocupados, archivos no disponibles y demás casos bloqueados mantienen sus reglas. No se elige entre dos publicaciones ni siquiera cuando una es la única candidata que exige confirmación explícita.

Se vuelve a evaluar la misma página con la propuesta. El resumen, el listado plegado y el botón salen del conjunto **final firmado** (`incluido_en_token` de la segunda evaluación), no del primer recuento. Si un archivo o su destino cambia entre lecturas, no se sustituye por otro; la fila queda visible con el motivo. Abrir y preparar no escribe nada ni crea una serie.

La respuesta lleva, además del token, un campo oculto `propuestos` con los ids que entraron en la propuesta inicial. Es **solo informativo** (sirve para C2, «Fuera de esta vinculación»): no se firma, se lee como `leer_borradores` (solo UUID de archivos de la página, el resto se descarta) y nunca decide qué se vincula; manipularlo solo cambia en qué grupo se pinta una fila.

**Recargar.** Recargar la URL con `preparar=1` es abrir de nuevo: descarta los cambios no guardados y vuelve a mostrar la propuesta inicial, igual que hoy una recarga pierde las marcas sin guardar. No escribe nada y la propuesta se ve antes de confirmar. Lo que la persona quiera conservar, lo guarda con «Guardar borrador» (C4).

### C2. Ver la propuesta y decidir qué revisar

Primero se ven carpeta y serie, cada una con su rótulo («Carpeta: {carpeta} · Serie: {serie}», la serie con año si consta), y el alcance: «Esta página: archivos {desde}–{hasta} de {total}» si la carpeta ocupa varias páginas, o, si cabe en una, el total entre paréntesis tras la carpeta: «Carpeta: {carpeta} ({N} archivos) · Serie: {serie}» («(1 archivo)») (revisión 4: en una sola página, «archivos 1–N de N» no aporta y cuesta palabras). La frase de entrada es «Vincula los archivos listos y revisa los que necesitan una decisión.» En una revisión con propuesta:

- Título: «1 archivo listo para vincular» o «{N} archivos listos para vincular».
- Junto al botón: «Se vincularán con «{serie}». No se mueve ni se renombra nada.», con la serie escrita igual que en la cabecera (con año si consta). Bajo el botón: «Al pulsar «Vincular», este archivo quedará vinculado…» con 1 archivo, o «estos {N} archivos quedarán vinculados…» con más. Si la propuesta creará números en la serie existente: «Se creará 1 número en esta serie.» o «Se crearán {N} números en esta serie.»
- El único botón principal es «Vincular 1 archivo» o «Vincular {N} archivos». «Cambiar selección» es una acción secundaria.
- Después del botón, «Ver los archivos que se vincularán» es un desplegable cerrado inicialmente. Por cada archivo muestra nombre, número y, cuando proceda, la publicación que se reutilizará o «Número nuevo». No es necesario abrirlo para confirmar.

**Presupuesto de texto** (CLAUDE.md §6). Con el ejemplo de la prueba (serie «Flash (1987)», carpeta «Flash», 24 archivos), el texto visible antes del botón principal, medido sobre el HTML real con el título y la frase de entrada de la pantalla, es de 48 palabras con la frase de creación de números (revisión 4, con los rótulos y el año); el límite es 50, por eso el desplegable va después del botón. La prueba de C2 lo cuenta sobre el HTML real; si se pasa, se recortan textos en esta especificación antes de implementar. Un nombre de carpeta o de serie largo no obliga a recortar las frases fijas.

Después del resumen, sin desplegar nada, se ven las filas que necesitan decisión o no se pueden vincular. Encabezado: «1 archivo por revisar» o «{N} archivos por revisar». Cada una muestra su nombre y causa, en español llano: por ejemplo «Escribe el número», «Elige la publicación», «Este número ya tiene un archivo», «Comparte número con «{archivo}»», «El nombre no encaja con la serie elegida» o, si el archivo es marcable pero no está marcado ni se propuso, «Sin marcar: márcalo si quieres vincularlo». Cada fila con una acción posible ofrece «Revisar» (nombre accesible: «Revisar {archivo}»). Para un bloqueo sin solución en el asistente se muestra su causa y la salida disponible; no se promete resolverlo aquí. Ignorar, borrar y mover son acciones distintas y no se ofrecen como consecuencia de dejar una duda para después.

**Grupos del resumen**, calculados solo con la última evaluación y `propuestos`:

| Grupo | Condición |
|---|---|
| Listos | `incluido_en_token` |
| Fuera de esta vinculación | id en `propuestos`, `marcable` y no marcado |
| Por revisar | todo lo demás de la página |

Si la persona quita un archivo propuesto, aparece aparte como «Fuera de esta vinculación», no como duda, con «Revisar» para volver a marcarlo. Si no hay archivos listos, no hay formulario ni botón de vinculación; se muestra «No hay archivos listos para vincular en esta página». Si la página está vacía, se muestra «No quedan archivos por revisar en esta página» en su lugar y se ofrecen las salidas de navegación vigentes.

### C3. Cambiar la propuesta sin perder decisiones

Rutas (todas las de lectura reutilizan `POST /ui/pendientes/carpetas/asistente/vinculacion/revisar`, con el formulario oculto vigente: `marcar`, `numero:*`, `numero_base:*`, `numero_origen:*`, `borradores`, `cursor_actual`, `pagina_desde`, `pagina_hasta` y `propuestos`):

| Acción | Envío | Respuesta |
|---|---|---|
| «Cambiar selección» | `vista=editor` | editor de la página, sin foco en fila: `autofocus` en el título del editor (la carpeta), salvo que haya un aviso que ya lo lleve |
| «Revisar» (fila) | `vista=editor`, `foco={file_id}` | editor, con `autofocus` en el primer control de esa fila |
| «Actualizar propuesta» | `vista=resumen` | resumen con una nueva evaluación firmada, `autofocus` en su título |
| Elegir / quitar publicación | `POST …/elegir` (vigente) | editor, con el aviso vigente |
| Confirmar | `POST …/confirmar` (vigente) | resultado (C5) |

**Intro en el editor.** Pulsar Intro en un campo del editor equivale a «Actualizar propuesta» (`vista=resumen`) y nunca a otra acción del formulario: ni «Marcar todos», ni «Desmarcar todos», ni quitar un archivo, ni cambiar de página. Para ello el primer botón de envío del formulario, en el orden del documento, es un «Actualizar propuesta» sin presencia visual ni parada de tabulación y fuera del árbol de accesibilidad (`aria-hidden="true"`), para que un lector de pantalla no anuncie un botón repetido; el visible sigue al final.

`vista` ausente o desconocida vale `resumen`. `foco` que no sea el id de un archivo de la página se ignora. El foco usa el atributo `autofocus`, que respetan tanto la carga completa como la sustitución de htmx; no se añade JavaScript.

El editor conserva las acciones actuales: selección individual o en grupo («Marcar todos los que se pueden vincular», «Desmarcar todos»), corrección de número y elección explícita de publicación. En el editor **no hay botón de confirmación ni token**, y su formulario se envía solo con `submit` (se quita `change` del `hx-trigger`): marcar una casilla o escribir un número no cierra el editor. Los recuentos y estados de las filas identifican la última revisión del servidor; se advierte que no reflejan los cambios hasta actualizar y que las casillas muestran la selección actual. Esa advertencia va una sola vez, junto a los recuentos: «Las casillas muestran tu selección; los recuentos y las etiquetas, la última revisión. «Actualizar propuesta» la revisa.» En cada fila, «Última revisión:» antes de la etiqueta es texto solo para lectores de pantalla. La tarjeta de contexto no repite en prosa la carpeta ni la serie que ya lista: su única frase sobre el efecto es «Esta pantalla no vincula nada hasta que lo confirmes.» «Guardar borrador» y «Guardar y salir» van al final, después de «Actualizar propuesta», no antes del contenido. Si hay archivos marcables o marcados, ambos controles masivos permanecen disponibles: la selección puede cambiar sin petición y el servidor vuelve a evaluarla al enviarlos. «Actualizar propuesta» devuelve el resumen, que es el único lugar desde el que se confirma.

No se vuelve a marcar automáticamente lo que la persona quitó ni se añade a la selección un archivo corregido que no haya marcado. **Única excepción**, que conserva el comportamiento de `/elegir`: elegir una publicación para un archivo lo marca, porque elegir el destino de ese archivo es decidir vincularlo; quitar la elección lo desmarca. Una selección vacía sigue vacía. Un error o una actualización incompleta nunca habilita la confirmación de una propuesta anterior: la respuesta de error no lleva token ni formulario de confirmación.

Con HTMX se sustituye `#revision`; los envíos normales devuelven la página completa. Abrir editor, guardar cambios de revisión y confirmar tienen controles distinguibles por teclado. El foco llega a la fila, al resumen actualizado o al aviso de error según la acción; los recuentos actualizados se anuncian en una región `role="status"` y no dependen del color. No se añade JavaScript propio ni una dependencia. Los recorridos sin HTMX que hoy requieren HTMX (p. ej. elegir publicación) no se amplían; apertura, edición de número y de marcas, actualización y confirmación sí conservan salida por formulario normal.

### C4. Conservar el alcance de las páginas y borradores

Si el grupo ocupa varias páginas, no se prepara ninguna al abrir: el detector vigente solo compara números repetidos dentro de la página y una propuesta automática no debe presentar como clara una posible colisión fuera de ella. Texto: «Esta carpeta ocupa varias páginas. Revisa cada página antes de vincular.» Sin propuesta, `propuestos` va vacío y los archivos marcables sin marcar salen en «Por revisar» como «Sin marcar». Se conserva la preparación explícita («Marcar todos los que se pueden vincular», con su regla vigente; ver C6) y la confirmación acotada a la página actual. No se envía lo que aún está en borradores de otras páginas.

Si hay un borrador guardado, se ofrece «Reanudar revisión» antes de preparar una selección nueva, y no se prepara ninguna mientras no se reanude o se descarte. Reanudar restaura y revalida lo guardado; no añade propuestas por omisión. En navegación, reintentos, recálculos o recuperación de cursor inválido se conserva la revisión manual y el aviso vigente, sin preparar otra página automáticamente. Se conservan las acciones de guardar y su persistencia explícita; el mero resumen no guarda un borrador.

### C5. Confirmar, y saber qué pasó

Única escritura de vínculos: el `POST` de confirmación vigente consume la propuesta firmada del resumen actual. La pantalla de resultado distingue vinculados, ya vinculados y omitidos como hoy. El servicio vuelve a comprobar cada archivo; si cambia o el número pasa a estar ocupado, no se sustituye por otro, el afectado sigue pendiente si continúa sin vincular y su motivo aparece en el resultado. Los demás se procesan según el contrato vigente. Repetir la confirmación recupera el mismo resultado; una firma inválida o caducada no autoriza cambios nuevos y ofrece reabrir la revisión. Se conservan los avisos y las salidas de los errores vigentes (serie o carpeta ausente, revisión desactualizada, resultado incierto).

### C6. Dónde viven las reglas de elegibilidad

Las dos reglas pasan al servicio (`services/vinculacion_previa.py`), como funciones puras sobre una `RespuestaVinculacion`:

- `propuesta_inicial(r)`: la regla de C1, para la apertura sin ninguna acción de la persona.
- `elegibles_para_marcar_todos(r)`: la regla vigente de `elegir_para_marcar_todos`, **sin cambios de comportamiento**, movida desde el router (que deja de tenerla).

Las dos reglas **difieren a propósito**, y la diferencia se documenta en el servicio: «Marcar todos» es una acción explícita de la persona en esa página y respeta sus decisiones (un número que ella escribió pasa aunque haya señal de conflicto; un número repetido con un archivo que no se marcaría no impide marcar el otro); la propuesta inicial ocurre sin ninguna acción, así que solo incluye lo inequívoco (número del nombre, ningún repetido en la página, ningún conflicto de archivo ni de grupo). Si en el futuro se quisiera unificarlas, se cambia primero esta especificación.

**Datos y límites.** Solo el servicio vigente puede vincular y, cuando corresponde, crear un número en la serie existente. La escritura y la procedencia del vínculo, el informe y los borradores explícitos conservan el contrato actual: sin migración, sin alias o declaraciones aprendidas, sin mover, renombrar, leer contenido ni borrar archivos. Sin consultas externas ni trabajo en segundo plano. No se amplía el límite de página ni se añaden comprobaciones de disco por archivo fuera de la página. La apertura de una sola página usa como máximo dos evaluaciones (`previsualizar`), como la preparación masiva actual; sin candidatos, basta una. La plantilla no decide qué es vinculable y el router no reimplementa las reglas del servicio. Los ADR [0007](../adr/0007-vincular-en-su-sitio.md) y [0008](../adr/0008-catalogacion-explicita-y-propuestas-sin-ejecucion-silenciosa.md) siguen vigentes.

**Vocabulario.** «Listo» y «Sin marcar» son estados de superficie de esta pantalla, no conceptos nuevos. «Publicación» se usa aquí con el sentido de §14.1 («la unidad de destino: un número o un tomo de la biblioteca»), que ya emplea el asistente desde #183; la historia añade «asistente de vinculación (elegir el destino de un archivo)» a los contextos admitidos de «publicación» en el glosario de `CLAUDE.md` §14.1, en el mismo commit `spec:`.

**Fuera de alcance:** elegir o crear serie, mejorar su sugerencia, recordar una carpeta para archivos futuros, sueltos, organización física, deshacer en grupo, cambiar las reglas de correspondencias y elegir sola una publicación existente.

## Decisiones aprobadas

El PO confirmó estas decisiones antes de aprobar la revisión 2:

1. **Números catalogados:** se mantiene la confirmación explícita de la publicación (ADR 0008), aunque reduzca la propuesta en series catalogadas. La utilidad se mide también en ese caso.
2. **Elegir publicación marca el archivo** (comportamiento vigente de `/elegir`), como única excepción a «no se añade un archivo corregido que no haya marcado».
3. **Dos reglas de elegibilidad distintas** (C6): la propuesta inicial es más estricta que «Marcar todos».
4. **Recargar descarta lo no guardado** y vuelve a la propuesta inicial (C1).
5. **«Publicación» en el glosario**: se amplía su contexto en vez de cambiar el término en el asistente.

## Cómo se trabaja: SDD + TDD

Tramitar la historia con el [pipeline agéntico del repositorio](../../.agentic/README.md), según el [ADR 0027](../adr/0027-pipeline-ingenieria-local.md). El operador fija la base Git, el alcance editable, el contexto de lectura y los controles en el manifiesto; ni la política ni el oráculo de prueba quedan editables por los agentes. Usar `HIGH_ASSURANCE` con riesgo `ui`: aprobación humana de la SPEC antes de programar, revisión independiente de QA, SecOps y UI/UX sobre el mismo SHA, y aprobación separada del candidato. No se transfieren fuentes privadas a un proveedor sin aislamiento verificado y autorización explícita.

Después de aprobar la SPEC: `test:` con el rojo acreditado por el fallo funcional esperado (no por un fallo de infraestructura), implementación mínima hasta verde y `refactor:` solo con la suite en verde. Las pruebas **nuevas** deben fallar en el commit `test:`; las de **regresión** fijan un comportamiento vigente que la historia no debe romper, pasan desde el principio y se declaran así en el manifiesto (no cuentan como rojo). Los controles funcionales aislables se ejecutan en el pipeline; las pruebas con PostgreSQL real y el recorrido de navegador que requieran servicios se ejecutan aparte por el operador contra el mismo SHA y se adjuntan con comando y resultado, sin contarlas como checks internos. Si cambia un criterio, se revisa primero esta especificación.

### Pruebas nuevas (rojo esperado)

| Criterio | Prueba prevista y comprobación |
|---|---|
| C1, C6 | `test_abrir_prepara_solo_los_claros_y_no_escribe`: una carpeta con claros y con falta de número, número escrito por la persona, repetidos normalizados (uno de ellos bloqueado), conflicto editorial, destino ocupado y publicación que requiere elección; solo los claros entran en la propuesta; BD y disco intactos. |
| C1 | `test_conflicto_de_grupo_no_prepara_ninguno`: con una señal de grupo de severidad `conflicto`, nada se propone y los archivos siguen marcables a mano. |
| C1 | `test_la_propuesta_refleja_la_segunda_evaluacion`: desaparece o cambia un candidato entre las dos evaluaciones; recuento y propuesta finales no lo incluyen y se explica. |
| C1 | `test_abrir_sin_candidatos_evalua_una_vez`: cuenta las llamadas a `previsualizar`: dos con candidatos, una sin ellos, una con varias páginas. |
| C1 | `test_recargar_vuelve_a_la_propuesta_inicial_sin_escribir`: tras quitar un archivo (sin guardar), un `GET` con `preparar=1` vuelve a proponerlo y no escribe. |
| C2 | `test_resumen_arriba_dudas_visibles_y_lista_plegada`: recuento, destino, archivo→número, creación anunciada y única acción principal; casos mixto, sin listos y vacío; cuenta ≤ 50 palabras visibles antes del botón principal con el ejemplo de C2. |
| C2 | `test_resumen_rotula_carpeta_y_serie_y_concuerda_en_singular`: cabecera con «Carpeta:» y «Serie:», la serie con año también en «Se vincularán con…» y en la frase bajo el botón, y «este archivo quedará vinculado» con un solo archivo; en una sola página el total va tras la carpeta. `test_alcance_de_varias_paginas_dice_esta_pagina`: con varias páginas sigue «Esta página: archivos …». (Revisión 4.) |
| C2 | `test_quitar_un_propuesto_lo_pone_fuera_de_esta_vinculacion`: con `propuestos`, el archivo quitado sale en «Fuera de esta vinculación» y no en «por revisar»; un `propuestos` manipulado solo cambia el grupo pintado, no el token. |
| C3 | `test_actualizar_respeta_exclusiones_incluso_con_seleccion_vacia`: quitar un claro, corregir una duda sin marcar y actualizar; no se añade ninguno, el corregido sale como «Sin marcar» y el editor no lleva token ni botón de confirmar. Parametrizar HTMX y formulario normal. |
| C3 | `test_elegir_publicacion_marca_y_quitarla_desmarca`: fija la excepción de C3 sobre el editor nuevo. |
| C3 | `test_fallo_al_actualizar_no_deja_confirmar_lo_anterior`: un `/revisar` que falla (grupo desaparecido, cursor inválido) no devuelve token ni formulario de confirmación. |
| C3 | `test_editor_rutas_vista_y_foco`: `vista=editor` sin `foco`, con `foco` válido (lleva `autofocus` en esa fila) y con `foco` ajeno (se ignora); `vista` desconocida da el resumen; el formulario del editor no lleva `change` en `hx-trigger`. |
| C3 | `test_revisar_y_actualizar_con_teclado` (navegador, lo ejecuta el operador): orden de foco al abrir una fila, volver al resumen y recibir un fallo de actualización; recuentos anunciados en `role="status"`. Revisar a 360 y 1280 px. |
| C3 | `test_editor_sin_foco_enfoca_su_titulo`: «Cambiar selección» da `autofocus` al título del editor; con `foco` válido o con aviso, el título no lo lleva. (Revisión 4.) |
| C3 | `test_editor_advierte_una_vez_y_guarda_al_final`: la tarjeta de contexto no repite la serie en prosa, la advertencia de la última revisión sale una vez, «Última revisión:» de cada fila es solo para lectores de pantalla y los botones de guardar siguen a «Actualizar propuesta». (Revisión 4.) |
| C3 | `test_intro_en_un_numero_actualiza_la_propuesta`: el primer botón de envío del editor es `vista=resumen`, sin parada de tabulación, antes de «Marcar todos», «Quitar» y la paginación, y lleva `aria-hidden="true"`. (Revisiones 3 y 4.) |
| C4 | `test_carpeta_paginada_no_se_prepara`: 101 archivos, dos con el mismo número en páginas distintas; no hay propuesta, aparece el texto de varias páginas y los marcables salen como «Sin marcar». |
| C4 | `test_reanudar_y_volver_del_resultado_no_preparan_otra_vez`: con borrador guardado se ofrece «Reanudar revisión» y no se prepara; reanudar conserva la selección parcial y el número corregido; volver del resultado no marca otros archivos. Cubrir también la recuperación de cursor inválido. |
| C6 | `test_marcar_todos_vive_en_el_servicio_con_su_regla_vigente`: los casos de U20 dan el mismo resultado llamando a `elegibles_para_marcar_todos`; el router ya no define `elegir_para_marcar_todos`. |

### Pruebas de regresión (verde desde el principio)

| Criterio | Prueba prevista y comprobación |
|---|---|
| C1 | `test_los_enlaces_de_vuelta_del_resultado_no_preparan`: ninguna plantilla del resultado (inmediato o guardado) enlaza la revisión con `preparar`. (Revisión 3.) |
| C4 | `test_marcar_todos_en_pagina_no_firma_filas_de_otra`: con 101 archivos, la acción explícita en la primera página no firma filas de la segunda. |
| C5 | `test_confirmar_procesa_solo_lo_mostrado_y_explica_los_cambios`: con dos claros y una duda, uno de los claros deja de ser válido antes de confirmar; se vincula solo el otro, el resultado lo explica y no cambian nombres, rutas ni bytes. Reenviar no repite la escritura. |
| C1–C5 | La suite vigente de U20 y del asistente (`tests/test_asistente_vinculacion*.py`) sigue en verde, salvo las aserciones que esta especificación cambia a propósito (apertura con `preparar=1`, `hx-trigger` del editor), que se listan en la PR con su motivo. |

**Comprobación de utilidad.** Se mide el número de activaciones (clics o pulsaciones de tecla sobre controles) desde que se elige la serie hasta que se confirma lo listo, en tres casos, contra la versión vigente: (a) carpeta de una página, serie sin números catalogados y propuesta mixta; (b) la misma carpeta con la serie catalogada; (c) una carpeta paginada. Objetivo provisional para (a): **una** activación (el botón «Vincular»), sin marcar cada archivo, abrir el listado ni resolver ninguna duda. En (b) y (c) se registra el resultado sin objetivo, para decidir con datos si hace falta otra historia. No se considera validado con coleccionistas hasta probarlo con personas.
