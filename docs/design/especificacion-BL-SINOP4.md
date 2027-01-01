# Especificación BL-SINOP4: sinopsis de las series que ya tienen su ficha de Comic Vine

**Estado:** 2026-12-24. Hecha dentro del encargo del PO de seguir de forma autónoma; el PO no la ha leído antes de
programar. Enmienda el [ADR 0019](../adr/0019-relleno-de-huecos-enricher-secundario.md). Parte de BL-UX28 (la consulta del
volumen pide la descripción).

**Benchmark (§13 de CLAUDE.md):** construir sobre lo propio. Se reutiliza el relleno por identificador ya guardado de SCR7
(solo vacíos, caché de 30 días, saneado, tope por ciclo); no hay comportamiento nuevo que comparar fuera.

## Problema

En la Pi, el 2026-12-24, 237 de 289 series no tienen sinopsis. De ellas, 132 son manuales, 90 tienen Comic Vine como fuente
y su identificador exacto, 12 son de Tebeosfera y 3 de GCD (dos fuentes que no dan sinopsis).

Esas 90 no la recibirían nunca: el ciclo automático salta toda serie con identificador y el relleno por identificador solo
cubre Metron, Open Library y GCD. Se quedaron así al asociarlas por identificador, sin copiar su ficha.

**Medido antes de automatizar:** de 20 de esas 90, elegidas por orden de `md5(id)`, 19 tienen sinopsis en Comic Vine. La
otra (Catwoman, 42722) no salió entre los 10 primeros resultados de la búsqueda: no se sabe.

**Las 132 manuales quedan fuera.** De una muestra de 20 buscadas por título: 6 con una edición clara y sinopsis, 5 con
varias ediciones entre las que hay que elegir y 9 sin nada útil. Emparejar por título acertaría en pocas y se equivocaría
de edición en otras; siguen con «Asociar» en su ficha, una a una.

## Contrato

1. En cada ciclo, tras el relleno de SCR7, se consulta en Comic Vine por `comic_vine_id` hasta **5** series que cumplan
   todo: `metadata_source = comic_vine`, con `comic_vine_id`, sinopsis vacía y no protegida, y sin consulta en los últimos
   30 días. Orden: `id`.
2. Solo escribe `description`, con el saneado de SCR7 (texto sin HTML, 4.000 caracteres). Anota el intento en
   `metadata_["relleno"]["comic_vine"]`, también si la fuente no tiene sinopsis o la ficha no existe.
3. Con Comic Vine apagada o sin clave no se consulta ni la base de datos.
4. Un fallo de red, de cortesía o de la API corta el paso en ese ciclo, sin anotar el intento. Excepción: una ficha que
   supera el tope de tamaño se anota y se sigue con la siguiente; si no, esa serie bloquearía el paso en cada ciclo.
5. `get_volume` deja de confundir un error de la API (clave no válida, límite) con «no existe»: si la respuesta trae un
   `error` distinto de `OK` y no es el código 101 (no encontrada), lanza `ErrorDePeticion`.
6. No cambian pantallas, textos, ajustes, `LEGAL.md` ni el modelo. La atribución es la misma que ya tienen las series cuya
   sinopsis viene de Comic Vine, porque solo se tocan series de esa fuente.

Con el ciclo de 120 minutos, 90 series tardan unas 36 horas.

## Pruebas

| Criterio | Prueba |
|---|---|
| 1, 2 | `test_sinopsis_cv_pg.py::test_solo_elige_series_de_comic_vine_sin_sinopsis_y_sin_intento_reciente` |
| 1 | `test_sinopsis_cv_pg.py::test_cinco_por_ciclo_y_el_siguiente_avanza` |
| 2 | `test_sinopsis_cv.py::test_escribe_solo_la_sinopsis_sin_html_y_anota_el_intento` |
| 2 | `test_sinopsis_cv.py::test_sin_sinopsis_en_la_fuente_anota_el_intento` |
| 3 | `test_sinopsis_cv.py::test_sin_cliente_no_toca_la_bd` · `test_sin_clave_el_ciclo_no_lo_llama` |
| 4 | `test_sinopsis_cv.py::test_un_fallo_corta_el_ciclo_sin_anotar` |
| 4 | `test_sinopsis_cv.py::test_una_ficha_demasiado_grande_no_bloquea_las_demas` |
| 5 | `test_sinopsis_cv.py::test_un_error_de_la_api_no_es_no_existe` |
