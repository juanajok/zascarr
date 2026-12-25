# Análisis documental de impacto — C-bis-2 (episodio como `Issue` de una serie de episodios)

> **Estado:** **análisis documental preliminar** (2026-12-13), insumo del ADR; **no** lo aprueba. Sin código, sin
> migraciones, sin ejecución, sin Pi. **Código verificado en** `origin/main` = `b458a43426bed8a6caa4839a023c4c4f32e0eebf`.
> **Origen:** propuesta §2.6 y resolución R1 del PO: **N = 3** y criterio de paso a **C-bis-1** (ver §1).
> **Límite honesto:** hay **85 ficheros** de `src/zascarr` que mencionan `Issue`. Aquí se **leyeron** los que fijan el
> comportamiento por tipo de serie y los de posesión/huecos; el resto se **clasifica por lo que hace, sin leerlo
> entero** y se marca «por revisar». La conclusión final exige completar esa revisión.

## 1. Los tres criterios del PO (R1)

Se pasa a **C-bis-1** si ocurre **cualquiera** de estos:

| | Criterio |
|---|---|
| **(a)** | **Más de tres** consumidores necesitan lógica específica **independiente**. Una política **centralizada** usada por diez consumidores es aceptable; diez excepciones independientes, no. |
| **(b)** | Hay riesgo de **contabilizar un episodio como publicación poseída** (de la revista) **sin que las pruebas lo detecten**. |
| **(c)** | Un **consumidor nuevo** necesita conocer las particularidades de los episodios para comportarse bien **por defecto**. *(El más importante.)* |

Además hay que demostrar (propuesta §2.6): (1) el episodio **existe sin** su publicación de procedencia; (2) **nunca**
computa como posesión de la revista.

## 2. Precedente medido: lo que costó añadir un tipo de serie (`ONE_SHOT`)

`Series.kind` (`SeriesKind`: `regular`, `annual`, `special`, `one_shot`; `models/__init__.py:59-76`) es el mecanismo
que C-bis-2 reutilizaría. El precedente real es `ONE_SHOT` (ADR 0022, #1027). **Verificado** con
`git grep "SeriesKind.ONE_SHOT"` en `b458a434`:

| Consumidor | Qué hace por tipo | Tipo de lógica |
|---|---|---|
| `services/series.py:654,682`, `:493` | huecos y listados: obra única se mide por su publicación, no por total | específica |
| `services/coleccion.py:149,207,223` | estado de colección de la obra única | específica |
| `services/resumen.py:110` | no suma números ni huecos de grapa | específica (`continue`) |
| `services/politica.py:139` | `Querer(frozenset(), True, MOTIVO…)`: qué se quiere buscar | específica |
| `services/seguimiento.py:254` | excluye del seguimiento (`Series.kind != ONE_SHOT`) | específica (filtro SQL) |
| `services/review.py:291` | no se ofrece para asignar por defecto | específica (filtro SQL) |
| `services/tomo_sin_numero.py:85,99,137,151` | reglas propias del alta | específica |
| `services/obras_autoconclusivas.py`, `obra_unica.py` | el concepto en sí | núcleo |
| `web/series.py:608,690,724,727,1613` y `web/library.py:75` | ficha, alta y etiqueta | específica |

**Resultado:** **11 módulos** de servicio/web con una bifurcación **propia y dispersa** (comparaciones `== ONE_SHOT`
repartidas, no una política central). Es la medida empírica de lo que cuesta **un tipo de serie nuevo** en ZascArr hoy.

**Comparación con `ANNUAL`:** `SeriesKind.ANNUAL` y `parent_series_id` existen (migración
`20261111_0027_series_anuales.py`) pero **solo** `web/library.py` lo nombra: **no tiene comportamiento específico**
repartido; vive como etiqueta y relación. Es un precedente de tipo **sin coste de consumidores**, a costa de **no
hacer nada distinto**.

## 3. Aplicación de los criterios

### (b) «¿Un episodio puede contarse como posesión de la revista?»
**Por construcción, no**, mientras el episodio sea un `Issue` de **otra** `Series` (la serie de episodios):
`numeros_poseidos` y `numeros_poseidos_por_serie` agrupan **por `series_id`** (`services/series.py:572-636`), y exigen
`format = SINGLE_ISSUE` y número entero (`numero_de_grapa`, `series.py:561-574`). El episodio no entra en las
grapas de la revista **si no hay una relación** que lo lleve allí. **La relación nueva «publicación de procedencia»
es justo la que podría introducir el riesgo:** si algún consumidor la sigue para decir «tienes la revista», el
episodio se contaría como posesión. **Mitigación necesaria:** que **ningún** consumidor existente lea esa relación,
y una prueba de arquitectura que lo verifique (§5). **Riesgo residual: bajo si se cumple; no demostrado todavía.**

### (a) «Más de tres consumidores con lógica específica e independiente»
Para un tipo `episodios`, las bifurcaciones **previsibles**, por analogía con `ONE_SHOT` (lectura, **no** medición
del comportamiento real):

| Consumidor | ¿Necesita lógica propia para `episodios`? | Motivo |
|---|---|---|
| `huecos_de_serie` / `razon_de_no_calculable` (`series.py:648-693`) | **sí**, o ya es seguro | con `total_issues` ausente (Q4) devuelve `Huecos([], False, MOTIVO_SIN_TOTAL)` y **no inventa huecos**: **seguro por defecto** |
| `resumen.py:96-118` (cuenta de huecos del Inicio) | seguro por defecto si no hay total | `not total → continue` |
| `politica.py:139` (qué se busca) | **sí**: un episodio no se busca como grapa | hoy un `regular` con política `all` y total pediría números |
| `seguimiento.py:254` (series seguidas) | **sí**: filtro por tipo | seguir «nuevos números» de episodios no tiene sentido |
| `wishlist.py`, `orchestrator.py` | **por revisar** | pueden generar búsquedas |
| `review.py:291` (asignar por defecto) | **por decidir**: ¿se ofrece una serie de episodios para asignar? | probablemente sí (es lo que se quiere) |
| `upgrades.py` («Mejoras») | **por revisar** | compara copias de un número; episodios en una versión no |
| `exportacion_kavita.py`, `exportar.py`, `comicinfo*` | **por revisar** | cómo se agrupa/etiqueta una serie de episodios |
| `lector.py`/`lectura.py`/`listas_lectura.py` | **no**, si el progreso es por `Issue` | reutiliza lo hecho (ventaja de C-bis-2) |
| `web/series.py` (ficha) | **sí**: textos («número» → «episodio») y bloque de procedencia | presentación |

Contado a ojo con lo leído: **al menos 3 consumidores con lógica propia clara** (`politica`, `seguimiento`, ficha) y **4–6
más por revisar** (`wishlist`, `orchestrator`, `upgrades`, exportación, `review`). **El umbral de «más de tres»
independientes puede superarse**, **salvo** que la política se centralice (ver §4).

### (c) «¿Un consumidor nuevo tiene que conocer las particularidades por defecto?»
**Sí, con el mecanismo actual.** Las bifurcaciones de `ONE_SHOT` son del tipo `if series.kind == ONE_SHOT: …` y el
**valor por defecto es tratar la serie como `regular`**. Para una serie de episodios, **el comportamiento por defecto
sería el de una serie regular** (buscar números, calcular huecos, ofrecerla al seguimiento), que **no es el correcto**.
Un consumidor nuevo que no sepa de episodios **se equivocaría por defecto**. Este es el criterio que el PO marcó como
más importante y **hoy no se cumple** con el patrón `== ONE_SHOT` disperso.

## 4. Conclusión preliminar y condición

| Criterio | Estado con el mecanismo actual | Con una política central |
|---|---|---|
| (a) > 3 lógicas independientes | **riesgo de superarse** (≥ 3 claras + 4–6 por revisar) | **se evita** si todas leen una sola función |
| (b) episodio contado como posesión sin que las pruebas lo detecten | **bajo por construcción**; **no probado** | se cierra con la prueba de arquitectura (§5) |
| (c) un consumidor nuevo debe conocer los episodios | **no se cumple** (el valor por defecto es «regular») | **se cumple** si el valor por defecto es el **seguro** |

**Conclusión:** **C-bis-2 solo pasa si se acompaña de una política de tipo de serie centralizada** cuyo **valor por
defecto sea el seguro** (qué capacidades tiene cada tipo: *se busca*, *se sigue*, *tiene huecos*, *cuenta como grapa*,
*admite procedencia*), consultada por **todos** los consumidores en lugar de comparar `kind` a mano. Sin ella, el criterio
(c) fuerza **C-bis-1**. Esa política es **trabajo de refactor previo o simultáneo** sobre los ~11 módulos del §2; su coste
**debe estimarse** antes de decidir. **Este documento no recomienda aún** entre ambos: indica que la elección depende de
si el PO acepta ese refactor.

## 5. Pruebas de arquitectura que harían verificable (b) y (c)

(Candidatas; no se implementan aquí.)

| Prueba | Qué impide |
|---|---|
| `test_ningun_consumidor_sigue_la_procedencia_para_contar_posesion` | que la relación episodio→publicación entre en `numeros_poseidos*` o en la completitud |
| `test_todo_consumidor_de_kind_usa_la_politica_central` (estática: ningún `== SeriesKind.` fuera del módulo de política) | que se repita el patrón disperso de `ONE_SHOT` |
| `test_tipo_nuevo_sin_capacidades_declaradas_falla_cerrado` | que un tipo sin política se comporte como «regular» |
| `test_episodio_sin_procedencia_existe_y_no_aparece_en_huecos_de_ninguna_serie` | demostración (1) y (2) de §2.6 |

## 6. Lo que falta para cerrar el análisis

1. Leer los consumidores «por revisar» de §3(a): `wishlist`, `orchestrator`, `upgrades`, exportación Kavita/ComicInfo,
   `review` y `inicio`, y rellenar la tabla consumidor × (¿cuenta como poseído?, ¿cambia con el tipo?, ¿qué prueba lo impide?).
2. Estimar el coste del refactor a política central (§4) en ficheros y en pruebas.
3. Decidir con el PO si el refactor es aceptable; si no, **C-bis-1**.
4. Reutilización posible de `parent_series_id` (migración `0027`): ¿puede apuntar a la serie-revista, o la procedencia
   necesita apuntar a un `Issue`? Hoy `parent_series_id` solo relaciona **series**, no publicaciones.

## 7. Fuera de alcance

Implementar; migraciones; ejecutar nada sobre la biblioteca real o la Pi; el ADR (espera a la medición 0A/0B).
