# Especificación BL-UX31: Duplicados enseña primero lo que pide una decisión

**Estado:** aprobada por el PO el 2026-12-25 con A1 y B1. Origen: la mirada al escritorio de la
[revisión del 2026-12-17](revision-ux-coleccionista-2026-12-17.md).

**Benchmark (§13 de CLAUDE.md):** no aplica. Cambia cómo se presenta un informe que ya existe; no toca modelo de datos,
ficheros, seguridad ni el ciclo de descargas.

## Problema (medido en la Pi, solo lectura, 2026-12-24)

| | A 1280 px | A 375 px |
|---|---|---|
| Alto de la página | 32.418 px | 63.376 px |
| Bloque «El mismo número, en dos ediciones» | 23.350 px (72 %) | 48.722 px (77 %) |
| Dónde empieza lo siguiente | 23.666 px | 49.245 px |

1. Ese bloque va el primero y no pide nada: su propio texto dice «esto es solo para que lo sepas». Debajo quedan las
   carpetas vacías, apartar copias, actualizar la biblioteca y los vínculos dudosos.
2. La cifra no es la real: dice **200** y son **202**. El informe guarda como mucho 200 casos de cada tipo, y la pantalla
   cuenta los guardados. El total sí está en la base de datos (`import_runs.unsorted_count`; para las copias idénticas,
   `duplicate_count`).
3. No se dice de cuándo es el informe: el de la Pi es del 20 de noviembre, de hace más de un mes. Inicio sí lo dice.
4. A 375 px la página se desborda 18 px por la ruta de la cuarentena, que no se parte.

## Contrato

1. **Plegado.** «El mismo número, en dos ediciones» conserva título, cifra y explicación. La lista va en un `<details>`
   cerrado. Su texto: «Ver los N números», «Ver el número» si es uno, o «Ver los primeros 200 de N» si hay más de los
   guardados.
2. **Al final del informe.** Pasa detrás de «Carpetas sin ningún tebeo» y «Archivos que ZascArr no reconoce». El resto
   del orden no cambia.
3. **Cifra real.** Ese título y el de «El mismo tebeo, dos veces» enseñan el total guardado. Si faltara o fuera menor
   que la lista, la longitud de la lista, como hoy.
4. **Fecha.** «Se han mirado **5092** tebeos del disco el 20 de noviembre de 2026.», con el formato de fecha de Inicio.
5. **Sin desborde.** La ruta de la cuarentena se parte dentro de su caja.
6. **No cambian** la revisión, lo que se guarda, el orden de los casos, las acciones, las rutas ni los demás textos. Sin
   migración ni JavaScript. La lista plegada sigue en el HTML, así que funciona igual sin red.

**Medido al terminar** (demo local con 200 casos guardados de 202, 2026-12-25): el bloque plegado ocupa 158 px a 1280 y
243 px a 375, y la página ya no se desborda a 375 (375 px de ancho; sin el arreglo de la ruta, los mismos 393 que en la
Pi). Con eso, la página de la Pi quedaría en unos 9.200 px a 1280 y 14.900 a 375 (cálculo, falta comprobarlo allí).

## Fuera, a propósito

- **Vínculos dudosos** es lo siguiente más largo (6.577 px), pero cada caso sí pide una decisión.
- El resumen con el espacio recuperable, el orden por ahorro y el progreso de la revisión son de la historia U8.
- El título «en dos ediciones» se queda. El bloque compara título y número, así que también junta otra calidad u otro
  idioma; renombrarlo es del glosario.

## Pruebas (`tests/test_duplicados_plegado_ux31.py`)

| Criterio | Prueba |
|---|---|
| 1 | `test_las_ediciones_van_plegadas_con_titulo_y_explicacion_a_la_vista` |
| 1 | `test_el_desplegable_dice_cuantos_ensena` (1, 3 y 200 de 202) |
| 2 | `test_las_ediciones_van_al_final_del_informe` |
| 3 | `test_la_cifra_es_el_total_y_no_los_guardados` |
| 3 | `test_sin_total_guardado_cuenta_la_lista` |
| 4 | `test_el_informe_dice_su_fecha` |
| 5 | `test_la_ruta_de_la_cuarentena_se_parte` |

Las pruebas actuales de la pantalla siguen en verde sin tocarlas. Además, en el navegador a 375 y 1280 px: sin desborde y
desplegable con teclado.

## Decisiones del PO (2026-12-25: A1 y B1)

- **A. Qué se hace con el bloque.** Recomendado, **A1:** plegarlo y pasarlo al final. A2: plegarlo sin moverlo.
- **B. Fecha del informe.** Recomendado, **B1:** decirla (criterio 4). B2: dejarla para U8.
