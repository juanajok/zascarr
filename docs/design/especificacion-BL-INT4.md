# Especificación BL-INT4 — Fidelidad del piloto de interpretación y trazabilidad de las decisiones del matcher

> **Estado:** BORRADOR para revisión del PO (D1–D10 sin aprobar). Orden SDD: `spec:` → `test:` rojo → implementación mínima → `refactor:`.
> **ID:** BL-INT4 propuesto. **Continúa:** [BL-INT1](especificacion-BL-INT1.md), [BL-INT2](especificacion-BL-INT2.md), [BL-INT3](especificacion-BL-INT3.md).
> **Código verificado en:** `origin/main` = `c907df27e9dbf21589ce4a7ee2203ec8a4aa0be8` (`git grep`/`git show` sobre ese SHA; las líneas citadas son de él).
> **Datos:** nombres sintéticos; de la biblioteca real, solo cifras agregadas y ordinales. **Esta PR es solo la especificación: no hay código ni pruebas.**

## 0. ¿Historia nueva?

**Sí.** BL-INT1/2/3 son reglas del *motor de interpretación* (qué se lee, qué editorial se reconoce, qué se concluye de ella).
BL-INT4 no cambia ninguna regla: corrige **el instrumento** —el CLI que alimenta ese motor con `decide()`— y añade
**trazabilidad**. Si el instrumento era infiel, las cifras de BL-INT1/2/3 en la biblioteca real se pueden haber visto
afectadas (§7) sin que sus reglas estén mal. Mezclarlo con ellas ocultaría qué medición pertenece a qué.

**Qué NO se toca (R0):** `SeriesMatcher.decide()`, `core/matcher.py`, `services/importer.py` (`parsear_nombre`,
`decidir_por_nombre`), `parse_comic_filename`, el esquema, las migraciones. El piloto sigue siendo **solo lectura**:
`SET TRANSACTION READ ONLY` y `ROLLBACK`, sin abrir ficheros (BL-INT1 C15). Sin dependencias nuevas.

## 1. Problema (verificado en c907df27)

### 1.1 La caché del CLI pisa archivos distintos

`cli/interpretar.py:93-101`: por carpeta, `cache[(i.titulo, i.numero)] = await matcher.decide(...)` y después
`decidir=lambda i, cache=cache: cache[(i.titulo, i.numero)]` (`:102-103`). La clave es un **subconjunto** de lo que
`decide()` consume: dos archivos de la misma carpeta con el mismo título y número pero distinto año, o distinto nombre de
archivo, comparten una sola decisión (la del primero que se procesó).

Qué lee `decide()` además de título y número, tal como el CLI se lo pasa hoy:
- el **año** (`extractor` devuelve `(titulo, numero, anio)`, `cli:101`; `find_series` lo usa para desambiguar ±1,
  `matcher.py:359-369`);
- el **nombre del archivo** (`triage.path.name`, `matcher.py:668-690`: `clave_de_coleccion(nombre)` frente a los archivos
  que ya cuelgan del número) y los **ancestros del path** (`_volumen_en_carpeta`, `:723-734`; `parent.name` para
  desempatar, `:584,:589`).

**Mecanismo** (para la prueba de regresión): una clave que omite una entrada de la función cacheada. Ejemplo sintético:
«Serie Alfa #5 (1990).cbz» y «Serie Alfa #5 (2005).cbz» en la misma carpeta, catálogo con dos series «Serie Alfa» de años
1990 y 2005: el segundo archivo recibe la serie de 1990.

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

**Diferencias que esta historia NO puede cerrar** (se declaran, no se ocultan; R9):
1. **ComicInfo (capa 0).** Equipararla exigiría abrir los archivos, que BL-INT1 C15 prohíbe en el piloto. Los archivos con
   `strong_candidate` en el importador pueden decidir distinto; el piloto no sabe cuáles.
2. **Estado de la biblioteca durante la importación.** El importador inserta según avanza: `_resolve` compara el nombre con
   los archivos que ya cuelgan del número (`matcher.py:668-690`). El piloto, de solo lectura, ve la biblioteca **tal como
   está al empezar**. Un lote que el importador procesaría en otro orden puede, en producción, frenarse en el segundo
   archivo («ya tiene archivos con otro título») y en el piloto no.

### 1.3 Lo que hoy no se ve

- `interpretar()` devuelve hasta `K_MAXIMO = 3` lecturas (`interpretaciones.py:22,218,219`) y `evaluar` usa solo
  `interpretar(...)[0]` (`:315`); el CLI precalcula solo `[:1]` (`cli:96`). Ni cuántas se generaron, ni cuántas se evaluaron,
  ni por qué se descartaron queda registrado. El recorte por `K_MAXIMO` tampoco deja rastro del número real de lecturas.
- Todo lo que `decide()` no vincula se cuenta como `V.ABSTENCION` (`:324-325`), con un único texto «No hay una serie clara
  para este archivo.» (`:276`): sin serie, empate, número ausente en la serie y guardas (volumen, colección contaminada) son
  indistinguibles en el informe.
- No hay ninguna prueba de que el resultado no dependa del orden (§5).

## 2. Contrato

### 2.1 Una decisión por archivo, con las señales del importador (R1–R4)

- **R1 Servicio único.** Módulo nuevo `services/decision_interpretacion.py` (capa services: fuente única, CLAUDE.md §3.1.1).
  Expone:

  ```python
  async def decidir_interpretacion(
      matcher: SeriesMatcher, ruta: Path, i: Interpretacion,
      parsed: ParsedComicName) -> MatchResult
  ```

  Llama **solo** a `importer.decidir_por_nombre` (sin reimplementar su mapeo de argumentos). Si `(i.titulo, i.numero)`
  coincide con `(parsed.series, parsed.issue_number)` pasa `parsed` tal cual; si no (lectura propia del piloto, D4) pasa
  `dataclasses.replace(parsed, series=i.titulo, issue_number=i.numero)`: **solo** título y número; el resto de señales y el
  año son los del parseo del importador. El `i.anio` (que puede venir de la carpeta) **deja de usarse** para decidir;
  queda solo para mostrar. `tr` es `SimpleNamespace(path=ruta, strong_candidate=False, comic_info=None)` (R9.1).
- **R2 Parseo único.** `core/interpretaciones.py::interpretar` gana el parámetro opcional `parsed: ParsedComicName | None = None`
  (por defecto `None` = comportamiento actual: `parse_comic_filename(nombre)`; las pruebas de BL-INT1–3 no cambian).
  Con `parsed`, lo usa en vez de parsear. El CLI obtiene `parsed` con `importer.parsear_nombre(ruta, pista)`, donde `pista`
  sale de `detectar_ordenes_de_lectura(nombres_de_la_carpeta)`; **el nombre que se interpreta es el efectivo**
  (`parsed.original_filename`, ya sin el prefijo de cohorte, `naming.py:644`). El `Veredicto.nombre` sigue siendo el
  original.
- **R3 Clave de la decisión = el archivo, no la lectura.** El CLI guarda `decisiones: dict[tuple[str, str], MatchResult]`
  con clave `(carpeta, nombre)`; no hay deduplicación por contenido. `evaluar` cambia la firma de `decidir` a
  `decidir(nombre: str, i: Interpretacion)` (D2). Si `evaluar` pide la decisión de una lectura distinta de la
  precalculada, **falla con un error** (no devuelve otra decisión): la clave incompleta de §1.1 no puede reaparecer en
  silencio.
- **R4 Una sola función elige la lectura evaluada.** `core/interpretaciones.py` expone `lectura_de(nombre, carpeta,
  editoriales, parsed) -> Lectura` (R5) y tanto `evaluar` como el CLI la usan. El CLI deja de llamar a `interpretar(...)[:1]`
  por su cuenta (es la duplicación que hacía posible que los dos lados divergieran).

### 2.2 Registro de lecturas (R5–R6). Solo registra: no cambia qué se evalúa

```python
@dataclass(frozen=True)
class Lectura:
    elegidas: tuple[Interpretacion, ...]   # lo que hoy devuelve interpretar(): ≤ K_MAXIMO, de mayor a menor
    generadas: int                         # cuántas habría antes de recortar por K_MAXIMO
```

- **R5 `generadas` real.** `generadas` cuenta las lecturas antes del recorte `[:K_MAXIMO]` (`interpretaciones.py:218-219`).
  `interpretar()` sigue devolviendo `list[Interpretacion]` (envoltorio de `lectura_de`).
- **R6 Qué se evalúa: lo mismo que hoy.** Se evalúa `elegidas[0]`. Esta historia **no** evalúa varias lecturas (§9, F1).
  Cada lectura no evaluada recibe un motivo, de este vocabulario cerrado (`MotivoDescarte`, StrEnum):

  | Código | Cuándo |
  |---|---|
  | `empate` | La mejor es `ILEGIBLE` porque dos lecturas numéricas quedaron a menos de `MARGEN_EMPATE` (0,15): las lecturas numéricas no se evalúan (`interpretaciones.py:215-218`) |
  | `no_es_la_mejor` | Hay más lecturas, la primera no es `ILEGIBLE` por empate y se evalúa solo ella |
  | `recortada` | Se generó pero el tope `K_MAXIMO` la dejó fuera (`generadas − len(elegidas)`) |

  `Veredicto` gana `lecturas: LecturasDeUnNombre(generadas, conservadas, evaluadas=1, descartes: tuple[MotivoDescarte, ...])`.
  `ILEGIBLE` por empate cuenta sus lecturas numéricas como `empate`; no hay doble cuenta con `no_es_la_mejor`.

### 2.3 Motivos de abstención (R7)

`V.ABSTENCION` **sigue siendo un solo veredicto** (no se parte en cuatro: cada veredicto nuevo cambia `evaluar`, el
informe y la precedencia de BL-INT3 R7). `Veredicto` gana `motivo: MotivoAbstencion | None` (solo con `ABSTENCION`).
`MotivoAbstencion` (StrEnum), derivado de `MatchResult` **sin tocar el matcher** (D5):

| Código | Significa | Se reconoce por (en `res`, `res.series_id is None` o `status == unsorted`) |
|---|---|---|
| `sin_serie` | El catálogo no tiene una serie para el título leído | notas que empiezan por «sin título/número tras capas 0-1», «ningún candidato supera umbral» o «parece un anual y no hay una serie anual» (`matcher.py:504,573,549`); o no hay `candidates` |
| `ambigua` | Hay varias series (o ediciones) posibles y nada las separa | «empate ambiguo:» (`:594`) o «número … compartido entre ediciones» (`:665`) |
| `falta_numero` | La serie se reconoció pero no tiene ese número (solo `especial`, que antes no se pasaba) | «parece un especial y la serie … no tiene el número» (`:698`) |
| `contradiccion` | Lo que dice el archivo choca con lo que ya hay | `res.motivo_revision` no vacío (guarda de volumen, `:267-273`), «mezcla varias colecciones» (`:681`) o «ya tiene archivos con otro título» (`:688`) |
| `sin_clasificar` | Una nota que la tabla no conoce | cualquier otra; **se cuenta y se informa**, nunca se reparte entre las otras |

Reglas: se clasifica por **prefijo de nota** (tabla cerrada en el servicio) y por `motivo_revision`/`candidates`, no por
texto libre. Una prueba estática (C21) falla si el matcher gana una nota de `UNSORTED` que la tabla no cubre. «Falta de
número» **no** incluye «sin número en el nombre» (eso ya es `V.SIN_NUMERO`, antes de consultar a `decide()`).

**Aparte (no es abstención):** una `CANDIDATA` con serie pero `issue_id is None` («issue … no registrado», `matcher.py:702-705`)
hoy sale como «Se puede organizar como el número N» con `destino=(serie, None)`. Esta historia **no cambia su veredicto**:
la cuenta aparte como `candidata_sin_numero_en_catalogo` (D6; hallazgo H3).

### 2.4 Lo que ve el coleccionista / el operador (texto exacto, consola)

Frases ≤ 20 palabras, sin «veredicto», «interpretación», «pista», «token», «lote», códigos ni rutas ni nombres (A2/U20,
BL-INT1 §4). Orden de la salida (se conservan las líneas existentes; las **nuevas** van marcadas):

```
Así se podrían leer los nombres de esta carpeta. No se ha cambiado nada.      # TEXTO_ENTRADA (sin cambios)
{total} nombres leídos.                                                       # sin cambios
{n:>6}  <resumen por veredicto, como hoy, salvo ABSTENCION>                   # sin cambios
{n:>6}  No se encuentra una serie para este archivo.                          # NUEVA  abstencion/sin_serie
{n:>6}  Hay varias series posibles para este archivo.                         # NUEVA  abstencion/ambigua
{n:>6}  La serie existe, pero no tiene este número.                           # NUEVA  abstencion/falta_numero
{n:>6}  Lo que dice el archivo no cuadra con lo que ya hay. Revísalo tú.      # NUEVA  abstencion/contradiccion
{n:>6}  No hay una serie clara para este archivo.                             # texto actual: solo abstencion/sin_clasificar
{n:>6}  Se puede organizar, pero la serie aún no tiene este número.           # NUEVA  candidata_sin_numero_en_catalogo (informativa; ya cuenta dentro de «Se puede organizar»)
{n} nombres se pueden leer de más de una forma.                               # NUEVA  solo si n > 0
De cada uno solo se ha comprobado la primera forma; quedan {m} sin comprobar. # NUEVA  solo si n > 0
{k} formas se han descartado por el límite de {K}.                            # NUEVA  solo si k > 0 (K = K_MAXIMO)
{n} nombres comparten título y número con otro de su carpeta.                 # NUEVA  exposición a la antigua caché (§7), solo si n > 0
{n} nombres llevan señales propias (anual, especial, formato, volumen…).      # NUEVA  solo si n > 0
{n} nombres se han leído de una forma distinta a la del importador.           # NUEVA  lecturas propias (R1), solo si n > 0
Falta el número {n}.                                                          # huecos, sin cambios
No se ha movido ni renombrado ningún archivo.                                 # TEXTO_PIE (sin cambios)
```

- Las líneas de abstención se imprimen **una por motivo presente** (antes, una sola). El texto de `ABSTENCION` en `TEXTOS`
  pasa a ser el de `sin_clasificar`; se añade `TEXTOS_ABSTENCION: dict[MotivoAbstencion, str]`.
- `--detalle` conserva su formato y **añade** `motivo=<código>` (solo en abstenciones) y `lecturas=<generadas>/<conservadas>`
  (códigos, como el resto de la línea; sin nombres ni texto: BL-INT3 R10 sigue válido). Las carpetas se numeran por orden
  alfabético y los nombres también (R10).
- **Informe agregado** (`informe_agregado`): conserva `total`, un contador por veredicto y `pista_sin_contraste`; la clave
  `abstencion` sigue siendo el total. **Claves nuevas** (solo si > 0): `abstencion_sin_serie`, `abstencion_ambigua`,
  `abstencion_falta_numero`, `abstencion_contradiccion`, `abstencion_sin_clasificar`, `candidata_sin_numero_en_catalogo`,
  `nombres_con_varias_lecturas`, `lecturas_sin_evaluar`, `lecturas_recortadas`, `nombres_con_clave_compartida`,
  `nombres_con_senales_propias`, `lecturas_propias`. Solo contadores: ni nombres, ni rutas, ni títulos.

### 2.5 Orden (R10–R11)

- **R10 Orden estable de entrada.** Siempre `sorted` por nombre dentro de cada carpeta y por ruta entre carpetas, también
  con `--banco` (hoy `_nombres` ordena solo con `--carpeta`, `cli:73-74`; con `--banco` sale el orden de las filas, `:67-72`).
  Así los ordinales de `--detalle` y de las carpetas no dependen de cómo se escribió el JSON.
- **R11 Desempates deterministas del piloto.** `huecos_de_carpeta` usa `Counter(...).most_common(1)[0]`
  (`interpretaciones.py:240`), que en un empate de frecuencia devuelve **el primero que se insertó**: depende del orden de los
  archivos. Pasa a `min` sobre `(-frecuencia, titulo_normalizado)`. Es código del piloto, no del matcher.
- **R12 `core/matcher.py:327-328` (`ORDER BY score DESC LIMIT 5` sin desempate) NO se toca** (D7, razones en §5).

### 2.6 Errores y límites

| Situación | Comportamiento |
|---|---|
| `decide()` lanza una excepción para un archivo | Ese archivo se cuenta como `abstencion_sin_clasificar`, el informe sigue y sale el aviso «Un nombre no se ha podido comprobar.» (sin nombre ni ruta; log solo con el tipo de excepción, CLAUDE.md §5.4) |
| `evaluar` pide una decisión que no se precalculó (R3) | `ValueError` sin nombre ni ruta; no se imprime nada engañoso |
| Catálogo inaccesible | Como hoy: aborta, no escribe |
| `--aplicar`/`--deshacer` | No existen (BL-INT1 C16) |

**Datos que toca:** lee `series`, `issues`, `files` (nombres de los archivos ya colgados de un número, vía `decide()`),
`publishers`, `local_aliases`, en una transacción `SET TRANSACTION READ ONLY` terminada en `ROLLBACK`. No escribe en BD,
disco, caché ni logs con nombres. `--carpeta` lista nombres con `os.scandir` sin abrir ficheros.

## 3. Equivalencia con el importador: qué se afirma y qué no (R9)

Se afirma **equivalencia de las señales que salen del nombre y de la ruta**: para todo archivo cuya lectura coincide con la
del parseo (`(i.titulo, i.numero) == (parsed.series, parsed.issue_number)`), el piloto llama a `decide()` con **los mismos
argumentos** que el importador (se prueba espiando `decide`, C6). No se afirma equivalencia en:
1. `strong_candidate`/ComicInfo (§1.2.1);
2. el estado de la biblioteca durante una importación real (§1.2.2);
3. los `lecturas_propias` (lectura del piloto distinta de la del parseo): el importador usaría la del parseo; el piloto
   explora otra a propósito. Se **cuentan** (línea de §2.4) para que una cifra de veredictos no se lea como la del importador.

Por eso el informe imprime los tres contadores de §2.4 (claves compartidas, señales propias, lecturas propias): dicen **cuánto
de lo medido** está expuesto a cada diferencia, sin necesidad de ejecutar el código antiguo.

## 4. Criterios de aceptación y pruebas (una prueba con nombre por criterio)

Todas puras o con `decidir`/`matcher` simulados (FakeSession), salvo C20b (Postgres real, marcada skip sin `TEST_DATABASE_URL`).
Tandas: **1** pura (C3, C8–C12, C14–C16, C19), **2** con `decide()` espiado/simulado (C1, C2, C4–C7, C13, C17, C18, C20, C21), **3** CLI (C22–C24).

| | Criterio | Prueba |
|---|---|---|
| C1 | **Regresión de la colisión.** Dos archivos de la misma carpeta con igual título y número y distinto año reciben **su** decisión (no la del primero); con la caché antigua el segundo recibiría la del primero | `test_clave_de_decision_incluye_el_archivo_no_solo_titulo_y_numero` |
| C2 | Dos archivos con igual título/número/año y **distinto nombre** reciben decisiones independientes (`clave_de_coleccion` depende del nombre) | `test_mismo_titulo_numero_y_anio_distinto_nombre_decisiones_independientes` |
| C3 | `evaluar` falla (`ValueError`) si se le pide la decisión de una lectura no precalculada; el mensaje no contiene nombres ni rutas | `test_evaluar_rechaza_una_decision_que_no_corresponde_a_la_lectura` |
| C4 | El CLI y `evaluar` eligen la lectura con la **misma** función (`lectura_de`); el CLI no llama a `interpretar(...)[:1]` | `test_cli_y_evaluar_comparten_la_lectura_evaluada` (estática) |
| C5 | El módulo del piloto y el servicio **no llaman a `.decide(` directamente**: solo vía `decidir_por_nombre` | `test_el_piloto_no_llama_a_decide_ni_construye_sus_argumentos` (estática) |
| C6 | **Equivalencia de señales.** Para una batería sintética (anual, especial, tomo/omnigold, «Vol 2», serie alternativa «A - B», prefijo de cohorte, número = volumen), los kwargs que recibe `decide()` desde el piloto son **idénticos** a los que recibe desde `parsear_nombre` + `decidir_por_nombre` (el camino del importador) | `test_senales_de_decide_del_piloto_equivalen_a_las_del_importador` |
| C7 | El año que recibe `decide()` es `parsed.year`, no el de la carpeta que añade `interpretar` (`i.anio` solo se muestra) | `test_el_anio_de_carpeta_no_llega_a_decide` |
| C8 | El piloto interpreta el nombre **efectivo** (sin prefijo de cohorte) con `parsed` del importador; `Veredicto.nombre` es el original | `test_se_interpreta_el_nombre_sin_prefijo_de_cohorte_y_se_informa_el_original` |
| C9 | `interpretar(nombre)` sin `parsed` se comporta como en BL-INT1–3 | las pruebas de BL-INT1–3, intactas (excepto el cambio mecánico de firma de `decidir`, D2) |
| C10 | `generadas` cuenta antes del recorte por `K_MAXIMO` | `test_lectura_registra_cuantas_se_generaron_antes_del_tope` |
| C11 | Motivos de descarte: `empate`, `no_es_la_mejor`, `recortada`, sin doble cuenta; se evalúa **solo** `elegidas[0]` | `test_motivos_de_descarte_de_las_lecturas_y_solo_se_evalua_la_primera` |
| C12 | **Registrar no cambia decisiones**: sobre el banco sintético, veredicto y destino por archivo son idénticos con y sin el registro | `test_registrar_lecturas_no_cambia_ningun_veredicto` |
| C13 | Cada `MotivoAbstencion` se reconoce a partir de un `MatchResult` sintético con las notas **literales** del matcher (sin_serie ×3, ambigua ×2, falta_numero, contradiccion ×3) | `test_motivo_de_abstencion_por_cada_nota_del_matcher` |
| C14 | Una nota desconocida → `sin_clasificar`, nunca otro motivo | `test_nota_desconocida_es_sin_clasificar` |
| C15 | `abstencion` (total) = suma de los cinco motivos; sin cambio para quien lea solo `abstencion` | `test_abstencion_total_es_la_suma_de_los_motivos` |
| C16 | `huecos_de_carpeta` da lo mismo con cualquier orden de los archivos en un empate de títulos (R11) | `test_huecos_no_dependen_del_orden_en_un_empate_de_titulos` |
| C17 | **Independencia del orden.** Barajando con 20 semillas el orden de los nombres de una carpeta y el de las carpetas, el veredicto **por archivo** (mapeado por nombre) y el informe agregado son idénticos | `test_el_orden_de_archivos_y_carpetas_no_altera_los_resultados` |
| C18 | Con `--banco`, carpetas y nombres salen en orden alfabético (ordinales de `--detalle` estables ante filas reordenadas) | `test_banco_se_ordena_igual_que_carpeta` |
| C19 | Textos de §2.4 exactos, ≤ 20 palabras, sin vocabulario prohibido | `test_textos_de_abstencion_y_registro_exactos_y_sin_terminos_prohibidos` |
| C20a | El informe imprime el bloque de §2.4 en el orden indicado, una línea de abstención por motivo presente | `test_consola_imprime_motivos_de_abstencion_y_registro_de_lecturas` |
| C20b | Con Postgres real, el veredicto de un archivo no cambia al insertar las series del catálogo en dos órdenes distintos (caracteriza H1; si revela dependencia, `xfail(strict=True)` con el motivo y se anota en §9) | `test_orden_de_insercion_de_series_no_cambia_el_veredicto_pg` |
| C21 | Toda nota de `UNSORTED` que escribe `core/matcher.py` empieza por un prefijo de la tabla de R7 | `test_todas_las_notas_unsorted_del_matcher_estan_clasificadas` (estática) |
| C22 | `--detalle` añade `motivo=`/`lecturas=` y sigue sin nombres, rutas ni textos | `test_detalle_con_motivo_y_lecturas_sin_nombres` |
| C23 | Informe agregado nuevo: solo contadores, sin nombres ni rutas | `test_informe_agregado_bl_int4_sin_nombres_ni_rutas` |
| C24 | Sigue siendo solo lectura: `READ ONLY` + `ROLLBACK`, no abre ficheros, no existen `--aplicar`/`--deshacer`; una excepción de `decide()` no aborta el informe | `test_piloto_sigue_siendo_solo_lectura_y_tolera_un_fallo_de_decide` |

**Rojo acreditado en la PR del `test:`:** C1, C2, C6, C7 y C17 (la variante con orden de `huecos`) fallan hoy por la razón
esperada (caché por `(titulo, numero)`, señales ausentes, año de carpeta, `most_common`). C1 y C6 se escriben **primero**
con el código de c907df27, para que el rojo demuestre el mecanismo y no una suposición.

## 5. Orden de procesamiento (item 5): qué se verificó

| Posible dependencia del orden | Hallazgo en c907df27 | Tratamiento |
|---|---|---|
| Orden de archivos dentro de la carpeta | `evaluar` procesa en orden de entrada y la lista de salida lo conserva; las decisiones por archivo no dependen de otros archivos (la antigua caché sí hacía que el primero decidiera por el segundo, §1.1). `COPIA_DISTINTA` agrupa por `(series_id, issue_id or numero)` y compara conjuntos: no depende del orden | C17 |
| `huecos_de_carpeta` | `most_common(1)` desempata por inserción | **Se arregla aquí** (R11, C16): es código del piloto |
| Orden de carpetas / filas del banco | Con `--banco` el orden es el del JSON | **Se arregla aquí** (R10, C18) |
| Orden de inserción de las series en la BD | La consulta exacta (`matcher.py:309-316`) no lleva `ORDER BY`; con un solo acierto exacto no hay efecto, y con varios entran todos en `tied` (score 1.0), que se resuelve por `_desempatar_por_carpeta`/`_por_numero` o va a `UNSORTED` con la lista de candidatos en orden arbitrario (solo afecta al orden de `candidates`) | Se mide (C20b); sin cambio |
| **`ORDER BY score DESC LIMIT 5` sin desempate** (`matcher.py:322-329`) | Si más de 5 series tienen la misma similitud en el corte, Postgres decide cuáles entran por orden físico/plan, no por ningún criterio; puede cambiar si un empate (`abs(diff) < 0.05`, `:579`) existe o no | **Hallazgo H1, no entra aquí** (D7) |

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
Los de `ILEGIBLE` con alternativas son justo los que el registro de R6 (`empate`) hará visibles.

## 7. Qué mediciones anteriores pudieron verse afectadas

Dos efectos, por separado: **(A) caché** (solo veredictos que llaman a `decide()`: `NUMERADO`; `RECOPILATORIO`, `SIN_NUMERO` e
`ILEGIBLE` salen antes, `interpretaciones.py:316-321`) y **(B) señales** (§1.2). «Expuesta» = *podría* haber cambiado; no hay
evidencia de que cambiara. Esa evidencia solo la da repetir.

| Medición | Archivos | Veredictos que usan `decide()` | (A) Caché | (B) Señales | ¿Repetir? |
|---|---|---|---|---|---|
| 1.ª carpeta original | 8 (8 `CANDIDATA`) | los 8 | Expuesta si repite título+número con distinto año/nombre | Expuesta (anual, volumen, formato, cohorte) | **Sí** |
| 2.ª («(Panini)» en carpeta superior) | 11 (11 `EDICION_POR_CONFIRMAR` con BL-INT3) | los 11 | Expuesta | Expuesta; además el veredicto depende de la serie que `decide()` devolvió | **Sí** (la conclusión de BL-INT3 descansa en ella) |
| 3.ª | 13 (6 copia, 6 retenida, 1 candidata) | los 13 | **La más expuesta**: las «copias» son por definición el mismo título y número con distinto archivo | Expuesta | **Sí** |
| 4.ª | 6 (6 `RECOPILATORIO`) | ninguno | **No** | Solo por el parseo con carpeta/contexto (R2): puede cambiar la lectura, no la decisión | Sí, como control barato (se espera igual) |
| Carpeta española de 28 | 28 | los que sean `NUMERADO` | Expuesta | Expuesta | **Sí**; hoy sin línea base con BL-INT2/3 (BL-INT3 §4: «sin medir») |
| Carpeta de 49 (X-Men) | 49 | **no verificable**: la medición no está registrada en el repo en c907df27 | A confirmar con el contador de §2.4 | A confirmar | **Sí** (la cifra «49» la aporta el PO; esta spec no la contrasta) |
| Banco sintético de BL-INT1/2/3 | ≥ 300 | usa `decidir` inyectado (`tests/_banco_interpretaciones.py:77-83`), no pasa por el CLI | **No** | **No** | No; solo el cambio mecánico de firma de `decidir` (D2) |

Las medidas de la biblioteca real que se hayan citado en otras historias (por ejemplo la comparación «antes/después» de
BL-INT3 §4) mantienen su validez **como medición de ese CLI**, no como predicción del importador. BL-INT4 no las invalida:
las **recalibra** con una línea base fiel.

## 8. Cómo se medirá

1. **Banco sintético ampliado** (tandas 1–2): se añaden filas de colisión (mismo título y número, distinto año; mismo título,
   número y año, distinto nombre), de cada señal (anual, especial, formato, volumen, serie alternativa, cohorte) y de cada
   motivo de abstención. Condición dura: C1/C2/C6/C12/C17 en verde; **0** cambios de veredicto atribuibles al registro (C12).
2. **Postgres de pruebas** (C20b, con `TEST_DATABASE_URL`, base cuyo nombre lleva «test»; `bd_efimera()` si hace falta).
3. **Repetición en la Pi — solo lectura y solo contadores.** Esta especificación **no autoriza ninguna ejecución**. **Cada
   tanda requiere la confirmación expresa del operador, por separado**: (a) las cuatro carpetas originales; (b) la de 28
   archivos; (c) la de 49 archivos. Una tanda no habilita la siguiente, ni una tanda anterior habilita esta. Para cada una,
   `zascarr-interpretar --carpeta … [--detalle]` con el código de BL-INT4 (la «antes» ya está medida con c907df27; solo si
   hiciera falta repetirla, se pediría aparte). Se compara por carpeta: reparto de veredictos, motivos de abstención, y los
   tres contadores de exposición de §2.4. **Cualquier cambio de veredicto se explica con un mecanismo** (caché, una señal
   concreta, lectura propia) o se trata como fallo. Si la población de una carpeta cambió desde la primera medición, se anota
   y no se compara como la misma (criterio de BL-INT2 §7).
4. **Informe:** solo contadores y ordinales; sin nombres, rutas ni títulos. Los resultados van a un documento de medición
   aparte (como `ia-medicion-cola-…`), no a esta especificación.

## 9. Fuera de alcance y hallazgos

**Fuera de alcance (expreso).**
- **F1. Evaluación conjunta de varias lecturas.** Esta historia **solo registra** cuántas lecturas hay y por qué no se
  evalúan; **no cambia qué lectura se evalúa**. Evaluar varias (p. ej. `07 Catwoman Vol 02` o `Serie 3 de 12`, hoy `ILEGIBLE`
  con dos alternativas) cambia decisiones del motor y exige su historia, su benchmark (CLAUDE.md §13) y su medición. El
  registro de R6 es su línea base.
- F2. Cambiar `decide()`, `matcher.py` (incluido H1), `importer.py` o el parser.
- F3. Abrir archivos para cerrar la diferencia de ComicInfo (BL-INT1 C15).
- F4. Cambiar el veredicto de `CANDIDATA` con `issue_id is None` (H3): solo se cuenta.
- F5. Pantalla en «Por revisar» (BL-INT1 D6): solo consola.

**Hallazgos para otras historias (candidatas, sin diseñar):**
- **H1.** `ORDER BY score DESC LIMIT 5` sin desempate (`matcher.py:327-328`): propuesta `, title, id`; historia propia con medición.
- **H2.** Los cuatro casos de parseo/etiquetas de §6 (`38b`, `38 b`, `07 … Vol 02`, `N de M`, orden de etiquetas): parser,
  etiquetas y evaluación conjunta; cada uno con su prueba de regresión.
- **H3.** `CANDIDATA` sin `issue_id` se presenta como «Se puede organizar como el número N»: decidir si merece veredicto propio.
- **H4.** `ComicInfo` queda fuera de la equivalencia (R9.1).

## 10. Riesgos

- **Cambiar la firma de `evaluar`** (`decidir(nombre, i)`) toca 11 usos en `tests/test_interpretaciones*.py` y
  `tests/_banco_interpretaciones.py`: cambio mecánico, en el commit `test:`, sin alterar ninguna aserción (C9).
- **Clasificar por prefijo de nota** es frágil si alguien reescribe una nota del matcher: lo cubre C21 (falla en CI) y el
  fallback `sin_clasificar` hace que un cambio no se esconda.
- **Más decisiones, más consultas:** hoy se deduplica por `(titulo, numero)`; pasar a una decisión por archivo sube las
  consultas de la medición hasta ≈ el número de archivos (el importador hace lo mismo). Una carpeta de 5.000 nombres ya se
  procesa por lotes (BL-INT1 §5); sin límite de tiempo nuevo. Se mide el tiempo en la primera tanda de la Pi.
- **Mostrar más contadores** puede leerse como «más fallos»: los de exposición son **cotas** («podría haber cambiado»), no
  fallos; el texto de §2.4 lo dice sin vocabulario técnico.
- **La equivalencia afirmada es parcial** (§3): se dice en la propia salida (línea de lecturas propias) y aquí.

## 11. Decisiones del PO

| | Decisión | Propuesta |
|---|---|---|
| D1 | ¿Historia nueva (BL-INT4) o enmienda de BL-INT1/2/3? | **Nueva** (§0): corrige el instrumento, no las reglas |
| D2 | Firma de `evaluar`: `decidir(nombre, i)` en vez de `decidir(i)`, con cambio mecánico en 11 usos de pruebas | Sí; la alternativa (mantener `decidir(i)`) obliga a identificar el archivo por la lectura, que es el origen del bug |
| D3 | Reutilizar `importer.parsear_nombre` + `decidir_por_nombre` (servicio `decision_interpretacion.py` solo envuelve) en vez de un constructor de señales nuevo | Sí: cero duplicación y cero cambios en producción (R0); lo usan ya cuatro servicios |
| D4 | Si la lectura del piloto difiere de la del parseo: pasar a `decide()` solo título y número del piloto y **todo lo demás del parseo**; el año de la carpeta añadido por `interpretar` no se usa para decidir; esos casos se cuentan (`lecturas_propias`) | Sí |
| D5 | Motivos de abstención derivados en el servicio por prefijo de nota + `motivo_revision`, **sin tocar el matcher** (alternativa: campo estructurado nuevo en `MatchResult`, más robusto pero toca producción) | Sin tocar el matcher; si C21 resulta incómodo, se propone el campo en otra historia |
| D6 | Vocabulario y textos de §2.4 (cinco motivos, `candidata_sin_numero_en_catalogo` informativa y no como veredicto nuevo; «formas» de leer en vez de «lecturas»/«interpretaciones») | Los textos de §2.4 |
| D7 | `ORDER BY` del matcher: hallazgo H1 en otra historia, **no** aquí (§5) | Sí, con las tres razones de §5; C20b lo mide sin tocar el matcher |
| D8 | Desempates deterministas del propio piloto (`huecos_de_carpeta`) y orden alfabético también con `--banco` (R10/R11) | Sí: es código del piloto |
| D9 | Alcance de la repetición en la Pi: cuatro originales + 28 + 49, en **tres tandas independientes**, cada una con confirmación del operador, solo lectura y solo contadores; esta spec no autoriza ninguna | Sí; la 4.ª carpeta se repite como control barato |
| D10 | Un fallo de `decide()` en un archivo cuenta como `sin_clasificar` y el informe continúa (en vez de abortar la medición) | Sí; el aviso no lleva nombre ni ruta |

## 12. Cómo se trabaja: SDD + TDD

1. **`spec:`** esta PR (único commit). Nada de código ni pruebas hasta que el PO apruebe D1–D10.
2. **`test:`** las pruebas de §4 fallan por la razón esperada y el rojo se acredita en la PR (C1, C2, C6, C7, C17 escritos
   primero contra c907df27). Incluye el cambio mecánico de firma (D2) sin tocar aserciones.
3. **Implementación mínima** hasta el verde, sin comportamiento fuera de esta especificación: `services/decision_interpretacion.py`,
   `core/interpretaciones.py` (`Lectura`, `lectura_de`, `parsed`, motivos, `informe_agregado`), `cli/interpretar.py`.
4. **`refactor:`** con todo en verde. Si código y especificación divergen, se cambia primero la especificación (con revisión).
5. La suite se ejecuta también con `--basetemp` en el mismo dispositivo que `/` (CLAUDE.md §8) y, para C20b, con
   `TEST_DATABASE_URL`.
6. Al cerrar la historia: `docs/BACKLOG.md` a «Hecho» con la nota del mecanismo; este documento se actualiza con los
   contadores reales de las tandas que el operador autorice.
