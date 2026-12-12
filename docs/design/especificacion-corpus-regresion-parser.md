# Especificación BL-INT5 — Corpus de regresión del parser y del piloto, antes de tocar ninguna regla

> **Estado:** PROPUESTA para revisión del PO. Nada de esto está aprobado ni programado. Orden SDD: `spec:` → `test:` rojo → implementación mínima → `refactor:`.
> **ID:** BL-INT5 propuesto (continúa BL-INT1/2/3; independiente de [BL-INT4](especificacion-BL-INT4.md), que sigue en la PR 1507 y de la que esta historia **no depende**). Decide el PO.
> **Código verificado contra:** `origin/main` = `c907df27` (`git grep`/`git show` sobre ese SHA; las líneas de §2 son de ese commit).
> **Datos:** todos los nombres de este documento son **sintéticos**. De la biblioteca real solo se usan formas equivalentes, ordinales y cifras agregadas.

## 0. ¿Historia nueva o parte de otra?

**Historia nueva (BL-INT5).** BL-INT1–3 cambian *qué decide* el piloto; BL-INT4 cambia *qué observa* (caché, señales, instantánea).
Esta historia no cambia ninguna decisión: añade **una red** (datos + pruebas + informe) y se entrega **antes** de que ninguna
historia posterior modifique una regla del parser o del matcher. Si se mezclara con una historia de regla, el rojo del corpus y el
arreglo llegarían en la misma PR y no se podría demostrar que el corpus detecta el defecto *antes* de arreglarlo.
No toca `core/matcher.py`, `services/importer.py`, `utils/naming.py`, el esquema ni las migraciones.

## 1. Problema

El parser (`utils/naming.py::parse_comic_filename`) y el piloto (`core/interpretaciones.py`) tienen cobertura de **comportamientos
decididos** (BL-INT1–3 con bancos sintéticos generados) pero no de **nombres difíciles reales**. El PO ha reproducido con el parser
actual cinco familias de nombres mal leídos. Hoy no hay dónde fijarlos: cualquier historia que cambie una regla («proteger un número
dentro de un título») puede romper un caso legítimo sin que nada lo avise, y no hay forma de decir cuántos.

Tampoco hay un sitio donde decir «esto es un defecto conocido y se queda así hasta nuevo aviso»: un cambio accidental del parser puede
arreglar o empeorar un caso sin dejar rastro.

**Criterio del PO (medir antes de automatizar; el sistema informa, la persona decide):** primero el corpus con resultados esperados
y la medición de falsos positivos; después, y por separado, las reglas.

## 2. Estado actual del código (hechos verificados en `c907df27`)

- `parse_comic_filename(filename, carpeta=None, contexto=None) -> ParsedComicName` (`src/zascarr/utils/naming.py:640`). Campos que
  interesan: `series`, `issue_number`, `volume`, `year`, `issue_count` (el total de «1 de 4»), `subtitulo`, `series_alternativa`,
  `is_pack`, `confidence` (`:326`).
- `interpretar(nombre, carpeta, editoriales) -> list[Interpretacion]` y `evaluar(nombres, *, carpeta, decidir, publisher_de,
  editoriales) -> list[Veredicto]` (`core/interpretaciones.py:164`, `:305`). `evaluar` recibe `decidir` **inyectado**: no necesita matcher ni BD.
- `tests/_banco_interpretaciones.py` ya inyecta un catálogo sintético (`decidir_con`, `medir*`) con una lista cerrada `PALABRAS_FICTICIAS`.
- Ya existe un precedente de corpus versionado con huella: `docs/design/corpus-cobertura-v1.json` + `.sha256`, cargado por
  `tests/test_banco_cobertura.py` (`cargar_corpus`, `sha256_archivo`). Es de **cobertura de catálogo** (30 casos de edición española), no de parser.
- `pyproject.toml` no declara `xfail_strict`; el `strict=True` ha de ir explícito en cada marca.
- `pytest` no tiene dependencia de YAML (`pyproject.toml`, `dependencies`): el formato es **JSON** (stdlib).

### 2.1 Observación exploratoria (NO es un criterio ni una acreditación)

Ejecutado solo para dimensionar esta especificación, con formas sintéticas y sin guardar nada. Cada fila se **tiene que reproducir con una
prueba** (`test:` rojo) antes de considerarse hecho; si la prueba no la reproduce, la fila se descarta del corpus.

| Forma sintética | `parse_comic_filename` (serie · número · total) | `interpretar` (lecturas) |
|---|---|---|
| `Jamás Quendel 20 años.cbz` (número dentro del título, sin `#`) | «Jamás Quendel» · 20 · — | NUMERADO 20 |
| `Zorvak Quendel - 1957.cbz` (año suelto como parte del título) | «Zorvak Quendel» · 1957 · — | NUMERADO 1957 |
| `1988 03 - Zorvak Quendel 596.cbz` | «1988 03» · 596 · — | ILEGIBLE; alternativas 596 y 3 |
| `Zorvak Quendel - Hexel Dravia 1 de 4.cbz` | «Zorvak Quendel» · (vacío) · total 4 · subtítulo «Hexel Dravia» (el parseo **sí** ve total y subtítulo y pierde el número) | ILEGIBLE; alternativas 4 y 1 (el piloto pierde número y subtítulo) |
| `2002-15-XXX601xZorvak Quendel.cbz` | «XXX601xZorvak Quendel» · (vacío) | ILEGIBLE |
| `X-Men #38b.cbr` / `X-Men #38 b.cbr` | «X Men» · 38b / «X Men» · 38 | NUMERADO 38b / 38 |
| `07 Catwoman Vol 02.cbz` | «Catwoman» · 7 · volumen 2 | ILEGIBLE; alternativas 2 y 7 |
| `Serie 3 de 12.cbz` / `Serie 3 of 12.cbz` | «Serie» · (vacío) · total 12 / «Serie» · 3 · total 12 | ILEGIBLE en ambos; alternativas 12 y 3 |
| `Serie 5 [Traducción aficionados] [Grupo].cbz` / orden inverso | — | copia ESCANEO / TRADUCCION_AFICIONADOS |
| `#7`, `#007`, `(Digital)` añadido | número 7 en los tres | NUMERADO 7 en los tres |

Dos hallazgos a tener presentes al fijar el corpus (no se arreglan aquí):
(a) `3 de 12` y `3 of 12` **ya difieren** en la capa de parseo, así que la propiedad metamórfica M6 hoy falla;
(b) el orden de las etiquetas **hoy cambia** la clasificación de traducción, así que M3 hoy falla.
Ambos son «comportamiento actual conocido» (D4), no excepciones de la propiedad.

## 3. Contrato

### 3.1 Qué se entrega

1. **Datos:** `tests/corpus/parser-v1.json` (los casos) y `tests/corpus/vocabulario-v1.json` (la lista cerrada de palabras permitidas, §3.4).
   Van en `tests/`, no en `docs/`, porque son entrada de pruebas; la huella (`.sha256`) sigue el patrón de `corpus-cobertura-v1`.
2. **Pruebas:** `tests/test_corpus_parser.py` (esperados), `tests/test_corpus_metamorficas.py` (§3.6) y `tests/test_corpus_anonimizado.py` (§3.4).
3. **Ayudante de pruebas:** `tests/_corpus_parser.py` (carga, ejecución de las tres capas, contadores). Reutiliza `decidir_con`-style de
   `tests/_banco_interpretaciones.py` sin modificarlo (importa; no edita).
4. **Informe:** una función pura `medir_corpus(...)` que devuelve **solo contadores** (§3.7). Sin CLI nuevo, sin pantalla.
   Ningún fichero de `src/` cambia.

### 3.2 Estructura de un caso

```json
{
  "id": "C-017",
  "procedencia": "real-anonimizado",
  "familia": "numero-en-titulo",
  "tipo": "defecto",
  "nombre": "Jamás Quendel 20 años.cbz",
  "carpeta": "Zorvak Quendel (Panini)",
  "catalogo": {"series": [{"titulo": "Jamás Quendel", "editorial": "Panini Comics"}], "editoriales": ["Panini Comics"]},
  "correcto": {
    "parseo": {"titulo": "Jamás Quendel 20 años", "numero": null, "volumen": null, "anio": null, "total": null},
    "piloto": {"tipo": "sin_numero", "veredicto": "sin_numero"}
  },
  "actual_conocido": {
    "parseo": {"titulo": "Jamás Quendel", "numero": "20", "volumen": null, "anio": null, "total": null},
    "piloto": {"tipo": "numerado", "veredicto": "candidata"}
  },
  "nota": "Un número dentro del título se toma como entrega."
}
```

- **`procedencia`** (obligatoria, valores cerrados): `real-anonimizado` (forma equivalente de un nombre observado en la biblioteca real,
  con palabras sustituidas por ficticias **conservando la forma**: orden, separadores, número y longitud de cada trozo) o `sintetico`
  (inventado desde cero, p. ej. los de BL-INT1–3). Sin ella el caso no carga (C2).
- **`tipo`**: `defecto` (hay una diferencia entre `correcto` y `actual_conocido`), `correcto` (el comportamiento actual es el bueno;
  `actual_conocido` se omite) o `negativo` (nombre corriente que **no debe cambiar**, §3.5).
- **`correcto`**: lo que debe salir. Cada campo es **opcional**: un campo ausente significa «no afirmado», no «vacío». Un campo que el
  PO aún no ha dictaminado **no se inventa**: el caso queda `sin_acreditar` (D5) y solo fija `actual_conocido`.
- **`actual_conocido`**: lo que el código produce hoy. Solo existe en `defecto`.
- **Capas** (D5): `parseo` (`parse_comic_filename`: título, número, volumen, año, total = `issue_count`) y `piloto`
  (`interpretar(...)[0].tipo`, número leído, alternativas, y `evaluar(...)[0].veredicto` con el catálogo inyectado).
- **Catálogo mínimo**: series y editoriales sintéticas por caso; `decidir` inyectado devuelve `DIRECT` si el título de la mejor lectura
  está en el catálogo y `UNSORTED` si no (como `decidir_con`). El motor real (`decide()`) no interviene (D10).

### 3.3 Dos tipos de expectativa (D4)

| Expectativa | Qué prueba | Cómo se marca |
|---|---|---|
| **correcto** | El código produce `correcto` | Para `tipo=defecto`, la prueba lleva `pytest.mark.xfail(strict=True, reason="BL-INT5 <id>: <nota>")`: **falla (XPASS estricto) si el defecto se arregla sin querer o por una regla nueva** y obliga a pasar el caso a `tipo=correcto` en el mismo cambio |
| **actual conocido** | El código produce `actual_conocido` | Prueba normal (pasa hoy). **Falla si el comportamiento cambia** (para mejor o para peor): cualquier cambio de regla ha de actualizar el corpus a propósito |

Un caso `defecto` genera, pues, **dos** pruebas con el mismo `id`: una en rojo esperado y otra en verde fijadora. Así el corpus se
entrega en verde (la CI no se rompe) y a la vez el defecto queda en rojo documentado, sin tocar reglas.

### 3.4 Que no entren nombres reales (D3)

Prueba estática `test_corpus_sin_nombres_reales` sobre **todos** los textos del corpus (`nombre`, `carpeta`, `catalogo.*`, `nota`,
`correcto.*`, `actual_conocido.*`):

1. Se descompone cada texto en *palabras* (letras Unicode consecutivas, normalizadas con `_norm` de `core/interpretaciones.py`; las
   cifras y los signos no cuentan como palabra).
2. **Toda palabra** debe estar en `tests/corpus/vocabulario-v1.json`, lista cerrada de tres grupos: (a) las `PALABRAS_FICTICIAS` de
   `tests/_banco_interpretaciones.py` (importadas, no copiadas); (b) *palabras estructurales* del propio formato de nombres
   (`serie`, `vol`, `volumen`, `tomo`, `de`, `of`, `anos`, `digital`, `traduccion`, `aficionados`, `grupo`, `escaneo`, `panini`,
   `comics`, `raiz`, `editorial`, `original`, y las demás que el PO apruebe al revisar la lista); (c) un grupo corto y **nominal** de
   *títulos públicos de ejemplo* ya usados por el PO en el encargo (`x men`, `catwoman`): son series publicadas, no datos de su biblioteca.
3. Una palabra fuera de la lista **falla la prueba** con la palabra y el `id`, no con el texto completo. Añadir una palabra a la lista
   es un cambio revisable en la propia PR (visible en el diff de `vocabulario-v1.json`).
4. Ningún texto contiene separadores de ruta absoluta de la biblioteca real: la prueba rechaza `/`, `\`, y las raíces observadas
   por el PO (`media`, `wdelements`, `tebeos`, `datos`, `documentos`) como palabra, aunque estén en la lista.
5. Longitud: un `nombre` de más de 120 caracteres o un texto con más de 6 palabras fuera del grupo (b) se rechaza (señal de pegado literal).
6. `procedencia=real-anonimizado` exige además `id` ordinal (`C-nnn`) y **prohíbe** los campos libres con origen (`fuente`, `ruta`, `carpeta_real`):
   la prueba comprueba que el conjunto de claves del caso es exactamente el del esquema (C3).

**Límite honesto (Riesgos):** la prueba cierra la lista de palabras; no puede probar que una combinación de palabras inventadas no
reproduzca un nombre real por casualidad. Por eso la regla de fondo es humana: quien añade un caso real-anonimizado sustituye **todas** las
palabras con significado y la revisión de la PR mira el diff del vocabulario.

### 3.5 Casos negativos y medición de falsos positivos (D6)

Un **negativo** es un nombre corriente (`Serie #12.cbz`, `Serie 12 (2005).cbz`, `Zorvak Quendel Vol 2 #03.cbz`, `Zorvak Quendel 03.cbz`
en carpeta homogénea, pack `Serie 01-12`, anual, etc.) cuyo `correcto` coincide con el comportamiento actual, y que existe **para que una regla futura
no lo rompa**.

- **Proporción mínima (provisional, a medir):** por cada caso `defecto` debe haber **al menos 3 negativos** de su misma `familia`
  (nombres del mismo aspecto que **no** deben cambiar: p. ej. familia «número en título»: `Serie 20 #5`, `Serie #20`, `Serie 20 de 36`, `20.000 leguas 4`-forma sintética).
  Y el corpus inicial tiene como mínimo **40 casos**, ≥ 50 % negativos. Prueba `test_proporcion_de_negativos_por_familia`.
- **Cómo se cuenta un falso positivo de una regla futura:** se ejecuta el corpus con la regla nueva y se obtienen los contadores:
  - **`arreglados`**: `defecto` cuya prueba «correcto» pasa a XPASS (es lo que se busca).
  - **`regresiones`**: casos `correcto` o `negativo` cuya prueba «correcto» pasa a fallar. **Es el falso positivo de la regla**: protegió un número integrado
    en un título (p. ej.) y rompió un caso legítimo.
  - **`cambiados_sin_arreglar`**: `defecto` cuyo `actual_conocido` ya no coincide pero tampoco coincide `correcto` (cambió a otra cosa mala).
  - **`tasa_de_falso_positivo`** = `regresiones` / (`negativos` + `correcto`), con el **denominador a la vista**; se informa **por familia** y
    el total. No hay umbral automático de aceptación: lo decide la persona con el informe (D8).
- **Qué no es una regresión:** un caso `sin_acreditar` que cambia (no tiene `correcto`; cuenta como `cambiados_sin_arreglar` y se avisa).

### 3.6 Propiedades metamórficas (D7)

Banco que modifica un ejemplo de forma controlada y comprueba qué permanece. Se aplica a todos los casos que declaran la propiedad
(campo `metamorficas`), o a un subconjunto sintético por propiedad. **Entran** las que se pueden expresar hoy con el motor tal cual;
las demás se **listan como pendientes** (se anotan, no se inventan ni se programan).

| | Transformación | Debe permanecer | Estado en esta historia |
|---|---|---|---|
| M1 | `#7` → `#007` | misma entrega (serie y número) | **Entra** (hoy cumple, §2.1) |
| M2 | `.cbr` → `.cbz` (y `.pdf`, `.epub`) | misma identidad (serie, número, volumen) | **Entra** |
| M3 | Orden de las etiquetas `[Traducción aficionados] [Grupo]` ↔ `[Grupo] [Traducción aficionados]` | misma clasificación de copia | **Entra como defecto conocido** (hoy cambia: ESCANEO vs TRADUCCION_AFICIONADOS, §2.1(b)); xfail estricto |
| M4 | Añadir `(Digital)` | misma identidad | **Entra** (hoy cumple en el caso medido) |
| M5 | Añadir `Vol. 2` | restringe a ediciones compatibles | **Pendiente**: exige el `decide()` real y un catálogo con ediciones (BL-MATCH1/ADR 0020); no se puede expresar con `decidir` inyectado |
| M6 | `3 de 12` → `3 of 12` | misma entrega y total | **Entra como defecto conocido** (hoy difieren en parseo, §2.1(a)); xfail estricto |
| M7 | Orden de procesamiento de los nombres de una carpeta | mismos veredictos por archivo | **Entra** (propiedad de `evaluar`; permutaciones con semilla fija) |
| M8 | Añadir carpeta superior con editorial | aplica BL-INT3 (`EDICION_POR_CONFIRMAR` si no corrobora) | **Entra** (comportamiento ya especificado y fusionado) |
| M9 | Añadir una copia traducida | preserva la decisión del original | **Pendiente**: es evaluación conjunta de interpretaciones (fuera de alcance, §6) |

Cada propiedad es una función pura `(nombre, carpeta) -> (nombre', carpeta')` más un comparador por capa; vive en `tests/_corpus_parser.py`.
M7 y M8 usan generadores sintéticos con semilla fija (como `generar_banco*`), no casos del JSON.

### 3.7 Métricas para informar, no para automatizar (D8)

`medir_corpus` devuelve contadores; **no** hay pasa/no-pasa por métrica ni nadie actúa sobre ellas automáticamente. Cuáles se pueden calcular **ya**:

| Métrica | ¿Con el corpus de esta historia? | Cómo |
|---|---|---|
| Precisión de número | **Sí** | casos con `correcto.parseo.numero` afirmado: aciertos / afirmados, por familia |
| Precisión de edición (editorial reconocida) | **Sí** | casos con `correcto.piloto.veredicto` de edición, contra `EDICION_*` |
| Cobertura de interpretaciones | **Sí, parcial** | fracción de casos cuyo `correcto` está entre las ≤ 3 lecturas de `interpretar` (no solo la primera) |
| Retenciones injustificadas | **Sí** | casos vinculables (`vinculable=true` en el caso) que salen con un veredicto de retención; mismo contador que BL-INT3 §1 |
| Motivos incorrectos | **Sí** | casos retenidos con motivo distinto del `correcto` (p. ej. `EDICION_SIN_SERIE_PROPIA` donde correspondía `EDICION_POR_CONFIRMAR`); contador aparte de las retenciones |
| Coste | **No (historia posterior)** | tiempo/memoria por archivo exige instrumentación y la Pi como patrón; BL-INT4 mide cobertura por archivo, no coste del parser |
| Abstención justificada por señales del importador | **No (historia posterior)** | depende de BL-INT4 (señales, motivos de abstención) |
| Tasa sobre la biblioteca real | **No** | el corpus es una *muestra dirigida* a nombres difíciles, no representativa: se informan cifras, **nunca una tasa de población** |

Todas las cifras llevan el denominador y la procedencia por separado (`real-anonimizado` / `sintetico`): un contador no mezcla ambos.

### 3.8 Alimentar el corpus desde la Pi sin llevar nombres reales (D9)

Procedimiento **de solo lectura**, sin automatismo, y **esta especificación no autoriza ninguna tanda** (la autorización es del operador, por tanda, como siempre):

1. El operador confirma cada tanda por separado (alcance: una carpeta o una familia, no la biblioteca).
2. Un volcado **local y efímero** (no versionado, fuera del repo) lista los nombres de la carpeta; ninguno entra en el repo, en un commit, en un log, en un issue ni en el hilo de la PR.
3. La persona elige **ordinales** (cuáles son difíciles) y redacta a mano la forma equivalente: cada palabra con significado se sustituye por una de
   `PALABRAS_FICTICIAS` conservando separadores, cifras y orden. Se anota `procedencia=real-anonimizado` y el **ordinal de la tanda** (`C-nnn`), nunca el origen.
4. Se ejecuta el parser sobre la forma equivalente y se comprueba que reproduce **el mismo síntoma** que el original (misma serie mal leída, mismo número) antes de aceptarla: una forma que no reproduce se descarta.
5. Pasa la prueba estática (§3.4) y la revisión humana del diff.

## 4. Lo que ve el coleccionista

Nada. Es infraestructura de pruebas y un informe de contadores para el desarrollador y el PO. No cambia ninguna pantalla, texto de interfaz, mensaje ni salida de
`zascarr-interpretar`. Por tanto no se aplica el presupuesto de texto (CLAUDE.md §6).

## 5. Corpus inicial (formas sintéticas, a confirmar caso a caso por el PO)

Las filas son **propuestas de forma**; el `correcto` de cada una lo fija el PO (D5), y donde falta se marca `sin_acreditar` (no se inventa).

| ID | Procedencia | Forma | `actual_conocido` (§2.1, a reproducir con prueba) | `correcto` |
|---|---|---|---|---|
| C-001 | real-anonimizado | `Jamás Quendel 20 años.cbz` | número 20 | título completo, sin entrega (**a acreditar**) |
| C-002 | real-anonimizado | `Zorvak Quendel - 1957.cbz` | número 1957 | título con el año, sin entrega (**a acreditar**) |
| C-003 | real-anonimizado | `1988 03 - Zorvak Quendel 596.cbz` | serie «1988 03» | serie «Zorvak Quendel» (**número a acreditar**) |
| C-004 | real-anonimizado | `Zorvak Quendel - Hexel Dravia 1 de 4.cbz` | parseo: sin número (total 4 y subtítulo sí); piloto: ILEGIBLE sin subtítulo | número 1, total 4, subtítulo «Hexel Dravia» (**a acreditar**; el defecto está en el número y en que el piloto descarta el subtítulo) |
| C-005 | real-anonimizado | `2002-15-XXX601xZorvak Quendel.cbz` | serie «XXX601xZorvak Quendel», sin número | **sin acreditar** (qué es el 601 lo decide el PO) |
| C-006 | sintetico | `X-Men #38b.cbr` | 38b | 38b (correcto) |
| C-007 | sintetico | `X-Men #38 b.cbr` | 38 | **a acreditar** (¿`b` es parte del número?; historia futura) |
| C-008 | sintetico | `07 Catwoman Vol 02.cbz` | ILEGIBLE, alternativas 2 y 7 | ILEGIBLE (correcto: no se adivina) |
| C-009 | sintetico | `Serie 3 de 12.cbz` | ILEGIBLE, alternativas 12 y 3 | **a acreditar** (M6) |
| C-010 | sintetico | `Serie 5 [Traducción aficionados] [Grupo].cbz` | ESCANEO | TRADUCCION_AFICIONADOS (M3) |
| C-011 | sintetico | `Serie 5 [Grupo] [Traducción aficionados].cbz` | TRADUCCION_AFICIONADOS | igual (correcto) |
| C-012… | negativos | ≥ 3 por familia (§3.5) | = correcto | = actual |

Los casos `X-Men` y `Catwoman` son nombres ya dados por el PO como confirmados sobre `c907df27`; se tratan como sintéticos de títulos públicos (D3).

## 6. Fuera de alcance (candidatas de historias posteriores)

No se diseñan aquí. Cada una necesita su propia especificación porque:

- **Nuevas reglas del parser** (proteger números en título, años sueltos, prefijos año+posición, «N de M», nombres pegados): cambian decisiones y exigen su propia medición contra este corpus; mezclarlas aquí rompería el orden «red primero».
- **Evaluación conjunta de interpretaciones** (M9: una copia traducida que hereda la decisión del original): necesita un modelo de grupo de archivos que el piloto no tiene (`evaluar` decide por archivo con un paso de grupo mínimo).
- **Evidencia interna del archivo** (ComicInfo, carpetas internas, imágenes): exige abrir archivos, hoy prohibido en el piloto (BL-INT1 C15).
- **Identidad por SHA-256** (contradicciones de numeración entre archivos idénticos): no está verificado qué hash guarda hoy el catálogo; verificarlo es previo a diseñar nada.
- **Paquetes anidados dentro de RAR**: toca seguridad (ADR 0015/0028/0029) y necesita dictamen de SecOps.
- **Clasificación automática de historias complementarias `b`** (`#38b`): decidir si una `b` es otra publicación o parte del número es una decisión de producto, no de parser.
- **IA**: ADR 0031/0032; cualquier uso de IA propone, no decide, y espera su propio dictamen.
- Reglas M5 (restricción por `Vol.`): necesita el `decide()` real y un catálogo con ediciones; se evalúa tras BL-MATCH1 sobre este corpus.
- No se toca `core/matcher.py`, `services/importer.py`, `utils/naming.py`, el esquema ni las migraciones.

## 7. Pruebas (una por criterio, todas puras: sin BD, sin red, sin abrir ficheros de la biblioteca)

| | Criterio | Prueba |
|---|---|---|
| C1 | El corpus carga, su huella coincide y cada `id` es único y ordinal `C-nnn` | `test_corpus_carga_con_huella_e_ids_unicos` |
| C2 | Sin `procedencia` válida (`real-anonimizado`/`sintetico`) el caso no carga | `test_caso_sin_procedencia_valida_se_rechaza` |
| C3 | Las claves de cada caso son exactamente las del esquema (sin `fuente`/`ruta`) | `test_caso_con_claves_fuera_del_esquema_se_rechaza` |
| C4 | Toda palabra de todo texto está en el vocabulario cerrado; la prueba nombra `id` y palabra, no el texto | `test_corpus_sin_nombres_reales` |
| C5 | La prueba estática **detecta** una palabra inventada fuera de lista y una ruta (autoprueba con un caso sucio en memoria) | `test_la_prueba_estatica_detecta_nombre_real_y_ruta` |
| C6 | Los casos `correcto` y `negativo` producen exactamente `correcto` en parseo y piloto | `test_casos_correctos_producen_lo_esperado` |
| C7 | Cada `defecto` produce `actual_conocido` (fijadora, verde) | `test_defectos_fijan_el_comportamiento_actual` |
| C8 | Cada `defecto` lleva su prueba «correcto» con `xfail(strict=True)`: si pasa, falla por XPASS | `test_defectos_documentan_el_correcto_con_xfail_estricto` |
| C9 | Un `defecto` sin `actual_conocido`, o un caso `correcto` con `actual_conocido`, se rechaza | `test_tipo_de_caso_exige_sus_campos` |
| C10 | Un campo ausente de `correcto` no se afirma; `sin_acreditar` solo fija `actual_conocido` | `test_campo_ausente_no_se_afirma_y_sin_acreditar_solo_fija_actual` |
| C11 | Por cada `defecto` ≥ 3 negativos de su familia; corpus ≥ 40 casos y ≥ 50 % negativos | `test_proporcion_de_negativos_por_familia` |
| C12 | Con una «regla» simulada que protege el número del título y rompe un negativo, el informe cuenta 1 regresión y muestra el denominador | `test_informe_cuenta_regresion_de_una_regla_simulada_con_denominador` |
| C13 | Con una regla simulada que arregla un defecto, cuenta 1 arreglado y 0 regresiones | `test_informe_cuenta_defecto_arreglado` |
| C14 | `cambiados_sin_arreglar` y `sin_acreditar` se cuentan aparte | `test_informe_separa_cambiados_sin_arreglar` |
| C15 | Las métricas «ya calculables» (§3.7) se informan por familia y por procedencia sin mezclarlas | `test_medir_corpus_separa_procedencias_y_familias` |
| C16 | El informe contiene solo contadores: ni nombres, ni carpetas, ni ids de serie | `test_informe_del_corpus_sin_nombres_ni_rutas` |
| C17 | M1: `#7`→`#007` misma entrega | `test_metamorfica_ceros_a_la_izquierda` |
| C18 | M2: cambiar la extensión mantiene la identidad | `test_metamorfica_extension` |
| C19 | M3: orden de etiquetas; hoy es defecto conocido (xfail estricto) | `test_metamorfica_orden_de_etiquetas_defecto_conocido` |
| C20 | M4: añadir `(Digital)` mantiene la identidad | `test_metamorfica_digital` |
| C21 | M6: `de`→`of`; hoy defecto conocido (xfail estricto) | `test_metamorfica_de_of_defecto_conocido` |
| C22 | M7: permutar el orden de los nombres de una carpeta no cambia el veredicto de cada archivo (semilla fija) | `test_metamorfica_orden_de_procesamiento` |
| C23 | M8: carpeta superior con editorial sin corroborar → `EDICION_POR_CONFIRMAR` (BL-INT3) | `test_metamorfica_carpeta_superior_con_editorial` |
| C24 | M5 y M9 figuran como pendientes en el ayudante, no se ejecutan ni se inventan | `test_metamorficas_pendientes_estan_declaradas_y_sin_ejecutar` |
| C25 | El corpus no importa `matcher`, `importer` ni abre ficheros/BD; no modifica `src/` | `test_corpus_no_depende_de_matcher_ni_de_bd` |
| C26 | Ningún fichero de `src/`, `alembic/` ni `tests/_banco_interpretaciones.py` cambia en la PR | revisión del diff en la PR (se acredita en la descripción; sin prueba automática) |

## 8. Riesgos

- **Falsa seguridad del corpus.** Es una muestra dirigida; que no haya regresiones en él no prueba que no las haya en la biblioteca. Por eso solo se informan cifras con denominador, nunca una tasa de población (§3.7).
- **Anonimización que delata.** Una forma equivalente puede ser reconocible por su estructura. La prueba cierra las palabras; la revisión humana cierra el resto (§3.4, «Límite honesto»). Si hay duda, se usa `sintetico`.
- **Equivalente que no reproduce el síntoma.** Mitigado por §3.8.4 (se descarta si no reproduce).
- **Rigidez.** Un `actual_conocido` fijado por prueba hace que cualquier mejora obligue a editar el corpus. Es deliberado (la regla se mueve a propósito), pero encarece los cambios; el coste es una línea JSON por caso.
- **`xfail` estricto y CI.** Un XPASS rompe la CI, que es la señal buscada. Si el parser cambia por una dependencia o un refactor ajeno, la CI avisa; se resuelve actualizando el caso en la misma PR.
- **Corpus que crece sin curar.** Sin tope, el vocabulario se infla. D3 obliga a revisar cada palabra nueva; se propone un tope de 120 casos para v1 (dato a ajustar).
- **Dependencia de BL-INT4.** Ninguna: esta historia usa `interpretar`/`evaluar` de `main` y no lee señales del importador. Cuando BL-INT4 se fusione, sus motivos de abstención se añadirán como columna nueva del corpus (historia posterior), no se reescribe el esquema.

## 9. Cómo se medirá (cuando esté implementada)

1. Corpus inicial (§5) en verde con todos los `defecto` en xfail estricto y su fijadora: informe con contadores por familia y procedencia.
2. Una «regla simulada» (C12/C13) demuestra que el informe distingue arreglados de regresiones **sin tocar el parser real**.
3. Ninguna tanda de la Pi se lanza por esta especificación (§3.8).

## 10. Cómo se trabaja: SDD + TDD

1. **`spec:`** este documento, aprobado por el PO decisión a decisión (§11). Ningún `acreditado` se da por bueno hasta que el PO fije el `correcto` de cada caso.
2. **`test:`** esquema, vocabulario, prueba estática y los casos con sus fijadoras; el rojo esperado son los `xfail` estrictos y las pruebas del informe (la función `medir_corpus` aún no existe). Se acredita el rojo en la PR.
3. **Implementación mínima:** `tests/_corpus_parser.py` hasta el verde. Sin tocar `src/`.
4. **`refactor:`** con todo en verde.
Cada criterio se traza a su prueba (§7). Si el corpus y esta especificación divergen, se cambia primero la especificación.

## 11. Decisiones del PO

| | Decisión | Propuesta |
|---|---|---|
| D1 | ¿Historia nueva (BL-INT5) o parte de BL-INT4 / de una historia de regla? | **Nueva, independiente de BL-INT4** (§0): la red debe existir antes que cualquier regla |
| D2 | Formato y sitio | JSON en `tests/corpus/` con huella SHA-256; sin YAML ni dependencias nuevas |
| D3 | Cómo se garantiza que no hay nombres reales | Vocabulario cerrado (`PALABRAS_FICTICIAS` + estructurales + dos títulos públicos nominales `x men`, `catwoman`) y prueba estática con el criterio de §3.4; revisión humana del diff del vocabulario. ¿Se aceptan los dos títulos públicos o se sustituyen por ficticios? |
| D4 | Dos expectativas: `correcto` (xfail estricto) y `actual_conocido` (fijadora) | Sí (§3.3): el corpus entra en verde y el defecto queda documentado |
| D5 | Capas esperadas y casos sin dictamen | Parseo (título, número, volumen, año, total) + piloto (tipo, lecturas, veredicto); un campo sin dictamen **no se inventa** (`sin_acreditar`): solo fija lo actual. ¿Quién acredita el `correcto` de C-001…C-005, C-007 y C-009? |
| D6 | Falsos positivos | Contadores `arreglados`/`regresiones`/`cambiados_sin_arreglar` con denominador; ≥ 3 negativos por defecto y ≥ 40 casos con ≥ 50 % negativos (provisional, a medir); sin umbral automático |
| D7 | Metamórficas | Entran M1, M2, M3\*, M4, M6\*, M7, M8 (\*como defecto conocido); pendientes M5 (necesita `decide()` real) y M9 (evaluación conjunta) |
| D8 | Métricas | Informar, no automatizar; calculables ya: precisión de número y de edición, cobertura (≤ 3 lecturas), retenciones injustificadas, motivos incorrectos; posteriores: coste, señales del importador; nunca tasa de población |
| D9 | Alimentación desde la Pi | Procedimiento de §3.8 (solo lectura, ordinales, equivalente sustituido a mano y reproducido); la spec no autoriza ninguna tanda |
| D10 | Relación con el motor | `interpretar`/`evaluar` con catálogo sintético inyectado, sin Postgres, sin tocar `matcher`/`importer`/`naming`/esquema |
| D11 | Tope de v1 | 120 casos (provisional) |
