# Ronda masiva de pruebas de usuario con subagentes — 2026-12-19

> **No es una prueba con personas.** Son 11 sesiones sintéticas, con 11 perfiles de
> interacción, sobre un catálogo 100 % inventado y una instancia aislada de UX Lab. No hay
> reclutamiento, consentimiento, tiempos humanos ni citas de personas: las «citas» de los
> informes de sesión son reconstrucciones de cada perfil. No sustituye U10 (prueba con
> coleccionistas reales) ni la validación en la Pi.

## 1. Qué se probó y cómo

- **Base:** árbol de trabajo `feat/bl-rd1` en `fa260894` con los cambios locales presentes en
  el árbol (selector de tema y pantalla completa del lector). El laboratorio se construyó desde
  ese árbol; no desde `main` ni desde la Pi.
- **Entorno:** UX Lab aislado, con datos sintéticos, sin conexión a fuentes externas, sin
  integraciones de descarga y sin host de copias. No se tocó la biblioteca real ni la Pi.
- **Catálogo:** 17 series, 35 archivos, 5 pendientes, 1 grupo de duplicados, 3 deseos, 1 saga,
  1 lista de lectura y 2 progresos de lectura en curso. Las series y archivos llevan los
  prefijos `UXLAB-`/`AUDIT`; son datos de laboratorio y no se cuentan como defecto.
- **Método:** se lanzaron 11 subagentes como participantes sintéticos independientes. Cada uno
  recibió un perfil, un viewport, un modo de interacción y 5–6 tareas. Usaron un navegador real
  (Chromium) con sesiones separadas y leyeron capturas, texto y árbol accesible. No leyeron el
  código de la aplicación. El trabajo de campo fue de solo lectura: no confirmaron asignaciones,
  borrados, descargas ni ajustes. El laboratorio se construyó y verificó después por quien
  coordina, con una comprobación controlada de los hallazgos que podían ser artefactos.
- **Evidencia:** las capturas mínimas están en
  [`auditoria-ux-masiva-2026-12-19/`](auditoria-ux-masiva-2026-12-19/). Las transcripciones de
  las 11 sesiones no se versionan; este informe resume lo observado y señala los descartes.

| Perfil (sesión) | Vista y modo | Tareas |
|---|---|---:|
| Marta, no técnica, una mano (`s5`) | 390×844, táctil | 5 |
| Dani, administrador doméstico (`s4`) | 1280×800, ratón | 5 |
| Solo teclado (`s3`) | 1280×800, teclado | 5 |
| Baja visión / reflow (`s6`) | 640×400, ratón | 6 |
| Primer contacto (`s8`) | 1280×800, ratón | 6 |
| Lector (`s7`) | 390×844, táctil | 5 |
| Coleccionista con filtros (`s9`) | 1280×800, ratón | 6 |
| Operador (`s10`) | 1280×800, ratón | 6 |
| Bibliotecario (`s13`) | 1280×800, ratón | 6 |
| Una mano a 360 (`s14`) | 360×800, táctil | 6 |
| Cauteloso (`s12`) | 1280×800, ratón | 6 |

## 2. Hallazgos priorizados

Severidad: **A** induce un error o bloquea; **M** fricción clara o texto incorrecto; **B**
pulido. La ronda deja **24 hallazgos consolidados**: 3 A, 14 M y 7 B. Las tarjetas nuevas son
U22–U29; las existentes se indican con su ID. Los B quedan como observaciones sin tarjeta salvo
que refuercen una historia abierta.

### Altos

- **H-01 · Ficha de serie: la acción de lectura tapa el resumen y a 320 px hay scroll
  horizontal (A).** A 360, 390 y 1280 px el botón «Continuar el #1 (pág. 2)» y el resumen que le
  sigue se solapan 6 px; a 320 px los chips de número llegan a 347 px y la página mide 348 px
  (`scrollWidth` 348 / `clientWidth` 320). Capturas:
  [360 px](auditoria-ux-masiva-2026-12-19/ficha-serie-360.jpg) y
  [320 px](auditoria-ux-masiva-2026-12-19/ficha-serie-320.jpg). → **U22**.
- **H-02 · El panel «Más» deja enlaces fuera de pantalla en una ventana baja (A).** A
  640×400 el panel de 8 entradas se ancla a la barra y se sale por arriba; «Biblioteca» no se ve
  pero sí recibe foco al tabular. Captura:
  [menú a 640×400](auditoria-ux-masiva-2026-12-19/menu-mas-640x400.jpg). → **U23**.
- **H-03 · Las copias sin registro se presentan como «falló» y el bloque promete que las copias
  nocturnas siguen funcionando (A).** Con los ficheros de estado ausentes, `/estado` dice «La
  última copia falló» y «La última comprobación de restauración falló», mientras el bloque de
  copias dice «Hacer copias desde aquí no está activado… Las copias de cada noche siguen
  funcionando». Captura:
  [Estado, copias](auditoria-ux-masiva-2026-12-19/estado-copias.jpg). → **U24**.

### Medios

- **H-04 · «Atención» mezcla una VPN desconocida con fallos reales y no enlaza al detalle.**
  El resumen superior no dice qué es error y qué es falta de dato; hay tres «Detalle técnico»
  con el mismo nombre accesible y el texto remite a «revisa el aviso técnico» sin destino.
  → refuerza **V9**.
- **H-05 · «Actualizar ComicInfo» parece escribir y en realidad abre una vista previa.**
  La pantalla siguiente sí tiene vista previa, cancelar y confirmación; el hallazgo es el
  rótulo de la entrada y la falta de aviso junto a ella. Cauteloso no llegó a esa pantalla;
  se comprobó después. → **U25**.
- **H-06 · Deseados usa una confirmación genérica para «Quitar».** El `confirm` es igual para
  un deseo por buscar y para uno que se está descargando; no dice si la descarga sigue ni que
  la biblioteca no se toca. El mismo deseo aparece como «En cola de descarga» y como
  «Descargando…». → **U25**.
- **H-07 · «Seguir con este número» en Inicio no abre el lector.** Lleva a la ficha del número
  y obliga a un segundo toque; la ficha de la serie sí abre el lector directamente. La sección
  «Continuar leyendo» queda además después del asistente y de las métricas
  (tres desplazamientos a 390×844). → **U27** (el orden no se contrata; ver U27-C05).
- **H-08 · En el lector móvil los controles no se descubren.** Al abrir solo se ve una flecha
  sin texto; el rótulo «Controles» se desvanece a los 6 s aunque no haya interacción; no hay
  pista visible de que el swipe o los laterales pasan página, aunque el gesto existe en
  `lector.js`. Captura:
  [lector](auditoria-ux-masiva-2026-12-19/lector-controles-390.jpg). → **U27**.
- **H-09 · La ficha del número anuncia «Leer» cuando el botón dice «Continuar (pág. N)».**
  La leyenda de archivos y la acción de lectura usan palabras distintas. → **U27**.
- **H-10 · Biblioteca muestra «0% leído · 0 de 2» mientras hay lectura en curso.** La vista
  Lista usa «Números 3» (total de la fuente) y la tarjeta «0 de 2» (terminados de los presentes),
  sin decir qué mide cada cifra. → **U27**.
- **H-11 · En Por revisar, la acción principal puede llevar a 0 carpetas.** Con 5 pendientes y
  0 carpetas con contexto, el botón amarillo «Revisar por carpeta» abre una vista con 0
  carpetas; el camino útil («Ver los pendientes sueltos») es un enlace secundario. La cabecera
  pide «confirma el número» aunque no haya ninguna sugerencia. → **U26**.
- **H-12 · El filtro «Solo con sugerencia» deja una pantalla vacía sin explicar el 5.** Dice
  «NO HAY PENDIENTES CON SUGERENCIA» mientras la barra lateral mantiene el contador 5; no hay
  «0 de 5» ni chip de filtro activo ni un «Quitar filtro» claro. → **U26**.
- **H-13 · Registrar y actualizar prometen lo mismo y se contradicen con el estado.** La
  pantalla de Duplicados ofrece «Buscar archivos sin registrar» y, justo después, «Actualizar la
  biblioteca»; la entradilla dice «Antes de meter tu colección en el catálogo» aunque la
  biblioteca ya esté registrada, y «Todavía no se ha actualizado» convive con una revisión del
  disco del mismo día. → **U28**.
- **H-14 · Ajustes no permite ver el conjunto.** No hay un «0 de 11 fuentes activas»; activar
  Comic Vine exige marcar una casilla y guardar en otra tarjeta; cada tarjeta tiene su propio
  «Guardar» y el aviso «solo esta tarjeta» se repite. El índice «Ir a una sección» son enlaces
  de ~19 px en móvil. → refuerza **V10**.
- **H-15 · Duplicados promete «liberar bytes» cuando apartar no los libera todavía.** Las
  copias van a una cuarentena en la misma biblioteca y no se borran solas; queda por explicar
  que apartar libera la vista, no el disco, y que vaciar la cuarentena es otro paso. Tampoco se
  explica «misma obra» frente a «mismo tebeo» y la frase «solo mira» no acota que apartar sí
  mueve. → refuerza **V11**.
- **H-16 · El aviso legal conserva marcadores y jerga de implementación.** `/legal` aún muestra
  `[tu-email@ejemplo.com]`, `[tu ciudad, España]`, `legal_acknowledgments`, `accepted_at`,
  `append-only` y `OCTA-E3`/`OCTA-E4` en el cuerpo visible. → **U29**.
- **H-17 · El vocabulario sigue mezclando conceptos.** Duplicados dice «catálogo» y
  «colección»; «Sagas en orden» se presenta como «Listas de lectura» y habla de «arco»;
  «revisar» nombra la cola de pendientes, la auditoría y la comprobación de un fichero; la
  cola alterna «pendiente», «archivo», «tebeo» y «publicación». → refuerza **U18**.

### Menores

- **H-18 · «Más» no se cierra al tocar fuera** y el disparador no aparece como botón con
  `aria-expanded` en el árbol. Se conserva `details` nativo en U23; esto queda como observación
  para una futura revisión de interacción, no como requisito de U23.
- **H-19 · El selector de tema no muestra la palabra «Tema».** Se ve un icono y «Sistema»; en
  la rama de tema manual conviene que la etiqueta visible no se confunda con el estado del
  sistema.
- **H-20 · Teclado en Biblioteca:** dos enlaces de salto consecutivos al mismo destino, y
  tarjetas cuyo enlace se anuncia con progreso y metadatos y suma hasta cinco paradas. Refuerza
  **U11/U12**.
- **H-21 · El panel de filtros queda abierto tras aplicar** y tapa los resultados; el foco sigue
  dentro. Refuerza **U11**.
- **H-22 · Menores de búsqueda:** «Recientes/Antiguas» no dice que ordena por año y la búsqueda
  «Faro» incluye «Diario de un Farolero» sin resaltar la coincidencia.
- **H-23 · Listas:** «Crear lista» e «Importar» ocupan la mayor parte de la pantalla antes de
  «Tus listas».
- **H-24 · Inicio no define el producto en una frase** y conviven varios accesos que compiten
  con el paso «Toca ahora»; el asistente y los contadores sí se entienden.

## 3. Descartes y comprobaciones

- **Progreso de lectura.** Tres sesiones informaron de que «Continuar» abría una página distinta
  o de que salir retrocedía el progreso. Se atribuyó a que las 11 sesiones compartían la misma
  BD y varias leían el mismo número a la vez. Una comprobación aislada con el progreso fijado a
  2 y luego a 3 mostró etiqueta y lector coherentes, y que salir sin avanzar conserva la página.
  No se cuenta como hallazgo.
- **Direcciones `127.0.0.1`.** El compositor de UX Lab no pasa las URLs del Compose de producción;
  el Compose de producción ya define `host.docker.internal`. No se cuenta como defecto del
  producto. Se anota como diferencia del laboratorio.
- **Falta de confirmación en «Actualizar ComicInfo» y «Buscar ahora».** Las dos acciones abren una
  vista previa/confirmación; no se escriben ni se descargan archivos al primer clic. Se conserva
  la observación de rótulo y contexto (H-05) y se descarta la de ausencia de confirmación.
- **El buscador de Descubrir no tiene botón visible.** Es un campo con `hx-get` que busca al
  escribir; no se cuenta como ausencia de control.
- **Alcance de accesibilidad**: no se evaluaron contraste, zoom real ni lector de pantalla real.
  Las sesiones de teclado y baja visión usan árbol accesible y viewport, no tecnología asistiva
  de persona.

## 4. Lo que funcionó bien

- La base de teclado está cuidada: «Saltar al contenido» funciona, el foco es visible, el orden
  sigue la pantalla, no hay trampas y el foco sobrevive a los intercambios HTMX de filtros y a
  la actualización de Estado.
- Búsqueda, filtros, orden y URL conservan el estado; los contadores globales cuadran entre
  menú, Inicio, Por revisar, Sueltos y Deseados.
- Duplicados distingue bien «mirar» de «actuar» en la cabecera y en la vista previa; la
  cuarentena es reversible, no preselecciona copias y explica qué se aparta. La confirmación de
  «Ignorar» dice qué deja de verse, que el archivo no se toca y cómo recuperarlo.
- Las pantallas de solo lectura lo dicen: Sueltos, Vistas y Duplicados; las garantías de no
  mover/renombrar van junto a las acciones principales en varios sitios.
- El lector conserva nombres accesibles en los controles ocultos; «Opciones» agrupa zoom,
  página y ajustes con texto llano.
- El alta manual de Descubrir pide lo mínimo, no inventa datos y avisa de que no crea nada hasta
  confirmar.
- No hubo errores de consola ni peticiones fallidas en las sesiones, salvo un aviso transitorio
  de htmx al buscar en Biblioteca, sin efecto visible.

## 5. Backlog y SDD/TDD

Las tarjetas **U22–U29** están en la [Épica U](../BACKLOG.md#ampliación-de-la-épica-u-ronda-masiva-con-subagentes-2026-12-19)
y cada una enlaza a su especificación:

- [U22 — ficha de serie sin solape](especificacion-U22-ficha-serie-sin-solape.md)
- [U23 — menú «Más» en ventanas bajas](especificacion-U23-menu-mas-visible.md)
- [U24 — copias sin registro](especificacion-U24-copias-sin-registro.md)
- [U25 — acciones con vista previa y efecto](especificacion-U25-acciones-con-efecto.md)
- [U26 — Por revisar, acción principal](especificacion-U26-por-revisar-accion-principal.md)
- [U27 — leer y continuar](especificacion-U27-leer-y-continuar.md)
- [U28 — registrar o actualizar](especificacion-U28-registrar-o-actualizar.md)
- [U29 — aviso legal](especificacion-U29-aviso-legal.md)

Cada especificación tiene un contrato con criterios C01… y una prueba prevista por criterio. El
orden de trabajo es el de CLAUDE.md §9: **spec aprobada → test rojo por el motivo esperado →
implementación mínima → refactor**. Las tarjetas U22–U29 se programaron en la corrección del
2026-12-20 (ver §7). Los hallazgos que ya tienen tarjeta abierta se añadieron como evidencia a
V9, V10, V11, U18 y U11/U12 en la misma sección del backlog, sin crear filas duplicadas.
H-18, H-22, H-23 y H-24 quedan como observaciones de prioridad baja, con el motivo indicado;
H-19 se corrige en el árbol local de tema manual, fuera de esta serie de commits, porque era
condición previa a fusionar esa rama.

## 6. Límites

- No hay usuarios reales, muestra probabilística, tiempos fiables ni calibración humana.
- Una sola instancia y un solo sistema de datos; las sesiones compartieron la BD. Los resultados
  de estado (progreso, contadores de auditoría) se tomaron como instantáneas y se comprobaron
  aparte cuando podían ser artefacto.
- No se probaron fuentes externas activas, descargas, copias reales, restauración ni la
  actualización del host. Muchos hallazgos describen un estado sin configurar o sin host de
  operaciones, que es válido pero no representa una instalación ya puesta en marcha.
- No se probó iPhone/Safari, lector de pantalla real, zoom real al 200 % ni dispositivos
  físicos. 640×400 es una aproximación de reflow; 360/390 son viewports emulados.
- No se validó el aspecto visual de contenido real (las portadas y páginas del laboratorio son
  sintéticas), ni el rendimiento de una biblioteca grande.
- La rama incluye cambios locales de tema y lector; estas conclusiones corresponden a ese
  árbol, no a `main` ni a la Pi.

## 7. Correcciones y verificación (2026-12-20)

Se implementaron U22–U29 y los hallazgos H-04, H-14 (la parte de presentación), H-15, H-17
(cierre de «catálogo»/«arco» y de la revisión como actualización), H-20 y H-21. Las
especificaciones y el backlog recogen el mecanismo y las pruebas. H-19 se corrige en el árbol
local de tema, fuera de esta serie de commits. Quedan como observaciones de
prioridad baja H-18, H-22, H-23 y H-24, y la unificación en una sola tarjeta de activación y
credencial de Comic Vine/Metron (V10).

**Verificación de layout.** Con la app ejecutando este árbol y una base sintética (una
serie, tres números, tres archivos, una lectura en curso), Chrome headless midió:

- **U22**, a 320, 360, 390 y 1280 px: hueco entre la acción de lectura y el resumen de 8 px,
  `scrollWidth == clientWidth` y ningún `.chip-previa-lista` desbordado.
- **U23**, a 640×400: el panel «Más» queda en `top=20`, `bottom=340`, con
  `max-height: 320px`, `overflow-y: auto`; las 8 entradas son alcanzables y la última queda
  dentro del panel. A 360×568 y 390×844 tampoco hay desborde horizontal y el panel queda dentro
  del viewport.

**Pruebas dirigidas.** El grupo amplio de regresión (plantillas, CSS 320/contraste, Ajustes,
Biblioteca, Por revisar, Duplicados, Estado/copias, Deseados, lector Python/JS, Inicio, legal,
registro incremental y temas) dio **1271 passed**. Además pasaron los grupos con Postgres real:
149 de navegación/por revisar/archivo preferido/Inicio, 99 de aceptación y registro progresivo,
38 de registro de biblioteca, 5 de Inicio y 2 de orden/lectura en curso; 76 de Biblioteca y JS,
108 de series y 81 de Biblioteca/progreso. En la ventana de la corrección no se ejecutó la suite
completa; los grupos afectados quedaron en verde.

## 8. Verificación del árbol de la ronda (2026-12-22)

Se ejecutó la suite completa en dos pasadas como CI, en un contenedor con `git`, `jq`, `procps`,
Docker/Compose y cliente PostgreSQL 15, como usuario no root, con `CI=true` y `sudo` sin
contraseña. Esta pasada se hizo antes de integrar con `main`; la integración y su verificación
están en el apartado 9. La pasada unitaria se ejecutó sobre `8d646526`; la de PostgreSQL, sobre
`b9329d53`, que solo difiere por el orden de imports de `8d646526` (sin efecto de comportamiento).
El único cambio posterior en ese árbol es documentación.

- **Unitaria, sin `TEST_DATABASE_URL`:** 10.252 passed, 1 failed, 2.457 skipped, 377 subtests
  en 14:40. `ci_rar_real.py` en verde, sin pruebas RAR real saltadas. El fallo es
  `test_lector_rar::test_m1_la_memoria_del_lector_tiene_tope_y_se_mata_el_grupo`, que se
  reproduce en `fa260894` en el mismo contenedor y no corresponde a ficheros tocados por la
  ronda. En una pasada anterior apareció además, de forma intermitente,
  `test_ensayo_f1bis_arnes::TestElCorteTerminaElGrupoEntero::test_lider_muere_con_term_y_un_hijo_lo_ignora`;
  en esta pasada final no se reprodujo.
- **PostgreSQL real, ficheros con `TEST_DATABASE_URL`:** 2.654 passed, 0 failed, 0 skipped en
  36:08; `ci_postgres.py` en verde. La base `zascarr_test` se recreó y la ejecución usó
  `USER=runner`.
- **Regresión dirigida** de asistente y vinculación: 405 passed en 6:16.
- **Lint:** `ruff check src/`, `ruff check --select S src/` y
  `scripts/auditar_css.py --strict` en verde.

La primera pasada de PostgreSQL en este árbol detectó cinco fallos en
`test_formato_revision_pg`, ya presentes en `fa260894`: las pruebas de BL-ASIS1 seguían
esperando el editor anterior a BL-RD1 y el resumen no mostraba ni conservaba el formato. Se
adaptaron las pruebas al recorrido resumen → editor (`93407e88`) y se corrigió el resumen
(`b9329d53`).

## 9. Integración con main y verificación final (2026-12-22)

La rama se integró con `origin/main` en `6e41688c`; `main` estaba 661 commits por delante de
`fa260894`. Se resolvieron 14 conflictos. Se adoptaron las soluciones que `main` ya tenía: la
adaptación de `test_formato_revision_pg`, el resumen con el formato, el destino al lector de BL-UX4
(`ContinuarLeyendo.destino`) y la regla de solape de BL-UX18. Los commits locales de formato se
conservan en el historial, pero el árbol final sigue la versión de `main`.

Se aplicó U26 sobre la nueva estructura de Por revisar (cabecera y «Más formas de revisar» de
BL-UX10 R4): la acción principal diferida sigue decidiendo entre carpetas y sueltos, y el filtro
vacío conserva «0 de N», el chip y «Quitar filtro». Se mantuvieron las correcciones de la ronda
que `main` no tenía: H-15/U28 (Duplicados y cuarentena), H-17 (Sagas sin «arco») y U29 (aviso
legal). En `LEGAL.md` se conservó la fila «Investigar con IA» de `main` y se fusionó con U29; la
fecha queda en 22 de diciembre de 2026 y la revisión del PO y del marco legal sigue pendiente.
`biblioteca-filtros.js` se dejó en 150 líneas (tope de ADR 0033) condensando H-21.

**Verificación sobre `6e41688c`** (el único cambio posterior es documentación):

- **Unitaria, sin `TEST_DATABASE_URL`:** 12.108 passed, 2 failed, 2.600 skipped, 11 xfailed,
  379 subtests en 12:03. `ci_rar_real.py` en verde. Los fallos son
  `test_lector_rar::test_m1_la_memoria_del_lector_tiene_tope_y_se_mata_el_grupo` y
  `test_ensayo_f1bis_arnes::TestElCorteTerminaElGrupoEntero::test_lider_muere_con_term_y_un_hijo_lo_ignora`;
  ambos se reproducen en `fa260894` en el mismo contenedor y no corresponden a la integración.
- **PostgreSQL real, ficheros con `TEST_DATABASE_URL`:** 2.876 passed, 0 failed, 0 skipped en
  31:53; `ci_postgres.py` en verde. La base `zascarr_test` se recreó y la ejecución usó
  `USER=runner`.
- **Lint:** `ruff check src/`, `ruff check --select S src/` y
  `scripts/auditar_css.py --strict` en verde.

No se incluyen en esta integración los cambios locales de tema y lector (H-19); van en su rama
aparte.
