# Benchmark BL-INT8 — Identificar a la vez serie, edición y número

> **Historia:** [BL-INT8](especificacion-BL-INT8.md). **Fecha:** 2026-12-24. **Nivel 2** (toca la identificación, base del ciclo de importación).
> **ZascArr contrastado:** `71ab00c6`. Es insumo: **decide el PO**. Todo sale de leer el código; no se ha ejecutado ningún proyecto ni copiado código.
> Completa, sin repetirlos, [`referencias-parser-matcher-2026-11-11.md`](referencias-parser-matcher-2026-11-11.md) y
> [`benchmark-BL-MATCH1-guarda-volumen.md`](benchmark-BL-MATCH1-guarda-volumen.md).

## Problema

Hoy el nombre se convierte en **un** número y con él se busca la serie. Si la lectura es mala o dudosa, el catálogo no puede corregirla. La pregunta es
si probar varias lecturas contra el catálogo identifica más archivos sin equivocarse más.

## Cómo lo resuelve cada una

| Referencia | Commit y código | Cómo decide |
|---|---|---|
| **Kapowarr** (GPL-3.0) | `c191dda`; `features/library_import.py` (`create_groups`), `implementations/matching.py` (`select_best_volume_result_for_file`) | Agrupa los archivos por serie, anual, tipo y año (±1). Descarta los volúmenes cuyo título no es idéntico o que tienen menos números que el grupo. Puntúa año, volumen y cantidad, y **devuelve siempre el primero**, aunque empate |
| **ComicTagger** (Apache-2.0) | `fa11a34`; `comictaggerlib/issueidentifier.py` (`identify`, `_filter_series`) | Exige serie y número. Filtra las series por título, editorial y año, se queda con las que **tienen ese número** y compara la portada. Distingue una buena, varias buenas, una mala, varias malas o ninguna |
| **beets** (MIT, música) | `c7422d1`; `beets/autotag/match.py` (`_recommendation`), `distance.py` | Compara el álbum entero con cada candidato, conserva la penalización de cada campo y da una recomendación: fuerte, media, baja o ninguna. Si el mejor no se parece bastante y hay otro cerca, **no recomienda**. Unas penalizaciones ponen techo a la recomendación |
| **Mylar3** (GPL-3.0) | `cdc94a4`; `mylar/librarysync.py` | Si los metadatos del archivo traen el identificador de Comic Vine, lo usa. Si no, sigue con lo leído del nombre |

Ninguna compara dos formas de decidir sobre la misma biblioteca sin aplicar ninguna. **ZascArr sí:** `zascarr-interpretar` (BL-INT1 y BL-INT4) ejecuta el
`decide()` real en una transacción de solo lectura que acaba en `ROLLBACK`, con recuentos y sin nombres.

## Supuestos que no valen aquí

- Kapowarr y ComicTagger preguntan a un catálogo completo (Comic Vine). El nuestro solo tiene lo que el coleccionista ha dado de alta: que falte una
  serie o un número **no prueba** que la lectura sea mala.
- Los que miran si el número existe dan por buena la lectura que encuentran. Aquí se mide aparte (E1).
- Kapowarr supone que los archivos de un grupo son del mismo volumen; aquí hay carpetas mixtas.
- ComicTagger abre el archivo y descarga portadas. Aquí no se abre nada.

## Resultado por idea

| Idea | De | Resultado | Motivo |
|---|---|---|---|
| Ejecutar las dos formas y comparar, sin aplicar | ZascArr | **Construir sobre lo propio** | Ya existen la transacción, los errores aislados y los recuentos |
| Quedarse con las series que tienen el número leído | ComicTagger | **Adaptar** | Tener el número apoya, no acredita; no tenerlo no descarta |
| Separar «varias buenas» de «ninguna» | ComicTagger | **Adoptar** | Son trabajos distintos: elegir o dar de alta |
| No decidir si dos candidatos quedan cerca | beets | **Adaptar** | Aquí se aplica siempre, no solo cuando el parecido es bajo. Es la regla de BL-INT7b: ante la duda, `indeterminada` |
| Conservar por qué pierde cada candidato | beets | **Adaptar** | Con motivos cerrados, sin pesos |
| Suma de puntos con pesos | Kapowarr, beets | **Descartar** | El PO la descartó en BL-INT7b; no hay verdad de referencia con la que ajustar pesos |
| Devolver siempre el mejor, aunque empate | Kapowarr | **Descartar** | Enlazaría por el orden de la lista |
| Decidir por carpeta entera | Kapowarr, beets | **Aplazar** | La señal de hermanos es circular si se mide con los vínculos; aquí solo se cuentan carpetas |
| Comparar portadas | ComicTagger | **Descartar** aquí | Exige abrir archivos y descargar imágenes |

## Matriz (pesos por defecto)

Puntuación de 1 a 5. Es un **juicio** sobre lo leído, no una medición.

| Criterio (peso) | Extender lo propio | Regla de Kapowarr | Regla de ComicTagger | Distancia de beets |
|---|---:|---:|---:|---:|
| Encaje con el Coleccionista (25) | 5 | 2 | 4 | 4 |
| Coste en Pi (20) | 4 | 5 | 1 | 4 |
| Seguridad, legalidad y licencia (20) | 5 | 5 | 4 | 5 |
| Cobertura del requisito (15) | 3 | 3 | 4 | 3 |
| Adaptabilidad (10) | 5 | 3 | 2 | 2 |
| Mantenimiento (5) | 5 | 4 | 5 | 5 |
| Coste de salida (5) | 5 | 5 | 4 | 5 |
| **Total (sobre 500)** | **450** | **370** | **325** | **395** |

## IGUALAR / MEJORAR

- **IGUALAR:** distinguir ninguna, una y varias identificaciones, y usar el número para elegir entre ediciones.
- **MEJORAR:** medir antes de cambiar nada. Se cumple si el informe dice cuántos archivos gana y cuántos contradice, frente a lo actual y sobre el mismo catálogo.

## NOT RUN

No se ha ejecutado ninguna referencia ni medido qué decidirían sobre esta biblioteca. De Mylar3 solo se ha leído el escaneo de la biblioteca.

**Caduca:** 2027-02-22, o antes si cambia la referencia o la historia.
