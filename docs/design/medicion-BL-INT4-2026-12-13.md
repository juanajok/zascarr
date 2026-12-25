# Medición de BL-INT4 en la Pi — 2026-12-13

- **Historia:** BL-INT4 · **Especificación:** [`especificacion-BL-INT4.md`](especificacion-BL-INT4.md) §8 (D9).
- **Dónde y cuándo:** la Pi, 2026-12-13, dentro del contenedor de la app, **solo lectura**, tres tandas con confirmación expresa y separada del operador.
- **Versión desplegada:** `BUILD_SHA` = `95aab1229c4f246aab951469616a9702551d531c` (incluye BL-INT4, `a0607390`, y el corpus BL-INT5).
- **Método (§8.4):** en cada tanda, el CLI **anterior** (`7b0c559a`, enviado por stdin; sus ficheros de `src` son idénticos a los de `c907df27`) y el **nuevo** (instalado, con `--detalle --contrastar`) se ejecutan uno tras otro sobre el **mismo estado del catálogo**. Como el CLI anterior no imprime `Catálogo: …`, series, números y archivos se contaron con un `SELECT` de solo lectura antes de la primera ejecución y tras cada una.
- Este informe contiene **solo agregados**: ni nombres, ni rutas, ni títulos. Las carpetas se nombran por ordinal o descripción sintética.

## Resultado

**Medición COMPLETA en las tres tandas.** 115 archivos evaluados (38 + 28 + 49), 115 de 115 comprobados, 0 `error_evaluacion`, 0 `sin_comprobar`.

| Tanda | Qué es | Archivos | Catálogo (series / números / archivos), antes y después de cada ejecución |
|---|---|---:|---|
| A | Cuatro carpetas de referencia (8, 11, 13 y 6 archivos) | 38 | 286 / 4413 / 6007, sin cambios |
| B | Carpeta de 28 archivos con edición española | 28 | 286 / 4418 / 6007, sin cambios |
| C | Carpeta de 49 archivos (29 vinculados + 20 pendientes) | 49 | 286 / 4418 / 6007, sin cambios |

Entre A y B los números pasaron de 4413 a 4418 por un cambio ajeno a la medición, **entre** tandas; dentro de cada tanda el catálogo fue estable, que es lo que exige §8.4.

### Diferencias entre CLI anterior y nuevo

| | Cambios |
|---|---:|
| Archivos con otra serie propuesta | 0 |
| Archivos con otro número leído | 0 |
| Archivos con otro veredicto | 0 |
| Errores técnicos (`error_evaluacion`) | 0 |
| Divergencias entre lecturas observadas (`serie_distinta`, `numero_distinto`, `solo_*_resuelve`) | 0 |

**Único cambio visible: el texto de la consola.**
- Tanda B: las 28 abstenciones llevan ahora el motivo `sin_serie` y su texto propio.
- Tanda C: los 20 pendientes con serie candidata y sin número en el catálogo salen como `candidata_sin_numero_en_catalogo` = 20; antes iban mezclados con las candidatas normales («Se puede organizar»). El veredicto de base sigue siendo `candidata`.
- En las tres tandas el CLI nuevo añade las líneas de formas leídas y, con `--contrastar`, las de contraste.

### Contadores de BL-INT4

| Contador | A | B | C |
|---|---:|---:|---:|
| Formas generadas / conservadas / seleccionadas | 38 / 38 / 38 | 28 / 28 / 28 | 49 / 49 / 49 |
| Formas consultadas al catálogo | 32 | 28 | 49 |
| Formas descartadas (empate / no elegida / límite) | 0 | 0 | 0 |
| `lecturas_propias` | 0 | 0 | 0 |
| `decisiones_coincidentes`, `serie_distinta`, `numero_distinto`, `solo_piloto_resuelve`, `solo_importador_resuelve`, `comparacion_no_posible` | 0 | 0 | 0 |
| Abstención por `sin_serie` | 0 | 28 | 0 |
| Abstención por `ambigua`, `falta_numero`, `contradiccion`, `sin_clasificar` | 0 | 0 | 0 |
| `candidata_sin_numero_en_catalogo` | 0 | 0 | 20 |

(En A, 6 archivos son tomos recopilatorios y no consultan al catálogo: 38 − 6 = 32.)

### Contraste con el catálogo

| Tanda | Vinculados actuales | Reproducen | Contradicen serie / número | Sin resolver | Pendientes | Con destino con número | Serie sin número | Sin destino | `sin_fila` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 26 (de 4 carpetas) | 15 | 0 / 0 | 11 | 12 | 0 | 0 | 12 | 0 |
| B | 0 | 0 | 0 / 0 | 0 | 28 | 0 | 0 | 28 | 0 |
| C | 29 | 29 | 0 / 0 | 0 | 20 | 0 | 20 | 0 | 0 |

**Lectura.** Que el piloto reproduzca un vínculo existente mide **concordancia con el catálogo**, no que el vínculo sea correcto. Los 11 «sin resolver» de la tanda A son archivos vinculados cuyo veredicto de pista de edición (`edicion_por_confirmar`) no propone destino; no son contradicciones.

## Conclusión y límites

**Fidelidad mejorada sin regresiones observadas en estas carpetas:** los veredictos, las series y los números no cambian, y se ganan los motivos de abstención, la separación de «serie candidata, falta el número» y el registro de formas.

**Limitaciones explícitas.**
1. `lecturas_propias`, las formas descartadas y las pistas editoriales sin contraste (`pista_sin_contraste`) valen **0 en las tres tandas**: solo están acreditados con el banco sintético, no con datos reales.
2. La mejora de la tanda C respecto a las 49 abstenciones de BL-INT1 se debe a que se creó a mano la serie y sus 29 números; **no** se atribuye a BL-INT4 (§8.5).
3. Cuatro carpetas de referencia y 115 archivos son una muestra pequeña; no sustituyen a las pruebas.
