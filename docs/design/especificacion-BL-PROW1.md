# Especificación — BL-PROW1: un indexador lento o roto no deja sin resultados a los demás

> **Issue:** [#1707](https://github.com/juanajok/zascarr/issues/1707) · P1 · M · 2027-01-01
> **Base:** apilada sobre BL-FORO3 (#1706).

## 1. Contrato

### R1 — Preguntar por grupos

- Con indexadores elegidos, `ProwlarrClient.search` pregunta en grupos de 4, todos a la vez y con el
  límite de 30 s de siempre por grupo. Prowlarr ya consulta a la vez los de una petición: la carga total
  no cambia, solo se reparte la espera.
- Si un grupo falla, se usan los resultados de los demás y se registra cuántos fallaron y de qué tipo.
  Si fallan todos, sale el primer error, como hasta ahora.
- Sin ninguno elegido sigue siendo una sola petición: no se sabe cuáles son sin preguntar antes.

### R2 — Resultados incompletos

- Categorías vacías o nulas, y tamaño o fuentes nulos, no tumban la búsqueda: cuentan como vacío o cero.
- Lo que no es un torrent (`protocol` distinto de `torrent`) se descarta: ningún cliente lo descarga.
  Si no lo dice, se acepta.

### R3 — Registro

`orchestrator.prowlarr_search_failed` lleva el tipo de error, sin la traza: no se podía leer y la
dirección puede llevar datos.

### R4 — Indexadores en pausa

- `list_indexers` marca los que Prowlarr tiene apartados (`/api/v1/indexerstatus`, `disabledTill` en el
  futuro). Si esa consulta falla, la lista sale igual y sin marcas.
- Ajustes lo enseña en cada uno: «En pausa en Prowlarr», con una frase que lo explica. ZascArr no
  cambia nada en Prowlarr.

## 2. Pruebas (`tests/test_prowlarr_grupos.py`)

| Criterio | Prueba |
|---|---|
| C01 | `test_un_grupo_que_falla_no_pierde_los_demas` |
| C02 | `test_si_fallan_todos_los_grupos_es_un_fallo` |
| C03 | `test_un_resultado_incompleto_no_tumba_la_busqueda` |
| C04 | `test_lo_que_no_es_torrent_se_descarta` |
| C05 | `test_el_registro_dice_el_tipo_sin_la_direccion` |
| C06 | `test_los_indexadores_en_pausa_se_marcan`, `test_sin_estado_la_lista_sale_igual`, `test_ajustes_ensena_la_pausa` |

## 3. Fuera de alcance

Quitar de la selección los que fallan y cambiar el turno de la lectura de novedades.
