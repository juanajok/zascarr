# Especificación BL-INT7b-4 — Conectar la lectura del número a «Por revisar»

> **Estado: PROPUESTA, sin aprobar.** El PO pidió conectar el módulo el 2026-12-24. No se programa nada hasta que apruebe este contrato (SDD + TDD).
> **Depende de** BL-INT7b-1…3, fusionadas. Validación humana de 38 archivos: `especificacion-BL-INT7b-3.md` §11 (PR 1595).
> **Medido** en local sobre los 6.182 nombres guardados el 2026-12-21, con el código de `54effaea`. Sin tocar la Pi.
> **Datos:** nombres sintéticos (`Zorvak`, `Quendel`); de la biblioteca, solo recuentos.

## 1. Problema

En «Por revisar», algunos nombres llevan un número claro que ZascArr no lee, o lee mal:

| Nombre | Hoy | Debería |
|---|---|---|
| `Zorvak #04 de 6.cbr` | sin número | 04 |
| `Zorvak - Integral 1 de 2.cbr` | sin número | 1 |
| `Autor - Zorvak - 03 - Quendel - 2021.cbr` | 2021 | 03 |

El tercer caso es el más dañino: el asistente propone vincular varios archivos distintos al «número 2021».

## 2. Qué cambia al conectar, medido

| Lectura del módulo frente a la actual | Archivos | Pendientes |
|---|---:|---:|
| `unica`, distinta o donde hoy no hay número | 16 | **15**, en 4 carpetas |
| `preferida`, distinta (solo `RS-COL1`) | 3 | 0 |
| Igual que hoy | 5.276 | 943 |
| `indeterminada` | 887 | 456 |

- **Las reglas de carpeta `RS-D1`…`RS-D7` no cambian ningún número**: coinciden siempre con la lectura actual. Conectarlas hoy solo añadiría riesgo y coste.
- **La lectura por el nombre basta:** da los mismos 16 cambios que con la carpeta delante.
- **`indeterminada` no puede borrar el número actual:** en la muestra adjudicada, la lectura actual acierta en 13 de esos 17 casos con dictamen.
- **Evidencia de los 16:** 7 están en la muestra adjudicada, y ahí el módulo acierta 7 y la lectura actual, ninguno. Es una adjudicación técnica sobre
  la muestra de desarrollo. **Los otros 9 no tienen dictamen.** Los 38 archivos de la validación humana no incluyen ninguno de los 16.
- **Coste:** unos 590 µs por nombre en el equipo de desarrollo, por encima del presupuesto provisional S-9 (400 µs). En la Pi no está medido.

## 3. Alcance propuesto

Una función pura, `numero_para_revisar(nombre, parsed)`, en `core/numero_para_revisar.py`. Devuelve el número que se enseña o se propone.

| Regla | Condición | Resultado |
|---|---|---|
| **N1** | La lectura actual da un número que no tiene forma de año (19xx o 20xx) | el actual; **no se llama al módulo** |
| **N2** | No hay número, o tiene forma de año, y el módulo da `unica` | el del módulo, con su literal (`04`, no `4`) |
| **N3** | Lo mismo, pero el módulo da `preferida` o `indeterminada` | el actual, o ninguno si no lo había |
| **N4** | Anual, especial o pack | el actual; no se llama al módulo |
| **N5** | El módulo falla | el actual; se registra solo el tipo de error, sin el nombre |

N1 limita las llamadas a 550 de 6.182 archivos (370 pendientes) sin perder ninguno de los 16 cambios.

**Dónde se usa:**

1. «Detectado: …» y el número ya escrito en la tarjeta (`web/pendientes.py`), y las listas de sueltos e ignorados.
2. La sugerencia por carpeta (`services/sugerencia_carpeta.py`): un archivo que ahora tiene número puede recibirla.
3. El asistente de vinculación (`services/vinculacion_previa.py`), para que proponga el mismo número que la tarjeta.

## 4. Qué no cambia

- **Nada se vincula, se crea, se mueve ni se renombra solo.** La persona sigue confirmando y puede corregir el número.
- **El matcher y el importador siguen con la lectura actual**, igual que el rescan y los vínculos dudosos. Los 4 archivos ya vinculados no se tocan.
- **El número nuevo no cuenta como acreditado:** no abre el atajo «crear y vincular de una vez» (`numero_acreditado_de_un_archivo`).
- `parse_comic_filename` no se modifica. E4 sigue sin conectar. Sin migración, sin escrituras nuevas, sin red y sin dependencias.
- Sin textos nuevos en pantalla.

## 5. Benchmark

Se aplica lo ya leído en `especificacion-BL-INT7b.md` §1 y `especificacion-BL-INT7b-3.md` §3.4:

| Idea | Decisión |
|---|---|
| Probar otra lectura solo si la primera no da número (comicfn2dict, la cifra inicial en último lugar) | **Adaptar** en N1 y N2 |
| No decidir si el patrón no es claro (beets) | **Adaptar** en N3 |
| Elegir siempre un número (Kapowarr) | **Descartar** |
| Confirmación de la persona antes de vincular (B12 y BL-PARSE3) | **Construir sobre lo propio** |

## 6. Decisiones para el PO

| | Pregunta | Recomendación |
|---|---|---|
| **D-1** | ¿Conectar solo en «Por revisar», no en el matcher ni el importador? | **Sí.** En el matcher, un fallo podría vincular solo; aquí lo ve una persona |
| **D-2** | ¿Usar solo la lectura `unica` y dejar fuera las reglas de carpeta? | **Sí.** Hoy no aportan ningún cambio a los pendientes, y `RS-D6` solo está respaldada por una carpeta |
| **D-3** | ¿Aceptar esta conexión con 9 de los 16 cambios sin dictamen humano? | **Sí, con una condición:** que revises antes de fusionar los 15 pendientes (hoja privada) |
| **D-4** | ¿Dar S-7, S-8 y S-9 por no exigibles aquí? | **Sí.** N1 y la confirmación acotan el riesgo. Conectar el matcher los seguiría exigiendo |

## 7. Pruebas (una por criterio)

| | Prueba | Criterio |
|---|---|---|
| P1 | `test_numero_actual_no_llama_al_modulo` | N1 |
| P2 | `test_sin_numero_usa_la_lectura_unica` | N2 (`Zorvak #04 de 6`) |
| P3 | `test_anio_como_numero_se_corrige_con_lectura_unica` | N2 (el 2021 pasa a 03) |
| P4 | `test_indeterminada_o_preferida_conserva_lo_actual` | N3 |
| P5 | `test_anual_especial_y_pack_no_cambian` | N4 |
| P6 | `test_fallo_del_modulo_conserva_lo_actual_y_no_registra_el_nombre` | N5 |
| P7 | `test_tarjeta_y_asistente_proponen_el_mismo_numero` | §3, usos 1 y 3 |
| P8 | `test_sugerencia_por_carpeta_con_numero_recuperado` | §3, uso 2 |
| P9 | `test_numero_recuperado_no_es_acreditado` | §4 |
| P10 | `test_matcher_e_importador_no_importan_la_lectura_nueva` | §4 |

Antes de fusionar se repite la medición: deben cambiar exactamente los 16 archivos de §2 y ninguno más.

## 8. Riesgos y límites

- **El beneficio es pequeño:** 15 de 1.414 pendientes. El valor está en no proponer un año como número.
- **Una serie mal leída sigue mal leída:** en el tercer ejemplo de §1 mejora el número, pero el título detectado sigue siendo el del autor.
- **Un número que de verdad es un año** (`Zorvak 2000`) solo cambiaría si el módulo diera otra lectura única. En la medición no ha pasado con un caso conocido.
- **Volver atrás** es retirar las llamadas a una función: no se guarda nada.
