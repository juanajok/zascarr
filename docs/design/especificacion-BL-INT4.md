# Especificación BL-INT4 — Fidelidad del piloto de interpretación y trazabilidad de las decisiones del matcher

> **Estado:** **APROBADA por el PO** (cerrada; aprueba expresamente `--contrastar`/R13, `V.ERROR_EVALUACION`, la salida 2 en mediciones incompletas, el `SAVEPOINT` por evaluación y C1–C37 como contrato de aceptación). Antes, APROBADA CON CAMBIOS. **Aprobadas tal como estaban:** D1, D2, D3, D5, D7, D8. **Aprobadas con la modificación del PO, ya incorporada en esta versión:** D4, D6, D9, D10, más dos correcciones (caché: prevalece la **última** decisión; instantánea `REPEATABLE READ`). La aprobación de la especificación **no autoriza ninguna ejecución en la Pi**. Orden SDD: `spec:` → `test:` rojo → implementación mínima → `refactor:`.
> **ID:** BL-INT4 propuesto. **Continúa:** [BL-INT1](especificacion-BL-INT1.md), [BL-INT2](especificacion-BL-INT2.md), [BL-INT3](especificacion-BL-INT3.md).
> **Código verificado en:** `origin/main` = `c907df27e9dbf21589ce4a7ee2203ec8a4aa0be8` (`git grep`/`git show` sobre ese SHA; las líneas citadas son de él).
> **Datos:** nombres sintéticos; de la biblioteca real, solo cifras agregadas y ordinales. **Esta PR es solo la especificación: no hay código ni pruebas.**

## 0. ¿Historia nueva?

**Sí (D1, aprobada).** BL-INT1/2/3 son reglas del *motor de interpretación* (qué se lee, qué editorial se reconoce, qué se
concluye de ella). BL-INT4 no cambia ninguna regla: corrige **el instrumento** —el CLI que alimenta ese motor con
`decide()`— y añade **trazabilidad**. Si el instrumento era infiel, las cifras de BL-INT1/2/3 en la biblioteca real se
pueden haber visto afectadas (§7) sin que sus reglas estén mal. Mezclarlo con ellas ocultaría qué medición pertenece a qué.

**Qué NO se toca (R0):** `SeriesMatcher.decide()`, `core/matcher.py`, `services/importer.py` (`parsear_nombre`,
`decidir_por_nombre`), `parse_comic_filename`, el esquema, las migraciones. El piloto sigue siendo **solo lectura**:
`SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY` y `ROLLBACK` (R14), sin abrir ficheros (BL-INT1 C15). Sin
dependencias nuevas.

## 1. Problema (verificado en c907df27)

### 1.1 La caché del CLI pisa archivos distintos, y gana el ÚLTIMO

`cli/interpretar.py:93-101`: por carpeta, para **cada** archivo numerado se llama a `matcher.decide(...)` y se hace una
**asignación incondicional** `cache[(i.titulo, i.numero)] = await matcher.decide(...)` (`:100`); después
`decidir=lambda i, cache=cache: cache[(i.titulo, i.numero)]` (`:102-103`) lee la entrada **tras** terminar el bucle. Por
tanto, de todos los archivos que comparten la clave, **prevalece la decisión del último procesado** y todos los demás
reciben esa, no la suya. «Último» es el último en el orden de entrada: alfabético con `--carpeta` (`:73-74`), el del JSON
con `--banco` (`:67-72`), así que además el resultado **depende del orden** (§5).

La clave `(título, número)` es un **subconjunto** de lo que `decide()` consume. Qué lee `decide()` además, tal como el CLI se
lo pasa hoy:
- el **año** (`extractor` devuelve `(titulo, numero, anio)`, `cli:101`; `find_series` lo usa para desambiguar ±1,
  `matcher.py:359-369`);
- el **nombre del archivo** (`triage.path.name`, `matcher.py:668-690`: `clave_de_coleccion(nombre)` frente a los archivos
  que ya cuelgan del número) y los **ancestros del path** (`_volumen_en_carpeta`, `:723-734`; `parent.name` para
  desempatar, `:584,:589`).

**Mecanismo** (para la prueba de regresión): una clave que omite una entrada de la función cacheada, con asignación
que sobrescribe. Ejemplo sintético: «Serie Alfa #5 (1990).cbz» y «Serie Alfa #5 (2005).cbz» en la misma carpeta, catálogo
con dos series «Serie Alfa» de años 1990 y 2005. El orden alfabético procesa primero el de 1990 y después el de 2005; la
entrada final es la del de 2005, así que **el archivo de 1990 recibe la serie de 2005** (el de 2005 recibe la suya por
casualidad). Con los nombres al revés, el error cae en el otro archivo.

Dato relevante para costes (§10): la caché **no ahorraba ninguna consulta** (`decide()` ya se llama por cada archivo
numerado antes de sobrescribir); su único efecto observable era el error.

### 1.2 Las señales que recibe `decide()` no son las del importador

Importador (`services/importer.py`, `_triage_and_match` `:510-513`): `parsear_nombre(tr.path, pista)` (`:410-429`) y
`decidir_por_nombre(matcher, tr, parsed)` (`:432-464`). **Es el mismo par que ya usan** `vinculos_dudosos.py:448-477`,
`reclasificar_pendientes.py:102-103` y `desvinculacion_lote.py:146-149`: el repositorio ya tiene *un solo sitio* para
construir las señales (su docstring lo dice: «Un solo sitio para el importer y para BL-VINC1»). El piloto es el único
consumidor que no lo usa.

| Señal | Importador (c907df27) | Piloto (c907df27) |
|---|---|---|
| Parseo del nombre | `parse_comic_filename(nombre_limpio, carpeta=path.parent.name, contexto="abuelo / padre")` (`importer.py:427-429`); con carpeta y contexto `parse_comic_filename` deriva la serie de la carpeta (`naming.py:448-500`, `_serie_desde_carpeta`) | `parse_comic_filename(nombre)` **sin carpeta ni contexto** (`interpretaciones.py:181`) |
| Pista de cohorte (prefijo «07 …» = orden de lectura) | `quitar_prefijo_de_cohorte` si hay pista (`importer.py:424-426`); la pista sale de `detectar_ordenes_de_lectura(nombres_de_la_carpeta)` (función pura, `core/cohort.py:104`; ejemplo de uso en `vinculos_dudosos.py:470-474`) | Ninguna: se interpreta el nombre tal cual |
| Título, número, año | `parsed.series`, `parsed.issue_number`, `parsed.year` (`importer.py:445-448`) | `i.titulo`, `i.numero`, `i.anio` (`cli:101`); `i.anio = parsed.year or año de la carpeta` (`interpretaciones.py:182`) y `i.numero` puede venir de la rama de números sueltos (`:203-219`), no del parseo |
| Formato de publicación | `formato_esperado` desde `edition_kind` (`importer.py:439-443`) | No se pasa |
| Anual | `annual=parsed.is_annual` (`:463`) | No se pasa |
| Especial | `especial=True` si `parsed.is_special` (`:455-457`) | No se pasa |
| Serie alternativa | `series_alternativa` (`:453-454`) | No se pasa |
| Volumen declarado y relación volumen–número | `volumen_del_nombre`, `volumen_es_el_numero` (`:458-460`) | No se pasan |
| `tr` (triaje) | `TriageResult` real: `strong_candidate` y `comic_info` leídos del archivo (capa 0, `matcher.py:488-492`) | `SimpleNamespace(path=Path(carpeta)/n, strong_candidate=False, comic_info=None)` (`cli:98-99`) |

Las filas «No se pasa» son las cuatro señales que el PO listó (formato, anual, especial, volumen/relación) más la serie
alternativa; todas salen de `ParsedComicName` (`naming.py:326-363`).

**Diferencias que esta historia NO puede cerrar** (se declaran, no se ocultan; §3):
1. **ComicInfo (capa 0).** Equipararla exigiría abrir los archivos, que BL-INT1 C15 prohíbe en el piloto. Los archivos con
   `strong_candidate` en el importador pueden decidir distinto; el piloto no sabe cuáles.
2. **Estado de la biblioteca durante la importación.** El importador inserta según avanza: `_resolve` compara el nombre con
   los archivos que ya cuelgan del número (`matcher.py:668-690`). El piloto, de solo lectura, ve la biblioteca **tal como
   está al empezar** (y, con R14, con una instantánea fija). Un lote que el importador procesaría en otro orden puede, en
   producción, frenarse en el segundo archivo («ya tiene archivos con otro título») y en el piloto no.

### 1.3 Lo que hoy no se ve

- `interpretar()` devuelve hasta `K_MAXIMO = 3` lecturas (`interpretaciones.py:22,218,219`) y `evaluar` usa solo
  `interpretar(...)[0]` (`:315`); el CLI precalcula solo `[:1]` (`cli:96`). No queda registrado cuántas formas de leer se
  generaron, cuáles se **seleccionaron**, cuáles se **consultaron de verdad al matcher** (una forma `ILEGIBLE` se
  selecciona pero el matcher nunca interviene: `interpretaciones.py:316-317`) ni por qué se descartaron las demás.
- Todo lo que `decide()` no vincula se cuenta como `V.ABSTENCION` (`:324-325`), con un único texto «No hay una serie clara
  para este archivo.» (`:276`): sin serie, empate, número ausente en la serie y guardas (volumen, colección contaminada) son
  indistinguibles en el informe. Y una **excepción** de `decide()` aborta toda la medición (no hay captura en `cli:93-101`).
- No hay ninguna prueba de que el resultado no dependa del orden (§5).

## 2. Contrato

### 2.1 Una decisión por archivo, con las señales del importador (R1–R4)

- **R1 Servicio único (D3).** Módulo nuevo `services/decision_interpretacion.py` (capa services: fuente única, CLAUDE.md
  §3.1.1). Expone:

  ```python
  async def decidir_interpretacion(
      matcher: SeriesMatcher, ruta: Path, i: Interpretacion,
      parsed: ParsedComicName) -> MatchResult
  ```

  Llama **solo** a `importer.decidir_por_nombre` (sin reimplementar su mapeo de argumentos). Si `(i.titulo, i.numero)`
  coincide con `(parsed.series, parsed.issue_number)` pasa `parsed` tal cual; si no (**lectura propia**, D4) pasa
  `dataclasses.replace(parsed, series=i.titulo, issue_number=i.numero)`: **solo** título y número; el resto de señales y el
  año son los del parseo del importador. El `i.anio` (que puede venir de la carpeta) **deja de usarse** para decidir;
  queda solo para mostrar. `tr` es `SimpleNamespace(path=ruta, strong_candidate=False, comic_info=None)` (§3).
- **R1b Comparación diagnóstica de lecturas propias (D4 modificada).** Solo cuando hay lectura propia **y la comparación es
  posible**, el servicio calcula además, **en modo diagnóstico**, el resultado que habría dado
  `decidir_por_nombre(matcher, tr, parsed)` con el `parsed` **original** (`diagnostico`). Ese resultado:
  1. **no influye en el veredicto ni en el destino del piloto** (se guarda aparte y solo alimenta los contadores de R1c);
  2. no se calcula si la lectura coincide con la del parseo (no hay consulta extra: C25c);
  3. «comparación posible» = la forma seleccionada es `NUMERADO` (el piloto consultó al matcher) **y** la consulta
     diagnóstica terminó sin excepción. Si el diagnóstico falla, esa lectura propia cuenta en `comparacion_no_posible` y el
     piloto sigue (el fallo del diagnóstico **no** es un `error_evaluacion` del archivo: el veredicto del piloto no dependía de él).
- **R1c Clasificación de la comparación (mutuamente excluyente y exhaustiva).** Sean `P` el `MatchResult` del piloto y `I` el
  diagnóstico. **Resuelve** (igual que `evaluar`, `interpretaciones.py:324`) = `series_id is not None` y `status != unsorted`.
  **Entrega** de un resultado = su `issue_id` si no es `None`; si es `None`, el número enviado a `decide()` sin ceros a la
  izquierda (para que «38b» y «38» no parezcan la misma entrega por tener ambos `issue_id=None`). Se evalúa **en este orden**
  y gana la primera regla que se cumple:

  | # | Contador | Regla (solo sobre lecturas propias con comparación posible) |
  |---|---|---|
  | 1 | `solo_piloto_resuelve` | `P` resuelve e `I` no (el importador se abstendría con el nombre parseado) |
  | 2 | `solo_importador_resuelve` | `I` resuelve y `P` no (el piloto se abstiene y el importador encuentra destino) |
  | 3 | `serie_distinta` | los dos resuelven y `series_id` difiere |
  | 4 | `numero_distinto` | los dos resuelven, misma `series_id`, y la **entrega** difiere |
  | 5 | `decisiones_coincidentes` | los dos resuelven con la misma serie y la misma entrega; **o** ninguno resuelve (ambos sin destino) |

  `decisiones_coincidentes_sin_destino` es un **subconjunto informativo** de `decisiones_coincidentes` (el caso «ninguno
  resuelve»); no suma aparte. **Invariante:** `lecturas_propias = decisiones_coincidentes + serie_distinta + numero_distinto
  + solo_piloto_resuelve + solo_importador_resuelve + comparacion_no_posible` (cada lectura propia, en una sola casilla; prueba C25a).
  «Lectura propia» = la forma seleccionada es `NUMERADO` y `(i.titulo, i.numero) ≠ (parsed.series, parsed.issue_number)`;
  una forma `ILEGIBLE`, `RECOPILATORIO` o `SIN_NUMERO` no consulta al matcher y no es lectura propia aunque difiera.
- **R2 Parseo único.** `core/interpretaciones.py::interpretar` gana el parámetro opcional `parsed: ParsedComicName | None = None`
  (por defecto `None` = comportamiento actual: `parse_comic_filename(nombre)`; las pruebas de BL-INT1–3 no cambian).
  Con `parsed`, lo usa en vez de parsear. El CLI obtiene `parsed` con `importer.parsear_nombre(ruta, pista)`, donde `pista`
  sale de `detectar_ordenes_de_lectura(nombres_de_la_carpeta)`; **el nombre que se interpreta es el efectivo**
  (`parsed.original_filename`, ya sin el prefijo de cohorte, `naming.py:644`). El `Veredicto.nombre` sigue siendo el
  original.
- **R3 Clave de la decisión = el archivo, no la lectura (D2).** El CLI guarda `decisiones: dict[tuple[str, str], Decision]`
  con clave `(carpeta, nombre)`; **cada archivo escribe solo su entrada** (sin sobrescrituras entre archivos) y no hay
  deduplicación por contenido. `evaluar` cambia la firma de `decidir` a `decidir(nombre: str, i: Interpretacion)`. Si
  `evaluar` pide la decisión de una lectura distinta de la precalculada, **falla con un error** (no devuelve otra
  decisión): la clave incompleta de §1.1 no puede reaparecer en silencio. `Decision` = `MatchResult` o `FalloDeEvaluacion`
  (R15).
- **R4 Una sola función elige la lectura evaluada.** `core/interpretaciones.py` expone `lectura_de(nombre, carpeta,
  editoriales, parsed) -> Lectura` (R5) y tanto `evaluar` como el CLI la usan. El CLI deja de llamar a `interpretar(...)[:1]`
  por su cuenta (es la duplicación que hacía posible que los dos lados divergieran).

### 2.2 Registro de formas de leer (R5–R6). Solo registra: no cambia qué se evalúa

```python
@dataclass(frozen=True)
class Lectura:
    elegidas: tuple[Interpretacion, ...]   # lo que hoy devuelve interpretar(): ≤ K_MAXIMO, de mayor a menor
    generadas: int                         # cuántas habría antes de recortar por K_MAXIMO
```

- **R5 Cinco cifras por nombre, que cuadran.** Para cada nombre se registra:

  | Cifra | Definición |
  |---|---|
  | **generadas** `g` | Cuántas `Interpretacion` construye `interpretar` **antes** del recorte por `K_MAXIMO` (`interpretaciones.py:218-219`), incluida la `ILEGIBLE` sintética de un empate |
  | **conservadas** `c` | `len(elegidas)` (≤ `K_MAXIMO`) |
  | **seleccionadas** `s` | Las que se eligen para evaluar: `elegidas[0]`, **siempre 1** (D6: esto es lo que hoy se llamaba «evaluada») |
  | **consultadas** `q` | Las que **de verdad** llegan a `decide()`: 1 si la seleccionada es `NUMERADO`, **0** si es `ILEGIBLE`, `RECOPILATORIO` o `SIN_NUMERO` (el matcher nunca interviene, `interpretaciones.py:316-321`). Se cuenta por consultas reales: C27 espía `decide()` |
  | **descartadas** | `g − s`, repartidas por motivo (R6) |

  Invariantes: `s = 1`, `q ≤ s`, `c ≤ g`, `g = s + descartadas_por_empate + descartadas_no_elegidas + descartadas_por_limite`.
  `interpretar()` sigue devolviendo `list[Interpretacion]` (envoltorio de `lectura_de`).
- **R6 Qué se evalúa: lo mismo que hoy.** Se evalúa `elegidas[0]`. Esta historia **no** evalúa varias formas (§9, F1).
  Cada forma no seleccionada recibe un motivo, de este vocabulario cerrado (`MotivoDescarte`, StrEnum):

  | Código | Cuándo |
  |---|---|
  | `empate` | La seleccionada es `ILEGIBLE` porque dos lecturas numéricas quedaron a menos de `MARGEN_EMPATE` (0,15); sus lecturas numéricas conservadas no se consultan (`interpretaciones.py:215-218`) |
  | `no_elegida` | Hay más formas, la primera no es `ILEGIBLE` por empate y se evalúa solo ella |
  | `limite` | Se generó pero el tope `K_MAXIMO` la dejó fuera (`g − c`) |

  `Veredicto` gana `formas: FormasDeUnNombre(generadas, conservadas, seleccionadas=1, consultadas, descartes: tuple[MotivoDescarte, ...])`.
  Ejemplo sintético, 4 números sueltos en empate: `g = 5` (la `ILEGIBLE` + 4), `c = 3`, `s = 1`, `q = 0`, `empate = 2`,
  `limite = 2`.

### 2.3 Motivos de abstención (R7, D5)

`V.ABSTENCION` **sigue siendo un solo veredicto** (no se parte: cada veredicto nuevo cambia `evaluar`, el informe y la
precedencia de BL-INT3 R7). `Veredicto` gana `motivo: MotivoAbstencion | None` (solo con `ABSTENCION`).
`MotivoAbstencion` (StrEnum), derivado de `MatchResult` **sin tocar el matcher**:

| Código | Significa | Se reconoce por (en `res`, `res.series_id is None` o `status == unsorted`) |
|---|---|---|
| `sin_serie` | El catálogo no tiene una serie para el título leído | notas que empiezan por «sin título/número tras capas 0-1», «ningún candidato supera umbral» o «parece un anual y no hay una serie anual» (`matcher.py:504,573,549`); o no hay `candidates` |
| `ambigua` | Hay varias series (o ediciones) posibles y nada las separa | «empate ambiguo:» (`:594`) o «número … compartido entre ediciones» (`:665`) |
| `falta_numero` | La serie se reconoció pero no tiene ese número (solo `especial`, que antes no se pasaba) | «parece un especial y la serie … no tiene el número» (`:698`) |
| `contradiccion` | Lo que dice el archivo choca con lo que ya hay | `res.motivo_revision` no vacío (guarda de volumen, `:267-273`), «mezcla varias colecciones» (`:681`) o «ya tiene archivos con otro título» (`:688`) |
| `sin_clasificar` | **El matcher respondió** con un motivo que la tabla no conoce | cualquier otra nota; **se cuenta y se informa**, nunca se reparte entre las otras |

Reglas: se clasifica por **prefijo de nota** (tabla cerrada en el servicio) y por `motivo_revision`/`candidates`, no por
texto libre. Una prueba estática (C21) falla si el matcher gana una nota de `UNSORTED` que la tabla no cubre. «Falta de
número» **no** incluye «sin número en el nombre» (eso ya es `V.SIN_NUMERO`, antes de consultar a `decide()`).
**Un fallo técnico NO es `sin_clasificar`** (R15): es `error_evaluacion`.

**Candidata sin número en el catálogo (D6 modificada).** Una `CANDIDATA` con serie pero `issue_id is None` («issue … no
registrado», `matcher.py:702-705`) hoy sale como «Se puede organizar como el número N» con `destino=(serie, None)`. Es
una cuestión **pendiente**, no un «se puede organizar». Esta historia **no cambia su veredicto ni su destino** (sigue
`CANDIDATA`, `destino=(serie, None)`), pero:
- `Veredicto` gana `sin_numero_en_catalogo: bool` (solo con `CANDIDATA`/`COPIA_DISTINTA`);
- el **texto** de una `CANDIDATA` con ese indicador es «Hay una serie candidata. Falta confirmar el número en el catálogo.»
  (en el informe y en `texto_de`), **no** «Se puede organizar…»;
- el recuento `candidata_sin_numero_en_catalogo` cuenta esas `CANDIDATA`; **la línea «Se puede organizar» de la consola
  pasa a contar solo las que tienen número** (la suma de las dos líneas es el contador `candidata`, que no cambia);
- una `COPIA_DISTINTA` con el indicador conserva su texto y se cuenta aparte en `copia_distinta_sin_numero_en_catalogo`
  (hallazgo H3, sin decidir).

### 2.4 Lo que ve el coleccionista / el operador (texto exacto, consola)

Frases ≤ 20 palabras, sin «veredicto», «interpretación», «pista», «token», «lote», códigos ni rutas ni nombres (A2/U20,
BL-INT1 §4). Orden de la salida (se conservan las líneas existentes; las **nuevas** van marcadas):

```
Así se podrían leer los nombres de esta carpeta. No se ha cambiado nada.      # TEXTO_ENTRADA (sin cambios)
{total} nombres leídos.                                                       # sin cambios
Se han comprobado {ok} de {total} archivos.                                   # NUEVA (R15); ok = total − error_evaluacion
Catálogo: {s} series, {i} números, {f} archivos.                              # NUEVA (§8: mismo estado del catálogo)
{n:>6}  <resumen por veredicto, como hoy, salvo ABSTENCION y la parte sin número de CANDIDATA>   # sin cambios
{n:>6}  No se ha encontrado una serie que coincida con este archivo.          # NUEVA  abstencion/sin_serie
{n:>6}  Hay varias series posibles para este archivo.                         # NUEVA  abstencion/ambigua
{n:>6}  La serie está en tu catálogo, pero falta este número.                 # NUEVA  abstencion/falta_numero
{n:>6}  Lo que dice el archivo no cuadra con lo que ya hay. Revísalo tú.      # NUEVA  abstencion/contradiccion
{n:>6}  No hay una serie clara para este archivo.                             # texto actual: solo abstencion/sin_clasificar
{n:>6}  Hay una serie candidata. Falta confirmar el número en el catálogo.    # NUEVA  candidata_sin_numero_en_catalogo (sale de la línea «Se puede organizar»)
{n:>6}  No se ha podido comprobar este archivo.                               # NUEVA  error_evaluacion
Formas de leer: {g} generadas, {c} conservadas, {s} elegidas.                 # NUEVA  siempre
Se ha consultado al catálogo con {q} de ellas.                                # NUEVA  siempre
Descartadas: {e} por empate, {ne} por no ser la mejor y {k} por el límite de {K}.   # NUEVA  siempre (K = K_MAXIMO)
{n} nombres se pueden leer de más de una forma.                               # NUEVA  solo si n > 0
{n} nombres comparten título y número con otro de su carpeta.                 # NUEVA  exposición a la antigua caché (§7), solo si n > 0
{n} nombres llevan señales propias (anual, especial, formato, volumen…).      # NUEVA  solo si n > 0
{n} nombres se han leído de una forma distinta a la que usa la importación.   # NUEVA  lecturas_propias (R1b), solo si n > 0
  {a} dan el mismo resultado con las dos formas.                              # NUEVA  decisiones_coincidentes, solo si a > 0
  {b} llevan a otra serie.                                                    # NUEVA  serie_distinta
  {c} llevan a la misma serie, pero a otro número.                            # NUEVA  numero_distinto
  {d} solo se resuelven con la forma elegida aquí.                            # NUEVA  solo_piloto_resuelve
  {e} solo se resuelven con la forma de la importación.                       # NUEVA  solo_importador_resuelve
  {f} no se han podido comparar.                                              # NUEVA  comparacion_no_posible
Falta el número {n}.                                                          # huecos, sin cambios
No se ha movido ni renombrado ningún archivo.                                 # TEXTO_PIE (sin cambios)
```

- Las líneas de abstención se imprimen **una por motivo presente** (antes, una sola). El texto de `ABSTENCION` en `TEXTOS`
  pasa a ser el de `sin_clasificar`; se añaden `TEXTOS_ABSTENCION: dict[MotivoAbstencion, str]`, el texto de
  `V.ERROR_EVALUACION` y el de la candidata sin número.
- Con `--contrastar` (R13) se añaden, antes de `Falta el número`, las líneas de §2.7.
- `--detalle` conserva su formato y **añade** `motivo=<código>` (solo en abstenciones), `formas=<g>/<c>/<q>`
  (generadas/conservadas/consultadas) y `coincidencia=<código de R1c>` (solo en lecturas propias); códigos, como el resto
  de la línea; sin nombres ni texto (BL-INT3 R10 sigue válido). Las carpetas se numeran por orden alfabético y los nombres también (R10).
- **Informe agregado** (`informe_agregado`): conserva `total`, un contador por veredicto y `pista_sin_contraste`; la clave
  `abstencion` sigue siendo el total. **Claves nuevas** (solo si > 0, salvo las marcadas «siempre»):
  `abstencion_sin_serie`, `abstencion_ambigua`, `abstencion_falta_numero`, `abstencion_contradiccion`,
  `abstencion_sin_clasificar`, `error_evaluacion`, `archivos_evaluados` (siempre; `total − error_evaluacion`),
  `candidata_sin_numero_en_catalogo`, `copia_distinta_sin_numero_en_catalogo`, `formas_generadas`, `formas_conservadas`,
  `formas_seleccionadas`, `formas_consultadas` (las cuatro, siempre), `formas_descartadas_por_empate`,
  `formas_no_elegidas`, `formas_descartadas_por_limite` (las tres, siempre), `nombres_con_varias_formas`,
  `nombres_con_clave_compartida`, `nombres_con_senales_propias`, `lecturas_propias`, `decisiones_coincidentes`,
  `decisiones_coincidentes_sin_destino`, `serie_distinta`, `numero_distinto`, `solo_piloto_resuelve`,
  `solo_importador_resuelve`, `comparacion_no_posible`, `sin_comprobar` (R15) y, con `--contrastar`, las de §2.7. Solo
  contadores: ni nombres, ni rutas, ni títulos.

### 2.5 Orden (R10–R12)

- **R10 Orden estable de entrada (D8).** Siempre `sorted` por nombre dentro de cada carpeta y por ruta entre carpetas, también
  con `--banco` (hoy `_nombres` ordena solo con `--carpeta`, `cli:73-74`; con `--banco` sale el orden de las filas, `:67-72`).
  Así los ordinales de `--detalle` y de las carpetas no dependen de cómo se escribió el JSON.
- **R11 Desempates deterministas del piloto (D8).** `huecos_de_carpeta` usa `Counter(...).most_common(1)[0]`
  (`interpretaciones.py:240`), que en un empate de frecuencia devuelve **el primero que se insertó**: depende del orden de los
  archivos. Pasa a `min` sobre `(-frecuencia, titulo_normalizado)`. Es código del piloto, no del matcher.
- **R12 `core/matcher.py:327-328` (`ORDER BY score DESC LIMIT 5` sin desempate) NO se toca** (D7, razones en §5).

### 2.6 Errores técnicos y mediciones incompletas (R15, D10 modificada)

Un **error técnico** no es una decisión bibliográfica. Resultado nuevo `V.ERROR_EVALUACION` (`"error_evaluacion"`), texto
**«No se ha podido comprobar este archivo.»** (sin nombre ni ruta). Se distingue de `sin_clasificar`:

| Resultado | Significa |
|---|---|
| `sin_clasificar` | El matcher **respondió** con un motivo que aún no conocemos |
| `error_evaluacion` | La evaluación **no pudo completarse** (excepción) |

- **R15a Aislamiento por archivo.** Cada consulta a `decide()` (y la diagnóstica de R1b) se ejecuta dentro de un
  `SAVEPOINT` (`db.begin_nested()`), porque en PostgreSQL un error SQL deja **toda** la transacción inutilizable hasta que
  se deshace. Los `SAVEPOINT` son válidos en una transacción `READ ONLY` y bajo `REPEATABLE READ`.
- **R15b Error recuperable.** Excepción de la aplicación o error SQL cuyo `SAVEPOINT` se deshace bien: el archivo es
  `error_evaluacion` (su entrada en `decisiones` es `FalloDeEvaluacion(tipo_de_excepcion)`, sin mensaje, que podría llevar
  rutas o nombres), el log lleva solo el tipo de excepción (CLAUDE.md §5.4) y la medición **continúa**.
- **R15c Error irrecuperable** (conexión perdida —`DBAPIError.connection_invalidated`—, o el `ROLLBACK` del `SAVEPOINT`
  falla): se **detiene** la carga de decisiones, se imprime el informe de lo comprobado y la medición se marca
  **INCOMPLETA**: línea «La medición está INCOMPLETA: se perdió la conexión con el catálogo. Estas cifras no son
  definitivas.», contador `sin_comprobar` (archivos no alcanzados, incluida la carpeta en curso entera) y **código de
  salida 2** (0 si completa). Un informe INCOMPLETA nunca se compara con otro.
- `evaluar` trata `FalloDeEvaluacion` como `V.ERROR_EVALUACION`: sin destino, sin motivo de abstención, fuera de los grupos
  de `COPIA_DISTINTA`, y por detrás de los veredictos por tipo de BL-INT3 R7 (solo puede darse con una forma `NUMERADO`).

| Situación | Comportamiento |
|---|---|
| `decide()` lanza excepción recuperable | `error_evaluacion` (R15b); sigue |
| Conexión perdida / transacción inutilizable | INCOMPLETA, salida 2 (R15c) |
| `evaluar` pide una decisión que no se precalculó (R3) | `ValueError` sin nombre ni ruta; no se imprime nada engañoso |
| Catálogo inaccesible al empezar | Como hoy: aborta, no escribe |
| `--aplicar`/`--deshacer` | No existen (BL-INT1 C16) |

### 2.7 Instantánea estable y contraste con el estado actual (R13–R14)

- **R14 Instantánea (corrección del PO).** La transacción pasa de `SET TRANSACTION READ ONLY` (`cli:88`) a una única
  sentencia, **la primera de la transacción**: `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY`; sigue
  terminando en `ROLLBACK`. Así todos los archivos de una medición ven el **mismo estado** del catálogo aunque otra
  sesión lo actualice (la comparación entre los primeros y los últimos archivos es consistente). **Compatibilidad con
  BL-INT1 C15 (verificada contra el código):** la sentencia ya era la primera (`cli:88`); PostgreSQL admite ambos modos en
  una sola sentencia y exige que preceda a cualquier consulta; el motor no fija otro aislamiento
  (`database.py:25-35`, por defecto `READ COMMITTED`); `READ ONLY` sigue rechazando cualquier escritura. La instantánea se
  toma en la primera consulta (la de `publishers`). Un mismo número de archivos no implica el mismo catálogo: ver el
  encabezado `Catálogo: …` (§2.4) para comparar ejecuciones.
- **R13 Contraste con el estado actual (`--contrastar`, opcional, solo lectura; para la tanda C de §8).** Solo con
  `--carpeta`. Por cada nombre se busca **sin escribir** su fila por `files.file_path = carpeta/nombre` y, si tiene
  `issue_id`, su `(series_id, issue_id)`. No clasifica nada por el aspecto del nombre (la clasificación de historias
  complementarias queda fuera, §9): se separa **solo por el estado en la BD**.

  | Grupo | Contador | Regla |
  |---|---|---|
  | Con vínculo actual | `vinculados_actuales` | la fila tiene `issue_id` |
  | | `vinculado_reproduce` | el piloto resuelve y su destino `(serie, número)` es el del vínculo |
  | | `vinculado_contradice_serie` | resuelve a otra serie |
  | | `vinculado_contradice_numero` | misma serie, otro número |
  | | `vinculado_sin_resolver` | el piloto no ofrece destino (abstención, error, recopilatorio, retención, etc.) |
  | Pendientes (fila sin `issue_id`) | `pendientes_actuales` | |
  | | `pendiente_con_destino` | el piloto ofrece `(serie, número)` con número en el catálogo |
  | | `pendiente_serie_sin_numero` | `CANDIDATA` con `sin_numero_en_catalogo` |
  | | `pendiente_sin_destino` | cualquier otro |
  | Sin fila | `sin_fila` | no hay fila en `files` para esa ruta |

  Mutuamente excluyentes y exhaustivas (`total = vinculados_actuales + pendientes_actuales + sin_fila`; dentro de cada grupo,
  la suma de sus tres/cuatro contadores). Lee `files` e `issues` por `SELECT`; no escribe.

  **Qué mide el contraste (consideración del PO).** Reproducir un vínculo existente mide **concordancia con el catálogo**,
  no acredita que ese vínculo sea correcto: un vínculo erróneo que el piloto «reproduce» cuenta en `vinculado_reproduce`.
  Todo informe que genere `--contrastar`, o que se redacte a partir de él, lo dice así («concuerda con el catálogo», nunca
  «es correcto»), y `vinculado_contradice_*` señala **discrepancias a revisar**, no errores del catálogo ni del piloto.

## 3. Equivalencia con el importador: qué se afirma y qué no

Se afirma **equivalencia de las señales que salen del nombre y de la ruta**: para todo archivo cuya lectura coincide con la
del parseo (`(i.titulo, i.numero) == (parsed.series, parsed.issue_number)`), el piloto llama a `decide()` con **los mismos
argumentos** que el importador (se prueba espiando `decide`, C6). No se afirma equivalencia en:
1. `strong_candidate`/ComicInfo (§1.2.1);
2. el estado de la biblioteca durante una importación real (§1.2.2);
3. las **lecturas propias** (lectura del piloto distinta de la del parseo): el importador usaría la del parseo; el piloto
   explora otra a propósito. D4 modificada: no solo se **cuentan** (`lecturas_propias`), sino que se mide **cuántas
   cambian el resultado** y cómo (R1c), para cuantificar el efecto real de las interpretaciones alternativas antes de
   plantear su evaluación conjunta.

Por eso el informe imprime los contadores de exposición de §2.4 (claves compartidas, señales propias, lecturas propias y su
desglose): dicen **cuánto de lo medido** está expuesto a cada diferencia, sin necesidad de ejecutar el código antiguo.

## 4. Criterios de aceptación y pruebas (una prueba con nombre por criterio)

Todas puras o con `decidir`/`matcher` simulados (FakeSession), salvo C20b, C34 y C35 (Postgres real, marcadas skip sin
`TEST_DATABASE_URL`, base cuyo nombre lleva «test»). Tandas: **1** pura (C3, C8–C12, C14–C16, C19, C25a, C26),
**2** con `decide()` espiado/simulado (C1, C2, C4–C7, C13, C17, C18, C21, C25b–d, C27–C32, C36), **3** CLI (C20a, C22–C24, C25e, C33, C37), **4** Postgres real (C20b, C34, C35).

| | Criterio | Prueba |
|---|---|---|
| C1 | **Regresión de la colisión (prevalece el último).** Dos archivos de la misma carpeta con igual título y número y distinto año reciben **su** decisión; con la caché antigua el **primero** recibiría la decisión del **último**. Se prueba también con el orden inverso | `test_clave_de_decision_incluye_el_archivo_no_solo_titulo_y_numero` |
| C2 | Dos archivos con igual título/número/año y **distinto nombre** reciben decisiones independientes (`clave_de_coleccion` depende del nombre) | `test_mismo_titulo_numero_y_anio_distinto_nombre_decisiones_independientes` |
| C3 | `evaluar` falla (`ValueError`) si se le pide la decisión de una lectura no precalculada; el mensaje no contiene nombres ni rutas | `test_evaluar_rechaza_una_decision_que_no_corresponde_a_la_lectura` |
| C4 | El CLI y `evaluar` eligen la lectura con la **misma** función (`lectura_de`); el CLI no llama a `interpretar(...)[:1]` | `test_cli_y_evaluar_comparten_la_lectura_evaluada` (estática) |
| C5 | El módulo del piloto y el servicio **no llaman a `.decide(` directamente**: solo vía `decidir_por_nombre` | `test_el_piloto_no_llama_a_decide_ni_construye_sus_argumentos` (estática) |
| C6 | **Equivalencia de señales.** Para una batería sintética (anual, especial, tomo/omnigold, «Vol 2», serie alternativa «A - B», prefijo de cohorte, número = volumen), los kwargs que recibe `decide()` desde el piloto son **idénticos** a los que recibe desde `parsear_nombre` + `decidir_por_nombre` (el camino del importador) | `test_senales_de_decide_del_piloto_equivalen_a_las_del_importador` |
| C7 | El año que recibe `decide()` es `parsed.year`, no el de la carpeta que añade `interpretar` (`i.anio` solo se muestra) | `test_el_anio_de_carpeta_no_llega_a_decide` |
| C8 | El piloto interpreta el nombre **efectivo** (sin prefijo de cohorte) con `parsed` del importador; `Veredicto.nombre` es el original | `test_se_interpreta_el_nombre_sin_prefijo_de_cohorte_y_se_informa_el_original` |
| C9 | `interpretar(nombre)` sin `parsed` se comporta como en BL-INT1–3 | las pruebas de BL-INT1–3, intactas (excepto el cambio mecánico de firma de `decidir`, D2) |
| C10 | `generadas` cuenta antes del recorte por `K_MAXIMO`, con la `ILEGIBLE` sintética incluida | `test_lectura_registra_cuantas_se_generaron_antes_del_tope` |
| C11 | Motivos de descarte `empate`, `no_elegida`, `limite`, sin doble cuenta; se selecciona **solo** `elegidas[0]` (ejemplo de R6: 4 sueltos en empate → `g=5, c=3, s=1, q=0, empate=2, limite=2`) | `test_motivos_de_descarte_de_las_formas_y_solo_se_selecciona_la_primera` |
| C12 | **Registrar no cambia decisiones**: sobre el banco sintético, veredicto y destino por archivo son idénticos con y sin el registro | `test_registrar_formas_no_cambia_ningun_veredicto` |
| C13 | Cada `MotivoAbstencion` se reconoce a partir de un `MatchResult` sintético con las notas **literales** del matcher (sin_serie ×3, ambigua ×2, falta_numero, contradiccion ×3) | `test_motivo_de_abstencion_por_cada_nota_del_matcher` |
| C14 | Una nota desconocida → `sin_clasificar`, nunca otro motivo ni `error_evaluacion` | `test_nota_desconocida_es_sin_clasificar` |
| C15 | `abstencion` (total) = suma de los cinco motivos; sin cambio para quien lea solo `abstencion` | `test_abstencion_total_es_la_suma_de_los_motivos` |
| C16 | `huecos_de_carpeta` da lo mismo con cualquier orden de los archivos en un empate de títulos (R11) | `test_huecos_no_dependen_del_orden_en_un_empate_de_titulos` |
| C17 | **Independencia del orden.** Barajando con 20 semillas el orden de los nombres de una carpeta y el de las carpetas, el veredicto **por archivo** (mapeado por nombre) y el informe agregado son idénticos | `test_el_orden_de_archivos_y_carpetas_no_altera_los_resultados` |
| C18 | Con `--banco`, carpetas y nombres salen en orden alfabético (ordinales de `--detalle` estables ante filas reordenadas) | `test_banco_se_ordena_igual_que_carpeta` |
| C19 | Textos de §2.4 exactos (incluidos los tres textos aprobados de D6 y el de D10), ≤ 20 palabras, sin vocabulario prohibido | `test_textos_de_abstencion_y_registro_exactos_y_sin_terminos_prohibidos` |
| C20a | El informe imprime el bloque de §2.4 en el orden indicado, una línea de abstención por motivo presente, y las tres líneas de «formas» siempre | `test_consola_imprime_motivos_de_abstencion_y_registro_de_formas` |
| C20b | Con Postgres real, el veredicto de un archivo no cambia al insertar las series del catálogo en dos órdenes distintos (caracteriza H1; si revela dependencia, `xfail(strict=True)` con el motivo y se anota en §9) | `test_orden_de_insercion_de_series_no_cambia_el_veredicto_pg` |
| C21 | Toda nota de `UNSORTED` que escribe `core/matcher.py` empieza por un prefijo de la tabla de R7 | `test_todas_las_notas_unsorted_del_matcher_estan_clasificadas` (estática) |
| C22 | `--detalle` añade `motivo=`/`formas=`/`coincidencia=` y sigue sin nombres, rutas ni textos | `test_detalle_con_motivo_formas_y_coincidencia_sin_nombres` |
| C23 | Informe agregado nuevo: solo contadores, sin nombres ni rutas | `test_informe_agregado_bl_int4_sin_nombres_ni_rutas` |
| C24 | Sigue siendo solo lectura: `READ ONLY` + `ROLLBACK`, no abre ficheros, no existen `--aplicar`/`--deshacer`; una escritura intentada falla | `test_piloto_sigue_siendo_solo_lectura` |
| C25a | **D4: la comparación clasifica cada lectura propia en una sola casilla** (tabla de casos: solo piloto, solo importador, serie distinta, número distinto —con `issue_id` ambos `None` y números «38b» frente a «38»—, coincidente con destino, coincidente sin destino) y se cumple el invariante de R1c | `test_comparacion_de_lecturas_clasifica_cada_caso_en_una_sola_categoria` |
| C25b | El resultado diagnóstico **no influye** en el veredicto ni en el destino: igual con el diagnóstico simulado a cualquiera de las cinco clases | `test_el_resultado_diagnostico_no_influye_en_el_veredicto` |
| C25c | Sin lectura propia no hay consulta diagnóstica (se espía `decide()`: una llamada por archivo numerado, dos por lectura propia) | `test_sin_lectura_propia_no_hay_consulta_diagnostica` |
| C25d | Si el diagnóstico falla, la lectura cuenta en `comparacion_no_posible`, el archivo **no** es `error_evaluacion` y el veredicto no cambia | `test_diagnostico_fallido_cuenta_comparacion_no_posible_sin_afectar_al_veredicto` |
| C25e | Las seis líneas de lecturas propias de §2.4: texto exacto, solo si > 0 | `test_consola_de_lecturas_propias_texto_exacto` |
| C26 | **Formas que cuadran:** `g = s + empate + no_elegida + limite`, `s = 1`, `q ≤ s`, `c ≤ g`, sobre el banco y casos límite | `test_formas_generadas_conservadas_seleccionadas_consultadas_y_descartadas_cuadran` |
| C27 | Una forma `ILEGIBLE` (o `RECOPILATORIO`, `SIN_NUMERO`) se **selecciona pero no se consulta**: `formas_consultadas` es igual al nº de llamadas espiadas a `decide()` (diagnósticas aparte) | `test_forma_ilegible_se_selecciona_pero_no_se_consulta_al_matcher` |
| C28 | `CANDIDATA` con `issue_id=None`: texto aprobado, **veredicto y destino sin cambios**, y la línea «Se puede organizar» no la cuenta | `test_candidata_sin_numero_no_dice_que_se_puede_organizar_y_conserva_su_destino` |
| C29 | Una excepción de `decide()` produce `error_evaluacion` (no `abstencion`, no `sin_clasificar`), con el texto aprobado y sin nombre ni ruta | `test_excepcion_de_decide_es_error_evaluacion_y_no_abstencion` |
| C30 | Error **recuperable**: tras un error SQL simulado en un archivo, los siguientes se evalúan (el `SAVEPOINT` se deshace) y la salida es 0 | `test_error_recuperable_continua_con_savepoint_y_sale_con_cero` |
| C31 | Error **irrecuperable** (conexión invalidada o `ROLLBACK` del `SAVEPOINT` fallido): informe con lo comprobado, línea INCOMPLETA, `sin_comprobar` correcto y salida 2 | `test_conexion_perdida_marca_la_medicion_incompleta_y_sale_con_dos` |
| C32 | `archivos_evaluados = total − error_evaluacion` y la línea «Se han comprobado {ok} de {total} archivos.» | `test_el_informe_distingue_archivos_comprobados_de_fallos_tecnicos` |
| C33 | **Instantánea:** la **primera** sentencia que ejecuta el piloto es exactamente `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY` y la sesión termina en `ROLLBACK` | `test_el_piloto_fija_repeatable_read_y_read_only_como_primera_sentencia` |
| C34 | **Instantánea real (Postgres):** dentro de la transacción `SHOW transaction_isolation` = `repeatable read` y `transaction_read_only` = `on`; si otra conexión confirma una serie nueva a mitad de la medición, los archivos posteriores **no** la ven; un `INSERT` falla | `test_instantanea_estable_ante_cambios_concurrentes_pg` |
| C35 | **Savepoint real (Postgres):** un error SQL dentro de un `SAVEPOINT` no inutiliza la transacción `REPEATABLE READ, READ ONLY`; la consulta siguiente funciona | `test_savepoint_tras_error_sql_no_inutiliza_la_transaccion_pg` |
| C36 | **Contraste (`--contrastar`):** cada nombre cae en una sola casilla de R13 (vinculado ×4, pendiente ×3, sin fila); suman el total; sin nombres ni rutas; solo `SELECT` | `test_contraste_clasifica_cada_archivo_una_sola_vez_y_no_escribe` |
| C37 | El encabezado `Catálogo: {s} series, {i} números, {f} archivos.` imprime recuentos de la instantánea; sin nombres | `test_cabecera_con_recuentos_del_catalogo` |

**Rojo acreditado en la PR del `test:`:** C1, C2, C6, C7, C17 (variante con orden de `huecos`) y C33 fallan hoy por la razón
esperada: caché por `(titulo, numero)` con **asignación incondicional (gana el último)**, señales ausentes, año de carpeta,
`most_common` y `SET TRANSACTION READ ONLY` sin aislamiento. C1 y C6 se escriben **primero** con el código de c907df27, para
que el rojo demuestre el mecanismo y no una suposición; el rojo de C1 debe mostrar que el **primer** archivo recibe la
decisión del **último**.

## 5. Orden de procesamiento (item 5): qué se verificó

| Posible dependencia del orden | Hallazgo en c907df27 | Tratamiento |
|---|---|---|
| Orden de archivos dentro de la carpeta | **Con la caché antigua, sí:** prevalece la decisión del último archivo con la misma clave (§1.1), y «último» depende del orden de entrada. Con R3 cada archivo tiene su decisión y `evaluar` procesa en orden de entrada conservándolo en la salida. `COPIA_DISTINTA` agrupa por `(series_id, issue_id or numero)` y compara conjuntos: no depende del orden | R3, C1, C17 |
| `huecos_de_carpeta` | `most_common(1)` desempata por inserción | **Se arregla aquí** (R11, C16): es código del piloto |
| Orden de carpetas / filas del banco | Con `--banco` el orden es el del JSON | **Se arregla aquí** (R10, C18) |
| Orden de inserción de las series en la BD | La consulta exacta (`matcher.py:309-316`) no lleva `ORDER BY`; con un solo acierto exacto no hay efecto, y con varios entran todos en `tied` (score 1.0), que se resuelve por `_desempatar_por_carpeta`/`_por_numero` o va a `UNSORTED` con la lista de candidatos en orden arbitrario (solo afecta al orden de `candidates`) | Se mide (C20b); sin cambio |
| **`ORDER BY score DESC LIMIT 5` sin desempate** (`matcher.py:322-329`) | Si más de 5 series tienen la misma similitud en el corte, Postgres decide cuáles entran por orden físico/plan, no por ningún criterio; puede cambiar si un empate (`abs(diff) < 0.05`, `:579`) existe o no | **Hallazgo H1, no entra aquí** (D7, aprobada) |
| Estado del catálogo durante la medición | Con `READ COMMITTED` (por defecto) una actualización concurrente puede verse a mitad de la medición | **Se arregla aquí** (R14, C33–C34) |

**Por qué H1 no entra.** (1) `matcher.py` es producción: añadir `, id` (o `title`) al `ORDER BY` cambia qué candidatos ve el
importador, `reclasificar_pendientes`, `vinculos_dudosos` y `desvinculacion_lote` en cada ciclo; eso exige su propia
historia con medición en la Pi (CLAUDE.md §13: toca el ciclo de búsqueda), no un efecto lateral de un CLI. (2) El piloto es de
solo lectura y su misión aquí es **informar fielmente** lo que `decide()` hace hoy, incluido su indeterminismo; arreglarlo en
el piloto ocultaría un comportamiento real del importador. (3) Alcance de H1 acotado: exige ≥ 6 candidatos fuzzy con
puntuación idéntica en el corte; con catálogos pequeños es improbable, y C20b lo comprobará con datos sintéticos antes de
afirmar nada. La historia futura debería poner `ORDER BY score DESC, title, id` (propuesta, sin decidir).

## 6. Casos sintéticos (confirmados por el PO sobre c907df27; **NO acreditados**)

Se confirmaron a mano; ninguno tiene prueba de regresión todavía. Esta historia **no los arregla** (§9). Se listan para que
la historia que corresponda los acredite con su prueba.

| Nombre sintético | Resultado hoy | Historia candidata |
|---|---|---|
| `X-Men #38b.cbr` | 38b | parser |
| `X-Men #38 b.cbr` | 38 (la «b» se pierde) | parser |
| `07 Catwoman Vol 02.cbz` | `ILEGIBLE`, alternativas 2 y 7 | parser / pista de cohorte / **evaluación conjunta** |
| `Serie 3 de 12.cbz` | `ILEGIBLE`, alternativas 12 y 3 | parser («N de M» = número de total) / evaluación conjunta |
| `Serie [Traducción aficionados] [Grupo] 5.cbz` | `Escaneo` (la última etiqueta manda, `interpretaciones.py:170`) | etiquetas |
| `Serie [Grupo] [Traducción aficionados] 5.cbz` | Traducción de aficionados | etiquetas |

(Los dos últimos son el mismo nombre con las etiquetas en orden inverso; el resultado depende del orden de los corchetes.)
Los de `ILEGIBLE` con alternativas son justo los que el registro de R5–R6 (`empate`) hará visibles, y los de «38b» frente a «38» los que
`numero_distinto` y `candidata_sin_numero_en_catalogo` harán medibles.

## 7. Qué mediciones anteriores pudieron verse afectadas

Dos efectos, por separado: **(A) caché** (solo veredictos que llaman a `decide()`: `NUMERADO`; `RECOPILATORIO`, `SIN_NUMERO` e
`ILEGIBLE` salen antes, `interpretaciones.py:316-321`; con la asignación incondicional, el efecto es que **gana el último**
archivo con la misma clave) y **(B) señales** (§1.2). «Expuesta» = *podría* haber cambiado; no hay evidencia de que cambiara.
Esa evidencia solo la da repetir. Los nombres de las carpetas figuran en la autorización del operador, no en el repositorio:
aquí se usan sus tandas (§8).

| Medición | Archivos | Veredictos que usan `decide()` | (A) Caché | (B) Señales | ¿Repetir? |
|---|---|---|---|---|---|
| Tanda A: las cuatro carpetas originales (8 + 11 + 13 + 6) | 38 | 32 (los 6 `RECOPILATORIO` no) | Ver filas siguientes | Ver filas siguientes | **Sí** |
| – 1.ª carpeta (8 `CANDIDATA`) | 8 | 8 | Expuesta si repite título+número con distinto año/nombre | Expuesta (anual, volumen, formato, cohorte) | Sí |
| – 2.ª («(Panini)» en carpeta superior; 11 `EDICION_POR_CONFIRMAR` con BL-INT3) | 11 | 11 | Expuesta | Expuesta; además el veredicto depende de la serie que `decide()` devolvió | **Sí** (la conclusión de BL-INT3 descansa en ella) |
| – 3.ª (6 copia, 6 retenida, 1 candidata) | 13 | 13 | **La más expuesta**: las «copias» son por definición el mismo título y número con distinto archivo | Expuesta | **Sí** |
| – 4.ª (6 `RECOPILATORIO`) | 6 | ninguno | **No** | Solo por el parseo con carpeta/contexto (R2): puede cambiar la lectura, no la decisión | Sí, como control barato (se espera igual) |
| Tanda B: carpeta española de 28 | 28 | los que sean `NUMERADO` | Expuesta | Expuesta | **Sí**; hoy sin línea base con BL-INT2/3 (BL-INT3 §4: «sin medir») |
| Tanda C: carpeta de 49 (X-Men 1963) | 49 | **no verificable** desde el repo: la medición no está registrada en c907df27 | A confirmar con el contador de §2.4 | A confirmar | **Sí**, con **línea base nueva** (§8: el catálogo ya no es el de la primera medición) |
| Banco sintético de BL-INT1/2/3 | ≥ 300 | usa `decidir` inyectado (`tests/_banco_interpretaciones.py:77-83`), no pasa por el CLI | **No** | **No** | No; solo el cambio mecánico de firma de `decidir` (D2) |

Las medidas de la biblioteca real citadas en otras historias (por ejemplo la comparación «antes/después» de BL-INT3 §4)
mantienen su validez **como medición de ese CLI**, no como predicción del importador. BL-INT4 no las invalida: las
**recalibra** con una línea base fiel.

## 8. Cómo se medirá (D9 modificada)

1. **Banco sintético ampliado** (tandas 1–3 de pruebas): se añaden filas de colisión (mismo título y número, distinto año; mismo
   título, número y año, distinto nombre), de cada señal (anual, especial, formato, volumen, serie alternativa, cohorte), de
   cada motivo de abstención, de lectura propia (las seis casillas de R1c) y de fallo técnico. Condición dura:
   C1/C2/C6/C12/C17/C25a/C26 en verde; **0** cambios de veredicto atribuibles al registro (C12) ni al diagnóstico (C25b).
2. **Postgres de pruebas** (C20b, C34, C35, con `TEST_DATABASE_URL`; `bd_efimera()` si hace falta).
3. **Tres tandas independientes en la Pi — solo lectura y solo contadores.** Esta especificación **no autoriza ninguna
   ejecución**. **Cada tanda requiere la confirmación expresa del operador, por separado**; una no habilita la siguiente:
   - **Tanda A:** las cuatro carpetas originales (38 archivos de referencia). Repetición y análisis de diferencias.
   - **Tanda B:** la carpeta española de 28 archivos. Repetición independiente.
   - **Tanda C:** la carpeta de 49 archivos (X-Men 1963). **Caso especial** (más abajo).
4. **Criterio de atribución (todas las tandas).** Para atribuir un cambio a BL-INT4, la comparación correcta es ejecutar el CLI
   **anterior** (c907df27, desde un checkout aparte, sin tocar el despliegue) y el **nuevo** sobre el **mismo estado actual
   del catálogo**, uno tras otro en la misma confirmación del operador, y comparar los **recuentos `Catálogo: …`** del
   encabezado (§2.4) de las dos salidas; si difieren, se repite. **Se aplica a toda carpeta cuyos vínculos o metadatos hayan
   cambiado desde su primera medición**: la primera medición histórica es contexto, no comparador. Cualquier cambio de
   veredicto se explica con un mecanismo (caché, una señal concreta, lectura propia: R1c) o se trata como fallo. Si la
   población de una carpeta cambió, se anota y no se compara como la misma (criterio de BL-INT2 §7).
5. **Tanda C: dos grupos.** Estado comunicado por el PO (no verificado desde el repo): 49 archivos físicos; ya existe serie
   propia; 29 números registrados; 29 archivos vinculados; 20 `b` siguen pendientes (12 con principal en la serie, 8
   sin él). Una mejora frente a las 49 abstenciones originales **podría deberse solo a haber creado la serie y sus números**,
   no a BL-INT4: por eso la atribución usa el punto 4 y no la medición histórica. Se ejecuta con `--contrastar` (R13):
   - **Grupo 1, los 29 vinculados** (`vinculados_actuales`): cuántos **reproduce** (`vinculado_reproduce`), cuántos
     **contradice** (`vinculado_contradice_serie`/`_numero`) y cuántos **deja sin resolver** (`vinculado_sin_resolver`).
   - **Grupo 2, los 20 pendientes** (`pendientes_actuales`): qué interpreta (forma elegida y `numero_distinto`), a cuántos
     intenta asociar a una serie con destino (`pendiente_con_destino`), cuántos quedan en «serie candidata, falta el número»
     (`pendiente_serie_sin_numero`) y cuántos sin destino (`pendiente_sin_destino`). **La herramienta no clasifica «con
     principal / sin principal»** (clasificación automática de historias complementarias, fuera de alcance, §9): el
     operador contrasta a mano los totales con la partición conocida de 12 y 8. Si `vinculados_actuales ≠ 29` o
     `pendientes_actuales ≠ 20`, se anota y no se compara.
   **Lectura de los resultados (consideración del PO):** que el piloto reproduzca un vínculo existente mide
   **concordancia con el catálogo**, no que el vínculo sea correcto; el documento de medición lo redacta así.
6. **Informe:** solo contadores y ordinales; sin nombres, rutas ni títulos. Los resultados van a un documento de medición
   aparte (como `ia-medicion-cola-…`), no a esta especificación. Una medición INCOMPLETA (R15c) no se archiva como resultado.

## 9. Fuera de alcance y hallazgos

**Fuera de alcance (expreso, por decisión del PO):**
- **F1. Evaluación conjunta de varias interpretaciones.** Esta historia **solo registra** cuántas formas hay y por qué no se
  consultan; **no cambia qué forma se evalúa**. Evaluar varias (p. ej. `07 Catwoman Vol 02` o `Serie 3 de 12`, hoy `ILEGIBLE`
  con dos alternativas) cambia decisiones del motor y exige su historia, su benchmark (CLAUDE.md §13) y su medición. El
  registro de R5–R6 y la comparación de R1c son su línea base.
- **F2. Nuevas reglas del parser** (`parse_comic_filename`, etiquetas, «38b»…).
- **F3. Cambios en el matcher de producción** (`decide()`, `core/matcher.py`, incluido H1) y en `importer.py`.
- **F4. Clasificación automática de historias complementarias** (números con letra, «con principal/sin principal»): el
  contraste de R13 separa **solo por el estado en la BD**.
- **F5. Modificaciones del esquema** y de las migraciones.
- **F6. Cambios en la política de traducciones** (BL-INT1 D2/D8).
- **F7. Integración con el agente de IA** (ADR 0031/0032).
- F8. Abrir archivos para cerrar la diferencia de ComicInfo (BL-INT1 C15); pantalla en «Por revisar» (BL-INT1 D6): solo consola.

**Hallazgos para otras historias (candidatas, sin diseñar):**
- **H1.** `ORDER BY score DESC LIMIT 5` sin desempate (`matcher.py:327-328`): propuesta `, title, id`; historia propia con medición.
- **H2.** Los casos de parseo/etiquetas de §6 (`38b`, `38 b`, `07 … Vol 02`, `N de M`, orden de etiquetas): parser,
  etiquetas y evaluación conjunta; cada uno con su prueba de regresión.
- **H3.** `COPIA_DISTINTA` con `issue_id=None` conserva su texto; decidir si merece el mismo tratamiento que la `CANDIDATA`.
- **H4.** `ComicInfo` queda fuera de la equivalencia (§3).

## 10. Riesgos

- **Cambiar la firma de `evaluar`** (`decidir(nombre, i)`) toca 11 usos en `tests/test_interpretaciones*.py` y
  `tests/_banco_interpretaciones.py`: cambio mecánico, en el commit `test:`, sin alterar ninguna aserción (C9).
- **Clasificar por prefijo de nota** es frágil si alguien reescribe una nota del matcher: lo cubre C21 (falla en CI) y el
  fallback `sin_clasificar` hace que un cambio no se esconda.
- **Coste de consultas.** El CLI **ya** llama a `decide()` una vez por archivo numerado antes de sobrescribir la caché
  (§1.1), así que **quitar la caché no añade consultas**. Las que suben son las **diagnósticas** de R1b (una más por lectura
  propia, solo cuando difiere del parseo) y la sobrecarga de un `SAVEPOINT` por consulta. Se mide el tiempo en la primera
  tanda de la Pi; una carpeta de 5.000 nombres ya se procesa por lotes (BL-INT1 §5).
- **`REPEATABLE READ` retiene la instantánea** mientras dura la medición: es una transacción larga de solo lectura, sin
  bloqueos de escritura sobre otras sesiones, pero retrasa la limpieza de filas muertas en ese rato. Aceptable en una
  ejecución manual de minutos (D9); no se usa en ningún camino automático.
- **Mostrar más contadores** puede leerse como «más fallos»: los de exposición son **cotas** («podría haber cambiado»), no
  fallos; el texto de §2.4 lo dice sin vocabulario técnico.
- **La equivalencia afirmada es parcial** (§3): se dice en la propia salida (líneas de lecturas propias) y aquí.
- **Un diagnóstico (R1b) que se confunda con el veredicto:** C25b lo prueba por construcción (el diagnóstico solo llega a los
  contadores, nunca a `Veredicto`).

## 11. Decisiones del PO

| | Decisión | Resolución |
|---|---|---|
| D1 | ¿Historia nueva o enmienda de BL-INT1/2/3? | **Aprobada tal como estaba:** BL-INT4 nueva (§0) |
| D2 | Firma de `evaluar`: `decidir(nombre, i)`, con cambio mecánico en 11 usos de pruebas | **Aprobada tal como estaba** |
| D3 | Reutilizar `parsear_nombre` + `decidir_por_nombre` (servicio `decision_interpretacion.py` solo envuelve) | **Aprobada tal como estaba** |
| D4 | Lectura propia del piloto combinada con las demás señales del parseo | **Aprobada con cambios:** además, en modo diagnóstico, el resultado de `decidir_por_nombre` con el `parsed` original, **sin influir** en el veredicto (R1b); contadores `lecturas_propias`, `decisiones_coincidentes`, `serie_distinta`, `numero_distinto`, `solo_piloto_resuelve`, `solo_importador_resuelve` con reglas excluyentes (R1c) y pruebas C25a–e |
| D5 | Motivos de abstención por prefijo de nota + `motivo_revision`, sin tocar el matcher | **Aprobada tal como estaba** (C21 y `sin_clasificar`) |
| D6 | Cinco motivos y «formas de leer» | **Aprobada con cambios:** textos de `sin_serie`, `falta_numero` y `candidata_sin_numero_en_catalogo` fijados por el PO (§2.3–2.4); cifras separadas generadas / conservadas / seleccionadas / consultadas / descartadas por empate o límite (R5–R6); se corrige `evaluadas=1` |
| D7 | `ORDER BY` del matcher: hallazgo H1 en otra historia | **Aprobada tal como estaba** |
| D8 | Orden alfabético también con `--banco` y desempate determinista en `huecos_de_carpeta` | **Aprobada tal como estaba** |
| D9 | Repetición en la Pi en tres tandas independientes, cada una con confirmación | **Aprobada con cambios:** tandas A (38), B (28) y C (49, línea base nueva); atribución comparando CLI anterior y nuevo sobre el **mismo estado actual del catálogo**; tanda C en dos grupos con `--contrastar` (§8) |
| D10 | Fallo de `decide()` | **Aprobada con cambios:** `error_evaluacion` (texto «No se ha podido comprobar este archivo.»), distinto de `sin_clasificar`; informe con comprobados y fallos; recuperable continúa; irrecuperable = INCOMPLETA, salida 2 (R15) |
| K1 | Corrección: la caché conserva el **último** resultado | **Incorporada** (§1.1, C1, §5, §7, §10) |
| K2 | Corrección: instantánea `REPEATABLE READ` + `READ ONLY` | **Incorporada** (R14, C33–C35) |

## 12. Cómo se trabaja: SDD + TDD

1. **`spec:`** esta PR (commits de especificación). Nada de código ni pruebas hasta que el PO dé el visto bueno final al SHA
   de esta versión.
2. **`test:`** las pruebas de §4 fallan por la razón esperada y el rojo se acredita en la PR (C1, C2, C6, C7, C17, C33 escritos
   primero contra c907df27). Incluye el cambio mecánico de firma (D2) sin tocar aserciones.
3. **Implementación mínima** hasta el verde, sin comportamiento fuera de esta especificación: `services/decision_interpretacion.py`,
   `core/interpretaciones.py` (`Lectura`, `lectura_de`, `parsed`, formas, motivos, `V.ERROR_EVALUACION`, `informe_agregado`),
   `cli/interpretar.py` (instantánea, `SAVEPOINT`, `--contrastar`, salida 2).
4. **`refactor:`** con todo en verde. Si código y especificación divergen, se cambia primero la especificación (con revisión).
5. La suite se ejecuta también con `--basetemp` en el mismo dispositivo que `/` (CLAUDE.md §8) y, para C20b/C34/C35, con
   `TEST_DATABASE_URL`.
6. Al cerrar la historia: `docs/BACKLOG.md` a «Hecho» con la nota del mecanismo; este documento se actualiza con los
   contadores reales de las tandas que el operador autorice.
