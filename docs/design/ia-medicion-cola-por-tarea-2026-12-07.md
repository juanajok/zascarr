# Medición de la cola por tarea de G0-b (BL-IA01, clasificador v2) — 2026-12-07

- **Historia:** #1299 · **Especificación:** [`especificacion-BL-IA01.md`](especificacion-BL-IA01.md), §4.8 (revisión 2) · **Diseño:** `diseno-agente-investigar-pendiente.md` (#1438), §4.1–4.2.
- **Dónde:** la Pi, dentro del contenedor de la app, por stdin. **Versión desplegada:** `3d79f9b3` (con la cola ya reclasificada, BL-IA01c). **Script:** `f68e8126`.
- **Garantías:** solo lectura `on`, aislamiento `repeatable read`. Solo se leyó `file_path` de los pendientes «sin título», en memoria. Solo agregados.

## Resultado

Cola: **614** pendientes.

| Clase | Pendientes |
|---|---:|
| `ambiguo:empate` | 3 |
| `ambiguo:bajo_umbral` | 71 |
| `no_ambiguo:guarda_volumen` | 18 |
| `no_ambiguo:sin_candidatos` | 246 |
| `no_ambiguo:falta_numero` | **225** |
| `no_ambiguo:falta_titulo` / `falta_titulo_y_numero` | 0 / 0 |
| `no_ambiguo:sugerencia_actual` | 40 |
| `no_ambiguo:anual_sin_serie` / `guarda_especial` | 1 / 1 |
| `no_evaluable:devuelto` | 9 |
| `no_evaluable:motivo_desconocido` / `desfasado` / `obsoleto` / `sin_datos` | 0 |

### Por tarea de G0-b

| Tarea | Pendientes |
|---|---:|
| **Elegir entre varias ediciones** (empate, bajo umbral, freno de volumen) | **92** |
| **Encontrar una edición** cuando no hay candidata | **246** |
| **Identificar el número** | **225** |
| Fuera de G0-b (sugerencia actual, anual, especial, devueltos) | 51 |

**G0 del diseño original** (solo `ambiguo:*`): 74–83 (12,1 %–13,5 %), `no_alcanzado`. Con el clasificador v2 ya no queda nada sin evaluar salvo los 9 devueltos.

## Lectura

1. **Los 225 «sin título» son todos «falta el número».** Ninguno carece de título. La tarea del agente en ese grupo es **identificar el número**, no la serie.
2. **Los 40 «motivo desconocido» eran sugerencias que el emparejador ya ofrece** (`sugerencia_actual`) y quedan fuera de G0-b: se confirman con un clic en «Por revisar».
3. **Tamaño de la muestra.** Cada tarea necesita **al menos 29 propuestas concretas** para que el límite superior del 95 % del error pueda quedar por debajo del 10 % (§4.1 del diseño). Las propuestas concretas son solo una parte de los casos evaluados (el resto son abstenciones), así que la muestra debe ser mayor que 29. En **elegir edición** solo hay **92** pendientes: aunque se evalúen todos, harían falta propuestas concretas en al menos un 32 % de ellos; si el agente se abstiene más, la tarea quedará **inconclusa** por falta de evidencia, no rechazada.
