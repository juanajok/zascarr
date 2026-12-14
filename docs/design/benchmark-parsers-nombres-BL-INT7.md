# Benchmark de parsers de nombres para BL-INT7 (2026-12-14)

> **Estado: PROPUESTA documental.** Es insumo para la especificación de BL-INT7b, **no una aprobación**: decide el PO
> (CLAUDE.md §13). No cambia código, corpus ni dependencias. **Fase 1** (lectura estática del código a un commit fijo) está
> hecha; **Fase 2** (ejecución en entorno aislado) es solo un protocolo escrito, **no se ha ejecutado**.
>
> Relacionado: [especificación BL-INT7](especificacion-BL-INT7.md) (7a aditiva, «sin atribuir»),
> [corpus sintético BL-INT5](propuesta-corpus-sufijos-BL-INT5.md), [referencias parser/matcher](referencias-parser-matcher-2026-11-11.md)
> y [benchmark del parser](benchmark-parser-biblioteca-2026-11-11.md) (las fichas previas que esta revisa).
>
> **Datos:** todos los ejemplos son sintéticos (`Zorvak`, `Quendel`…). No se ha usado ni enviado nada de la biblioteca real.

## 0. Por qué y qué se pregunta

BL-INT7b cambiará el comportamiento que consume el importador, y CLAUDE.md §13 pide comprobar antes si las referencias ya
registradas bastan. Un agente de apoyo del PO sostuvo que ComicTagger (tres parsers), Mylar3 y Kapowarr tienen parsers
semánticos parciales más cercanos a 7a de lo que dicen las fichas. Esta revisión **contrasta esa afirmación con el código**.

Reglas de lectura de la matriz (§2): cada celda es **V** («verificado», con `ruta:línea`), **NE** («no encontrado en lo
revisado», con lo que se buscó) o **NR** («no revisado»). **NE no significa que no exista**; solo que no apareció en los
ficheros citados. No se infiere soporte por documentación ni por la interfaz.

## 1. Referencias y commits revisados

Clonadas en una carpeta temporal **fuera del repo**, solo lectura; no se ejecutó nada de ellas.

| Referencia | Commit revisado | Versión/etiqueta | Licencia (dónde consta) | Dominio |
|---|---|---|---|---|
| **ComicTagger** | `fa11a3456cbe` (`develop`, 2026-09-06) | 1.6.0-beta.10 (+58) | Apache-2.0 (`LICENSE`; `setup.cfg:9`) | cómic |
| **comicfn2dict** | `9a9d363d9cbd` (`main`, 2026-12-08) | v1.1.5 | GPL-3.0-only (`pyproject.toml:13`; `LICENSE`) | cómic |
| **Mylar3** | `cdc94a44425b` (`master`, 2025-08-17) | v0.8.3 | GPL-3.0 (`LICENSE`) | cómic |
| **Kapowarr** | `c191dda66179` (`main`, 2026-09-14) | V1.3.2 | GPL-3.0 (`LICENSE`) | cómic |
| **Kavita** | `85721e1a452e` (`develop`, 2026-12-13) | v0.9.1.4 (+89) | GPL-3.0 (`LICENSE`) | cómic/manga/libro |
| **GuessIt** | `6b3628ba2a99` (`develop`, 2026-12-14) | 4.5.5 (+21) | LGPL-3.0 (`LICENSE`) | **audiovisual** |
| **Rebulk** | `a93b995197c0` (`develop`, 2026-12-14) | 6.0.4 (+2) | MIT (`LICENSE`) | motor genérico de reglas |

Nota: Kavita avanzó desde `a9cdf1c` (ficha del 2026-11-11) a `85721e1`; los números de línea de esa ficha ya no valen.

**ComicTagger tiene tres parsers** seleccionables (`comicapi/utils.py:166-169`, enum `Parser`; despacho en
`utils.py:235-262`): **ORIGINAL** (`filenameparser.py:47-312`, clase `FileNameParser`, regex sobre la cadena),
**COMPLICATED** (analizador léxico `comicapi/filenamelexer.py` + `filenameparser.py::Parse`, `:356-`) y **COMICFN2DICT**
(delegado en el paquete `comicfn2dict`, dependencia declarada en `setup.cfg:39`; adaptador `utils.py:247-262`). Por eso
el tercero se evalúa una sola vez, en la columna de comicfn2dict.

## 2. Matriz de capacidades (Fase 1)

Abreviaturas de columna: **CT-O** ComicTagger ORIGINAL, **CT-C** ComicTagger COMPLICATED, **f2d** comicfn2dict (y CT
COMICFN2DICT), **My** Mylar3, **Ka** Kapowarr, **Kv** Kavita. Rutas relativas a cada repo.

### 2.1 Qué extraen

| Capacidad | Resultado por referencia |
|---|---|
| **Serie / número / año / volumen** | **CT-O V** `comicapi/filenameparser.py:47-56,296-310`. **CT-C V** `filenameparser.py:315-331` (`FilenameInfo`). **f2d V** `comicfn2dict/parse.py:569-590` (series, title, issue, volume, year). **My V** `mylar/filechecker.py:1358-1370`. **Ka V** `backend/base/definitions.py:665-672` (`FilenameData`). **Kv V** `Kavita.Models/Parser/ParserInfo.cs:19-38` (`Series`, `Volumes`, `Chapters`). |
| **Numeraciones alfanuméricas** | **CT-O/CT-C V** (normalización) `comicapi/issuestring.py:28-88` (prefijo, número y sufijo; ej. `5AU`) y su uso en `filenameparser.py:1016`; el léxico de `12A` en CT-C: **NR**. **f2d V** `comicfn2dict/regex.py:251` (`\w*(½\|\d+)[\.\d+]*\w*`) y `:298` (solo letras con `#`). **My V** `mylar/filechecker.py:522-570` con lista cerrada `ISSUE_EXCEPTIONS` (`mylar/__init__.py:179`). **Ka V** `file_extraction.py:63-127` (la letra se convierte en decimal para ordenar: el literal se pierde). **Kv V** `Kavita.Services/Scanner/Parser.cs:884-886` (`0AU`), `:1035` (`½`). |
| **Especiales y anuales** | **CT-O NE** (sin `annual` en `filenameparser.py:47-312`). **CT-C V** `filenameparser.py:605-640` (`annual`, `tpb`), léxico `filenamelexer.py:64`. **f2d V** `regex.py:31-33` (`Annual` entre los formatos). **My V** `filechecker.py:1096,1153,1283-1298`. **Ka V** `file_extraction.py:42,54,300-310`, `definitions.py:671`. **Kv V** `Parser.cs:783-798`, `ComicVineParser.cs:92-93`, `BasicParser.cs:121-127`. |
| **Numeración alternativa** (otra numeración editorial del mismo número) | **CT-O NE**. **CT-C V parcial**: campo `alternate` (`filenameparser.py:478-481,748-756,1018-1021`), pero es «el primer número del nombre» (`first_is_alt`), el despachador no lo activa (`utils.py:235-243`) y, leído en `:753-755`, la rama de acumulación se pisa con una asignación (observación **estática, no ejecutada**). **f2d NE** (un solo `issue`). **My: `alt_issue` V (`filechecker.py:1129,1187-1195,1363`), pero NO es numeración: es el *título del número* tras un guion** (`:1197`, «ALT-SERIES NAME [ISSUE TITLE]»); numeración alternativa **NE**. **Ka NE**. **Kv NE**. |
| **Posición / orden de lectura** | **My V acotado**: `reading_order` (`filechecker.py:271-283,1370`) solo en arcos (`self.sarc`) con opción `READ2FILENAME`, dígitos ≤ 3 antes del primer `-`. **CT-O, CT-C, f2d, Ka NE**. **Kv**: existe `Kavita.Services/Helpers/CblParser.cs` (listas CBL, otro concepto); orden de lectura **dentro del nombre**: **NE**. |
| **Contexto de carpeta** | **CT-O/CT-C NE**: solo el nombre (`comicarchive.py:424` pasa `self.path.name`; `filenameparser.py:279-280`). **f2d NE**: `parse.py:604` toma `Path.name`. **My V parcial**: calcula y devuelve la subcarpeta `sub` (`filechecker.py:232-256,1335,1356,1373`); que `parseit` la use para inferir serie: **NE** en `:230-1388`; uso aguas abajo: **NR**. **Ka V** `file_extraction.py:394-403,420-451` (año y volumen de carpeta; preferencia configurable). **Kv V** `BasicParser.cs:49,65,95` (`ParseFromFallbackFolders`). |
| **«N de M»** | **CT-O V** `filenameparser.py:70-81`. **CT-C V** `:1150-1200`. **f2d V** `regex.py:252-278`. **My V** `filechecker.py:413,826`. **Ka V** `file_extraction.py:47`. **Kv V** `Parser.cs:563-575`. |
| **Rangos** | **Ka V** `file_extraction.py:48` (regex) y `:129-181` (devuelve `(float, float)`; también rango de volumen, `:25`). **Kv V** `Parser.cs:893-905` (devuelve el texto `desde-hasta`). **CT-O, CT-C, f2d, My NE**: sin coincidencias de «range» en los ficheros del parser; en `f2d` el único rango es de años (`regex.py:109-111`). |

### 2.2 Cómo lo conservan

| Capacidad | Resultado por referencia |
|---|---|
| **Análisis léxico por fragmentos con posición** | **CT-C V** (el único con lexer propio): `filenamelexer.py:14-40` (`ItemType`), `:81-89` (`Item(typ, pos, val)`), consumido por `filenameparser.py:356-`. **f2d V parcial**: `tracked.py:13-25` (`TrackedText`: cada carácter conserva su índice en el nombre) y `parse.py:114-126,197` (`path_index`: una posición de inicio **por clave**, no el intervalo de cada expresión). **My V parcial**: candidatos con `position` y `mod_position` (`filechecker.py:550-570`), pero por palabras, no un lexer. **Ka V parcial**: `_find_issue_numbers` devuelve `(texto, inicio, fin)` (`file_extraction.py:271-313`), interno. **CT-O NE** (regex sobre cadena). **Kv NE** (`Parser.cs:1014-1027` devuelve una cadena). |
| **Conservación de todas las expresiones numéricas** | **Ninguna las devuelve todas como lista estructurada.** Internamente: **My** guarda `possible_issuenumbers` (`filechecker.py:465,550-570`) y devuelve una; **Ka** genera todos los candidatos (`file_extraction.py:271-313`) y devuelve un `float` (`definitions.py:665-672`: **el literal se pierde**); **CT-C** y **f2d** conservan el texto sobrante como cadena/tupla (`filenameparser.py:1099-1110`; `parse.py:554-566`, `remainders`), sin etiquetar qué es cada trozo. Salida estructurada con todas: **NE**. |
| **Registro de descartados y motivo** | **CT-C V parcial**: listas internas `used_items`, `irrelevant`, `operator_rejected` (`filenameparser.py:408-410`; uso `:487-497,997-1003`), no expuestas en `FilenameInfo` (`:315-331`) y sin motivo. **My V parcial**: solo mensajes de log (p. ej. `filechecker.py:827`). **f2d**: solo `_log` de depuración (`parse.py:128`). **CT-O, Ka, Kv NE**. Registro estructurado `(texto, motivo)`: **NE** en todas. |

### 2.3 Lectura de la matriz

- La afirmación del agente de apoyo es **verdadera en lo existente y falsa en lo que 7a exige**: hay posición (CT-C, f2d),
  candidatos internos (My, Ka), sufijos (My, Ka, Kv) y rangos (Ka, Kv); **ninguna** conserva el literal íntegro de todas las
  expresiones numéricas, **ninguna** registra descartes con motivo y **ninguna** separa «observación» de «función atribuida»
  (todas deciden: eligen *el* número).
- Dos matices que corrigen la afirmación del agente de apoyo (ver §5): `alt_issue` de Mylar3 **no** es numeración
  alternativa, y `reading_order` de Mylar3 es **solo de arcos**.
- Hallazgo nuevo: Kapowarr **colapsa el número a `float`** (`3a` → `3.01`, `file_extraction.py:63-127`). Es la
  normalización opuesta a la de 7a (conservar el literal).

## 3. Decisión por idea

Vocabulario de [`benchmark-referencias.md`](benchmark-referencias.md). **Barrera legal (CLAUDE.md §13):** ZascArr es GPL-3.0;
Mylar3, Kapowarr, Kavita y comicfn2dict son GPL-3.0, ComicTagger Apache-2.0, GuessIt LGPL-3.0, Rebulk MIT. La compatibilidad
de licencias **no** autoriza copiar: se toma la **idea** y se reimplementa con pruebas propias; no se reutiliza código,
expresiones regulares ni listas de ningún fichero sin revisar su aviso y sus obligaciones (Apache-2.0 exige conservar avisos
y NOTICE; esa revisión es previa a cualquier reutilización y no se hace aquí). Nada se instala ni se añade como dependencia
de producción (CLAUDE.md §2).

| Idea | Referencias | Decisión | Motivo |
|---|---|---|---|
| Análisis léxico por fragmentos **con posición** (`Item(typ,pos,val)`) | CT-C `filenamelexer.py:81-89` | **Construir sobre lo propio** | 7a ya exige la lista de expresiones con posición (§7.1). Se toma el patrón, no el lexer ni sus tablas de palabras. Coste: pruebas de posición propias. |
| Seguir el origen de cada carácter tras reescrituras | f2d `tracked.py:13-25` | **Adaptar** | Resuelve «posición en el nombre original» cuando se limpia antes de analizar; ZascArr guarda el intervalo de **cada** expresión, no solo el inicio por clave. |
| Candidatos numéricos con posición y filtro por contexto | My `possible_issuenumbers`; Ka `_find_issue_numbers` | **Adaptar** | Mismo problema; cambia que 7a **no elige**: devuelve todos y el motivo. Ya recogido en las fichas previas («posición + marcadores»). |
| Sufijo alfanumérico conservado (`15A`) | My lista cerrada; CT `issuestring.py`; Kv | **Mejorar** (evidencia: Ka lo convierte a decimal y My lo limita a una lista cerrada, §2.1) | 7a conserva el literal y **no atribuye** función. Criterio de «mejor» comprobable: casos S-xx de BL-INT5 sin pérdida del literal. |
| Normalizar para **ordenar** (`3a` → 3.01) | Ka `:63-127` | **Adaptar, solo para ordenar** | Ya decidido en la ficha previa; nunca sustituye al literal (7a). |
| Rango (`49-51`) | Ka `:129-181`; Kv `:893-905` | **Adaptar** | Registrar `inicio`/`fin` y sufijo final sin generar 49, 50, 51 (7a D10/D10b). Ka vincula varios números: modelo distinto (`files.issue_id` 1:1), ya rechazado en la ficha previa. |
| Numeración alternativa / secundaria | **ninguna** (ver §2.1) | **Construir sobre lo propio** | No hay referencia que adoptar; el trabajo es de 7a/7b. Mylar `alt_issue` no sirve (es título). |
| Posición de lectura en el prefijo | My `reading_order` | **Adaptar** | Idea afín (prefijo numérico ≤ 3 dígitos antes del primer `-`), pero 7a lo deja **hipótesis sin atribuir** y exige separador (§5.2); Mylar lo acepta sin separador y solo en arcos. |
| Contexto de carpeta como desempate | Ka, Kv, My | **Adoptar como pista** (ya decidido) | Sin cambios respecto a la ficha previa. |
| Registro de descartes con motivo | **ninguna** | **Construir sobre lo propio** | Las referencias solo lo tienen en logs o listas internas (§2.2). |
| Anuales/especiales por palabra | CT-C, My, Ka, Kv, f2d | **Adaptar** (ya decidido) | Vocabulario cerrado versionado; «tipo sugerido», no decidido. |
| Elegir **un** número «ganador» | todas | **Descartar para 7a** | Contradice «sin atribuir»; 7b decidirá qué hace el importador con la lista. |
| Usar un parser externo como dependencia | CT, f2d | **Descartar** | RAM en la Pi, superficie de vulnerabilidad y licencia (CLAUDE.md §2); no cubren las dimensiones de 7a. |
| **GuessIt / Rebulk** (resolución de coincidencias conflictivas con reglas) | `guessit/rules/properties/episodes.py:119-` (`season_episode_conflict_solver`), `rebulk/processors.py:45-` (`ConflictSolver`), `rebulk/match.py:1011-1058` (`Match` con `span`, `private`, `conflict_solver`) | **Adaptar el patrón; descartar el código** | **Otro dominio** (nombres audiovisuales: temporada/episodio, códecs, fuentes de vídeo). Relevante solo por su **modelo**: coincidencias con intervalo que compiten y un resolutor de conflictos declarativo, en vez de un orden fijo de regex. No hay vocabulario de cómic. Útil para pensar *cómo* 7b representaría «dos lecturas en conflicto», no *qué* reconocer. Rebulk es MIT; GuessIt LGPL-3.0; ninguno se añade. |

## 4. Fase 2 — protocolo (NO ejecutado)

**Objetivo:** medir, sobre el corpus sintético de BL-INT5, qué parte de lo que 7b necesita ya hace cualquier referencia, para
decidir si 7b debe adoptar o adaptar algo más. **Condición previa:** autorización del PO; este documento no la da.

### 4.1 Entorno aislado

- Contenedor o máquina virtual **descartable, fuera del repo** y sin acceso a la biblioteca ni a la Pi (CLAUDE.md: la Pi y
  la biblioteca no se tocan). Un directorio de trabajo por referencia, vacío al empezar; los scripts del arnés, en otro
  directorio; el intérprete con `python -I`.
- Cada referencia **fijada por el commit de §1** (hash completo) e instalada desde ese commit con las dependencias
  mínimas que su propio fichero declare; instalación con red, **ejecución sin red**.
- Entrada: **solo cadenas** (nombres de archivo sintéticos del corpus BL-INT5, S-xx y N-xx, más variantes con carpeta
  sintética). No se crean archivos de cómic ni se leen rutas reales.
- Salida: un JSON por referencia y caso con el resultado **crudo**; la normalización a las dimensiones de 7a se hace en un
  paso posterior, para no sesgar a favor ni en contra.
- Adaptadores previstos: ComicTagger (ORIGINAL y COMPLICATED vía `comicapi.utils.parse_filename`, `utils.py:198`; el tercero
  coincide con f2d y se mide con f2d); f2d (`comicfn2dict.comicfn2dict`, `parse.py:611`); Kapowarr
  (`extract_filename_data`, `file_extraction.py:316`, función pura); Mylar3 (`FileChecker(justparse=True, file=…).parseit`,
  `filechecker.py:47,230`; requiere sustituir la configuración global `mylar` por un doble mínimo: coste de arnés **alto**,
  se documenta qué se simula); Kavita (.NET; ejecutar solo `Parser` y `BasicParser`; si exige el SDK completo, se deja en
  lectura estática y se dice). GuessIt: **fuera** de la ejecución por dominio, salvo que 7b decida usar su modelo de
  conflictos y entonces se mide aparte con nombres sintéticos de ese dominio.

### 4.2 Dimensiones que se miden

Para cada caso se compara lo devuelto con la expectativa **escrita antes** de ejecutar (la del corpus BL-INT5 y 7a):

| Dimensión | Qué se cuenta |
|---|---|
| **Numeración principal** | aciertos del número principal (base y sufijo) |
| **Alternativas / secundarias** | cifras secundarias presentes en la salida, con su literal |
| **Orden de lectura** | prefijo de posición separado del número editorial |
| **Anuales / especiales** | detectados, y si el número propio queda separado del de la serie |
| **Falsas extracciones** | número devuelto que no es número de publicación (año, resolución, páginas, posición) |
| **Conservación del literal** | `03` y `12A` salen tal cual, sin perder ceros ni letras |
| **Representación de ambigüedad** | si devuelve varias lecturas/etiquetas o solo una elegida |
| **Descartes con motivo** | si informa qué cifras no leyó y por qué |
| **Tiempo y memoria** | mediana y p95 por nombre (≥ 1000 repeticiones, `perf_counter`), RSS máximo y asignaciones (`tracemalloc`) en x86; una medida en Pi solo con autorización aparte |

### 4.3 Criterio de decisión (provisional; decide el PO)

7b **necesita más** de una referencia si, sobre el corpus, se cumple **a la vez**: (a) la referencia acierta en una
dimensión de 7a **más casos que el parser actual de ZascArr**, con al menos 3 casos de diferencia; (b) **sin aumentar** las
falsas extracciones del parser actual; (c) su aportación se puede **reexpresar sin atribuir función** (no obliga a elegir un
ganador); y (d) cabe en el presupuesto de la Pi (memoria y tiempo no peores que 2× el actual). Si se cumplen, se abre ficha
de «adaptar» para esa idea concreta (nunca para la referencia entera). Si no, 7b sigue **construyendo sobre lo propio** y la
Fase 2 se archiva con lo medido. Un criterio no medible en el corpus (p. ej. orden con carpetas reales) se anota como
**NOT RUN** y no cuenta a favor ni en contra.

**Caducidad:** 60 días o un cambio de commit de cualquier referencia (procedimiento de `benchmark-referencias.md`).

## 5. Conclusión: ¿bastaban las fichas existentes para 7b?

**Para la dirección, sí; para el detalle, con tres correcciones.**

1. **Suficientes para decidir** lo que 7b hace con el contrato: las fichas ya llevaban a «construir sobre lo propio», a no
   elegir un único ganador y a tratar carpeta y `N de M` como pista. La matriz de §2 lo confirma: ninguna referencia
   conserva todas las expresiones, registra descartes con motivo ni separa observación de atribución.
2. **Incompletas (no erróneas), a ampliar con esta ficha:**
   - [`referencias-parser-matcher`](referencias-parser-matcher-2026-11-11.md) describe ComicTagger como un solo parser
     «posición + marcadores»; en realidad son **tres**, y COMPLICATED es un lexer con posición por fragmento
     (`filenamelexer.py:81-89`), el más cercano a la forma de 7a. Tampoco recoge `comicfn2dict`.
   - No recogían que **Kapowarr descarta el literal** (`float`) ni que **comicfn2dict sigue el origen de cada carácter**
     (`tracked.py:13-25`), los dos hechos que más importan a 7a/7b.
   - Las fichas previas **no** citan `alt_issue` ni `reading_order` de Mylar3; esos dos campos vienen del agente de apoyo y,
     verificados, **no** son lo que sugería: `alt_issue` es el título del número (`filechecker.py:1197`) y `reading_order`
     solo existe en arcos con opción activa (`:271-283`).
3. **Lo que no estaba y sigue sin estar:** ninguna referencia sirve de contraste para «numeración secundaria sin atribuir»
   ni para el registro de descartes. Ahí 7b **construye**, y su evidencia son las pruebas del corpus, no una referencia.

**Recomendación al PO:** fusionar esta ficha y enlazarla desde las fichas previas (hecho en esta PR en `referencias-parser-matcher`); **ejecutar la Fase 2 solo si** 7b quiere apoyarse en el modelo de COMPLICATED/f2d (posición) o en el de Kapowarr (rango);
si 7b se limita a lo ya especificado en 7a, la lectura estática basta.

## 6. Límites

- Lectura estática: ninguna referencia se ejecutó; las afirmaciones de comportamiento se limitan a los ficheros y líneas
  citados, a los commits de §1. «NE» no prueba ausencia.
- Las observaciones sobre código ajeno (p. ej. `filenameparser.py:753-755`) son lecturas, sin reproducirlas con una entrada.
- No se copió código ni expresiones regulares; no se consultó ni se envió ningún dato real a terceros.
- Estrellas, fechas y versiones son una foto del 2026-12-14.
