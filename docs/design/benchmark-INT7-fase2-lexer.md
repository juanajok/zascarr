# BL-INT7: puerta del lexer de ComicTagger — procedencia, Fase 2 mínima y recomendación (2026-12-14)

> **Estado: DECIDIDO por el PO (2026-12-14): alternativa C aprobada; ComicTagger no se incorpora** (§9). Cierra la «puerta» de [`benchmark-parsers-nombres-BL-INT7.md`](benchmark-parsers-nombres-BL-INT7.md)
> (§3 bis.4). **No decide el PO por sí misma:** la conclusión legal es suya y es **requisito de elegibilidad, no puntúa**.
> No cambia código ni dependencias del repo. Los guiones de medición y los resultados en bruto viven **fuera del repo**
> (carpeta de notas de la sesión); aquí solo se describen y se enlazan sus huellas. **Solo datos sintéticos.**

## 0. Respuesta corta

1. **El lexer de ComicTagger resuelve bien lo léxico** (posición y literal de las 200 expresiones numéricas del conjunto, 200/200
   tras un parche de 25 líneas; 199/200 sin él) **y mal lo que 7a necesita encima**: reconoce 5 de 44 palabras del vocabulario
   (solo las inglesas) y no decide nada semántico.
2. **Pero lo léxico nunca fue el coste de 7a.** La implementación propia de referencia (alternativa C) **no tiene lexer**: son
   ~500 líneas de reglas sobre expresiones regulares. De los 71 criterios de 7a, un lexer **cubre directamente 7**; para **46** da
   solo la materia prima y las reglas hay que escribirlas igual; **18** no dependen de cómo se trocee el nombre (§5). Adoptar el
   lexer **añade** una capa y no quita ninguna regla.
3. **Puntuación (pesos del PO): C 4,4 · B 2,7 · A 2,4** sobre 5; C gana en 7 de 8 escenarios de pesos; solo gana B si se
   puntúan **únicamente** literales y rendimiento (§6).
4. **Recomendación (aprobada, §9):** **no mantener un lexer propio *ni* adoptar el de ComicTagger para 7a**; seguir con C y fijar el contrato de
   «fragmento» (`literal`, `inicio`, `fin`, `tipo`) para poder enchufar un lexer **si un disparador medible lo pide** (§7).
   Elegibilidad legal del lexer de ComicTagger: **no resuelta** (§1); no hace falta resolverla si el PO acepta la recomendación.

## 1. Procedencia y licencia (requisito de elegibilidad; la conclusión es del PO)

Evidencias, todas con ruta/commit. Revisión estática y consultas de lectura a GitHub; nada ejecutado.

### 1.1 `comicapi/filenamelexer.py` (ComicTagger `fa11a3456cbe`, `develop`)

| Hecho | Evidencia |
|---|---|
| Licencia del repo | `LICENSE` en la raíz: Apache-2.0 (sha256 `cfc7749b…d30`); `setup.cfg:9`; insignia en `README.md:7`. No hay fichero `NOTICE` ni `NOTICE.*` en el árbol. |
| Cabecera **del propio fichero** | **Sin aviso de licencia ni de copyright.** Solo dos líneas de comentario que dicen que el código es «extraído y mutilado» de `lordwelch/wsfmt`, que a su vez lo es de `text/template/parse` de Go (`filenamelexer.py:1-2`). Los otros dos ficheros del módulo (`filenameparser.py:6-18`, `issuestring.py:8-20`) sí llevan «Copyright 2012-2014 ComicTagger Authors» y el texto de Apache-2.0. |
| Historia | Introducido en `205d337` (2022-04-29, «Add new filename parser», Timmy Welch). El comentario de origen se añadió en `20ec8c3` (2022-06-23, «Add comments stating origin of new parser»). 24 commits tocan el fichero; el último es `c608ff8` (2022-11-22, «Improve typing»): **sin cambios de comportamiento desde hace más de 4 años**. |
| Autoría | Los commits del fichero son de `lordwelch` y de `Timmy Welch`, **con el mismo correo** (`timmy@narnian.us`). El propietario de `lordwelch/wsfmt` en GitHub es `lordwelch`, y el código de ese repo importa módulos bajo `timmy.narnian.us/git/timmy/wsfmt/...`. **Lectura:** es la misma persona (inferencia por alias, correo y dominio; no confirmada). |
| Origen aguas arriba 1: `wsfmt` | Repo `lordwelch/wsfmt` (creado 2019-08-22, último push 2019-08-22): **sin `LICENSE` ni `README`** en el árbol (consultado el 2026-12-14); GitHub no detecta licencia. Sin licencia explícita, el código no se puede reutilizar salvo permiso del autor; si el autor es quien lo aportó a ComicTagger bajo Apache-2.0, ese permiso existe **para la versión de ComicTagger**. |
| Origen aguas arriba 2: Go | `golang/go` es BSD-3-Clause (`LICENSE`, «Copyright 2009 The Go Authors»). Su condición es **conservar el aviso de copyright, la lista de condiciones y el descargo** en toda redistribución de fuente. **El fichero de ComicTagger no incluye ese aviso**, solo una URL en un comentario. **No he comparado el fichero con `text/template/parse/lex.go`**: cuánto hay de derivado queda **NR**. |
| Contribuciones de terceros | Además del autor, solo toca el fichero un bot de pre-commit (`df76274`). No hay CLA ni DCO a la vista (`CONTRIBUTING.md` no menciona licencia; revisión a fondo: **NR**). |

**Obligaciones de Apache-2.0 aplicables si se reutilizara el fichero (§4 de la licencia, lectura del texto en `LICENSE`):**
entregar copia de la licencia; marcar de forma visible los ficheros modificados (alternativa **B**); conservar los avisos de
copyright y de atribución; y, si existiera `NOTICE`, incluir sus avisos (aquí **no existe**, la obligación queda vacía).
**Compatibilidad con GPL-3.0:** la lectura habitual es que Apache-2.0 es compatible con GPLv3 (no con GPLv2); **no está
verificada aquí y la decide el PO**. Además, vendorizar el fichero obligaría a **añadir el aviso BSD-3 de Go** si hay partes
derivadas, y a dejar escrito qué se sabe de `wsfmt`.

### 1.2 `comicfn2dict` (`9a9d363d9cbd`, v1.1.5)

| Hecho | Evidencia |
|---|---|
| Licencia del repo | `LICENSE`: texto completo de GPL-3.0; `pyproject.toml:13`: `GPL-3.0-only`; GitHub: GPL-3.0. |
| Cabeceras por fichero | **Ausentes** en `parse.py`, `regex.py`, `tracked.py` (empiezan con docstring de módulo). Es habitual con una licencia a nivel de repo; no hay aviso de copyright por fichero. |
| Origen de `regex.py` | Creado en el commit inicial `f5447bf` (2023-12-21, AJ Slater). **No contiene ninguna mención a `wsfmt`, a Go ni a otro origen** (`grep` en todo el árbol: solo `NEWS.md:224,246` agradece a `@lordwelch` el soporte de Python 3.9 y casos de prueba, **no código**). Autores del historial: AJ Slater (90 commits), Brian Pepple (1), Han Ming (1). |
| Dependencias | `pyproject.toml: dependencies = []`; solo biblioteca estándar. |
| Compatibilidad con ZascArr | Mismo texto de licencia (GPLv3) ⇒ sin fricción de licencia **como dependencia**; copiar código requiere además revisar autoría fichero a fichero (aquí no se copia). La decide el PO. |

> **Errata de la ficha anterior.** En [`benchmark-parsers-nombres-BL-INT7.md`](benchmark-parsers-nombres-BL-INT7.md) §3 bis.1
> se dijo que `regex.py:1-2` de comicfn2dict lleva el aviso de `wsfmt`. **Es falso:** ese aviso está en el lexer de ComicTagger
> (`filenamelexer.py:1-2`); comicfn2dict no lo tiene. Se corrige en esta misma PR.

### 1.3 Resumen para el PO (sin puntuar)

| Pieza | Elegible hoy | Qué falta para serlo |
|---|---|---|
| Lexer de ComicTagger (A, B) | **No resuelto** | decidir sobre la procedencia (`wsfmt` sin licencia; aviso BSD-3 de Go ausente) y la compatibilidad Apache-2.0 → GPL-3.0; añadir NOTICE/atribuciones |
| comicfn2dict (testigo) | Sí, como dependencia GPL-3.0 | nada para uso como testigo; no se propone como dependencia (§7) |
| C (propia) | Sí | — |

## 2. Entorno y método

- **Descarga única** de cada tercero a un directorio nuevo y vacío, **sin `.git`**, con `git archive` de los commits fijados:
  ComicTagger `fa11a3456cbe5aa9f54f47bdc374ba26b2b946f3` (ficheros `comicapi/__init__.py`, `filenamelexer.py`,
  `issuestring.py`, `LICENSE`) y comicfn2dict `9a9d363d9cbd89d07771c3a0d7da90c8135895c5` (paquete `comicfn2dict` y `LICENSE`).
  **Huellas sha256** (manifiesto completo en las notas de la sesión): `filenamelexer.py` `c7c49bc1…017d`, `issuestring.py`
  `4eb4f9ec…b4b2`, comicfn2dict `parse.py` `834f2394…a0a8`, `regex.py` `34f66467…c21d`, `tracked.py` `1c95bb67…6133c`.
- **Inspección previa a la ejecución:** los ficheros importan solo biblioteca estándar (`calendar`, `os`, `unicodedata`,
  `enum`, `itertools`, `re`, `dataclasses`, `pathlib`…); sin `subprocess`, sockets, `eval`, `exec`, `pickle` ni acceso a red.
- **Ejecución sin red y aislada:** `unshare -rn python3 -I …` (espacio de red vacío; se comprobó que una conexión falla con
  «Network is unreachable»), desde un directorio de trabajo distinto del descargado, sin escribir bytecode. Los guiones están
  fuera del repo.
- **Datos:** **125 nombres sintéticos**: los 35 del corpus BL-INT5 (`S-xx`, `N-xx`) y los 90 distintos que aparecen como
  literales de cadena en `tests/test_numeracion_observada.py` de la PR 1538 (congelada, solo lectura).
- **Referencia comparativa C:** `src/zascarr/core/numeracion.py` del commit `0d0f13e6` de la rama local `impl-int7a-local`
  (copiado a la carpeta temporal; **no se ha empujado ni se ha tocado la PR 1538**). Los «71 criterios pasan» son la
  afirmación de la sesión que la escribió: **esta sesión no las reejecutó; el PO sí, §9.1** (no hay `pytest` instalado y no se instalan
  dependencias); aquí solo se llama a `observar_numeracion` sobre los 125 nombres.
- **Alternativas** (el PO las pidió así):
  **A** = lexer de ComicTagger **tal cual** tras un adaptador (que solo lee `(inicio, valor, tipo)` de sus elementos);
  **B** = lexer **adaptado** con un parche **fuera del repo** de 25 líneas modificadas: (1) un tipo nuevo para «cifra seguida
  de letras» (el original la clasifica como texto); (2) vocabulario español (`anual`, `especial`, `parte`, `de`, `avance`,
  `adelanto`, `variante`) en su tabla de palabras; (3) no tragarse una coma o punto finales como parte del número; (4) un
  atributo `fin`. Cada cambio estaría **marcado como modificado** (Apache-2.0 §4b);
  **C** = implementación propia de referencia; **F2D** = comicfn2dict, **testigo**: no es lexer, devuelve un valor por clave.
- **Oráculo léxico independiente de C:** cada expresión numérica del nombre (cifras con su separador decimal y las letras
  pegadas, p. ej. `12A`, `012a`, `12.5`) con su posición. Mide **solo lo léxico**; no dice si un número es el editorial.

## 3. Hallazgos concretos del lexer (A), por lectura y ejecución

| Hallazgo | Detalle |
|---|---|
| Literal y posición | Cada cifra sale con su posición exacta y su literal, **incluidos ceros y letras** (`012a`, `12B`, `34B`). El `#` forma parte del valor (el adaptador lo quita). |
| `12A` sin `#` | Se clasifica como **texto**, no como número (consecuencia de `filenamelexer.py:351-353`: decide por el último carácter); `#12A` sale como número de entrega. Posición y literal se conservan. |
| Pegado / separado | `12A`, `12 A` y `12-A` son fragmentos distintos con posiciones distintas (`12`+`A` separados por hueco o por un operador): la unión es derivable de las posiciones. |
| Rango | `049-051a`: `049`, `-`, `051a` por separado; el lexer no sabe que es un rango (lo decidiría la capa de reglas). |
| Coma final | `(etapa 2, n. 3)`: el literal sale como `2,` (el lexer acepta comas dentro de la cifra, `:164-166`). **Único fallo léxico de 200**; lo corrige el parche B. |
| Vocabulario | Solo inglés: **5 de 44** palabras del vocabulario de 7a se tipan; las 44 se localizan como fragmentos de texto. Con el parche B: 40 de 44 (las 4 restantes son `recopilación`, que el parche no añadió). |
| Descartes con motivo | **No existen** (el lexer no descarta: delega en el parser). |

## 4. Resultados (125 nombres, 200 expresiones numéricas)

| Medida | A: lexer tal cual | B: lexer adaptado | C: propia | F2D (testigo) |
|---|---:|---:|---:|---:|
| Expresión cubierta (su texto está en la posición correcta, dentro de un fragmento) | 200 | 200 | 200 | **125** |
| Fragmento exacto en la posición (literal íntegro, sin `#`) | 199 | 200 | 162 ¹ | 125 |
| Con sufijo de letra, literal íntegro (de 29) | 29 | 29 | 28 ¹ | **23** |
| Clasificada como número por el propio componente | 193 | 200 | 162 ¹ | — |
| Palabras del vocabulario de 7a, tipadas (de 44) | 5 | 40 | — ² | — |
| Excepciones | 0 | 0 | 0 | 0 |
| Tiempo medio por nombre (x86, Python 3.14, 200 pasadas) | ≈ 270 µs | ≈ 245 µs | ≈ 140 µs | ≈ 125 µs |
| Pico de asignaciones en 125 nombres (`tracemalloc`) | 10,5 KiB | 10,4 KiB | 4,5 KiB | 6,6 KiB |
| RSS añadido al importar | ≈ 1,2 MiB | ≈ 1,4 MiB | ≈ 4,7 MiB ³ | ≈ 3,3 MiB |

¹ C devuelve los rangos y «N de M» como **una expresión única** (`12-14`, `3 de 5`), de modo que 38 de las 200 cifras no
aparecen como fragmento propio aunque **sí están cubiertas** en posición (fila 1). Es una diferencia de representación, no de
pérdida.
² C no tipa «palabras»: aplica el vocabulario dentro de sus reglas.
³ Incluye importar `zascarr.core.interpretaciones` y `zascarr.utils.naming`, no solo el módulo.

Lectura: **los dos lexers y C conservan las 200 cifras**; comicfn2dict **no** (pierde 75: devuelve un valor por clave y las
cifras que no clasifica van a `remainders` sin posición; ver Fase 1). El tiempo varía ±20 % entre pasadas: es un orden de
magnitud (0,1–0,3 ms por nombre en x86), no una cifra de la Pi (**NOT RUN**, §8). Con un factor de 3–5× entre un x86 y una
Pi 4, ≈ 1 ms por nombre ⇒ unos segundos para varios miles de archivos: **no es discriminante**.

## 5. Contrato de 7a: ¿qué parte es léxica?

Los 71 criterios de `tests/test_numeracion_observada.py` repartidos según lo que exigen (clasificación mía, revisable):

| Grupo | Criterios | N.º | Qué aporta un lexer |
|---|---|---:|---|
| **Léxicos**: literal, sufijo pegado/espaciado, base, posiciones | C-01…C-06, C-43 | 7 | basta con fragmentos y un adaptador trivial |
| **Reglas sobre fragmentos**: rangos, anual y especial con número propio, «N de M», volumen, posición de lectura, decimales, protecciones (año, aniversario, `+`, carpeta, resolución, páginas, corchetes), descartes con motivo, secundarias, alternativas, vocabulario | C-08…C-30, C-45…C-56, C-59, C-60, C-62…C-69 | 46 | **solo la materia prima**; las reglas, el vocabulario cerrado y los estados hay que escribirlos igual |
| **Independientes del troceo**: estados cerrados, pureza, no modificar el parser, serialización, no vincular, corpus sintético, tupla como fuente, no atribuir | C-07, C-31…C-42 (salvo C-43), C-44, C-57, C-58, C-61, y la guarda de regresión | 18 | nada |

**Consecuencia:** con A o B, la capa semántica (46 criterios) se escribe **sobre fragmentos** en lugar de **sobre regex**; la
cantidad de reglas es la misma, y se suma un adaptador (fragmentos → expresiones con estado, regla y procedencia) más el
fichero de un tercero a mantener o vigilar.

## 6. Puntuación (orientativa; escala 0–5 por criterio)

| Criterio (peso PO) | A | B | C | Justificación (medida o hecho) |
|---|---:|---:|---:|---|
| Cobertura del contrato 7a (30 %) | 1 | 2 | 5 | A cubre 7 de 71 de forma directa (§5); B añade vocabulario (5→40 de 44) y clasificación (193→200); C cubre los 71 según la sesión que la escribió (71 pruebas repetidas por el PO, §9.1) |
| Conservación de literales y posiciones (20 %) | 4 | 5 | 4 | A: 199/200 (falla la coma final); B: 200/200; C: 200/200 cubiertas, 162 como fragmento propio (rangos y «N de M» como expresión única) |
| Coste de mantenimiento (20 %) | 2 | 2 | 4 | A/B: ≈ 424 líneas ajenas + adaptador + reglas nuestras sobre fragmentos (≥ lo mismo que C); B suma además rebasar el parche. C: ≈ 500 líneas, todas propias |
| Complejidad de adaptación (15 %) | 3 | 2 | 5 | A: adaptador + puerta legal; B: además parche marcado (Apache §4b) y vocabulario nuestro; C: ninguna (**sesgo a favor de C**: ya existe; ver sensibilidad) |
| Rendimiento y memoria en Pi (10 %) | 3 | 3 | 4 | x86: A ≈ 270 µs, B ≈ 245 µs, C ≈ 140 µs por nombre; todos viables; Pi **NOT RUN** |
| Facilidad de actualización (5 %) | 3 | 2 | 3 | El lexer lleva 4 años sin cambios (poca necesidad de actualizar, pero tampoco correcciones aguas arriba); B obliga a reaplicar el parche; C no tiene origen que actualizar (neutral) |
| **Total (pesos del PO)** | **2,4** | **2,7** | **4,4** | |

**Sensibilidad** (mismas notas, otros pesos; cobertura / literales / mantenimiento / adaptación / rendimiento / actualización):

| Escenario de pesos | A | B | C |
|---|---:|---:|---:|
| PO: 30/20/20/15/10/5 | 2,40 | 2,70 | **4,40** |
| Iguales | 2,67 | 2,67 | **4,17** |
| Mantenimiento y adaptación: 20/10/35/25/5/5 | 2,35 | 2,35 | **4,40** |
| Cobertura y literales: 40/30/10/10/5/5 | 2,40 | 2,95 | **4,45** |
| Sin «adaptación» (el sesgo de C): 35/25/25/0/10/5 | 2,30 | 2,85 | **4,30** |
| Sin cobertura: 0/35/30/20/10/5 | 3,05 | 3,15 | **4,15** |
| C penalizada (cobertura 4, adaptación 3), pesos del PO | 2,40 | 2,70 | **3,80** |
| **Solo literales y rendimiento: 0/60/0/0/40/0** | 3,60 | **4,20** | 4,00 |

C gana en 7 de 8 escenarios; B solo gana en el último, que ignora cobertura, mantenimiento y adaptación. Ninguna nota de la
tabla depende de la puerta legal (que **no puntúa**).

## 7. Recomendación de arquitectura

**Decisión planteada al PO: ¿merece la pena mantener nosotros un lexer propio?** — **No para 7a.** Tampoco compensa adoptar el
de ComicTagger.

1. **Hoy** C resuelve lo léxico con expresiones regulares dentro de sus reglas (no existe un lexer propio que mantener) y
   conserva las 200 cifras con inicio y fin. El lexer ajeno resuelve bien lo léxico, pero eso es la parte barata (7 de 71
   criterios).
2. **Arquitectura propuesta (independiente de la tecnología):** `nombre → fragmentos (literal, inicio, fin, tipo) →
   interpretación 7a (reglas, vocabulario cerrado, estados) → expresiones con estado, regla y procedencia`. Lo que hoy es
   «fragmentos» se obtiene con las regex de C; el **contrato del fragmento** se escribe y se prueba **ya**, de modo que la
   capa de reglas no sepa quién los produce.
3. **Disparadores aprobados** para reabrir la cuestión del lexer, con las precisiones del PO en §9.2.
4. **comicfn2dict**: se queda como **testigo** de pruebas (comparar), **no** como dependencia: 125/200 cifras cubiertas y 23/29
   sufijos íntegros (§4), sin vocabulario ni descartes.
5. **Qué no se debe hacer:** vendorizar el lexer sin cerrar §1; añadir `comicapi` completo (arrastra `pillow`, `requests`,
   `pyicu`…, `setup.cfg:35-54`).

## 8. Límites (NOT RUN)

- Rendimiento y memoria **en Raspberry Pi 4/5: no medidos** (no se toca la Pi). Las cifras x86 son relativas.
- «71/71» de C: **no reejecutado por esta sesión**, pero **sí por el PO** en un entorno aislado (§9.1). Las medidas de §4 sobre C son de `observar_numeracion`, no de la suite.
- El oráculo es **léxico**; mide si se conserva cada cifra, no si se atribuye bien su función. La precisión **semántica** de A
  y B no existe (no la tienen) y la de C es la de su suite.
- `filenameparser.py` de ComicTagger **no se ejecutó** (necesita `text2digits`, no instalado ni evaluado); se evaluó **solo el
  lexer**, que es lo que pidió la puerta.
- Origen de partes del lexer respecto a `text/template/parse` de Go: **no comparado**.
- Identidad `lordwelch` = `Timmy Welch`: inferida por alias, correo y dominio; no confirmada.
- Puntuaciones y clasificación de §5: mías y orientativas; los pesos son los del PO.
- Datos: solo cadenas sintéticas del corpus BL-INT5 y de la PR 1538; no se usó ni envió nada de la biblioteca real.

## 9. Decisión del PO y comprobación independiente (2026-12-14)

### 9.1 Comprobación independiente de C

El PO repitió, en un entorno aislado, las pruebas del commit `0d0f13e6` (alternativa C): **71 pruebas de numeración observada
aprobadas, 53 del corpus de regresión aprobadas, 9 `xfail` de defectos conocidos y 0 fallos inesperados**.

Alcance: esa repetición respalda la nota de C en «cobertura del contrato» (§6). **No repitió el benchmark de los componentes
externos** (A, B y comicfn2dict): esas medidas, y el resto de las de §4 y §6, **siguen siendo medición de esta sesión**.

### 9.2 Decisiones

1. **C aprobada** como base de BL-INT7a. **ComicTagger no se incorpora** (ni el lexer tal cual ni adaptado).
2. **La procedencia legal del lexer de ComicTagger no se resuelve mientras no se incorpore.** Queda como **requisito de
   elegibilidad** si 7b reconsidera la opción (§1).
3. **Contrato de fragmento aprobado:** `literal`, `inicio`, `fin`, `tipo`.
4. **Referencia de diseño para 7b:** la ventaja del lexer adaptado (B) —**200 fragmentos individuales frente a los 162 de C**
   (§4, nota 1)— se conserva como referencia, no como decisión.
5. **Disparadores aprobados, con estas precisiones:**
   - **Ambigüedad estructural:** una regla que **requiera reconstruir a mano la secuencia de fragmentos** para interpretarla.
   - **Falsas extracciones:** umbral **provisional del 1 %** sobre una **muestra independiente de al menos 200 expresiones
     acreditadas**; **cualquier pérdida de información reproducible se revisa de inmediato**, sin esperar al umbral.
   - **Complejidad:** **800 líneas de reglas** activan una **revisión arquitectónica**, **no una sustitución automática**; en
     esa revisión se **vuelven a evaluar los componentes existentes antes de construir un lexer propio**.
