# Especificación — BL-FORO5: aprovechar cada visita al foro y encontrar los anuales

> **Issue:** [#1748](https://github.com/juanajok/zascarr/issues/1748) · P1 · M · 2027-01-02
> **Base:** BL-FORO4 (#1742) y BL-AMULE1. **Revisa** BL-FORO1 R3: lo leído vivía solo dentro de un ciclo.

## 1. Contrato

- `services/memoria_foro.py`: memoria del proceso con las listas de temas (por foro y consulta) y los enlaces de cada
  tema (por URL sin sesión). Como mucho 200 listas y 500 temas; se descarta lo más antiguo. Nada se guarda en disco ni
  en la base de datos, y no contiene contraseñas, cookies ni sesiones.
- Caducidad: 6 h en el ciclo; 10 min en «Buscar ahora». Un fallo, una espera o un tema ilegible no se guardan.
- `ForumScraper.memoria` es `None` por defecto (sin memoria, como hasta ahora). Solo la pone el orquestador.
- `ForumScraper.necesita_red(consulta, numero)`: falso si la lista y los temas que tocaría abrir están en memoria. En ese
  caso el orquestador no entra en el foro.
- Anuales: si la consulta acaba en «Annual» o «Anual» y no hay temas, se busca sin esa palabra. Los temas que la llevan
  van primero. La identidad sigue rechazando un número normal de la serie.
- Una página sin filas de resultados solo aporta los enlaces cuyo título contiene alguna palabra de la consulta.
- Orden de los temas: los que dicen «anual» si se pide uno; los que llevan todas las palabras enteras de la serie; los
  que llevan el número; y el orden del foro. El máximo sigue en 10 por búsqueda.
- No cambian los intervalos de cortesía, los textos ni los filtros.

## 2. Pruebas (`tests/test_foro_memoria.py`)

| Criterio | Prueba |
|---|---|
| C01 | `test_otro_deseo_de_la_serie_solo_abre_lo_que_falta`, `test_la_memoria_sirve_a_otro_ciclo` |
| C02 | `test_con_todo_en_memoria_no_se_entra` |
| C03 | `test_buscar_ahora_no_usa_lo_viejo`, `test_lo_caducado_se_vuelve_a_leer` |
| C04 | `test_una_espera_no_se_recuerda_pero_lo_leido_si`, `test_un_tema_ilegible_no_se_recuerda` |
| C05 | `test_un_anual_se_busca_en_los_temas_de_su_serie` |
| C06 | `test_una_pagina_vacia_no_abre_la_navegacion` |
| C07 | `test_primero_los_temas_con_el_nombre_entero` |
| C08 | las de cortesía e identidad que ya existen |
| Límite | `test_la_memoria_tiene_tope_y_no_guarda_la_sesion` |
