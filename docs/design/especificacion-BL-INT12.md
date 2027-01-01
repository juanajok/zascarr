# BL-INT12, fase 1 — Marcar de una vez los archivos de un título

> **Estado:** aprobada por el PO el 2026-12-24. Se redactó por delegación y se implementó antes de esta aprobación. Fusionada ese día por orden del PO
> (PR #1608), desplegada en la Pi y **aceptada por el PO** el mismo día tras probarla allí (§6).
> **Benchmark:** [`benchmark-BL-INT12-altas-por-carpeta.md`](benchmark-BL-INT12-altas-por-carpeta.md). Los nombres son inventados.

## 1. Historia

*Como coleccionista que acaba de elegir la serie de una carpeta, quiero marcar de una vez todos los archivos de ese título, para confirmar una serie y revisar
solo las excepciones.*

**Hoy:** si ni el año ni el volumen respaldan la serie, no se marca nada, tampoco con «Marcar todos». Ocurre en 49 de 67 carpetas medidas (297 archivos).

## 2. Encaje con lo ya decidido

[BL-RD1](especificacion-BL-RD1.md) separa dos reglas: la propuesta inicial, automática y estricta, y la acción explícita de la persona. **Ninguna de las dos
cambia.** Se añade una tercera, también explícita, que dice qué va a marcar antes de pulsarla.

Se descartó relajar la propuesta inicial o «Marcar todos»: la primera marcaría sin que nadie lo pida, y la segunda no dice qué título se acepta.

## 3. Contrato

| Id | Regla |
|---|---|
| **R1** | El resumen y el editor ofrecen «Marcar los N archivos de «T»» si hay **2 o más** archivos de la página que cumplen R3 y siguen sin marcar |
| **R2** | T es el título de la serie si algún archivo lo lleva. Si no lo lleva ninguno y **todos** los archivos con título comparten uno, T es ese. En otro caso no se ofrece |
| **R3** | Entra un archivo de T que se puede marcar, sin otra señal en contra que la falta de año o volumen (y, en el segundo caso de R2, que el título no es el de la serie). Un número escrito por la persona entra como en «Marcar todos» |
| **R4** | Quedan fuera: otro título, año que no cuadra, algo que la carpeta añade y la serie no dice, **otro volumen**, y números repetidos dentro del conjunto o con uno ya marcado |
| **R5** | Si los archivos de T declaran volúmenes distintos entre sí, solo entran los del volumen de la serie. Si la serie no declara ninguno, no se ofrece |
| **R6** | Al pulsar se vuelve al **resumen**, con esos archivos listos y el foco en el título. **No se vincula nada**: «Vincular N archivos» sigue siendo otro paso |
| **R7** | Si T no es el título de la serie, junto al botón se lee: «Los nombres dicen «T» y la serie es «S». Márcalos solo si son la misma.» |
| **R8** | En el resumen, un archivo sin marcar dice además por qué quedó fuera: «Su título no es el de la serie.», «Su año no cuadra con la serie.», «La carpeta dice algo que la serie no recoge.» o «Dice otro volumen.» |
| **R9** | Vale solo para la página que se ve. Con alcance de un solo archivo no se ofrece |
| **R10** | Si al volver a mirar algún archivo ya no se puede vincular, no se cuenta y se avisa con la frase que ya usa «Marcar todos» |
| **R11** | El botón es el principal solo si no hay nada listo para vincular |

Un número recuperado entra, como en «Marcar todos»: es una acción de la persona, y el resumen lo señala para que lo compruebe.

**Límite conocido:** la guarda del año descarta también los años posteriores. En una serie larga con el año de cada número en el nombre, quedan fuera los que se
alejan más de uno, con su motivo a la vista. La simulación de la fase 0 los admitía, así que su techo es algo más alto que el de esta regla.

El volumen se lee con `volumen_para_la_guarda` y `volumen_explicito`, los del matcher (BL-MATCH1). No hay otra lectura.

**Datos:** no toca el esquema, el disco ni las fuentes. La acción solo cambia la selección de la página. La API no gana campos.

## 4. Fuera de alcance

La lista de series que faltan (fase 2), buscar por un título dentro de una carpeta mezclada (fase 3), la cola de búsquedas, el matcher y el importador. En una
carpeta mezclada esta fase ya ayuda: elegida la serie, marca solo los suyos.

## 5. Pruebas

| Id | Prueba | Cubre |
|---|---|---|
| P1 | `test_carpeta_sin_anio_se_marca_de_una_vez` | R1, R3, R6: 40 archivos, dos pulsaciones hasta vincular |
| P2 | `test_ofrecer_o_marcar_no_escribe_nada` | R6 |
| P3 | `test_la_propuesta_y_marcar_todos_no_cambian` | §2 |
| P4 | `test_carpeta_mezclada_marca_solo_los_de_la_serie` | R2, R4, R8 |
| P5 | `test_titulo_distinto_en_la_fuente_avisa_antes` | R2, R7 |
| P6 | `test_mezclada_sin_el_titulo_de_la_serie_no_ofrece_nada` | R2 |
| P7 | `test_anio_que_no_cuadra_queda_fuera` | R4, R8 |
| P8 | `test_otro_volumen_queda_fuera` | R4, R8 |
| P9 | `test_volumenes_distintos_sin_volumen_en_la_serie_no_se_ofrece` | R5 |
| P10 | `test_numeros_repetidos_quedan_fuera` | R4 |
| P11 | `test_calificador_de_carpeta_queda_fuera` | R4 |
| P12 | `test_un_solo_archivo_no_lo_ofrece` | R1, R9 |
| P13 | `test_varias_paginas_marca_solo_la_visible` | R9 |
| P14 | `test_un_cambio_entre_lecturas_se_avisa` | R10 |
| P15 | `test_un_boton_principal_por_pantalla` | R11 |
| P16 | `test_la_api_no_gana_campos` | §3 |
| P17 | `test_otro_titulo_con_el_mismo_numero_dice_su_motivo` | R8: hallado en el navegador |
| P18 | `test_el_editor_tambien_lo_ofrece` | R1 |

## 6. Cómo se sabrá si funciona

Repetir la medición de la fase 0 con la regla real, en solo lectura. **Antes de darla por aceptada**, el PO confirma en su instalación al menos una carpeta
sin año. No se afirma ninguna precisión: quien acierta o no la serie es la persona.
