# Especificación BL-UX10: «Por revisar» guiado

**Estado:** aprobada por el PO el 2026-12-11, con D1 y D2 como se proponen. Código de referencia: `main` en `97033dab`.
Lote 3 de la [revisión UX del 2026-12-08](revision-ux-coleccionista-2026-12-08.md) (hallazgos B3, B4 y B5),
aprobado el 2026-12-10. Reabre F3 de la [revisión de «Por revisar»](revision-ux-por-revisar-2026-11-13.md);
F1 (una entrada principal) ya está resuelto y no se toca.

**Benchmark (§13 de CLAUDE.md):** no aplica. No hay datos nuevos ni se mueven ficheros; cambia qué se enseña
primero de acciones que ya existen.

## Problema

- Cada tarjeta ofrece de 4 a 8 controles a la vez, con o sin sugerencia (B3).
- En el móvil no se ve ningún pendiente al entrar: la cabecera ocupa la pantalla (B4).
- Los pendientes con sugerencia están repartidos entre cientos sin ella.
- En Inicio, en el móvil, el paso que toca queda debajo de las cifras y de los pasos ya hechos (B5).

Medido en una instalación real (2026-12-11): 908 pendientes; 161 con sugerencia guardada; de ellos, 53 con
90 % o más, 88 por debajo del 70 % y ninguno entre medias.

## Sugerencia «fiable»

Es fiable la sugerencia **por la carpeta** (BL-PARSE3) o la guardada con **70 % o más** (D1).

## R1. La tarjeta propone una sola acción

Arriba, como hoy: portada, nombre, «Detectado» y motivo. Debajo, **un** bloque según el caso:

| Caso | Acción propuesta | Línea de efecto |
|---|---|---|
| Fiable, con número, y la publicación existe, está libre y se puede vincular en su sitio | **«Vincular con esta serie»** | «No se mueve ni se renombra.» |
| Fiable, cualquier otro caso | **«Ver antes de organizar»** | «Mueve y renombra; antes verás la carpeta y el nombre final.» |
| Sin sugerencia fiable | **«Buscar edición en las fuentes»** | «No se crea ni se vincula nada hasta que lo confirmes.» |

- La sugerencia fiable se muestra como hoy («¿Es esta serie?», título, porcentaje o «Por la carpeta») con el
  campo de número ya relleno.
- «Se puede vincular» usa las mismas comprobaciones que `vincular_en_sitio` (un único número así en la serie,
  mismo formato, sin otro archivo, no es paquete ni está en `_Unsorted`), con **una consulta por página**. El
  servidor las repite al confirmar; si algo cambió, la fila vuelve con el aviso de hoy.
- El botón propuesto es neutro: el principal de la pantalla sigue siendo «Revisar por carpeta».

## R2. «Otras opciones»

Un solo desplegable, cerrado, con lo que no se haya propuesto:

- la sugerencia no fiable, si la hay («¿Es esta serie?», con su número y sus botones);
- «Vincular en su sitio» u «Organizar», según cuál no sea la propuesta;
- «Guardar como especial (sin número)»;
- «Es un tomo único / novela gráfica / one-shot»;
- «Elegir otra serie» (el buscador, ya sin desplegable propio);
- «Buscar edición en las fuentes», si no es la propuesta.

**«Ignorar» queda fuera**, a la vista y discreto (D2).

Rutas, valores de formulario, intercambios htmx y confirmación de «Ignorar» no cambian. Tras un error que
nace dentro de «Otras opciones», la fila vuelve con el desplegable abierto.

## R3. Primero lo que tiene sugerencia

La cola se ordena: primero los pendientes con sugerencia guardada del 70 % o más, después el resto; dentro de
cada grupo, como hoy (lo más reciente primero, con el identificador de desempate).

- El cursor incorpora el grupo. Una dirección guardada con el formato antiguo lleva al principio, sin error.
- «Mostrando X–Y de N», anteriores, siguientes y «Solo con sugerencia» siguen funcionando igual.
- Las sugerencias por la carpeta se calculan al pintar la página: **no suben en el orden**.

## R4. Cabecera de una línea

Orden: «Por revisar», una frase («Empieza por carpeta: resuelves varios con una sola decisión.»), el botón
«Revisar por carpeta» y un desplegable **«Más formas de revisar»** con: sueltos, vistas de trabajo,
ignorados, «Solo con sugerencia» y «Por página». La explicación larga desaparece.

Con la lista filtrada o con un tamaño distinto del normal, el desplegable aparece abierto, para que se vea
por qué faltan pendientes. Sin pendientes, el estado vacío conserva los accesos a vistas e ignorados.

**Se comprueba:** a 375 × 812 se ven sin desplazar el nombre del primer pendiente y su acción propuesta.

## R5. Inicio: el paso que toca, arriba

Mientras queden pasos, la losa enseña primero **solo el paso «Toca ahora»** (título, detalle y su botón) y
debajo, plegado, «Ver los pasos · N de M hechos», como ya hace con «Lo básico está hecho». La frase de
procedencia («En tu disco había…») baja detrás de la losa; la frase de cifras se queda arriba, como se
decidió el 2026-10-20.

**Se comprueba:** a 375 × 812 se ve sin desplazar el botón del paso que toca.

## Decisiones para el PO

- **D1. Corte del 70 %.** Por debajo, la tarjeta propone buscar en las fuentes y la sugerencia queda en
  «Otras opciones». Alternativa: proponer también las flojas (88 tarjetas más con «¿Es esta serie?», a menudo
  de un tomo recopilatorio contra una serie de grapas).
- **D2. «Ignorar» a la vista.** Es la salida habitual para lo que no es un tebeo. Alternativa: dentro de
  «Otras opciones», una pulsación más.

## Pruebas, una por criterio

| Criterio | Prueba |
|---|---|
| R1 vincular propuesto | `test_fiable_y_publicacion_libre_propone_vincular` |
| R1 organizar propuesto (no existe, ocupada, otro formato, ambigua, `_Unsorted`) | `test_fiable_sin_vinculo_posible_propone_organizar` |
| R1 buscar propuesto; D1 | `test_sin_sugerencia_o_floja_propone_buscar` |
| R1 una consulta por página | `test_la_comprobacion_de_publicaciones_es_una_consulta` |
| R1 un principal por pantalla | `test_la_accion_de_tarjeta_no_es_principal` |
| R2 contenido, cerrado y sin duplicar | `test_otras_opciones_trae_lo_no_propuesto` |
| R2 error reabre el desplegable | `test_un_error_devuelve_la_fila_con_otras_opciones_abiertas` |
| D2 | `test_ignorar_queda_a_la_vista` |
| R3 orden y cursor entre páginas, y cursor antiguo | `test_primero_las_fiables_sin_saltos_entre_paginas` |
| R4 | `test_cabecera_de_una_linea`, `test_filtrada_abre_mas_formas` |
| R5 | `test_inicio_enseña_primero_el_paso_que_toca` |
| R4 y R5 a 375 × 812 | comprobación en navegador, anotada en la PR |

## Fuera de alcance

Pantalla de carpetas y su asistente, sueltos, Duplicados y Ajustes (lote 4), progreso y conflictos de la
revisión masiva (F4 y F5), vincular o aceptar varias tarjetas a la vez, cambiar cómo se calculan las
sugerencias, JavaScript nuevo y migraciones.
