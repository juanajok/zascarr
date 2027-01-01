# Medición de BL-INT8 en la Pi — 2026-12-24

- **Especificación:** [`especificacion-BL-INT8.md`](especificacion-BL-INT8.md), fase de diagnóstico.
- **Dónde:** la Pi, dentro del contenedor de la app, **solo lectura**, con autorización expresa del PO para el despliegue y la medición.
- **Versión desplegada:** `1b9da29d18a30c8062f05adf2f9d76f0c7196b40`. Orden: `zascarr-interpretar --registrados --sombra`, sin `--casos`.
- **Huellas:** archivos `a65c1649fecc`, módulos `9b7e6b9938c3`. Solo agregados: ni nombres, ni rutas, ni títulos.

## Conclusión

**B y C se aparcan** por la regla de §9: podrían identificar como máximo **5 pendientes en 5 grupos independientes**, y los umbrales son 30 y 10.

## Validez

| Comprobación | Resultado |
|---|---|
| Series, números, archivos y asignados, antes y después | 288, 4.560, 6.200 y 4.796, sin cambios (G-1) |
| Dos pasadas con otro orden y otro plan | Ningún archivo inestable |
| `sin_clasificar` y errores técnicos | 0 |
| Duración | 51 s (G-5: menos de 3 minutos) |
| Pico de memoria del contenedor, por muestreo | 289 de 512 MiB; sin reinicios |

## Por qué no se identifican los 1.404 pendientes

| Causa | Archivos | Carpetas |
|---|---:|---:|
| Sin serie candidata | 889 | 261 |
| Serie sin ese número | 161 | 23 |
| Título quizá mal leído | 158 | 35 |
| Información insuficiente | 96 | 29 |
| Varias ediciones | 57 | 11 |
| Numeración incompatible | 25 | 7 |
| Identificado | 16 | 6 |
| Formato incompatible | 2 | 1 |

- Sin serie candidata: 235 archivos tienen alguna serie parecida por debajo del umbral y 654, ninguna. **No se ha encontrado** no significa que no exista.
- Numeración incompatible: 20 acreditada, 0 ambigua y 5 sin función acreditada.
- Información insuficiente: 86 sin número y 10 cuyo número ya tiene archivos de otro título. Posibles obras enteras: 3.
- Títulos con el corte de cinco series empatado (H1 de BL-INT4): 3, con 8 archivos.

## Beneficio incremental (E6)

31 pendientes tienen una lectura adicional admisible: 15 ya se ven en «Por revisar» y 16 no. Solo 5 de los 31 tienen además una serie candidata.

## Altas por carpeta (E7)

Carpetas de un solo título sin serie candidata: 575 archivos en 235 carpetas.

| Tramo | Archivos | Carpetas |
|---|---:|---:|
| 1–2 | 193 | 168 |
| 3–4 | 160 | 46 |
| 5–9 | 80 | 13 |
| 10 o más | 142 | 8 |

- **Con 3 o más archivos: 382 archivos en 67 carpetas, que son 64 títulos.** Numeración correlativa en 57 carpetas (315 archivos), irregular en 7 (56) y sin
  números en 3 (11).
- En las carpetas mezcladas hay 27 grupos más de 3 o más archivos del mismo título, con 178 archivos.
- Con señales contradictorias: 1 carpeta, 4 archivos.
- El mismo título no prueba la misma serie. Es una estimación de decisiones, no de aciertos.

## Contraste con lo asignado

De 4.793 archivos asignados, 4.412 coinciden, 381 no tienen destino con el nombre y ninguno va a otra serie u otro número. Es concordancia, no acierto: parte del
catálogo se creó con esos mismos archivos.
