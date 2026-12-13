# Propuesta — Contenido parcial de publicaciones

> **Estado:** **propuesta para decisión del PO** (2026-12-13). No es una especificación SDD: no hay
> contrato, ni pruebas, ni código, ni migraciones. Si el PO elige una opción, el siguiente entregable es
> un ADR y una `especificacion-<ID>.md` aprobada antes de programar (CLAUDE.md §9).
> **Código contrastado:** `origin/main` = `d9546cb7`. Las citas `fichero:línea` son de ese SHA.
> **Datos:** todos los ejemplos son **sintéticos**. Nada de nombres ni rutas de la biblioteca real.
> **Vocabulario:** los términos nuevos de §5 son **propuestos**; no se aplican al glosario §14 hasta aprobarlos.

## 1. El problema

El modelo actual responde a «¿tengo el número N?» con una sola relación: `File.issue_id`
(`models/__init__.py:908`). Un archivo vinculado a un `Issue` significa «tengo esa publicación». Pero
hay archivos que **no son la publicación**, sino una parte de ella o de otra mayor:

- una **historia complementaria** extraída de una grapa (p. ej. 5 páginas);
- un **episodio** extraído de una **revista** que serializaba varias series;
- varias **digitalizaciones** (escaneos y traducciones distintos) del mismo contenido.

Hoy un archivo así tiene tres salidas, todas malas:

1. **Vincularlo al número principal** → el número figura como poseído aunque solo se tenga una parte
   (falso «completa»; ver §3.2).
2. **Crear un `Issue` ficticio** («38b») → inventa una numeración editorial que nadie ha acreditado.
3. **Dejarlo en «Por revisar»** → no molesta al resto, pero queda como pendiente eterno y sin lugar en la biblioteca.

El PO ya ha decidido (2026-12-13): **no** se crean números editoriales «38b»; **no** se vinculan las «b»
como copias equivalentes del principal; los casos reales siguen en «Por revisar» hasta que haya modelo.

### 1.1 Casos sintéticos

Serie ficticia «Los Halcones del Norte» (1975), 60 números. Revista ficticia «Aventuras Semanales» (1968).

| Caso | Situación | Lo que el sistema debería poder decir |
|---|---|---|
| **A. Principal + complementaria** | Se tiene `Halcones 38` (completo, 24 págs.) y `Halcones 38b` (5 págs., historieta secundaria de ese mismo número, de otro escaneo). | El 38 está poseído (por el principal). La «b» es **contenido parcial del 38**, no una segunda copia del 38 ni un número 38b. |
| **B. Complementaria sin principal** | Solo se tiene `Halcones 57b` (5 págs.). El 57 completo no está. | El 57 **no figura como poseído** ni cuenta para «completa». Sí se sabe que se tiene *una parte* del 57. |
| **C. Episodio de una revista** | Seis archivos «Capitán Brava 01…06» son episodios sacados de seis números de «Aventuras Semanales». Esa revista no está en la biblioteca. | El coleccionista tiene los episodios; no tiene la revista. Los episodios no rellenan huecos de ninguna serie de grapas ni cuentan como la revista. |
| **D. Varias digitalizaciones del mismo contenido** | `Halcones 38b` existe dos veces: escaneo A y traducción de aficionados B (bytes distintos). | Ambos son **la misma parte** en dos versiones; no son duplicados por bytes (no comparten SHA-256) pero tampoco dos contenidos distintos. |

Ninguno de los cuatro casos es hoy representable sin mentir en «lo que tengo».

### 1.2 Qué NO afirma este problema

Que el sufijo `b` signifique siempre «historia complementaria» **no está acreditado**: es una convención
de copia que el parser lee (`utils/naming.py:42-49` acepta sufijo de letra; el comentario de
`naming.py:64-66` cita entregas partidas de Zinco como otro uso real). Puede ser entrega partida,
complementaria, variante o error. La propuesta **no infiere** el significado: lo declara la persona.

## 2. Opciones de modelado

Restricciones del código actual que condicionan todas las opciones (verificadas):

- `Issue` tiene `UniqueConstraint("series_id","issue_number","volume")` y `issue_number` es `String(20)`
  (`models/__init__.py:720,725`). `number_key` conserva el sufijo (`f_number_key` solo quita ceros a la
  izquierda y pasa a minúsculas: `alembic/versions/20261112_0030_referencia_normalizada.py:32-42`).
- La posesión de un número sale de «hay un `File` con `is_missing=false` vinculado al `Issue`» **o** de
  `Issue.metadata_["cubierto_por_tomo"]` (`services/series.py:586-589` y `617-620`), y solo cuenta si es
  grapa entera (`numero_de_grapa`, `series.py:561-574`: formato `SINGLE_ISSUE` y número solo dígitos).
  **Consecuencia clave:** cualquier archivo enlazado por `File.issue_id` a un número lo da por poseído.
- Un archivo puede cubrir varios números: `File.covered_issue_ids` (`models/__init__.py:936`), usado por el
  lector (`services/lector.py:460,531`) y por el alta de tomos (`services/especiales.py:167-189`). Es el
  precedente de «un archivo que no es 1:1 con un número», pero en el sentido **contrario** (más, no menos).
- ADR 0020: una edición distinta es otra `Series`; no hay entidad `Edition`. `Issue.format`
  (`IssueFormat`, `models/__init__.py:88-97`) describe el **formato de publicación**, no una parte.
- `ReadingProgress` es **uno por `Issue`** (`issue_id` único, `models/__init__.py:1313-1315`).

### Opción A — Solo convención («38b» como `Issue`) — **descartada por el PO**

Crear `Issue` con `issue_number="38b"`. Ventajas: cero migración; encaja con `number_key`. Costes:
inventa numeración editorial no acreditada; la «b» pasaría a ser un número de la serie (afecta a total,
huecos y listas); el caso D y el caso C no tienen respuesta. **Se lista solo por completitud.**

### Opción B — Declaración sobre el archivo (sin tablas nuevas)

El archivo lleva una declaración persistida (p. ej. en `files.metadata["contenido"]`: `rol`
= `complementaria` | `episodio` | `parcial`, y una referencia opcional `de_issue_id` o `de_titulo` libre).
Sin vincular por `issue_id`. Ventajas: sin migración de esquema; reversible; barato en la Pi. Costes: JSONB
no indexable cómodamente; no hay forma de agrupar «las versiones de la misma parte» (caso D) salvo por
convención; cada consumidor debe acordarse de leer la marca (riesgo de omisión silenciosa, igual que el
`is_missing` hoy); no modela el contenido de una revista (caso C) más allá de un texto.

### Opción C — Árbol Número → Contenidos (tabla propia)

Una entidad **`Contenido`** (nombre propuesto) colgada de un `Issue`: `issue_id`, `rol`
(`principal` | `complementaria` | `contenido_de_revista`), `orden`, `titulo` opcional, `paginas`
opcional. Una relación **archivo ↔ contenido** (un archivo cubre uno o varios contenidos; un contenido
tiene varios archivos = caso D). El `Issue` sin contenidos declarados se comporta **exactamente como
hoy** (la ficha no se complica para quien no lo usa). Es la forma que ya usa GCD (ver §6).
Ventajas: representa los cuatro casos; separa «tengo el número entero» (el archivo cubre el contenido
principal / es el número entero) de «tengo una parte»; permite listar contenidos de una revista. Costes:
migración y servicios nuevos; toca ficha, lector, listas y huecos; riesgo de sobrediseñar si el uso real es de
20 archivos (medir antes: «medir antes de automatizar»).

### Opción D — `Issue` hijo (`parent_issue_id` + rol)

La complementaria es un `Issue` más, enlazado a su padre. Ventajas: reutiliza vínculo, lector, progreso y
listas ya hechos. Costes: **es la opción más peligrosa**: el hijo entra en todas las consultas de `Issue`
(huecos, totales, listados, `ReadingProgress`, exportación a Kavita) y cada una necesitaría un filtro
nuevo; la restricción única y `issue_number` obligan a inventar un número o a usar `NULL` (ADR 0016: el
sin-número se creó para especiales, no para partes). Un olvido en un filtro reproduce el falso «completa».

### Comparación

| | A | B (declaración en archivo) | C (árbol de contenidos) | D (Issue hijo) |
|---|---|---|---|---|
| Caso A principal + complementaria | sí, con número inventado | sí | sí | sí |
| Caso B sin principal ≠ completo | no | sí, si se respeta | sí, por diseño | frágil |
| Caso C revista | no | parcial (texto libre) | sí | frágil |
| Caso D varias digitalizaciones | no | solo por convención | sí | no |
| Migración | no | no | **sí** | **sí** |
| Riesgo de falso «completa» | alto | medio (omisión) | bajo | alto |
| Coste Pi / complejidad | mínimo | bajo | medio | medio |

### Recomendación

**Por etapas, y empezando por no tocar el esquema:**

1. **Etapa 0 — Medir y decidir (sin código de producto).** Con una medición de solo lectura (patrón BL-VINC1)
   contar cuántos archivos de la biblioteca real serían parciales y de qué tipo. Si son ~20 casos de un
   solo tipo, B basta; si hay revistas (caso C) y duplicados de la misma parte (caso D), C compensa.
2. **Etapa 1 — Opción B con un invariante duro**, definido como contrato único en un solo punto (como
   `core/formato_contenedor.py` en #307): *un archivo declarado parcial **no cuenta** como posesión de un
   número, ni como copia, ni como original en duplicados.* Sin esto B no es mejor que dejar las «b» en
   «Por revisar».
3. **Etapa 2 — Opción C solo si** la medición o el PO piden agrupar versiones (D) o catalogar revistas (C).
   B debe poder **migrar** a C sin reinterpretar datos (la declaración guarda rol y referencia explícitos).

D queda **desaconsejada**; A, descartada. La recomendación es del autor de la propuesta; decide el PO.

## 3. Impacto por área

> Cada punto indica si lo he **verificado en `d9546cb7`** o si la especificación debe verificarlo.

### 3.1 Disponibilidad (#231)
`File.is_missing` (`models/__init__.py:955`) y la lista `/ui/no-disponibles` (`services/disponibilidad.py`)
describen el **archivo**, no el número. Un contenido parcial ausente se mostraría como cualquier archivo no
disponible: no hace falta cambio, pero el texto no debe decir «tu número» (verificado el modelo; el texto de
`no_disponibles.html` **no verificado**).

### 3.2 Huecos y «números que te faltan»
**Verificado** (`services/series.py:572-636`): `numeros_poseidos` y `numeros_poseidos_por_serie` cuentan un
número si algún `File` no ausente cuelga de su `Issue`. Vincular una «b» al `Issue` 57 lo daría por poseído
(caso B roto). Por tanto, **un archivo parcial no puede colgar de `File.issue_id` del número que
complementa**; necesita relación propia (B: referencia en la declaración; C: tabla de contenidos). Un
contenido «de revista» (caso C) tampoco entra en `Issue` de grapas.

### 3.3 Completitud de serie (`services/coleccion.py`)
**Verificado**: `estado_puro`/`estado_de_coleccion` (`coleccion.py:140-178`) delegan en `huecos_de_serie`,
que solo mira números de grapa enteros. Si 3.2 se cumple, la completitud **no cambia** y no hace falta tocar
`coleccion.py`. Decisión del PO pendiente (§7, P4): ¿una serie «completa» con solo el principal y sin la
complementaria se sigue llamando completa? Propuesta: sí, pero con una nota aparte «partes que se saben y no
tienes» **solo si** la persona declaró contenidos esperados (opción C).

### 3.4 Lectura, progreso y listas de lectura
**Verificado**: el progreso es 1 por `Issue` (`models/__init__.py:1313`); el lector calcula el siguiente
con `covered_issue_ids` (`services/lector.py:460`) y las listas buscan por `propios`
(`lector.py:531`). Un archivo parcial **no tiene número al que sumar progreso**. Propuesta: en etapa 1 el
parcial se lee como archivo suelto (sin progreso de número, sin «siguiente»); en C podría tener progreso
propio por contenido, **fuera de alcance** de esta propuesta. Riesgo a evitar: que leer la «b» marque el 38
como leído.

### 3.5 Duplicados y vínculos dudosos
- **Duplicados**: agrupan por contenido idéntico (`sha256_hash`; `services/apartado_duplicados.py`).
  El caso D (dos versiones de la misma parte) **no** son duplicados por bytes y no deben salir como tales;
  el caso inverso (la misma «b» copiada dos veces) sí. Sin cambio, salvo que la agrupación «misma parte» se
  muestre aparte (solo en C).
- **Vínculos dudosos (BL-VINC1)**: sus señales leen nombre y carpeta del archivo ya **vinculado**
  (`services/vinculos_dudosos.py`, cabecera). Una «b» **no vinculada** no entra. Si en el futuro una parcial
  tuviera vínculo, su nombre «38b» no debería generar la señal «otro número en el nombre»: la
  especificación debe fijar que los parciales quedan fuera o se tratan aparte (**no verificado** qué señal
  exacta saltaría).

### 3.6 Matcher y parser
- **BL-INT7** (función semántica de números: entrega, año, posición, volumen, total, parte del título;
  `especificacion-corpus-regresion-parser.md`, §6) es el sitio natural para distinguir `38b` = «sufijo de
  parte» de `38b` = «número con letra». **Esta propuesta no cambia el parser**: BL-INT7 debería *producir*
  la señal («lleva sufijo de parte») y el **modelo** decidir qué significa, porque el significado es una
  decisión de producto (BL-INT10 ya lo dice: «clasificación automática de historias complementarias `b`
  es una decisión de producto, no de parser»).
- **BL-INT11** (identificación parcial y decisión colectiva por carpeta): las «b» de una carpeta tienen un
  rasgo común (mismo sufijo, mismo paso de numeración). Una decisión **colectiva** («en esta carpeta, los
  números con `b` son complementarias») evita 20 decisiones manuales, pero choca con la regla de
  BL-VINC1/INT1: el sistema **informa y propone, la persona decide**, y la decisión de una carpeta no se
  hereda en silencio a otra. El corpus de regresión ya contiene la familia `sufijo-b` con negativos.
- Hoy el matcher **no** abre ni crea `Issue` (ADR 0016); se mantiene.

### 3.7 Otras consumidoras (a revisar en la especificación)
Exportación a Kavita, ComicInfo escrito en el archivo (B6), «Mejoras» (BL-D3, que compara copias de un
mismo número: un parcial **no** debe aparecer como «mejor/peor copia» del principal) y el conteo del Inicio
(`services/inicio.py`, «las cifras cuadran»). **No verificadas** aquí.

## 4. Invariantes propuestos (válidos para cualquier opción)

1. Poseer una parte **no** hace que el número figure completo ni poseído.
2. Una parte **no** es copia equivalente del principal (no entra en calidad/mejoras).
3. El significado de «b» **no se infiere**: lo declara la persona (o acepta una propuesta explícita).
4. Nada se mueve, renombra ni borra por declarar algo (misma garantía que el resto del producto).
5. Un número sin contenidos declarados se comporta como hoy.
6. Declarar es reversible y deja huella; volver a «Por revisar» restituye el estado anterior.

## 5. Vocabulario de superficie (propuesto para glosario §14; **no aplicado**)

| Concepto | Texto propuesto | NO usar |
|---|---|---|
| Parte de una publicación que se tiene suelta | **«Parte»** / «Partes»; «Parte de «Halcones nº 38»» | «Fragmento», «extracto», «b» a secas, «copia» |
| Historia secundaria de un número | **«Historia complementaria»** | «Back-up», «bonus», «número 38b» |
| Historia sacada de una revista | **«Episodio»**; «Episodio de «Aventuras Semanales»» | «Capítulo» (choca con manga), «número» |
| Cuando solo se tiene una parte | «Solo tienes una parte de este número» | «Incompleto» (ya significa serie), «roto» |
| Varias versiones de la misma parte | «Versiones» (la misma parte, escaneos o traducciones distintas) | «Duplicados» (es la revisión por bytes) |

Choques a resolver antes de aprobar: «**Parte**» ya aparece en el glosario («parte del título», BL-INT7) y en
«entrega partida»; «**Episodio**» no está en el glosario; «**edición**» se mantiene exclusivo de ADR 0020.

## 6. Fuentes externas a contrastar y qué NO se afirma

- **Grand Comics Database (GCD):** el PO comprobó que en dos números de un caso real figura una historieta
  secundaria de 5 páginas. **No lo he verificado yo** ni lo cito por número. El modelo de GCD separa
  `Issue` de sus historias con créditos por historia (`benchmark-modelo-cv-gcd.md`, sobre `story.py` de GCD);
  conviene contrastarlo en la ficha de benchmark con versión y commit.
  Pendiente: **licencia de los datos de GCD** (el benchmark previo no pudo leerla: el sitio devolvió 403).
- **Tebeosfera:** comprobar si cataloga las historias secundarias y las revistas por separado y con qué
  identificadores. Fuente de una asociación sin ánimo de lucro: cortesía (CLAUDE.md §4), uso privado.
- **Comic Vine, Metron:** no hay evidencia de modelar partes; contrastar, no suponer.

**Lo que NO se afirma:** que `b` signifique «complementaria» en general; que los casos de la biblioteca real
sean extraídos de una grapa o de una revista concreta (hipótesis del PO, **sin acreditar** salvo lo
comprobado por él); que la traducción o el escaneo de una «b» coincidan con los del principal; que
GCD/Tebeosfera cubran todos los casos; que un número de páginas bajo implique «parte».

## 7. Preguntas abiertas para el PO

| # | Pregunta | Propuesta del autor |
|---|---|---|
| P1 | ¿Se cataloga el contenido de una revista (caso C) o solo se aceptan «partes» sueltas? | Etapa 0 mide; por defecto, solo partes |
| P2 | ¿Basta la declaración sobre el archivo (B) o se quiere desde ya el árbol (C)? | B primero, C si hay D o revistas |
| P3 | ¿Las «versiones» de la misma parte (D) deben agruparse? | Solo en C |
| P4 | ¿«Completa» sigue significando «todos los números», aunque falte una complementaria? | Sí; aviso aparte opcional |
| P5 | ¿Se acepta una decisión **colectiva** por carpeta (BL-INT11) o siempre archivo a archivo? | Propuesta colectiva, aplicación con confirmación y lista previa |
| P6 | ¿Dónde se declara: en «Por revisar» (acción nueva) o en la ficha del número? | En «Por revisar», junto a «Vincular» e «Ignorar» |
| P7 | ¿Qué hace la parte sin principal en la Biblioteca: se ve, y dónde? | Sección «Partes sueltas» sin tocar las series |
| P8 | ¿Un parcial se puede leer y con qué progreso? | Se lee; sin progreso de número |
| P9 | Vocabulario de §5 | Aprobar o sustituir |

## 8. Criterios de aceptación candidatos

(Para la futura especificación; cada uno debe tener prueba con nombre.)

1. Declarar un archivo como parte de un número **no** altera `numeros_poseidos`, `huecos_de_serie` ni
   `estado_de_coleccion` de esa serie (caso B).
2. Con principal y parte (caso A), el número figura poseído **solo** por el principal; quitar el principal lo
   deja no poseído.
3. Un parcial no aparece en «Mejoras» ni en «Duplicados» como copia del principal; la misma parte dos veces
   con bytes idénticos sí es duplicado.
4. Leer un parcial no cambia el `ReadingProgress` del número.
5. Ninguna `Issue` nueva se crea por declarar una parte (no hay «38b»).
6. Deshacer la declaración devuelve el archivo a «Por revisar» sin otro cambio.
7. Una decisión colectiva (si se aprueba) muestra la lista exacta de archivos antes de aplicar, y nunca se
   propaga a otra carpeta.
8. Textos de superficie según §5, sin «token», «lote» ni códigos internos (CLAUDE.md §6).
9. Un número sin partes declaradas produce el mismo HTML y las mismas cifras que hoy (regresión).

## 9. ADR y benchmark necesarios

- **ADR nuevo** (no existe: el 0033 es el último, `docs/adr/0033-…`): «Contenido parcial: significado,
  invariantes y modelo elegido», que cite ADR 0016 (publicación sin número), 0020 (edición = otra serie) y
  0022. Si se elige C, **migración** con el estilo de CLAUDE.md §7.
- **Benchmark (CLAUDE.md §13)** — toca modelo de datos y ficheros, así que es obligatorio antes de la
  especificación: Kapowarr y Mylar3 (ficheros y ediciones de cómic, ambos GPL-3.0), Suwayomi (capítulos y
  fuentes, MPL-2.0 con componentes Apache-2.0) y GCD/Tebeosfera. Por idea: adoptar/adaptar/mejorar/descartar,
  con versión y commit. **No reutilizar código** sin revisar la licencia del fichero concreto: aquí se
  inspira el patrón, no se copia implementación.
- **Medición de Etapa 0** de solo lectura, según el patrón de BL-VINC1, con resultado anonimizado.

## 10. Fuera de alcance

Cambiar parser o matcher; crear `Issue`; migraciones; tocar la Pi; decidir qué son las «b» de la biblioteca
real; OCR o abrir archivos para contar páginas (hoy prohibido en el piloto BL-INT1).
