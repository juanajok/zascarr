# Especificación BL-NUM1: que la cuenta de números de una serie cuadre

**Estado:** **aprobada por el PO el 2026-12-25**, con D1 a D4 según lo recomendado; **hecha y comprobada en la Pi el 2026-12-26**. Sale del hallazgo E1 de la
[revisión UX](revision-ux-coleccionista-2026-12-17.md) y cierra la deuda del rango `1..total_issues` anotada en
[`BACKLOG.md`](../BACKLOG.md) y en el [benchmark D8](benchmark-D8-politica-busqueda.md). Enmienda el
[ADR 0019](../adr/0019-relleno-de-huecos-enricher-secundario.md).

**Historia.** Como coleccionista, quiero que lo que tengo y lo que me falta sumen el total de la serie, y que no me falte
un número que no existe, para fiarme de la ficha y no buscar tebeos inventados.

## Problema

ZascArr guarda de Comic Vine **cuántos** números tiene una serie, no **cuáles**. Con ese total supone que van del 1 al
total. La ficha de Flashpoint dice «6 números en total — 6 en tu biblioteca, 1 te falta» y pide un #6 que no existe.

**Medido en la Pi el 2026-12-25, en solo lectura.** 58 series enseñan la cuenta y en 9 no suma. Se han comparado con su
ficha pública de Comic Vine 31 series: esas 9, una muestra de 20 de las otras 49 (por orden de `md5(id)`) y otras 2 que
buscan solas lo que les falta.

| Causa | Series | Qué pasa |
|---|---|---|
| La lista incluye números especiales | 6 | Animal Man va del 0 al 29 (30). WildC.A.T.s, del 0 al 50 (51). Shadow of the Bat (96) y Booster Gold (49) suman el #0 y el #1.000.000. The Flash (250), además, el #½. Batman (716) va del 0 al 713 más el #1.000.000; queda una entrada sin identificar |
| El total guardado es viejo | 2 | Flashpoint guarda 6 y hoy son 5. Absolute Wonder Woman guarda 25 y hoy son 27. `total_issues` solo se escribe si está vacío: **nunca se actualiza** |
| Los archivos son de otra edición | 2 | Green Lantern está identificada como el volumen de 2005 (del 1 al 67, sin #0) y sus #0–#25 están en «Green Lantern Vol. 5». Runaways está identificada como una serie de 1 número y hay 18 |
| Correctas | 21 | 19 de las 20 de la muestra y las otras 2 |

- Los #62–#67 de Green Lantern que hoy están en Deseados **sí existen**: ahí el problema es la edición, no la cuenta.
- Hoy no hay ningún Deseado con un número inventado: ninguna de las ocho series de las dos primeras filas busca sola lo
  que le falta, ni por su ajuste ni por una colección.

## Referencias (§13 de CLAUDE.md)

Leídas en el código: Kapowarr `c191dda6` (2026-09-14; `volumes.py`, `comicvine.py`) y Mylar3 `cdc94a44` (2025-08-17;
`importer.py`, `helpers.py`). Las dos son GPL-3.0; se toman ideas, no código.

| Idea | Resultado | Motivo |
|---|---|---|
| Guardar los números que da la fuente y contar sobre ellos (las dos) | **Adaptar** | Es lo que falta aquí. Ellas crean una fila por número; aquí basta una lista en `metadata`. Crear filas `Issue` sin archivo cambiaría el matcher, las fichas y Deseados |
| No borrar nada si la lista llegó incompleta (Kapowarr compara lo recibido con el total) | **Adoptar** | Un corte a mitad no puede inventar ni quitar números |
| Refrescar a diario y releer la lista si cambia el total o pasan 30 días (Kapowarr) | **Adaptar** | Más sencillo: releer cada 7 días, unas 67 peticiones |
| Tratar «tienes más que el total» como señal de dato malo (Mylar3, `havetotals`) | **Mejorar** | Mylar3 vuelve a refrescar; aquí se dice qué números sobran, que es lo que ayuda a ver que la edición no es esa |
| Consultar por identificador ya guardado, con tope por ciclo (BL-SINOP4) | **Construir sobre lo propio** | Mismo cliente, misma cortesía y mismo punto del ciclo |

## Contrato

### 1. Traer la lista

1. `ComicVineClient.get_volume_issue_numbers(volume_id)` pide `/issues/` con `filter=volume:{id}`,
   `field_list=id,issue_number` y páginas de 100. Devuelve la lista solo si está **completa**: tantos `id` distintos como
   `number_of_total_results`. Tope: 2.000 números (20 páginas).
2. En cada ciclo del enriquecimiento, tras la sinopsis de BL-SINOP4, se consultan hasta **5** series que cumplan todo:
   `metadata_source = comic_vine`, con `comic_vine_id`, `total_issues > 0`, no autoconclusiva, sin «no la voy a
   completar» y con `total_issues` sin proteger. Tocan las que no tienen lista, las que la tienen de otro `comic_vine_id`
   y las consultadas hace más de **7 días**; primero las nunca consultadas y luego las más antiguas.
3. Se guarda en `metadata_["numeros_fuente"]`: `volumen` (el `comic_vine_id` consultado), `numeros` (enteros, sin repetir
   y ordenados), `otros` (los que no son enteros, como «½»; saneados, 20 caracteres y 50 como mucho), `fecha` y
   `ultimo_intento`. Sin migración.
4. A la vez, `total_issues` pasa a ser el total que da la fuente. Es el mismo dato que hoy, puesto al día.
5. Una lista vacía, incompleta, sin ningún entero o por encima del tope **no cambia nada**: solo se anota el intento. Un fallo de red, de
   cortesía o de la API corta el paso en ese ciclo sin anotar. Con Comic Vine apagada o sin clave no se consulta ni la
   base de datos.

### 2. Contar

6. Una sola función pura, `numeros_esperados(serie)`, dice qué números tiene la serie: la lista guardada si es del
   `comic_vine_id` actual y `total_issues` no está protegido; si no, `1..total_issues`, como hoy. Si la persona ha
   escrito el total a mano, manda su total.
7. **Regla que siempre se cumple:** números que tienes *de esa lista* + números que te faltan = total. Lo que tienes fuera
   de la lista se dice aparte y no suma.
8. La usan todos los que hoy cuentan: la ficha, `GET /api/series/{id}/missing`, el Inicio, el filtro «Estado» de la
   Biblioteca (en SQL), la política que crea Deseados (`faltantes` y `todos`) y «te falta el siguiente» del lector.
9. El filtro de la Biblioteca cuenta como tuyo, igual que la ficha, un número cubierto por un tomo. Hoy no lo hace, y una
   serie completa en su ficha puede salir en «Le faltan números».
10. Los Deseados se ajustan solos con el mecanismo de siempre (`stmt_retirada`): se retiran los que creó la política, no
    han empezado y ya no se quieren. Lo pedido a mano no se toca.

### 3. Textos de la ficha

| Caso | Texto |
|---|---|
| Normal | «5 números en total — 5 en tu biblioteca, 0 te faltan.» (el de hoy; con uno solo, «1 número en total») |
| Con lista y de 1 a 5 números fuera de ella | Se añade: «Además tienes el #0, que Comic Vine no tiene en esta serie.» / «Además tienes 2 números que Comic Vine no tiene en esta serie: #68 y #69.» |
| Con lista y más de 5 fuera | Se añade: «Además tienes 17 números que Comic Vine no tiene en esta serie.» |
| Sin lista todavía y números fuera del 1..total | Se añade: «Además tienes el #0, que esta cuenta no incluye.» (y su plural) |
| Tienes más números fuera de la lista que dentro (D2) | «No sabemos cuáles faltan: la mayoría de tus números no están en la serie de Comic Vine que tiene asignada; puede ser otra edición.», con el enlace «Buscar en otra fuente» que ya existe |

Un número de más de tres cifras lleva punto: «#1.000.000». No cambian más pantallas, `LEGAL.md` ni los ajustes.

## Qué verá el coleccionista en la Pi

| Serie | Hoy | Después |
|---|---|---|
| Flashpoint | 6 en total, tienes 6, falta 1 (#6) | 5 en total, tienes 5, faltan 0; además, el #0 |
| WildC.A.T.s | 51 en total, tienes 26, faltan 26 | 51 en total, tienes 26, faltan 25 |
| Booster Gold | 49 en total, tienes 48, faltan 2 (#48 y #49) | 49 en total, tienes 48, falta 1 (#1.000.000) |
| Absolute Wonder Woman | 25 en total | 27 en total |
| Green Lantern | 67 en total, tienes 26, faltan 42 | 67 en total, tienes 25, faltan 42; además, el #0 |
| Runaways | 1 en total, tienes 18, faltan 0 («completa») | No sabemos cuáles faltan; puede ser otra edición |

Las 57 series con identificador tardan unas 24 horas (5 por ciclo de 120 minutos).

## Decisiones del PO

| # | Pregunta | Recomendación |
|---|---|---|
| D1 | ¿Qué números cuentan? | **Todos los enteros de la lista, también el #0 y el #1.000.000**: se publicaron y son de la serie. Los que no son enteros («½», «23.1») siguen sin contar, como hoy. Alternativa: apartar el #1.000.000 |
| D2 | ¿Qué decir si la mayoría de tus números no están en la lista? | **«No sabemos cuáles faltan», sin buscar nada.** Hoy Runaways sale «completa» con 1 de 1. Solo afecta a esa serie. Alternativa: contar igual y solo avisar |
| D3 | ¿Cada cuánto se relee? | **Cada 7 días**: una serie en curso saca un número al mes. Consecuencia: en una serie que busca sola, un número nuevo entrará en Deseados sin que hagas nada |
| D4 | ¿Entran las 75 series de Comic Vine que hoy no tienen total? | **No, en otra historia y midiendo antes.** 100 Balas saldría completa, pero One Piece tiene números hasta el 974 y daría una cuenta falsa. Además, al menos 3 empezarían a buscar solas |

## Fuera de esta historia

- Corregir la edición de Green Lantern y de Runaways: lo decide el coleccionista desde su ficha.
- `1.000.000 - Shadow of the Bat.cbr` está registrado como #0, porque el parser lee mal los puntos. La cuenta sumará, pero
  dirá que falta el #1.000.000 y que tienes el #0. Es un arreglo propio del parser.
- Otras fuentes: AniList cuenta capítulos y Tebeosfera no acredita la unidad, igual que hoy.

## Pruebas

Primero en rojo. Ficheros nuevos: `test_numeros_fuente.py`, `test_numeros_fuente_pg.py`, `test_cuenta_numeros.py` y
`test_cuenta_numeros_pg.py`.

| Criterio | Prueba |
|---|---|
| 1 | `test_numeros_fuente.py::test_pide_todas_las_paginas` · `test_una_lista_incompleta_no_vale` · `test_no_pasa_de_veinte_paginas` |
| 2 | `test_numeros_fuente_pg.py::test_elige_solo_las_que_tocan_y_en_orden` · `test_otro_comic_vine_id_vuelve_a_consultarse` · `test_no_consulta_un_total_protegido` |
| 3 | `test_numeros_fuente.py::test_guarda_enteros_ordenados_y_los_otros_aparte` |
| 4 | `test_numeros_fuente.py::test_pone_al_dia_un_total_viejo` |
| 5 | `test_numeros_fuente.py::test_lista_vacia_no_cambia_nada_y_anota` · `test_un_fallo_corta_el_ciclo_sin_anotar` · `test_sin_cliente_no_toca_la_bd` |
| 6 | `test_cuenta_numeros.py::test_usa_la_lista_solo_si_es_de_la_misma_serie` · `test_el_total_a_mano_manda` |
| 7 | `test_cuenta_numeros.py::test_lo_que_tienes_mas_lo_que_falta_es_el_total` (los nueve casos de la Pi, con lista y sin ella) |
| 8 | `test_cuenta_numeros_pg.py::test_ficha_api_inicio_filtro_y_politica_dicen_lo_mismo` · `test_cuenta_numeros.py::test_el_lector_no_pide_un_numero_que_no_existe` |
| 9 | `test_cuenta_numeros_pg.py::test_el_filtro_cuenta_los_cubiertos_por_un_tomo` |
| 10 | `test_cuenta_numeros_pg.py::test_retira_el_deseado_inventado_y_respeta_el_manual` |
| Textos, D1, D2 | `test_cuenta_numeros.py::test_textos_de_la_ficha` · `test_mayoria_fuera_no_se_calcula_ni_se_busca` |

Aceptación en la Pi, en solo lectura y tras desplegar: las 58 series suman, y la tabla «Qué verá el coleccionista» se cumple.

**Vuelta atrás:** revertir la PR. La clave `numeros_fuente` queda sin uso y no estorba; `total_issues` conserva el valor
puesto al día.
