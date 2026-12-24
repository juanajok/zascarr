# Especificación BL-UX29: el escritorio aprovecha la pantalla

**Estado:** 2026-12-24. Hecha dentro del encargo del PO de seguir de forma autónoma; el PO no la ha leído antes de
programar. Origen: la [revisión del 2026-12-17](revision-ux-coleccionista-2026-12-17.md) dejó «el escritorio entero»
sin mirar. Esta es esa mirada.

**Benchmark (§13 de CLAUDE.md):** no aplica. Solo CSS, sin comportamiento nuevo.

## Lo medido en la Pi (solo lectura, 2026-12-24, 1280 × 800 con ratón)

| Id | Qué pasa | Medida |
|---|---|---|
| E1 | El menú lateral no cabe: Añadir, Sistema y «Cerrar sesión» quedan bajo el borde, y en Ajustes o Descubrir no se ve la entrada activa | 1131 px de menú en 800 |
| E2 | «Por revisar» se parte en dos líneas junto a su contador | 67 px de alto |
| E3 | Cada pantalla empieza con una franja vacía: la fila del aviso de tareas (52 px) más el margen de siempre | título a 120 px |
| E4 | En Inicio, la losa se estira hasta el alto de las cifras y queda casi vacía; las cifras, en cajas de 150 px, parten «registrados» en «registrado / s» | losa de unos 580 px de alto para 245 de contenido |
| E5 | En Biblioteca se ve siempre «Saltar a los resultados», cortado por arriba: es un enlace que solo debe salir con el teclado | asoma 39 px |
| E6 | Los campos de Descubrir y Deseados miden unos 200 px y cortan su propio texto («Buscar serie para añadir.») | 200 px |

## Contrato

Solo `web.css`. No cambian plantillas, textos, rutas ni datos, ni nada a 860 px o menos, salvo E5.

1. **E1, E2.** Con ventana ≥ 861 px **y ratón** (`pointer: fine`), el menú se compacta: entradas de 32 px de alto, las
   frases de Colecciones y Listas ocupan el ancho del enlace, y menos aire entre grupos. Todo cabe en 800 px de alto con
   sesión y contador de cuatro cifras. Con pantalla táctil sigue en 44 px. Por debajo de 800 px de alto el menú se
   desplaza, como hoy. 32 px supera el mínimo de WCAG 2.2 (2.5.8: 24 px).
2. **E1.** La barra de desplazamiento del menú es fina (`scrollbar-width: thin`).
3. **E3.** Con ventana ≥ 861 px, el contenido empieza 8 px por debajo de la fila de tareas. Que el aviso baje el contenido
   al aparecer en escritorio no cambia: BL-UX14 (R4) lo dejó así. *Corregido al medir:* un primer borrador decía que la
   fila estaba siempre reservada, y no lo está.
4. **E4.** La losa va a todo el ancho a cualquier tamaño y las cifras debajo: cuatro en fila desde 1101 px y de dos en
   dos por debajo. El orden del HTML no cambia. Enmienda P1 en `plantillas-de-pagina.md`.
5. **E5.** `.skip` se coloca respecto a la ventana (`position: fixed`), no al contenedor donde esté. Con el foco sale
   entero a 8 px del borde.
6. **E6.** Con ventana ≥ 861 px, los campos de serie (`.series-search`: Descubrir, Deseados y las tarjetas de «Por
   revisar») miden hasta 28 rem.

**Fuera, a propósito:** las frases de Colecciones y Listas siguen en el menú (BL-UX12). Plegar «El mismo número, en dos
ediciones» de Duplicados y el buscador «Buscar…» estrecho del menú quedan anotados en la revisión.

## Pruebas (`tests/test_escritorio_ux29.py`)

| Criterio | Prueba |
|---|---|
| 1, 2 | `test_el_menu_se_compacta_solo_con_raton_y_ventana_ancha` |
| 3 | `test_el_contenido_empieza_junto_a_la_fila_de_tareas` |
| 4 | `test_la_losa_va_a_todo_el_ancho_y_las_cifras_en_fila` |
| 5 | `test_el_enlace_de_salto_se_esconde_respecto_a_la_ventana` |
| 6 | `test_los_campos_de_serie_caben_su_texto_en_escritorio` |

Además, en el navegador con datos de demostración: a 375, 900, 1280, 1440 y 1920 px, sin desborde lateral en Inicio; menú
de 800 px en 800 con contador y «Cerrar sesión»; título a 48 px sin tareas en marcha; losa de 245 px a 1280; y el enlace
de salto entero a 8 px al pulsar Tab en Biblioteca.
