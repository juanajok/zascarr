# Benchmark BL-INT1 — Varias interpretaciones de un nombre de archivo

> **Historia:** [BL-INT1](especificacion-BL-INT1.md) (ID propuesto; decide el PO). **Fecha:** 2026-12-11.
> **Nivel 1** (piloto de solo lectura, reversible, sobre servicios existentes; el PO puede subirlo a 2).
> **ZascArr contrastado:** `origin/main` = `ec46878b`. Es insumo: **no aprueba nada**.
> Los ejemplos son **sintéticos**; ningún nombre, ruta ni título de la biblioteca real figura aquí.

## Problema local y estado real del código

Caso real (resuelto a mano con el asistente de carpetas): cuatro carpetas con cuatro formas de nombre que
el flujo «un nombre → un `ParsedComicName` → una decisión» no distingue. Comprobado en `origin/main`
(ejecutando `parse_comic_filename` sobre nombres sintéticos y leyendo el código):

| Patrón sintético | Hoy | Consecuencia |
|---|---|---|
| `Titulo Ficticio #05 [Grupo Escaneo].cbz` y `… #05 [Traducción Aficionados].cbz` | Los corchetes se **borran** (`naming.py:686`); ambos dan serie «Titulo Ficticio», número 5 | Se pierde la única señal que distingue las dos copias |
| Carpeta con «(Panini)» y serie solo-original en fuentes | `parse_comic_filename` no tiene campo de editorial; `Series.publisher_id` existe, pero el matcher no lo mira | La edición se asocia a la ficha del original por título |
| `Obra Inventada Volumen 1 (01-07).cbz` | serie «Obra Inventada **Volumen**», número «1», `is_pack=True` | Título contaminado y número inventado (el volumen hace de número) |
| `Serie Falsa #10.cbz` en carpeta homogénea | Serie y número correctos | Caso base; el hueco no se informa |

Existe ya y **se reutiliza**: `is_pack` y rangos (`NUMBER_RANGE_PATTERN`), `edition_kind`, `otros_numeros_candidatos`
(BL-PARSE1), guarda de volumen (`core/volumen.py`, BL-MATCH1), `_desempatar_por_numero` (BL-PARSE2), la señal
de carpeta (`_desempatar_por_carpeta`, `pistas_de_carpeta`), el rol `edicion_propia`/`obra_referencia`
(`core/consolidacion/ambitos.py`, ADR 0020) y `zascarr-reclasificar --simular`.
**No existe:** más de una interpretación por nombre, etiquetas de copia, clasificación de «traducción», editorial
en el parser, tipo de obra «recopilatorio» frente a «ilegible», informe de huecos por carpeta.

## Referencias

| Referencia | Estado |
|---|---|
| Kapowarr (GPL-3.0) y Mylar3 (GPL-3.0) | Ya leídas para [BL-MATCH1](benchmark-BL-MATCH1-guarda-volumen.md) (`c191dda6`, `cdc94a44`): un resultado por archivo, volumen y año como discriminadores, sin interpretaciones alternativas en lo leído. **No releídas para esta ficha: NOT RUN.** |
| Sonarr/Radarr | **NOT RUN.** Su parser entrega un único `ParsedInfo` por release; es una creencia previa, no verificada aquí. |

Sin código copiado. La ficha caduca a los ~60 días (2027-02-09) o si cambia la historia.

## Resultado por idea

| Idea | Resultado | Motivo |
|---|---|---|
| Parser con varias interpretaciones ordenadas | **Construir sobre lo propio** | Ninguna referencia leída lo hace; la base (`ParsedComicName`, cohorte, guardas) es nuestra |
| Etiquetas de copia en corchetes | **Mejorar** | Hueco probado hoy (tabla): se descartan. Criterio de «mejor»: dos copias distinguibles sin vincular nada solo |
| Edición/editorial como fragmento con rol | **Adaptar** | Reutiliza ADR 0020 (otra edición = otra serie) y `Publisher`; solo informa |
| Recopilatorio ≠ ilegible | **Construir sobre lo propio** | `is_pack` y «publicación sin número» ya existen; falta separarlos de «ilegible» |
| Informe de huecos por carpeta | **Adaptar** (idea de «faltantes» de Sonarr/Mylar, NOT RUN) | Informar, nunca rellenar |
| Vincular automáticamente por la mejor interpretación | **Descartar** | «El sistema informa, la persona decide» |

## Invariantes

No vincula, no mueve, no escribe en BD ni en disco; no abre archivos; sin red; sin dependencias nuevas;
RAM acotada (Pi); medir antes de automatizar.

## IGUALAR / MEJORAR

- **Igualar:** el caso base (carpeta homogénea con hueco) no cambia ni un resultado respecto al matcher actual.
- **Mejorar (con evidencia):** distinguir copias, edición propia y recopilatorio; evidencia en la tabla de arriba.

## NOT RUN

Lectura nueva de Kapowarr, Mylar3, Sonarr; ejecución del embudo sobre la biblioteca real (lo hará el PO, solo
con cifras agregadas); comprobación de si `clave_de_coleccion` distingue las dos copias del caso 1 (la
prueba de caracterización de la fase `test:` lo fijará antes de programar nada).
