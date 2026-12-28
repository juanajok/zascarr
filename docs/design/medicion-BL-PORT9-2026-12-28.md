# Medición BL-PORT9 — dHash entre la portada local y la del número

**Fecha:** 2026-12-28.
**Entorno:** Pi `raspberrypi`, instalación `/opt/zascarr/zascarr` en `5c9c4c49` (incluye BL-PORT8),
contenedor `zascarr-orquestador`. La medición se hizo con el acceso que dio el PO, en solo lectura.
**Salida cruda:** [medicion-BL-PORT9-2026-12-28.json](medicion-BL-PORT9-2026-12-28.json).
**Script:** [`scripts/medicion/medir_portadas_candidatas.py`](../../scripts/medicion/medir_portadas_candidatas.py).

## Cómo se hizo

1. La base se abrió en una conexión de solo lectura. La población son los números con al menos un
   archivo vinculado, identificador de Comic Vine o Fandom, `is_missing = false` y `Issue.cover_url`.
2. Se eligieron 40 números distintos con `--muestra 40 --semilla 20261228` (muestra reproducible).
3. La portada local se extrajo con `ruta_previa_de_archivo` (BL-PORT8) a un directorio temporal.
   La portada de la fuente se descargó con `fetch_and_cache_cover` tal como la tiene guardada el
   enriquecedor, también a temporal. No se escribió en la base ni en la biblioteca.
4. Se comparó la portada local con la portada del número correcto y con las de los otros 39 números
   de la muestra mediante dHash de 64 bits y distancia de Hamming.

## Muestra

| | |
|---|---:|
| Población de números | 1.574 |
| Números muestreados | 40 |
| Por fuente | Comic Vine: 40; Fandom: 0 |
| Por formato | CBR: 36; CBZ: 4 |
| Portadas locales con huella | 39 de 40 |
| Portadas de fuente con huella | 40 de 40 |
| Pares correctos | 39 |
| Pares incorrectos | 1.482 (86 de la misma serie; 1.396 de otra serie) |

## Resultados

- **Pares correctos:** 31 de 39 tienen distancia ≤ 11. Los otros 8 se reparten en 26, 26, 29, 30,
  33, 35, 39 y 43.
- **Pares incorrectos:** el mínimo es 16; no hay ninguno con distancia ≤ 15.
- **Umbral:** el menor umbral que alcanza el máximo de aciertos correctos sin falsos positivos es
  **11/64**: acierta 31 pares correctos y no marca ningún par incorrecto. El máximo posible sin
  falsos positivos es 15/64, pero no añade ningún acierto y deja menos margen.
- **Puerta de §6:** cumple el mínimo de 20 pares correctos y 20 incorrectos, con 0 falsos positivos.

## Lectura y límites

- La muestra es **solo de Comic Vine**; no había números Fandom con portada en los archivos
  enlazados. El umbral no se ha medido contra Fandom.
- Los 8 pares correctos lejanos pueden ser una variante de portada, un archivo que no empieza por
  la portada o un vínculo ya incorrecto. La medición no corrige ni comprueba los vínculos existentes.
- Con estos datos, la **coincidencia positiva** (≤ 11) es la conclusión que se sostiene: ningún par
  incorrecto de la muestra cae en ese rango. La ausencia de coincidencia no separa con la misma
  fiabilidad a las portadas correctas variantes de las que apuntan a otro número/serie:
  las 8 correctas lejanas se solapan con las incorrectas. Un «no se parece» sería una pista, no una
  prueba, y la especificación ya prohíbe descartar o reordenar por él.
- No se ha activado ninguna insignia. La decisión de implementar solo la positiva, o también la
  negativa, queda para el PO a la vista de esta medición. La muestra no demuestra el
  comportamiento en toda la biblioteca.
- La salida no contiene nombres, rutas, títulos, URLs ni identificadores.
