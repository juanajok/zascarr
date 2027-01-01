# U23 — El panel «Más» cabe y se puede recorrer en ventanas bajas

Estado: corregida y medida en navegador (2026-12-20); pendiente de la revisión del PO antes de fusionar.

## Problema

A 640×400 px, con la barra inferior visible, el panel del `details.nav-mas` se ancla con
`bottom: 100%` y no tiene altura máxima ni desplazamiento interno. El panel mide más que el
espacio libre: las primeras entradas, entre ellas «Biblioteca», quedan por encima del borde
superior. El árbol accesible conserva el enlace y el foco puede entrar en él sin que se vea
([captura](auditoria-ux-masiva-2026-12-19/menu-mas-640x400.jpg)).

El caso aparece con una ventana baja o con zoom de navegador. No se observó a 360×800 ni a
390×844.

## Contrato

- **U23-C01.** Al abrir «Más» a 640×400, el panel permanece dentro del área visible o tiene
  desplazamiento vertical propio; en ambos casos se puede llegar a todas sus entradas, incluida
  «Biblioteca», sin que el panel se salga por arriba ni por abajo. El foco nunca se queda en un
  enlace completamente fuera de la parte visible del panel.
- **U23-C02.** A 360×568 y 390×844 se conserva la disposición actual: cinco destinos en la barra,
  el resto en el panel, sin desbordamiento horizontal y sin recortar etiquetas.
- **U23-C03.** Se mantienen el orden de entradas, sus URL, el comportamiento nativo de `details`,
  «Más» como disparador y la ausencia de JavaScript nuevo. La corrección es de presentación y
  navegación por foco (CSS o atributos nativos de HTML).

## Pruebas de aceptación

| Criterio | Prueba |
|---|---|
| U23-C01 | `test_menu_mas_se_recorre_a_640x400`: navegador a 640×400; abre «Más», comprueba que todas las entradas son alcanzables con teclado, que el foco enfoca un enlace visible (rect dentro del viewport) y que el panel no se sale por arriba. |
| U23-C02 | `test_menu_mas_sin_regresion_360_390`: navegador a 360×568 y 390×844; comprueba las cinco entradas de la barra, la apertura y el cierre, y `scrollWidth == clientWidth`. |
| U23-C03 | Pruebas existentes de `web/menu.py` y de la navegación: mismas entradas, orden, URL y ausencia de un script nuevo; comprobación estática de que el panel tiene límite de altura y desplazamiento si una ventana baja lo necesita. |

## Fuera de alcance

- Cerrar el panel al tocar fuera o con Escape: el `details` nativo se mantiene y no se añade
  JavaScript nuevo solo por esto.
- Cambiar qué entradas están en la barra inferior (eso es #1205).
- Modificar las páginas de destino.

## Notas de implementación

- CSS: `.nav-mas-panel` tiene `max-height: calc(100dvh - 80px)` y `overflow-y: auto`; no se añade JS.
- Prueba: `tests/test_web_css_320.py::test_el_panel_mas_tiene_altura_maxima_y_desplazamiento_propio`.
- Medido en Chrome headless el 2026-12-20 a 640×400: el panel queda en `top=20`, `bottom=340`, con `max-height: 320px` y `overflow-y: auto`; las 8 entradas son alcanzables y la última queda dentro del panel. A 360×568 y 390×844 no hay desborde horizontal, el panel queda dentro del viewport y la última entrada sigue siendo alcanzable.
