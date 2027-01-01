# Especificación — BL-DESC1: una descarga que no avanza se señala

> **Issue:** [#1708](https://github.com/juanajok/zascarr/issues/1708) · P1 · S · 2027-01-01
> **Base:** apilada sobre BL-PROW1 (#1707).

## 1. Contrato

- `estado_deseo.dias_sin_terminar(desde, ahora)`: días completos si son 7 o más; `None` si son menos o no
  hay fecha. `desde` es `last_searched_at`, que se fija al buscar y enviar: no hace falta una columna nueva.
- «Descargas en curso» lo usa solo si Transmission ha contestado y la descarga no está completa: «Lleva N
  días sin terminar. Si prefieres otra, pulsa «Volver a buscar» y después «Buscar ahora» para elegirla.»
- Con aMule no se dice nada: su web no da el avance.
- No se cancela, no se vuelve a buscar y no se cambia el estado del deseo.

## 2. Pruebas (`tests/test_descarga_parada.py`)

| Criterio | Prueba |
|---|---|
| C01 | `test_una_descarga_parada_dice_cuantos_dias_lleva` |
| C02 | `test_dias_sin_terminar`, `test_una_reciente_o_completa_no_lleva_aviso` |
| C03 | `test_si_transmission_no_contesta_no_se_afirma_nada` |
| C04 | `test_el_panel_no_cambia_el_deseo` |
