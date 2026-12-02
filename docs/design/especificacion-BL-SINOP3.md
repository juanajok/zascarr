# BL-SINOP3 — El texto de Fandom no pierde texto ni deja entidades en las series

> **Estado:** aprobada por el PO el 2026-12-02 con las propuestas D1–D3, fusionada en #1360 (`293a68b6`)
> y desplegada por el PO el mismo día. Pedida por el PO el mismo día.
> Recuento en la Pi hecho el mismo día (§6): ninguna entidad guardada, así que **no hay limpieza de
> lo guardado**.
> **Base:** `main` en `7f7ac481`. **Antecedentes:** [BL-SINOP1](especificacion-BL-SINOP1.md) y
> [BL-SINOP2](especificacion-BL-SINOP2.md), que dejaron estos dos puntos fuera de alcance.

## 1. Problema

Dos defectos de lo que se lee de una wiki Fandom, reproducidos con texto inventado y sin red.

### 1.1 Se borra texto que no es una etiqueta

`fandom.limpiar_markup` quita etiquetas buscando un `<` y el siguiente `>`, sin mirar qué hay detrás
del `<`. Todo lo que quede entre ambos se pierde:

| Entrada | Resultado hoy |
|---|---|
| `Si 3 < 4 y 5 > 2, bien` | `Si 3 2, bien` |
| `Vale 2 <5 y 4> 1` | `Vale 2 1` |
| `A <3 B` (sin `>` detrás) | `A <3 B` (bien) |
| `Hola <b>negrita</b> y<br/>fin` | `Hola negrita yfin` (las etiquetas se quitan bien; `<br/>` no deja espacio) |

Lo usan las fichas de serie, de número y de arco de Fandom (`get_volume`, `get_issue`, `get_arc`) y
fechas, tipos y créditos. Hay una segunda pérdida en el camino del número: el enriquecimiento pasa
la sinopsis de Fandom, que ya es texto, por `texto_plano`, que convierte `A <3 B` en `A`
(reproducido).

### 1.2 La descripción de una serie de Fandom con solo entidades «raras» se guarda con ellas

`get_volume` entrega `primer_parrafo(...)` sin traducir entidades. La serie lo guarda con
`sinopsis_de_fuente`, que solo traduce si el texto tiene alguna entidad de las de F4a
(`&amp; &lt; &gt; &quot; &#39; &nbsp;`) o una etiqueta:

| Entrada | Resultado hoy |
|---|---|
| `Serie de 1990&ndash;1995 &amp; m&aacute;s.` | `Serie de 1990–1995 & más.` (la presencia de `&amp;` lo salva) |
| `Serie de 1990&ndash;1995 y m&aacute;s.` | `Serie de 1990&ndash;1995 y m&aacute;s.` (se guarda así) |

La corrección que pensaba hacer en la consolidación de series no basta: esa función la usan todas las
fuentes, y no se debe ampliar su criterio (decisión D1 de BL-SINOP2).

## 2. Reglas

- **R1. Qué es una etiqueta en `limpiar_markup`.** Un `<` abre una etiqueta solo si lo que sigue es
  una letra ASCII, `/` y una letra, o `!`. Un `<` seguido de espacio, cifra u otro signo es texto, y
  el recorrido sigue siendo lineal (M-1 de SecOps). Lo que hoy se quita (`<b>`, `</b>`, `<br/>`,
  `<ref …>`, `<!-- … -->`) se sigue quitando.
- **R2. Series de Fandom.** `FandomClient.get_volume` entrega la descripción con las entidades
  traducidas (`texto_de_wiki`, BL-SINOP2). Así llega traducida a todo lo que consume la ficha: el
  enriquecimiento, la consolidación, Descubrir y el resto.
- **R3. Número de Fandom en el enriquecimiento.** La sinopsis de `get_issue` se guarda con
  `texto_de_wiki` y no con `texto_plano`, igual que ya hace la consolidación (BL-SINOP2 R4).
- **R4. Lo que escribe una persona no se toca.**
- **R5. Sin limpieza de lo guardado.** El recuento no encontró entidades guardadas (§6), y una
  descripción donde ya se borró texto **no se puede reconstruir** ni detectar.

**Límites aceptados.**

- `x<y y z>w` se sigue leyendo como una etiqueta, porque tiene la forma de una: lo mismo hace un
  analizador de HTML.
- `y<br/>fin` sigue pegando las palabras; es otro defecto y no se toca aquí.
- Un texto escrito en la wiki con entidades **dobles** (`&amp;amp;`) se traduce dos veces en las
  series (R2 y después F4a): llega como `&`, no como `&amp;`. En las sagas y los números, una vez.

## 3. Salidas y errores

- **Textos visibles en la web:** ninguno nuevo.
- **Datos que toca:** nada de lo ya guardado. R1–R3 cambian lo que se escribe a partir de ahora en
  `series.description` y en la sinopsis de los números.

## 4. Pruebas (una por criterio)

| # | Criterio | Prueba |
|---|---|---|
| C1 | R1 conserva `<` que no abre etiqueta | `test_limpiar_markup_conserva_el_menor_que` |
| C2 | R1 sigue quitando etiquetas, cierres, `<br/>`, `<ref>` y comentarios | `test_limpiar_markup_sigue_quitando_etiquetas` |
| C3 | R1 con cadenas largas de `<` y sin `>` sigue siendo lineal | `test_limpiar_markup_es_lineal_con_menores` |
| C4 | R2 `get_volume` traduce las entidades de la descripción, también si solo hay `&ndash;` | `test_get_volume_traduce_entidades` |
| C5 | R2 la serie guarda `1990–1995` | `test_serie_de_fandom_guarda_texto` |
| C6 | R3 el enriquecimiento guarda `A <3 B` y traduce entidades | `test_sinopsis_de_numero_de_fandom_conserva_texto` |
| C7 | R4 | `test_edicion_manual_no_limpia` (la ya existente de BL-SINOP1, sin cambios) |

C1, C4, C5 y C6 deben fallar antes de implementar. C2, C3 y C7 protegen comportamiento y pueden
nacer en verde.

## 5. Decisiones para el PO

| # | Decisión | Propuesta | Alternativa y coste |
|---|---|---|---|
| D1 | Dónde se traducen las entidades de la serie | En `get_volume` (R2): una sola vez, para todo lo que consume la ficha | En cada consumidor: la consolidación y el relleno usan una función común a todas las fuentes y no deben cambiar |
| D2 | Limpieza de lo guardado | **No hacerla:** el recuento dio 0 (§6) | Hacerla igualmente: código que hoy no limpiaría nada |
| D3 | `y<br/>fin` pega las palabras | Dejarlo fuera | Incluirlo: cambia el texto de todas las fichas de Fandom y necesita su propio criterio |

## 6. Medición previa y aceptación en la Pi

Antes de programar, un recuento de solo lectura (`READ ONLY` y `ROLLBACK`) de series y números con
alguna entidad `&…;`, por fuente de metadatos. Solo cifras.

**Resultado (2026-12-02, solo lectura, autorizado por el PO):** ninguna fila. Ni series ni números
con fuente de metadatos Fandom, y ninguna serie ni número con una entidad `&…;` guardada, de
cualquier fuente. El recuento no puede ver texto ya borrado por el defecto de §1.1.

Después de desplegar no hay nada que aplicar: el efecto se verá con la próxima ficha de Fandom que
se lea, y hoy ninguna serie ni número usa esa fuente.

**Resultado (2026-12-02).** #1360 fusionada con los cinco controles de CI en verde sobre `47caae11`;
antes, en local, las 17 pruebas nuevas y 311 relacionadas con Postgres. El PO avisó de que estaba
desplegada.

| Criterio | Resultado |
|---|---|
| Pruebas C1–C7, con el rojo acreditado en #1360 (7 fallaban, 10 protegían comportamiento) | **PASS** |
| Despliegue en la Pi | **NOT RUN** por mí: lo comunicó el PO; no comprobé la versión desplegada |
| Efecto con una ficha real de Fandom | **NOT RUN**: ninguna serie ni número usa esa fuente; lo cubren las pruebas |
| Lo ya guardado | Sin cambios: no se escribió nada en la base de datos |

## 7. Fuera de alcance

- Recuperar texto ya borrado: no se puede saber qué había.
- `y<br/>fin` (D3).
- Títulos, y la sinopsis que llega del `ComicInfo.xml` de un archivo.

**Benchmark (CLAUDE.md §13):** no se han consultado referencias externas; es un arreglo sobre lo
propio.
