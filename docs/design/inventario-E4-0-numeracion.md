# Inventario E4-0 — qué acredita cada fuente sobre numeración

> 2026-12-14. **Sin red, sin gasto, sin modelo.** Solo código del repositorio, pruebas con fixtures y la captura local CAP-A (cifras agregadas; nada de la biblioteca real).
> Procedencia de cada celda: **[R]** comprobado en respuesta real de la captura · **[S]** simulado en pruebas del repo · **[C]** deducido del código · **[?]** sin evidencia.

## 1. Matriz de capacidades

| Fuente | Acredita presencia | Acredita ausencia | Acredita límites | Peticiones extra | Evidencia disponible |
|---|---|---|---|---:|---|
| Comic Vine | **Por verificar** [?] (hay `first_issue`/`last_issue` en el detalle de volumen; lista solo paginando `/issues/`) | **No** [C] | **No acreditado**: extremos como referencias a números, semántica sin verificar [S][C] | 1 por volumen (extremos) | Búsqueda real: solo `count_of_issues`, sin extremos [R]; extremos solo en fixtures [S] |
| Tebeosfera | **Por verificar** [?] | **No** [C] | **Por verificar**: «Numeración: a a b» solo en la ficha de colección; el parser lo lee con `\\d+` [C] | 1 por colección | Búsqueda real: **sin** «Numeración» ni enlaces `/numeros/` (0 de 68 respuestas) [R]; **ninguna prueba ni fixture** del parser de «Numeración» [?] |
| GCD | **Indicios favorables** [R]: `issue_descriptors` y `active_issues` ya en la búsqueda | **No acreditado** [R] | **No acreditado** [R] | 0 | 1 ficha real: descriptores 1…6, 6 URL, **sin `issue_count`**, años 2001–2002; reproducido en `test_detalle_discovery_fu2.py` [S] |
| AniList | No aplicable [C] | No [C] | No [C] | 0 | Búsqueda real: 0 resultados en la captura [R]; `chapters`/`volumes` solo en código [C] |

## 2. Hallazgos por fuente

**GCD** — la única con evidencia positiva sin coste. Los descriptores son **texto** (`"1"`, no entero), pueden traer sufijos y especiales, y son los números **indexados en GCD**, no todos los publicados.
`issue_count` no apareció en la única respuesta real (muestra de 1: insuficiente para decir que nunca viene). La igualdad longitud de lista = cantidad **no** acreditaría exhaustividad por sí sola (E4-C4) y aquí ni siquiera hay cantidad.

**Comic Vine** — la búsqueda real trae `count_of_issues` y nada más de numeración. Los extremos exigen una petición de detalle por candidato. `first_issue`/`last_issue` son objetos con `issue_number` en texto: hay que tratarlos como
**observados, no como límites editoriales** (§10.3). Ninguna respuesta real de detalle en nuestra captura: lo único probado es lo que dicen las pruebas con fixtures.

**Tebeosfera** — el hallazgo es negativo: **en 68 respuestas reales de búsqueda no hay numeración alguna**; solo la ficha de colección (no capturada) la tiene. Hay riesgos de código a verificar con una ficha real antes de fiarse: «Numeración: 5» (un solo número) se
guarda como `inicio` aunque no sea un límite; los números con ceros, decimales, sufijos o texto no encajan en `\\d+` y se pierden; los enlaces `/numeros/` de la colección enumeran fichas, no necesariamente la serie completa.

**AniList** — nada que aportar a numeración editorial (D8).

## 3. Exhaustividad: qué podría acreditarla

Hoy **ninguna fuente declara** una lista como exhaustiva. Candidatos a estudiar (E4-0 con fixtures; cualquier comprobación en vivo, con autorización): (a) una fuente que dé a la vez lista y cantidad **y** declare que la serie está cerrada o completa;
(b) la cobertura de Comic Vine, que cuenta números pero no garantiza continuidad; (c) la ficha de Tebeosfera con rango explícito más lista completa de fichas. Sin esa señal, el comprobador solo producirá
**compatible por presencia** (lista parcial), **incompatible** con límites editoriales acreditados (que ninguna fuente da hoy) e **indeterminada** en el resto. Es un resultado útil: coincidencias positivas, contradicciones entre fuentes y explicar qué falta.

## 4. Casos que el comprobador debe tratar (a convertir en fixtures sintéticos en E4-1)

Decimales (`10.5`), ceros (`0`), sufijos (`12a`, `12-bis`), especiales y anuales, números repetidos, renumeración y reinicio de volumen, intervalos («1-3»), números como texto con espacios, y descriptores de GCD con prefijos. Todos → `indeterminada` salvo regla explícita.

## 5. Qué falta y qué pediría autorización

| Falta | Cómo se resuelve | Autorización |
|---|---|---|
| Respuesta real de detalle de volumen de Comic Vine | 1 petición por caso elegido | **Sí** (E4-2) |
| Ficha real de colección de Tebeosfera con «Numeración» | 1 petición por colección | **Sí** (E4-2) |
| Más de una respuesta real de GCD (¿`issue_count`?) | Ya hay 20 búsquedas sin resultado; hacen falta casos con resultado | **Sí** (E4-2) |
| Fixtures sintéticos de los casos de §4 | Código y pruebas | No |

**Conclusión de E4-0:** con lo disponible se puede diseñar el comprobador y probarlo con fixtures (E4-1), pero **no** afirmar su rendimiento real: la matriz tiene 6 celdas «por verificar» o «no acreditado» y una sola fuente (GCD) con evidencia real de presencia.
