# Reclasificación de los pendientes en la Pi y medición de después (BL-IA01c) — 2026-12-07

- **Historia:** BL-IA01c (PR #1439, fusionada en `3d79f9b`) · **Especificación:** [`especificacion-BL-IA01c.md`](especificacion-BL-IA01c.md) · **Medición:** BL-IA01 (`scripts/medicion/medir_ambiguedad_cola.py`, PR #1434).
- **Despliegue:** `update.sh --rama main` de `affc82e` a `3d79f9b` el 2026-12-07 a la 01:12 (copia verificada `update_20261207_011239.sql.gz`; restauración comprobada, 48 tablas). Contenedor con `BUILD_SHA=3d79f9b3…`.
- **Autorización:** `--aplicar` con autorización expresa del PO tras revisar `--simular`.
- Solo agregados: ni nombres, ni rutas, ni títulos, ni identificadores.

## 1. Simulación y aplicación (CA1)

| | `--simular` | `--aplicar` |
|---|---:|---:|
| Pendientes revisados | 614 | 614 |
| Con sugerencia nueva | 131 | 131 |
| Con la misma sugerencia | 10 | 10 |
| Sin sugerencia | 473 | 473 |
| Omitidos / errores | 0 / 0 | 0 / 0 |

Comprobado después en la base (solo lectura): **614** pendientes con la marca `reclasificacion` y **ninguno** vinculado ni con `match_status` distinto de `unsorted`. Nada se vinculó, movió ni borró. Se puede deshacer con `zascarr-reclasificar --deshacer`.

## 2. Cola antes y después (CA2, misma medición de BL-IA01)

| Clase (BL-IA01) | Antes (`affc82e`, 2026-12-06) | Después (`3d79f9b`, 2026-12-07) |
|---|---:|---:|
| `ambiguo:empate` | 0 | 3 |
| `ambiguo:bajo_umbral` | 5 | **71** |
| `no_ambiguo:sin_candidatos` | 308 | 246 |
| `no_ambiguo:sin_titulo` | 219 | 225 |
| `no_ambiguo:guarda_volumen` | 0 | 18 |
| `no_ambiguo:anual_sin_serie` / `guarda_especial` | 0 / 0 | 1 / 1 |
| `no_evaluable:motivo_desconocido` | 52 | 40 |
| `no_evaluable:obsoleto` | 21 | 0 |
| `no_evaluable:devuelto` | 9 | 9 |
| **Ambiguos** (cota inferior) | **5** (0,8 %) | **74** (12,1 %) |
| Cota superior | 87 (14,2 %) | 123 (20,0 %) |
| Veredicto G0 (diseño original) | `no_alcanzado` | `no_evaluable` |

Descriptivo de los 74 ambiguos: 38 con un solo candidato vigente; de los 36 con dos o más, 17 con diferencia < 0,05. Tradición del primer candidato: 59 grapa americana, 15 manga.

## 3. Lectura

1. **La reclasificación sola cambia la cola.** Con el emparejador de hoy, los casos con candidatos que el emparejador no se atrevió a elegir pasan de **5 a 74**; los obsoletos desaparecen (los candidatos ya apuntan a series vigentes) y aparecen 18 frenos de volumen que antes no estaban. Era necesario reclasificar antes de medir nada sobre el agente.
2. **«Sin título» quiere decir «sin título o sin número».** La nota `sin título/número tras capas 0-1` sale cuando el nombre no da **título y número a la vez** (`decidir_por_nombre` solo pasa el título si también hay número). El dimensionado (#1437) vio que los «sin título» de la muestra **sí tienen título**: la mayoría de estos 225 son, por tanto, pendientes **sin número reconocible**. Para el agente cambia la tarea: en este grupo no se trata de encontrar la serie, sino el **número**.
3. **Los 40 «motivo desconocido» son decisiones que hoy elegirían serie.** Verificado con una consulta agregada en la Pi: los **40** tienen `reclasificacion.resultado = sugerencia_nueva`, y su primera nota es «desempatado…» (30), «issue 'N' no registrado…», es decir, serie elegida pero número sin crear (4), «serie alternativa exacta» (3) o ninguna nota (3). El clasificador de BL-IA01, pensado para pendientes cuyo motivo es «no decidir», no los reconoce. La reclasificación los deja con esa serie primera en «Por revisar», para confirmar con un clic. **Limitación de BL-IA01**, no un fallo de la reclasificación.
4. **Los 9 «devuelto» siguen ahí** porque conservan `match_status_previo` (lo pone el borrado de series y la limpieza L3); la reclasificación no lo quita, a propósito.

## 4. Siguientes pasos

- **G0-b** parte de esta cola (punto de partida común): 246 sin serie candidata y 225 sin título o sin número, más los 74 ambiguos, con el diseño de #1438.
- Ajustar en la especificación de G0-b que el segundo grupo es «sin título **o sin número**».
- Si se quiere medir bien a los 40, el clasificador de BL-IA01 necesitaría una clase «el emparejador de hoy vincularía» (lectura de `reclasificacion.resultado`).
