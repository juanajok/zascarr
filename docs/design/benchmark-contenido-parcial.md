# Benchmark — Contenido parcial de publicaciones

> **Nivel 2** (toca modelo de datos y ficheros; CLAUDE.md §13). **Insumo, no aprobación:** decide el PO.
> **Fecha:** 2026-12-13 · **ZascArr contrastado:** `origin/main` = `d9546cb7`.
> **Propuesta:** [propuesta-contenido-parcial.md](propuesta-contenido-parcial.md) · **Etapa 0:**
> [etapa0-contenido-parcial.md](etapa0-contenido-parcial.md).
> **Estado de la consulta:** **parcial**. Se leyó solo lo que consta como «consultado»; lo demás está en
> **NOT RUN**. «No lo encontré» **no** equivale a «no existe».
> **Barrera legal:** Kapowarr y Mylar3 son GPL-3.0; Suwayomi, MPL-2.0 (con componentes de terceros).
> Se inspira el **patrón**; **no se copia código**. Antes de reutilizar cualquier implementación, revisar el
> fichero concreto y sus avisos.

## 1. Historia / problema observado

El modelo de ZascArr no distingue poseer una publicación completa, una parte o varias digitalizaciones de su
contenido. Hoy un archivo vinculado a un número lo da por poseído (`services/series.py:572-636`). Casos
sintéticos y requisitos: propuesta §1 y §0 (episodio sin su revista; versiones agrupables; estados de contenido).

**Datos reales y medición de partida:** ninguna medición hecha (es la etapa 0). La hipótesis del PO sobre
casos reales **no está acreditada** más allá de lo que él comprobó en GCD.

## 2. Referencias consultadas (URL, versión/commit)

| Referencia | Licencia | Commit consultado | Archivo/s leído/s |
|---|---|---|---|
| Kapowarr (`github.com/Casvt/Kapowarr`) | GPL-3.0 | `c191dda6` (rama `main`, push 2026-12-09) | `backend/internals/db.py` (esquema), `backend/base/definitions.py` (`SpecialVersion`), `backend/base/file_extraction.py` (extracción del nombre) |
| Mylar3 (`github.com/mylar3/mylar3`) | GPL-3.0 (`LICENSE` en la raíz; `lib/` trae las suyas) | `cdc94a44` (rama `master`, push 2026-03-25) | `mylar/__init__.py` (esquema: tablas `comics`, `issues`, `annuals`), `mylar/filechecker.py` (tratamiento de números alfanuméricos) |
| Suwayomi-Server (`github.com/Suwayomi/Suwayomi-Server`) | MPL-2.0 | `4081b05f` (rama `master`, push 2026-12-12) | `server/.../manga/model/table/ChapterTable.kt` |

Ninguno estaba archivado en la fecha de consulta (metadatos de GitHub).

## 3. Cómo lo resuelve cada una (solo lo verificado)

**Kapowarr.**
- Un archivo se relaciona con **uno o varios números** mediante una tabla de unión
  `issues_files(file_id, issue_id, forced)` con clave primaria compuesta: es el vínculo
  **archivo ↔ varios números** (`db.py`). Equivale a `covered_issue_ids` de ZascArr, **en el sentido más-que-uno,
  no en el de menos-que-uno**.
- Tiene `SpecialVersion` con valores `tpb`, `one-shot`, `hard-cover`, `omnibus`, `volume-as-issue`, `cover`
  (`definitions.py`): clasifica el **volumen**, no una **parte** de un número. En lo leído **no vi** un valor
  «historia complementaria» ni «episodio»; **no se concluye** que no exista en otra parte.
- El extractor de nombres tiene patrones con «part» y «annual/book» (`file_extraction.py`): trata «part N» como
  marcador del número, no como parte de contenido (lectura de las expresiones; **sin tests ejecutados**).

**Suwayomi.**
- El capítulo cuelga **obligatoriamente de un `manga`** (`reference("manga", …, CASCADE)`), con
  `chapter_number` float, `scanlator` y `page_count` (`ChapterTable.kt`). Es decir: la «obra» (manga) es el
  ancla y el capítulo es la unidad que se lee; **no hay una publicación de procedencia intermedia** en esta
  tabla. Encaja con la idea de «episodio con ancla propia», no con «publicación obligatoria».
- El campo `scanlator` por capítulo es un precedente de **versiones por origen** (distintas traducciones del mismo
  capítulo): **no verificado** cómo las agrupa.

**Mylar3** (esquema leído en `mylar/__init__.py`, líneas ~805-813; lectura, sin ejecutar).
- `issues` e `annuals` son **tablas separadas** con columnas casi iguales: los *annuals* de una serie se
  guardan aparte de sus números, con `ComicID` de la serie, `Int_IssueNumber` entero y `Location` (ruta del
  archivo). `issues` añade `AltIssueNumber` y `forced_file`. El archivo es **una columna del número**
  (`Location`): no hay relación archivo↔varios números en esas tablas.
- `filechecker.py` reconoce «números alfanuméricos» (`15A`, `18.NOW`, `50-X`) y los trata como **un número con
  letra**, comprobando excepciones; no los interpreta como historia complementaria (lectura de comentarios y
  código; sin ejecutar).
- Lección para ZascArr (patrón, no código): separar *annuals* en su propia tabla demuestra que una clase de
  publicación distinta del número ordinario **se modela aparte** para no contaminar sus recuentos; apoya el
  invariante «la parte no cubre el hueco». No hay en lo leído ningún concepto de «parte de un número» ni de
  «episodio» ni de versiones.

## 4. Supuestos de su modelo que NO valen en ZascArr

- Kapowarr asume **un volumen = una publicación editorial** con numeración propia; ZascArr, ADR 0020: edición
  = otra serie. Su unión archivo↔números presupone que los números **existen** en el volumen: no cubre un
  episodio sin revista.
- Suwayomi asume fuentes en línea y capítulos descargados, no una tebeoteca de archivos sueltos revisados a mano.
- Ambos usan SQLite/otro motor y otros costes; ZascArr es PostgreSQL en una Pi compartida (512 M).
- Ninguno trata la **declaración humana** (el sistema propone, la persona decide) ni la **reversibilidad**
  de una decisión colectiva (P5) como invariante.

## 5. Resultado por idea

| Idea | Resultado | Motivo |
|---|---|---|
| Unión archivo↔issues como tabla propia (Kapowarr `issues_files`) | **Construir sobre lo propio** | ZascArr ya tiene `File.issue_id` y `covered_issue_ids`; la relación nueva archivo↔contenido sería su generalización. Patrón, no código |
| Clasificar el volumen con una enumeración cerrada (`SpecialVersion`) | **Adaptar** | Útil como vocabulario cerrado; ZascArr clasifica el **archivo** («qué representa»), no el volumen. `IssueFormat` ya cubre lo suyo |
| Ancla propia (obra/serie) con unidad de lectura (Suwayomi capítulo→manga) | **Adaptar** | Apoya C-bis: episodio con ancla en una serie de episodios y procedencia opcional |
| Versiones por origen (scanlator) | **Adaptar** (por verificar) | Apoya «Versiones» (P3); falta leer cómo las agrupan |
| Tabla aparte para una clase que no es número ordinario (Mylar3 `annuals`) | **Adaptar** | Apoya aislar los recuentos; en ZascArr la separación es de relación/estado, no necesariamente de tabla |
| Crear números ficticios para parcial («38b») | **Descartar** | Decisión del PO; invento de numeración editorial |
| Deducir «número completo» de tener un archivo | **Descartar** | Enmienda A |
| Mejorar: estados de contenido declarados + decisión colectiva reversible | **Mejorar** | **Sin evidencia todavía** de que las referencias lo carezcan: queda como hipótesis hasta cerrar NOT RUN |

## 6. Invariantes de ZascArr

No mentir sobre «lo que tengo» (un parcial no cubre un hueco; la principal no acredita completo); no mover,
renombrar ni borrar al declarar; confirmación y reversibilidad; coste Pi (sin tablas ni sondeos nuevos sin
medir); español llano (CLAUDE.md §6); glosario §14 (propuesto en la propuesta §5).

## 7. Casos de prueba antes de implementar

Los de la propuesta §8 (1–11) y los de la etapa 0 §6. Más, como **límite que los competidores no cubren**:
episodio sin ningún número de revista en la biblioteca; versión A y B de la misma parte agrupadas; deshacer
una decisión colectiva con exclusiones.

## 8. Matriz ponderada (nivel 2; pesos por defecto, suman 100)

**No se puntúa:** con las referencias leídas solo en su esquema y sin evidencia de uso real, una puntuación
aparentaría un rigor que no existe. Se puntuará **tras** cerrar NOT RUN y la etapa 0. Pesos propuestos sin
cambios: encaje con el flujo del Coleccionista 25 · coste en Pi 20 · seguridad/legalidad/licencia 20 ·
cobertura del requisito core 15 · adaptabilidad al stack 10 · mantenimiento 5 · lock-in 5.

## 9. IGUALAR / MEJORAR

- **IGUALAR (mínimo competitivo):** un archivo puede relacionarse con **más de un** número (ya existe en
  ZascArr); poder decir qué clase de cosa es una publicación (ya existe `IssueFormat`).
- **MEJORAR (con evidencia pendiente):** distinguir «contenido parcial»; episodio sin publicación de
  procedencia; versiones agrupadas; decisión colectiva reversible. **La evidencia de que las referencias no
  lo cubren falta**: por eso la etiqueta «mejorar» es provisional.

## 10. NOT RUN

- Mylar3: lógica de `updater.py`/`importer.py` ante archivos con letra, y tests. El esquema y `filechecker.py` sí se leyeron (§3). **No ejecutado.**
- Kapowarr: cómo resuelve en la UI un archivo cuyo contenido es parcial; tests de `file_extraction.py`;
  manejo de múltiples versiones del mismo número. **No leídos ni ejecutados.**
- Suwayomi: agrupación de versiones por `scanlator`; si un capítulo puede existir sin manga identificado.
- GCD: modelo de historias por número (ya descrito en `benchmark-modelo-cv-gcd.md`, sin volver a verificar) y
  **licencia de datos sin contrastar** (sitio con 403): hasta leerla **no se redistribuye ni se cachea nada de GCD** más allá de uso privado, y esta ficha no cita contenido suyo.
- Tebeosfera: cómo cataloga historias secundarias y revistas; **licencia/condiciones de datos sin contrastar** (sui generis según LEGAL.md); scraping cortés (CLAUDE.md §4) y solo uso privado.
- Nada se ejecutó: **sin instalar ni ejecutar ninguna referencia.**

## 11. Decisión final / ADR

Pendiente de la etapa 0. ADR propuesto: «Contenido parcial: significado, invariantes y modelo» (propuesta §9).

**Caduca:** ~60 días (2027-02-11), o antes si cambia una referencia o la historia.
