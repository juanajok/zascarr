# Especificación — BL-FORO4: lo que está en el foro se descarga antes que lo de Prowlarr

> **Issue:** [#1742](https://github.com/juanajok/zascarr/issues/1742) · P1 · S · 2027-01-02
> **Revisa:** el orden «torrents antes que ed2k» entre fuentes distintas
> (`benchmark-deseados-prowlarr-foro-2026-11-15.md`, recomendación 3). Lo decide el coleccionista: el foro es su fuente
> principal. Solo afecta a quien tiene el foro encendido.

## 1. Contrato

- `_ranked_candidates` ordena por: 1) fuente, el foro primero; 2) torrents antes que ed2k; 3) puntuación.
- Las fuentes se siguen consultando a la vez. Si el foro pide esperar o falla, se usa lo de las demás, como hasta ahora.
- Lista guardada: tras un fallo que no es del enlace, no se vuelve a probar ese cliente en la pasada, pero sí los
  candidatos que usan otro. Toda la pasada cuenta como un solo fallo.
- No cambian los filtros (identidad, tamaño, idioma, nadie lo comparte) ni los textos.

## 2. Pruebas

| Criterio | Prueba |
|---|---|
| C01, C02 | `test_el_foro_va_delante_y_cada_fuente_conserva_su_orden` |
| C03 | `test_el_ciclo_descarga_del_foro_y_si_no_puede_sigue` |
| C04 | `test_con_lo_guardado_un_cliente_caido_no_frena_al_otro` |
| C05 | `test_el_foro_no_se_salta_los_filtros` |
