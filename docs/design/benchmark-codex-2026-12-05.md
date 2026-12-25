# Benchmark de Codex — biblioteca, listas de lectura, escaneo y OPDS (2026-12-05)

> **Petición del PO (2026-12-05):** benchmark a fondo de Codex leyendo su código, como el de
> YACReader ([`benchmark-yacreader-2026-12-02.md`](benchmark-yacreader-2026-12-02.md)). Salió de
> contrastar un informe externo sobre lectores open source.
> **No es una historia:** benchmark exploratorio. **Insumo, no aprobación** (CLAUDE.md §13).

| Dato | Valor |
|---|---|
| Referencia | [ajslater/codex](https://github.com/ajslater/codex), `314300a` (v2.8.3, 2026-11-28) |
| Licencia | GPL-3.0. Aquí **solo ideas y contratos; ni una línea copiada** |
| ZascArr contrastado | `origin/main` `6cb75224`; BL-BIB6 en `feat/bib6-cbl` `c788d7f0` (PR #1417, sin fusionar) |
| Método | Lectura de código y documentación. **Codex no se ha ejecutado.** `comicbox` (el paquete que casa y lee metadatos) no se ha leído |
| Nivel | Exploratorio (sin matriz) |
| Caduca | 2027-02-03 (~60 días) |

> **Actualización (2026-12-05):** CX1 se aplicó como revisión R3 de BL-BIB6 y se fusionó con la PR
> #1417 (`cd5661e0`), ya desplegada. Lo de abajo describe lo hallado **antes** de ese arreglo. N2 (serie
> de Comic Vine y número iguales, identificador del número distinto) quedó fuera y sigue como
> «encontrado».

---

## 1. Resumen para decidir

| # | Idea | Área | Resultado propuesto | Coste | Prioridad |
|---|---|---|---|---|---|
| **CX1** | No dar por encontrada por nombre una entrada de CBL cuyo identificador de Comic Vine **contradice** el del número | Listas / CBL | **Adaptar**, antes de fusionar la PR #1417 | S | **Alta** |
| CX2 | «Continuar» en una lista de lectura | Listas | **Adaptar** | S | Media |
| CX3 | Números que faltan, en su sitio dentro de la lista | Listas | **Decisión PO** (reabre D-6 de BL-BIB6) | M | Baja |
| CX4 | Guardar el progreso que llega por OPDS | OPDS | **Decisión PO** (choca con BL-C5); medir primero | M | Baja |
| — | Resto | — | **Construir sobre lo propio** o **Descartar** (§3) | — | — |

Codex es la referencia más cercana a nuestra tecnología (Python), pero su forma es otra:
Django + Vue, multiusuario, y escribe etiquetas dentro de los archivos. Lo que aporta está en
**cómo desconfía** al casar listas.

---

## 2. CX1 — Un identificador que contradice debe frenar la casación (comprobado)

**Codex** (`librarian/scribe/readinglists/matcher.py`, cabecera del módulo) casa por reglas en
orden y, según su documentación, **veta** un número con un identificador distinto en la misma base,
o con año de portada que difiera en más de uno. Lo vetado por volumen o año no desaparece: queda
como sugerencia marcada para revisar. El veto lo ejecuta `comicbox`, **no leído**.

**ZascArr (BL-BIB6, PR #1417)** casa por niveles N1–N5 y, si N1 y N2 no dan nada, los niveles por
nombre **no miran** los identificadores.

**Comprobado el 2026-12-05** llamando a `casar` en `c788d7f0`:

| Entrada del fichero | Número en la biblioteca | Resultado actual |
|---|---|---|
| «Aquaman» #1, `Volume=1986`, CV serie 100, CV número 111 | «Aquaman» #1 sin año, CV serie **555**, CV número **999** | **«encontrado»** (N4), marcado para añadirse |

La biblioteca dice que es otro número y aun así se ofrece como acierto.

**Adaptación propuesta:** en N3–N5, si la entrada y el número tienen identificador de Comic Vine
(de número o de serie) y **no coinciden**, la fila pasa a **«por confirmar»** con «Ninguno»
elegido. No se descarta: la persona decide. El año de publicación **no** se adopta como veto:
BL-BIB6 no lo usa y no hemos medido cuántos números tienen fecha.

Pruebas mínimas: identificador de número distinto; de serie distinto; ausente en un lado (sigue
como hoy); coincidente (sigue como hoy).

**NOT RUN:** cuántos números de la biblioteca de la Pi tienen identificador de Comic Vine (las
fuentes están apagadas por defecto, ADR 0013).

---

## 3. Idea por idea

| Idea | Codex (fichero) | ZascArr hoy | Resultado | Motivo |
|---|---|---|---|---|
| No confundir «no está» con «no pude mirar» | Solo `ENOENT`/`ENOTDIR` prueban ausencia (`librarian/fs/gone.py`) | El importador distingue los `OSError` (`services/importer.py`) | **Construir sobre lo propio** | Misma regla |
| Disco desmontado | Raíz inexistente, vacía o con marca de volumen sin montar: no actúa (`fs/mounted.py`) | B7: raíz inaccesible, vacía o con desaparición masiva se omite entera | **Construir sobre lo propio** | La guarda de desaparición masiva va más allá de lo leído en `mounted.py` |
| Borrado aplazado 24 h | Marca `missing_since` y borra después (`pending_deletes.py`); el progreso cae en cascada | Nunca se borra la fila; `is_missing` reversible | **Construir sobre lo propio** | Nuestro invariante es más fuerte |
| Detectar movidos | Inodo y, si falla, nombre + tamaño + fecha solo si es único (`poller/snapshot_diff.py`) | Reenlace por contenido (SHA-256) | **Construir sobre lo propio** | Por contenido sobrevive a copiar y borrar; su propio comentario admite que lo no emparejado pierde marcadores |
| Vigilar el disco en vivo | `watchfiles` más sondeo de reserva | Rescan a demanda y periódico (BL-R9) | **Descartar** | Dependencia nueva y trabajo continuo en la Pi |
| Casar CBL: identificador, nombre con año o volumen, año de portada, variantes | `readinglists/matcher.py` | N1–N5 (BL-BIB6) | **Adaptar el veto (CX1)** | El resto ya está |
| Recordar la correspondencia de una serie confirmada | Regla 1: mapeo guardado en la revisión | No se recuerda | **Descartar por ahora** | Descartado en BL-BIB6; sin datos de uso |
| Combinar varias fuentes de un mismo evento y conservar los cambios a mano | `readinglists/combine.py`, `overlay.py` | Una importación añade al final | **Descartar** | Complejidad alta (555 líneas solo la combinación) sin demanda |
| Listas desde URL y catálogos (DieselTech, Metron, Comic Vine) | v2.8.0 | Solo fichero | **Descartar** | Petición a URL del usuario y automatismo (§5.7, decisión de BL-BIB6) |
| **CX2 — Continuar leyendo una lista** | Anunciado en README y NEWS 2.8.0 | La ficha de lista tiene «Leer» por fila y «N de M leídos»; el siguiente solo desde el lector (BL-LEC9) | **Adaptar** | Un botón al primer número sin leer que tenga archivo, con `?lista=`. Sin modelo nuevo |
| **CX3 — Faltantes en su sitio** | `views/browser/missing_entries.py`, entradas sin cómic | Se informan en la vista previa y no se guardan (D-6) | **Decisión PO** | Da sentido a «cuánto tengo del evento». Exige tabla nueva; D-6 lo aplazó «si hay demanda» |
| Listas que siguen a una serie o carpeta | v2.8.0 | Listas de números concretos | **Descartar** | Las colecciones ya agrupan series |
| **CX4 — Progreso desde OPDS** | El enlace PSE pide la página con `bookmark=1` (`opds/v1/entry/links.py`, `reader/page.py`, que excluye precargas de Mozilla); además OPDS Progression 1.0, con conflicto si hay un avance más reciente (`opds/v2/progression.py`) | OPDS es **solo lectura** (especificación BL-C5): sirve `pse:lastRead` pero no guarda | **Decisión PO; medir primero** | Leer en una app externa no mueve «Continuar». Cambiarlo hace escribir a un GET o añade una ruta de escritura. Antes hay que saber qué cliente usa el PO (P1 del benchmark de Perfect Viewer) |
| Descarga del archivo por OPDS | Enlace de adquisición | No se ofrece | **Descartar** | Decisión de BL-LEC5 |
| Caché de archivos abiertos para servir páginas | 4 archivos, 30 s (`reader/_archive_cache.py`) | Se abre por petición; en la Pi, 0,7–2 ms por página de CBZ (LEC0); los RAR tienen caché propia | **Construir sobre lo propio** | Sin problema medido |
| Ajustes de lectura por ámbito (general, serie, cómic) | Panel con indicador de ámbito | Modo por dispositivo; sentido e imagen por serie | **Construir sobre lo propio** | Cubierto en lo que se usa |
| Búsqueda de texto completo en metadatos; filtros por cualquier campo; tabla ordenable | README | Búsqueda por título y filtros fijos | **Descartar** | La sintaxis y la tabla son superficie técnica para el Coleccionista; #664 ya sustituyó nuestro texto completo por subcadena |
| Vistas y búsquedas guardadas | README | BL-BIB5 | **Ya hecho** | — |
| Editar etiquetas y etiquetado en línea escribiendo en los archivos | README, `scribe/tag_writer.py` | Conversión y ComicInfo solo con confirmación | **Descartar** | Modificar originales en bloque choca con conservar los archivos |
| Número «½» o «1/2» como 0,5 | NEWS 2.8.3 | Sin trato especial | **Descartar** | 0 casos en la exportación de la biblioteca (2026-12-04, 5.099 archivos) |
| Multiusuario, clasificación por edad, OIDC, claves de API, sincronización KOReader | Varios | Un operador | **Descartar** | Multiusuario aparcado |

---

## 4. Invariantes de ZascArr que mandan

- El sistema informa y la persona decide (CX1 degrada a «por confirmar», no descarta ni acepta).
- No borrar archivos ni filas; no escribir en los originales sin confirmación.
- Sin dependencias nuevas: no se incorpora `comicbox`.
- Un GET no escribe (CX4 lo cambiaría: decisión explícita).

## 5. Notas para SecOps

- CX1 no añade superficie.
- CX4 abriría escritura desde la autenticación Basic de `/opds`.
- La importación de CBL desde URL queda descartada: sería SSRF (§5.7).

## 6. NOT RUN

- Codex no se ha instalado ni ejecutado; sus pruebas no se han corrido.
- `comicbox` (veto de identificadores y de año, lectura de formatos) no se ha leído.
- No se revisó su seguridad, su rendimiento en ARM ni el importador masivo.
- Identificadores de Comic Vine y fechas en la biblioteca de la Pi: no contados.

## 7. Barrera legal

GPL-3.0, compatible con ZascArr, pero no se reutiliza código: la ficha describe reglas.

## 8. Fuentes

- <https://github.com/ajslater/codex/tree/314300a> (`README.md`, `NEWS.md`,
  `codex/librarian/fs/*`, `codex/librarian/pending_deletes.py`,
  `codex/librarian/scribe/readinglists/*`, `codex/views/reader/*`, `codex/views/opds/*`,
  `codex/views/browser/missing_entries.py`)
