# Benchmark BL-MATCH1 — Volumen contradictorio al enlazar un archivo

> **Historia:** [BL-MATCH1](especificacion-BL-MATCH1.md). **Fecha:** 2026-11-30. **Nivel 2** (toca el ciclo de
> importación). **ZascArr contrastado:** `d1ec7760`. Es insumo: **decide el PO**.

## Problema y datos de partida

El matcher enlaza por título aunque el archivo o su carpeta declaren otro volumen. Repite 80 enlaces
erróneos; la regla A aprobada frena 51 y ninguno no erróneo (especificación §5).

## Referencias consultadas (leídas, no ejecutadas)

| Referencia | Commit | Código leído | Pruebas de la regla |
|---|---|---|---|
| [Kapowarr](https://github.com/Casvt/Kapowarr) (GPL-3.0) | `c191dda6` (2026-09-14) | `backend/implementations/matching.py` (`match_volume_number`, `file_importing_filter`, `folder_extraction_filter`), `implementations/file_matching.py`, `base/file_extraction.py` (patrones de volumen), `features/library_import.py` (propuesta de importación) | No las encontré en `tests/` |
| [Mylar3](https://github.com/mylar3/mylar3) (GPL-3.0) | `cdc94a44` (2025-08-17) | `mylar/PostProcessor.py`, verificación `ISSUE-VERIFY` del posproceso manual (hacia las líneas 1118–1300) | No las encontré en el árbol |

No se ha copiado código.

## Cómo lo resuelve cada una

**Kapowarr.** Al escanear la carpeta **de un volumen ya asignado**, un archivo entra si coincide el número de
volumen **o** el año (margen de 1). El número de volumen del archivo puede ser el ordinal o **el año** del
volumen. Si el archivo no trae volumen, no coincide por volumen y decide el año. Si el volumen es de tipo
«volumen como número», el marcador se compara con los números. Sus patrones de volumen reconocen `v`, `vol` y
`volume` (y otros alfabetos y números romanos); no vi «Tomo».

**Mylar3**, en el posproceso. Compara la etiqueta de volumen del archivo con la de la serie vigilada. Una
etiqueta de **cuatro cifras se compara con el año de inicio**. Si la serie no tiene etiqueta, la trata como
**vol. 1**. Cuenta cuántas series vigiladas comparten título: con una sola, es más permisivo. Si el volumen
falla, **el año de publicación del número** que diga el nombre puede aceptar el archivo igualmente.

## Supuestos que no valen en ZascArr

- Las dos parten de que cada serie viene de Comic Vine, con año y números. En ZascArr, de 271 series solo 47
  tienen volumen explícito, y hay fichas sin año ni id de fuente.
- Las dos deciden **dentro de series que el usuario ya vigila**. ZascArr decide contra todo el catálogo por
  título, sobre una biblioteca que ya existe.
- Ninguna está pensada para «Tomo» en español.

## Resultado por idea

| Idea | De | Resultado | Motivo y evidencia (captura de 2026-11-30) |
|---|---|---|---|
| Un volumen que es «el propio número» no se compara como volumen de serie | Kapowarr | **Construir sobre lo propio** | R1 ya lo excluye (C5) |
| Un volumen de cuatro cifras es un año, no un ordinal | Las dos | **Adaptar** (enmienda E1) | El parser de ZascArr lee «v2016» y «Vol 2016» como volumen 2016: con la especificación actual, frenaría una serie `volume = 2` correcta. Ellas lo comparan con el año; aquí se propone **no compararlo**, que deja el comportamiento de hoy. En la captura hay 0 casos entre 2.210 vinculados con volumen declarado |
| «Tomo» no es el volumen de una serie | Kapowarr no lo reconoce (según lo leído) | **Mejorar** (enmienda E2) | Una carpeta «Serie Tomo 2» suele ser un tomo. La especificación aprobada lo cuenta hoy como volumen. En la captura, 0 archivos dependen de una carpeta así y A sigue frenando 51. El criterio de mejora es una prueba: no frena |
| El año puede rescatar un volumen que no coincide | Las dos | **Descartar** por ahora | Con año de carpeta o del nombre, A sigue frenando 51: no cambia ningún caso medido. El año del nombre es el de la grapa, no el de inicio (BL-VINC1 §5.3). Sin ningún caso, añadiría una vía de enlace sin prueba |
| Serie sin volumen = vol. 1 | Mylar3 | **Descartar** | Frenaría 601 enlaces: los 80 erróneos y **521 no erróneos** |
| Más permisivo si solo hay una serie con ese título | Mylar3 | **Descartar** | Es justo el fallo medido: una única candidata se enlaza aunque el volumen contradiga |
| Números romanos y otros alfabetos | Kapowarr | **Descartar** | Fuera del problema; no hay caso en las mediciones |
| Frenar y preguntar, con el motivo a la vista | — | **Construir sobre lo propio** | «Por revisar» ya existe (R3, §4) |

## Matriz (pesos por defecto, sin cambios)

Puntuación de 1 a 5. Es un **juicio** sobre lo leído, no una medición, y compara reglas, no aplicaciones.

| Criterio (peso) | A con E1 y E2 | Regla de Kapowarr (volumen o año) | Regla de Mylar3 |
|---|---:|---:|---:|
| Encaje con el flujo del Coleccionista (25) | 4 | 3 | 2 |
| Coste en Pi (20) | 5 | 5 | 4 |
| Seguridad, legalidad y licencia (20) | 5 | 5 | 5 |
| Cobertura del requisito (15) | 3 | 3 | 4 |
| Adaptabilidad al stack y al modelo (10) | 5 | 3 | 2 |
| Mantenimiento de la referencia (5) | 5 | 4 | 3 |
| Lock-in y coste de salida (5) | 5 | 5 | 5 |
| **Total (sobre 500)** | **445** | **395** | **350** |

La columna de Mylar3 cubre más porque con «vol. 1 por defecto» frena los 80, a costa de 521 no erróneos.

## Invariantes de ZascArr

No elige otra serie, no cambia vínculos, no mueve nada que hoy no moviera, la asignación a mano no se frena y
no añade consultas por archivo en la Pi.

## IGUALAR / MEJORAR

- **IGUALAR:** un volumen contradictorio no se enlaza sin más (las dos lo comprueban); un marcador que es el
  número no se toma por volumen; una etiqueta que es un año no se toma por ordinal.
- **MEJORAR:** enseñar el motivo en la tarjeta (C13) y no tratar «Tomo» como volumen (E2).

## Casos de prueba antes de implementar (si se aprueban E1 y E2)

- **C18 (E1):** archivo «… v2016» o carpeta «Vol 2016» contra una serie `volume = 2`: no frena.
- **C19 (E2):** carpeta «Serie Tomo 2» y un archivo sin volumen contra una serie `volume = 1`: no frena.

## NOT RUN

- No se ha ejecutado Kapowarr ni Mylar3: todo sale de leer el código.
- De Mylar3 no se ha revisado la búsqueda de descargas ni todo `filechecker.py`.
- No se ha medido qué habrían decidido ellas sobre esta biblioteca; las cifras aplican **ideas** sueltas sobre
  las decisiones de ZascArr.

**Caduca:** 2027-01-29, o antes si cambia la referencia o la historia.
