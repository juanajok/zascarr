# Especificación BL-INT7a.1 — Ampliación del reconocimiento numérico de `observar_numeracion`

> **Estado: PROPUESTA para revisión del PO. Solo documento:** sin código, sin pruebas, sin migraciones, sin tocar la Pi ni la
> biblioteca. Orden SDD (CLAUDE.md §9): `spec:` (esta PR) → `test:` en rojo → implementación mínima → `refactor:`.
> **ID:** BL-INT7a.1. **Es enmienda de reconocimiento sobre BL-INT7a**
> ([`especificacion-BL-INT7.md`](especificacion-BL-INT7.md), criterios C-01…C-72, enmiendas A–L) y **conserva su carácter aditivo**.
> **Base verificada:** `origin/main` = `f8643cf6` (2026-12-15); `src/zascarr/core/numeracion.py` SHA-256 `e42ab767…` (571 líneas).
> **Fuentes de los casos (solo lectura):** `docs/design/benchmark-INT7b-fase2-semantica.md` (PR 1548, rama
> `claude/benchmark-int7b-fase2-semantica-39f9d1`, `38b22758`) y `docs/design/especificacion-BL-INT7b.md` (PR 1547, rama
> `claude/spec-bl-int7b-8ec1af`, `bac6b102`), §14 y Anexo A. **No se edita ninguno de los dos.**
> **Datos:** todos los nombres son **sintéticos** (`Zorvak`, `Quendel`, `Tavira`). Ningún nombre ni ruta de la biblioteca real.

## 0. Qué es y qué no es

**Qué es.** Cerrar las **lagunas de reconocimiento** que la medición sobre 6004 archivos y los dos benchmarks hallaron en 7a: formas
numéricas que 7a **descarta o clasifica mal por su forma**, no por su significado. Cada mejora conserva (como en 7a) literal,
posición, origen, función candidata, estado y regla.

**Qué NO es** (límites heredados de 7a §6, que siguen vigentes):

1. No cambia `parse_comic_filename` ni su salida (C-34).
2. No atribuye significado: ni a sufijos, ni a decimales, ni a `v2`, ni a «Tomo». Todo lo nuevo sale como `hipotesis` o `sin_atribuir`.
3. No toca el matcher, el importador, los vínculos, `Issue`, `files` ni la BD. Sin consumidores de `observar_numeracion` en `src/`
   (`git grep observar_numeracion -- src` solo da el propio módulo): la mejora no tiene efecto en producción.
4. No resuelve cuál de varias lecturas es la correcta: eso es BL-INT7b (resolución semántica; otras sesiones la redactan).
5. **Aditiva:** el 100 % de las pruebas de 7a (`tests/test_numeracion_observada.py`, 724 líneas) siguen verdes **sin editarse**.
   Cuando una mejora cambia un resultado vigente (solo en P0-1 y P0-3, y la enmienda M), se lista en §3 con su prueba.

## 1. Reutilización y divergencias entre documentos (CLAUDE.md §13)

| Qué | Ya especificado en | Cómo se usa aquí |
|---|---|---|
| Enmienda M «Tomo» (C-73…C-79) | Spec 7b, Anexo A | **Origen, no se duplica.** 7a.1 es la historia que la implementa (Q-8). Sus siete pruebas se ejecutan tal cual (C-A1-14). |
| Rangos, `v2`, `243-`, año antes del número, `Special #` | Benchmark 7b §0, §6 (a–e), §10 | Origen de los casos P0 y de P1-5. |
| `Zorvak.02`, `38b`, `22.1` | Spec 7b H-02, H-08, H-09 | Origen de P1-6 y P1-7. |
| Protecciones P1, P5, P7, L.14, L.16, C-21, C-27 | Spec 7a | **Se respetan**: P1-6 y P1-7 son aditivas (Q-1) y no revierten ninguna. |

**Divergencias detectadas (se exponen, no se resuelven en silencio):**

| # | Documento A | Documento B | Realidad en `f8643cf6` |
|---|---|---|---|
| D-1 | Spec 7b H-01: el arreglo es «BL-INT7a-fix1» | Anexo A de 7b: la enmienda M es «BL-INT7a-fix»; la tarea de esta PR la llama BL-INT7a.1 | Un solo nombre desde aquí: **BL-INT7a.1** (Q-8). |
| D-2 | Spec 7b H-01/H-07: «7b neutraliza el defecto (C7b-10)» | Benchmark §6a: «es una laguna de reglas de 7a, no de la capa semántica» | Se corrige en origen (P0-1); C7b-10 queda como defensa en profundidad. |
| D-3 | Spec 7b H-08 y M.4: «el número de `Tomo N` se descarta como `cifra-en-titulo`» | Spec 7b, nota de H-08: «`Zorvak Tomo 3` **no** reproduce la pérdida» | Correcto lo segundo: hoy `Zorvak Tomo 3` da `numero_escrito` `3` (`D3-SUELTO`). Lo que **cambia** con M es que deja de ser `numero_escrito` (M.3). Efecto anotado en C-A1-15. |
| D-4 | Spec 7b H-10: el patrón `#1-5 USA` pierde el 5 | La misma H-10: «el sintético no lo reproduce» | Confirmado: `#1-5 USA` ya da rango. **Sí** falla `#1 al 5 USA` (el 5 queda `cifra-en-titulo`, viola R4). |
| D-5 | Encargo: «incorporar `Special` al vocabulario» | `_TIPOS` (`numeracion.py:171`) ya trae `special`→`especial` (C-49) | `Special` **ya está**. La laguna es la regla de número propio con `#` (P0-3). |
| D-6 | Encargo: «`Annual 05 (1995)` y `199.- …` fallan» | Ejecución | **Ya funcionan** (`D7-PROPIO` + `P1-PAR`; `POS-SEP` con `.-`). Entran como pruebas de regresión positivas, no como mejora. |
| D-7 | Spec 7b H-08 propone que 7b conserve `Zorvak.02` como alternativa | Esta spec lo observa en 7a | 7a.1 **observa** (candidato); 7b **resuelve**. No se contradicen si 7b consume el candidato (Q-10). |

## 2. Estado actual reproducido contra `origin/main`

Ejecutado con `PYTHONPATH=src python3` sobre `f8643cf6` (`observar_numeracion` y `parse_comic_filename`; apéndice A). «num» = `numero_escrito`.

| # | Nombre sintético | 7a hoy | `parse_comic_filename` hoy |
|---|---|---|---|
| 1 | `Zorvak 164 - 169` | `164` descartado (`cifra-en-titulo`); num `169` (`D3-SUELTO`) | `164` |
| 2 | `Zorvak 164 al 169` · `164 AL 169` | `164` descartado; num `169` | `''` |
| 3 | `Zorvak #1 al 5 USA` | num `1` (`D3-ALMOHADILLA`); `5` descartado | `''` |
| 4 | `Zorvak #1-5 USA` · `#1 - 5 USA` · `#164 - 169` | rango (correcto) | `''` / `1` / `164` |
| 5 | `Zorvak v2 #05` · `V2 05` · `v.2 #05` · `v2` | `2` descartado `cifra-en-titulo`; sin volumen | `vol=2` (`v.2`: `vol=None`) |
| 6 | `Zorvak Annual 2008 #3` · `Especial 2008 #3` | `2008` descartado `anio-en-titulo`; num `3`; sin tipo | `2008` / `3` |
| 7 | `Zorvak Special #3` | num `3`; sin tipo ni propio (C-50 lo exige con palabra intermedia, no aquí) | `3` |
| 8 | `Zorvak Annual 05 (1995)` · `Anual 2` · `2008 Annual #3` | correcto (tipo + propio + año) | — |
| 9 | `243- Zorvak v2 216` | `243` y `2` descartados; num `216` | `216`, `vol=2` |
| 10 | `243 - Zorvak v2 216` · `199.- Zorvak 216` | posición `POS-SEP` (correcto); `v2` descartado | — |
| 11 | `Zorvak 38b` · `12a` · `Zorvak 02a (Tavira 3)` · `Zorvak Vol 02 12a` | cifra+letra descartada (`P5`); sin num | `38b`, `12a`, `2a`, `12a` |
| 12 | `Zorvak 38 b` · `38-B` | num `38 b` / `38-B` + sufijo (correcto) | `38` / `''` |
| 13 | `Zorvak 22.1` · `22.1 (Tavira)` | `22.1` descartado `decimal-sin-almohadilla` | `''` |
| 14 | `Zorvak.02` · `Zorvak.Quendel.02` · `Zorvak.02 (Tavira)` | `02` descartado `cifra-en-titulo` | `2` |
| 15 | `Zorvak%20Quendel%20` | **`20` = num (`D3-SUELTO`)**; `20Quendel` descartado `P5` | `''` |
| 16 | `Zorvak%20Quendel%2012` | `2012` **año** (`P1-SUELTO`); sin num | `2012` |
| 17 | `Zorvak Tomo 3` | num `3` (`D3-SUELTO`) | `3`, `vol=3` |

## 3. Mejoras y criterios

Convención: ids `C-A1-nn`; prueba en `tests/test_numeracion_reconocimiento_a1.py`. Cada criterio nombra **su** prueba (§7).
«Unión de forma» = lo ya vigente: nada de lo que hoy se emite desaparece salvo lo listado en «Cambia».

### 3.1 P0-1 — Rangos con espacios y con «al» (R4)

**Regla.** El rango admite, **con o sin `#`**, `-`, `–` y `a`/`al` (insensible a mayúsculas, vía el texto plegado) entre dos extremos de 1–4 cifras, con
**espacios** a ambos lados del separador. Hoy sin `#` solo vale `12-14` pegado (L.16) y `a`; con `#` valen espacios pero no `al`.

| Entrada | Salida esperada |
|---|---|
| `Zorvak 164 - 169` · `164 – 169` · `164 al 169` · `164 AL 169` · `núm. 164 al 169` · `01 al 12` · `#1 al 5 USA` | **una** `rango`, estado `observacion`, regla `D10-RANGO`; `base_inicio`/`base_fin` enteros; literal del tramo completo; `separador` = `-` o `a` como hoy y **`al`** para «al» |
| (mismos) | **ni** `numero_escrito` **ni** `base` **ni** `descartado` para ningún extremo (R4: ningún extremo se vuelve número individual) |
| `Zorvak 164-169` · `#12 - 14` · `12 a 14` · `049-051a` | **idénticos a hoy** (C-08, C-09, C-55) |
| `Zorvak 049 - 051a` | `rango` con `sufijo_fin` `a`, `funcion_sufijo` `sin_atribuir` (D10b) |

**Negativos (siguen sin ser rango; resultado idéntico a hoy):** `Zorvak 1 - 2008` y `12 - 2008` (año, L.11); `Zorvak 2000 - 2005`;
`Zorvak 169 - 164` y `3 al 3` (fin ≤ inicio); `Zorvak 12 - Tavira 14` (palabra entre extremos); `Zorvak [164 - 169]` (corchete, L.16);
`Zorvak 12 - 14 - 16` (tres extremos: no se elige ninguno como rango; sin cambio); `051 - 052 Zorvak` (extremo en la posición 0: prefijo, Q-3).

**Cambia:** `Zorvak 164 - 169` deja de dar `numero_escrito` `169`. Es la corrección de R4, no una pérdida.
**Orden:** el rango espaciado se reclama **antes** de `D3-SUELTO`, como el pegado.

### 3.2 P0-2 — `v2`, `V2`, `v.2` como candidato a volumen

**Regla.** Una `v`/`V` aislada, seguida de 1–3 cifras (con `.` opcional entre `v` y cifra), reconocida **sin «Vol» delante**, emite
`volumen` en estado **`hipotesis`** (puede ser versión de escaneo, motor, etc.), regla **`D8-V-CORTO`**, detalle `{"entero": 2, "forma": "v"|"v."}`.
Se reconoce solo si: la `v` va al principio o tras espacio/`_`/`-`; **no** va en paréntesis ni corchete; **no** la sigue letra, `.`+cifra ni `,`+cifra.

| Entrada | Salida |
|---|---|
| `Zorvak v2 #05` · `V2 05` · `v.2 #05` · `v2` | `volumen` `2` (`hipotesis`, `D8-V-CORTO`); el `2` **no** va a `descartado`; `05` sigue siendo `numero_escrito` |
| `Zorvak Vol 2` · `Vol. 2 #05` | **idénticos a hoy** (`D8-VOL`, `observacion`) |
| `Zorvak v2 Vol 3` | las dos expresiones se **conservan** (ninguna sustituye a la otra) |

**Negativos:** `v2.0` y `v1.2.3` (versión); `(v2)` y `[v2]` (siguen como hoy: `cifra-pegada-a-letra` / `etiqueta-con-cifra`, L.16); `v2b`; `dv2`;
`Zorvak-v2` (letra antes del guion); `Zorvak 3v2`.
**Cambia:** la vista `.volumen` pasa de `None` a `2` para `v2` (coincide con `parse_comic_filename`, que ya da `volume=2`). `v2` **no** genera `numero_escrito` ni `base`.

### 3.3 P0-3 — Número propio de anuales y especiales con año intercalado y `Special #N`

**Regla A (año intercalado).** `anual|annual|especial|special` + espacio + **año 1900–2099** + `#` + 1–4 cifras →
`tipo` (`hipotesis`, `VOC-…`), `anio` (`observacion`, regla **`P1-INTERCALADO`**, en lugar de `descartado` `anio-en-titulo`) y
`numero_propio` (`hipotesis`, `D7-PROPIO`, detalle `{"de": "anual"|"especial", "con_anio": true}`).
**Regla B (`Special #N`).** `especial|special` **inmediatamente** seguido de `#N` (sin palabra intermedia) → `tipo` + `numero_propio`, igual que ya hace `anual`
(`Anual #3`, C-11). Con palabra intermedia y `#` sigue mandando C-50.

| Entrada | Salida |
|---|---|
| `Zorvak Annual 2008 #3` · `Anual 2008 #3` · `Especial 2008 #3` · `Special 2008 #3` | tipo, `anio` 2008 (`P1-INTERCALADO`), propio `3`; **sin** `numero_escrito` |
| `Zorvak Special #3` · `Especial #3` | tipo `especial` + propio `3`; sin `numero_escrito` |
| `Zorvak Annual 05 (1995)` · `Anual 2` · `2008 Annual #3` | **idénticos a hoy** (regresión positiva, D-6) |

**Negativos (idénticos a hoy):** `Zorvak Special Forces #3` (C-50); `Specialty #3` y `Anualidad 2008 #3` (palabra completa, C-49); `Zorvak Anual 2008`
(sin número: el año es `anio`, no propio); `Zorvak #12 Anual 2008` (2008 no es propio, D7); `Zorvak Quendel 2099 #12` (N-03: año pegado al título sin palabra de tipo);
`Anual 2008 3` (sin `#`: fuera de alcance).
**Cambia:** `numero_escrito` `3` desaparece en las entradas A y B (pasa a `numero_propio`, como ya ocurre con `Annual #01`).

### 3.4 P1-4 — «Tomo» (y «Special»)

- **«Tomo»:** se implementa la **enmienda M** de la spec 7b (Anexo A) **sin cambios y sin duplicarla**: tipo `tomo`, función candidata propia, `VOC-TOMO`,
  `hipotesis`, C-73…C-79 tal cual están allí. No se redefine nada. Si 7b modifica la redacción, manda 7b y esta spec se actualiza primero.
- **Consecuencia que hay que ver (D-3):** `Zorvak Tomo 3` deja de dar `numero_escrito` `3` (M.3). Es el único cambio de vista fuera de P0.
- **«Special»:** ya está en el vocabulario (D-5); su mejora es 3.3-B. No hay más cambio de vocabulario.

### 3.5 P1-5 — Prefijo numérico con separador sin espacio previo

**Hallazgo (benchmark §6e):** 7a reconoce ` - `, `. `, `.- `, ` _ ` como separador de posición (A3). `243- Zorvak…` (guion pegado al número, espacio detrás) queda
con `243` descartado `cifra-en-titulo`. Los cinco equivalentes del benchmark dan el mismo resultado; se **reconstruyen** aquí con nombres mínimos propios y se verifica que
el defecto se reparte en **dos reglas**: el separador `- ` (esta sección) y `v2` (3.2). Con `243 - Zorvak v2 216` solo falla `v2`.

**Regla.** Se añade el separador **`- `** (cifra, guion, espacio, `\S`) a los de A3. Mismo tratamiento que ` - `: `posicion_lectura` `hipotesis`, regla `POS-SEP`, `separador` `-`, si hay otro número; `candidato` sin atribuir si no (A5).

| Entrada | Salida |
|---|---|
| `243- Zorvak 216` | posición `243` (`hipotesis`, `POS-SEP`) y `numero_escrito` `216` |
| `243- Zorvak v2 216` · `243- Zorvak V2 216 (2021)` · `243- Zorvak v2 #216` · `243- Zorvak Quendel v2 216 [CRG]` | posición `243`, volumen `2` (3.2), `numero_escrito` `216` (y `anio` 2021) — **idéntica clasificación en las cuatro** (C-A1-20) |
| `243- Zorvak` | `candidato` `243` sin atribuir (A5) |
| `199.- Zorvak 216` · `243 - Zorvak 216` · `051. Zorvak #34` | **idénticos a hoy** (D-6) |

**Negativos (idénticos a hoy):** `243-Zorvak 216` y `243 -Zorvak 216` (sin espacio tras el guion: sin cambio); `164-169` (rango, no prefijo);
`2011- Zorvak 5` (año de 4 cifras 1900–2099: `P1-PREFIJO`); `12.5- Zorvak` (decimal prefijo).
**Fuera (Q-7):** `243 – Zorvak` (raya) y `243-Zorvak`: A3 fijó una lista cerrada; ampliarla requiere decisión.

### 3.6 P1-6 — Sufijos y decimales descartados por forma

**Principio (Q-1, recomendado B): aditivo.** El tramo **sigue** apareciendo como `descartado` con su motivo (P5, `DEC-SIN-ALMOHADILLA`: C-21, C-27, C-30 intactos), y **además** se anota
como **`candidato`**, estado `sin_atribuir`, sobre el mismo tramo (`anotar`, sin reclamar de nuevo). Nada de lo vigente se retira; 7b decide si lo promueve.

**Regla A — cifra+letra pegada sin `#`.** Candidato `CAND-CIFRA-LETRA` si: 1–4 cifras (no año) + 1–2 letras ASCII pegadas; **cierra** el nombre o lo sigue ` (`, ` [`, guion o palabra de tipo (el mismo cierre que `D3-SUELTO`);
**no** hay ya un `numero_escrito` principal ni rango; y el token **no** está en la **lista cerrada versionada** de cifra+letra de título (`3d`, `2d`, `4k`, `8k`, `1st`, `2nd`, `3rd`, `4th`, `4x4`).
Literal **íntegro** (`38b`), detalle `{"entero": 38, "sufijo": "b", "union": "pegado"}`. No se elige mayúscula/minúscula (`38B`≡`38b` en regla; el literal se conserva).

**Regla B — decimal sin `#`.** Candidato `CAND-DECIMAL` si: 1–4 cifras + `.` o `,` + 1–2 cifras; mismo cierre; no hay `numero_escrito` ni rango; no va precedido de `v`/`vol` ni forma una versión
(`1.2.3`) ni una fecha (`12.05.2011`). Literal **íntegro** `22.1`, detalle `{"entero": 22, "decimal": ".1"}`. **Nunca** emite `numero_escrito`, `base` `22` ni `221`; el `1` no es expresión propia.

| Entrada | Salida |
|---|---|
| `Zorvak 38b` · `12a` · `02a (Tavira 3)` · `Vol 02 12a` | `descartado` P5 **y** `candidato` `CAND-CIFRA-LETRA` (`38b`, `12a`, `02a`, `12a`) |
| `Zorvak 22.1` · `22,1 (Tavira)` · `12.5` | `descartado` `DEC-SIN-ALMOHADILLA` **y** `candidato` `CAND-DECIMAL` íntegro |
| `Zorvak #38b` · `#22.1` · `38 b` · `38-B` · `12 A` | **idénticos a hoy** (C-01, C-03, C-20) |

**Negativos (sin candidato; descartado idéntico a hoy):** `Zorvak 3D` · `3D 02` · `Zorvak 2000AD` (año) · `Zorvak 4K` · `Zorvak 1st` · `Zorvak 1080p` (resolución, `P7A`) ·
`Zorvak X+66` (`P3`) · `Zorvak 12b #5` (hay `numero_escrito` principal) · `Zorvak v2.0` y `v1.2` (versión) · `Zorvak 12.5.3` · `Zorvak 12.05.2011` · `Zorvak 30 Aniversario` (`P2`).

### 3.7 P1-7 — Punto como separador entre título y número

**Regla.** Una cifra de 1–3 dígitos (ceros iniciales permitidos), **precedida por `.` y por letras** (`Zorvak.02`, `Zorvak.Quendel.02`), que **cierra** el nombre (sin extensión) o lo sigue ` (`, ` [`, guion:
`descartado` `cifra-en-titulo` **se conserva** y se anota `candidato`, `sin_atribuir`, regla **`CAND-PUNTO`**, literal `02`, detalle `{"entero": 2, "marca": "punto"}`. No promueve a `numero_escrito` (Q-1/Q-2).
Solo si no hay ya `numero_escrito` principal, rango ni volumen que la reclame.

| Entrada | Salida |
|---|---|
| `Zorvak.02` · `Zorvak.Quendel.02` · `Zorvak.02 (Tavira)` · `Zorvak.002` | `descartado` + `candidato` `CAND-PUNTO` |

**Negativos (sin candidato; resultado idéntico a hoy):** `Zorvak.2.0` (decimal) · `Zorvak.5.1` · `Zorvak.2021` y `Zorvak.Quendel.2021` (año) · `Zorvak.cbz.001` y `Zorvak.zip.002` (extensión técnica: token anterior
∈ `cbz cbr cb7 pdf epub zip rar 7z`) · `Zorvak.part1` (cifra pegada a letra) · `Zorvak.02 #5` (hay número principal) · `Zorvak.1080p` · `Zorvak.v2` (lo reclama 3.2) · `Zorvak.3D`.

### 3.8 Negativo nuevo — codificación URL `%20` NO es el número 20

**Hallazgo de la medición.** `%20` (espacio codificado) se lee hoy como número: `Zorvak%20Quendel%20` da `numero_escrito` `20` (`D3-SUELTO`); `Zorvak%20Quendel%2012` da el año `2012`.
**Regla.** `%` + dos cifras hexadecimales es **una unidad**: `descartado`, motivo **`codificacion-url`**, regla **`P7A-URL`**, literal `%20` (con el `%`). Se reclama **primero** (antes de resolución y páginas). **No se decodifica**: `%23` no es `#`.

| Entrada | Salida |
|---|---|
| `Zorvak%20Quendel%20` | dos `descartado` `%20`; sin `numero_escrito`; sin `20Quendel` |
| `Zorvak%20Quendel%2012` | `12` = `numero_escrito` (`D3-SUELTO`); **sin** `anio` 2012 |
| `Zorvak%20Quendel%20#5` | `5` = `numero_escrito` (`D3-ALMOHADILLA`); sin `descartado` `20Quendel` |
| `Zorvak%2312` | `12` suelto; **no** hay almohadilla (no se decodifica) |

**Negativos:** `Zorvak 100%` (sin hexadecimales detrás); `Zorvak 50% 20` (espacio tras `%`).

## 4. Pruebas metamórficas

Una propiedad **compara dos nombres** y exige la misma clasificación. «Clasificación» = tupla `(funcion_candidata, estado, regla)` más, según el caso, `base_inicio`/`base_fin`/`entero`/`sufijo_fin`; **no** literal ni posición.

| Id | Propiedad | Ejemplo |
|---|---|---|
| M-1 | Espacios y guiones alrededor del rango no cambian la clasificación | `Zorvak 164-169` ≡ `164 - 169` ≡ `164 – 169` ≡ `164  -  169` (rango, 164–169, `D10-RANGO`) |
| M-2 | `a`, `al`, `AL`, `Al` equivalen (salvo `separador`); los extremos no se vuelven individuales | `164 a 169` ≡ `164 al 169` ≡ `164 AL 169` |
| M-3 | Permutar mayúsculas/minúsculas no cambia la regla | `v2`≡`V2`; `Anual`≡`ANUAL`≡`anual`; `Special`≡`SPECIAL`; `38b`≡`38B`; `AL`≡`al` |
| M-4 | Añadir un sufijo de grupo `[CRG]` (o `(CRG)`) al final **no cambia lo observado**: las expresiones previas quedan **idénticas** (misma posición) | para todo nombre de §3: `observar(n)` ⊆ `observar(n + " [CRG]")` y la diferencia es vacía |
| M-5 | `_` ≡ espacio como separador en las reglas nuevas | `Zorvak_v2_05` ≡ `Zorvak v2 05`; `Zorvak_164_-_169` ≡ `Zorvak 164 - 169` |
| M-6 | La extensión (`.cbz`, `.cbr`, `.pdf`) no cambia la clasificación | todos los nombres de §3 con las tres extensiones |
| M-7 | Anteponer un título distinto (`Quendel`, `Tavira`) no cambia la clasificación de la cola | `Zorvak 164 - 169` ≡ `Quendel Tavira 164 - 169` |
| M-8 | Un negativo sigue siéndolo al permutar caso y al añadir `[CRG]` | `Zorvak 3D`, `v2.0`, `%20`, `X+66` |

## 5. Impacto sobre los corpus y los xfail

- **`tests/corpus/parser-v1.json`** (BL-INT5; 41 casos: 29 negativos, 9 defectos, 2 correctos, 1 sin acreditar): ejercita `parse_comic_filename` + `interpretar`, **no** `observar_numeracion`. Como 7a.1 no toca el parser,
  **los 9 `xfail` estrictos (C-001, C-002, C-003, C-004, C-007, C-008, C-009, C-010, C-012) siguen fallando por la misma razón; no se añade ninguno** (C-A1-37). Si uno pasara, la CI ya avisa (xfail estricto).
- **`tests/corpus/parser-instantanea-int7a.json`** (41 casos): guarda solo `parseo`. Una búsqueda por patrón (rango espaciado, `v\d`, anual/special, `N- `, cifra+letra, decimal, `.\d`, `%HH`) **no encuentra ninguno** en sus 41 nombres;
  el efecto previsto sobre `observar_numeracion` es **nulo** (91 expresiones hoy). La implementación lo **comprueba** con una instantánea de la salida de 7a **antes** del cambio (C-A1-38).
- **Riesgo medible de regresión:** (a) conjunto de expresiones perdidas por nombre en los corpus y en las pruebas de 7a (esperado: solo los cambios de §3.1, §3.3 y M); (b) falsos candidatos por regla.
  Sobre la biblioteca real se mide aparte (§6).

## 6. Procedimiento de comparación antes/después (la medición real es otra historia)

**Esta historia no ejecuta nada sobre la biblioteca ni la Pi.** Define el método; correrlo requiere autorización aparte (Q-9).

1. **Población fija.** Los mismos archivos antes y después; huella de población = SHA-256 de la lista ordenada de **ids de BD** (no de nombres) + n. Si la huella difiere, la comparación no vale.
2. **Salida por archivo, solo agregados y ids:** por id, la tupla ordenada `(funcion_candidata, estado, regla)` (sin literal ni nombre). Guion y resultados en bruto **fuera del repo** (como en 7b §13).
3. **Comparación:** por `(funcion, regla)`: altas, bajas y cambios (`numero_escrito`, `descartado`, `candidato`, `volumen`, `rango`). **Criterios de paso prefijados:** (i) ninguna baja ni cambio fuera de las reglas listadas en §3
   (`D10-RANGO`, `D3-SUELTO` de rangos, `D3-ALMOHADILLA`→`D7-PROPIO`, `P1`→`P1-INTERCALADO`, `numero_escrito` de «Tomo»); (ii) cero `descartado` retirados en P1-6, P1-7, URL (aditivas); (iii) `parse_comic_filename` byte a byte igual.
4. **Adjudicación:** muestra de **N ids por regla nueva** (N lo fija el PO) que la persona revisa fuera del repo; resultado agregado (verdaderos/falsos candidatos), sin nombres.
5. **Contraste con el parser:** tasa de coincidencia de `numero_escrito` con `issue_number` antes y después; solo informativa.

## 7. Tabla criterio → prueba (`tests/test_numeracion_reconocimiento_a1.py`)

| Criterio | Prueba | Qué comprueba | § |
|---|---|---|---|
| C-A1-01 | `test_a1_rango_con_espacios_y_con_al_es_rango` | las siete entradas de 3.1 → un `rango` `D10-RANGO` con extremos y `separador` | 3.1 |
| C-A1-02 | `test_a1_rango_no_elige_ningun_extremo_r4` | sin `numero_escrito`/`base`/`descartado` de extremo | 3.1 |
| C-A1-03 | `test_a1_rango_conserva_literal_posicion_y_separador_al` | `164 al 169`: literal íntegro, `inicio`/`fin`, `separador` `al` | 3.1 |
| C-A1-04 | `test_a1_rango_negativos_no_cambian` | año, decreciente, palabra entre, corchete, tres extremos, posición 0 | 3.1 |
| C-A1-05 | `test_a1_rango_formas_vigentes_identicas` | `164-169`, `#12 - 14`, `12 a 14`, `049-051a` = hoy; `049 - 051a` con `sufijo_fin` | 3.1 |
| C-A1-06 | `test_a1_v_corta_es_candidato_a_volumen` | `v2`, `V2`, `v.2`, `v2` solo → `volumen` `hipotesis` `D8-V-CORTO` | 3.2 |
| C-A1-07 | `test_a1_v_corta_negativos` | `v2.0`, `v1.2.3`, `(v2)`, `[v2]`, `v2b`, `dv2`, `Zorvak-v2`, `3v2` | 3.2 |
| C-A1-08 | `test_a1_v_corta_no_sustituye_a_vol_ni_genera_numero` | `Vol 2` = hoy; `v2 Vol 3` conserva ambas; sin `numero_escrito` por `v2` | 3.2 |
| C-A1-09 | `test_a1_anual_y_especial_con_anio_intercalado` | `Annual/Anual/Especial/Special 2008 #3` → tipo, `P1-INTERCALADO`, propio | 3.3 |
| C-A1-10 | `test_a1_special_con_almohadilla_es_numero_propio` | `Special #3`, `Especial #3` → tipo + propio | 3.3 |
| C-A1-11 | `test_a1_anual_especial_negativos` | `Special Forces #3`, `Specialty #3`, `Anualidad 2008 #3`, `Anual 2008`, `#12 Anual 2008`, `2099 #12`, `Anual 2008 3` | 3.3 |
| C-A1-12 | `test_a1_anual_formas_vigentes_identicas` | `Annual 05 (1995)`, `Anual 2`, `2008 Annual #3` = hoy | 3.3 |
| C-A1-13 | `test_a1_anual_pasa_de_numero_escrito_a_propio` | `Annual 2008 #3` y `Special #3`: `numero_escrito` `None` | 3.3 |
| C-A1-14 | `test_a1_enmienda_m_tomo_cumple_c73_a_c79` | ejecuta C-73…C-79 de 7b Anexo A **sin copiarlos** (se importan o se citan por id) | 3.4 |
| C-A1-15 | `test_a1_tomo_ya_no_es_numero_escrito` | `Zorvak Tomo 3`: `numero_escrito` `None` (hoy `3`, D-3) | 3.4 |
| C-A1-16 | `test_a1_prefijo_guion_pegado_es_posicion_hipotesis` | `243- Zorvak 216` → `POS-SEP`; `243- Zorvak` → candidato | 3.5 |
| C-A1-17 | `test_a1_prefijo_formas_vigentes_identicas` | `199.- Zorvak 216`, `243 - Zorvak 216`, `051. Zorvak #34` = hoy | 3.5 |
| C-A1-18 | `test_a1_prefijo_negativos` | `243-Zorvak 216`, `243 -Zorvak 216`, `164-169`, `2011- Zorvak 5`, `12.5- Zorvak` | 3.5 |
| C-A1-19 | `test_a1_prefijo_con_v2_combina_posicion_volumen_y_numero` | `243- Zorvak v2 216`: posición + volumen + `216` | 3.5 |
| C-A1-20 | `test_a1_prefijo_cuatro_variantes_fieles_misma_clasificacion` | las cuatro variantes de 3.5 | 3.5 |
| C-A1-21 | `test_a1_cifra_letra_sin_almohadilla_es_candidato_integro` | `38b`, `12a`, `02a (Tavira 3)`, `Vol 02 12a`: descartado **y** `CAND-CIFRA-LETRA` | 3.6 |
| C-A1-22 | `test_a1_cifra_letra_formas_vigentes_identicas` | `#38b`, `38 b`, `38-B`, `12 A` = hoy | 3.6 |
| C-A1-23 | `test_a1_decimal_sin_almohadilla_es_candidato_integro_nunca_22_ni_221` | `22.1`, `22,1`, `12.5`: `CAND-DECIMAL`, sin `base`/`numero_escrito`, ninguna expresión `22` ni `221` | 3.6 |
| C-A1-24 | `test_a1_cifra_letra_y_decimal_negativos` | `3D`, `3D 02`, `2000AD`, `4K`, `1st`, `1080p`, `X+66`, `12b #5`, `v2.0`, `12.5.3`, `12.05.2011`, `30 Aniversario` | 3.6 |
| C-A1-25 | `test_a1_cifra_letra_y_decimal_conservan_el_descartado` | C-21 y C-27 **sin editar** siguen verdes; `descartados` idénticos a hoy | 3.6 |
| C-A1-26 | `test_a1_punto_entre_titulo_y_numero_es_candidato` | `Zorvak.02`, `Zorvak.Quendel.02`, `.02 (Tavira)`, `.002`: descartado **y** `CAND-PUNTO` | 3.7 |
| C-A1-27 | `test_a1_punto_negativos` | `.2.0`, `.5.1`, `.2021`, `.Quendel.2021`, `.cbz.001`, `.zip.002`, `.part1`, `.02 #5`, `.1080p`, `.v2`, `.3D` | 3.7 |
| C-A1-28 | `test_a1_codificacion_url_no_es_numero` | `Zorvak%20Quendel%20` → `%20` descartado `codificacion-url`, sin `numero_escrito` | 3.8 |
| C-A1-29 | `test_a1_codificacion_url_no_crea_anio_ni_p5` | `%2012` → `12` número, sin `anio` 2012; `%20#5` sin `20Quendel` | 3.8 |
| C-A1-30 | `test_a1_codificacion_url_no_se_decodifica` | `%23` no es `#`; `100%` y `50% 20` no se protegen | 3.8 |
| C-A1-31 | `test_a1_no_cambia_parse_comic_filename` | para los 41 casos de la instantánea y todos los nombres de §3: salida del parser idéntica (C-34) | 0 |
| C-A1-32 | `test_a1_suite_de_7a_intacta` | `tests/test_numeracion_observada.py` no se edita (guarda estática por huella del fichero) | 0 |
| C-A1-33 | `test_a1_posiciones_literal_y_json_de_las_nuevas` | `nombre[inicio:fin] == literal`, `a_dict()` serializable, sin nombre ni carpeta (C-36, C-43) | 0 |
| C-A1-34 | `test_a1_estados_nuevos_nunca_observacion_de_funcion` | `candidato` `sin_atribuir`; `volumen` v-corto, `tipo`, `numero_propio` `hipotesis`; vocabulario cerrado (C-32) | 0 |
| C-A1-35 | `test_a1_no_atribuye_significado` | ni `38b`, ni `22.1`, ni `v2`, ni `Tomo 3` llevan campo de acreditación, copia o equivalencia (C-57, C-61) | 0 |
| C-A1-36 | `test_a1_modulo_sigue_puro` | C-33 y C-37 se reejecutan sobre el módulo ampliado | 0 |
| C-A1-37 | `test_a1_no_se_anaden_xfail_y_los_nueve_siguen_estrictos` | los 9 `xfail` de `parser-v1.json` intactos; ningún `xfail` nuevo en los ficheros de 7a/7a.1 | 5 |
| C-A1-38 | `test_a1_instantanea_de_salida_de_7a_solo_cambia_donde_se_dijo` | huella de `observar_numeracion` sobre los 41 nombres idéntica a la previa al cambio | 5 |
| C-A1-M1…M8 | `test_a1_metamorfica_espacios_y_guiones_del_rango` · `…_al_y_mayusculas` · `…_permutar_mayusculas` · `…_sufijo_de_grupo_no_cambia_lo_observado` · `…_guion_bajo_equivale_a_espacio` · `…_extension` · `…_titulo_distinto` · `…_negativos_estables` | M-1…M-8 de §4 | 4 |

## 8. Preguntas abiertas para el PO

| Id | Pregunta | Recomendación |
|---|---|---|
| Q-1 | P1-6/P1-7: ¿**aditivo** (el tramo sigue `descartado` **y** se anota `candidato`) o **sustituir** el `descartado` por `candidato`? Sustituir contradice C-21, C-27 y L.14. | **Aditivo**: cero pruebas de 7a editadas; 7b elige. |
| Q-2 | ¿Alguna de estas formas (`38b`, `22.1`, `.02`) debe promoverse a `numero_escrito` en 7a.1, o solo observarse? | Solo observar; promover es resolver, y eso es 7b. |
| Q-3 | Rango espaciado en la posición 0 (`051 - 052 Zorvak`): ¿rango o prefijo? | Prefijo (se excluye del rango): A3 ya fija ` - ` como separador de posición. |
| Q-4 | `(v2)` y `[v2]`: ¿se reconocen como volumen? | No (se mantiene L.16: son versión/etiqueta de escaneo). |
| Q-5 | `Zorvak v2` sin otro número: ¿volumen `hipotesis` igualmente? | Sí; el parser ya da `vol=2` y es hipótesis. |
| Q-6 | `Special #3` / `Especial #3` sin palabra intermedia: ¿número propio (como `Anual #3`) o número de la serie? | Propio, `hipotesis` (simetría con `anual`); C-50 queda para la palabra intermedia. |
| Q-7 | ¿Ampliar la lista cerrada de separadores de posición de A3 a `243 – Zorvak` (raya) y `243-Zorvak`? | No en esta historia; medir primero. |
| Q-8 | ¿BL-INT7a.1 es la «historia aparte» que implementa la enmienda M (hoy «BL-INT7a-fix» en 7b)? ¿Se acepta que `Zorvak Tomo 3` pierda `numero_escrito`? | Sí a ambas; un solo nombre. |
| Q-9 | Medición real antes/después (§6): ¿cuándo y con qué autorización? ¿N de la muestra? | Historia aparte, tras el verde de 7a.1. |
| Q-10 | `Zorvak.02`: ¿7a.1 observa y 7b resuelve (D-7), o 7b lo conserva por su cuenta? | 7a.1 observa; 7b consume `CAND-PUNTO`. |

## 9. Qué queda fuera

- Resolución semántica y elección entre lecturas (BL-INT7b: `RS-*`, `tomo_unico`, «N de M» como parte, «Año N»).
- `serie` contaminada por la palabra de tipo (H-05; BL-INT7c).
- «Año N» argumental (H-03, PM-6); `Año N #25 - Anual`.
- Cambios en `parse_comic_filename`, matcher, importador, vínculos, `Issue`, interfaz y textos visibles.
- Separadores de posición adicionales (Q-7) y `Anual 2008 3` sin `#`.
- Cualquier medición sobre la biblioteca real o la Pi (§6, historia aparte).
- Modificar `especificacion-BL-INT7.md` o los ficheros de 7b: si hace falta enmendar 7a, se hace en una enmienda propia con su revisión.

## 10. Definición de hecho (de la implementación futura)

C-A1-01…C-A1-38 y las ocho metamórficas en verde; rojo previo acreditado en la PR; suite de 7a sin editar; `parser-v1.sha256` sin cambios; los 9 `xfail` intactos;
`docs/BACKLOG.md` con la nota «cómo se cerró» (CLAUDE.md §9); esta spec actualizada **antes** de cualquier divergencia de código.

## Apéndice A — Cómo se reprodujo §2

```bash
PYTHONPATH=src python3 - <<'EOF'
from zascarr.core.numeracion import observar_numeracion
from zascarr.utils.naming import parse_comic_filename
for n in ("Zorvak 164 al 169.cbz", "Zorvak v2 #05.cbz", "Zorvak.02.cbz", "Zorvak%20Quendel%20.cbz"):
    o, p = observar_numeracion(n), parse_comic_filename(n)
    print(n, p.issue_number, p.volume, [(e.literal, e.funcion_candidata, e.regla) for e in o.expresiones])
EOF
```

Sobre `f8643cf6`, sin red ni disco. Todos los nombres de §2 salen de ese procedimiento; los literales reales de la medición no figuran en el repositorio.
