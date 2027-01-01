# Especificación BL-INT5 — Corpus de regresión del parser y del piloto, antes de tocar ninguna regla

> **Estado:** APROBADA por el PO (D1–D4, D7, D9–D11 tal cual; D5, D6 y D8 con las precisiones de §3). Orden SDD: `spec:` → `test:` rojo → implementación mínima → `refactor:`.
> **ID:** BL-INT5 propuesto (continúa BL-INT1/2/3; independiente de [BL-INT4](especificacion-BL-INT4.md), que sigue en la PR 1507 y de la que esta historia **no depende**). Numeración de trabajo de las historias posteriores, **provisional**: §6.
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

1. **Datos:** `tests/corpus/parser-v1.json` (los casos), `tests/corpus/parser-v1.sha256` (su huella) y `tests/corpus/vocabulario-v1.json`
   (lista cerrada de palabras permitidas y textos de las notas, §3.4). Van en `tests/`, no en `docs/`, porque son entrada de pruebas.
2. **Pruebas:** `tests/test_corpus_parser.py` (esquema, esperados, proporción), `tests/test_corpus_anonimizado.py` (§3.4),
   `tests/test_corpus_informe.py` (§3.5 y §3.7) y `tests/test_corpus_metamorficas.py` (§3.6).
3. **Ayudante de pruebas:** `tests/_corpus_parser.py` (carga y validación, ejecución de las capas, comparación, marca `xfail`,
   informe, transformaciones). **No importa** `core/matcher`, `services/importer`, `sqlalchemy` ni `zascarr.db`: el resultado de
   `decidir` es un objeto mínimo con `series_id`, `issue_id` y `status` (como el que usa `evaluar`). No edita `tests/_banco_interpretaciones.py`:
   solo importa de él `PALABRAS_FICTICIAS`.
4. **Informe:** una función pura `medir_corpus(...)` que devuelve **solo contadores con numerador y denominador** (§3.7). Sin CLI, sin pantalla.
   Ningún fichero de `src/` cambia.

### 3.2 Estructura de un caso

```json
{
  "id": "C-001",
  "procedencia": "real-anonimizado",
  "familia": "numero-en-titulo",
  "tipo": "defecto",
  "nombre": "Jamás Quendel 20 años.cbz",
  "carpeta": "Zorvak Quendel",
  "catalogo": {"series": [{"titulo": "Jamás Quendel", "editorial": "Editorial Original"}],
               "editoriales": ["Panini Comics", "Editorial Original"]},
  "vinculable": null,
  "correcto": {"parseo": {"titulo": "Jamás Quendel 20 años", "numero": null}},
  "actual_conocido": {"parseo": {"titulo": "Jamás Quendel", "numero": "20", "...": "..."},
                      "piloto": {"tipo": "numerado", "numero": "20", "...": "..."}},
  "nota": "numero-en-titulo"
}
```

- **Claves permitidas.** Obligatorias: `id`, `procedencia`, `familia`, `tipo`, `nombre`, `nota`. Opcionales: `carpeta`, `catalogo`, `vinculable`,
  `correcto`, `actual_conocido`. Cualquier otra clave (`fuente`, `ruta`, `carpeta_real`…) invalida el caso (C3).
- **`procedencia`** (cerrada): `real-anonimizado` (forma equivalente de un nombre observado, con las palabras sustituidas por ficticias
  **conservando la forma**: orden, separadores, cifras y longitud de cada trozo) o `sintetico` (inventado, p. ej. los de BL-INT1–3).
- **`nota`** es una **clave** de la tabla `notas` de `vocabulario-v1.json` (texto revisable en el diff del vocabulario), no texto libre del caso.
- **`vinculable`**: `true` (el archivo, con su catálogo, se podría organizar solo), `false` (debe retenerse) o `null` (sin dictamen). Alimenta
  las métricas de retención (§3.7).
- **Catálogo** mínimo sintético por caso: series (`titulo`, `editorial`) y `editoriales`. `decidir` inyectado devuelve «directo» si el título de la mejor
  lectura es una serie del catálogo y «sin clasificar» si no. `decide()` real no interviene (D10).

**Capas y campos comprobables** (`correcto` y `actual_conocido` usan los mismos):

| Capa | Campos | De dónde salen |
|---|---|---|
| `parseo` | `titulo`, `subtitulo`, `numero`, `volumen`, `anio`, `total` | `parse_comic_filename(nombre, carpeta)`: `series`, `subtitulo`, `issue_number`, `volume`, `year`, `issue_count` (`''` → `null`) |
| `piloto` | `tipo`, `numero`, `alternativas`, `copia`, `veredicto` | `interpretar(...)[0].tipo/numero/copia`, números de las ≤ 3 lecturas conservadas, `evaluar(...)[0].veredicto` |

Además de la igualdad, `correcto` admite tres operadores sobre un campo `X`: `X_incluye` (lista que **debe** estar en las alternativas),
`X_excluye` (valores que el campo **no** puede tomar o que **no** pueden estar entre las alternativas) y, por tanto, expectativas sobre el
**razonamiento intermedio** y no solo sobre el veredicto (C-008).

**Semántica de ausencia.** Un campo ausente significa «no se afirma». `{"titulo": "X"}` afirma solo el título; `{"titulo": "X", "numero": null}` afirma
también que **no hay número identificable**. Solo se comprueban los campos presentes.

### 3.3 Cuatro estados explícitos y dos tipos de expectativa (D4, D5)

| `tipo` | `correcto` | `actual_conocido` | Qué comprueba |
|---|---|---|---|
| `correcto` | obligatorio | prescindible (no se escribe) | El código produce `correcto`. Prueba normal |
| `negativo` | obligatorio | prescindible | Igual; existe para que una regla futura no lo rompa (§3.5) |
| `defecto` | obligatorio **al menos en un campo acreditado** | obligatorio | `correcto` con `xfail` estricto + `actual_conocido` fijador |
| `sin_acreditar` | **ausente** | obligatorio | Solo el fijador; ningún `correcto` se inventa |

Un caso con campos acreditados y otros pendientes es `defecto`: solo se comprueban los acreditados (los campos ausentes no se afirman).
Un `correcto` o `negativo` con `actual_conocido`, un `defecto` sin él y un `sin_acreditar` con `correcto` **se rechazan** al cargar (C9).

**Marca `xfail`.** Cada `defecto` genera una prueba «correcto» con
`@pytest.mark.xfail(strict=True, raises=AssertionError, reason="BL-INT5 <id>: <nota>")`. Con `raises=AssertionError`, una excepción inesperada
del parser **no** se cuenta como defecto conocido: rompe la prueba. Cada `defecto` genera además una prueba fijadora (verde hoy).

**Ciclo cuando una historia posterior corrige un defecto:**
1. La prueba «correcto» pasa de `xfail` a XPASS; con `strict=True` **la CI falla**: es la señal de que hay que actualizar el corpus.
2. La prueba fijadora del comportamiento anterior también falla.
3. **La misma PR** pasa el caso de `defecto` a `correcto` (o a `negativo`), borra su `actual_conocido` y actualiza la huella.
4. La prueba «correcto» queda como regresión permanente.

Un `xfail` esperado es parte del **verde** del corpus; no cuenta como rojo (§10).

### 3.4 Que no entren nombres reales (D3)

Prueba estática `test_corpus_sin_nombres_reales` sobre `nombre`, `carpeta`, los textos de `catalogo` y los valores de texto de `correcto`/`actual_conocido`:

1. Cada texto se normaliza con `_norm` (`core/interpretaciones.py`) y se descompone en *palabras* (letras consecutivas; las cifras no cuentan como palabra).
2. **Toda palabra** debe estar en `vocabulario-v1.json`: (a) las `PALABRAS_FICTICIAS` de `tests/_banco_interpretaciones.py` (importadas, no copiadas);
   (b) palabras *estructurales* del formato de nombres (`serie`, `vol`, `de`, `of`, `anos`, `digital`, `traduccion`, `aficionados`, `grupo`, `otro`,
   `escaneo`, `panini`, `comics`, `raiz`, `editorial`, `original`, `jamas`, `xxx`…); (c) **dos títulos públicos nominales**, `x men` y `catwoman`
   (**autorizados expresamente por el PO** como títulos públicos de ejemplos sintéticos; se eliminan como frase antes de tokenizar). Una `x` inicial pegada
   a una palabra válida (`xZorvak`, la «x» de «601xNombre») se acepta como separador; cualquier otra palabra fuera de lista **falla** la prueba.
3. El fallo nombra el `id` y la palabra, **no** el texto completo. Añadir una palabra a la lista es un cambio visible en el diff de `vocabulario-v1.json`.
4. Se rechazan `/` y `\` en `nombre` y las raíces observadas por el PO como palabra (`media`, `wdelements`, `tebeos`, `datos`, `documentos`), aunque estén en la lista.
   `carpeta` admite `/` como separador de niveles, pero ninguna raíz absoluta (no puede empezar por `/`).
5. Un `nombre` de más de 120 caracteres o con más de 6 palabras fuera del grupo (b) se rechaza (señal de pegado literal).
6. Las claves del caso son exactamente las del esquema (§3.2): sin `fuente`, `ruta` ni origen.
7. `procedencia` y `id` ordinal (`C-nnn`) son obligatorios; el ordinal no identifica el origen.

**Límite honesto (Riesgos):** la prueba cierra la lista de palabras; no puede probar que una combinación de palabras ficticias no reproduzca un nombre real por casualidad.
La regla de fondo es humana: quien añade un caso `real-anonimizado` sustituye **todas** las palabras con significado y la revisión de la PR mira el diff del vocabulario.

### 3.5 Casos negativos y tasa de regresión (D6)

Un **negativo** es un nombre corriente (`Zorvak Quendel #20.cbz`, `Zorvak Quendel #03 (1957).cbz`, `Catwoman Vol 02 #07.cbz`…) cuyo `correcto` coincide con el
comportamiento actual y que existe **para que una regla futura no lo rompa**.

- **Proporción mínima (provisional):** ≥ 3 negativos **de la misma familia** por cada familia con algún `defecto`; corpus de **≥ 40 casos** con **≥ 50 % negativos**.
  Prueba `test_proporcion_de_negativos_por_familia`.
- **Terminología.** «Falso positivo» se reserva para cuando el sistema **afirma algo incorrecto** (p. ej. proponer un número donde no lo hay, §3.7). Que una regla
  futura empeore un caso protegido —incluido **perder una identificación que antes era correcta**— es una **regresión**, no un falso positivo.
- **Contadores del informe de cambios** (`informe_de_cambios`, §3.7):
  - `arreglados`: `defecto` cuya prueba «correcto» pasa a cumplirse (XPASS).
  - `regresiones`: casos `correcto`/`negativo` (**protegidos**) que dejan de cumplir su `correcto`.
  - `cambiados_sin_arreglar`: `defecto` que ya no coincide con `actual_conocido` pero tampoco cumple `correcto`.
  - `sin_acreditar_cambiados`: `sin_acreditar` cuyo comportamiento observado cambió (se avisa; no cuenta como regresión).
  - **`tasa_de_regresion`** = `regresiones` / `protegidos`, con numerador y denominador a la vista; por familia y global. Es una tasa **sobre casos protegidos**,
    no una tasa de población ni de error del parser.
- No hay umbral automático de aceptación: lo decide la persona con el informe.

### 3.6 Propiedades metamórficas (D7, aprobada)

Se modifica un ejemplo de forma controlada y se comprueba qué permanece estable. Entran las que el motor actual puede expresar; las demás se **declaran pendientes**
(no se inventan ni se programan).

| | Transformación | Debe permanecer | Estado |
|---|---|---|---|
| M1 | `#7` → `#007` | misma entrega (serie y número) | **Entra** (hoy cumple) |
| M2 | `.cbr` → `.cbz` (y `.pdf`, `.epub`) | misma identidad (serie, número, volumen) | **Entra** |
| M3 | Orden de `[Traducción aficionados] [Grupo]` ↔ `[Grupo] [Traducción aficionados]` | misma clasificación de copia | **Entra como defecto conocido** (`xfail` estricto; hoy cambia) |
| M4 | Añadir `(Digital)` | misma identidad | **Entra** |
| M5 | Añadir `Vol. 2` | restringe a ediciones compatibles | **Pendiente**: exige el `decide()` real y ediciones (BL-INT9) |
| M6 | `3 de 12` → `3 of 12` | misma entrega y total | **Entra como defecto conocido** (`xfail` estricto; hoy difieren en parseo) |
| M7 | Orden de procesamiento de los nombres de una carpeta | mismos veredictos por archivo | **Entra** (permutaciones con semilla fija) |
| M8 | Añadir carpeta superior con editorial | aplica BL-INT3 | **Entra** |
| M9 | Añadir una copia traducida | preserva la decisión del original | **Pendiente**: evaluación conjunta (BL-INT8) |

Cada propiedad es una función pura `(nombre, carpeta) → (nombre', carpeta')` más un comparador por capa, en `tests/_corpus_parser.py`. Las bases de M1–M6 son
nombres sintéticos propios del ayudante; M7 y M8 usan generadores con semilla fija (como `generar_banco*`).

### 3.7 Métricas para informar, no para automatizar (D6, D8)

`medir_corpus` devuelve, para cada métrica, `{"numerador": n, "denominador": d, "valor": n/d}`; con `d == 0`, `valor` es `null` y la métrica se marca
**«sin casos evaluables»** (nunca 0 ni 1). Se informan globalmente, **por procedencia** (`real-anonimizado`/`sintetico`, sin mezclarlas) y **por familia**.
Ninguna métrica decide nada ni tiene umbral automático.

| Métrica | Numerador | Denominador |
|---|---|---|
| Exactitud del número | extracciones de `parseo.numero` correctas | casos con `numero` acreditado en `correcto.parseo` (incluido `null`) |
| Precisión del número | números propuestos correctos | números propuestos (no `null`) en casos con `numero` acreditado |
| Cobertura del número | casos con número propuesto | casos que deberían tener número (acreditado y no `null`) |
| Tasa de falsos positivos del número | números propuestos donde no debía haber | casos acreditados **sin** número (`numero: null`) |
| Cobertura de interpretaciones | casos con el número correcto entre las ≤ 3 lecturas conservadas | casos con `piloto.numero` acreditado |
| Tasa de regresión | protegidos (`correcto`/`negativo`) que empeoran | protegidos |
| Exactitud del veredicto editorial | veredictos correctos | casos de familia `editorial` con `piloto.veredicto` acreditado |
| Retenciones injustificadas | vinculables (`vinculable=true`) que salen retenidos | casos con `vinculable=true` |
| Motivos incorrectos | retenciones con explicación distinta de la acreditada | casos retenidos (`vinculable=false`) con `piloto.veredicto` acreditado |

**Qué NO se mide aún (historias posteriores):** coste por archivo (exige instrumentación y la Pi como patrón); abstención justificada por señales del importador
(depende de BL-INT4); cualquier tasa sobre la biblioteca real (el corpus es una muestra dirigida, nunca representativa).

**Aviso expreso.** Con el catálogo simulado de D10 **todavía no se mide la precisión bibliográfica de `SeriesMatcher.decide()`**: el corpus mide el parser,
las lecturas del piloto y los veredictos con un `decidir` de juguete. Un buen resultado aquí no dice nada sobre el matcher real.

### 3.8 Alimentar el corpus desde la Pi sin llevar nombres reales (D9, aprobada)

Procedimiento **de solo lectura**, sin automatismo. **Esta especificación no autoriza ninguna tanda**: la autorización es del operador, por tanda.

1. El operador confirma cada tanda por separado (una carpeta o una familia, no la biblioteca).
2. Un volcado **local y efímero**, fuera del repo, lista los nombres; ninguno entra en el repo, un commit, un log, un issue ni el hilo de la PR.
3. La persona elige **ordinales** de los difíciles y redacta a mano la forma equivalente, sustituyendo cada palabra con significado por una de `PALABRAS_FICTICIAS`
   y conservando separadores, cifras y orden. Se anota `procedencia=real-anonimizado` y un `id` `C-nnn`; nunca el origen.
4. Se ejecuta el parser sobre la forma equivalente y se comprueba que reproduce **el mismo síntoma**; si no, se descarta.
5. Pasa la prueba estática (§3.4) y la revisión humana del diff.

## 4. Lo que ve el coleccionista

Nada. Es infraestructura de pruebas y un informe de contadores para el desarrollador y el PO. No cambia ninguna pantalla, texto de interfaz ni salida de
`zascarr-interpretar`; no se aplica el presupuesto de texto (CLAUDE.md §6).

## 5. Corpus inicial (dictamen del PO)

Los once casos fijan este `correcto`; donde falta evidencia **se mantiene la incertidumbre** (campo ausente o `sin_acreditar`), no se inventa. «Actual» es lo observado
sobre `c907df27` (§2.1) y se fija por prueba.

| ID | Procedencia | Tipo | Forma | `correcto` (acreditado) | Actual |
|---|---|---|---|---|---|
| C-001 | real-anonimizado | defecto | `Jamás Quendel 20 años.cbz` | título «Jamás Quendel 20 años», número `null` | título «Jamás Quendel», número 20 |
| C-002 | real-anonimizado | defecto (parcial) | `Zorvak Quendel - 1957.cbz` | 1957 **no** se convierte automáticamente en número de entrega (`numero: null`); si es parte del título o año bibliográfico queda pendiente | número 1957 |
| C-003 | real-anonimizado | defecto (parcial) | `1988 03 - Zorvak Quendel 596.cbz` | título «Zorvak Quendel»; 596 candidato a número entre las alternativas. No se acredita su función definitiva ni el significado de «1988 03» | título «1988 03» |
| C-004 | real-anonimizado | defecto | `Zorvak Quendel - Hexel Dravia 1 de 4.cbz` | título «Zorvak Quendel», subtítulo «Hexel Dravia», número 1, total 4 | parseo: sin número (total 4 y subtítulo sí); piloto: ILEGIBLE, alternativas 4 y 1 |
| C-005 | real-anonimizado | **sin_acreditar** | `2002-15-XXX601xZorvak Quendel.cbz` | **ninguno**: se registra la ambigüedad del 601 (funciones plausibles de `2002`, `15`, `XXX`, `601`, `x` y el título) y **no** se introduce una conjetura como verdad | título «XXX601xZorvak Quendel», sin número |
| C-006 | sintetico | correcto | `X-Men #38b.cbr` | «38b» íntegro como identificador leído (su significado editorial sigue abierto) | = |
| C-007 | sintetico | defecto (parcial) | `X-Men #38 b.cbr` | la presencia de la `b` se conserva; **no** se resuelve automáticamente como entrega principal 38 (`numero_excluye: ["38"]`) | número 38 |
| C-008 | sintetico | defecto (parcial) | `07 Catwoman Vol 02.cbz` | volumen 2 acreditado; 07 puede ser número u orden; se admite abstención (ILEGIBLE); el 2 **queda excluido** de las alternativas de entrega y el 7 se conserva | alternativas 2 y 7 |
| C-009 | sintetico | defecto | `Serie 3 de 12.cbz` | título «Serie», número 3, total 12 | parseo: sin número; piloto: ILEGIBLE, alternativas 12 y 3 |
| C-010 | sintetico | defecto | `Serie 5 [Traducción aficionados] [Grupo].cbz` | copia TRADUCCION_AFICIONADOS (veredicto retenida por traducción) | ESCANEO |
| C-011 | sintetico | correcto | `Serie 5 [Grupo] [Traducción aficionados].cbz` | copia TRADUCCION_AFICIONADOS | = |
| C-012 | sintetico | defecto | `Serie 3 of 12.cbz` | mismo resultado que C-009 (número 3, total 12) | parseo bien; piloto ILEGIBLE |

**Nota de C-008 (razonamiento intermedio).** La abstención es prudente, pero una de las alternativas conservadas (el volumen 2) es incorrecta: este caso comprueba que un
**veredicto correcto puede ocultar un razonamiento intermedio defectuoso** (como en los casos de «Trials of X»). Por eso se afirma una expectativa sobre las alternativas, no solo sobre el veredicto.

Resto del corpus: ≥ 3 negativos por familia con defecto (numero-en-titulo, anio-en-titulo, prefijo-anio-posicion, n-de-m, sufijo-b, volumen-y-posicion, etiquetas) y
negativos de la familia `editorial` con catálogo y `vinculable`, hasta ≥ 40 casos y ≥ 50 % negativos. `X-Men` y `Catwoman` son títulos públicos autorizados (D3).

## 6. Fuera de alcance (candidatas de historias posteriores)

No se diseñan aquí. La numeración de trabajo es **provisional** (la fija el PO). Cada una necesita su propia especificación:

- **BL-INT6 — clasificación de etiquetas y traducciones.** Arreglar M3 (orden de etiquetas) cambia una regla de decisión; necesita medirse contra este corpus.
- **BL-INT7 — función semántica de los números** (entrega, año, posición, volumen, total, parte del título): C-001, C-002, C-003, C-005, C-007 y C-008 cambian reglas del parser.
- **BL-INT8 — evaluación conjunta de interpretaciones** (M9, una copia traducida hereda la decisión del original): necesita un modelo de grupo que el piloto no tiene.
- **BL-INT9 — compatibilidad bibliográfica y catálogo incompleto** (M5, `Vol.` restringe ediciones): exige el `decide()` real y un catálogo con ediciones (ADR 0020, BL-MATCH1).
- **BL-INT10 — gramática de carpetas y complementarios** (`#38b`, clasificación automática de historias complementarias `b`): es una decisión de producto, no de parser.
- **BL-INT11 — identificación parcial y agrupación de decisiones.**
- **Líneas de investigación posteriores:** huellas de contenido (identidad por SHA-256: no está verificado qué hash guarda hoy el catálogo) y OCR; evidencia interna del archivo
  (ComicInfo, carpetas internas, imágenes), que exige abrir archivos, hoy prohibido en el piloto (BL-INT1 C15); paquetes anidados dentro de RAR, que tocan seguridad
  (ADR 0015/0028/0029) y necesitan dictamen de SecOps; **IA** (ADR 0031/0032), que solo propone.
- No se toca `core/matcher.py`, `services/importer.py`, `utils/naming.py`, el esquema ni las migraciones.

## 7. Pruebas (puras: sin BD, sin red, sin abrir ficheros de la biblioteca)

| | Criterio | Prueba |
|---|---|---|
| C1 | El corpus carga, su huella coincide con `parser-v1.sha256` y cada `id` es único y ordinal `C-nnn` | `test_corpus_carga_con_huella_e_ids_unicos` |
| C2 | Sin `procedencia` válida (`real-anonimizado`/`sintetico`) el caso se rechaza | `test_caso_sin_procedencia_valida_se_rechaza` |
| C3 | Las claves de cada caso son exactamente las del esquema (sin `fuente`/`ruta`); `nota` es una clave del vocabulario | `test_caso_con_claves_fuera_del_esquema_se_rechaza` |
| C4 | Toda palabra de todo texto está en el vocabulario cerrado; el fallo nombra `id` y palabra, no el texto | `test_corpus_sin_nombres_reales` |
| C5 | La prueba estática **detecta** una palabra fuera de lista, una ruta y una raíz absoluta (autoprueba con un caso sucio en memoria) y acepta `x men`, `catwoman` y la `x` pegada | `test_la_prueba_estatica_detecta_nombre_real_y_ruta` |
| C6 | Los casos `correcto` y `negativo` producen exactamente su `correcto` | `test_casos_correctos_y_negativos_producen_lo_esperado` |
| C7 | Cada `defecto` y `sin_acreditar` produce su `actual_conocido` (fijadora, verde) | `test_defectos_fijan_el_comportamiento_actual` |
| C8 | Cada `defecto` lleva su prueba «correcto» con `xfail(strict=True, raises=AssertionError)` y `reason` `BL-INT5 <id>: …`; esa prueba falla de verdad hoy | `test_defectos_documentan_el_correcto_con_xfail_estricto_y_especifico` |
| C9 | Los cuatro estados exigen y prohíben sus campos (§3.3) | `test_tipo_de_caso_exige_sus_campos` |
| C10 | Un campo ausente no se afirma; `numero: null` afirma que no hay número; `sin_acreditar` solo fija lo actual; `_incluye` y `_excluye` funcionan | `test_semantica_de_campo_ausente_null_y_operadores` |
| C11 | ≥ 3 negativos de la misma familia por cada familia con defecto; ≥ 40 casos y ≥ 50 % negativos | `test_proporcion_de_negativos_por_familia` |
| C12 | Con una «regla» simulada que protege el número del título y rompe un negativo: 1 arreglado, 1 regresión, y la tasa muestra numerador y denominador | `test_informe_cuenta_regresion_de_una_regla_simulada_con_denominador` |
| C13 | Con una regla simulada que solo arregla: 0 regresiones | `test_informe_cuenta_defecto_arreglado_sin_regresion` |
| C14 | `cambiados_sin_arreglar` y `sin_acreditar_cambiados` se cuentan aparte de las regresiones | `test_informe_separa_cambiados_sin_arreglar_y_sin_acreditar` |
| C15 | Cada métrica de §3.7 se calcula con numerador y denominador, por procedencia y por familia, sin mezclar | `test_medir_corpus_separa_procedencias_y_familias` |
| C16 | Con denominador 0 la métrica sale `null` y «sin casos evaluables»; el informe no lleva nombres, carpetas ni ids de serie | `test_informe_sin_denominador_y_sin_nombres_ni_rutas` |
| C17 | M1: `#7`→`#007` misma entrega | `test_metamorfica_ceros_a_la_izquierda` |
| C18 | M2: cambiar la extensión mantiene la identidad | `test_metamorfica_extension` |
| C19 | M3: orden de etiquetas; hoy defecto conocido (`xfail` estricto específico) | `test_metamorfica_orden_de_etiquetas_defecto_conocido` |
| C20 | M4: añadir `(Digital)` mantiene la identidad | `test_metamorfica_digital` |
| C21 | M6: `de`→`of`; hoy defecto conocido (`xfail` estricto específico) | `test_metamorfica_de_of_defecto_conocido` |
| C22 | M7: permutar el orden de los nombres de una carpeta no cambia el veredicto de cada archivo (semilla fija) | `test_metamorfica_orden_de_procesamiento` |
| C23 | M8: carpeta superior con editorial sin corroborar → `EDICION_POR_CONFIRMAR` (BL-INT3) | `test_metamorfica_carpeta_superior_con_editorial` |
| C24 | M5 y M9 figuran como pendientes en el ayudante, no se ejecutan ni se inventan | `test_metamorficas_pendientes_estan_declaradas_y_sin_ejecutar` |
| C25 | El ayudante y las pruebas no importan `SeriesMatcher`/`decide`, `importer`, `sqlalchemy` ni `zascarr.db`, y no abren ficheros fuera de `tests/corpus/` | `test_corpus_no_depende_de_matcher_ni_de_bd` |
| C26 | Ningún fichero de `src/`, `alembic/` ni `tests/_banco_interpretaciones.py` cambia en la PR | revisión del diff (se acredita en la descripción de la PR) |

## 8. Riesgos

- **Falsa seguridad del corpus.** Es una muestra dirigida; que no haya regresiones en él no prueba que no las haya en la biblioteca. Solo se informan cifras con denominador.
- **Anonimización que delata.** Una forma equivalente puede ser reconocible por su estructura. La prueba cierra las palabras; la revisión humana cierra el resto (§3.4). En duda, `sintetico`.
- **Equivalente que no reproduce el síntoma.** Mitigado por §3.8.4.
- **Rigidez.** El `actual_conocido` fijado por prueba obliga a editar el corpus en cada mejora. Es deliberado; el coste es una línea de JSON por caso.
- **`xfail` estricto y CI.** Un XPASS rompe la CI: es la señal buscada. Con `raises=AssertionError` una excepción del parser no se esconde como «defecto conocido».
- **Corpus que crece sin curar.** Cada palabra nueva se revisa (D3); tope de 120 casos para v1 (D11).
- **Medir el juguete.** El `decidir` inyectado no es el matcher real (§3.7, aviso expreso).
- **Dependencia de BL-INT4.** Ninguna: se usan `interpretar`/`evaluar` de `main`.

## 9. Cómo se medirá (cuando esté implementada)

1. Corpus inicial (§5) en verde: todos los `defecto` con su `xfail` estricto y su fijadora; informe con contadores por familia y procedencia.
2. Una «regla simulada» (C12/C13) demuestra que el informe separa arreglados de regresiones **sin tocar el parser real**.
3. Ninguna tanda de la Pi se lanza por esta especificación (§3.8).

## 10. Cómo se trabaja: SDD + TDD

1. **`spec:`** este documento, aprobado por el PO (§11). Ningún `correcto` se da por bueno fuera del dictamen de §5.
2. **`test:`** esquema, vocabulario, corpus y pruebas, **sin** el ayudante: el rojo acreditado son los **fallos reales** de las pruebas del instrumento (error de importación de
   `tests/_corpus_parser.py`, que aún no existe). Un `xfail` esperado forma parte del verde del corpus y **no** se cuenta como rojo.
3. **Implementación mínima:** `tests/_corpus_parser.py` hasta el verde. Sin tocar `src/`.
4. **`refactor:`** con todo en verde.

Cada criterio se traza a su prueba (§7). Si el corpus y esta especificación divergen, se cambia primero la especificación.

## 11. Decisiones del PO

| | Decisión | Resolución |
|---|---|---|
| D1 | Historia nueva (BL-INT5), independiente y previa a cualquier cambio de reglas | **Aprobada** |
| D2 | JSON en `tests/corpus/`, con huella SHA-256, sin dependencias nuevas | **Aprobada** |
| D3 | Vocabulario cerrado y prueba estática (§3.4); `x men` y `catwoman` autorizados como títulos públicos de ejemplos sintéticos | **Aprobada** |
| D4 | Dos expectativas: `correcto` (`xfail` estricto específico) y `actual_conocido` (fijadora) | **Aprobada**, con el ciclo de §3.3 |
| D5 | Cuatro estados explícitos (§3.3); subtítulo, copia y `vinculable` en el esquema; dictamen de los once casos (§5) | **Precisada** por el PO (§3.2, §3.3, §5) |
| D6 | Terminología (falso positivo ≠ regresión), tasa de regresión sobre protegidos; ≥ 3 negativos por familia, ≥ 40 casos, ≥ 50 % negativos | **Precisada** (§3.5) |
| D7 | Metamórficas: M1, M2, M3\*, M4, M6\*, M7, M8; pendientes M5 y M9 | **Aprobada** |
| D8 | Métricas con numerador y denominador, «sin casos evaluables», sin medir la precisión de `decide()` | **Precisada** (§3.7) |
| D9 | Alimentación desde la Pi (§3.8), sin autorizar ninguna tanda | **Aprobada** |
| D10 | `interpretar`/`evaluar` con catálogo sintético inyectado, sin Postgres | **Aprobada** |
| D11 | Tope de v1: 120 casos | **Aprobada** |
