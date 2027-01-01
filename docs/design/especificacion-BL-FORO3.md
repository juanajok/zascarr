# Especificación — BL-FORO3: lo que hay en el foro se encuentra entero

> **Issue:** [#1706](https://github.com/juanajok/zascarr/issues/1706) · P1 · M · 2027-01-01
> **Base:** apilada sobre BL-ENVIO1 (#1705).

## 1. Contrato

### R1 — Enlaces enteros (`forum_scraper.enlaces_de_html`)

- Un enlace entre comillas llega hasta su comilla de cierre, con espacios y apóstrofos; uno suelto en el
  texto, hasta el final de su formato (ed2k) o el primer espacio (magnet).
- Las entidades de HTML se deshacen antes de guardar el enlace: `&amp;dn=` es `&dn=`.
- Sin repetir y en el orden de la página.

### R2 — Qué temas se abren

- Sigue el máximo de 10 temas por búsqueda. Con un número pedido, van primero los temas cuyo título lo
  lleva, suelto o dentro de un tramo («1-25»); el resto conserva el orden del foro.
- Si quedan temas sin abrir, lo leído solo vale para ese número: el siguiente de la serie vuelve a
  preguntar. Si se abrieron todos, se comparte como en BL-FORO1.

### R3 — Espera a mitad

- Si el foro pide esperar con algún enlace ya leído, se usa lo leído y se deja de pedir. Sin ninguno, la
  espera se propaga como hasta ahora.
- Lo leído a medias no se comparte entre deseos. Si no sirve para el pedido, el deseo queda en espera,
  no en «ninguno coincide».

### R4 — Fallo del foro

- Si el foro no responde, no acepta el usuario o no deja leer ningún tema, y no hay nada que enviar ni
  que elegir, el motivo es «El foro no respondió o no aceptó tu usuario — se reintentará». Un resultado
  de otra fuente con otro nombre no lo tapa. Un fallo no se comparte entre deseos.

## 2. Pruebas (`tests/test_foro_entero.py`)

| Criterio | Prueba |
|---|---|
| C01 | `test_un_magnet_con_entidades_conserva_su_nombre` |
| C02 | `test_un_ed2k_llega_entero` |
| C03 | `test_se_abren_primero_los_temas_con_el_numero`, `test_con_temas_sin_abrir_el_siguiente_numero_vuelve_a_preguntar` |
| C04 | `test_una_espera_a_mitad_conserva_lo_leido`, `test_una_espera_sin_nada_leido_se_propaga`, `test_lo_leido_a_medias_que_no_sirve_es_una_espera` |
| C05 | `test_si_el_foro_falla_se_dice`, `test_los_temas_ilegibles_son_un_fallo` |

## 3. Fuera de alcance

Abrir más de 10 temas o leer las páginas siguientes de un tema.
