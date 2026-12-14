# Especificación BL-INT7 — Reconocer la función de cada número en el nombre de un archivo, sin atribuir significado al sufijo

> **Estado: PROPUESTA para revisión del PO. Solo documento:** sin código, sin pruebas, sin migraciones, sin tocar la Pi ni la
> biblioteca. Orden SDD (CLAUDE.md §9): `spec:` (esta PR) → `test:` en rojo → implementación mínima → `refactor:`. Nada de esto
> se programa hasta que el PO la apruebe.
> **ID:** BL-INT7 («función semántica de los números»), numeración provisional de
> [`especificacion-corpus-regresion-parser.md`](especificacion-corpus-regresion-parser.md) §6.
> **Parte de:** [`propuesta-corpus-sufijos-BL-INT5.md`](propuesta-corpus-sufijos-BL-INT5.md) (casos `S-xx`/`N-xx`, reglas R1–R8) y del
> modelo, etapa 1A/1B, de [`propuesta-publicacion-contenido-lectura.md`](propuesta-publicacion-contenido-lectura.md) §5 y §8.
> **Datos:** todos los nombres son **sintéticos** (`Zorvak`, `Quendel`, `Tavira`, `Olmeque`). Ninguna serie, archivo ni ruta
> reales. De la biblioteca real solo se citan las cifras agregadas de la medición 0A ya publicada en `docs/BACKLOG.md`.
> **Lo que decide el PO y aquí no se inventa:** la adjudicación de 0B y las seis preguntas abiertas. Lo que depende de ellas va
> como **«abierto»** (§11) y las pruebas que dependen, como **«pendientes de acreditación 0B»** (§10.2).

## 0. Qué es y qué no es

**Qué es.** Un contrato para que el parser **conserve, por separado y con su estado epistémico, cada cosa numérica que aparece
en un nombre de archivo**, en vez de colapsarlas en un único `issue_number` (y descartar el resto). La medición 0A (6004
archivos; `sin_numero` 468, `N_sufijo` 50, `rango` 75, `numero_otro` 41) y la validación 0B mostraron que un número o una letra
detrás de él pueden ser: numeración editorial oficial, **posición de lectura personal**, anual intercalado, avance,
complemento, entrega partida, decimal con `#`, o una falsa extracción (año, aniversario…). **Ninguna se deduce sola del nombre.**

**Qué NO es** (límites duros, §6): no vincula, no crea publicaciones, no cambia la numeración editorial, no decide qué significa
una letra, no mira la carpeta para rellenar un número, no propone ni aplica nada. Anota; la persona decide.

**¿Historia nueva?** Sí, y separada de BL-INT5 (corpus, solo medir) y de BL-INT6 (etiquetas y traducciones). Es la de «reglas
del parser que cambian la función de los números» que BL-INT5 §6 dejó nombrada. Desbloquea la etapa **1B** del modelo (reconocer
y proponer el orden a partir de nombres); la etapa **1A** (etiqueta local en la lista) **no depende** de ella.

## 1. Benchmark (CLAUDE.md §13), proporcional al riesgo

No se abre uno nuevo: el riesgo es de **contrato interno de un módulo puro**, sin modelo de datos, sin ficheros y sin
seguridad. Se reutiliza lo existente:

| Referencia (ya en el repo) | Idea aplicada | Decisión |
|---|---|---|
| [`benchmark-BL-INT1-interpretaciones.md`](benchmark-BL-INT1-interpretaciones.md) | Conservar varias lecturas con sus fragmentos y origen (`Fragmento`, `Origen`) en vez de una sola | **Adaptar:** mismo patrón de fragmento+origen, sin varias puntuaciones |
| [`benchmark-contenido-parcial.md`](benchmark-contenido-parcial.md) (Mylar3: anuales aislados de la serie; Kapowarr: archivo ↔ varios números) | El anual y la entrega partida tienen numeración propia, separada de la serie | **Adaptar:** `numero_propio` y `rango` como dimensiones, sin vínculo |
| `core/interpretaciones.py` (BL-INT1) | Módulo puro, sin BD/red/disco; reutiliza `parse_comic_filename` | **Construir sobre lo propio:** misma forma |

**Barrera legal:** no se copia código de ninguna referencia GPL/MPL; solo se toma la distinción conceptual ya registrada en
los benchmarks vigentes. No se infiere soporte ni ausencia de función en las referencias más allá de lo que esas fichas
registran (que son lecturas parciales).

## 2. Problema (estado en `main`, aa6b9717)

`ParsedComicName` (`utils/naming.py`) tiene un solo campo de número (`issue_number`, **normalizado**: quita ceros, y `12ab`
→ `12a`), `volume`, `year`, `issue_count`, `is_annual`, `is_special`, `is_pack`, `subtitulo`. Consecuencias ya medidas en
BL-INT5 §3 (sondeo puntual del 2026-12-14, no son la expectativa):

- el **literal escrito** se pierde (ceros, mayúsculas, sufijos tras espacio o guion: `12 A`, `12-A`);
- la **posición de lectura** (`051 - …`) se descarta o contamina la serie (`051 Zorvak …`);
- «**Anual 2**» se toma como número de la serie o se funde con ella (`serie='… #12 Anual'`);
- un **rango** (`#12-14`, `#12 a 14`) deja `issue_number=''`;
- «**Parte 2**» y «**Avance**/**Variante**» se descartan;
- no hay forma de preguntar «¿esto es un año, un aniversario o un número?» porque la falsa extracción se resuelve dentro de
  regex, sin dejar rastro.

Todo consumidor (12 sitios: `review`, `importer`, `seguimiento`, `revision_carpetas`, `sugerencia_carpeta`, `tomo_sin_numero`,
`vinculacion_en_sitio`, `interpretaciones`, `inventario_parcial`, `blog_feed`…) lee solo esos campos.

## 3. Contrato: dimensiones independientes y su estado

Una función **pura** `observar_numeracion(nombre: str, *, carpeta: str | None = None) -> NumeracionObservada`
(`core/numeracion.py`, nuevo; sin BD, red ni disco; dataclasses `frozen`, `from __future__ import annotations`). Internamente
llama a `parse_comic_filename` para lo que ya resuelve y **no lo modifica** (§7).

### 3.1 Estados (vocabulario cerrado, `Estado(StrEnum)`)

| Estado | Significa | Quién lo puede afirmar |
|---|---|---|
| **observación** | El texto está en el nombre tal cual; se afirma solo por su **forma**, sin interpretar | El parser |
| **hipótesis** | Una lectura con regla nombrada y fragmento de origen; **no** es un hecho y no se usa para decidir sola | El parser, siempre acompañada de su regla |
| **sin atribuir** | El nombre **sugiere** una función pero no se afirma; el parser guarda el literal y se abstiene | Nadie hasta que 0B/la persona lo adjudique |

Regla transversal **V1:** una dimensión cuya función depende de 0B **nunca** sale como «observación»; sale como «hipótesis» (si
una regla de vocabulario cerrado la sugiere) o «sin atribuir». Cada valor lleva su **fragmento** (texto literal) y su **origen**
(`nombre` / `carpeta` / `carpeta_superior`, el `Origen` de BL-INT1).

### 3.2 Dimensiones

| # | Dimensión | Qué guarda (literal, sin normalizar salvo lo dicho) | Estado | Casos BL-INT5 |
|---|---|---|---|---|
| D1 | **posición de lectura** | Texto del prefijo numérico con separador (`051`, `51`); el entero aparte | **hipótesis** (con separador); **sin atribuir** (sin separador, p. ej. `051 Zorvak …`) | S-25, S-26, S-27, S-28 |
| D2 | **serie** | La serie **sin** prefijo de posición, sin sufijo ni palabra de tipo | observación (la del parser, ver §7) | todos |
| D3 | **número escrito** | El texto exacto tras `#` o espacio: ceros, mayúsculas, decimal, **y** la forma de unión del sufijo | observación | S-01, S-19, N-05, N-06 |
| D4 | **base** | El entero de D3 (`12` de `12A`, de `012a`, de `12.5`) | observación | S-17, S-19 |
| D5 | **sufijo** | Cola de letras pegada, con espacio o con guion, **conservada íntegra** (`A`, `ab`, ` A`, `-A`) y su **unión** (`pegado`/`espacio`/`guion`) | **observación** de la forma; su **función**, **sin atribuir** | S-01, S-04, S-24, N-05, N-06 |
| D6 | **tipo de publicación sugerido** | Palabra de vocabulario cerrado hallada (`anual`, `especial`, `avance`, `variante`, `recopilacion`) y su literal | **hipótesis** (solo sugerencia) | S-02, S-07…S-13, S-20, S-23 |
| D7 | **número propio del especial** | El número que sigue a la palabra de tipo («Anual **2**», «Especial Olmeque **2**») | **hipótesis** (que es propio y no de la serie) | S-07, S-08, S-10, S-11, S-12 |
| D8 | **volumen** | `Vol N` (el actual `volume`), nunca posición ni número | observación | S-18, N-07 |
| D9 | **año / fecha editorial** | El año con su origen (`parentesis`, `suelto`, `carpeta`); **separado** del número y de la posición | observación (que hay 4 cifras 1900–2099); «editorial» **sin atribuir** | N-03 |
| D10 | **rango** | `inicio` y `fin` escritos, el separador (`-`/`a`) y la **parte final** (D10b) | observación (forma de rango) | S-21, S-22, N-04 |
| D10b | **sufijo final del rango** | Letra tras el extremo final (`#12-14A`); entrega partida | **sin atribuir** | — (nuevo; ver abierto A4) |
| D11 | **entrega** | `parte`/`total` de «1 de 2», «Parte 2» | observación | S-14, S-15, S-16 |
| D12 | **números descartados con motivo** | `(texto, motivo)` de cada cifra que **no** se leyó como número (§4) | observación | N-01…N-03, §4 |

Nota sobre D3/D4/D5: el parser actual devuelve `numero` normalizado. El contrato exige **añadir** el literal; no sustituir el
campo vigente (§7).

## 4. Reglas de protección frente a falsas extracciones

Una cifra o letra que cumpla una regla de protección **no** puede llegar a D1, D3, D4 ni D5; va a **D12** con su motivo. Las
palabras de cada regla son una **lista cerrada versionada** (como `vocabulario-v1.json`), no una regex abierta.

| Id | Protege de | Regla (formal) | Ejemplo sintético | Resultado |
|---|---|---|---|---|
| P1 | **Años** | Cuatro cifras 1900–2099 **sin** `#` precedente no son base ni posición: van a D9 (si van entre paréntesis o tras la serie como año) o quedan en D2 (si van pegadas al título, como `2099`) | `Zorvak Quendel (2011) #12` · `Zorvak Quendel 2099 #12` | base 12; 2011 → D9; 2099 → título (N-03) |
| P2 | **Ediciones de aniversario** | Una cifra adyacente a una palabra de la lista cerrada (`aniversario`, `anniversary`, `aniv.`) **o** una cifra ordinal (`25º`, `25th`) seguida de ella, no es número | `Zorvak Quendel 30 Aniversario #5` | base 5; «30» → D12 (`aniversario`) |
| P3 | **`X+66`** | Un token `<letras>+<cifras>` (o `<cifras>+<letras>`) es una unidad: nunca se parte en número y resto | `Zorvak X+66 #3` | base 3; `X+66` → D2/título (D12 motivo `token-con-mas`) |
| P4 | **Número en la carpeta** | Una cifra del nombre de la **carpeta** nunca rellena D3/D4 del archivo; solo puede aparecer como pista con `origen=carpeta`, estado **sin atribuir** | carpeta `Zorvak Quendel 12` + archivo `Tavira.cbz` | D3 vacío; pista carpeta 12 sin atribuir (ver A6) |
| P5 | **Cifra+letra o letra suelta del título** | `3D`, `2000AD`, una `A` aislada **antes** del `#` pertenecen al título, no son base+sufijo | `Zorvak Quendel 3D #07` · `Zorvak Quendel A Tavira #07` | N-01, N-02: base 7 |
| P6 | **Volumen ≠ posición ≠ número** | `Vol N` va solo a D8 | `Zorvak Quendel Vol 2 #12` | N-07 |
| P7 | **Contenido de corchetes/paréntesis ajeno** | Cifras dentro de `[...]`/`(...)` que no sean «N de M», año o `Vol` no son número (resolución, páginas, etiqueta) | `Zorvak Quendel #12 [Tavira 2023]` | base 12; 2023 → D9 |
| P8 | **La `a` de un rango no es sufijo** | `12 a 14` es rango; no `12a` | S-22, N-04 | D10 |
| P9 | **`12 A` ≠ `12A`** | La unión (`espacio` vs `pegado`) se conserva y **nunca** las hace iguales por defecto | N-05 | misma base, uniones distintas |
| P10 | **Truncado silencioso** | `12ab` se conserva como `ab` (D5), no como `a` | N-06 | sufijo `ab` |

Si dos reglas chocan (p. ej. P1 y P5), gana la **protección** (no extraer) y se anota el motivo en D12. Una cifra protegida
**se nombra**, no desaparece: eso es lo que permite medir luego cuántas falsas extracciones evitó la regla.

## 5. Decimales con `#` y números que parecen posición personal

### 5.1 Decimales

- Con `#`: `#12.5` → D3 `12.5`, D4 `12`, parte decimal `.5`, `marca=almohadilla`. La función de «.5» (intermedio, extra, decimal
  editorial) queda **sin atribuir** (S-06). `#12,5` se trata igual **si** la coma va entre cifras; el literal conserva la coma.
- Sin `#` (`Zorvak Quendel 12.5`): **no** se lee como número (puede ser versión, año.mes…). Queda en D12 con motivo
  `decimal-sin-almohadilla`. *Verificar el comportamiento actual en la fase roja; el contrato no lo adivina.*
- Un decimal nunca altera D4: la base de `12.5` es `12`, y **no** funde `12.5` con `12` ni con `13`.

### 5.2 Posición de lectura

- **Hipótesis (D1)** solo si: (a) prefijo de 1–4 cifras al principio del nombre, (b) separado por ` - `, `. `, ` _ ` u otro
  separador de la lista cerrada, **y** (c) tras él aparece una serie y otro marcador de número (`#N` o cifra tras la serie).
  Se conserva el literal (`051`) y el entero (`51`). **Los ceros iniciales no son prueba** de posición.
- **Sin atribuir** si falta el separador (`051 Zorvak Quendel #34`, S-27): se guarda como pista, no se quita de `serie` por la
  fuerza (no se cambia el comportamiento de D2 en 7a).
- Un único número al principio sin más marcador (`34 - Zorvak Quendel`) **no** se promueve a posición: se queda como lo lee hoy
  el parser (abierto A5).
- La posición **nunca** se escribe en D3/D4 y **nunca** se usa para ordenar la numeración editorial. Es dato de la lista
  personal (etapa 1A/1B del modelo).

## 6. Qué NO hace (R-NEG, cada punto con prueba)

1. **No vincula** ningún archivo a ningún `Issue` ni toca `files.issue_id`.
2. **No crea** publicaciones (`Issue`), series, contenidos, versiones ni listas; no toca `ReadingList*`.
3. **No cambia** la numeración editorial: `Issue.issue_number` (texto) y `Issue.sort_order` quedan como están; la posición de
   lectura no se mezcla con ellos.
4. **No atribuye función al sufijo.** `B` no es «complementaria», `A` no es «avance»; solo se anota «hay un sufijo `B`, pegado».
5. **No funde** `12A`, `12 A`, `12-A`, `12a` entre sí ni con `12`.
6. **No lee la carpeta** para rellenar un número del archivo (P4); no mira el disco ni abre ficheros.
7. **No infiere totales** (`12-14` no implica «tres números»; ver D10).
8. **No envía nada a un proveedor de IA** ni lo prepara; es independiente de los ADR 0031/0032.
9. **No propone ni muestra nada al coleccionista** en esta historia (§8).
10. **No persiste** nada: sin migración, sin columna nueva, sin `metadata_`.

## 7. Salidas y compatibilidad

### 7.1 Forma de la salida

`NumeracionObservada` (frozen): una tupla de `Observacion(dimension, texto, origen, estado, regla)` más campos tipados cómodos
(`posicion`, `numero_escrito`, `base`, `sufijo`, `union_sufijo`, `tipo_sugerido`, `numero_propio`, `volumen`, `anio`,
`rango`, `entrega`, `descartados`). Todo con valor `None`/vacío por defecto; nada se infiere para rellenarlo. **Serializable**
a JSON de listas y cadenas (para el corpus y los informes sin rutas).

### 7.2 Compatibilidad en dos entregas (D1 de §11)

- **Entrega 7a (aditiva, el contrato de esta especificación).** `observar_numeracion` es **nueva y opt-in**. `parse_comic_filename`,
  `ParsedComicName` y sus 12 consumidores **no cambian**: ni campos, ni valores, ni orden. Invariante **I1:** para todo nombre
  que hoy devuelve `issue_number != ""`, la `base` de la observación coincide con su entero salvo los casos ya marcados
  `defecto` en el corpus. Invariante **I2:** `numero_escrito`, normalizado como hoy, reproduce `issue_number` en los casos
  correctos del corpus. Los consumidores nuevos (`interpretaciones`, `inventario_parcial`, y la 1B) leen la observación.
- **Entrega 7b (correcciones de campos vigentes, solo si el PO las aprueba caso a caso).** Los defectos que hoy contaminan
  `serie` o pierden número (`S-07`, `S-08`, `S-09`, `S-16`, `S-21`, `S-22`, `S-24`, `S-25`, `S-26`, `S-27`) cambian
  `parse_comic_filename` **después** de su propio rojo. Cada uno exige su historia y su revisión de los 12 consumidores
  (vinculación, seguimiento y revisión por carpeta se ven afectados). **No se hace en 7a.**

### 7.3 Corpus BL-INT5

- Cada `S-xx`/`N-xx` determinista de la tabla de BL-INT5 §5 se traduce a un caso con `parseo` + capa nueva `numeracion`
  (los campos de §3.2 solo con los valores que BL-INT5 marca «determinista»); los «pendiente 0B» entran como `sin_acreditar`
  (§3.3 del corpus: solo `actual_conocido`).
- Enmienda previa de la especificación del corpus (BL-INT5 §6.1–6.5): nuevas familias, campos en `CAPAS`, vocabulario
  (`anual`, `avance`, `especial`, `parte`, `recopilacion`, `variante`), regenerar `parser-v1.sha256` y revisar `TOPE_CASOS = 120`.
  Se hace en la PR de implementación, con su propia revisión del diff; **no se toca en esta PR**.
- `procedencia: sintetico`. Un caso real se redacta aparte como `real-anonimizado`, conservando la forma y nunca el texto.

## 8. Textos visibles

**Ninguno en esta historia.** `observar_numeracion` no pinta nada y no cambia ninguna pantalla. Cuando un consumidor
futuro (1B, «Por revisar», una lista) muestre estos datos, aplicará el glosario de CLAUDE.md §14 y se especificará allí:

- decir «**número**» (unidad bibliográfica), «**posición en tu lista**» (D1), «**anual**»/«**especial**» solo como sugerencia
  («parece un anual»); nunca «sufijo», «base», «token», «hipótesis», «`sin_numero`», «dimensión» en superficie;
- el literal escrito se enseña tal cual («`12 A`», «`012a`»); nunca «corregido» a una forma normalizada sin decirlo;
- «posición de lectura» **no está en el glosario** (§14.1): se añadiría con su regla antes de usarse en pantalla.

## 9. Datos y seguridad

No toca BD, ficheros, red ni `.env`. Sin dependencias nuevas (`re`, `dataclasses`, `enum`). Logs sin rutas ni nombres reales
(CLAUDE.md §5.4): la función recibe un nombre, no lo registra. El parser es síncrono y barato; si un consumidor lo llama en
bloque dentro de un handler async, lo hace en `asyncio.to_thread` (CLAUDE.md §4). Fuera de `to_thread` solo para un nombre.

## 10. Pruebas (una por criterio; SDD + TDD)

Convención: `tests/test_numeracion_observada.py`; ids de criterio `C-nn`. Cada prueba falla hoy por la razón esperada (la
función no existe) y el rojo se acredita en la PR (§9 de CLAUDE.md).

### 10.1 Deterministas (el comportamiento queda fijado por la forma, sin 0B)

| Criterio | Prueba | Qué comprueba | Caso |
|---|---|---|---|
| C-01 | `test_numeracion_conserva_literal_con_ceros` | `#012a` → `012a`, base 12, sufijo `a` | S-19 |
| C-02 | `test_numeracion_sufijo_pegado_se_conserva` | `#12A` → sufijo `A`, unión `pegado` | S-01 |
| C-03 | `test_numeracion_sufijo_con_espacio_o_guion_no_se_pierde` | `12 A` y `12-A` conservan `A` y su unión | N-05, S-24 |
| C-04 | `test_numeracion_no_funde_pegado_con_espaciado` | `12A` ≠ `12 A` ≠ `12-A` ≠ `12a` | N-05 |
| C-05 | `test_numeracion_no_trunca_sufijo_de_dos_letras` | `12ab` → `ab` | N-06 |
| C-06 | `test_numeracion_misma_base_numeros_distintos` | `1A`/`1B` → base 1, escritos distintos | S-17 |
| C-07 | `test_numeracion_sufijo_nunca_se_marca_como_observacion_de_funcion` | para `12A/12B/12a`, el estado de la función del sufijo es `sin_atribuir` | S-01, S-04 |
| C-08 | `test_numeracion_rango_con_guion_y_con_a` | `12-14` y `12 a 14` → rango (12,14), separador | S-21, S-22 |
| C-09 | `test_numeracion_a_de_rango_no_es_sufijo` | `12 a 14` no produce sufijo `a` | P8, N-04 |
| C-10 | `test_numeracion_rango_no_infiere_total` | `12-14` no rellena `entrega.total` | §6.7 |
| C-11 | `test_numeracion_anual_con_numero_propio` | `Anual 2` → tipo `anual` (hipótesis), propio `2`, serie sin la palabra | S-07, S-10 |
| C-12 | `test_numeracion_anual_tras_numero_separa_ambos` | `#12 Anual 1` → número 12 y propio 1 | S-08 |
| C-13 | `test_numeracion_especial_con_numero_propio` | `#12 - Especial Olmeque 2` → tipo `especial`, propio `2` | S-11 (forma) |
| C-14 | `test_numeracion_entrega_n_de_m_y_parte` | `(1 de 2)` y `Parte 2` se conservan | S-14, S-16 |
| C-15 | `test_numeracion_volumen_no_es_posicion` | `Vol 2 #12` → volumen 2, base 12, sin posición | N-07, P6 |
| C-16 | `test_numeracion_posicion_con_separador_es_hipotesis` | `051 - Serie #34` → posición `051` (hipótesis), base 34 | S-25, S-28 |
| C-17 | `test_numeracion_posicion_sin_separador_queda_sin_atribuir` | `051 Serie #34` → pista sin atribuir; no se quita de `serie` | S-27 |
| C-18 | `test_numeracion_posicion_no_toca_el_numero_editorial` | D3/D4 no contienen la posición; sin ceros-como-prueba | §5.2 |
| C-19 | `test_numeracion_posicion_y_sufijo_y_anual_a_la_vez` | `51 Serie #34B Anual 2` → posición 51, escrito `34B`, propio 2, **sin** afirmar relación entre `B` y `Anual 2` | S-26 (forma) |
| C-20 | `test_numeracion_decimal_con_almohadilla` | `#12.5` → escrito `12.5`, base 12, `.5` sin atribuir | S-06 |
| C-21 | `test_numeracion_decimal_sin_almohadilla_no_es_numero` | `Serie 12.5` → `D12 decimal-sin-almohadilla` | §5.1 |
| C-22 | `test_numeracion_proteccion_anio_no_es_numero` | `(2011)` → D9, no base | P1 |
| C-23 | `test_numeracion_proteccion_anio_pegado_al_titulo` | `Serie 2099 #12` → título, base 12 | P1, N-03 |
| C-24 | `test_numeracion_proteccion_aniversario` | `30 Aniversario #5` → base 5, D12 `aniversario` | P2 |
| C-25 | `test_numeracion_proteccion_token_con_mas` | `X+66 #3` → base 3, `X+66` no se parte | P3 |
| C-26 | `test_numeracion_proteccion_numero_de_la_carpeta` | carpeta `… 12` + nombre sin número → D3 vacío; pista `origen=carpeta` sin atribuir | P4 |
| C-27 | `test_numeracion_proteccion_cifra_letra_y_letra_suelta` | `3D`, `A Tavira` no son sufijo | P5, N-01, N-02 |
| C-28 | `test_numeracion_proteccion_corchetes_ajenos` | cifras de `[…]` no son número | P7 |
| C-29 | `test_numeracion_conflicto_de_protecciones_gana_no_extraer` | P1+P5 a la vez no extrae | §4 |
| C-30 | `test_numeracion_descartados_con_motivo` | toda cifra protegida aparece en D12 con motivo | §4 |
| C-31 | `test_numeracion_estado_y_fragmento_en_cada_observacion` | cada valor trae `estado`, `texto` literal y `origen` | §3.1 |
| C-32 | `test_numeracion_estados_pertenecen_al_vocabulario_cerrado` | solo observación/hipótesis/sin atribuir | §3.1 |
| C-33 | `test_numeracion_es_pura_sin_io` | sin importar `sqlalchemy`, `httpx`, `open`/`Path.read*` (prueba estática, como BL-INT1 C15) | §9 |
| C-34 | `test_numeracion_no_cambia_parse_comic_filename` | para los 41 casos del corpus, `parse_comic_filename` devuelve lo mismo antes y después (I1/I2) | §7.2 |
| C-35 | `test_numeracion_base_coincide_con_issue_number_en_casos_correctos` | I1: `base` = entero de `issue_number` salvo defectos listados | §7.2 |
| C-36 | `test_numeracion_serializa_a_json_sin_rutas` | la salida solo lleva listas y cadenas; sin ruta ni nombre de carpeta completo | §7.1 |
| C-37 | `test_numeracion_no_vincula_ni_crea_ni_persiste` | no importa `models`; sin llamadas a sesión (estática) | §6.1–6.3, 6.10 |
| C-38 | `test_numeracion_nombres_del_corpus_son_sinteticos` | ningún caso contiene nombre fuera del vocabulario (reutiliza la guarda del corpus) | §0 |
| C-39 | `test_numeracion_nunca_atribuye_en_la_carpeta` | un número solo en la carpeta no llega a `numero_escrito` | §6.6 |
| C-40 | `test_numeracion_sin_atribuir_no_se_resuelve_por_defecto` | para la lista de §10.2, `estado ∈ {hipótesis, sin atribuir}` y ninguna lleva `observación` de función | V1 |

### 10.2 Pendientes de acreditación 0B

Qué **valor** corresponde a estos casos depende de la adjudicación del PO. **No se escribe ninguna expectativa de significado.**
Lo único que se prueba hoy es C-40 (se abstiene). Cuando 0B los adjudique, se promueven de `sin_acreditar` a
`correcto`/`defecto` por **cambio de especificación primero** (CLAUDE.md §9):

| Id | Casos | Qué falta decidir | Prueba futura (nombre reservado) |
|---|---|---|---|
| E-01 | S-02, S-03 | si «Avance»/`#0` es entrega aparte | `test_numeracion_0b_avance_...` |
| E-02 | S-04, S-05, S-13, S-20 | si `B`, «Especial», «Variante B» identifican algo | `test_numeracion_0b_complementaria_...` |
| E-03 | S-09, S-26 | si `B` y «Anual 2» se refieren a lo mismo | `test_numeracion_0b_b_y_anual_...` |
| E-04 | S-12 | si las partes del evento cruzan series | `test_numeracion_0b_evento_...` |
| E-05 | S-15, S-24 | si `a` y «1 de 2» son la misma división; si el guion es sufijo | `test_numeracion_0b_division_...` |
| E-06 | S-23 | si «12» de una recopilación es el primero del tramo o una etiqueta | `test_numeracion_0b_recopilacion_...` |
| E-07 | S-27 | cuándo un prefijo sin separador es posición | `test_numeracion_0b_prefijo_sin_separador_...` |
| E-08 | D10b | qué significa un sufijo final de rango (entrega partida) | `test_numeracion_0b_rango_con_sufijo_...` |

## 11. Abiertos (dependen del PO; no se inventan)

| Id | Pregunta | Efecto si cambia |
|---|---|---|
| A1 | ¿Se aprueba la entrega **7a** aditiva y la **7b** (corregir campos vigentes) como dos historias? | Sin 7b, `serie` sigue contaminada por «Anual» y el 1B depende de `observar_numeracion` |
| A2 | Lista cerrada de palabras de tipo (D6) y de aniversario (P2): ¿cuáles, y en qué idiomas? | Cambia C-11…C-13 y C-24; se versiona como `vocabulario` |
| A3 | Separadores válidos para posición de lectura (D1 hipótesis): ¿solo ` - `? ¿también `.` `_`? | Cambia C-16/C-17; una medición contra la muestra 0B lo decidiría (feedback «medir antes de automatizar») |
| A4 | Un rango con sufijo final (`#12-14A`) y las «entregas partidas»: ¿sufijo del rango o de la entrega? | D10b queda siempre «sin atribuir» hasta entonces |
| A5 | Un único número antes del separador sin más marcador (`34 - Serie`): ¿posición o número? | Hoy se deja como el parser lo lee; no se promueve |
| A6 | ¿Algún día se propondrá el número desde la carpeta (hipótesis 3 de la línea BL-INT7 del backlog)? | P4 lo prohíbe en 7a; proponerlo es otra historia con su medición (tanda 3 de 0B, categoría `sin_numero`) |
| A7 | Nombre del campo de posición en superficie (¿«posición en tu lista»?) y su alta en el glosario §14 | Solo cuando haya pantalla (§8) |

Estas siete son lo que **esta** especificación necesita; no se identifican con las seis preguntas de 0B (cuyo texto no consta
en `main`): el coordinador las cruza.

## 12. Riesgos y límites

- Las filas «Hoy» de BL-INT5 son sondeos puntuales sobre `main` el 2026-12-14, no pruebas; el rojo de la implementación las
  comprobará de verdad (incluido el comportamiento de decimales sin `#`).
- «Hipótesis» no es «hecho»: ningún consumidor puede usarla para vincular, mover o crear. La 1B la usará solo para **proponer**
  un orden que la persona confirma.
- Una protección demasiado ancha (P2, P7) puede ocultar un número real. Por eso lo protegido **se nombra** en D12 y la
  medición posterior cuenta cuántos casos cambiaron.
- La prevalencia de cada función **no** puede derivarse hasta que 0B esté adjudicado.
- Los nombres usan solo palabras ficticias del corpus; no hay series, editoriales, archivos ni rutas reales.
- No cierra ni sustituye ninguna decisión del PO sobre 0B. No autoriza ejecutar nada en la Pi.

## 13. Definición de hecho (de la implementación futura, no de esta PR)

Esta PR se da por hecha con la especificación fusionada tras revisión del PO. La implementación (7a) lo estará cuando: C-01…C-40
en verde, rojo previo acreditado en la PR, `parse_comic_filename` intacto (C-34), corpus ampliado con su huella regenerada y
revisada, y `docs/BACKLOG.md` con la nota «cómo se cerró» (CLAUDE.md §9).
