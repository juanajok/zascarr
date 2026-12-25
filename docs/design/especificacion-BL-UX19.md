# Especificación BL-UX19: «Archivos por número» no se pinta hasta que se pide (hallazgo del despliegue de BL-UX18)

**Estado:** aprobada por el PO el 2026-12-22, con las decisiones A, B y C como se recomendaban. Origen: medición en la Pi del 2026-12-22 tras desplegar
[BL-UX18](especificacion-BL-UX18.md), que corrige la hipótesis de H5 de la
[revisión UX](revision-ux-coleccionista-2026-12-17.md).

**Benchmark (§13 de CLAUDE.md):** no aplica. Es qué se pinta por defecto en una pantalla de solo lectura; sin modelo
de datos, sin ficheros del usuario ni seguridad (las acciones de la sección no cambian).

## Problema (medido en la Pi, solo lectura, Batman Vol 1 a 375 px, 2026-12-22)

La ficha mide 10 588 px y ~2 500 controles. Reparto por sección:

| Sección | Alto | Controles |
|---|---|---|
| **Archivos por número** (`#archivos-por-numero`) | **4 004 px** | **2 075** |
| Datos de la serie | 825 px | 19 |
| Números (`#numeros-serie`, ya con BL-UX18) | 769 px | 415 |
| Etiquetas | 410 px | 28 |
| Cabecera | 398 px | 13 |

La revisión atribuía el peso a los chips de números: era falso (BL-UX18 los plegó y la página bajó apenas 190 px). El
peso está en «Archivos por número»: una fila por número con tres botones («Ver portada», «Ver portada ampliada», el
enlace) y una fila por archivo con «Desvincular», «Convertir a CBZ», «Actualizar ComicInfo» y el aviso de
discrepancias. La sección **ya pliega a partir de 30 números**, pero (a) esos 30 ocupan unos 4 000 px a 375 px (≈ 133 px
cada uno) y (b) los 377 restantes siguen en el HTML, plegados. Es una sección de **gestión** (desvincular, convertir,
escribir ComicInfo), no de consulta: la mayoría de visitas a la ficha no la usan.

## Alcance

`series_detail.html` (la sección y el enlace «Archivos» del índice), `web/series.py` (un parámetro de consulta y dos
redirecciones), `conversion_pagina.html` (el enlace «Volver a la serie») y el inventario de `tests/test_log_acceso.py`.
**Sin** URL nueva (es un parámetro de `GET /ui/series/{id}`), sin cambios en `services/archivos_por_numero.py` ni en
las acciones (desvincular, convertir, ComicInfo), sin modelo ni migración, sin JavaScript nuevo (ADR 0001 y 0033).

## Decisiones propuestas para el PO (la recomendación va primero)

- **A. Pedirlo con un parámetro (`?archivos=1`), como «Ver todo» de Novedades** (recomendada). El servidor no pinta la
  lista hasta que se pide: la página baja de HTML y de controles, y el ancla funciona sin script. Alternativa: un
  `<details>` nativo cerrado: más simple, pero el HTML y los 2 075 controles siguen ahí, y que el ancla del índice lo
  abra depende del navegador.
- **B. Solo con más de 30 números** (recomendada), el mismo umbral de BL-UX18. Una serie de 12 números se sigue viendo
  entera, como hoy. Alternativa: siempre cerrada.
- **C. «Convertir los CBR» se queda donde está** (recomendada): es una acción de la serie entera (`hx-get …/convertir`),
  no depende de la lista. Alternativa: esconderla con la lista (una acción menos a la vista).

## R1. Por defecto, la sección es un resumen (decisión B)

Con más de 30 números con archivos y sin `archivos=1`, la sección `#archivos-por-numero` se pinta así:

- Encabezado «**Archivos por número (407)**» (el total de `archivos_por_numero|length`, como en BL-UX18).
- La frase y el bloque «Convertir los CBR» de siempre (decisión C).
- Un enlace «**Ver los archivos de cada número**» a `?archivos=1#archivos-por-numero`.
- **No** se pinta la lista (`ul.archivos-numeros`), ni previas, ni botones por número ni por archivo.

Con 30 números o menos, o con `archivos=1`, la sección es la de hoy (los 30 primeros y el resto plegado), con el
encabezado «Archivos por número (N)» en los dos casos.

## R2. Con `?archivos=1`, la lista y la vuelta

Se pinta la lista como hoy. Arriba, el enlace «**Ocultar los archivos**» a `#archivos-por-numero` (sin parámetro).
`archivos` es un booleano opcional: solo `1` lo activa; cualquier otro valor cuenta como ausente. El parámetro se
declara en el inventario de `tests/test_log_acceso.py` (no se registra en el log de acceso con datos de la persona).

## R3. Los caminos que llevan a la sección la abren

- El enlace «Archivos» del índice de la ficha va a `?archivos=1#archivos-por-numero`.
- «← Volver a la serie» de `conversion_pagina.html` y la redirección de `web/series.py` (línea ~2040, tras cambiar el
  estado de lectura desde la lista de archivos) vuelven a `…?archivos=1#archivos-por-numero`: quien acaba de actuar
  sobre un archivo lo encuentra donde estaba.

## R4. Lo que no cambia

Las acciones por archivo y por número, el visor de portadas (`data-visor-prev/next` y su script), las previas, el bloque
de conversión por lotes, la lógica de plegado de los 30 primeros (se mantiene tal cual cuando la lista se pide) y el
resto de la ficha.

## Pruebas (una por criterio, escritas antes que el código)

| Criterio | Prueba |
|---|---|
| R1: con más de 30 números y sin parámetro, resumen con total y enlace, sin lista | `test_ux19_por_defecto_con_mas_de_treinta_solo_hay_resumen` |
| R1: «Convertir los CBR» sigue visible en el resumen | `test_ux19_la_conversion_por_lotes_sigue_en_el_resumen` |
| R1: con 30 o menos se enseña entero (sin enlace de «Ver») | `test_ux19_con_treinta_o_menos_se_enseña_entero` |
| R2: `?archivos=1` pinta la lista y ofrece «Ocultar los archivos» | `test_ux19_archivos_uno_pinta_la_lista_y_ofrece_ocultarla` |
| R2: un valor raro cuenta como ausente | `test_ux19_un_valor_raro_de_archivos_cuenta_como_ausente` |
| R2: el parámetro está en el inventario del log | `test_log_acceso` (inventario existente, con `archivos`) |
| R3: el índice «Archivos» abre la lista | `test_ux19_el_indice_archivos_abre_la_lista` |
| R3: la vuelta tras convertir y la redirección tras cambiar la lectura abren la lista | `test_ux19_las_vueltas_a_la_serie_abren_la_lista` |
| R4: la sección sigue existiendo con archivos y no existe sin ellos | `test_desvinculacion_ui_pg` (existente, sin cambios) |
| R4: la lista pedida conserva los 30 primeros y el plegado | `test_los_archivos_se_pliegan_despues_de_los_primeros` (existente) |

Pruebas existentes que **pueden cambiar** (se ajustan en el commit `test:` si las rompe, con su motivo): las que
rendericen la sección con más de 30 números (hoy ninguna lo hace: usan pocos), y el recuento de `ficha-mas` de
`tests/test_web_series.py` si alguna serie larga pasa a tener resumen.

## Resultado esperado (a medir, no prometido)

Batman Vol 1 a 375 px: de ~10 600 px a ~6 700 px y de ~2 500 a ~430 controles al cargar. Se mide en local con el
render de 716 números antes y después, y en la Pi tras el despliegue si el PO lo autoriza.

## Límites

- **Un paso más para quien gestiona archivos:** ver la lista exige pulsar «Ver los archivos de cada número» (una carga
  de página). Es el precio de no pintar 2 075 controles que casi nadie usa; el índice y las vueltas la abren ya.
- Cada fila, abierta, sigue midiendo ~133 px a 375 px (tres botones por número + una fila por archivo). Compactarla es
  otra historia; no se ataca aquí.
- «Datos de la serie» (825 px) y «Etiquetas» (410 px) son los siguientes en peso; no se tocan.
