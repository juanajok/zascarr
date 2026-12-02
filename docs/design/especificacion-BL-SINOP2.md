# BL-SINOP2 — La descripción de una saga se guarda como texto

> **Estado:** aprobada por el PO el 2026-12-01 con las propuestas D1–D3, fusionada en #1356 (`6f6f82d7`)
> y desplegada por el PO el mismo día. Pedida por el PO el mismo día.
> Recuento en la Pi hecho el mismo día (§6): ninguna descripción afectada, así que **no hay limpieza
> de lo guardado**.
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
- **Entidades:** no las traduce. `&amp;`, `&nbsp;`, `&quot;` y `&ndash;` pasan la limpieza sin cambios.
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
- **R5. Sin limpieza de lo guardado.** No hay comando, migración ni marca de edición manual: el
  recuento no encontró nada que limpiar (§6).

## 3. Salidas y errores

- **Textos visibles en la web:** ninguno nuevo.
- **Datos que toca:** nada de lo ya guardado. R2 y R4 cambian lo que se escribe a partir de ahora
  en `story_arcs.description` y en la sinopsis de los números.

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

C1, C3–C5 y C7 deben fallar antes de implementar. C6 protege comportamiento y puede nacer en verde;
C2 también, salvo porque la función aún no existe.

## 5. Decisiones para el PO

| # | Decisión | Propuesta | Alternativa y coste |
|---|---|---|---|
| D1 | Cómo limpiar el texto de Fandom | Solo traducir entidades (R1) | Ampliar el criterio de F4a: cambia también series y números de todas las fuentes |
| D2 | Limpieza de lo guardado | **No hacerla:** el recuento dio 0 (§6) | Hacerla igualmente: código que hoy no limpiaría nada |
| D3 | El hueco de §1.3 | Incluirlo aquí | Historia aparte; mientras, esa vía sigue guardando entidades |

## 6. Medición en la Pi y aceptación

Recuento del 2026-12-01, de solo lectura (`READ ONLY` y `ROLLBACK`), autorizado por el PO:

| Origen | Sagas | Con descripción | Con entidades | Con etiquetas |
|---|---|---|---|---|
| Fandom | 1 | 0 | 0 | 0 |
| Manual | 2 | 1 | 0 | 0 |

El patrón de entidades busca la forma `&…;`. La saga de Fandom no tiene descripción: R2 la limpiaría
si el enriquecimiento la rellena. El recuento **no** miró las sinopsis de números afectadas por §1.3.

Después de desplegar no hay nada que aplicar. La entrada con una fuente real (R2, R4) solo se podrá
observar cuando el enriquecimiento escriba algo; las pruebas la cubren con texto inventado.

**Resultado (2026-12-01).** #1356 fusionada con los cinco controles de CI en verde sobre `426b9b53`;
antes, en local, las 21 pruebas nuevas y 261 relacionadas con Postgres. El PO avisó de que estaba
desplegada.

| Criterio | Resultado |
|---|---|
| Pruebas C1–C7, con el rojo acreditado en #1356 (18 fallaban, 3 protegían comportamiento) | **PASS** |
| Despliegue en la Pi | **NOT RUN** por mí: lo comunicó el PO; no comprobé la versión desplegada |
| Efecto con una descripción de saga o una sinopsis de número reales de Fandom | **NOT RUN**: no había ninguna que lo ejercitara; lo cubren las pruebas |
| Lo ya guardado | Sin cambios: no se escribió nada en la base de datos |

## 7. Fuera de alcance

- `limpiar_markup` toma `3 < 4 y 5 > 2` por una etiqueta y **borra texto** (reproducido). Afecta a
  lo que se lee de Fandom, no al HTML; necesita su propia historia.
- La descripción de **series** que llega de Fandom pasa por la función de BL-SINOP1, así que un
  texto con solo entidades como `&ndash;` se quedaría igual (inferido de la función; no se ha
  comprobado esa vía con una ficha de serie).
- Títulos, y la sinopsis que llega del `ComicInfo.xml` de un archivo (no revisada).

**Benchmark (CLAUDE.md §13):** no se han consultado referencias externas; es un arreglo sobre lo
propio.
