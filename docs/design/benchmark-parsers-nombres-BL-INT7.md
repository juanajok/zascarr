# Benchmark de parsers de nombres para BL-INT7 (2026-12-14)

> **Estado: PROPUESTA documental, previa a la implementación de BL-INT7a** (ampliación del PO, 2026-12-14: §3 bis).
> Es insumo para la especificación de BL-INT7b, **no una aprobación**: decide el PO
> (CLAUDE.md §13). No cambia código, corpus ni dependencias. **Fase 1** (lectura estática del código a un commit fijo) está
> hecha; **Fase 2** (ejecución en entorno aislado) es solo un protocolo escrito, **no se ha ejecutado**.
>
> **Actualización 2026-12-15:** la Fase 2 **semántica** para BL-INT7b (siete referencias ejecutadas en entorno aislado, Kavita NOT RUN, y Rebulk
> evaluado como componente de resolución de conflictos) está en [`benchmark-INT7b-fase2-semantica.md`](benchmark-INT7b-fase2-semantica.md). Allí se sustituye
> el criterio de coste relativo de §4.4(d) por un presupuesto absoluto (§8 de esa ficha) y se completa el componente 8 de §3 bis.2.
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

## 3 bis. Decisión por componente (orden del PO, 2026-12-14)

Esta sección **previa a la implementación de 7a** responde al orden: **1 adoptar** lo que ya existe y resuelve bien el
problema → **2 adaptar** → **3 extender** → **4 construir** solo lo que no tiene solución adecuada → **5 descartar**
(complejidad, licencia, rendimiento, mantenimiento). «Necesitamos algo distinto» solo vale si se nombra la parte concreta
insuficiente. Evidencia: §2 (lectura estática; **nada ejecutado**). La precisión sobre el corpus BL-INT5 está **NOT RUN**
hasta la Fase 2 (§4): donde una decisión depende de ella, queda **condicionada** y con la puerta escrita.

### 3 bis.1 ¿Puede un parser usarse como biblioteca detrás de un adaptador propio?

Evaluados los candidatos que son código Python importable (los .NET/Kotlin no: JVM/.NET en la Pi es un coste de RAM
descartable por sí solo, CLAUDE.md §1 y §2).

| Criterio | **comicfn2dict** (paquete completo) | **ComicTagger COMPLICATED** (`filenamelexer.py` + `filenameparser.py`) | **ComicTagger ORIGINAL** | **Kapowarr** `file_extraction.py` |
|---|---|---|---|---|
| Cobertura de 7a (§2) | número, volumen, año, formato, «N de M», `remainders`; **un valor por clave**, sin intervalo final, sin descartes | lexer con `(tipo, pos, valor)` por fragmento; el parser elige *un* número | solo regex y un número | candidatos con `(texto, inicio, fin)` internos; salida: un `float` |
| Licencia | GPL-3.0-only (`pyproject.toml:13`); **cabeceras por fichero ausentes** en `parse.py`/`regex.py`/`tracked.py`; sin aviso de origen en `regex.py` (el aviso «extracted … from lordwelch/wsfmt» es del lexer de ComicTagger, `filenamelexer.py:1-2`; ver [`benchmark-INT7-fase2-lexer.md`](benchmark-INT7-fase2-lexer.md) §1) | Apache-2.0 en `filenameparser.py:8-18` y `issuestring.py:10-20`; **`filenamelexer.py:1-2` declara derivarse de `lordwelch/wsfmt` y este de `golang/go`; el árbol de `wsfmt` no contiene fichero de licencia** (consultado el 2026-12-14) → procedencia **sin aclarar** | Apache-2.0 | GPL-3.0 (fichero único dentro de un backend que arrastra su base de datos y su configuración) |
| Dependencias transitivas | **ninguna** (`pyproject.toml: dependencies = []`); Python ≥ 3.11 (ZascArr: ≥ 3.11) | lexer: solo stdlib (`filenamelexer.py:5-10`); parser: **`text2digits`** (`filenameparser.py:34`; sus propias dependencias: **NR**). Instalar la distribución entera arrastra `pillow`, `requests`, `pyicu`, etc. (`setup.cfg:35-54`): **inaceptable** (CLAUDE.md §2) | igual que COMPLICATED | imports internos de Kapowarr (`backend.base.definitions`, `helpers`, `logging`: `file_extraction.py:9-20`): no es una biblioteca; habría que copiar el fichero |
| Tamaño (RAM/tiempo, estático) | 1350 líneas, solo `re` y `dataclasses` | lexer 424 + parser 1311 líneas; tablas de palabras en inglés | ≈ 310 líneas | 666 líneas |
| Rendimiento en Pi 4/5 | **NR** (Fase 2). Riesgo estático: `regex.py:246-251` usa grupos atómicos para evitar retrocesos: su autora ya midió coste de regex | **NR**; el lexer es lineal por construcción (máquina de estados) | NR | NR |
| Mantenimiento / actualización | muy activo (último push 2026-12-12, v1.1.5, 92 commits); API de una función (`parse.py:611`) | activo (`develop`, 2026-09); API interna, sin garantía de estabilidad; el parser cambia con la lógica de ComicTagger | idem | sin API pública |
| ¿Encaja detrás de un adaptador? | **Sí, como testigo**, no como fuente: el adaptador recibiría un dict con un valor por clave y tendría que **inferir** lo que 7a exige conservar (todas las cifras con intervalo y motivo) | **Solo el lexer** (módulo aislado): sí; **el parser no** (elige un ganador: contradice «sin atribuir») | no | no |

**Respuesta a la pregunta explícita del PO:** *ningún parser completo sirve como biblioteca detrás de un adaptador para 7a*,
por tres razones concretas y comprobadas: (1) todos **eligen un número** y descartan el resto sin dejarlo en la salida
(§2.2: «conservación de todas las expresiones» y «descartes con motivo»: **NE** en las siete); (2) los que dan posición
dan **el inicio por clave** (comicfn2dict, `parse.py:114-117`) o internamente (Kapowarr, `:271-313`), no el intervalo de
cada expresión; (3) sus vocabularios son **ingleses** (`filenamelexer.py:55-75`; `regex.py:31-33`), mientras que 7a exige
vocabulario cerrado versionado en español (`Anual`, `Especial`, `Parte`, «de»). Lo que **sí** es candidato a reutilizarse
es una pieza más pequeña: **el lexer de ComicTagger** (§3 bis.2, componente 1).

### 3 bis.2 Componente por componente

| # | Componente | Orden | Decisión y justificación (parte insuficiente de la solución existente) |
|---|---|---|---|
| 1 | **Analizador léxico** | **2 Adaptar** (condicionado) | Mejor ajuste: `filenamelexer.py` (424 líneas, stdlib, `Item(typ,pos,val)`, `:81-89`; `scan_number` agrupa dígitos y letras pegadas, `:163-172`). **Insuficiente:** (a) tabla de palabras solo en inglés (`:55-75`); (b) la clasificación de `12A` depende de `:351-353` («Assume that 80th is just text»): **no verificado sin ejecutar** (Fase 2, casos S-01, S-04, S-24); (c) no hay intervalo final (se deriva de `pos+len(val)`); (d) **procedencia sin licencia**: el lexer declara derivarse de `wsfmt`, cuyo árbol no trae licencia (§3 bis.1). **Puerta:** si la revisión legal acepta la procedencia y la Fase 2 acredita precisión, se vendoriza **solo ese fichero** con aviso Apache-2.0 y NOTICE; si no, se **reimplementa el patrón** (máquina de estados con fragmentos) con pruebas propias. En ningún caso se añade `comicapi` como dependencia. |
| 2 | **Fragmentos y posiciones** | **2 Adaptar** | Se adapta el patrón de `TrackedText` (comicfn2dict `tracked.py:13-25`: índice de origen por carácter tras limpiezas) y de `Item.pos`. **Insuficiente:** comicfn2dict guarda un inicio **por clave** (`parse.py:114-117,197`) y un valor por clave; 7a necesita **todas** las expresiones con inicio y fin (spec §7.1). Se implementa como estructura propia (dataclass), sin dependencia. |
| 3 | **Numeraciones alternativas** | **4 Construir** | Revisadas las siete referencias: **ninguna** tiene numeración alternativa de portada/acumulada/etapa (§2.1; `alt_issue` de Mylar3 es un título; `alternate` de ComicTagger es «primer número del nombre»). No hay solución que adoptar; el contrato (spec §3.3, J) es propio. |
| 4 | **Posiciones de lectura** | **3 Extender** (idea de Mylar3) | Mylar3 acepta prefijo ≤ 3 dígitos antes del primer `-` solo en arcos y con opción (`filechecker.py:271-283`). **Insuficiente para 7a:** sin separador de §5.2, sin «hipótesis sin atribuir», acoplada a configuración global. Se extiende la regla a lo que 7a define (separadores cerrados, `051 - Serie`), con código propio. |
| 5 | **Rangos y fracciones** | **2 Adaptar** | Rangos: Kapowarr `file_extraction.py:129-181` (inicio/fin) y Kavita `Parser.cs:893-905`; fracciones: `½`/`¼`/`∞` en Kapowarr `:63-127`, Kavita `:1035`, comicfn2dict `regex.py:251`. **Insuficiente:** convierten a `float`/texto normalizado y **pierden el literal** (`3a`→`3.01`); 7a conserva el literal y el sufijo final del rango (D10b) sin generar los números intermedios. Se adopta la idea de «normalizar solo para ordenar» (cálculo derivado), nunca como valor guardado. |
| 6 | **Especiales y anuales** | **2 Adaptar** | Listas de palabras en CT-C (`filenameparser.py:605-640`), Mylar3, Kapowarr (`file_extraction.py:42,54`), Kavita (`Parser.cs:783-798`). **Insuficiente:** inglesas y deciden (`annual=True`); 7a pide vocabulario cerrado en español, versionado y «tipo sugerido». Se adapta la idea; las listas se escriben de nuevo y se prueban con el corpus. |
| 7 | **Capítulos de manga** | **5 Descartar** (de 7a) | Referencias revisadas: Kavita `MangaChapterRegex` (`Parser.cs:640-`, incluye rangos `c90-98`) y Suwayomi `ChapterRecognition.kt` (`4081b05f`, MPL-2.0 declarada en `LICENSE`; el fichero **no lleva cabecera**: procedencia **NR**; devuelve `Double`, `:83-130`, literal perdido). **Motivo concreto:** el modelo capítulo/volumen no es el de 7a (serie/número/anual); mezclarlo ampliaría el contrato sin corpus que lo pruebe. Queda anotado como entrada futura de «tradición manga», no de 7a. |
| 8 | **Resolución de reglas conflictivas** | **3 Extender el patrón** | GuessIt/Rebulk (otro dominio): coincidencias con intervalo y resolutor declarativo (`rebulk/processors.py:45-`, `guessit/rules/properties/episodes.py:119-`). **Insuficiente/inadecuado:** motor genérico con su propia dependencia y reglas de vídeo; ZascArr tiene un **pequeño** conjunto de falsas extracciones (spec §4: año, resolución, páginas, posición). Se extiende el patrón («dos lecturas que se solapan → se conservan ambas con motivo») con una tabla de reglas propia. Sin dependencia (Rebulk es MIT y ligero, pero su valor aquí es conceptual). **Medido el 2026-12-15** (`benchmark-INT7b-fase2-semantica.md` §7): Rebulk puede alojar las reglas, pero su solver por defecto elimina al perdedor sin rastro, cuesta 231–366 µs por nombre y ≈ 6 MiB al importar, y tiene un solo mantenedor: **adaptar el modelo, no adoptar el paquete** (decisión del PO pendiente). |
| 9 | **Estados de incertidumbre** | **4 Construir** | Ninguna referencia representa «observación / hipótesis / sin atribuir» (§2.3): todas devuelven un valor decidido. El vocabulario `Estado(StrEnum)` de la spec §3.1 es propio y ya está aprobado. |
| 10 | **Compatibilidad E4 (BL-IA08b)** | **4 Construir** (límite) | Spec §14: una observación sintáctica **nunca** confirma una edición; el comprobador debe conocer el sistema de numeración. Las referencias no tienen comprobador equivalente; 7a **no integra** E4. Nota: todo parser que devuelva «el» número (las siete) sería **incompatible** con esa regla si su salida se consumiera como hecho; por eso ninguno se conecta a E4. |

### 3 bis.3 Criterios (resumen)

| Criterio | Resultado |
|---|---|
| Cobertura funcional | ninguna referencia cubre las dimensiones D5, D10b, D12, D13 (§2); parcial en posiciones y rangos |
| Precisión sobre el corpus sintético | **NOT RUN** (Fase 2); solo el lexer de ComicTagger y comicfn2dict son ejecutables aislados con coste bajo |
| Coste de adaptación | lexer: bajo si se vendoriza, medio si se reimplementa; parsers completos: alto (hay que **deshacer** la elección del ganador) |
| Licencia por fichero | ver §3 bis.1; **bloqueo abierto**: procedencia de `filenamelexer.py` (sin licencia aguas arriba) y cabeceras ausentes en comicfn2dict. La compatibilidad Apache-2.0 → GPL-3.0 y GPL-3.0-only → GPL-3.0 es la lectura habitual, pero **la decide el PO con revisión legal**; aquí no se asume |
| Dependencias | comicfn2dict: 0; lexer: 0; parser de ComicTagger: `text2digits` (NR); distribución `comicapi` completa: descartada |
| Rendimiento en Pi | **NR**; se mide en Fase 2 y, con autorización aparte, en la Pi |
| Mantenimiento | vendorizar un fichero pierde actualizaciones del origen (hay que registrar el commit y revisar cada 60 días); la dependencia pura de comicfn2dict las conservaría pero **no cubre** 7a |

### 3 bis.4 Conclusión sobre 7a

**7a no debe basarse en ningún parser existente como dependencia ni como base de la elección de número.** Debe basarse en:
1. **estructura y patrón propios** (fragmentos con inicio y fin, lista completa, estados cerrados), con vocabulario en español;
2. **opcionalmente, el lexer de ComicTagger** como punto de partida del analizador léxico, **solo si** (a) la revisión legal acepta su procedencia y (b) la Fase 2 mínima (§4.3) acredita que `12A`, `#03`, `Vol` y «de» salen como espera 7a;
3. **comicfn2dict como testigo** en la Fase 2 (comparar, no consumir), no como dependencia de producción.

La implementación de 7a **puede empezar por lo que no depende de esta puerta** (estructura de datos, estados, reglas de protección de §4 de la spec); el analizador léxico espera a la puerta del punto 2. Si el PO prefiere no esperar, la vía por defecto es reimplementar el patrón: es la única que no tiene bloqueo legal.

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

### 4.3 Fase 2 mínima (puerta del analizador léxico de 7a)

Si el PO quiere desbloquear solo el componente 1 (§3 bis), basta ejecutar **solo el lexer de ComicTagger y comicfn2dict**
(0 y 1 dependencias externas respectivamente) sobre los casos S-01, S-04, S-19, S-24, S-25…S-28 y N-01…N-07, sin tocar el
resto del protocolo, y anotar: ¿`12A`, `12 A`, `12-A` y `#03` salen como fragmentos distintos con posición? ¿el literal
`03` se conserva? Es la medición más barata que decide vendorizar o reimplementar.

### 4.4 Criterio de decisión (provisional; decide el PO)

7b **necesita más** de una referencia si, sobre el corpus, se cumple **a la vez**: (a) la referencia acierta en una
dimensión de 7a **más casos que el parser actual de ZascArr**, con al menos 3 casos de diferencia; (b) **sin aumentar** las
falsas extracciones del parser actual; (c) su aportación se puede **reexpresar sin atribuir función** (no obliga a elegir un
ganador); y (d) cabe en el presupuesto de la Pi (memoria y tiempo no peores que 2× el actual). Si se cumplen, se abre ficha
de «adaptar» para esa idea concreta (nunca para la referencia entera). Si no, 7b sigue **construyendo sobre lo propio** y la
Fase 2 se archiva con lo medido. Un criterio no medible en el corpus (p. ej. orden con carpetas reales) se anota como
**NOT RUN** y no cuenta a favor ni en contra.

**Enmienda 2026-12-15:** el punto (d) «no peores que 2× el actual» se sustituye por un presupuesto absoluto (≤ 150 µs añadidos por nombre, cadena completa ≤ 400 µs, ≤ 8 MiB de RSS añadido; x86 medido, Pi NOT RUN), propuesto en `benchmark-INT7b-fase2-semantica.md` §8 y pendiente de aprobación.

**Caducidad:** 60 días o un cambio de commit de cualquier referencia (procedimiento de `benchmark-referencias.md`).

## 5. Conclusión: ¿bastaban las fichas existentes para 7b? (y qué implica para 7a: §3 bis.4)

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
