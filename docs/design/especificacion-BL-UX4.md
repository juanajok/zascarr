# Especificación BL-UX4: «Continuar leyendo» abre el lector donde lo dejaste

**Identificador:** era BL-UX3 hasta el 2026-12-10; se renumeró porque la PR #1459 ya usaba BL-UX3 para
otra historia (un tomo en tres pasos).

**Estado:** aprobada el 2026-12-09 por el PO, con D1 y D2 tal como se proponen. Origen: hallazgo F1 y lote 6 de la
[revisión UX del 2026-12-09](revision-ux-coleccionista-2026-12-09.md). Código de referencia: `main` en
`51dba003`.

**Benchmark (§13 de CLAUDE.md):** no aplica. No es un comportamiento nuevo: la ficha de serie ya abre el
lector donde lo dejaste (UXA-09, #1126) y aquí solo se aplica la misma regla en dos sitios más.

## Problema

«Continuar leyendo» aparece en tres sitios y cada uno lleva a un destino distinto:

| Dónde | Hoy lleva a | Pulsaciones hasta la página |
|---|---|---|
| Inicio, tarjeta «Continuar leyendo» (`dashboard.html:166`) | Ficha del número («Seguir con este número») | 2 |
| Biblioteca → Escaparate, bloque «Continuar leyendo» (`_escaparate.html`) | Ficha de la serie | 2 |
| Ficha de la serie, botón principal (`series_detail.html:69`) | Lector, en la página guardada | 1 |

El rótulo es el mismo y el efecto no. Lo más frecuente, seguir leyendo, cuesta un paso de más justo
desde las dos entradas pensadas para eso.

## R1. Adónde lleva

En el Inicio y en el Escaparate, cada «Continuar leyendo» lleva a **`/ui/leer/{archivo}`**. El lector ya
reanuda solo en la página guardada (`web/lector.py::leer`), así que el enlace no lleva página.

El archivo sale de **la misma regla que la ficha de serie** (`services/lector.py`, `_por_defecto` y el
desempate de `elegir_destino_de_serie`): primero el archivo preferido, luego el del progreso y, si no, el
primero por nombre. Hay dos excepciones, y en las dos el destino es la ficha del número
(`/ui/series/{serie}/numero/{número}`), que es donde se elige:

- El número tiene **varios archivos legibles** y **ni preferido ni archivo del progreso**: ZascArr no
  elige la edición por la persona.
- El número **no tiene ningún archivo legible** (ausente o en un formato que el lector no abre). Pasa en
  el Inicio, que hoy no filtra por archivo.

La regla se escribe una vez, en `services/lector.py`, para varios números a la vez. No se duplica en el
Inicio ni en el Escaparate.

## R2. Qué se ve en el Inicio

La tarjeta conserva lo que muestra hoy (serie, número, barra y «N de M páginas»). Cambian sus enlaces:

| Elemento | Texto | Destino |
|---|---|---|
| Botón (neutro: el único principal sigue siendo el de la losa) | «Continuar (pág. N)» si la página guardada es mayor que 1; si no, «Leer» | R1 |
| Botón, si R1 lleva a la ficha del número porque hay varias ediciones | «Elegir cómo leer» (el mismo texto que la ficha de serie) | Ficha del número |
| Botón, si R1 lleva a la ficha del número porque no hay archivo legible | «Ver el número» | Ficha del número |
| La línea «#N · título» | Pasa a ser un enlace | Ficha del número |
| «Ver la serie» | Sin cambios | Ficha de la serie |

La página del texto nunca pasa del total conocido del número (`Issue.page_count`). Sin total conocido se
muestra la guardada; el lector ya la ajusta al abrir. **No se abre ningún archivo del disco** para
pintar el Inicio (D2).

## R3. Qué se ve en el Escaparate

La tarjeta sigue siendo un único enlace, con la misma portada, título y «#N · X de Y». Solo cambia su
destino, que pasa a ser el de R1 (D1). Para que el nombre accesible diga adónde lleva, el enlace empieza
por un texto oculto a la vista: «Continuar leyendo: » si hay página guardada mayor que 1 y «Leer: » si no.
Cuando R1 lleva a la ficha del número, ese texto es «Elegir cómo leer: ».

## R4. Si algo falla

Si calcular el destino lanza una excepción, la pantalla se pinta igual, con el destino de hoy (ficha del
número en el Inicio, ficha de la serie en el Escaparate), y se registra un aviso en el log sin rutas ni
títulos, como hace `web/series.py::_destino_de_lectura`. Un fallo aquí nunca deja el Inicio en blanco.

## Datos que toca

Solo lectura: `files`, `issues` y `reading_progress`. Como mucho **tres consultas más** por página, con
todos los números de la página a la vez: nunca una por número. Sin escrituras, sin migración y sin tocar
el disco.

## Pruebas

| Regla | Prueba |
|---|---|
| R1 | `test_inicio_continuar_abre_el_lector_en_su_archivo` · `test_escaparate_continuar_abre_el_lector` · `test_varias_ediciones_sin_preferida_llevan_a_la_ficha_del_numero` · `test_el_preferido_y_el_archivo_del_progreso_desempatan` · `test_sin_archivo_legible_lleva_a_la_ficha_del_numero` · `test_el_destino_de_varios_numeros_no_consulta_por_numero` |
| R2 | `test_inicio_dice_la_pagina_si_hay_progreso` · `test_inicio_sin_pagina_dice_leer` · `test_la_pagina_no_pasa_del_total_conocido` · `test_el_numero_enlaza_a_su_ficha` · `test_inicio_sigue_con_un_solo_principal` |
| R3 | `test_escaparate_nombre_accesible_dice_adonde_lleva` |
| R4 | `test_si_falla_el_destino_el_inicio_se_pinta_con_el_de_hoy` · `test_si_falla_el_destino_el_escaparate_se_pinta_con_el_de_hoy` |
| D2 | `test_continuar_no_abre_archivos_del_disco` (si se llama a `total_paginas`, la prueba falla) |

Cambian pruebas ya fijadas, por R1 y R2:

- La cola de `FakeSession` de `tests/test_inicio.py` (`cargar_inicio`) y de las pruebas del Escaparate
  gana las consultas del destino.
- Ninguna prueba exige hoy «Seguir con este número»; si alguna lo hiciera al implementar, se cambia aquí
  primero.

## Fuera de alcance

- Que el Inicio muestre más de una lectura en curso (el Escaparate ya muestra hasta seis).
- Cambiar qué número elige cada bloque: el Inicio sigue mostrando el último en «Leyendo» y el Escaparate
  también el siguiente al último leído.
- La ficha de serie y la ficha del número: ya hacen lo que pide R1.
- El fin del lector y la lista de lectura (BL-LEC9).

## Decisiones del PO (aprobadas el 2026-12-09)

- **D1. La tarjeta del Escaparate lleva al lector.** Hoy lleva a la ficha de la serie; quien la usaba
  para ir a la serie tendrá que entrar por la Biblioteca o por el lector. Alternativa: dejar la tarjeta
  como está y añadirle un botón «Continuar», con dos objetivos táctiles por tarjeta en un carrusel.
  Propuesta: que lleve al lector, porque el bloque se llama «Continuar leyendo».
- **D2. La página del texto sale de los metadatos, no del archivo.** La ficha de serie ajusta la página
  abriendo el archivo (`total_paginas`); en el Inicio eso supondría leer el disco USB en cada visita.
  Propuesta: usar `Issue.page_count` y dejar que el lector ajuste al abrir. Coste: si los metadatos
  dicen menos páginas que el archivo, el texto puede mostrar una página menor que la real durante un
  momento, nunca una que no existe.
