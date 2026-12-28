# Revisión UX/UI desde el coleccionista, tercera pasada (2026-12-17)

Continúa las revisiones del [2026-12-08](revision-ux-coleccionista-2026-12-08.md) y del
[2026-12-09](revision-ux-coleccionista-2026-12-09.md), cuyos lotes 1 a 11 ya están hechos o descartados
(BL-UX1 a BL-UX14). Aquí se mira lo que esas dos **no** cubrieron con datos reales: Novedades, Deseados,
Descubrir, Estado y Mejoras, y se vuelve a medir Inicio, Biblioteca, la ficha de serie, el lector y Ajustes.

## Cómo se ha mirado y qué no cubre

Recorrido el 2026-12-17 en la instalación real de la Pi (`main@1b4c411a` ya desplegada), **solo lectura**
(GET y sin tocar nada), a 375 × 812 con el navegador del panel; medidas con JavaScript de consulta (objetivos
táctiles, desbordes, palabras antes de la primera acción, alturas de página). El panel de escritorio no se pudo
ensanchar: **el escritorio no se ha revisado** en esta pasada. Es una revisión experta, **sin coleccionistas**
(U10 sigue siendo la forma de validarlo). Abrir el lector hizo que la Pi preparase la caché de ese tebeo, nada más.
Datos de la Pi: 287 series, 6 182 tebeos registrados, 1 303 por revisar, 82 deseados, 27 colecciones, 0 listas.

## Lo que funciona y no hay que tocar

- **Por revisar** (BL-UX10) y **el chip de tareas** (BL-UX14) se comportan como se especificó a 375 px.
- **Inicio** sigue siendo una losa con un único botón principal («Revisar ahora»), a la vista sin desplazar.
- **El lector** abre en la página donde se dejó, con «Controles» plegado: nada que tocar.
- **Ninguna pantalla tiene desborde lateral** a 375 px y ninguna imagen carece de `alt`.
- **Mejoras, Listas y Colecciones** están limpias: frase de entrada, estado vacío claro, una acción.

## Hallazgos

Severidad como en la auditoría del 2026-11-15: **A** engaña o bloquea de forma medible; **M** jerarquía,
coherencia o accesibilidad; **B** pulido.

| # | Sev. | Hallazgo | Evidencia (Pi, 375 px) |
|---|---|---|---|
| H1 | A | **Inicio dice «En tu disco había 0 tebeos el 16 de diciembre (ayer)»** mientras Estado dice «Se miraron las 6185 rutas registradas» hoy. La cifra del disco sale del último `import_run` de tipo `audit` (`services/inicio.py::ultimo_informe`, `files_scanned`), y ese último registro tiene 0. Causa probable: una pasada de revisión incremental (o el rescan) escribe `files_scanned = 0` y desplaza al informe completo. **Sin verificar la causa.** | Texto de Inicio frente a Estado |
| H2 | A | **Novedades enseña 95 novedades y «0 de series que sigues»**, casi todas de Comic Vine con «Editorial sin dato» (revistas semanales japonesas, p. ej.). Lo que le importa al coleccionista —lo suyo— no se distingue; no hay filtro por defecto ni forma de ver solo lo que sigue. | `/ui/novedades`, texto de la página |
| H3 | M | **Dos cifras para lo mismo en la ficha de serie.** La cabecera dice «407 en tu biblioteca, 310 te faltan» y las listas, «Ver los 377 números que tienes» y «Ver los 280 números que faltan»: 30 de diferencia en cada una, sin explicar. Rompe «las cifras cuadran» (§6) fuera del Inicio. | Batman Vol 1 (716 números) |
| H4 | M | **La insignia del menú pide atención que no se puede dar.** «999+» en Por revisar (1 303 pendientes) y «82» en Deseados (el total de deseos, no lo nuevo) están siempre encendidas, y en el móvil dominan la barra inferior. Una insignia que no baja nunca deja de decir algo. | Barra inferior en todas las pantallas |
| H5 | M | **Ficha de serie en el móvil: demasiado antes del índice y un solape.** Una acción principal, cuatro botones y dos desplegables preceden al índice; el botón «Continuar el #428» (326–370 px) pisa 6 px la línea «716 números en total» (empieza en 364); los números del listado son chips de 29 px de alto (< 44). La página mide 10 777 px con 2 557 controles. | Ficha de Batman Vol 1 |
| H6 | M | **Deseados abre con un aviso legal de un cuarto de pantalla** antes de la búsqueda y de las descargas en curso, en cada visita; después, 82 filas con «Por buscar», «Última búsqueda: sin resultados», «Buscar ahora» y «Quitar» repetidos. «Marcar hasta 8» no explica por qué 8. | `/ui/wishlist` |
| H7 | M | **La biblioteca casi no tiene datos y no se dice cómo mejorarlo.** 4 de 287 series con autores, 52 con sinopsis; Estado lo cuenta y añade «ZascArr no ha hecho nada por su cuenta». Las fuentes están apagadas por defecto (ADR 0013, decisión del PO): el coleccionista no ve cuál es el único paso que cambiaría esto. | Estado → «Qué información tengo» |
| H8 | B | **Tarjetas de la Biblioteca en el móvil:** «0% leído · 0 de 100» en casi todas (ruido), el año y la tradición son enlaces de 29 px, y el lector de pantalla oye año y tradición dos veces («1999 · Grapa americana», luego «1999», «Grapa americana»). | `/ui/biblioteca` |
| H9 | B | **Descubrir pone el campo de búsqueda tercero**, tras dos desplegables, y su frase de entrada (30 palabras) explica el contrato («sin esto, Deseados y la clasificación automática no tienen con qué comparar»). | `/ui/descubrir` |
| H10 | B | **Ajustes mide 14 030 px a 375 px** (1 720 palabras, 11 desplegables, 17 botones). Ya se revisó en el lote 4 de la pasada del 12-08; se anota la medida para ver si el lote bajó el tamaño. | `/ui/ajustes` |

## El escritorio (añadido el 2026-12-24)

Mirado en la Pi a 1280 × 800, solo lectura, con todos los lotes de abajo ya desplegados: Inicio, Biblioteca, Por revisar,
Deseados, Novedades, Mejoras, Duplicados, Descubrir y la parte alta de Ajustes. Estado, las fichas y el lector se miraron
el 2026-12-25, con `045bcef7` desplegado.

- **Resuelto en [BL-UX29](especificacion-BL-UX29.md):** el menú no cabía, la losa de Inicio quedaba casi vacía, sobraba una
  franja arriba, «Saltar a los resultados» asomaba siempre y dos campos cortaban su propio texto.
- **Resuelto en [BL-UX31](especificacion-BL-UX31.md):** Duplicados abría con 200 casos de «El mismo número, en dos
  ediciones», que no piden nada («esto es solo para que lo sepas»). Ahora van plegados y al final.
- **Anotado, sin historia:** el campo «Buscar…» del menú mide unos 130 px.

### Estado, fichas y lector (2026-12-25)

| # | Gravedad | Hallazgo | Dónde |
|---|---|---|---|
| E1 | A | **La cuenta de números no suma** en 9 de las 58 series que la enseñan. Flashpoint: «6 números en total — 6 en tu biblioteca, 1 te falta», y pide el #6 aunque la portada del #5 dice «5 of 5». En 8 hay un #0: la cuenta de lo que tienes lo incluye y la de lo que falta va de 1 al total. En Runaways el total es 1 y hay 18. Con «Completar la serie», esos números se buscan. Es la deuda ya anotada en `BACKLOG.md` (rango `1..total_issues`), ahora medida. **Resuelto en BL-NUM1**, comprobado en la Pi el 2026-12-26. Aparte queda `1.000.000 - Shadow of the Bat.cbr`, leído como #0. | `services/series.py::compute_missing_issues`, `series_detail.html` |
| E2 | M | **Estado dice algo que no es verdad, y en rojo.** «ZascArr no ha hecho nada por su cuenta» sale siempre que falte alguna sinopsis, haya o no fuentes encendidas. En la Pi hay una encendida y rellena sinopsis sola (BL-SINOP4). *Resuelto en [BL-UX32](especificacion-BL-UX32.md), comprobado en la Pi el 2026-12-25 y el 2026-12-26.* | `services/cobertura.py::texto_accion` |
| E3 | M | **Estado deja para el final lo que promete.** La página es «Cómo están las piezas», pero la tabla de piezas y los avisos empiezan a unos 1.600 px, detrás de versión, cobertura, esperas y copias. *Resuelto en [BL-UX32](especificacion-BL-UX32.md), comprobado en la Pi el 2026-12-25 y el 2026-12-26.* | `estado.html` |
| E4 | M | **La ficha de un número no dice de qué serie es.** El título es «Número 5» y el enlace, «Volver a la serie»; «Flashpoint» aparece a 1.089 px. La sinopsis, a 1.285 px, va detrás del formulario de lectura. *Resuelto en [BL-UX32](especificacion-BL-UX32.md), comprobado en la Pi el 2026-12-25 y el 2026-12-26.* | `issue_detail.html` |
| E5 | B | «Márcalo cuando lo termines; ZascArr no lee el archivo» se quedó atrás: el lector propio ya guarda el progreso. *Resuelto en [BL-UX32](especificacion-BL-UX32.md), comprobado en la Pi el 2026-12-25 y el 2026-12-26.* | `services/lectura.py` |
| E6 | B | Éxitos viejos en verde como si fueran de hoy: la actualización y la restauración del 5 de diciembre. *Resuelto en [BL-UX32](especificacion-BL-UX32.md), comprobado en la Pi el 2026-12-25 y el 2026-12-26.* | `estado.html` |
| E7 | B | Estado mezcla dos letras en títulos del mismo nivel (Archivo y Anton) y dos anchos de caja. *Resuelto en [BL-UX32](especificacion-BL-UX32.md), comprobado en la Pi el 2026-12-25 y el 2026-12-26.* | `estado.html` |
| E8 | B | Lector, en la primera página: con los controles ocultos se ve la flecha de atrás, que no sirve, y no la de avanzar. Lo demás del lector está bien. *Resuelto en [BL-UX33](especificacion-BL-UX33.md).* | `web.css`, `.lector-flecha[aria-disabled="true"]` |
| E9 | B | La ayuda de «Añadir números del disco» va bajo «Marcar como favorita», lejos de su botón. *Resuelto en [BL-UX33](especificacion-BL-UX33.md).* | `series_detail.html` |
| E10 | M | **En Estado, «Detalle técnico» se cierra solo a los 10 segundos.** Cada comprobación repinta los avisos aunque nada haya cambiado. Encontrado al preparar BL-UX32. *Resuelto en [BL-UX32](especificacion-BL-UX32.md), comprobado en la Pi el 2026-12-25 y el 2026-12-26.* | `estado.html`, `renderHealth` |

**Ojo con E1:** un #0 no demuestra que el último número no exista. El #0 puede ser de otra edición y estar mal vinculado,
así que la regla se decide midiendo serie por serie, no dándolo por hecho.

## Propuesta, por lotes

Numeración continuada desde las revisiones anteriores. Ninguna historia está empezada.

| Lote | Contenido | Resuelve | Talla | Condiciones |
|---|---|---|---|---|
| 12. Inicio no miente sobre el disco | Comprobar el último `import_run` `audit` de la Pi y arreglar de modo que Inicio use el último **informe completo** (o no enseñe la línea si su cifra es 0). Prueba de regresión con un `audit` incremental posterior. | H1 | XS–S | Primero el diagnóstico (consulta de solo lectura a la Pi con permiso) |
| 13. Novedades: lo mío primero | Por defecto solo lo que sigue o está en la biblioteca; «Ver todo» como enlace; «Editorial sin dato» no se pinta. | H2 | S | D8 aceptada |
| 14. Insignias que piden algo | Una insignia solo cuenta lo accionable (p. ej. «por revisar» sin tope en la barra móvil y sin cifra de deseos); «999+» deja de aparecer. | H4 | S | D9 aceptada |
| 15. Ficha de serie: cifras y cabecera móvil | Una sola cifra por concepto (o la diferencia, explicada); sin solape; objetivos de 44 px en los números; el listado «tienes» plegado por defecto. | H3, H5 | M | Comprobar en la Pi a 375 px |
| 16. Deseados: la acción primero | El aviso legal pasa a una línea con enlace tras haberlo aceptado una vez; filas más cortas (una línea de estado y «Buscar ahora»); explicar «hasta 8». | H6 | M | D10 aceptada; falta el visto bueno del texto legal |
| 17. Tarjetas del móvil sin ruido | «% leído» solo si hay lectura; enlaces de 44 px; nombre accesible sin repetir. | H8 | S | — |
| 18. Metadatos: un paso | En Inicio o Estado, **un** paso («Enciende una fuente», «Lee la información de tus archivos») cuando haya pocos datos. | H7 | S | D11 aceptada (ADR 0013 se respeta: no se enciende solo) |

Lo que queda **sin historia** hasta que haya datos: H9 y H10 (pulido), el escritorio entero y la sesión real
con coleccionistas de la prueba F4.

### Decisiones del PO

**Aceptadas el 2026-12-17: el PO acepta las cuatro propuestas tal como están escritas.** Los lotes 13, 14 y 18
quedan listos para especificar; el 16 también, con la condición de D10 (visto bueno del texto legal antes de tocarlo).

- **D8. Novedades por defecto. Aceptada.** Propuesta: solo lo que sigue o tiene en la biblioteca, con «Ver todo».
- **D9. Qué cuenta la insignia. Aceptada.** Propuesta: lo que exige acción y baja al hacerla (pendientes, avisos), no totales.
- **D10. El aviso de Deseados tras aceptarlo. Aceptada.** Propuesta: una línea con enlace; el texto completo queda en «Aviso
  legal». Es contenido legal: requiere visto bueno antes de tocarlo.
- **D11. Paso de metadatos. Aceptada.** Propuesta: un aviso en Inicio solo si hay menos de la mitad de series con sinopsis.

## Cómo saber que ha mejorado

H1 y H3: la cifra de Inicio y la de la ficha coinciden con las de Estado y las listas en la Pi. H2: Novedades abre
con lo que sigue. H4–H6: a 375 px, la acción de la pantalla está sobre la barra y sin solapes, y la insignia baja a
0 al resolverlo. Cada historia sigue SDD + TDD (§9) y se comprueba en la Pi tras el despliegue.
