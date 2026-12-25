# Benchmark de YACReader — gestión de biblioteca y visor (2026-12-02)

> **Petición del PO (2026-12-02):** revisar el repositorio de YACReader a fondo y ver qué
> funciones de gestión de biblioteca y de visor se pueden adoptar o adaptar.
> **No es una historia:** es un benchmark exploratorio, como el Anexo B de
> [`benchmark-BL-LEC-mercado-lectores-2026.md`](benchmark-BL-LEC-mercado-lectores-2026.md).
> Esa ficha trató YACReader **por notas de versión** («sin probar en vivo»); esta lee su **código**.
> **Insumo, no aprobación** (§13): cada idea propone un resultado; decide el PO.

| Dato | Valor |
|---|---|
| Referencia | [YACReader/yacreader](https://github.com/YACReader/yacreader), `develop` en `5b5c521d` (2026-11-22, `10.5.1-52`; CHANGELOG ya en **10.6.0**) |
| Licencia | GPL-3.0 (`COPYING.txt`). **Solo ideas y contratos; ni una línea de código** (ver «Barrera legal») |
| ZascArr contrastado | `origin/main` `293a68b6` (2026-12-02) |
| Método | Lectura de código, esquema SQLite, pruebas (`tests/`) y CHANGELOG. Lector web (`release/server/docroot/js/webui.js`, 4.298 líneas) leído entero en lo que toca al lector. **Nada ejecutado** salvo el modelo de §4.1 |
| Nivel | Exploratorio (sin matriz ponderada: no hay una historia única que puntuar). Cada candidata que el PO apruebe lleva su ficha nivel 1/2 al refinarse |
| Caduca | 2027-01-31 (~60 días) o antes si sale YACReader 10.6.0 con cambios en lo citado |

---

## 1. Resumen para decidir

**ZascArr ya cubre la mayor parte de lo que YACReader hace bien**: las cinco candidatas del
Anexo B anterior están hechas (puntuación #1077, archivo preferido #1078, páginas reales
#1079, listas de lectura #1080, última lectura #1081) y el lector tiene doble página, zoom
propio con arrastre, filtros CSS, RTL por serie, precarga y página de fin con el siguiente
número (LEC3 #826). Lo que quedaba eran **piezas pequeñas** y **un riesgo en la doble página**;
el estado de cada una, al final de esta sección.

| # | Idea | Área | Resultado propuesto | Coste | Prioridad |
|---|---|---|---|---|---|
| V1 | Maquetación estable de doble página (portada sola, apaisada sola y reemparejar desde ella) | Visor | **Adaptar**; corrige un **bucle reproducido** (§4.1) | M | **Alta** (es un fallo, no solo una mejora) |
| V2 | Guardar el progreso con `keepalive` y al ocultar la pestaña | Visor | **Adoptar** | XS | Alta |
| V3 | «Siguiente» que sigue la lista de lectura si se abrió desde una lista | Visor + listas | **Adaptar** | M | Media |
| V4 | Ir a una página por número | Visor | **Adaptar** (sin tira de miniaturas) | S | Media |
| V5 | Rueda del ratón pasa página en «Pantalla» y «Doble» | Visor | **Adaptar** | S | Media |
| V6 | Ajustes de imagen recordados por serie | Visor | **Adaptar** | S | Baja |
| V7 | Título completo en la pestaña (serie + número) | Visor | **Adoptar** | XS | Baja |
| V8 | Sombra de pliegue en doble página | Visor | **Adaptar**, opcional | XS | Baja |
| B1 | Vistas guardadas de Biblioteca («listas inteligentes») | Biblioteca | **Adaptar** | S/M | Media |
| B2 | Importar/exportar listas de lectura en CBL, con casación revisable | Biblioteca | **Adaptar** | M/L | Media (decisión PO) |
| B3 | Patrón de nombre aprendido por carpeta (≥ 3 a favor, 0 en contra) | Por revisar | **Descartar** tras medir (§3.2; #1386) | M | — |
| B4 | Carpetas para agrupar listas | Biblioteca | **Aplazar** | S | — |
| — | Resto (identidad por seudo-hash, organizador con plantillas, traductor, scroll continuo, lupa, marcadores, API móvil…) | — | **Construir sobre lo propio** o **Descartar** (§3.3 y §4.3) | — | — |

Notas para SecOps en §6. Lo no ejecutado, en §7.

**Estado al 2026-12-05:** V1–V8 y B1 están en `main`; B2 espera el dictamen de SecOps en la
PR #1417; B3 se midió y se descartó (#1386).

---

## 2. Qué es YACReader por dentro

Dos aplicaciones Qt/C++ y un servidor:

- **YACReaderLibrary**: una base **SQLite por biblioteca** (`<biblioteca>/.yacreaderlibrary/`),
  carpetas reflejadas como árbol (`folder`), un registro por archivo (`comic`) y los datos y el
  estado de lectura en `comic_info`, **identificado por un seudo-hash** (SHA-1 del primer
  0,5 MB + tamaño, `library_creator.cpp:479`).
- **YACReader**: visor de escritorio con búfer de 4 páginas detrás y 4 delante
  (`render.cpp:398`), doble página, scroll continuo, lupa, marcadores, filtros y traductor.
- **YACReaderLibraryServer**: HTTP propio (API v2/v3, sin OPDS) y una **WebUI con lector web
  básico** (`webui.js`), que es lo más parecido a `lector.js`.

La unidad es el **archivo dentro de su carpeta**, no el número de una serie: la serie es un
campo de texto de `comic_info` y la carpeta hace de serie. Es la diferencia de fondo con
ZascArr (serie → número → archivos, con identidad editorial, ADR 0003).

---

## 3. Gestión de biblioteca

### 3.1 Cómo lo resuelve YACReader

| Función | Contrato en el código | Pruebas |
|---|---|---|
| **Identidad del archivo** | `comic_info.hash UNIQUE` = SHA-1 de 512 KB + tamaño. El estado (leído, página, puntuación) cuelga del hash, no de la ruta: mover un archivo conserva todo | `library_scan_test` |
| **Archivo sustituido** | Si cambia el tamaño o `mtime > added`, `replaceComic` (`library_creator.cpp:558`) crea el `comic_info` nuevo, **copia los datos del viejo salvo páginas y portada** y **mueve las entradas de listas y etiquetas** al nuevo, todo en un `SAVEPOINT` que se revierte si algo falla | `library_scan_test`, `reading_list_and_label_entry_test` |
| **Leído** | `read = read OR currentPage == numPages` (`db_helper.cpp:1099`): llegar a la última página lo marca solo | — |
| **Números faltantes** (10.5.0) | Tabla `placeholder` (mismos campos descriptivos) + `folder_placeholder`. Se dan de alta escribiendo «1-12, 15, Annual 1» (como un diálogo de impresión, máx. 3.000) o desde Comic Vine. `missingIssueRanges` propone los huecos de 1 al máximo | `tracked_issues_test`, `folder_placeholder_test` |
| **Casar un archivo nuevo con su faltante** | Al escanear, por orden: ID de Comic Vine → serie + número → número sacado del nombre. **Solo si hay exactamente un candidato** (`single`, `folder_placeholder_match.cpp:182`); si no, nada | `folder_placeholder_match_test` |
| **Patrón aprendido por carpeta** | `FileNamePattern`: por cada número del nombre limpio guarda el «prefijo» (texto previo con otros números como `#`) y cuenta si coincidió con el número real del archivo. Un prefijo es fiable con **≥ 3 aciertos y 0 fallos** (`trustedPrefixMinimum = 3`). Sin patrón, cae a las expresiones de Kavita | `folder_placeholder_match_test` |
| **Listas de lectura** | `reading_list_entry` apunta a `comic_info` **o** a `placeholder` (CHECK exclusivo), con `last_known_name/path`: la lista sobrevive a que el archivo desaparezca (portada en gris) y se recupera si vuelve con el mismo hash. Un tebeo puede repetirse en la lista | `list_model_test`, `reading_list_page_test` |
| **Importar/exportar CBL** | Lector/escritor CBL XML y JSON. Casación por niveles (ID de CV → serie+volumen/año+número → serie sin volumen → solo letras y dígitos), con «aceptado» frente a «candidato» y **vista previa donde la persona corrige**. Los que faltan quedan como faltantes en su sitio | 7 suites `cbl_*_test` |
| **Listas inteligentes** | `smart_list(name, query)`: una búsqueda guardada que se recalcula al abrirla. Listas y listas inteligentes en carpetas anidadas | `smart_list_test`, `list_folder_test` |
| **Búsqueda** | Lenguaje `campo:valor`, `campo>=n`, booleanos y fechas relativas (`added>7`), con diálogo de ayuda (`search_field_registry.cpp`) | `query_parser` (sin suite propia) |
| **Etiquetas y Favoritos** | Etiquetas de color con orden; Favoritos como lista por defecto | — |
| **Tipo por carpeta** | `type`: cómic, manga, manga izq.→der., webcómic, yonkoma; lo heredan los archivos | — |
| **Leído / completo por carpeta** | `folder.finished` (leído) y `folder.completed` (colección completa) por separado | — |
| **Editar metadatos** | Desde 10.5.0 guarda **solo los campos cambiados**, también en edición múltiple; Comic Vine solo pisa los campos que devuelve; `edited` marca lo tocado a mano | `descriptive_metadata_test` |
| **Organizar/renombrar archivos** | Plantillas `{publisher}/{series}/{series}< #{number:000}>< - {title}>`; **plan previo** con estado por archivo (mover, sin cambios, incompleto, falta, excluido), **diario** y **deshacer** que solo borra carpetas que el propio proceso creó | `organize_files_test` |
| **Mantenimiento** | Cerrojo con recuperación si el dueño ya no corre; copia de la BD (manual y antes de actualizar el esquema), comprobar/reparar y restaurar | `library_maintenance_test`, `database_migration_test` |

### 3.2 Contraste con ZascArr y resultado por idea

| Idea | ZascArr hoy (`293a68b6`) | Resultado | Motivo |
|---|---|---|---|
| Identidad por seudo-hash (512 KB + tamaño) | SHA-256 completo (B16) y `file_mtime_ns` (BL-R9) | **Descartar** | Nuestro hash es más fuerte y ya está pagado; el seudo-hash ahorra lectura, pero B16 ya resolvió el coste en la Pi |
| Conservar el estado al mover un archivo | BL-R9 **reenlaza** la fila desaparecida por contenido (`library_adopter.py`) | **Construir sobre lo propio** | Mismo resultado por otro camino |
| Sustitución que conserva datos y listas, atómica | BL-R9 re-tría el archivo sustituido **sobre la misma fila** | **Construir sobre lo propio** + caso de prueba | Al ser la misma fila, listas y progreso no se pierden. La prueba explícita (`test_la_sustitucion_conserva_la_lista_y_el_progreso`, PR #1424) sustituye el archivo de un número que está en una lista y a medio leer y comprueba que sigue en la lista y conserva la página |
| Leído al llegar a la última página | Página de fin con control explícito «Leído» (LEC3) | **Descartar** | Decisión tomada en LEC3: no escribir de más. YACReader lo hace sin preguntar; aquí decide la persona |
| Números faltantes como filas | `Issue` existe sin archivo; «Números que te faltan» y estado de la serie (#340) | **Construir sobre lo propio** | Nuestro modelo ya tiene el número sin archivo; el *placeholder* de YACReader suple la falta de un modelo editorial |
| Alta de faltantes con texto «1-12, 15» | Los huecos salen de las fuentes y de la numeración | **Descartar por ahora** | Para el Coleccionista, teclear rangos es contrato, no tarea; sin demanda medida |
| Casación «solo si hay exactamente un candidato» | Sugerencias en Por revisar con confirmación | **Construir sobre lo propio** | Coincide con nuestra regla (el sistema informa, la persona decide). Vale como prueba de límite: dos candidatos → ninguna sugerencia automática |
| **B3 — Patrón de nombre aprendido por carpeta** | Parser global + señal de hermanos (unanimidad de todos los vínculos, ≥ 3, con guarda de anual) | **Descartar** tras medir (BL-MATCH2, #1386) | Se midió en la Pi el 2026-12-04: 192 de 349 carpetas con ≥ 3 vínculos y 184 con prefijo fiable; el parser actual acierta el 99,0 % (4.033 de 4.073) y el patrón arreglaría 11 y estropearía 4. El beneficio no compensa un mecanismo nuevo en el matcher. Detalle en #1386 |
| Listas que sobreviven a la desaparición del archivo | `reading_list_items` apunta a `Issue`, no al archivo | **Construir sobre lo propio** | Inherente a nuestro modelo |
| **B2 — Importar/exportar CBL** | No existe | **Adaptar** (decisión PO) | CBL es el formato comunitario de órdenes de lectura de eventos (sobre todo grapa americana). Se adapta: casar contra **números** (no archivos), vista previa con aceptados/candidatos/faltan, y **nunca** crear series ni descargar; lo que no case queda como «no está en tu biblioteca». Dudas: valor para tebeo español (escaso) y si exportar a CBL aporta a alguien |
| **B1 — Listas inteligentes** | Los filtros de Biblioteca viven solo en la URL canónica (BL-IT01) | **Adaptar** | Guardar con nombre la URL de filtros ya canónica: sin lenguaje de consulta nuevo. Era el «Aplazar» n.º 6 del Anexo B; YACReader demuestra el patrón con un contrato mínimo (`name`, `query`) |
| Lenguaje de búsqueda `campo:valor` | Panel de filtros | **Descartar** | Para el Coleccionista, la sintaxis es contrato; los filtros ya cubren lo frecuente |
| B4 — Carpetas de listas | Listas planas | **Aplazar** | Útil con decenas de listas; hoy no hay datos de uso |
| Etiquetas de color, Favoritos | Favoritos y ficha de etiquetas (`benchmark-etiquetas.md`) | **Construir sobre lo propio** | Ya estudiado |
| Tipo por carpeta (manga, yonkoma, webcómic) | Tradición + sentido por serie + `<Manga>` del ComicInfo | **Construir sobre lo propio** | Webcómic y yonkoma ya descartados en BL-LEC |
| Leído / completo por carpeta | Estado de lectura y estado de la serie | **Construir sobre lo propio** | Misma separación lectura/colección |
| Guardar solo los campos editados | `locked_fields` y procedencia | **Construir sobre lo propio** | Vale como prueba de límite si hay edición múltiple |
| Organizar/renombrar con plantillas | Asignar mueve con contrato recuperable (ADR 0006); la revisión del disco no mueve | **Descartar** las plantillas; **tomar el patrón** plan → diario → deshacer | Las plantillas son superficie técnica. El patrón «deshacer borra solo las carpetas que creó el proceso» merece una prueba en cualquier operación que cree carpetas |
| Copias, cerrojo recuperable, reparar BD | BL-OPS1, `_cerrojo.sh`, ADR 0023 (restaurar) | **Construir sobre lo propio** | Ya cubierto; ver NOT RUN sobre «copia antes de migrar» |
| API v3 / sincronización móvil | OPDS (LEC5) | **Descartar** | Decidido en la ficha de mercado |

---

## 4. Visor

### 4.1 Doble página: el hallazgo principal

**YACReader** (`double_page_layout.h`, 10.5.1, con `double_page_layout_test`) define la doble
página como una **función pura** de lo que se sabe de las páginas:

1. la portada va sola;
2. una página apaisada va sola;
3. el resto se empareja **desde el inicio de su tramo** (el tramo que sigue a una apaisada
   empieza de nuevo);
4. una página de forma desconocida cuenta como vertical hasta que carga;
5. **una vista que la persona ya ha visto no cambia** cuando llegan tamaños nuevos, y un paso de
   página conserva su intención («la vista siguiente a X») hasta que se pinta.

**ZascArr** (`lector.js`, `pareja()`): empareja por **paridad global** (`(1,2), (3,4)…`) más
un botón de desplazamiento manual; la apaisada se muestra sola al cargar (`decidirPareja`).

Consecuencias (de leer el código y de un modelo en Python de su máquina de estados, **no**
del navegador):

- La **portada sale emparejada con la página 2** salvo que se pulse «desplazar».
- Una apaisada **en segunda posición** (p. ej. pág. 4) hace que la 3 salga sola y luego la 4.
  Aceptable.
- Una apaisada **en primera posición** de su pareja (p. ej. pág. 5): tras verla sola, avanzar
  pone `pagina = 6`, cuya pareja vuelve a ser (5, 6); la carga de la 5 apaisada quita la
  pareja, se pinta la 6 sola, la carga de la 6 vertical la vuelve a pedir… **El modelo entra
  en bucle (5,6) ↔ (6)**.

**Reproducido en el navegador (2026-12-02).** Arnés estático con el `lector.js` de `origin/main`
`293a68b6` sin tocar, el DOM de `lector.html`, `web.css` y 10 páginas PNG (verticales 600×900,
apaisada 1200×900), modo «Doble», instrumentado con un `MutationObserver` sobre `src`/`hidden`
de las dos imágenes. Navegador integrado de Claude (Chromium); servidor `http.server` local.

| Apaisada en | Recorrido al avanzar | ¿Bucle? |
|---|---|---|
| ninguna | 1+2 → 3+4 → 5+6 → 7+8 → 9+10 | No |
| 4 (par) | 1+2 → 3 → 4 → 5+6 → 7+8 → 9+10 | No |
| 3 (impar) | 1+2 → 3 → **4** → 5+6 … | **Sí**, en la 4 |
| 5 (impar) | 1+2 → 3+4 → 5 → **6** → 7+8 → 9+10 | **Sí**, en la 6 |
| 5, volviendo atrás | 7+8 → **6** → 5 → 3+4 → 1+2 | **Sí**, en la 6 |

- **El bucle no se detiene solo:** quieto en la página 6, unos **3.000–4.500 cambios de imagen
  por segundo** durante los 5 s medidos (CPU del cliente al máximo; el contador alterna entre
  «Página 6» y «Páginas 5–6»). Sale de él al pasar de página.
- **Sin coste en la Pi en este arnés:** 0 peticiones durante el bucle (las imágenes salen de la
  caché de memoria) y `guarda()` no se llama, porque solo lo hace `ir()`. Con la app real
  (`Cache-Control: private, max-age=86400` + `ETag`) debería ser igual; **no comprobado**.
- **«Desplazar la pareja una página» saca del bucle:** desde la 6 en bucle, pasa a 6+7 y sigue
  8+9; es un remedio manual, no una solución (la persona no sabe que debe pulsarlo).
- **Causa:** tras una apaisada en primera posición, `pareja()` vuelve a emparejar la página
  siguiente con la apaisada por paridad global; el `load` de la apaisada quita la pareja
  (`decidirPareja`), el de la vertical la pide de nuevo, y así sin fin. La regla 3 de
  YACReader (el tramo reempieza tras una apaisada) lo evita por construcción.

**Resultado: Adaptar (V1).** Tomar las reglas 1–5 como contrato (portada sola, tramo que
reempieza tras una apaisada, vistas vistas estables), sin copiar código: es lógica pequeña y
encaja en `lector.js`. El «desplazar» manual se queda como corrección. Pruebas mínimas: portada
sola; apaisada en posición par e impar; ir hacia atrás por una apaisada; cambio de modo a
mitad.

### 4.2 Resto del visor

| Idea | YACReader | ZascArr hoy | Resultado | Motivo |
|---|---|---|---|---|
| **V2 — Guardar progreso al salir** | La WebUI guarda con `fetch(..., {keepalive: true})` y en `visibilitychange → hidden` | `guarda()` en cada `ir()`, sin `keepalive` ni guardado al ocultar | **Adoptar** | Si se pasa página y se cierra la pestaña en el acto, el navegador puede cancelar la petición. Una línea; sin coste en la Pi |
| **V3 — Siguiente según la lista** | Si se abrió desde una lista, anterior/siguiente siguen la lista; si no, la carpeta (WebUI 10.5.0) | LEC3: siguiente de la serie; las listas (#1080) **no** alimentan el siguiente, por decisión de esa historia | **Adaptar** (decisión PO) | Completa #1080: leer un evento en orden sin volver a la lista. Requiere pasar el contexto de lista al lector (URL), sin estado nuevo |
| **V4 — Ir a página** | Diálogo «ir a» y tira de miniaturas (*go to flow*) | Inicio/Fin con teclado; sin salto | **Adaptar**: campo numérico «Ir a la página»; **Descartar** la tira | Las miniaturas exigen extraer y escalar todas las páginas (coste en la Pi, ficha BL-LEC L6). El salto numérico cuesta cero |
| **V5 — Rueda pasa página** | WebUI: acumula ≥ 50 px de `deltaY`, bloquea 250 ms entre pasos | La rueda solo hace zoom (Ctrl) o arrastre (con zoom) | **Adaptar** | Solo en «Pantalla» y «Doble» con zoom 1×; en «Ancho» la rueda debe seguir desplazando la página |
| **V6 — Ajustes de imagen por tebeo** | `comic_info.imageFiltersJson` por archivo | Globales en `localStorage` (brillo, contraste, sepia, invertir) | **Adaptar** por **serie**, en `localStorage` | Un escaneo oscuro suele serlo en toda la serie. Sin BD ni migración; el ajuste global sigue de reserva |
| Gamma y reducción de ruido | Filtros por píxel en C++ | No existen | **Descartar** | La reducción de ruido es cálculo por píxel (CPU del cliente o de la Pi); gamma exigiría un filtro SVG. Sin demanda |
| **V7 — Título completo** | 10.6.0: serie, volumen, número y título en la ventana | `Leer — {serie}` | **Adoptar** | Distingue pestañas y el historial del navegador |
| **V8 — Sombra de pliegue** | Opción en doble página (10.4.0) | No existe | **Adaptar, opcional** | Un degradado CSS entre las dos páginas; respetar `prefers-contrast` como la trama |
| Precarga | Escritorio ±4; WebUI ±1, aborta lo lejano y guarda blobs | Siguiente 1–2 con `Image()` | **Construir sobre lo propio** | En LAN la ganancia es pequeña (LECUX3) |
| Reintento si la página no está lista | WebUI: 412 → reintenta cada 500 ms hasta 60 s | Espera con sondeo de estado para RAR (`data-estado-url`) | **Construir sobre lo propio** | Mismo problema ya resuelto |
| Abrir un leído en la página 1 | WebUI 10.5.0 | Reanuda en la página guardada (D-4) | **Descartar** | Choca con la decisión D-4 de UATP-03 y con el texto «Continuar (pág. N)» de la ficha; cambiarlo es otra historia |
| Lupa | Widget de lupa | Zoom propio 1–4× con arrastre y pellizco | **Descartar** | Cubierto por el zoom |
| Marcadores (3 por tebeo) | `bookmark1..3` | No | **Descartar** | Ya descartado (ficha de mercado); el progreso basta |
| Scroll continuo | Modo vertical continuo | No | **Descartar** | Decidido en la épica |
| Ajustar al alto / tamaño original | Cuatro modos | Ancho, Pantalla, Doble + zoom | **Descartar** | El zoom cubre el original |
| Escalado bicúbico/Lanczos | Elegible | Lo hace el navegador | **Descartar** | No aplica a la web |
| Rotación | Sí | No | **Descartar** | En móvil se gira el aparato; sin demanda |
| Traductor | Envía texto a un servicio externo | No | **Descartar** | Dato del usuario a terceros; telemetría cero (LEGAL.md) |

---

## 5. Invariantes de ZascArr que mandan sobre la adaptación

- **No escribir de más:** nada se marca leído ni se asigna solo (V1–V8 no tocan BD salvo el
  progreso que ya se guarda; B3 solo sugiere).
- **El sistema informa, la persona decide:** CBL (B2) con vista previa y confirmación; B3 como
  señal en Por revisar, nunca como asignación.
- **Medir antes de automatizar (B3):** antes de programar, medir en la biblioteca real cuántas
  carpetas tienen un prefijo fiable y cuántas sugerencias cambiarían frente al parser actual,
  incluyendo las carpetas de eventos que rompieron «contar solo manuales».
- **Coste en la Pi:** nada de miniaturas de todas las páginas ni filtros por píxel en el
  servidor.
- **Sin dependencias ni JS fuera del lector** (ADR 0001/0021): V1–V8 viven en `lector.js`;
  B1 es HTMX y servidor.

## 6. Notas para SecOps

- YACReader 10.5.0 corrigió que **una petición de portada podía leer imágenes fuera de la
  carpeta de portadas** (*path traversal*). En ZascArr las portadas se sirven por id desde la
  BD (`utils/cover.py`, `covers/v3/<id>.jpg`): la guarda de `_ruta_de_cache_valida` y la prueba
  `test_un_id_con_ruta_no_sale_de_covers` (PR #1424) cubren que un id manipulado no sale de
  `covers/`.
- **B2 (CBL)** introduce un **XML subido por la persona**: parser sin entidades externas
  (XXE), tope de tamaño y de entradas (YACReader limita los faltantes a 3.000), y nada de URLs
  del fichero que el servidor siga (§5.7).
- **V3** pasa un id de lista por la URL del lector: comprobar que la lista existe y que el
  número pertenece a ella antes de ofrecer el «siguiente».

## 7. NOT RUN

- **El bucle de doble página (§4.1) está reproducido** con el `lector.js` real en un arnés
  estático. **Verificado en la app el 2026-12-05** con el `lector.js` de `main` (BL-LECUX7,
  PR #1365), Postgres limpio y un CBZ de 10 páginas con la 5 apaisada servido por
  `/ui/leer/…`; Chrome por Playwright, escritorio 1400×900 y vista móvil 390×844. Recorrido:
  1 sola → 2–3 → 4 sola → 5 sola → 6–7 → 8–9 → 10 sola. Quieto en la 6 durante 2,5 s:
  **0 cambios de imagen y 0 peticiones** (el fallo hacía 3.000–4.500 por segundo); hacia atrás,
  5 → 4 → 2–3 → 1, también sin cambios. Faltan Firefox/Safari y un teléfono físico.
- Ninguna aplicación de YACReader compilada ni ejecutada; la WebUI no se abrió.
- **ZascArr abre un número «Leído» en la página guardada**, no en la 1: `web/lector.py` lee
  `current_page` y la ficha del número dice «Continuar (pág. N)» (decisión D-4 de UATP-03).
- **`update.sh` sí hace copia antes de migrar**: `scripts/update.sh` §4 vuelca PostgreSQL con
  `pg_dump` a un `.sql.gz` atómico, lo verifica (gzip, cabecera y tablas) y solo después hace
  el *fast-forward* y `alembic upgrade head`; si el volcado falla, no toca nada. Crea además
  una referencia de rescate emparejada con el dump. Lo cubren `test_update_manifest.py` y
  `test_update_hook_restauracion.py`.
- **B3 se midió** en la biblioteca real el 2026-12-04 (BL-MATCH2, #1386), solo lectura: 192 de
  349 carpetas con ≥ 3 vínculos, 184 con prefijo fiable; el parser acierta el 99,0 % (4.033 de
  4.073) y el patrón arreglaría 11 y estropearía 4. No compensa; no se programa.
- La prueba de «sustituir archivo que está en lista y a medio leer» (§3.2) y la de la portada
  por id (§6) están en la PR #1424 y pasan.

## 8. Barrera legal

YACReader es **GPL-3.0** como ZascArr, pero esta ficha no reutiliza código: describe
contratos y reglas. Las expresiones de números de `folder_placeholder_match.cpp` declaran venir
del orden de `ComicChapterRegex` de **Kavita** (GPL-3.0): si algún día se quisiera reutilizar
una expresión, se revisa el fichero de origen de Kavita, no el de YACReader. CBL es un formato
de datos comunitario; leerlo no exige código de nadie.

## 9. Fuentes

- Repositorio y commit: <https://github.com/YACReader/yacreader/tree/5b5c521dadd28dbf86a4512952ea8346bb1c6fa5>
- Ficheros citados: `YACReaderLibrary/db/data_base_management.cpp`, `library_creator.cpp`,
  `tracked_issues.h`, `folder_placeholder_match.cpp`, `library_comic_match.cpp`,
  `cbl/cbl_matcher.{h,cpp}`, `db/search_field_registry.cpp`, `organize_files/*`,
  `library_maintenance_dialog.h`, `db_helper.cpp`, `YACReader/double_page_layout.h`,
  `render.{h,cpp}`, `configuration.h`, `main_window_viewer.cpp`,
  `release/server/docroot/js/webui.js`, `CHANGELOG.md`.
- Fichas previas: [`benchmark-BL-LEC-mercado-lectores-2026.md`](benchmark-BL-LEC-mercado-lectores-2026.md)
  (Anexo B), [`benchmark-BL-LEC-fin-lector-2026-11-21.md`](benchmark-BL-LEC-fin-lector-2026-11-21.md),
  [`benchmark-LECUX3-precarga-2026-11-18.md`](benchmark-LECUX3-precarga-2026-11-18.md),
  [`benchmark-etiquetas.md`](benchmark-etiquetas.md).
