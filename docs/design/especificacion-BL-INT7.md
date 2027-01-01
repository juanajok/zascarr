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
> **Enmiendas de la implementación 7a (2026-12-14):** K (cifra con texto dentro del paréntesis, decidida por el PO, §3.4) y L
> (precisiones de forma que la implementación necesita y que la especificación dejaba abiertas, §3.5; **a revisar por el PO**).
> **Resoluciones del PO incorporadas (2026-12-14):** A1–A7 aprobadas (§11) y cinco enmiendas, F (conservar todas las expresiones
> numéricas, §7.1), G (cifras entre paréntesis, P7/D13), H (C-17/C-19 con la misma regla) I (la observación sintáctica no acredita
> la numeración editorial, §14) y J (varias numeraciones editoriales legítimas; el mismo número escrito con distinto secundario
> no son copias, §3.3). **Pendiente de aprobación del SHA definitivo antes de programar.** La adjudicación de 0B sigue siendo
> del PO: lo que depende de ella va como «pendiente de acreditación 0B» (§10.2) y **no bloquea 7a**.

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
| D1 | **posición de lectura** | Texto del prefijo numérico (`051`, `51`); el entero aparte | **hipótesis** con separador de §5.2 (` - `, `. `, `.- `, ` _ `); **sin atribuir** sin separador (`051 Zorvak …`, `051_Zorvak_34`) o sin otro número (`051 - Serie`) | S-25…S-28 |
| D2 | **serie** | La serie **sin** prefijo de posición, sin sufijo ni palabra de tipo | observación (la del parser, ver §7) | todos |
| D3 | **número escrito** | El texto exacto tras `#` o espacio: ceros, mayúsculas, decimal, **y** la forma de unión del sufijo | observación | S-01, S-19, N-05, N-06 |
| D4 | **base** | El entero de D3 (`12` de `12A`, de `012a`, de `12.5`) | observación | S-17, S-19 |
| D5 | **sufijo** | Cola de letras pegada, con espacio o con guion, **conservada íntegra** (`A`, `ab`, ` A`, `-A`) y su **unión** (`pegado`/`espacio`/`guion`) | **observación** de la forma; su **función**, **sin atribuir** | S-01, S-04, S-24, N-05, N-06 |
| D6 | **tipo de publicación sugerido** | Palabra del vocabulario cerrado de §4.1 (`anual`, `especial`, `avance`, `variante`, `recopilacion`, `parte`, `contenido_adicional`) y su **literal original** | **hipótesis** (solo sugerencia); «Bonus Book» = `contenido_adicional`, **no** historia complementaria | S-02, S-07…S-13, S-20, S-23 |
| D7 | **número propio del especial** | El número que sigue a la palabra de tipo («Anual **2**», «Especial Olmeque **2**») | **hipótesis** (que es propio y no de la serie) | S-07, S-08, S-10, S-11, S-12 |
| D8 | **volumen** | `Vol N` (el actual `volume`), nunca posición ni número | observación | S-18, N-07 |
| D9 | **año / fecha editorial** | El año con su origen (`parentesis`, `suelto`, `carpeta`); **separado** del número y de la posición | observación (que hay 4 cifras 1900–2099); «editorial» **sin atribuir** | N-03 |
| D10 | **rango** | `inicio` y `fin` escritos, el separador (`-`/`a`) y la **parte final** (D10b) | observación (forma de rango) | S-21, S-22, N-04 |
| D10b | **sufijo final del rango** | Letra unida al extremo final (`049-051a`): `inicio:"049"`, `fin:"051a"`, `base_inicio:49`, `base_fin:51`, `sufijo_fin:"a"`, `funcion_sufijo:"sin_atribuir"`. **No** genera los números 49, 50 y 51 | **sin atribuir** | — (A4, resuelta) |
| D11 | **entrega** | `parte`/`total` de «1 de 2», «Parte 2» | observación | S-14, S-15, S-16 |
| D13 | **numeraciones secundarias** | Lista `numeraciones_secundarias`: cada cifra desnuda entre paréntesis que no es año, «N de M», `Vol` ni resolución/páginas, con `funcion:"sin_atribuir"` y `origen:"nombre"` (`Zorvak #03 (122)` → `["122"]`); fuera del número editorial principal pero disponible. Con texto dentro del paréntesis, §3.4 | **sin atribuir**; su posible función es la **función candidata** `numeracion_editorial_alternativa` (§3.3) | — (G, J) |
| D12 | **números descartados con motivo** | `(texto, motivo)` de cada cifra que **no** se leyó como número (§4) | observación | N-01…N-03, §4 |

Todas las dimensiones son **vistas** sobre la lista completa de expresiones de §7.1 (enmienda F).

Nota sobre D3/D4/D5: el parser actual devuelve `numero` normalizado. El contrato exige **añadir** el literal; no sustituir el
campo vigente (§7).

### 3.3 Varias numeraciones editoriales legítimas (enmienda J)

La investigación bibliográfica de 0B halló que **una misma serie puede tener varias numeraciones editoriales legítimas**: el
**número de portada**, una **numeración acumulada** y un **número de etapa** (con reinicio). Una cifra secundaria puede ser
cualquiera de ellas, o ninguna. Por eso:

- Las cifras secundarias se conservan como **`numeraciones_secundarias`** (lista, una entrada por cifra, con literal, posiciones,
  `funcion: "sin_atribuir"`, `origen: "nombre"`).
- Se añade **`numeracion_editorial_alternativa`** con valor candidato `acumulada` / `de_etapa` / `de_portada`. Es una **función
  candidata**, siempre `sin_atribuir`: **nunca un hecho**. 7a solo la **anota** si una regla de vocabulario cerrado la sugiere
  (una palabra como «acumulado» o «etapa» junto a la cifra, lista versionada); si no hay regla, queda vacía.
- **Dos nombres con el mismo número escrito y distinto secundario son observaciones distintas.** El parser no los trata como
  iguales, no los agrupa y **no concluye ni sugiere que sean copias** por compartir número escrito: pueden ser **publicaciones
  diferentes**.

Ejemplos sintéticos:

| Nombre | Resultado |
|---|---|
| `Zorvak #03 (99)` y `Zorvak #03 (122)` | mismo `numero_escrito` `03`, base 3; secundarias `["99"]` y `["122"]`: **dos observaciones distintas**, sin relación de copia |
| `Zorvak #03 (acumulado 122)` | base 3; secundaria `122`, candidata `acumulada` (sin atribuir) |
| `Zorvak #03 (etapa 2, n. 3)` | base 3; secundarias `["2","3"]`, candidata `de_etapa` (sin atribuir) |
| `Zorvak #122` y `Zorvak #03 (122)` | portada `122` frente a portada `03` con secundaria `122`: **no se igualan** (acumulada y portada pueden representar las mismas publicaciones con valores distintos) |
| `Quendel #01 (etapa 2)` y `Quendel #24 (etapa 1)` | reinicio de etapa: dos observaciones con base 1 y 24; el parser **no** deduce orden ni equivalencia |

### 3.6 Contrato de fragmento (aprobado por el PO tras la puerta de ComicTagger)

La capa de reglas no lee el texto directamente: recibe **fragmentos** de una capa de lectura (lexer) intercambiable. Un `Fragmento` es
`literal` (texto exacto), `inicio` y `fin` (`[inicio, fin)` en el texto recibido) y `tipo` (conjunto cerrado: `digitos`, `letras`,
`espacio`, `simbolo`). Los fragmentos cubren el texto sin huecos ni solapes. `observar_numeracion` acepta el lexer como parámetro
opcional (por defecto, el propio de 7a); la capa de reglas **no sabe quién produce los fragmentos** y rechaza (`ValueError`) los que no
cumplan el contrato. Así se podrá enchufar otro lexer en 7b sin tocar las reglas. Cada cifra es un fragmento propio, aunque la
expresión resultante (un rango, «N de M») la agrupe (C-72).

### 3.4 Cifra con texto dentro del paréntesis (enmienda K, decidida por el PO)

D13 no se limita a la cifra sola: una cifra **dentro de un paréntesis con texto** se decide por la **forma de la cifra** y por una
lista cerrada de unidades, **nunca** por la palabra que la acompaña (que no se interpreta: no se atribuye «editorial»).

| Nombre | Resultado |
|---|---|
| `Zorvak #03 (99)` | secundaria `99`, sin atribuir |
| `Zorvak #03 (99 Tavira)` | **conserva `99` como candidato secundario sin atribuir**; «Tavira» no se interpreta ni se atribuye como editorial |
| `Zorvak #03 (1999 Tavira)` | `1999` es **año candidato** (D9, P1), no secundaria |
| `Zorvak #03 (99 páginas)` | **descartado como numeración** (D12, motivo `paginas`) |
| `Zorvak #03 (300 dpi)` | **descartado como numeración** (D12, motivo `resolucion`) |

Unidades cerradas y versionadas de P7a: resolución (`dpi`, `ppp`, `NNNp`), páginas (`pág`, `págs`, `página(s)`, `page(s)`, `pp`).

### 3.5 Precisiones de forma fijadas al implementar (enmienda L; el PO debe revisarlas)

La implementación necesita cerrar lo que el texto dejaba abierto. Se fija así, sin cambiar ningún criterio previo:

1. **Valores de `Estado`:** `observacion`, `hipotesis`, `sin_atribuir` (ASCII, serializables). Las tablas siguen escribiéndolos con tilde.
2. **Conjunto cerrado de `funcion_candidata`:** el de §7.1 más `decimal` (la parte `.5` de `#12.5`, y `051.5`) y `candidato`
   (cifra sin función atribuida: A5, pista de carpeta, P4). Estado de ambos: `sin_atribuir`.
3. **Sufijo (D5):** la `Expresion` `sufijo` lleva **solo las letras** (`A`); la unión (`pegado`/`espacio`/`guion`) va en su detalle.
   `numero_escrito` incluye la unión (`12 A`, `12-A`). Sufijo: 1–2 letras pegadas; una letra tras espacio (mayúscula, o minúscula
   solo al final del nombre y nunca si sigue un número: eso es rango, P8); una o dos letras tras guion sin espacios.
4. **Palabra de tipo (D6) y «forma parte del título» (C-50):** una palabra del vocabulario se reconoce como tipo solo si (a) le
   sigue su número propio, o (b) va **después** del número editorial, dentro de paréntesis/corchetes o tras ` - `. Antes del número y
   sin número propio queda en el título.
5. **Número propio (D7):** solo para `anual` y `especial`; `especial` admite **una** palabra intermedia («Especial Olmeque 2»).
   «Parte N» es entrega (D11), no número propio. Con «N de M» manda D11 (`Especial 3 de 5` → entrega 3/5, sin número propio).
6. **Año (P1) sin paréntesis:** antes del número editorial, pegado al título → título (D12 `anio-en-titulo`); después del número o
   sin número → D9. Un prefijo de cuatro cifras 1900–2099 es año, no posición.
7. **Posición de lectura sin otro número (A5):** `051 - Serie` y `34 - Serie` → `candidato` sin atribuir (no `posicion_lectura`).
   `posicion_lectura` sin atribuir se reserva para el prefijo sin separador **con** otro número (C-17, C-19a).
8. **Alternativa (§3.3):** lista cerrada versionada: `acumulada` (acumulado, acumulada), `de_etapa` (etapa), `de_portada`
   (portada, cover). La palabra se anota como `Expresion` `numeracion_editorial_alternativa` (`sin_atribuir`, regla `ALT-…`) y la
   cifra que la sigue (con `n.`/`nº` opcional) es secundaria, dentro o fuera del paréntesis.
9. **Posiciones (C-43, C-36):** `nombre[inicio:fin] == literal` vale para `origen=nombre`; con `carpeta`/`carpeta_superior` las
   posiciones son relativas al texto de la carpeta recibido. La salida **no** guarda el nombre ni la carpeta.
10. **Cifra no reconocida:** toda cifra del nombre que ninguna regla reclame va a D12 con motivo `cifra-en-titulo`.
11. **Rango:** el `#` es opcional; el extremo final debe ser mayor que el inicial y ninguno puede ser un año 1900–2099.
12. **D2 `serie` y C-11/C-17:** `serie` es **la del parser** (`parse_comic_filename(nombre)`, sin carpeta, para no copiar texto de la
    carpeta a la salida) y en 7a **no se corrige**; el criterio C-11 («serie sin la palabra») se cumple por **separación en
    expresiones** (la palabra de tipo y su número propio son `Expresion` aparte), no porque `serie` las excluya: eso es 7b.
13. **JSON:** `a_dict()` serializa `serie` y `expresiones` (cada una con `literal`, `inicio`, `fin`, `origen`, `funcion_candidata`,
    `estado`, `regla`, `detalle`); los accesos de conveniencia no se serializan (son derivados, F).
14. **Número sin `#`:** se reconoce el **último** número de 1–4 cifras (no año) que cierra el nombre o al que sigue ` (`, ` [`, un
    guion o una palabra de tipo; su sufijo solo puede ir tras espacio o guion (pegado sin `#`, `12A`, es P5 y se descarta
    `cifra-letra-en-titulo`). Un número seguido de otras palabras («20 años») no es el número editorial: `cifra-en-titulo`.
    Con `#` es número editorial el **primero**; los demás `#` van a D12 (`almohadilla-adicional`).
15. **Número propio y título:** con palabra intermedia («Especial Olmeque 2») el número **no** puede ir con `#` (`Special Forces #3`
    es la serie y el 3 su número); un año (1900–2099) nunca es número propio. Una palabra de tipo seguida de una entrega «N de M»
    se reconoce como tipo (`Especial 3 de 5`); «de 12» sin número inicial es entrega con `parte` vacía.
16. **Rango:** con espacios alrededor del guion solo si lleva `#` (`#12 - 14`); sin `#` el guion va pegado (`12-14`) y no puede
    seguir a un guion o a un separador de fecha. **Paréntesis y corchetes:** una cifra pegada a una letra dentro de un paréntesis
    (`(v2)`) va a D12 `cifra-pegada-a-letra`; en corchetes toda cifra va a D12 `etiqueta-con-cifra`.
17. **Corpus ejecutable:** la ampliación del corpus BL-INT5 de §7.3 (nueva capa `numeracion`, huella) **no** se hace en esta PR;
    los casos van en las pruebas, y C-34 se comprueba contra una instantánea de `parse_comic_filename` sobre los 41 casos del corpus.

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
| P7 | **Corchetes y paréntesis** | (a) Cifras de **resolución, páginas o etiqueta** reconocidas (`1080p`, `300 dpi`, `32 pág`, `99 páginas`, `[…]` de etiqueta) no son número: D12. (b) Una cifra **desnuda** entre paréntesis que no sea año, «N de M» o `Vol` **no se descarta**: D13 `numeraciones_secundarias`, sin atribuir y fuera de D3/D4 (G) | `Zorvak Quendel #12 [Tavira 2023]` · `Zorvak #03 (122)` | base 12; 2023 → D9 · base 3, secundario `122` |
| P8 | **La `a` de un rango no es sufijo** | `12 a 14` es rango; no `12a` | S-22, N-04 | D10 |
| P9 | **`12 A` ≠ `12A`** | La unión (`espacio` vs `pegado`) se conserva y **nunca** las hace iguales por defecto | N-05 | misma base, uniones distintas |
| P10 | **Truncado silencioso** | `12ab` se conserva como `ab` (D5), no como `a` | N-06 | sufijo `ab` |

Si dos reglas chocan (p. ej. P1 y P5), gana la **protección** (no extraer) y se anota el motivo en D12. Una cifra protegida
**se nombra**, no desaparece: eso es lo que permite medir luego cuántas falsas extracciones evitó la regla.

### 4.1 Vocabulario cerrado (A2, aprobado)

Palabras **completas**, insensibles a mayúsculas y acentos, español e inglés; **siempre se conserva el literal original** (`Annual`,
`ANUAL`). Versionado como `vocabulario` (revisable en el diff). Una expresión que pueda formar parte del título y cuya función sea
ambigua **se conserva como parte del título** (D2), sin D6.

| Tipo (D6) | Palabras |
|---|---|
| `anual` | anual, annual |
| `especial` | especial, special |
| `avance` | avance, adelanto, preview, sneak peek |
| `variante` | variante, variant |
| `recopilacion` | recopilación, recopilatorio, pack, compilation |
| `parte` | parte, part |
| `aniversario` (P2) | aniversario, aniv, aniv., anniversary |
| `contenido_adicional` | «Bonus Book» — indicador de contenido adicional; **no** se equipara a historia complementaria |

## 5. Decimales con `#` y números que parecen posición personal

### 5.1 Decimales

- Con `#`: `#12.5` → D3 `12.5`, D4 `12`, parte decimal `.5`, `marca=almohadilla`. La función de «.5» (intermedio, extra, decimal
  editorial) queda **sin atribuir** (S-06). `#12,5` se trata igual **si** la coma va entre cifras; el literal conserva la coma.
- Sin `#` (`Zorvak Quendel 12.5`): **no** se lee como número (puede ser versión, año.mes…). Queda en D12 con motivo
  `decimal-sin-almohadilla`. *Verificar el comportamiento actual en la fase roja; el contrato no lo adivina.*
- Un decimal nunca altera D4: la base de `12.5` es `12`, y **no** funde `12.5` con `12` ni con `13`.

### 5.2 Posición de lectura (A3, aprobada; A5)

Prefijo de 1–4 cifras al principio del nombre. **Siempre hipótesis, nunca hecho.** Los ceros iniciales no son prueba.

| Forma sintética | Resultado |
|---|---|
| `051 - Zorvak #34` | posición `051`: **hipótesis** |
| `051. Zorvak #34` | posición `051`: **hipótesis** |
| `051.- Zorvak #34` | posición `051`: **hipótesis** (la forma `.-` entra desde el principio: hay evidencia en 0B) |
| `051 _ Zorvak #34` | posición `051`: **hipótesis** |
| `051 Zorvak #34` | pista **sin atribuir** (sin separador); no se quita de `serie` en 7a |
| `051_Zorvak_34` | pista **sin atribuir** |
| `051 - Zorvak` (sin otro número) | pista **sin atribuir** (A5: candidato sin función) |
| `051.5 Zorvak #34` | **decimal protegido** (§5.1) y **sin atribuir**; no es posición |

- Se conserva el literal (`051`) y el entero (`51`); nunca se escribe en D3/D4 ni se usa para ordenar la numeración editorial.
- Un número inicial aislado (`34 - Zorvak`) es **candidato sin función atribuida** (A5): no se promueve a posición ni a número.
- Un número solo en la **carpeta** es únicamente una pista independiente con `origen=carpeta` (A6, P4).
- La misma regla vale con más marcadores: `51 Serie #34B Anual 2` (sin separador) → 51 **sin atribuir**; `51 - Serie #34B Anual 2`
  → 51 **hipótesis** (enmienda H).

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
10. **No acredita** la numeración editorial: que aparezca `#34B` es una observación sintáctica (§14).
11. **No persiste** nada: sin migración, sin columna nueva, sin `metadata_`.

## 7. Salidas y compatibilidad

### 7.1 Forma de la salida: lista completa de expresiones (enmienda F)

La representación **completa** es una tupla ordenada de `Expresion` (frozen), una por **cada** expresión numérica o
numérica-con-letra del nombre. Los campos individuales (`posicion`, `numero_escrito`, `base`, `sufijo`, `union_sufijo`,
`tipo_sugerido`, `numero_propio`, `numeraciones_secundarias`, `numeracion_editorial_alternativa`, `volumen`, `anio`, `rango`, `entrega`, `descartados`) son **accesos de
conveniencia derivados** de esa tupla: nunca una fuente distinta. Cada `Expresion` guarda:

| Campo | Contenido |
|---|---|
| `literal` | texto exacto del nombre |
| `inicio`, `fin` | posición en el nombre recibido (puntos de código, intervalo `[inicio, fin)`) |
| `origen` | `nombre` / `carpeta` / `carpeta_superior` |
| `funcion_candidata` | valor de un conjunto cerrado (`posicion_lectura`, `numero_escrito`, `base`, `sufijo`, `numero_propio`, `numeraciones_secundarias`, `numeracion_editorial_alternativa`, `volumen`, `anio`, `rango`, `entrega`, `tipo`, `descartado`) |
| `estado` | observación / hipótesis / sin atribuir |
| `regla` | id de la regla que la reconoce (`P1…P10`, `POS-SEP`, `POS-SIN-SEP`, `VOC-ANUAL`…) |

Ejemplo sintético completo, `051 Zorvak #34B - Anual 2 (1998)`:

| literal | inicio–fin | función candidata | estado |
|---|---|---|---|
| `051` | 0–3 | posición de lectura | **sin atribuir** (sin separador entre `051` y la serie) |
| `34B` | 12–15 | número escrito | **observación** de forma |
| `34` | 12–14 | base | observación de forma |
| `B` | 14–15 | sufijo | función **sin atribuir** (la forma, observación) |
| `Anual` | 18–23 | tipo `anual` | **hipótesis** |
| `2` | 24–25 | número propio del anual | **hipótesis** |
| `1998` | 27–31 | año | **observación** de forma |

Debe poder alimentar después a BL-IA08b **sin reconstruir el nombre**: cada fragmento se localiza por sus posiciones y se conoce
la regla que lo reconoció. Más ejemplos sintéticos (todos con la misma estructura de salida):

| Nombre | Resultado destacable |
|---|---|
| `Zorvak #03 (122)` | base 3; `122` → D13 `numeraciones_secundarias`, **sin atribuir** |
| `Zorvak #12 - Bonus Book` | base 12; `Bonus Book` → tipo `contenido_adicional` (hipótesis), **no** complementaria |
| `051.- Zorvak #34` | posición `051` **hipótesis** (separador `.-`) |
| `Zorvak #049-051a` | rango `{inicio:"049", fin:"051a", base_inicio:49, base_fin:51, sufijo_fin:"a", funcion_sufijo:"sin_atribuir"}`; no genera 49, 50, 51 |
| `51 Zorvak #34B Anual 2` / `51 - Zorvak #34B Anual 2` | 51 **sin atribuir** / 51 **hipótesis**; mismo `34B` y mismo `Anual 2` |

La salida es **serializable** a JSON (listas y cadenas), sin rutas.

### 7.2 Compatibilidad en dos entregas (A1 de §11, aprobada)

- **Entrega 7a (aditiva, el contrato de esta especificación).** `observar_numeracion` es **nueva y opt-in**. `parse_comic_filename`,
  `ParsedComicName` y sus 12 consumidores **no cambian**: ni campos, ni valores, ni orden. Invariante **I1:** para todo nombre
  que hoy devuelve `issue_number != ""`, la `base` de la observación coincide con su entero salvo los casos ya marcados
  `defecto` en el corpus. Invariante **I2:** `numero_escrito`, normalizado como hoy, reproduce `issue_number` en los casos
  correctos del corpus. Los consumidores nuevos (`interpretaciones`, `inventario_parcial`, y la 1B) leen la observación.
- **Entrega 7b (correcciones de campos vigentes, solo si el PO las aprueba caso a caso).** Los defectos que hoy contaminan
  `serie` o pierden número (`S-07`, `S-08`, `S-09`, `S-16`, `S-21`, `S-22`, `S-24`, `S-25`, `S-26`, `S-27`) cambian
  `parse_comic_filename` **después** de su propio rojo. Cada uno exige su historia y su revisión de los 12 consumidores
  (vinculación, seguimiento y revisión por carpeta se ven afectados). **No se hace en 7a.** 7a y 7b son historias independientes. Antes de 7b se revisará si las fichas de benchmark reutilizadas siguen siendo suficientes (§13 de CLAUDE.md).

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
| C-16 | `test_numeracion_posicion_con_separador_es_hipotesis` | `051 - `, `051. `, `051.- `, `051 _ ` → posición `051` hipótesis, base 34 | S-25, S-28 |
| C-17 | `test_numeracion_posicion_sin_separador_queda_sin_atribuir` | `051 Serie #34`, `051_Serie_34` → pista **sin atribuir**; no se quita de `serie` | S-27 |
| C-18 | `test_numeracion_posicion_no_toca_el_numero_editorial` | D3/D4 no contienen la posición; sin ceros-como-prueba | §5.2 |
| C-19a | `test_numeracion_sin_separador_posicion_sin_atribuir_con_sufijo_y_anual` | `51 Serie #34B Anual 2` → 51 **sin atribuir** (misma regla que C-17), escrito `34B`, propio 2, **sin** relación entre `B` y `Anual 2` | S-26 (forma) |
| C-19b | `test_numeracion_con_separador_posicion_hipotesis_con_sufijo_y_anual` | `51 - Serie #34B Anual 2` → 51 **hipótesis**; resto idéntico a C-19a | S-26 (forma) |
| C-20 | `test_numeracion_decimal_con_almohadilla` | `#12.5` → escrito `12.5`, base 12, `.5` sin atribuir | S-06 |
| C-21 | `test_numeracion_decimal_sin_almohadilla_no_es_numero` | `Serie 12.5` → `D12 decimal-sin-almohadilla` | §5.1 |
| C-22 | `test_numeracion_proteccion_anio_no_es_numero` | `(2011)` → D9, no base | P1 |
| C-23 | `test_numeracion_proteccion_anio_pegado_al_titulo` | `Serie 2099 #12` → título, base 12 | P1, N-03 |
| C-24 | `test_numeracion_proteccion_aniversario` | `30 Aniversario #5` → base 5, D12 `aniversario` | P2 |
| C-25 | `test_numeracion_proteccion_token_con_mas` | `X+66 #3` → base 3, `X+66` no se parte | P3 |
| C-26 | `test_numeracion_proteccion_numero_de_la_carpeta` | carpeta `… 12` + nombre sin número → D3 vacío; solo pista independiente `origen=carpeta` sin atribuir (A6) | P4 |
| C-27 | `test_numeracion_proteccion_cifra_letra_y_letra_suelta` | `3D`, `A Tavira` no son sufijo | P5, N-01, N-02 |
| C-28 | `test_numeracion_proteccion_corchetes_ajenos` | resolución, páginas y etiquetas `[…]` → D12, no número | P7a |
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
| C-41 | `test_numeracion_tupla_completa_es_la_fuente` | los campos de conveniencia son derivables de la tupla; ninguno aporta algo ausente de ella | F |
| C-42 | `test_numeracion_expresion_lleva_literal_posiciones_origen_funcion_estado_regla` | cada `Expresion` trae los seis datos de §7.1 | F |
| C-43 | `test_numeracion_posiciones_coinciden_con_el_nombre` | `nombre[inicio:fin] == literal` para todas las expresiones | F |
| C-44 | `test_numeracion_ejemplo_completo_051_34b_anual_2_1998` | la tabla de §7.1 exacta | F |
| C-45 | `test_numeracion_cifra_entre_parentesis_es_secundaria` | `Zorvak #03 (122)` → base 3, `numeraciones_secundarias` `122` sin atribuir | G |
| C-46 | `test_numeracion_secundario_no_entra_en_el_numero_editorial` | `122` ausente de D3/D4 | G |
| C-47 | `test_numeracion_parentesis_con_anio_o_n_de_m_no_es_secundario` | `(1998)`→D9, `(1 de 2)`→D11 | G, P7 |
| C-48 | `test_numeracion_bonus_book_es_contenido_adicional_no_complementaria` | tipo `contenido_adicional`, hipótesis | A2 |
| C-49 | `test_numeracion_vocabulario_palabras_completas_insensible_y_literal` | `ANNUAL`/`Preview`/`sneak peek` reconocidas y literal conservado; `Anualidad`, `Specialty` **no** | A2 |
| C-50 | `test_numeracion_expresion_ambigua_queda_en_el_titulo` | una palabra del vocabulario que forma parte del título no genera D6 | A2 |
| C-51 | `test_numeracion_separador_punto_guion_es_hipotesis` | `051.- Serie #34` → hipótesis | A3 |
| C-52 | `test_numeracion_prefijo_sin_separador_y_sin_otro_numero_son_pistas` | `051_Serie_34` y `051 - Serie` → sin atribuir | A3, A5 |
| C-53 | `test_numeracion_prefijo_decimal_es_decimal_protegido` | `051.5 Serie #34` → decimal sin atribuir, no posición | A3 |
| C-54 | `test_numeracion_numero_inicial_aislado_candidato_sin_funcion` | `34 - Serie` → candidato sin función, no número ni posición | A5 |
| C-55 | `test_numeracion_rango_con_sufijo_final_unido_al_extremo` | `049-051a` → el objeto de §7.1 | A4 |
| C-56 | `test_numeracion_rango_no_genera_numeros_intermedios` | no aparecen 49, 50, 51 como números ni publicaciones | A4 |
| C-57 | `test_numeracion_observacion_sintactica_no_acredita_numero_editorial` | ninguna `Expresion` lleva estado/valor de acreditación editorial; no existe tal campo | I |
| C-58 | `test_numeracion_no_depende_de_ningun_pendiente_0b` | el módulo no importa nada de 0B y C-01…C-72 no usan adjudicaciones | §11 |
| C-59 | `test_numeracion_secundarias_son_lista_sin_atribuir_con_origen_nombre` | `Zorvak #03 (99)` → `numeraciones_secundarias=["99"]`, `funcion` `sin_atribuir`, origen `nombre` | J |
| C-60 | `test_numeracion_mismo_numero_distinto_secundario_son_observaciones_distintas` | `#03 (99)` y `#03 (122)`: misma base y escrito, observaciones **no iguales** | J |
| C-61 | `test_numeracion_no_sugiere_copias_por_compartir_numero_escrito` | ninguna salida lleva campo, estado ni texto de «copia/duplicado/mismo» entre dos nombres con igual número escrito | J |
| C-62 | `test_numeracion_alternativa_es_funcion_candidata_nunca_hecho` | `numeracion_editorial_alternativa` ∈ {acumulada, de_etapa, de_portada, vacío}, estado siempre `sin_atribuir` | J |
| C-63 | `test_numeracion_alternativa_solo_con_regla_de_vocabulario` | sin palabra del vocabulario junto a la cifra, queda vacía | J |
| C-64 | `test_numeracion_doble_numeracion_portada_y_acumulada` | `#03 (acumulado 122)` y `#122` no se igualan | J |
| C-65 | `test_numeracion_reinicio_de_etapa_no_deduce_orden` | `#01 (etapa 2)` y `#24 (etapa 1)` → dos observaciones, sin orden ni equivalencia | J |
| C-66 | `test_numeracion_secundaria_con_texto_en_parentesis_se_conserva_sin_atribuir` | `Zorvak #03 (99 Tavira)` → secundaria `99` sin atribuir; «Tavira» no se interpreta | K |
| C-67 | `test_numeracion_anio_con_texto_en_parentesis_es_anio_candidato` | `Zorvak #03 (1999 Tavira)` → año, no secundaria | K, P1 |
| C-68 | `test_numeracion_paginas_en_parentesis_se_descarta` | `Zorvak #03 (99 páginas)` → D12 `paginas`, sin secundaria | K, P7a |
| C-69 | `test_numeracion_resolucion_en_parentesis_se_descarta` | `Zorvak #03 (300 dpi)` → D12 `resolucion`, sin secundaria | K, P7a |
| C-70 | `test_numeracion_fragmento_contrato_literal_inicio_fin_tipo` | `Fragmento(literal, inicio, fin, tipo)`: `texto[inicio:fin] == literal`, `tipo` ∈ {`digitos`, `letras`, `espacio`, `simbolo`}, y `fragmentar` cubre el texto sin huecos ni solapes | §3.6 |
| C-71 | `test_numeracion_capa_de_reglas_no_conoce_al_productor_de_fragmentos` | un lexer alternativo que dé los mismos fragmentos produce la misma observación; uno inconsistente se rechaza (`ValueError`); la capa de reglas solo recibe fragmentos | §3.6 |
| C-72 | `test_numeracion_fragmentos_individuales_exactos` | `#12-14` y `1 de 2` conservan cada cifra como fragmento propio (`12`, `14`; `1`, `2`), aunque la expresión de rango o de entrega sea una | §3.6 |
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

## 11. Resoluciones del PO y lo que queda abierto

### 11.1 Resueltas (2026-12-14)

| Id | Resolución | Dónde |
|---|---|---|
| A1 | 7a y 7b: dos historias independientes | §7.2 |
| A2 | Vocabulario cerrado es/en, palabras completas, insensible, literal conservado; «Bonus Book» = contenido adicional; ambigua → título | §4.1 |
| A3 | Separadores ` - `, `. `, `.- `, ` _ ` = hipótesis; sin separador, `051_Serie_34`, `051 - Serie` = sin atribuir; `051.5` = decimal protegido | §5.2 |
| A4 | Sufijo final unido al extremo; función sin atribuir; no genera números | D10b, §7.1 |
| A5 | Número inicial aislado: candidato sin función | §5.2 |
| A6 | Número desde la carpeta: solo pista independiente | P4 |
| A7 | «posición en tu lista» aprobado; al glosario §14 cuando exista interfaz | §8 |

### 11.2 Abiertos (ninguno bloquea 7a)

Lo que depende de la adjudicación 0B sigue en §10.2 (E-01…E-08) como `sin_acreditar`. Las seis preguntas privadas de 0B **no se
reproducen**; su correspondencia es **conceptual** y está cubierta por 7a sin esperar:

| Concepto | Cubierto por |
|---|---|
| Separar posición, número escrito, sufijo y número propio | D1, D3, D5, D7; C-19a/b, C-44 |
| Conservar sufijos y extremos de rango sin interpretar la división | D5, D10b; C-55, C-56 |
| Varias numeraciones independientes en un mismo nombre | §7.1 tupla; C-41…C-44 |
| Etiqueta adicional con posible número propio | D6/D7, «Bonus Book»; C-48 |
| Numeraciones secundarias entre paréntesis | D13; C-45…C-47, C-59…C-69 |
| Prefijo numérico aislado sin decidir función | §5.2; C-52, C-54 |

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

Esta PR se da por hecha con la especificación fusionada tras revisión del PO. La implementación (7a) lo estará cuando: C-01…C-72
en verde, rojo previo acreditado en la PR, `parse_comic_filename` intacto (C-34), corpus ampliado con su huella regenerada y
revisada, y `docs/BACKLOG.md` con la nota «cómo se cerró» (CLAUDE.md §9).

## 15. Referencia de diseño para 7b (anotada, **sin comprometer**)

Decisión del PO: ComicTagger **no** se incorpora como dependencia y su procedencia legal no se resuelve. La alternativa elegida para
7a es la implementación propia (C). Como referencia para un posible 7b, y solo si salta un disparador: el lexer adaptado de
ComicTagger conserva **200 fragmentos individuales exactos** frente a los **162** de la implementación propia (C), que devuelve
rangos y «N de M» como una expresión única. El contrato de fragmento de §3.6 deja ese lexer enchufable sin cambiar las reglas.
Esto no autoriza ni planifica ningún cambio.

## 14. Integración con BL-IA08b / E4 (límite explícito, enmienda I)

Reconocer que aparece `#34B` es una **observación sintáctica**: dice qué está escrito, no que sea el número editorial. La
acreditación editorial necesita evidencia adicional (catálogo, fuente, decisión de la persona). Queda escrito como regla de
diseño:

> **El futuro comprobador de compatibilidad numérica de BL-IA08b NUNCA debe tomar una observación sintáctica de 7a como
> confirmación editorial suficiente para descartar una edición.**

7a no incluye esa integración, ni la modificación de consumidores, ni 7b, ni ningún cambio de comportamiento en producción: están
**fuera** (C-34, C-37 y C-57 lo protegen). Ninguna función semántica pendiente de 0B se convierte en hecho.

**Varias numeraciones (enmienda J).** Acumulada y portada pueden representar **las mismas publicaciones con valores distintos**,
y dos archivos con el mismo número escrito y distinto secundario pueden ser publicaciones **diferentes**. Por tanto la
comprobación de compatibilidad numérica de BL-IA08b **debe conocer el sistema de numeración usado** (portada, acumulada,
etapa) antes de comparar dos números; **7a no lo resuelve**: solo conserva las cifras y la función candidata, sin atribuir.
Quedan fuera, como siempre, los consumidores, el matcher, los vínculos y E4.
