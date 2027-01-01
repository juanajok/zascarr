# Ronda masiva de pruebas de usuario con subagentes — 2026-12-28

> **No es una prueba con personas.** Son 11 sesiones sintéticas, con 11 perfiles de
> interacción, sobre un catálogo 100 % inventado y una instancia aislada de UX Lab. No hay
> reclutamiento, consentimiento, tiempos humanos ni citas de personas: las «citas» de los
> informes de sesión son reconstrucciones de cada perfil. No sustituye U10 (prueba con
> coleccionistas reales) ni la validación en la Pi.

## 1. Qué se probó y cómo

- **Base:** rama `feat/ux-auditoria-2026-12-28`, creada desde `origin/main` en `246d83b5`.
  Árbol limpio: esta ronda no parte de los cambios locales de tema y lector de la otra rama.
  La imagen de la app se construyó desde ese árbol; la instancia no se conectó a la Pi, a
  fuentes externas, a clientes de descarga ni a un host de copias.
- **Entorno y catálogo:** UX Lab aislado con 17 series, 39 números, 35 archivos vinculados,
  5 pendientes, 1 grupo de duplicados, 4 deseos, 2 colecciones, 3 listas de lectura, 1 saga,
  2 búsquedas guardadas, 1 propuesta de mejora y 3 progresos de lectura. Los prefijos `UXLAB-`
  y `AUDIT-`, el catálogo y las portadas son sintéticos y no se cuentan como defectos.
- **Método:** 11 subagentes como participantes independientes, cada uno con un perfil, un
  viewport, un modo de interacción y 5–6 tareas. Usaron un navegador real (Chromium), con
  sesiones y contextos separados, y leyeron capturas, texto y árbol accesible. No leyeron el
  código de la aplicación. El guardián del laboratorio bloqueó las escrituras; no se
  confirmaron asignaciones, borrados, descargas ni ajustes. El coordinador construyó y
  verificó el laboratorio, revisó los hallazgos que podían ser artefactos y contrastó los
  casos dudosos con el código y con comprobaciones dirigidas.
- **Evidencia:** las capturas seleccionadas están en
  [`auditoria-ux-masiva-2026-12-28/`](auditoria-ux-masiva-2026-12-28/). Las transcripciones
  completas de las 11 sesiones no se versionan; este informe resume lo observado y señala los
  descartes.

| Perfil (sesión) | Vista y modo | Tareas | Hallazgos |
|---|---|---:|---:|
| Marta, lectora no técnica, una mano | 390×844, táctil | 5 | 8 |
| Dani, administrador doméstico | 1280×800, ratón | 6 | 8 |
| Solo teclado | 1280×800, teclado | 5 (3 ejecutadas) | 4 |
| Baja visión / reflow | 640×400, ratón | 6 | 6 |
| Primer contacto | 1280×800, ratón | 6 | 11 |
| Lector | 390×844, táctil | 5 | 4 |
| Coleccionista con filtros | 1280×800, ratón | 6 | 7 |
| Operador | 1280×800, ratón | 6 | 6 |
| Bibliotecario | 1280×800, ratón | 6 | 4 |
| Una mano a 360 px | 360×800, táctil | 6 | 6 |
| Cauteloso | 1280×800, ratón | 6 | 7 |

La sesión de teclado llegó al límite de 80 pasos con la tarea 3 parcial y no ejecutó las
tareas 4–5. Los demás perfiles completaron su recorrido.

## 2. Hallazgos

La ronda anotó **71 hallazgos de sesión**: 4 de nivel **A**, 34 **M** y 33 **B**. Varios
perfiles repiten la misma causa; el informe los agrupa por problema. Las tarjetas nuevas son
**U30–U43**; el resto queda como observación o descarte con su motivo.

### Altos

- **H-25 · Biblioteca contradice a la ficha: «En tu biblioteca» muestra el total de la fuente
  (A).** La vista Lista decía «4» en «En tu biblioteca» para una serie con 4 números de la
  fuente y 3 archivos; la ficha decía «3». La tarjeta de lectura repetía el problema (0 de 4
  en Biblioteca y 0 de 3 en Inicio). Captura:
  [lista](auditoria-ux-masiva-2026-12-28/biblioteca-lista-total.jpg). → **U30**.
- **H-26 · La vista previa de organizar no avisa de una copia idéntica (A).** El primer
  pendiente era una copia exacta de un número ya vinculado. «Ver antes de organizar» mostraba
  destino, nombre final y la garantía de no reemplazar, pero no que el contenido ya estaba en
  la biblioteca. Captura:
  [vista previa sin aviso](auditoria-ux-masiva-2026-12-28/previa-duplicado.jpg). → **U31**.
- **H-27 · No hay filtro de género (A).** «Ciencia ficción» y «Misterio» solo se encontraban
  por etiquetas concretas o colecciones; el panel no ofrecía género, aunque la ficha lo muestra.
  Captura: [panel de filtros](auditoria-ux-masiva-2026-12-28/filtros-sin-genero.jpg). → **U36**:
  un campo de texto «Género» que combina con el resto de filtros y no obliga a mantener una
  taxonomía cerrada de nombres que llegan de las fuentes.
- **H-28 · El menú «Más» deja fuera sus últimas entradas a 640×400 (A informado).** No se
  reproduce: el panel tiene `max-height: 320px`, `overflow-y: auto` y las 8 entradas son
  alcanzables con rueda y teclado; la sesión hizo la rueda sobre el fondo, no sobre el panel.
  Se queda como observación de descubribilidad (sin indicador visible de scroll), no como
  enlace inalcanzable.

### Medios

- **Deseados inventa un total de 8** en el contador de selección cuando hay 4 deseos
  (Marta, Primer contacto, Cauteloso). Captura:
  [0 de 8 con 4 deseos](auditoria-ux-masiva-2026-12-28/deseados-contador.jpg). → **U32**.
- **Escaparate pinta diez enlaces rápidos vacíos** (`·`, `?tradition=`) y **Ajustes muestra
  los valores internos de las tradiciones** (`american`, `franco_belgian`), mientras el propio
  panel de reparto ya las nombra en castellano. Capturas:
  [Ajustes](auditoria-ux-masiva-2026-12-28/ajustes-tradiciones.jpg) y el árbol de accesibilidad
  del paso 13 de Primer contacto. → **U33**.
- **Mejoras ofrece buscar y descargar sin decir que no hay fuente ni cliente (M).** La
  pantalla mostraba una propuesta y dos botones sin el estado que Descubrir, Novedades y
  Deseados sí explican. Captura:
  [Mejoras](auditoria-ux-masiva-2026-12-28/mejoras-fuentes.jpg). → **U34**.
- **Concordancia y jerga en varios textos (M/B).** `_Unsorted` en la tarjeta de especial, «1
  pendientes» en tarjetas de carpeta y asistente, «1 deseados sin resultados» en el nombre
  accesible, «Te faltan 1» en Completitud, «peticiones suyas», y la ayuda de Deseados/lector
  que no mencionaba blogs/RSS o los lados de la pantalla. Capturas:
  [`_Unsorted`](auditoria-ux-masiva-2026-12-28/pendiente-unsorted.jpg),
  [carpetas](auditoria-ux-masiva-2026-12-28/carpetas-singular.jpg) y
  [Completitud](auditoria-ux-masiva-2026-12-28/completitud-singular.jpg). → **U35**.
- **El estado de versión remitía al instalador** para saber la versión aunque el pie ya la
  mostraba; se corrigió en U35 junto con el texto local del poll.
- **La vista Lista usaba dos denominadores** para la misma serie; es la misma causa que H-25
  y se cerró en U30.

### Observaciones que no se convierten en tarjeta en esta ronda

- **Filtros (M):** «Cerrar filtros» queda pegado al pie del panel y tapa campos al abrirlo;
  las etiquetas con espacios no se pueden filtrar; el aviso de etiqueta desconocida remite a
  una «lista» que no está a mano; el recuento de etiquetas omite los demás filtros. El pie
  fijo y la frase exacta de etiquetas son decisiones de UXA-08/BL-ETQ1b; los otros dos son
  limitaciones de la sintaxis de etiquetas. Los botones «Añadir»/«Sin» de la nube y el nombre
  de una búsqueda guardada que no queda visible como filtro activo son mejoras menores. Se
  retoman si se toca el panel o se acuerda un cambio de contrato.
- **Teclado (M):** U40 hace visible el foco al aterrizar en el contenido y U41 lleva el foco a
  los resultados al buscar con Intro. Queda como observación que una navegación completa no
  coloque el foco en el contenido; eso exige una decisión global de navegación/ADR.
- **Ficha y tarjetas (M/B):** la barra de secciones es una fila desplazable en móvil, el
  pie de filtros es fijo a propósito y los títulos largos usan elipsis; se conservan como
  decisiones de maquetación. Quedan como observaciones los títulos de Inicio, «17 series
  catalogadas» cortado, el campo de número sin etiqueta visible y la acción de favoritos solo
  al enfocar.
- **Inicio y Ajustes (M/B):** no hay una frase de qué es ZascArr antes de las cifras; Ajustes
  no distingue qué es opcional o primero; no hay entrada de Ayuda; los campos de seguridad no
  aclaran cuándo son necesarios; las tarjetas de Ajustes se estiran y dejan paneles vacíos.
  U42 ya muestra la etiqueta «Tema»; el resto son decisiones de producto/IA.
- **Mejoras (B):** U38 explica la escala de calidad y las semillas y muestra el archivo actual;
  U39 resuelve la copia actual de las propuestas antiguas sin `file_id` sin migrar datos. El
  formato del tamaño en MB y otros metadatos de la descarga quedan como detalle menor.
- **Duplicados (M):** el texto de «enlace duro» menciona la cuarentena correctamente: el
  servicio mueve las copias sobrantes a la cuarentena y publica el enlace; la sesión lo
  interpretó al revés. La consecuencia sobre el vínculo al apartar una copia no se pudo
  comprobar porque el guardián bloqueó la vista previa; no se cambia a ciegas.
- **Otras (B/M):** el estado de lectura de un número en la ficha se muestra solo con un icono;
  la lista principal de Por revisar no indica suelto/carpeta; «Abrir en
  Por revisar» de sueltos no lleva al pendiente concreto; la tarjeta de faltantes no enlaza
  con el filtro; «Solo con sugerencia» mantiene la sugerencia de baja confianza en «Otras
  opciones» (BL-UX10); «Novedades» atribuye datos a Norma/Panini que no aparecen como fuentes
  en Ajustes; y la barra inferior llama «Revisar» a «Por revisar» (rótulo corto conocido).
- **Conocidos sin cambio:** Sagas no está en el menú «Más» (BL-UX12/F4) y «Continuar
  leyendo» está debajo de dos pantallas (U27-C05); la elección de otra carpeta de biblioteca
  es una capacidad/decisión de producto, no un defecto de esta ronda.

## 3. Descartes y comprobaciones

- **Menú «Más» a 640×400.** Comprobación directed en Chromium: el panel mide 444 px de
  contenido, 314 px de alto visible, `max-height: 320px` y `overflow-y: auto`; con la rueda
  sobre el panel y con foco de teclado se alcanzan las 8 entradas. El panel no bloquea la
  navegación. Se descarta el A; queda como mejora de descubribilidad.
- **Progreso de lectura y estado compartido.** Las sesiones compartieron la misma BD y varias
  leían a la vez. Las diferencias de progreso entre pantallas que se atribuyeron a una
  recarga se contrastaron con el alta de la ronda y no se cuentan como defecto; el
  denominador real sí era un defecto (U30).
- **«Sin configurar» inconsistente en Deseados.** El estado visible de cada deseo depende del
  último motivo que guarda el ciclo en segundo plano; el laboratorio no esperó a que el ciclo
  recorriera los cuatro deseos. La función de causa es consistente; no se cuenta como defecto
  de la UI.
- **Deseados y fuentes apagadas.** El laboratorio tiene todas las fuentes y clientes
  apagados; que una serie atribuya su procedencia a Comic Vine es un dato del seed, no una
  contradicción de la pantalla de fuentes.
- **«Solo con sugerencia» y el 62 %.** La especificación BL-UX10 y `UMBRAL_FIABLE = 0.70`
  mantienen la sugerencia no fiable en «Otras opciones»; el filtro «Solo con sugerencia»
  sigue incluyendo cualquier candidata (decisión documentada). No se trata como que la
  sugerencia «falte».
- **Sagas, «Continuar leyendo» y la carpeta de biblioteca.** Son decisiones ya tomadas
  (BL-UX12/F4, U27-C05 y la necesidad de montar y reiniciar para otra raíz); no se vuelven a
  abrir en esta ronda.
- **Duplicados y enlace duro.** El servicio mueve las copias sobrantes a la cuarentena,
  comprueba que estén en la misma montura y publica el enlace; el texto de la vista previa
  que habla de vaciar la cuarentena es correcto. La vista previa de apartar no se pudo
  inspeccionar por el guardián; no se concluye un defecto.
- **Avisos de versión.** El mensaje de versión desconocida ya no remite al instalador; el pie
  de la página sigue mostrando la versión real cuando está disponible.
- **Alcance de accesibilidad.** Las sesiones de teclado y baja visión usan árbol accesible y
  viewport; no se evaluaron lector de pantalla real, zoom real al 200 % ni contraste
  instrumental. 640×400 es una aproximación de reflow.

## 4. Lo que funcionó bien

- La base de teclado conserva el salto al contenido, foco visible y orden coherente; U40 y
  U41 mejoran el aterrizaje y la búsqueda. El tramo sin resolver es la navegación completa.
- Búsqueda, filtros, orden y URL conservan el estado; los chips y la vuelta atrás funcionan.
- El Escaparate, Inicio, Listas/Sagas/Colecciones y la ficha se entienden; los contadores de
  Inicio cuadran y el paso «Toca ahora» guía.
- Deseados explicaba las causas de forma accionable (sin fuente, cliente caído, en espera,
  sin resultados); U34 lleva ese mismo lenguaje a Mejoras.
- Duplicados distingue «mirar» de «apartar», no preselecciona copias y explica la cuarentena;
  el enlace duro tiene vista previa y comprobaciones de montura.
- El lector conserva nombres accesibles, la pista táctil y la navegación por teclado; la
  lista de lectura viaja en la URL, U37 la muestra en la barra y Siguiente en la lista funciona al final.
- Las pantallas de solo lectura lo dicen, y las garantías de no mover ni reemplazar van junto
  a las acciones.

## 5. Backlog y SDD/TDD

Las tarjetas **U30–U43** están en la
[Épica U](../BACKLOG.md#ampliación-de-la-épica-u-ronda-masiva-con-subagentes-2026-12-28) y cada
una enlaza a su especificación:

- [U30 — la Biblioteca cuenta lo que tienes](especificacion-U30-total-en-biblioteca.md)
- [U31 — la vista previa avisa de una copia idéntica](especificacion-U31-previa-duplicado.md)
- [U32 — el contador de Deseados no inventa un total de 8](especificacion-U32-contador-deseados.md)
- [U33 — tradiciones con nombre y Escaparate sin enlaces vacíos](especificacion-U33-tradiciones-en-su-sitio.md)
- [U34 — Mejoras avisa de fuentes y clientes](especificacion-U34-mejoras-estado-de-fuentes.md)
- [U35 — textos sin jerga, en singular y sin remitir al instalador](especificacion-U35-textos-sin-jerga-ni-concordancia.md)
- [U36 — la Biblioteca filtra por género](especificacion-U36-filtro-genero.md)
- [U37 — la barra del lector muestra la lista](especificacion-U37-lista-en-lector.md)
- [U38 — Mejoras explica la calidad y la copia actual](especificacion-U38-mejoras-calidad-y-copia.md)
- [U39 — Mejoras resuelve la copia actual de propuestas antiguas](especificacion-U39-copia-actual-antigua.md)
- [U40 — El destino de «Saltar al contenido» muestra el foco](especificacion-U40-foco-salto-visible.md)
- [U41 — Al buscar con teclado, el foco pasa a los resultados](especificacion-U41-foco-resultados-teclado.md)
- [U42 — El selector de tema muestra la palabra «Tema»](especificacion-U42-etiqueta-tema-visible.md)
- [U43 — Los géneros conocidos se leen y filtran en español](especificacion-U43-genero-en-espanol.md)

Cada especificación tiene un contrato con criterios C01… y una prueba prevista por criterio.
El orden de trabajo es el de CLAUDE.md §9: **spec → test rojo por el motivo esperado →
implementación mínima → verde**. Los hallazgos que no se convierten en tarjeta quedan en §2
con su motivo; no se crean filas duplicadas en el backlog.

## 6. Límites

- No hay usuarios reales, muestra probabilística, tiempos fiables ni calibración humana.
- Una sola instancia y un solo sistema de datos; las sesiones compartieron la BD. Los
  resultados de estado se tomaron como instantáneas y se comprobaron aparte cuando podían ser
  artefacto.
- No se probaron fuentes externas activas, descargas, copias reales, restauración ni la
  actualización del host. Muchos hallazgos describen un estado sin configurar o sin host de
  operaciones, que es válido pero no representa una instalación ya puesta en marcha.
- No se probó iPhone/Safari, lector de pantalla real, zoom real al 200 % ni dispositivos
  físicos. 640×400 es una aproximación de reflow; 360/390 son viewports emulados.
- No se validó el aspecto visual de contenido real (las portadas y páginas del laboratorio
  son sintéticas), ni el rendimiento de una biblioteca grande.
- El teclado no ejecutó las tareas 4–5 por el límite de 80 pasos; esa cobertura queda
  pendiente.

## 7. Correcciones y verificación (2026-12-28)

Se implementaron U30–U42 con sus specs, sus pruebas rojas y la implementación mínima. La
verificación se ejecutó sobre el árbol de la rama. La validación real posterior añadió
U43 (etiquetas y alias de género), en la rama `feat/u43-genero-en-espanol`, pendiente de
revisión:

- **Suite unitaria (sin `TEST_DATABASE_URL`, como usuario no root):** 14.155 passed, 2 failed,
  3.164 skipped, 11 xfailed y 382 subtests en 15:49. Los dos fallos son los mismos ajenos que
  ya documentó la ronda anterior: `test_ensayo_f1bis_arnes` (el hijo que ignora TERM no
  arranca) y `test_lector_rar` (motivo ilegible en vez de demasiado grande). No tocan ficheros
  de esta ronda.
- **PostgreSQL real dirigido:** 177 passed en 2:27 en `test_ultima_lectura_1081_pg`,
  `test_pendientes_previa_pg`, `test_escaparate_pg`, `test_raices_admin_pg`,
  `test_web_carpetas_pg`, `test_asistente_carpetas_pg`, `test_busqueda_series_pg`,
  `test_orden_biblioteca_pg`, `test_filtro_genero_pg` y `test_upgrades_pg`. Incluye las
  pruebas nuevas de U30, U31, U33, U36, U38 y U39 y las de regresión de los módulos tocados.
  Junto a `test_extension_en_mayusculas_pg` y `test_alta_desde_archivo_pg` del `main`
  integrado, el conjunto suma 221 passed en 3:38.
- **Lint y estáticos:** `ruff check src/`, `ruff check --select S src/` y
  `scripts/auditar_css.py --strict` en verde.

Las pruebas de navegador sintético completas no se repitieron después de la corrección; la
comprobación de las pantallas se hizo con las pruebas de servicio/plantilla y con PostgreSQL
real, que ejercitan los mismos contratos. Las observaciones de maquetación/teclado y otras
capacidades de producto quedan fuera de la implementación, con su motivo.

## 8. Despliegue y validación real (2026-12-29)

La PR #1663 se fusionó con squash en `bd922268`; el CI de `main` en ese commit quedó en verde.
Se desplegó en la Pi con `update.sh --rama main` (versión desplegada `bd92226`). El script hizo y verificó el backup
`update_20261229_171546.sql.gz`, aplicó la migración `0056`, reconstruyó la imagen y comprobó
`/api/health` (200, `build_sha` `bd922268…`; base, Transmission, aMule, copia y restauración en
«ok»). La restauración de la copia verificó 50 tablas, 6.219 archivos, 293 series y 4.713
números.

La validación de solo lectura se hizo por SSH, con consultas a PostgreSQL y con los servicios
del contenedor:

- **U30:** 285 series con números; 2 tienen filas de número sin archivo disponible.
  `Absolute Wonder Woman` devuelve `lectura_total=16` (19 filas, 16 disponibles) y
  `Green Lantern` 30 (33 filas, 30 disponibles), coherente con el criterio de la ficha.
- **U36:** la tabla `genres` tiene 17 nombres y solo 5 están enlazados a series. El filtro
  devuelve `AKIRA` con «Sci-Fi» y con «sci_fi», pero **0 series con «Ciencia ficción»**: usa
  `Genre.name` y las series están enlazadas a nombres de la fuente; no usa
  `Genre.name_es`. [U43](especificacion-U43-genero-en-espanol.md) lo aborda en la rama
  `feat/u43-genero-en-espanol` con etiquetas y alias compartidos; queda pendiente de revisión
  y despliegue.
- **U37:** no hay listas de lectura en la base real; no se pudo validar el enlace con una lista
  real. La plantilla desplegada contiene el enlace «Lista «Nombre»».
- **U38/U39:** hay una propuesta pendiente con `file_id` nulo; `listar_mejoras` resuelve como
  archivo actual `SUPERMAN #693.cbr`. Se verifica el caso que motivó U39.
- **U40–U42:** los estáticos servidos contienen `#main:focus` y `porTeclado`; la plantilla
  instalada muestra la etiqueta «Tema» y el enlace de lista del lector.
  `biblioteca-filtros.js` tiene 150 líneas.
- **Límite de la validación:** no se hizo un recorrido visual autenticado: la UI pide
  contraseña y no se dispone de ella en este entorno. Las pantallas se validaron con pruebas
  de servicio/plantilla y con los estáticos servidos; las sesiones de navegador sintético no se
  repitieron.
