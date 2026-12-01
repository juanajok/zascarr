# BL-SINOP2 — La descripción de una saga se guarda como texto

> **Estado:** borrador del 2026-12-01, **sin aprobar**. Pedida por el PO el mismo día.
> Falta el recuento en la Pi (§6), del que depende que haya limpieza de lo guardado.
> **Base:** `main` en `5621e858`. **Antecedente:** [BL-SINOP1](especificacion-BL-SINOP1.md), que dejó
> las sagas fuera de alcance.

## 1. Problema

La ficha de una saga y «Editar la saga» enseñan la descripción tal como está guardada. Si guarda
`&amp;` o `&nbsp;`, el coleccionista lee esos códigos.

### 1.1 Vías que escriben la descripción de una saga

Solo se ha encontrado **una vía automática** (búsqueda en `src/`, `alembic/` y `scripts/`, leída):

| Vía | Hoy |
|---|---|
| Enriquecimiento con Fandom (`enricher._upsert_arc`): al crear la saga, o si no tenía descripción | Guarda el primer párrafo de la wiki tras `limpiar_markup` |
| Importar un arco de Fandom (`arcos_fuentes.py`) | No guarda descripción |
| Guías de lectura (`reconciliacion_lecturas.py`) | No guarda descripción |
| Crear y editar una saga a mano (`arcos.py`) | Guarda lo escrito |

### 1.2 Qué se le escapa a la vía automática (reproducido con texto inventado)

- **Etiquetas:** `limpiar_markup` ya las quita, desde que existe (`c70969e4`). No es el caso de
  Comic Vine.
- **Entidades:** no las traduce. `&amp;`, `&nbsp;`, `&quot;` y `&ndash;` llegan a la base.
- **La función de BL-SINOP1 no basta aquí:** su criterio (F4a) solo reconoce unas pocas entidades;
  un texto con solo `&ndash;` o `&hellip;` queda igual.

### 1.3 Hueco que dejó BL-SINOP1

La consolidación de **números desde Fandom** (`AdaptadorFandomIssue`) sigue guardando las entidades
(reproducido el adaptador; la escritura, no). D4 y C18 solo cubrieron el adaptador de Comic Vine, y
la especificación y el backlog dicen «la consolidación de números» sin esa salvedad.

## 2. Reglas

- **R1. Función para texto de wiki.** `texto_de_wiki(valor) -> str | None`, en
  `utils/texto_html.py`: traduce **todas** las entidades HTML (una sola pasada), junta los espacios y
  devuelve `None` si no queda texto. **No quita etiquetas** (ya lo hizo `limpiar_markup`), así que
  no puede comerse texto como `A <3 B`. No se aplica dentro de `limpiar_markup`, que también lee
  otros datos.
- **R2. Sagas.** `_upsert_arc` guarda `texto_de_wiki(arco.description)`, al crear y al rellenar.
- **R3. Lo que escribe una persona no se toca.**
- **R4. Número desde Fandom (D3).** El adaptador de consolidación usa `texto_de_wiki`.
- **R5. Lo ya guardado (solo si §6 encuentra algo).**
  `python -m zascarr.cli.limpiar_sinopsis --sagas`, con las garantías de `--series`:
  - vista previa por defecto; `--apply` por lotes en una transacción;
  - **solo** sagas con `metadata.fandom_dc`; las manuales y las de otro origen no se miran;
  - pendiente = tiene alguna entidad HTML, con o sin nombre conocido por F4a;
  - guarda el original en `metadata["sinopsis_original"]`; una fila que ya lo tiene no se vuelve a
    tratar (así un texto doblemente codificado no se decodifica dos veces);
  - `UPDATE` condicionado a que la descripción siga siendo la leída;
  - no es compatible con `--series` (código 2). Sin migración; nada se ejecuta solo.
- **R6. Marca de edición a mano (solo con R5).** Al cambiar la descripción en «Editar la saga» se
  anota `metadata.manual.description`, y R5 respeta esas filas. **Límite:** las ediciones hechas
  antes de esta historia no se pueden distinguir; para ellas quedan la vista previa y el original.

## 3. Salidas y errores

- **Textos visibles en la web:** ninguno nuevo.
- **Comando:** «Descripciones de sagas con entidades pendientes: N. Manuales: N.»; cada línea de
  muestra lleva `story_arc_id` (también en `--json`).
- **Datos que toca:** `story_arcs.description` y `story_arcs.metadata`.

## 4. Pruebas (una por criterio)

| # | Criterio | Prueba |
|---|---|---|
| C1 | R1 traduce entidades conocidas y no conocidas por F4a | `test_texto_de_wiki_traduce_entidades` |
| C2 | R1 no quita `<3`, `<` ni `>` | `test_texto_de_wiki_no_quita_texto` |
| C3 | R1 devuelve `None` si no queda texto | `test_texto_de_wiki_sin_texto_es_none` |
| C4 | R2 al crear la saga | `test_saga_nueva_guarda_texto` |
| C5 | R2 al rellenar una vacía; una con descripción no cambia | `test_saga_vacia_se_rellena_con_texto` |
| C6 | R3 | `test_edicion_manual_de_saga_no_limpia` |
| C7 | R4 | `test_consolidacion_de_numero_fandom_guarda_texto` |
| C8 | R5: la vista previa no escribe | `test_sagas_vista_previa_no_escribe` (Postgres) |
| C9 | R5: aplica y guarda el original | `test_sagas_aplicar_guarda_original` (Postgres) |
| C10 | R5: manuales, de otro origen y marcadas no cambian | `test_sagas_respeta_manuales` (Postgres) |
| C11 | R5: segunda pasada sin escrituras, también con doble codificación | `test_sagas_es_idempotente` (Postgres) |
| C12 | R5: no pisa un cambio concurrente y respeta `--limite` | `test_sagas_concurrencia_y_limite` (Postgres) |
| C13 | R5: `--sagas` con `--series` es un error; sin `--sagas`, nada cambia en las sagas | `test_sagas_opcion_aislada` (Postgres) |
| C14 | R6 | `test_editar_descripcion_de_saga_la_marca_manual` |

## 5. Decisiones para el PO

| # | Decisión | Propuesta | Alternativa y coste |
|---|---|---|---|
| D1 | Cómo limpiar el texto de Fandom | Solo traducir entidades (R1) | Ampliar el criterio de F4a: cambia también series y números de todas las fuentes |
| D2 | Limpieza de lo guardado | Solo si el recuento encuentra algo; si da 0, se quitan R5, R6 y C8–C14 | Hacerla siempre: código que quizá no se use |
| D3 | El hueco de §1.3 | Incluirlo aquí | Historia aparte; mientras, esa vía sigue guardando entidades |

## 6. Medición previa y aceptación en la Pi

Antes de programar: un recuento de solo lectura (`READ ONLY` y `ROLLBACK`) de sagas por origen, con
cuántas tienen descripción, cuántas llevan alguna entidad y cuántas etiquetas. Solo cifras.

Después de desplegar, si hay R5: vista previa; con permiso aparte y copia reciente, aplicar;
pendientes a 0.

## 7. Fuera de alcance

- `limpiar_markup` toma `3 < 4 y 5 > 2` por una etiqueta y **borra texto** (reproducido). Afecta a
  lo que se lee de Fandom, no al HTML; necesita su propia historia.
- La descripción de **series** que llega de Fandom pasa por la función de BL-SINOP1, así que un
  texto con solo entidades como `&ndash;` se quedaría igual (inferido de la función; no se ha
  comprobado esa vía con una ficha de serie).
- Títulos, y la sinopsis que llega del `ComicInfo.xml` de un archivo (no revisada).

**Benchmark (CLAUDE.md §13):** no se han consultado referencias externas; es un arreglo sobre lo
propio.
