# U10 — Agrupaciones (F4): resultados (2026-12-14)

> **Es una simulación con agentes de IA, no una sesión con personas.** Cinco subagentes interpretaron a cinco
> coleccionistas no técnicos y siguieron [`ficha-agrupaciones-F4.md`](ficha-agrupaciones-F4.md) con una mejora:
> **tres menús** (A actual, B «Agrupaciones» y **C = el actual con frases explicativas**, la variante que la
> simulación anterior pidió). No hay clics ni tiempos reales. Se acepta como evidencia por decisión expresa del
> PO, con la deuda visible: [`decision-agrupaciones-F4-2026-12-14.md`](decision-agrupaciones-F4-2026-12-14.md).
> Antecedente: [`resultados-agrupaciones-F4-simulacion.md`](resultados-agrupaciones-F4-simulacion.md) (3 personas, 2 menús).

## Cómo se hizo

- **Cinco perfiles:** P1 (61, tebeo español, tablet, lento), P2 (29, manga, móvil, impaciente), P3 (45, grapa y
  crossovers, portátil, metódico), P4 (53, franco-belga, sobremesa, desconfiado), P5 (37, superhéroes e
  infantil, móvil, sin tiempo).
- **Orden de menús rotado:** P1 A·B·C, P2 B·C·A, P3 C·A·B, P4 B·A·C, P5 C·B·A. Los menús se presentaron como
  «Menú 1/2/3», sin decir cuál es el actual ni el propuesto; los enunciados de las tareas cambian con la posición.
- Cada agente leyó **solo** su fichero de prueba (generado por
  [`generar_prueba_agrupaciones_F4.py`](generar_prueba_agrupaciones_F4.py), reproducible); no vio la ficha, el
  repositorio ni los resultados de los demás. Se les pidió que no acertaran por cortesía.
- Las tarjetas y las tareas son las de la ficha §4 y §5 (T3 se amplía a la tercera redacción por menú).

## Parte 1 — Clasificación de tarjetas

| Pareja | Personas que la juntan |
|---|---|
| **Colecciones + Listas** (tarjetas 1–3 con 4–5) | **0 de 5** |
| **Listas + Sagas** (4–5 con 6–7) | **5 de 5** (en P5, la 5 quedó suelta) |
| Colecciones + Búsquedas guardadas | 0 de 5 (P3 puso la 3 con las búsquedas) |
| Las distractoras mezcladas con las cuatro cosas | 0 de 5 |

- **Nombres de montón (literal):** Colecciones: «Grupos que armo yo», «Lo que yo armo», «Mis grupos de series»,
  «Lo que quiero que se busque solo», «Que el programa busque solo». Listas + sagas: «Orden para leer», «Para
  leer en orden», «Mis órdenes de lectura», «Mis cosas para leer y seguir». Búsquedas: «Búsquedas que repito»,
  «Mis búsquedas», «Guardar búsquedas», «Buscar lo mío». **Nadie dijo «Agrupaciones».**
- Dudas repetidas: **6 y 7** («¿no es lo mismo que mi orden?», 5 de 5), la **3** («ver series de una editorial»
  parece un filtro, no un grupo, 4 de 5) y la **12** («lo que me falta»: suelta o con lo que tengo).
- La **5** («pasar a otro programa») asusta a P4: «¿se lleva mis cosas fuera?».

## Parte 2 — Prueba de menú (primer clic correcto en todas las filas; lo que cambia es la duda)

Duda = «Sí» en la columna «duda» del informe de cada persona (más de 5 s o vuelta atrás).

| | A (actual) | B («Agrupaciones») | C (actual + frases) |
|---|---|---|---|
| T1 · orden de lectura | **5 de 5** dudan (¿Listas o «Sagas en orden»?) | 1 de 5 | 2 de 5 |
| T2 · búsqueda guardada | 3 de 5 | **4 de 5** | 2 de 5 |
| T3 · series que se buscan solas | **5 de 5** («¿qué es una colección aquí?») | 2 de 5 | **0 de 5** |
| **Total (de 15)** | **13** | **7** | **4** |

- **C es el menú con menos dudas** y ninguna persona se equivocó de entrada en él.
- **B no empeora por la reunión, sino por Biblioteca:** en T2 **las cinco personas esperaban encontrar la
  búsqueda guardada en Biblioteca** («iba a pulsar Biblioteca», «lo esperaba dentro de la Biblioteca»,
  «¿por qué está aquí y no en Biblioteca?»); P3 y P5 la abrieron antes de volver atrás. Es la única tarea en que
  B va peor que A en primer clic.
- En A, Colecciones se lee como «mi colección entera» y Listas no se distingue de Sagas: las frases lo resuelven
  (C) sin necesidad de una entrada nueva.

## Parte 3 — Preguntas finales

| Pregunta | Resultado |
|---|---|
| Menú más claro | **C: 5 de 5.** |
| Menú más confuso | **A: 5 de 5.** |
| ¿«Agrupaciones» es buena palabra? | **No: 5 de 5** («de oficina», «de mudanzas», «no me suena a tebeos»). |
| Cómo la llamarían | «Mis listas y colecciones» (P1, P5), «Mis listas y grupos» (P3), «Mis listas» o «Mis cosas» (P2, P4). |
| Palabras que suenan a mover o renombrar archivos | **«Organizar»: 5 de 5.** «Agrupaciones»: un poco, 5 de 5. «Colecciones» y «Listas»: ninguna. |
| ¿Lista de lectura y saga son lo mismo? | **Distintas pero se confunden: 5 de 5** («sin la frase usaría una u otra»). |
| Lo que tranquilizaría (P4, P5) | Decir claro que **no toca los archivos**. |

## Regla de decisión (§6 de la ficha), aplicada tal cual (5 personas: «≥ 4 de 5»)

| Fila | ¿Se cumple? |
|---|---|
| Adoptar: ≥ 4 de 5 juntan Colecciones y Listas y B no empeora ningún primer clic | **No** (0 de 5; y en T2 todos esperaban Biblioteca). |
| Adaptar: juntan solo dos de las cuatro cosas | **No** como la ficha la prevé: la pareja que sí juntan es **Listas + Sagas** (5 de 5), distinta de la planteada, y ya están a un clic dentro de Biblioteca y de Listas. |
| **Descartar: no las juntan, o B empeora el primer clic en una tarea** | **Sí, por las dos vías.** |
| Montón con nombre que sugiera mover o borrar | No (ningún montón); «Organizar» ya estaba descartada. |

**Resultado: descartar la entrada «Agrupaciones».** Esta vez los dos criterios no se contradicen: la variante C
separa la causa. **La mejora que aparecía con el menú B venía de las frases, no de reunir las cuatro cosas**
(C: 4 dudas; B: 7; A: 13).

## Qué se desprende para BL-UX12

1. **No se crea la entrada.** D6 queda cerrada («Agrupaciones» descartada; ninguna palabra que decidir).
2. **Frases explicativas** donde se elige: bajo Colecciones y Listas en el menú y bajo «Sagas en orden» y
   «Búsquedas guardadas» en Biblioteca. Las cuatro que se probaron están en el script.
3. **Lista y saga se enlazan entre sí** con la diferencia en una frase («tu orden» frente a «la historia»): es
   el parentesco que los cinco ven.
4. **«Colecciones» suena a «toda mi tebeoteca»** (P1, P2, P3, P4, P5 lo dudan en A): la frase la sitúa; si no
   basta, es una decisión de glosario aparte.
5. **Decir que no toca los archivos** junto a las acciones que crean grupos o listas (P4, P5).
6. **No probado aquí, y no se decide aquí:** el reordenado del menú móvil («Más») que la ficha §6 prevé como
   alternativa. Va a la especificación con su propia comprobación a 375 px.

## Límites

- Cinco personajes del mismo modelo comparten sesgos y vocabulario; esperan menos fallos reales que personas
  (ya observado en la simulación anterior). **No hay representatividad, tiempos ni tasas.**
- La duda es la que declara el agente; no se ha medido nada en pantalla ni en un móvil.
- Las tarjetas contienen las palabras que se quieren descubrir («búsqueda», «orden»).
- Las frases de C y de B son las mismas: la comparación es limpia, pero las frases no se han probado con otras
  redacciones.
- **Deuda:** la sesión real con 3–5 coleccionistas sigue pendiente; cuando se haga, repetirá esta ficha con los
  tres menús y sustituirá esta decisión si la contradice.
